package com.example.smartcard.data.repository

import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import java.security.MessageDigest

class DefaultPersonalRepository(private val api: AccountFeatureApi, private val access: AccountAccess) : PersonalRepository {
    override suspend fun profile(scope: AccountScope) = access.execute(scope) { api.profile(it.serverUrl,it.token) }
    override suspend fun cards(scope: AccountScope) = access.execute(scope) { lease -> api.ownCards(lease.serverUrl,lease.token).filter { it.ownerId==lease.account.id } }
    override suspend fun save(scope: AccountScope, draft: ProfileDraft, key: String) = access.execute(scope) { lease ->
        require(AccountFeatureRules.validProfile(draft))
        val original = api.profile(lease.serverUrl, lease.token)
        if (!AccountFeatureRules.emailOnly(original, draft)) throw ApiFailure(AppFailure("PROFILE_ADMIN_REQUIRED", 403))
        if (original.version != draft.version) throw ApiFailure(AppFailure("VERSION_CONFLICT", 409))
        api.saveProfile(lease.serverUrl,lease.token,draft,key).also { require(it.version > draft.version) }
    }
    override suspend fun photo(scope: AccountScope, expectedHash: String) = access.execute(scope) { lease ->
        api.photo(lease.serverUrl,lease.token).also { bytes ->
            require(bytes.size in 1..32768)
            val hash=MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
            require(hash.equals(expectedHash,true))
        }
    }
    // The new admin + owner-consent flow needs a backend contract; the old self-upload must not bypass it.
    override suspend fun uploadPhoto(scope: AccountScope, bytes: ByteArray, mime: String, version: Int, key: String): AppResult<PersonalProfile> =
        AppResult.Failure(AppFailure("PROFILE_ADMIN_REQUIRED", 403))
    override suspend fun receipts(scope: AccountScope, cardId: String?, offset: Int) = access.execute(scope) { lease ->
        require(offset >= 0)
        val owned=api.cards(lease.serverUrl,lease.token).filter { it.ownerId==lease.account.id }.map { it.id }
        if(cardId!=null && cardId !in owned) throw ApiFailure(AppFailure("FORBIDDEN",403))
        api.receipts(lease.serverUrl,lease.token,cardId,offset).also { page ->
            require(page.offset==offset && page.limit in 1..100 && page.total >= 0 && page.items.size <= page.limit && page.items.all { it.cardId in owned && (cardId==null || it.cardId==cardId) })
        }
    }
}
class DefaultAdministrationRepository(private val api: AccountFeatureApi, private val access: AccountAccess, private val projects: ProjectRepository) : AdministrationRepository {
    private fun guard(scope: AccountScope, project: String?) {
        if(project!=null && (projects.state.value.generation!=scope.generation || projects.state.value.selected?.id!=project)) throw ApiFailure(AppFailure("SCOPE_CHANGED"))
    }
    override suspend fun load(scope: AccountScope, projectId: String?, route: String) = access.execute(scope,true) { lease ->
        guard(scope,projectId)
        val users=if(route in setOf("admin","members","admin_cards","card_detail","enrollment"))api.users(lease.serverUrl,lease.token) else emptyList()
        val cards=if(route in setOf("admin_cards","card_detail","enrollment"))api.cards(lease.serverUrl,lease.token) else emptyList()
        val envs=if(projectId!=null && route in setOf("admin","policy"))api.environments(lease.serverUrl,lease.token,projectId) else emptyList()
        require(envs.all { it.projectId==projectId })
        val result=Administration(users,cards,
            if(route in setOf("members", "enrollment") && projectId!=null)api.members(lease.serverUrl,lease.token,projectId) else emptyList(),envs,
            if(route=="admin")envs.flatMap { api.devices(lease.serverUrl,lease.token,it.id) } else emptyList(),
            if(route=="admin")api.runners(lease.serverUrl,lease.token) else emptyList(),
            if(route=="policy" && projectId!=null)api.apkPolicy(lease.serverUrl,lease.token,projectId) else null,
            if(route=="policy" && projectId!=null)api.approvalPolicy(lease.serverUrl,lease.token,projectId) else null,
            if(route=="release_control" && projectId!=null)api.control(lease.serverUrl,lease.token,projectId) else null,
            if(route=="audit")api.audit(lease.serverUrl,lease.token) else emptyList())
        require(result.devices.all { device -> envs.any { it.id==device.environmentId } })
        guard(scope,projectId);result
    }
    override suspend fun execute(scope: AccountScope, projectId: String?, data: Administration, command: AdminCommand, key: String) = access.execute(scope,true) { lease ->
        guard(scope,projectId)
        val validation=AccountFeatureRules.validate(command,lease.account,data)
        if(validation!=null)throw ApiFailure(AppFailure(validation,if(validation=="FORBIDDEN")403 else 422))
        val needsProject=command.action in setOf(AdminAction.ADD_ROLE,AdminAction.REMOVE_ROLE,AdminAction.APK_POLICY,AdminAction.APPROVAL_POLICY,AdminAction.FREEZE,AdminAction.UNFREEZE,AdminAction.CREATE_ENVIRONMENT,AdminAction.CREATE_DEVICE,AdminAction.BIND_RUNNER)
        if(needsProject && projectId==null)throw ApiFailure(AppFailure("FORM_PROJECT"))
        api.command(lease.serverUrl,lease.token,projectId,command,key)
        if (command.action == AdminAction.REVOKE_CARD) {
            val actual = managedCard(org.json.JSONObject(api.get(lease.serverUrl, lease.token, "/cards/${apiId(requireNotNull(command.resource))}")))
            if (actual.id != command.resource || actual.status != "REVOKED") throw ApiFailure(AppFailure("REVOCATION_UNCONFIRMED", 409))
        }
        guard(scope,projectId)
    }
}
