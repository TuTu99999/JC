package com.example.smartcard

import com.example.smartcard.domain.model.*
import org.junit.Assert.*
import org.junit.Test

class BackendEvidenceRulesTest {
    private val signature="ab".repeat(64)
    private val signed=mapOf<String,Any?>("key_version" to 1,"sign_counter" to "18446744073709551615","signature_hex" to signature)
    private val receipt=signed+mapOf("operation_id" to "challenge","balance_before" to "9","balance_after" to "8")
    @Test fun countersAreDecimalStringsWithoutPrecisionLossOrLeadingZeros() {
        assertTrue(BackendEvidenceRules.valid(BackendAction.PIN_EVENT,signed))
        listOf<Any?>("18446744073709551616","01","-1",1,1.0,null).forEach {
            assertFalse("Invalid counter $it",BackendEvidenceRules.valid(BackendAction.PIN_EVENT,signed+("sign_counter" to it)))
        }
    }
    @Test fun keyVersionAndSignatureMustHaveExactServerShape() {
        listOf<Any?>(0,-1,"1",1.0).forEach { assertFalse(BackendEvidenceRules.valid(BackendAction.PIN_EVENT,signed+("key_version" to it))) }
        listOf("ab","zz".repeat(64),"ab".repeat(81)).forEach { assertFalse(BackendEvidenceRules.valid(BackendAction.PIN_EVENT,signed+("signature_hex" to it))) }
    }
    @Test fun enrollmentAcceptsOnlyUncompressedPublicKeyAndProofSignature() {
        val proof=mapOf("public_key_hex" to "04"+"ab".repeat(64),"proof_signature_hex" to signature)
        assertTrue(BackendEvidenceRules.valid(BackendAction.FINISH_ENROLLMENT,proof))
        assertFalse(BackendEvidenceRules.valid(BackendAction.FINISH_ENROLLMENT,proof+("public_key_hex" to "02"+"ab".repeat(32))))
        assertFalse(BackendEvidenceRules.valid(BackendAction.FINISH_ENROLLMENT,proof+("pin" to "123456")))
    }
    @Test fun sensitiveAndUnknownFieldsAreRejectedAtEveryDepth() {
        listOf("pin","password","token","private_key_hex","unexpected").forEach {
            assertFalse(BackendEvidenceRules.valid(BackendAction.PIN_EVENT,signed+(it to "secret")))
            assertFalse(BackendEvidenceRules.valid(BackendAction.COMPLETE_DECISION,mapOf("sign_counter" to signed["sign_counter"],"signature_hex" to signature,"quota_receipt" to (receipt+(it to "secret")))))
        }
    }
    @Test fun archiveHasOneToThirtyTwoStrictBoundReceipts() {
        val item=signed+("descriptor_hash" to "ab".repeat(32))
        assertTrue(BackendEvidenceRules.valid(BackendAction.ARCHIVE_RECEIPTS,mapOf("receipts" to List(32){item})))
        assertFalse(BackendEvidenceRules.valid(BackendAction.ARCHIVE_RECEIPTS,mapOf("receipts" to emptyList<Any>())))
        assertFalse(BackendEvidenceRules.valid(BackendAction.ARCHIVE_RECEIPTS,mapOf("receipts" to List(33){item})))
        assertFalse(BackendEvidenceRules.valid(BackendAction.ARCHIVE_RECEIPTS,mapOf("receipts" to listOf(item+("descriptor_hash" to "short")))))
    }
    @Test fun quotaProofBindsOperationAndCardAndKeepsBalancesAsUint64Strings() {
        assertTrue(BackendEvidenceRules.valid(BackendAction.RECONCILE_SPEND,receipt))
        assertFalse(BackendEvidenceRules.valid(BackendAction.COMPLETE_GRANT,receipt))
        assertTrue(BackendEvidenceRules.valid(BackendAction.COMPLETE_GRANT,receipt+("card_id" to "card")))
        assertFalse(BackendEvidenceRules.valid(BackendAction.RECONCILE_SPEND,receipt+("operation_id" to "")))
        assertFalse(BackendEvidenceRules.valid(BackendAction.RECONCILE_SPEND,receipt+("balance_after" to 8)))
        assertFalse(BackendEvidenceRules.valid(BackendAction.RECONCILE_SPEND,receipt+("balance_before" to "18446744073709551616")))
    }
    @Test fun decisionAndQuotaCountersMustMatchAndQuotaReceiptMayBeNullForRevocation() {
        val decision=mapOf("sign_counter" to signed["sign_counter"],"signature_hex" to signature)
        assertTrue(BackendEvidenceRules.valid(BackendAction.COMPLETE_DECISION,decision+("quota_receipt" to receipt)))
        assertTrue(BackendEvidenceRules.valid(BackendAction.COMPLETE_DECISION,decision+("quota_receipt" to null)))
        assertFalse(BackendEvidenceRules.valid(BackendAction.COMPLETE_DECISION,decision+("quota_receipt" to receipt+("sign_counter" to "1"))))
    }
    @Test fun revocationSyncRequiresExpectedVersionAndDoesNotAcceptSigningCounter() {
        val proof=mapOf("expected_version" to 3,"key_version" to 1,"signature_hex" to signature)
        assertTrue(BackendEvidenceRules.valid(BackendAction.REVOCATION_SYNC,proof))
        assertFalse(BackendEvidenceRules.valid(BackendAction.REVOCATION_SYNC,proof+("expected_version" to 0)))
        assertFalse(BackendEvidenceRules.valid(BackendAction.REVOCATION_SYNC,proof+("sign_counter" to "1")))
        assertFalse(BackendEvidenceRules.valid(BackendAction.CREATE_RUNNER,proof))
    }
}
