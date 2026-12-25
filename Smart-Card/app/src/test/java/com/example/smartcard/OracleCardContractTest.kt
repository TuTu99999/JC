package com.example.smartcard

import com.example.smartcard.core.network.OracleCardCodec
import com.example.smartcard.data.remote.backend.BackendClient
import com.example.smartcard.data.remote.backend.HttpApprovalApi
import com.example.smartcard.core.network.HttpTransport
import com.example.smartcard.domain.model.*
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class OracleCardContractTest {
    private val api = HttpApprovalApi(BackendClient(HttpTransport()))
    private fun resource(name: String) = javaClass.getResource("/oracle-v3/$name")!!.readText().trim()
    private fun envelope(name: String) = JSONObject(resource("$name.json")).let { row -> JSONObject()
        .put("id", row.getString("id")).put("card_id", row.getString("card_id")).put("expires_at", row.getLong("expires_at"))
        .put("descriptor_hex", resource("$name.hex")) }
    @Test fun allThreeActionsMatchJcBinaryVectorsAndChallengeBinding() {
        for ((name, action) in listOf("release" to "1", "rollback" to "2", "revocation" to "3")) {
            val body = resource("$name.json")
            assertTrue(api.needsNativeDescriptor(body))
            val revoke = if (action == "3") "00000000-0000-0000-0000-00000000000d" else null
            val challenge = api.challenge(body, revoke, envelope(name).toString())
            val native = OracleCardCodec.decision(challenge.nativeDescriptorHex!!)
            assertEquals(JSONObject(body).getString("descriptor_hash"), native.hash)
            assertEquals(action, native.fields["action"])
            assertEquals("Tiếng Việt 2", native.fields["version_name"])
            assertEquals(1890086400L, challenge.approvalExpiresAt)
            assertEquals(1890000300L, challenge.expiresAt)
        }
    }
    @Test fun nativeChallengeCannotFallBackToUncheckedJson() {
        assertThrows(IllegalArgumentException::class.java) { api.challenge(resource("release.json")) }
        val different = envelope("release").put("card_id", "other")
        assertThrows(IllegalArgumentException::class.java) { api.challenge(resource("release.json"), nativeBody = different.toString()) }
        val tampered = JSONObject(resource("release.json"))
        tampered.getJSONObject("descriptor").put("artifact_sha256", "00".repeat(32))
        assertThrows(IllegalArgumentException::class.java) { api.challenge(tampered.toString(), nativeBody = envelope("release").toString()) }
    }
    @Test fun nativeContextHashActionAndDeviceCannotChange() {
        for ((field, value) in listOf("device_id" to "other", "comparison_version" to "56".repeat(32), "policy_hash" to "67".repeat(32), "action" to "ROLLBACK")) {
            val row = JSONObject(resource("release.json")); row.getJSONObject("descriptor").put(field, value)
            assertThrows(IllegalArgumentException::class.java) { api.challenge(row.toString(), nativeBody = envelope("release").toString()) }
        }
    }
    @Test fun receiptPreservesUint64AndBindsProofCounterSignatureAndQuota() {
        for (name in listOf("release", "rollback", "revocation")) {
            val hex = resource("$name-receipt.hex")
            val receipt = OracleCardCodec.decisionReceipt(hex)
            assertEquals("18446744073709551615", receipt.counter)
            val proof = mapOf("sign_counter" to receipt.counter, "signature_hex" to receipt.signature, "receipt_hex" to hex)
            assertTrue(BackendEvidenceRules.valid(BackendAction.COMPLETE_DECISION, proof))
            assertFalse(BackendEvidenceRules.valid(BackendAction.COMPLETE_DECISION, proof + ("sign_counter" to "1")))
            assertFalse(BackendEvidenceRules.valid(BackendAction.COMPLETE_DECISION, proof + ("signature_hex" to "cd".repeat(64))))
            assertFalse(BackendEvidenceRules.valid(BackendAction.COMPLETE_DECISION, proof + ("quota_receipt" to emptyMap<String, Any>())))
        }
    }
    @Test fun malformedOrderingTruncationAndUnknownFieldsAreRejected() {
        val hex = resource("release.hex")
        for (bad in listOf("0002" + hex.drop(4), hex.dropLast(2), hex + "00200000", "zz", "0")) {
            assertTrue(runCatching { OracleCardCodec.decision(bad) }.isFailure)
        }
        val receipt = resource("release-receipt.hex")
        assertTrue(runCatching { OracleCardCodec.decisionReceipt(receipt.dropLast(2)) }.isFailure)
    }
    @Test fun profileUsesUtf8ByteLimitsAndImmutableEmployeeCodeCapacity() {
        val profile = NativeCardProfile("Tên", "NV001", "a@b.vn", "Phòng", "Người duyệt")
        assertTrue(profile.valid())
        assertFalse(profile.copy(displayName = "ế".repeat(43)).valid())
        assertFalse(profile.copy(employeeCode = "a".repeat(65)).valid())
        assertFalse(profile.copy(jobTitle = "line\nbreak").valid())
        assertTrue(profile.copy(displayName = "a".repeat(128)).valid())
    }
}
