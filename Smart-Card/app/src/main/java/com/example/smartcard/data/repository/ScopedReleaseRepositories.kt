package com.example.smartcard.data.repository

import com.example.smartcard.core.session.SessionStore
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import com.example.smartcard.data.remote.backend.*
import java.io.File
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive

/** Every call is checked both before sending and before returning data to a screen. */
class ProjectAccess(private val sessions: SessionStore, private val projects: ProjectRepository) {
    private fun current(scope: ProjectScope) = sessions.lease()?.takeIf {
        it.generation == scope.sessionGeneration && projects.state.value.generation == scope.sessionGeneration &&
            projects.state.value.selected?.id == scope.projectId && MobileAccess.canRead(it.account, scope.projectId)
    }
    fun actor(scope: ProjectScope): Account? = current(scope)?.account
    suspend fun <T> execute(scope: ProjectScope, role: ProjectRole? = null, invalidateUnauthorized: Boolean = true, call: suspend (SessionStore.Lease) -> T): AppResult<T> {
        val lease = current(scope) ?: return AppResult.Failure(AppFailure("SCOPE_CHANGED"))
        if (role != null && !lease.account.hasRole(scope.projectId, role)) return AppResult.Failure(AppFailure("FORBIDDEN", 403))
        return try {
            val data = call(lease)
            currentCoroutineContext().ensureActive()
            if (current(scope)?.account != lease.account) AppResult.Failure(AppFailure("SCOPE_CHANGED")) else AppResult.Success(data)
        } catch (cancelled: CancellationException) { throw cancelled }
        catch (error: Exception) {
            val failure = error.asFailure()
            if (invalidateUnauthorized && failure.status == 401) sessions.invalidate(lease.generation, SignOutReason.INVALID)
            AppResult.Failure(if (sessions.matches(lease)) failure else AppFailure("SCOPE_CHANGED"))
        }
    }
}
class DefaultInventoryRepository(private val api: ReleaseApi, private val access: ProjectAccess) : InventoryRepository {
    override suspend fun artifacts(scope: ProjectScope) = access.execute(scope) { lease ->
        api.artifacts(lease.serverUrl, lease.token, scope.projectId).also { require(it.all { row -> row.projectId == scope.projectId }) }
    }
    override suspend fun allArtifacts(scope: ProjectScope) = access.execute(scope) { lease ->
        api.allArtifacts(lease.serverUrl,lease.token,scope.projectId).also { require(it.all { row -> row.projectId==scope.projectId }) }
    }
    override suspend fun archive(scope: ProjectScope, artifact: Artifact, reason: String, key: String, replay: Boolean) = access.execute(scope,ProjectRole.DEVELOPER) { lease ->
        if(artifact.projectId!=scope.projectId || artifact.uploadedBy!=lease.account.id) throw ApiFailure(AppFailure("FORBIDDEN",403))
        if(reason.trim().isEmpty() || reason.trim().length>4096) throw ApiFailure(AppFailure("FORM_REASON"))
        if(!replay) {
            val fresh=api.allArtifacts(lease.serverUrl,lease.token,scope.projectId).singleOrNull { it.id==artifact.id }
            if(fresh!=artifact) throw ApiFailure(AppFailure("VERSION_CONFLICT",409))
        }
        api.archive(lease.serverUrl,lease.token,artifact,reason.trim(),key).also {
            require(it.id==artifact.id && it.projectId==scope.projectId && it.sha256==artifact.sha256 && it.uploadedBy==lease.account.id &&
                it.version>artifact.version && (it.archivedAt!=null)==(artifact.archivedAt==null))
        }
    }
    override suspend fun catalog(scope: ProjectScope) = access.execute(scope) { lease -> api.catalog(lease.serverUrl, lease.token, scope.projectId) }
    override suspend fun fullCatalog(scope: ProjectScope) = access.execute(scope) { lease -> api.catalog(lease.serverUrl, lease.token, scope.projectId, archived = true) }
    override suspend fun uploadWithProgress(scope: ProjectScope, file: File, sha256: String, key: String, progress: (Long, Long) -> Unit) =
        kotlinx.coroutines.withContext(com.example.smartcard.core.network.UploadProgressContext(progress)) { upload(scope,file,sha256,key) }
    override suspend fun upload(scope: ProjectScope, file: File, sha256: String, key: String) = access.execute(scope, ProjectRole.DEVELOPER) { lease ->
        api.upload(lease.serverUrl, lease.token, scope.projectId, file, key).also {
            require(it.projectId == scope.projectId && it.sha256.equals(sha256, true) && it.size == file.length())
        }
    }
}
class DefaultReleaseRepository(private val api: ReleaseApi, private val access: ProjectAccess) : ReleaseRepository {
    override suspend fun list(scope: ProjectScope) = access.execute(scope) { lease ->
        api.list(lease.serverUrl, lease.token, scope.projectId).also { require(it.all { row -> row.projectId == scope.projectId }) }
    }
    override suspend fun detail(scope: ProjectScope, id: String) = access.execute(scope) { lease ->
        api.detail(lease.serverUrl, lease.token, id).also { require(it.projectId == scope.projectId && it.id == id) }
    }
    override suspend fun save(scope: ProjectScope, draft: ReleaseDraft, id: String?, revision: Int?, key: String) = save(scope,draft,id,revision,key,false)
    override suspend fun replaySave(scope: ProjectScope, draft: ReleaseDraft, id: String?, revision: Int?, key: String) = save(scope,draft,id,revision,key,true)
    private suspend fun save(scope: ProjectScope, draft: ReleaseDraft, id: String?, revision: Int?, key: String, replay: Boolean) = access.execute(scope, ProjectRole.DEVELOPER) { lease ->
        require(draft.projectId == scope.projectId)
        if (id != null) {
            val current = api.detail(lease.serverUrl,lease.token,id)
            if (current.projectId != scope.projectId || current.id != id || current.requesterId != lease.account.id) throw ApiFailure(AppFailure("FORBIDDEN",403))
            if (!replay && (current.revision != revision || !ReleaseActions.editable(current,lease.account))) throw ApiFailure(AppFailure("VERSION_CONFLICT",409))
        }
        api.save(lease.serverUrl,lease.token,draft,id,revision,key).also {
            require(it.projectId == scope.projectId && (id == null || it.id == id) && it.requesterId == lease.account.id && RequestFormRules.matches(it,draft) && it.status == "DRAFT")
        }
    }
    override suspend fun act(scope: ProjectScope, id: String, revision: Int, action: String, reason: String?, key: String) = act(scope,id,revision,action,reason,key,false)
    override suspend fun replayAct(scope: ProjectScope, id: String, revision: Int, action: String, reason: String?, key: String) = act(scope,id,revision,action,reason,key,true)
    override suspend fun prepareSubmission(scope: ProjectScope, id: String, revision: Int, action: String, key: String) = access.execute(scope, ProjectRole.DEVELOPER) { lease ->
        api.prepareSubmission(lease.serverUrl, lease.token, id, revision, action, key)
    }
    override suspend fun submitSigned(scope: ProjectScope, id: String, revision: Int, action: String, proof: String, key: String, replay: Boolean) =
        act(scope, id, revision, action, null, key, replay, proof)
    private suspend fun act(scope: ProjectScope, id: String, revision: Int, action: String, reason: String?, key: String, replay: Boolean, proof: String? = null) =
        access.execute(scope, when (action) { "submit", "resubmit" -> ProjectRole.DEVELOPER; "reject" -> ProjectRole.APPROVER; else -> null }) { lease ->
            require(action in setOf("submit", "resubmit", "withdraw", "reject"))
            val current = api.detail(lease.serverUrl,lease.token,id)
            if (current.projectId != scope.projectId || current.id != id) throw ApiFailure(AppFailure("FORBIDDEN",403))
            val allowed = when(action) {
                "submit" -> if(replay)current.requesterId == lease.account.id else ReleaseActions.submittable(current,lease.account)
                "resubmit" -> if(replay)current.requesterId == lease.account.id else ReleaseActions.resubmittable(current,lease.account)
                "withdraw" -> current.requesterId == lease.account.id && (replay || ReleaseActions.withdrawable(current,lease.account))
                else -> if(replay)SigningRules.assigned(current,lease.account) else ReleaseActions.rejectable(current,lease.account)
            }
            if (!allowed) throw ApiFailure(AppFailure("FORBIDDEN",403))
            if (!replay && current.revision != revision) throw ApiFailure(AppFailure("VERSION_CONFLICT",409))
            (if (proof != null) api.submitSigned(lease.serverUrl,lease.token,id,action,proof,key) else api.act(lease.serverUrl,lease.token,id,revision,action,reason,key))
                .also { require(it.projectId == scope.projectId && it.id == id) }
        }
}
