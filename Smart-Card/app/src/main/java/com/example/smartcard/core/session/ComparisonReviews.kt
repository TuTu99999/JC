package com.example.smartcard.core.session

import com.example.smartcard.domain.model.*

/** In-memory acknowledgment of exactly the server comparison shown to this login/project. */
class ComparisonReviews {
    private data class Key(val scope: ProjectScope, val requestId: String, val revision: Int, val hash: String,
        val baseId: String?, val comparisonVersion: String)
    private val entries = mutableSetOf<Key>()
    private fun key(scope: ProjectScope, review: ApprovalReview) = Key(scope, review.request.id, review.request.revision,
        review.comparison.proposed.sha256, review.comparison.baseDeploymentId, review.comparison.version)
    @Synchronized fun accepts(scope: ProjectScope, review: ApprovalReview) = key(scope, review) in entries
    @Synchronized fun acknowledge(scope: ProjectScope, review: ApprovalReview, accepted: Boolean) {
        entries.removeAll { it.scope == scope && it.requestId == review.request.id }
        if (accepted && review.comparison.policyAllowsSigning) entries.add(key(scope, review))
    }
    @Synchronized fun clear() { entries.clear() }
    @Synchronized fun retain(scope: ProjectScope?) { entries.removeAll { it.scope != scope } }
}
