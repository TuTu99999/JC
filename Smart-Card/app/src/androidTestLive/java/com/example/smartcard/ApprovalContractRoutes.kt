package com.example.smartcard

import com.example.smartcard.core.network.CanonicalJson
import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest
import java.util.UUID
import java.util.concurrent.CopyOnWriteArrayList

/** Proposed minimal bridge response flags are a fixture, not evidence of Oracle/PCSC compatibility. */
class ApprovalContractRoutes(private val releases: ReleaseContractRoutes) {
    val approvals = CopyOnWriteArrayList<JSONObject>()
    val challenges = CopyOnWriteArrayList<JSONObject>()
    @Volatile var version = "c".repeat(64)
    @Volatile var warnings = listOf("PERMISSIONS_ADDED")
    @Volatile var badChallengeHash = false
    @Volatile var challengeTtl = 300L
    @Volatile var unlimitedSigning = true
    @Volatile var backendAccepts = true
    @Volatile var dropSignReply = false
    @Volatile var dropPinReply = false
    @Volatile var authenticated = false
    @Volatile var signatureValid = true
    @Volatile var hashValid = true
    @Volatile var permitted = false
    @Volatile var pinCalls = 0
    @Volatile var signCalls = 0
    @Volatile var nextChallengeCode: String? = null
    private val keys = mutableMapOf<String, JSONObject>()
    private val secretPairing = "fixture-pairing"
    private fun now() = System.currentTimeMillis() / 1000
    @Synchronized fun handle(rawPath: String, method: String, user: String, headers: Map<String, String>, bytes: ByteArray): ReleaseContractRoutes.Reply? {
        val path = rawPath.substringBefore('?')
        val bridgePaths = setOf("/connect", "/disconnect", "/session", "/capabilities", "/verify-pin", "/decisions/sign")
        if (path == "/health") return reply(JSONObject().put("ready", true))
        if (path in bridgePaths) {
            if (headers["x-bridge-token"] != secretPairing) return failure(401, "BRIDGE_PAIRING_REQUIRED")
            if (!headers["authorization"].orEmpty().startsWith("Bearer fixture-")) return failure(401, "AUTH_INVALID")
            val body = if (method == "POST") JSONObject(bytes.toString(Charsets.UTF_8)) else null
            return when (path) {
                "/connect" -> { require(body!!.getString("reader") == "Test Reader"); authenticated = false; reply(JSONObject()) }
                "/disconnect" -> { authenticated = false; reply(JSONObject()) }
                "/session" -> reply(JSONObject().put("backend_authenticated", authenticated))
                "/capabilities" -> reply(JSONObject().put("quota_supported", unlimitedSigning))
                "/verify-pin" -> {
                    pinCalls++
                    if (dropPinReply) { dropPinReply = false; return ReleaseContractRoutes.Reply(body = "", drop = true) }
                    if (body!!.getString("pin") != "123456") failure(409, "PIN_INVALID")
                    else { authenticated = true; reply(JSONObject().put("verified", true).put("pin_change_required", false)) }
                }
                else -> {
                    signCalls++
                    require(authenticated)
                    if (body!!.getString("pin") != "123456") return failure(409, "PIN_INVALID")
                    val challenge = challenges.single { it.getString("id") == body.getString("challenge_id") }
                    if (backendAccepts && challenge.isNull("completed_at")) {
                        challenge.put("completed_at", now())
                        if (challenge.getString("action") == "REVOKE_APPROVAL") {
                            approvals.single { it.getString("id") == challenge.getString("fixture_revoke_id") }.put("status", "REVOKED")
                        } else {
                            approvals.add(approval(challenge, user))
                            releases.rows.single { it.getString("id") == challenge.getString("request_id") }.apply {
                                put("status", "PARTIALLY_APPROVED"); put("signed_approver_ids", JSONArray(listOf(user)))
                            }
                        }
                    }
                    if (dropSignReply) { dropSignReply = false; ReleaseContractRoutes.Reply(body = "", drop = true) }
                    else reply(JSONObject().put("backend_accepted", backendAccepts).put("receipt", JSONObject()))
                }
            }
        }
        if (path == "/cards") return reply(JSONArray(listOf(card(user))))
        if (path.startsWith("/signing-challenges/")) {
            return reply(challenges.single { it.getString("id") == path.substringAfterLast('/') })
        }
        if (path.startsWith("/approvals/") && path.endsWith("/revocation-challenges")) {
            val approval = approvals.single { it.getString("id") == path.split('/')[2] }
            return createChallenge(approval.getString("request_id"), user, headers, bytes, approval.getString("id"))
        }
        if (path.startsWith("/approvals/") && method == "GET") return reply(approvals.single { it.getString("id") == path.substringAfterLast('/') })
        val tokens = path.split('/')
        if (tokens.size >= 4 && tokens[1] == "release-requests") {
            val id = tokens[2]; val row = releases.rows.find { it.getString("id") == id } ?: return failure(404, "NOT_FOUND")
            return when (tokens[3]) {
                "comparison" -> reply(comparison(row))
                "approvals" -> reply(JSONArray(approvals.filter { it.getString("request_id") == id }))
                "approval-group" -> reply(group(row))
                "verification" -> reply(verification(row))
                "signing-challenges" -> createChallenge(id, user, headers, bytes, null)
                else -> null
            }
        }
        if (path.startsWith("/v2/release-requests/") && path.endsWith("/signing-challenges")) return createChallenge(tokens[3], user, headers, bytes, null)
        return null
    }
    private fun createChallenge(id: String, user: String, headers: Map<String, String>, bytes: ByteArray, revoke: String?): ReleaseContractRoutes.Reply {
        nextChallengeCode?.let { nextChallengeCode = null; return failure(409, it) }
        val body = JSONObject(bytes.toString(Charsets.UTF_8)); val row = releases.rows.single { it.getString("id") == id }
        val key = headers["idempotency-key"]!!
        keys[key]?.let { return reply(it) }
        if (revoke == null && (body.getString("comparison_version") != version || !body.getBoolean("comparison_ack"))) return failure(409, "COMPARISON_STALE")
        val cardId = "card-$user"; require(body.getString("card_id") == cardId)
        val challengeId = UUID.randomUUID().toString(); val art = artifact(row.getString("project_id"))
        val data = linkedMapOf<String, Any?>("domain" to "releasepass.decision.v1", "action" to if (revoke == null) row.getString("action") else "REVOKE_APPROVAL",
            "challenge_id" to challengeId, "nonce" to "d".repeat(64), "request_id" to id, "revision" to row.getInt("revision"),
            "project_id" to row.getString("project_id"), "environment_id" to row.getString("environment_id"), "device_id" to row.getString("device_id"),
            "artifact_id" to row.getString("artifact_id"), "artifact_sha256" to art.getString("sha256"), "package_name" to art.getString("package_name"),
            "version_code" to art.getString("version_code"), "certificate_sha256" to art.getString("certificate_sha256"), "base_deployment_id" to null,
            "approver_user_id" to user, "card_id" to cardId, "key_version" to 1, "expires_at" to now() + challengeTtl)
        if (revoke == null) { data["comparison_version"] = version; data["approval_group_id"] = "group-$id"; data["policy_hash"] = "e".repeat(64) }
        val descriptor = JSONObject(); data.forEach { (k, v) -> descriptor.put(k, v ?: JSONObject.NULL) }
        val hash = MessageDigest.getInstance("SHA-256").digest(CanonicalJson.encode(data).toByteArray()).joinToString("") { "%02x".format(it) }
        val challenge = JSONObject().put("id", challengeId).put("request_id", id).put("revision", row.getInt("revision")).put("action", data["action"])
            .put("card_id", cardId).put("key_version", 1).put("descriptor", descriptor).put("descriptor_hash", if (badChallengeHash) "0".repeat(64) else hash)
            .put("expires_at", data["expires_at"]).put("completed_at", JSONObject.NULL)
        if (revoke != null) challenge.put("fixture_revoke_id", revoke)
        challenges.add(challenge); keys[key] = challenge
        return reply(challenge)
    }
    private fun comparison(row: JSONObject) = JSONObject().put("base_deployment_id", JSONObject.NULL).put("baseline", JSONObject.NULL)
        .put("proposed", artifact(row.getString("project_id"))).put("permissions_added", JSONArray(listOf("android.permission.CAMERA")))
        .put("permissions_removed", JSONArray()).put("policy_warnings", JSONArray(warnings)).put("comparison_version", version)
    private fun group(row: JSONObject) = JSONObject().put("policy_hash", "e".repeat(64)).put("id", "group-${row.getString("id")}").put("request_id", row.getString("id"))
        .put("revision", row.getInt("revision")).put("required_count", 2).put("signed_count", approvals.count { it.getString("request_id") == row.getString("id") && it.getString("status") == "ISSUED" })
        .put("status", if (permitted && row.getString("status") == "APPROVED") "APPROVED" else "PENDING").put("effective", permitted).put("effective_reasons", JSONArray()).put("members", JSONArray(row.getJSONArray("approver_ids").let { ids -> (0 until ids.length()).map { index ->
            val user = ids.getString(index); val approval = approvals.lastOrNull { it.getString("request_id") == row.getString("id") && it.getString("approver_id") == user }
            JSONObject().put("approver_id", user).put("approval_id", approval?.getString("id") ?: JSONObject.NULL).put("expires_at", approval?.getLong("expires_at") ?: JSONObject.NULL)
        } }))
    private fun verification(row: JSONObject): JSONObject {
        val data = JSONObject()
        for (name in listOf("signature_valid", "descriptor_matches_request", "artifact_hash_valid", "quorum_met", "card_key_pin_valid", "approval_status", "project_frozen")) {
            val ok = when (name) { "signature_valid" -> signatureValid; "artifact_hash_valid" -> hashValid; "approval_status", "quorum_met" -> permitted; else -> true }
            data.put(name, JSONObject().put("ok", ok).put("reason", if (ok) JSONObject.NULL else "Fixture check did not pass"))
        }
        return data.put("checked_at", now()).put("can_deploy", permitted && signatureValid && hashValid).put("evidence", JSONArray())
    }
    private fun artifact(project: String) = JSONObject().put("id", "$project-apk").put("project_id", project).put("package_name", "com.releasepass.$project")
        .put("version_name", "2.0").put("version_code", "20").put("sha256", "a".repeat(64)).put("certificate_sha256", "b".repeat(64))
        .put("size", 1024).put("permissions", JSONArray(listOf("android.permission.CAMERA"))).put("min_sdk", 26).put("target_sdk", 35)
    private fun card(user: String) = JSONObject().put("id", "card-$user").put("owner_id", user).put("status", "ACTIVE").put("key_version", 1)
        .put("fingerprint", "f".repeat(64)).put("key_status", "VALID").put("pin_status", "VALID").put("last_sign_counter", "0")
    private fun approval(challenge: JSONObject, user: String) = JSONObject().put("id", "approval-${approvals.size}").put("request_id", challenge.getString("request_id"))
        .put("revision", challenge.getInt("revision")).put("approver_id", user).put("card_id", challenge.getString("card_id")).put("key_version", 1)
        .put("descriptor_hash", challenge.getString("descriptor_hash")).put("sign_counter", "1").put("status", "ISSUED").put("expires_at", now() + 3600)
        .put("effective", false).put("effective_reasons", JSONArray(listOf("QUORUM_NOT_MET")))
    private fun reply(body: Any) = ReleaseContractRoutes.Reply(body = body.toString())
    private fun failure(status: Int, code: String) = ReleaseContractRoutes.Reply(status, JSONObject().put("error", JSONObject().put("code", code)).toString())
}
