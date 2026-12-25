package com.example.smartcard.domain.model

enum class RequestFormStep { ARTIFACT, TARGET, REVIEW }
data class RequestFields(val artifact: String? = null, val environment: String? = null, val device: String? = null,
    val approvers: List<String> = emptyList(), val reason: String = "")
data class RequestConfirmation(val scope: ProjectScope, val draft: ReleaseDraft, val id: String?, val revision: Int?, val submit: Boolean, val catalog: ReleaseCatalog)
enum class ReleaseWritePhase { NONE, READING_FILE, CHECKING, SAVING, SENDING, UPLOADING, ANALYZING }
data class UploadTransfer(val sent: Long, val total: Long) { val percent get() = if (total > 0) ((sent.coerceIn(0,total)*100)/total).toInt() else 0 }
data class ReleaseWriteSummary(val kind: ReleaseWritePhase, val requestId: String? = null, val draft: ReleaseDraft? = null, val action: String? = null, val hash: String? = null, val revision: Int? = null)
object RequestFormRules {
    fun error(fields: RequestFields, catalog: ReleaseCatalog, actor: Account, projectId: String, artifactOnly: Boolean = false): String? = when {
        catalog.artifacts.none { it.id == fields.artifact && it.projectId == projectId } -> "FORM_ARTIFACT"
        artifactOnly -> null
        catalog.environments.none { it.id == fields.environment && it.projectId == projectId } -> "FORM_ENVIRONMENT"
        catalog.devices.none { it.id == fields.device && it.environmentId == fields.environment } -> "FORM_DEVICE"
        catalog.requiredApprovals[fields.environment] !in 1..2 || fields.approvers.size != catalog.requiredApprovals[fields.environment] ||
            fields.approvers.distinct().size != fields.approvers.size || fields.approvers.any { id -> id == actor.id || catalog.members.none { it.id == id && ProjectRole.APPROVER in it.roles } } -> "FORM_APPROVERS"
        fields.reason.trim().isEmpty() || fields.reason.trim().length > 4096 -> "FORM_REASON"
        else -> null
    }
    fun sameReview(before: ReleaseCatalog, after: ReleaseCatalog, draft: ReleaseDraft) =
        before.artifacts.find { it.id == draft.artifactId } == after.artifacts.find { it.id == draft.artifactId } &&
        before.environments.find { it.id == draft.environmentId } == after.environments.find { it.id == draft.environmentId } &&
        before.devices.find { it.id == draft.deviceId } == after.devices.find { it.id == draft.deviceId } &&
        draft.approverIds.all { id -> before.members.find { it.id == id } == after.members.find { it.id == id } } &&
        before.requiredApprovals[draft.environmentId] == after.requiredApprovals[draft.environmentId] && before.frozen == after.frozen
    fun matches(row: ReleaseRequest, draft: ReleaseDraft) = row.projectId == draft.projectId && row.artifactId == draft.artifactId &&
        row.environmentId == draft.environmentId && row.deviceId == draft.deviceId && row.approverIds == draft.approverIds && row.reason == draft.reason
}
