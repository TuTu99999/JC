package com.example.smartcard.data

import com.example.smartcard.core.network.HttpTransport
import java.io.File
import java.net.URI
import java.net.URLDecoder
import org.json.JSONArray
import org.json.JSONObject

/** Offline, read-only dataset. Both network entry points are overridden without an HTTP fallback. */
internal class PreviewTransport(catalog: String) : HttpTransport() {
    private val data = JSONObject(catalog)
    private val project = "preview-project"
    private val account = "preview-admin"
    private fun now() = System.currentTimeMillis() / 1000
    private fun obj(vararg fields: Pair<String, Any?>) = JSONObject().apply {
        fields.forEach { (key, value) -> put(key, value ?: JSONObject.NULL) }
    }
    private fun rows(name: String) = data.getJSONArray(name)
    private fun JSONArray.objects() = (0 until length()).map { getJSONObject(it) }
    private fun find(name: String, id: String) = rows(name).objects().find { it.optString("id") == id }
    private fun result(value: Any, status: Int = 200) = Response(status, value.toString(), "preview-offline", null)
    private fun error(code: String, status: Int = 409) = result(obj("error" to obj("code" to code, "field_errors" to JSONArray())), status)
    private fun page(items: List<JSONObject>, offset: Int = 0, limit: Int = 30) = obj(
        "items" to JSONArray(items.drop(offset).take(limit)), "offset" to offset, "limit" to limit, "total" to items.size
    )
    override suspend fun download(server: String, path: String, token: String, file: File, maxBytes: Long): Response = error("PREVIEW_READ_ONLY")

    override suspend fun request(server: String, path: String, method: String, token: String?, body: String?,
        idempotencyKey: String?, upload: File?, bridgePairing: String?, binary: ByteArray?, contentType: String): Response {
        when (PreviewAccess.operation(server, path, method, token)) {
            PreviewOperation.LOGIN -> return result(obj("token" to PreviewAccess.TOKEN, "expires_at" to now() + 86400))
            PreviewOperation.LOGOUT -> return result(obj("ok" to true))
            PreviewOperation.HEALTH -> return result(obj("status" to "ok"))
            PreviewOperation.DENIED -> return error("PREVIEW_READ_ONLY")
            PreviewOperation.UNAUTHENTICATED -> return error("AUTH_INVALID", 401)
            PreviewOperation.READ -> Unit
        }
        val uri = URI(path)
        val route = uri.path
        val parts = route.trim('/').split('/')
        val query = uri.rawQuery.orEmpty().split('&').filter { it.contains('=') }.associate {
            val pair = it.split('=', limit = 2)
            URLDecoder.decode(pair[0], "UTF-8") to URLDecoder.decode(pair[1], "UTF-8")
        }
        val value: Any? = when {
            route == "/me" -> JSONObject(find("users", account)!!.toString()).put("memberships", JSONArray(
                listOf("DEVELOPER", "APPROVER").map { obj("project_id" to project, "project_name" to "Atlas Mobile", "role" to it) }
            ))
            route == "/projects" -> rows("projects")
            route == "/users" -> rows("users")
            route == "/cards" -> rows("cards")
            route in setOf("/cards/key-notices", "/cards/pin-notices") -> JSONArray()
            route == "/runners" -> rows("runners")
            route == "/me/profile" -> data.getJSONObject("profile")
            route == "/me/profile/photo" -> null
            route == "/me/quota-grants" -> rows("grants")
            route == "/me/quota" -> data.getJSONObject("quota")
            route == "/quota-reconciliation" -> obj("reconciliation_required" to false, "version" to 1)
            route == "/me/receipt-archives" -> page(rows("receipts").objects(), query["offset"]?.toIntOrNull() ?: 0, query["limit"]?.toIntOrNull() ?: 30)
            route == "/artifacts" -> rows("artifacts")
            parts.first() == "artifacts" && parts.size == 2 -> find("artifacts", parts[1])
            route == "/release-requests" -> rows("requests")
            parts.first() == "release-requests" -> release(parts)
            parts.first() == "approvals" && parts.size == 2 -> find("approvals", parts[1])
            parts.first() == "projects" && parts.getOrNull(1) == project -> when(parts.getOrNull(2)) {
                "artifacts" -> JSONArray(rows("artifacts").objects().drop(query["offset"]?.toIntOrNull() ?: 0).take(query["limit"]?.toIntOrNull() ?: 100))
                "work-summary" -> obj("assigned_to_me_pending" to 1,"my_requests_by_status" to obj("DRAFT" to 1),"deployments" to obj("started" to 0,"unknown" to 0),"card_warnings" to obj("key" to 0,"pin" to 0))
                "members" -> rows("members")
                "environments" -> rows("environments")
                "apk-policy" -> obj("package_name" to "com.atlas.mobile", "certificate_sha256" to "a".repeat(64), "version" to 1)
                "approval-policy" -> obj("project_id" to project, "policy_version" to 1, "environments" to JSONArray(listOf(obj("environment_id" to "preview-production", "required_approvals" to 2))))
                "release-control" -> obj("project_id" to project, "frozen" to false, "version" to 1, "reason" to null, "changed_by" to null, "changed_by_username" to null, "changed_at" to null)
                "history" -> obj("requests" to rows("requests"), "approvals" to rows("approvals"), "deployments" to rows("deployments"), "revocations" to JSONArray())
                "quota-transactions" -> ledger(query, public = true)
                else -> null
            }
            parts.first() == "environments" && parts.getOrNull(1) == "preview-production" && parts.getOrNull(2) == "devices" -> rows("devices")
            parts.first() == "cards" && parts.getOrNull(1) == "preview-card" -> when(parts.getOrNull(2)) {
                null -> find("cards", "preview-card")
                "quota" -> data.getJSONObject("quota")
                "quota-grants" -> obj("items" to JSONArray(rows("grants").objects().filter { query["status"] == null || it.getString("status") == query["status"] }), "next_cursor" to null)
                "quota-transactions" -> ledger(query)
                "receipt-archives" -> page(rows("receipts").objects(), query["offset"]?.toIntOrNull() ?: 0, query["limit"]?.toIntOrNull() ?: 30)
                "keys" -> JSONArray(listOf(obj("card_id" to "preview-card", "key_version" to 1, "public_key_hex" to "04" + "0".repeat(128), "fingerprint" to "a".repeat(64), "valid_from" to now() - 86400, "expires_at" to 4102444800L)))
                else -> null
            }
            route == "/me/quota-transactions" -> ledger(query)
            route == "/devices/preview-device/deployments" -> obj("current_deployment_id" to "preview-job-current", "jobs" to rows("deployments"))
            parts.first() == "deployments" && parts.size == 2 -> find("deployments", parts[1])
            route == "/audit-events" -> rows("audit")
            else -> null
        }
        return value?.let { result(it) } ?: error("NOT_FOUND", 404)
    }
    private fun ledger(query: Map<String, String>, public: Boolean = false): JSONObject {
        val items = rows("transactions").objects().filter {
            (query["card_id"] == null || it.getString("card_id") == query["card_id"]) &&
            (query["type"] == null || it.getString("type") == query["type"]) &&
            (query["status"] == null || it.getString("status") == query["status"]) &&
            (query["from"]?.toLongOrNull()?.let { from -> it.getLong("created_at") >= from } ?: true) &&
            (query["to"]?.toLongOrNull()?.let { to -> it.getLong("created_at") <= to } ?: true)
        }.map { JSONObject(it.toString()).apply { if (public) { remove("balance_before"); remove("balance_after") } } }
        return obj("items" to JSONArray(items), "next_cursor" to null)
    }
    private fun release(parts: List<String>): Any? {
        val release = parts.getOrNull(1)?.let { find("requests", it) } ?: return null
        val approvals = rows("approvals").objects().filter { it.getString("request_id") == release.getString("id") }
        val group = release.getJSONObject("approval_group")
        return when(parts.getOrNull(2)) {
            null -> release
            "approvals" -> JSONArray(approvals)
            "comparison" -> obj("base_deployment_id" to release.opt("base_deployment_id"), "baseline" to find("artifacts", "preview-apk-1"),
                "proposed" to find("artifacts", release.getString("artifact_id")), "permissions_added" to JSONArray(listOf("android.permission.POST_NOTIFICATIONS")),
                "permissions_removed" to JSONArray(), "policy_warnings" to JSONArray(listOf("PERMISSIONS_ADDED")), "comparison_version" to "c".repeat(64))
            "approval-group" -> JSONObject(group.toString()).put("request_id", release.getString("id")).put("revision", 1)
                .put("policy_hash", "d".repeat(64)).put("effective_reasons", JSONArray()).put("members", JSONArray(
                    release.getJSONArray("approver_ids").let { users -> (0 until users.length()).map { i ->
                        val user = users.getString(i);val approval = approvals.find { it.getString("approver_id") == user }
                        obj("approver_id" to user, "approval_id" to approval?.getString("id"), "expires_at" to approval?.getLong("expires_at"))
                    } }
                ))
            "verification" -> obj("checked_at" to now(), "can_deploy" to group.getBoolean("effective"), "evidence" to JSONArray()).apply {
                for (check in listOf("signature_valid", "descriptor_matches_request", "artifact_hash_valid", "quorum_met", "card_key_pin_valid", "approval_status", "project_frozen"))
                    put(check, obj("ok" to (check != "quorum_met" || group.getBoolean("effective")), "reason" to null))
            }
            else -> null
        }
    }
}
