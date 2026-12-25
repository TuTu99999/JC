package com.example.smartcard

import com.example.smartcard.core.recovery.*
import org.junit.Assert.*
import org.junit.Test

class RecoveryJournalTest {
    @Test fun profileConsentRequiresMatchingBackendCompletionBeforeClearingRecovery() {
        val store=Store();val journal=RecoveryJournal(store)
        val id=begin(journal,key=null,bridge=true,path="/profile/change",reference="change~card")
        journal.response(id,200)
        val restored=RecoveryJournal(store)
        assertFalse(restored.acknowledge("owner",id))
        restored.profileChangeObserved("other","change","card","COMPLETED")
        restored.profileChangeObserved("owner","other","card","COMPLETED")
        restored.profileChangeObserved("owner","change","other","COMPLETED")
        restored.profileChangeObserved("owner","change","card","PENDING")
        assertEquals(1,restored.state.value.size)
        try { begin(restored,key=null,bridge=true,path="/profile/change",reference="change~card");fail("must reconcile before repeating the PIN operation") }catch(_:RecoveryConflict){}
        restored.profileChangeObserved("owner","change","card","COMPLETED")
        assertTrue(restored.state.value.isEmpty())
    }
    private class Store:RecoveryStore {
        var bytes:ByteArray?=null;var writes=0;var fail=false
        override fun read()=bytes
        override fun write(bytes:ByteArray){if(fail)error("storage unavailable");this.bytes=bytes.copyOf();writes++}
    }
    private fun begin(j:RecoveryJournal,key:String?="key",fingerprint:String="hash",owner:String="owner",bridge:Boolean=false,path:String="/cards/card/quota-grants",reference:String="card")=
        j.begin(owner,path,"POST",key,fingerprint,reference,"project",bridge)
    @Test fun originalMetadataFormatIsReadWithoutDiscardingPendingWork() {
        val buffer=java.io.ByteArrayOutputStream()
        java.io.DataOutputStream(buffer).use { data->
            data.writeInt(1);data.writeInt(1)
            listOf("original-id","owner","/cards/card/quota-grants","POST","key","hash","card","project").forEach(data::writeUTF)
            data.writeBoolean(false);data.writeLong(1000)
        }
        val store=Store().apply { bytes=buffer.toByteArray() };val journal=RecoveryJournal(store)
        assertTrue(journal.available);assertEquals("original-id",journal.state.value.single().id)
        assertEquals(1,journal.state.value.single().attempts)
        assertEquals("original-id",begin(journal))
        assertEquals(2,RecoveryJournal(store).state.value.single().attempts)
    }
    @Test fun restartRestoresOriginalKeyAndBlocksNewDuplicate() {
        val store=Store();val first=RecoveryJournal(store){1000};val id=begin(first)
        val restored=RecoveryJournal(store){2000}
        assertEquals(id,begin(restored));assertEquals(1,restored.state.value.size)
        try{begin(restored,key="new");fail("must block a new operation")}catch(_:RecoveryConflict){}
        assertEquals("key",restored.state.value.single().key)
        assertEquals(1000,restored.state.value.single().at)
    }
    @Test fun replayWithChangedPayloadCannotUseOriginalKey() {
        val j=RecoveryJournal(Store());begin(j)
        try{begin(j,fingerprint="changed");fail("must block changed payload")}catch(_:RecoveryConflict){}
        assertEquals("hash",j.state.value.single().fingerprint)
    }
    @Test fun unknownNetworkAndServerOutcomeStayPendingButKnownRejectionClears() {
        val j=RecoveryJournal(Store());val id=begin(j)
        j.response(id,503);assertEquals(1,j.state.value.size)
        j.response(id,408);assertEquals(1,j.state.value.size)
        j.response(id,409);assertTrue(j.state.value.isEmpty())
        val success=begin(j);j.response(success,201);assertTrue(j.state.value.isEmpty())
    }
    @Test fun authorizationFailureOnReplayCannotEraseUnknownOriginalOutcome() {
        val j=RecoveryJournal(Store());val id=begin(j)
        j.response(id,503);begin(j)
        j.response(id,403);assertEquals(1,j.state.value.size)
        j.response(id,401);assertEquals(1,j.state.value.size)
        j.response(id,201);assertTrue(j.state.value.isEmpty())
    }
    @Test fun cardMutationErrorMayHappenAfterCardWriteAndOnlyExplicitPinOrPairingRefusalIsCleared() {
        val j=RecoveryJournal(Store());val id=begin(j,bridge=true,path="/change-pin",reference="card~1~100")
        j.response(id,403,"FORBIDDEN");assertEquals(1,j.state.value.size)
        j.response(id,401,"AUTH_INVALID");assertEquals(1,j.state.value.size)
        j.response(id,409,"PIN_INVALID");assertTrue(j.state.value.isEmpty())
    }
    @Test fun bridgeRunNeedsBackendTerminalOutcomeEvenAfterSuccessfulHttpAndRestart() {
        val store=Store();val j=RecoveryJournal(store);val id=begin(j,bridge=true,path="/deployments/job/run",reference="job")
        j.response(id,200)
        val restored=RecoveryJournal(store)
        restored.observed("owner","job","deployment","STARTED");assertEquals(1,restored.state.value.size)
        restored.observed("owner","job","deployment","UNKNOWN");assertEquals(1,restored.state.value.size)
        assertFalse(restored.acknowledge("owner",id))
        restored.observed("owner","job","deployment","SUCCEEDED");assertTrue(restored.state.value.isEmpty())
    }
    @Test fun unresolvedRunBlocksSameRequestButAllowsIndependentRequests() {
        val j=RecoveryJournal(Store())
        begin(j,bridge=true,path="/deployments/one/run",reference="one~request-one")
        try { begin(j,bridge=true,path="/deployments/two/run",reference="two~request-one");fail("same request must not dispatch twice") }catch(_:RecoveryConflict){}
        try { begin(j,path="/v2/deployments/prepare",reference="request-one");fail("must not prepare again") }catch(_:RecoveryConflict){}
        begin(j,bridge=true,path="/deployments/three/run",reference="three~request-two")
        assertEquals(2,j.state.value.size)
    }
    @Test fun anotherAccountOrServerCannotClearOrSeeItsOwnEquivalentAsSameOwner() {
        val j=RecoveryJournal(Store());val id=begin(j)
        assertFalse(j.acknowledge("other",id));assertEquals(1,j.state.value.size)
        assertTrue(j.acknowledge("owner",id))
        assertNotEquals(RecoveryJournal.owner("https://one","user"),RecoveryJournal.owner("https://two","user"))
        assertNotEquals(RecoveryJournal.owner("https://one","user"),RecoveryJournal.owner("https://one","other"))
    }
    @Test fun completedChallengeOnlyResolvesMatchingDecision() {
        val j=RecoveryJournal(Store());begin(j,bridge=true,path="/decisions/sign",reference="challenge")
        j.observed("other","challenge","challenge","COMPLETED");assertEquals(1,j.state.value.size)
        j.observed("owner","different","challenge","COMPLETED");assertEquals(1,j.state.value.size)
        j.observed("owner","challenge","challenge","COMPLETED");assertTrue(j.state.value.isEmpty())
    }
    @Test fun newLoginCanResolveDecisionByExactBackendDescriptorWithoutReusingOldChallengeSession() {
        val store=Store();val first=RecoveryJournal(store)
        begin(first,bridge=true,path="/decisions/sign",reference="challenge~request~RELEASE~~descriptor")
        val restored=RecoveryJournal(store)
        restored.decisionEvidence("owner","request","different","approval","ISSUED",false)
        assertEquals(1,restored.state.value.size)
        restored.decisionEvidence("other","request","descriptor","approval","ISSUED",false)
        assertEquals(1,restored.state.value.size)
        restored.decisionEvidence("owner","request","descriptor","approval","ISSUED",false)
        assertTrue(restored.state.value.isEmpty())
    }
    @Test fun pinNeedsActualPinEventBeyondBaselineRatherThanJustChangedCardPolicy() {
        val j=RecoveryJournal(Store());begin(j,bridge=true,path="/change-pin",reference="card~2~1000")
        j.observed("owner","card","pin","3:1000");assertEquals(1,j.state.value.size)
        j.observed("owner","card","pin","2:1100");assertEquals(1,j.state.value.size)
        j.observed("owner","card","pin","3:1100");assertTrue(j.state.value.isEmpty())
    }
    @Test fun reconciledSpendResolvesOnlyTheMatchingOwnersPendingSignWithoutApprovalEvidence() {
        val j=RecoveryJournal(Store());begin(j,bridge=true,path="/decisions/sign",reference="challenge~request~RELEASE~~hash")
        j.reconciledSpend("other","challenge","APPROVAL_SPENT","RECONCILED");assertEquals(1,j.state.value.size)
        j.reconciledSpend("owner","other-challenge","APPROVAL_SPENT","RECONCILED");assertEquals(1,j.state.value.size)
        j.reconciledSpend("owner","challenge","QUOTA_RECEIVED","RECONCILED");assertEquals(1,j.state.value.size)
        j.reconciledSpend("owner","challenge","APPROVAL_SPENT","PENDING");assertEquals(1,j.state.value.size)
        j.reconciledSpend("owner","challenge","APPROVAL_SPENT","RECONCILED");assertTrue(j.state.value.isEmpty())
    }
    @Test fun corruptStoreFailsClosedWithoutErasingExistingData() {
        val store=Store().apply{bytes=byteArrayOf(1,2,3)};val j=RecoveryJournal(store)
        assertFalse(j.available)
        try{begin(j);fail("must not start")}catch(_:IllegalStateException){}
        assertEquals(0,store.writes);assertArrayEquals(byteArrayOf(1,2,3),store.bytes)
    }
    @Test fun failedDurableWriteNeverPublishesAnOperationAsStarted() {
        val store=Store().apply{fail=true};val j=RecoveryJournal(store)
        try{begin(j);fail("must stop before network dispatch")}catch(_:IllegalStateException){}
        assertTrue(j.state.value.isEmpty())
    }
}
