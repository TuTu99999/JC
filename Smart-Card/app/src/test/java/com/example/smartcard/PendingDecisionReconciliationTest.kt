package com.example.smartcard

import com.example.smartcard.core.session.PendingDecisions
import com.example.smartcard.domain.model.*
import org.junit.Assert.*
import org.junit.Test

class PendingDecisionReconciliationTest {
    private val scope=ProjectScope(1,"project")
    private val challenge=DecisionChallenge("challenge","request",1,"RELEASE","card",1,"{}","hash",2000,null)
    @Test fun quotaReceiptReconciliationClearsOnlyOriginalAttemptWithoutInventingApproval() {
        val pending=PendingDecisions();pending.remember(scope,challenge)
        pending.reconciledSpend(2,challenge.id);assertEquals(challenge,pending.find(scope,"request",null))
        pending.reconciledSpend(1,"other");assertEquals(challenge,pending.find(scope,"request",null))
        pending.reconciledSpend(1,challenge.id);assertNull(pending.find(scope,"request",null))
        assertTrue((1L to challenge.id) in pending.reconciled.value)
    }
    @Test fun reconciliationNotificationsCannotLeakAcrossLoginGeneration() {
        val pending=PendingDecisions();pending.reconciledSpend(1,challenge.id)
        pending.retainGeneration(2);assertTrue(pending.reconciled.value.isEmpty())
        pending.remember(scope,challenge);pending.retainGeneration(null);assertNull(pending.find(scope,"request",null))
    }
}
