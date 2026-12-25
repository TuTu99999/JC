package com.example.smartcard

import com.example.smartcard.core.network.CanonicalJson
import com.example.smartcard.core.session.ComparisonReviews
import com.example.smartcard.core.session.PendingDecisions
import com.example.smartcard.domain.model.*
import org.junit.Assert.*
import org.junit.Test
import java.security.MessageDigest

class ApprovalRulesTest {
    @Test fun canonicalDescriptorMatchesPythonGoldenIncludingUnicodeAndEscapes() {
        val value = mapOf("z" to "quote \" slash / backslash \\\n\u0001", "a" to listOf("Tiếng Việt", "😀", "\u2028", true, null, 17))
        val canonical = CanonicalJson.encode(value)
        assertEquals("""{"a":["Tiếng Việt","😀"," ",true,null,17],"z":"quote \" slash / backslash \\\n\u0001"}""", canonical)
        assertEquals("80ee8bf480dac3d6b762f37145b43bd4673ea7bb98cf74b017a12f5bbf3f9831", MessageDigest.getInstance("SHA-256").digest(canonical.toByteArray()).joinToString("") { "%02x".format(it) })
    }
    @Test fun comparisonAcknowledgmentIsBoundToScopeRevisionHashBaselineAndVersion() {
        val store = ComparisonReviews(); val scope = ProjectScope(1, "p")
        val review = review()
        store.acknowledge(scope, review, true)
        assertTrue(store.accepts(scope, review))
        assertFalse(store.accepts(scope.copy(sessionGeneration = 2), review))
        assertFalse(store.accepts(scope.copy(projectId = "other"), review))
        assertFalse(store.accepts(scope, review.copy(request = review.request.copy(revision = 2))))
        assertFalse(store.accepts(scope, review.copy(comparison = review.comparison.copy(version = "other"))))
        assertFalse(store.accepts(scope, review.copy(comparison = review.comparison.copy(baseDeploymentId = "new"))))
        assertFalse(store.accepts(scope, review.copy(comparison = review.comparison.copy(proposed = review.comparison.proposed.copy(sha256 = "other")))))
        store.retain(scope.copy(projectId = "other")); assertFalse(store.accepts(scope, review))
    }
    @Test fun policyWarningsCannotBeAcknowledgedAway() {
        val store = ComparisonReviews(); val scope = ProjectScope(1, "p")
        val blocked = review().copy(comparison = review().comparison.copy(warnings = listOf("CERTIFICATE_MISMATCH")))
        store.acknowledge(scope, blocked, true)
        assertFalse(store.accepts(scope, blocked)); assertFalse(SigningRules.canSign(blocked, account()))
    }
    @Test fun signingNeedsAssignedApproverAndIndependentRequester() {
        val review = review(); val account = account()
        assertTrue(SigningRules.canSign(review, account))
        assertFalse(SigningRules.canSign(review, account.copy(isAdmin = true, memberships = emptyList())))
        assertFalse(SigningRules.canSign(review.copy(request = review.request.copy(requesterId = account.id)), account))
        assertFalse(SigningRules.canSign(review.copy(request = review.request.copy(approverIds = listOf("other"))), account))
        assertFalse(SigningRules.canSign(review.copy(frozen = true), account))
        assertFalse(SigningRules.canSign(review.copy(request = review.request.copy(invalidated = true)), account))
    }
    @Test fun alreadySignedCannotSignAgainAndRevocationCannotUseAnotherOwnersApproval() {
        val review = review(); val account = account(); val approval = approval()
        assertFalse(SigningRules.canSign(review.copy(approvals = listOf(approval)), account))
        assertTrue(SigningRules.canRevoke(review.copy(frozen = true), account, approval))
        assertFalse(SigningRules.canRevoke(review, account, approval.copy(status = "CONSUMED")))
        assertFalse(SigningRules.canRevoke(review, account, approval.copy(approverId = "other")))
        assertFalse(SigningRules.canRevoke(review, account, approval.copy(revision = 2)))
    }
    @Test fun pendingDecisionSurvivesProjectNavigationButCannotCrossLoginGeneration() {
        val store = PendingDecisions(); val scope = ProjectScope(1, "p")
        val challenge = DecisionChallenge("challenge", "request", 1, "RELEASE", "card", 1, "{}", "hash", 2000, null)
        store.remember(scope, challenge)
        store.retainGeneration(1)
        assertEquals(challenge, store.find(scope, "request", null))
        assertNull(store.find(ProjectScope(1, "other"), "request", null))
        assertNull(store.find(ProjectScope(2, "p"), "request", null))
        store.retainGeneration(2)
        assertNull(store.find(scope, "request", null))
    }
    @Test fun realPendingGroupCanSignButUnknownOrInvalidatedGroupCannot() {
        val group = ApprovalGroup("g", "r", 1, 2, 0, "PENDING", false, emptyList(), emptyList(), "policy")
        assertTrue(SigningRules.canSign(review().copy(group = group), account()))
        assertFalse(SigningRules.canSign(review().copy(group = group.copy(status = "INVALIDATED")), account()))
        assertFalse(SigningRules.canSign(review().copy(group = group.copy(status = "OPEN")), account()))
    }
    private fun account() = Account("approver", "approver", true, false, listOf(Membership("p", "Project", ProjectRole.APPROVER)))
    private fun approval() = ApprovalRecord("approval", "r", 1, "approver", "card", 1, "hash", "1", "ISSUED", 2000, false, emptyList())
    private fun review(): ApprovalReview {
        val row = ReleaseRequest("r", "release", "p", "apk", "env", "device", "requester", listOf("approver"), "reason", "RELEASE", "PENDING_APPROVAL", 1, emptyList(), 1, 0, "OPEN", false, false)
        val artifact = Artifact("apk", "p", "example.app", "1.0", "1", "hash", "cert", 100, emptyList(), 26, 37)
        return ApprovalReview(row, ApkComparison(null, null, artifact, emptyList(), emptyList(), listOf("PERMISSIONS_ADDED"), "version"), emptyList(), null, false)
    }
}
