package com.example.smartcard.domain.model

data class Artifact(val id: String, val projectId: String, val packageName: String, val versionName: String,
    val versionCode: String, val sha256: String, val certificateSha256: String, val size: Long,
    val permissions: List<String>, val minSdk: Int?, val targetSdk: Int?,
    val uploadedBy: String? = null, val createdAt: Long = 0, val version: Int = 1,
    val archivedAt: Long? = null, val archiveReason: String? = null, val ci: CiProvenance? = null)
data class ReleaseEnvironment(val id: String, val projectId: String, val name: String)
data class ReleaseDevice(val id: String, val environmentId: String, val name: String, val serial: String, val runnerId: String? = null)
data class ProjectMember(val id: String, val username: String, val displayName: String?, val roles: Set<ProjectRole>)
data class ReleaseCatalog(val artifacts: List<Artifact>, val environments: List<ReleaseEnvironment>,
    val devices: List<ReleaseDevice>, val members: List<ProjectMember>, val requiredApprovals: Map<String, Int>, val frozen: Boolean)
data class ReleaseRequest(val id: String, val releaseId: String, val projectId: String, val artifactId: String,
    val environmentId: String, val deviceId: String, val requesterId: String, val approverIds: List<String>,
    val reason: String, val action: String, val status: String, val revision: Int, val signedApproverIds: List<String>,
    val requiredCount: Int?, val signedCount: Int?, val groupStatus: String?, val effective: Boolean?, val invalidated: Boolean,
    val targetDeploymentId: String? = null, val baseDeploymentId: String? = null, val createdAt: Long = 0)
data class ReleaseDraft(val projectId: String, val artifactId: String, val environmentId: String,
    val deviceId: String, val approverIds: List<String>, val reason: String)
object ReleaseActions {
    fun submittable(row: ReleaseRequest, account: Account) = row.action in setOf("RELEASE", "ROLLBACK") && row.status == "DRAFT" &&
        row.requesterId == account.id && account.hasRole(row.projectId, ProjectRole.DEVELOPER)
    fun editable(row: ReleaseRequest, account: Account) = row.action == "RELEASE" && row.status == "DRAFT" &&
        row.requesterId == account.id && account.hasRole(row.projectId, ProjectRole.DEVELOPER)
    fun withdrawable(row: ReleaseRequest, account: Account) = account.active && row.requesterId == account.id &&
        row.status in setOf("DRAFT", "PENDING_APPROVAL", "PARTIALLY_APPROVED")
    fun rejectable(row: ReleaseRequest, account: Account) = row.status in setOf("PENDING_APPROVAL", "PARTIALLY_APPROVED") &&
        account.id != row.requesterId && account.id in row.approverIds && account.hasRole(row.projectId, ProjectRole.APPROVER)
    fun resubmittable(row: ReleaseRequest, account: Account) = row.requesterId == account.id &&
        account.hasRole(row.projectId, ProjectRole.DEVELOPER) && (row.status == "APPROVED" && row.effective == false ||
        row.status in setOf("PENDING_APPROVAL", "PARTIALLY_APPROVED") && row.invalidated)
}

/** Where a GitHub Actions build came from; null for an APK uploaded by hand. */
data class CiProvenance(val runNumber: Int, val runUrl: String, val repository: String, val commitSha: String,
    val branch: String?, val actor: String, val commitMessage: String?, val builtAt: Long) {
    val shortSha get() = commitSha.take(7)
    companion object {
        /** GitHub's diff between two builds of one repository, always older...newer (a rollback proposes the older one). */
        fun compareUrl(baseline: CiProvenance?, proposed: CiProvenance?): String? {
            if (baseline == null || proposed == null || baseline.repository != proposed.repository || baseline.commitSha == proposed.commitSha) return null
            val (older, newer) = if (baseline.builtAt <= proposed.builtAt) baseline to proposed else proposed to baseline
            return "https://github.com/${proposed.repository}/compare/${older.commitSha}...${newer.commitSha}"
        }
    }
}
