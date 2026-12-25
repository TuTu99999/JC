package com.example.smartcard.domain.model

data class PersonalProfile(val name: String, val employeeCode: String, val email: String?, val department: String?, val title: String?,
    val cardId: String?, val cardStatus: String?, val version: Int, val syncedAt: Long?, val photoHash: String?, val photoType: String?)
data class ProfileDraft(val name: String, val email: String, val department: String, val title: String, val version: Int)
data class ManagedUser(val id: String, val username: String, val active: Boolean, val admin: Boolean)
data class ManagedCard(val id: String, val ownerId: String, val status: String, val version: Int, val keyVersion: Int, val fingerprint: String,
    val keyDays: Int, val pinDays: Int, val keyStatus: String, val pinStatus: String, val keyExpiry: Long, val pinExpiry: Long,
    val pinChangedAt: Long, val counter: String, val revokedReason: String?, val revokedAt: Long?, val revocationSyncedAt: Long?)
data class ArchivedReceipt(val id: String, val cardId: String, val keyVersion: Int, val hash: String, val counter: String, val signature: String, val at: Long)
data class ReceiptPage(val items: List<ArchivedReceipt>, val offset: Int, val limit: Int, val total: Int)
data class RunnerSummary(val id: String, val name: String, val active: Boolean, val version: Int)
data class ApkPolicy(val packageName: String, val certificate: String, val version: Int)
data class ApprovalPolicy(val version: Int, val counts: Map<String, Int>)
data class ReleaseControl(val frozen: Boolean, val version: Int, val reason: String?, val actor: String?, val at: Long?)
data class AuditEntry(val id: String, val actor: String, val action: String, val entity: String, val entityId: String, val projectId: String?, val correlation: String, val at: Long)
data class Administration(val users: List<ManagedUser> = emptyList(), val cards: List<ManagedCard> = emptyList(),
    val members: List<ProjectMember> = emptyList(), val environments: List<ReleaseEnvironment> = emptyList(), val devices: List<ReleaseDevice> = emptyList(),
    val runners: List<RunnerSummary> = emptyList(), val apkPolicy: ApkPolicy? = null, val approvalPolicy: ApprovalPolicy? = null,
    val control: ReleaseControl? = null, val audit: List<AuditEntry> = emptyList())
enum class AdminAction(val idempotent: Boolean) {
    CREATE_USER(false), CREATE_PROJECT(false), USER_STATE(false), ADD_ROLE(false), REMOVE_ROLE(false), REVOKE_CARD(false),
    KEY_POLICY(false), PIN_POLICY(false), APK_POLICY(false), APPROVAL_POLICY(true), FREEZE(true), UNFREEZE(true),
    CREATE_ENVIRONMENT(true), CREATE_DEVICE(true), BIND_RUNNER(false)
}
data class AdminCommand(val action: AdminAction, val resource: String? = null, val fields: Map<String, String> = emptyMap(), val version: Int? = null)
object AccountFeatureRules {
    fun emailOnly(original: PersonalProfile, draft: ProfileDraft) =
        draft.name == original.name && draft.department == original.department.orEmpty() && draft.title == original.title.orEmpty()

    fun validProfile(d: ProfileDraft) = d.name.trim().length in 1..128 && d.email.trim().length <= 254 && d.department.trim().length <= 128 && d.title.trim().length <= 128 && d.version >= 1
    fun validate(command: AdminCommand, actor: Account, data: Administration): String? {
        if (!actor.active || !actor.isAdmin) return "FORBIDDEN"
        val f = command.fields
        fun name(key: String) = f[key]?.trim()?.length in 1..128
        return when (command.action) {
            AdminAction.CREATE_USER -> if (!name("username") || f["password"].isNullOrEmpty() || f["password"]!!.length > 1024) "VALIDATION_ERROR" else null
            AdminAction.CREATE_PROJECT, AdminAction.CREATE_ENVIRONMENT -> if (!name("name")) "VALIDATION_ERROR" else null
            AdminAction.CREATE_DEVICE -> if (!name("name") || f["serial"]?.matches(Regex("emulator-[0-9]{1,119}")) != true || data.environments.none { it.id == command.resource }) "FORM_DEVICE" else null
            AdminAction.USER_STATE -> if (data.users.none { it.id == command.resource } || f["active"] !in setOf("true", "false") || command.resource == actor.id && f["active"] == "false") "FORBIDDEN" else null
            AdminAction.ADD_ROLE -> if (data.users.none { it.id == command.resource && it.active } || RoleMigrationPolicy.assignableRoles.none { it.name == f["role"] }) "VALIDATION_ERROR" else null
            AdminAction.REMOVE_ROLE -> if (data.members.none { it.id == command.resource && it.roles.any { role -> role.name == f["role"] } }) "VALIDATION_ERROR" else null
            AdminAction.REVOKE_CARD -> if (data.cards.none { it.id == command.resource && it.status == "ACTIVE" } || f["reason"]?.trim()?.length !in 1..4096) "FORM_REASON" else null
            AdminAction.KEY_POLICY, AdminAction.PIN_POLICY -> if (data.cards.none { it.id == command.resource && it.status == "ACTIVE" } || f["days"]?.toIntOrNull() !in 1..365) "VALIDATION_ERROR" else null
            AdminAction.APK_POLICY -> if (command.version != data.apkPolicy?.version) "VERSION_CONFLICT" else if (f["package_name"].isNullOrBlank() || f["package_name"]!!.length > 255 || f["certificate_sha256"]?.matches(Regex("[a-fA-F0-9]{64}")) != true) "VALIDATION_ERROR" else null
            AdminAction.APPROVAL_POLICY -> if (command.version != data.approvalPolicy?.version || f.keys != data.environments.map { it.id }.toSet() || data.environments.any { f[it.id] !in setOf("1", "2") }) "VERSION_CONFLICT" else null
            AdminAction.FREEZE, AdminAction.UNFREEZE -> if (command.version != data.control?.version || f["reason"]?.trim()?.length !in 1..4096) "FORM_REASON" else null
            AdminAction.BIND_RUNNER -> if (data.devices.none { it.id == command.resource } || data.runners.none { it.id == f["runner_id"] && it.active }) "VALIDATION_ERROR" else null
        }
    }
}
