package com.example.smartcard.domain.model

data class ApkComparison(val baseDeploymentId: String?, val baseline: Artifact?, val proposed: Artifact,
    val added: List<String>, val removed: List<String>, val warnings: List<String>, val version: String) {
    val policyAllowsSigning get() = warnings.all { it == "PERMISSIONS_ADDED" }
}
data class ApprovalRecord(val id: String, val requestId: String, val revision: Int, val approverId: String,
    val cardId: String, val keyVersion: Int, val descriptorHash: String, val counter: String,
    val status: String, val expiresAt: Long, val effective: Boolean, val reasons: List<String>, val issuedAt: Long = 0)
data class ApprovalMember(val userId: String, val approvalId: String?, val expiresAt: Long?)
data class ApprovalGroup(val id: String, val requestId: String, val revision: Int, val required: Int,
    val signed: Int, val status: String, val effective: Boolean, val reasons: List<String>, val members: List<ApprovalMember>, val policyHash: String)
data class VerificationCheck(val name: String, val ok: Boolean, val reason: String?)
data class SignatureEvidence(val descriptor: String, val descriptorHash: String, val artifactHash: String,
    val keyVersion: Int, val fingerprint: String, val counter: String, val signature: String)
data class ReleaseVerification(val checks: List<VerificationCheck>, val checkedAt: Long, val canDeploy: Boolean,
    val evidence: List<SignatureEvidence>)
data class RegisteredCard(val id: String, val ownerId: String, val status: String, val keyVersion: Int,
    val fingerprint: String, val keyStatus: String, val pinStatus: String, val counter: String)
data class ApprovalReview(val request: ReleaseRequest, val comparison: ApkComparison, val approvals: List<ApprovalRecord>,
    val group: ApprovalGroup?, val frozen: Boolean)
data class DecisionChallenge(val id: String, val requestId: String, val revision: Int, val action: String,
    val cardId: String, val keyVersion: Int, val descriptor: String, val descriptorHash: String,
    val expiresAt: Long, val completedAt: Long?, val revokesApprovalId: String? = null,
    val nativeDescriptorHex: String? = null, val approvalExpiresAt: Long? = null)
data class RecordedDecision(val id: String, val kind: String, val status: String)
data class BridgeStatus(val connected: Boolean = false, val authenticated: Boolean = false, val unlimitedSigning: Boolean = false,
    val cardId: String? = null, val ownerId: String? = null, val personalized: Boolean? = null, val connectionEpoch: Long = 0, val pinRetries: Int? = null)
object SigningRules {
    fun assigned(row: ReleaseRequest, account: Account) = account.hasRole(row.projectId, ProjectRole.APPROVER) &&
        account.id != row.requesterId && account.id in row.approverIds
    fun canSign(review: ApprovalReview, account: Account) = assigned(review.request, account) &&
        review.request.status in setOf("PENDING_APPROVAL", "PARTIALLY_APPROVED") && !review.frozen &&
        !review.request.invalidated && review.comparison.policyAllowsSigning &&
        (review.group == null || review.group.status in setOf("PENDING", "PARTIALLY_APPROVED")) &&
        review.approvals.none { it.revision == review.request.revision && it.approverId == account.id && it.status == "ISSUED" }
    fun canRevoke(review: ApprovalReview, account: Account, approval: ApprovalRecord) = assigned(review.request, account) &&
        approval.requestId == review.request.id && approval.revision == review.request.revision && approval.approverId == account.id &&
        approval.status in setOf("ISSUED", "INVALIDATED")
}
