package com.example.smartcard.data.remote.backend

import com.example.smartcard.core.network.CanonicalJson
import com.example.smartcard.core.network.OracleCardCodec
import com.example.smartcard.domain.model.*
import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest

private fun JSONArray.texts() = (0 until length()).map { getString(it) }
private fun JSONObject.optional(key: String) = if (isNull(key)) null else getString(key)
private fun JSONObject.epoch(key: String) = if (isNull(key)) null else getLong(key)
private fun jsonValue(value: Any?): Any? = when (value) {
    null, JSONObject.NULL -> null
    is JSONObject -> value.keys().asSequence().associateWith { jsonValue(value.get(it)) }
    is JSONArray -> (0 until value.length()).map { jsonValue(value.get(it)) }
    else -> value
}
private fun digest(json: JSONObject) = MessageDigest.getInstance("SHA-256").digest(CanonicalJson.encode(jsonValue(json)).toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it) }
class HttpApprovalApi(private val client: BackendClient) {
    suspend fun get(server: String, token: String, path: String) = client.call(server, path, token = token)
    suspend fun post(server: String, token: String, path: String, body: JSONObject, key: String) =
        client.call(server, path, "POST", token, body.toString(), key)
    fun comparison(body: String): ApkComparison = JSONObject(body).let { json ->
        ApkComparison(json.optional("base_deployment_id"), json.optJSONObject("baseline")?.let { ArtifactDto(it).toDomain() },
            ArtifactDto(json.getJSONObject("proposed")).toDomain(), json.getJSONArray("permissions_added").texts(),
            json.getJSONArray("permissions_removed").texts(), json.getJSONArray("policy_warnings").texts(), json.getString("comparison_version"))
    }
    fun approvals(body: String): List<ApprovalRecord> = JSONArray(body).let { rows -> (0 until rows.length()).map { approval(rows.getJSONObject(it)) } }
    fun approval(row: JSONObject) = ApprovalRecord(row.getString("id"), row.getString("request_id"), row.getInt("revision"),
        row.getString("approver_id"), row.getString("card_id"), row.getInt("key_version"), row.getString("descriptor_hash"),
        row.getString("sign_counter"), row.getString("status"), row.getLong("expires_at"), row.getBoolean("effective"), row.getJSONArray("effective_reasons").texts(), row.optLong("issued_at", 0))
    fun group(body: String): ApprovalGroup = JSONObject(body).let { row ->
        ApprovalGroup(row.getString("id"), row.getString("request_id"), row.getInt("revision"), row.getInt("required_count"),
            row.getInt("signed_count"), row.getString("status"), row.getBoolean("effective"), row.getJSONArray("effective_reasons").texts(),
            row.getJSONArray("members").let { members -> (0 until members.length()).map { members.getJSONObject(it).let {
                ApprovalMember(it.getString("approver_id"), it.optional("approval_id"), it.epoch("expires_at"))
            } } }, row.getString("policy_hash"))
    }
    fun verification(body: String): ReleaseVerification = JSONObject(body).let { row ->
        ReleaseVerification(listOf("signature_valid", "descriptor_matches_request", "artifact_hash_valid", "quorum_met", "card_key_pin_valid", "approval_status", "project_frozen").map { name ->
            row.getJSONObject(name).let { VerificationCheck(name, it.getBoolean("ok"), it.optional("reason")) }
        }, row.getLong("checked_at"), row.getBoolean("can_deploy"), row.getJSONArray("evidence").let { evidence -> (0 until evidence.length()).map { index ->
            evidence.getJSONObject(index).let { SignatureEvidence(it.getJSONObject("descriptor").toString(2), it.getString("descriptor_hash"),
                it.getString("artifact_sha256"), it.getInt("key_version"), it.getString("fingerprint"), it.getString("sign_counter"), it.getString("signature_hex")) }
        } })
    }
    fun cards(body: String): List<RegisteredCard> = JSONArray(body).let { rows -> (0 until rows.length()).map { rows.getJSONObject(it).let { row ->
        RegisteredCard(row.getString("id"), row.getString("owner_id"), row.getString("status"), row.getInt("key_version"),
            row.getString("fingerprint"), row.getString("key_status"), row.getString("pin_status"), row.getString("last_sign_counter"))
    } } }
    fun needsNativeDescriptor(body: String): Boolean = JSONObject(body).let { digest(it.getJSONObject("descriptor")) != it.getString("descriptor_hash").lowercase() }
    fun challenge(body: String, revokeId: String? = null, nativeBody: String? = null): DecisionChallenge = JSONObject(body).let { row ->
        val descriptor = row.getJSONObject("descriptor")
        val native = nativeBody?.let { value ->
            val envelope = JSONObject(value)
            require(envelope.getString("id") == row.getString("id") && envelope.getString("card_id") == row.getString("card_id") && envelope.getLong("expires_at") == row.getLong("expires_at"))
            OracleCardCodec.decision(envelope.getString("descriptor_hex")).also { decision ->
                require(decision.hash.equals(row.getString("descriptor_hash"), true))
                val aliases = mapOf("target_device_id" to "device_id", "approver_id" to "approver_user_id", "apk_sha256" to "artifact_sha256", "apk_certificate_sha256" to "certificate_sha256")
                for (name in listOf("challenge_id", "nonce", "request_id", "revision", "project_id", "environment_id", "target_device_id", "artifact_id", "apk_sha256", "package_name", "version_code", "apk_certificate_sha256", "approver_id", "card_id", "key_version"))
                    require(decision.fields.getValue(name) == descriptor.get(aliases[name] ?: name).toString())
                require(decision.fields["action"] == mapOf("RELEASE" to "1", "ROLLBACK" to "2", "REVOKE_APPROVAL" to "3")[row.getString("action")])
                if (!descriptor.isNull("comparison_version")) require(decision.fields["comparison_hash"] == descriptor.getString("comparison_version"))
                if (!descriptor.isNull("approval_group_id")) require(decision.fields["approval_group_id"] == descriptor.getString("approval_group_id") && decision.fields["policy_hash"] == descriptor.getString("policy_hash"))
                else {
                    require(decision.fields["approval_group_id"] == row.getString("id") && decision.fields["required_approvals"] == "1")
                    val policy = "ReleasePass/single-policy/v3:${descriptor.getString("project_id")}:${descriptor.getString("environment_id")}"
                    require(decision.fields["policy_hash"] == OracleCardCodec.hash(policy.toByteArray(Charsets.UTF_8)))
                }
                if (row.getString("action") == "ROLLBACK") require(decision.fields["from_deployment_id"] == descriptor.getString("base_deployment_id"))
                if (row.getString("action") == "REVOKE_APPROVAL") {
                    if (revokeId != null) require(decision.fields["approval_to_revoke_id"] == revokeId)
                    require(decision.fields["comparison_hash"] == OracleCardCodec.hash(decision.fields.getValue("approval_to_revoke_id").toByteArray(Charsets.UTF_8)))
                }
            }
        }
        require(native != null || digest(descriptor).equals(row.getString("descriptor_hash"), true))
        require(descriptor.getString("domain") == "releasepass.decision.v1")
        require(descriptor.getString("challenge_id") == row.getString("id") && descriptor.getString("request_id") == row.getString("request_id"))
        require(descriptor.getInt("revision") == row.getInt("revision") && descriptor.getString("action") == row.getString("action"))
        require(descriptor.getString("card_id") == row.getString("card_id") && descriptor.getInt("key_version") == row.getInt("key_version"))
        require(descriptor.getLong("expires_at") == row.getLong("expires_at"))
        DecisionChallenge(row.getString("id"), row.getString("request_id"), row.getInt("revision"), row.getString("action"),
            row.getString("card_id"), row.getInt("key_version"), descriptor.toString(2), row.getString("descriptor_hash"),
            row.getLong("expires_at"), row.epoch("completed_at"), revokeId, native?.hex, native?.expiresAt)
    }
}
