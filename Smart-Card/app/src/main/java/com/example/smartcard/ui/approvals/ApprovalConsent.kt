package com.example.smartcard.ui.approvals

import com.example.smartcard.domain.model.*

data class SigningConfirmation(val scope: ProjectScope, val challenge: DecisionChallenge, val connectionEpoch: Long)

object ApprovalConsent {
    // Include assignment, freeze and policy as well as APK/baseline/revision.
    fun sameReview(a: ApprovalReview, b: ApprovalReview) = a.request == b.request && a.comparison == b.comparison &&
        a.frozen == b.frozen && a.group == b.group && a.approvals == b.approvals
}

object SigningCardRules {
    fun ready(card: NativeCardSnapshot?, challenge: DecisionChallenge): Boolean = challenge.nativeDescriptorHex == null ||
        card != null && card.cardId == challenge.cardId
}
