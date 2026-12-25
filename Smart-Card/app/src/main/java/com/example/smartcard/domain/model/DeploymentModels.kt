package com.example.smartcard.domain.model

data class Deployment(val id: String, val requestId: String, val approvalId: String?, val groupId: String?,
    val deviceId: String, val runnerId: String, val preparedBy: String, val status: String,
    val installedHash: String?, val observedVersion: String?, val preparedAt: Long, val startedAt: Long?, val finishedAt: Long?, val reason: String?)
data class DeviceJobs(val currentId: String?, val jobs: List<Deployment>)
data class RevocationEvent(val id: String, val approvalId: String, val actorId: String, val reason: String, val createdAt: Long)
data class ProjectHistory(val requests: List<ReleaseRequest>, val approvals: List<ApprovalRecord>, val deployments: List<Deployment>, val revocations: List<RevocationEvent>)
data class DeploymentSnapshot(val history: ProjectHistory, val catalog: ReleaseCatalog, val devices: Map<String, DeviceJobs>) {
    fun request(job: Deployment) = history.requests.find { it.id == job.requestId }
    fun artifact(job: Deployment) = request(job)?.let { row -> catalog.artifacts.find { it.id == row.artifactId } }
    fun rollbackTargets(deviceId: String?) = history.deployments.filter {
        it.status == "SUCCEEDED" && artifact(it)?.archivedAt == null && (deviceId == null || it.deviceId == deviceId) &&
            devices[it.deviceId]?.currentId?.let { current -> current != it.id } == true
    }
}
data class PrepareContext(val snapshot: DeploymentSnapshot, val review: ApprovalReview, val verification: ReleaseVerification) {
    val request get() = review.request
    val runnerId get() = snapshot.catalog.devices.find { it.id == request.deviceId }?.runnerId
    fun draft(): PrepareDraft? {
        if (runnerId == null || review.frozen || !verification.canDeploy || verification.checks.any { !it.ok }) return null
        val group = review.group
        if (group != null) return if (group.effective && group.status == "APPROVED") PrepareDraft(request.id, runnerId!!, group.id, null) else null
        if (request.requiredCount != null) return null
        val approval = review.approvals.singleOrNull { it.revision == request.revision && it.effective && it.status == "ISSUED" } ?: return null
        return PrepareDraft(request.id, runnerId!!, null, approval.id)
    }
}
data class PrepareDraft(val requestId: String, val runnerId: String, val groupId: String?, val approvalId: String?)
data class RollbackDraft(val targetId: String, val approverIds: List<String>, val reason: String)
data class RollbackConfirmation(val scope: ProjectScope, val draft: RollbackDraft, val target: Deployment, val current: Deployment, val required: Int)
object DeploymentRules {
    fun canPrepare(request: ReleaseRequest, account: Account) = RoleMigrationPolicy.canDeploy(account, request.projectId) && request.requesterId != account.id
    val terminal = setOf("SUCCEEDED", "FAILED", "CANCELLED")
    fun canRun(job: Deployment, account: Account, projectId: String, frozen: Boolean) =
        RoleMigrationPolicy.canDeploy(account, projectId) && job.preparedBy == account.id && job.status == "PREPARED" && !frozen
}
