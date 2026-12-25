package com.example.smartcard

import com.example.smartcard.domain.model.QuotaAmounts
import org.json.JSONArray
import org.json.JSONObject
import java.net.URLDecoder
import java.util.UUID
import java.util.concurrent.CopyOnWriteArrayList

/** Stateful backend fixture; never grants signing uses locally or invokes a simulated card. */
class QuotaContractRoutes {
    data class Write(val path: String, val key: String, val body: String)
    val grants = CopyOnWriteArrayList<JSONObject>()
    val transactions = CopyOnWriteArrayList<JSONObject>()
    val writes = CopyOnWriteArrayList<Write>()
    val queries = CopyOnWriteArrayList<String>()
    @Volatile var alphaBalance = "18446744073709551615"
    @Volatile var reconciliation = false
    @Volatile var dropCreateReply = false
    @Volatile var dropCancelReply = false
    @Volatile var nextStatus = 200
    @Volatile var repeatCursor = false
    private val cached = mutableMapOf<String, Pair<String, ReleaseContractRoutes.Reply>>()
    private fun now() = System.currentTimeMillis() / 1000
    @Synchronized fun handle(raw: String, method: String, user: String, headers: Map<String, String>, bytes: ByteArray): ReleaseContractRoutes.Reply? {
        val path = raw.substringBefore('?'); val parts = path.split('/')
        val query = raw.substringAfter('?', "").split('&').filter { '=' in it }.associate { URLDecoder.decode(it.substringBefore('='), "UTF-8") to URLDecoder.decode(it.substringAfter('='), "UTF-8") }
        if (path == "/cards" && method == "GET") return reply(JSONArray(if (user == "admin") listOf(card("alpha"), card("beta")) else listOf(card(user))))
        if (path == "/users" && method == "GET") return if (user != "admin") error(403, "FORBIDDEN") else reply(JSONArray(listOf("alpha", "beta", "admin").map { JSONObject().put("id", it).put("username", "User $it").put("active", true).put("is_admin", it == "admin") }))
        if (path == "/quota-reconciliation") return if (user != "admin") error(403, "FORBIDDEN") else reply(JSONObject().put("reconciliation_required", reconciliation).put("version", 1))
        if (path == "/me/quota-transactions" || parts.size == 4 && parts[1] == "cards" && parts[3] in setOf("quota", "quota-grants", "quota-transactions") || path.startsWith("/quota-grants/")) {
            queries.add(raw)
            if (nextStatus != 200) { val status = nextStatus; nextStatus = 200; return error(status, if (status == 401) "AUTH_INVALID" else "FORBIDDEN") }
            val card = if (parts.getOrNull(1) == "cards") parts[2] else null
            if (card != null && user != "admin" && card != "card-$user") return error(403, "FORBIDDEN")
            if (method == "GET") return when {
                path.endsWith("/quota") -> {
                    val count = grants.count { it.getString("card_id") == card && it.getString("status") in setOf("CLAIMING", "PENDING_RECONCILIATION") }
                    reply(JSONObject().put("card_id", card).put("balance", if (card == "card-alpha") alphaBalance else "9").put("as_of", now()).put("pending_transactions", count)
                        .put("sync_status", if (reconciliation || count > 0) "PENDING_RECONCILIATION" else "SYNCED"))
                }
                path.endsWith("/quota-grants") -> {
                    val rows = grants.filter { it.getString("card_id") == card }.map { view(it) }.filter { query["status"] == null || it.getString("status") == query["status"] }
                    page(rows, query, "id", true)
                }
                else -> {
                    val rows = transactions.filter { (user == "admin" && card != null || it.getString("owner_id") == user) &&
                        (card == null || it.getString("card_id") == card) && (query["card_id"] == null || it.getString("card_id") == query["card_id"]) &&
                        (query["type"] == null || it.getString("type") == query["type"]) && (query["status"] == null || it.getString("status") == query["status"]) &&
                        (query["from"] == null || it.getLong("created_at") >= query["from"]!!.toLong()) && (query["to"] == null || it.getLong("created_at") <= query["to"]!!.toLong()) }
                    page(rows, query, "transaction_id", false)
                }
            }
            if (method == "POST") {
                if (user != "admin") return error(403, "FORBIDDEN")
                val body = JSONObject(bytes.toString(Charsets.UTF_8)); val key = headers["idempotency-key"].orEmpty()
                writes.add(Write(path, key, body.toString()))
                if (key.length < 8) return error(422, "IDEMPOTENCY_KEY_REQUIRED")
                val cacheKey = "$user:$path:$key"
                cached[cacheKey]?.let { (previous, response) -> return if (previous == body.toString()) response else error(409, "IDEMPOTENCY_KEY_CONFLICT") }
                val response = if (path.endsWith("/cancel")) {
                    val row = grants.find { it.getString("id") == parts[2] } ?: return error(404, "NOT_FOUND")
                    if (view(row).getString("status") == "EXPIRED") return error(409, "GRANT_EXPIRED")
                    if (body.getInt("expected_version") != row.getInt("version")) return error(409, "VERSION_CONFLICT")
                    if (row.getString("status") != "PENDING_ACCEPTANCE") return error(409, "INVALID_STATE")
                    require(body.getString("reason").isNotBlank())
                    row.put("status", "CANCELLED").put("version", row.getInt("version") + 1)
                    reply(view(row))
                } else {
                    if (reconciliation) return error(409, "QUOTA_RECONCILIATION_REQUIRED")
                    require(body.get("amount") is String)
                    if (!QuotaAmounts.valid(body.getString("amount"), true)) return error(422, "VALIDATION_ERROR")
                    if (body.getLong("claim_expires_at") <= now()) return error(409, "GRANT_EXPIRED")
                    val row = seed(card!!.removePrefix("card-"), amount = body.getString("amount"), reason = body.getString("reason"), expires = body.getLong("claim_expires_at"))
                    reply(view(row))
                }
                cached[cacheKey] = body.toString() to response
                if (path.endsWith("/cancel") && dropCancelReply) { dropCancelReply = false; return response.copy(drop = true) }
                if (!path.endsWith("/cancel") && dropCreateReply) { dropCreateReply = false; return response.copy(drop = true) }
                return response
            }
        }
        return null
    }
    fun seed(owner: String = "alpha", status: String = "PENDING_ACCEPTANCE", amount: String = "10", reason: String = "Quota fixture", expires: Long = now() + 3600): JSONObject {
        val row = JSONObject().put("id", UUID.randomUUID().toString()).put("card_id", "card-$owner").put("owner_id", owner).put("granted_by", "admin")
            .put("amount", amount).put("reason", reason).put("claim_expires_at", expires).put("created_at", now() - grants.size).put("accepted_at", if (status == "ACCEPTED") now() else JSONObject.NULL)
            .put("status", status).put("version", 1).put("operation_id", if (status in setOf("CLAIMING", "PENDING_RECONCILIATION", "ACCEPTED")) UUID.randomUUID().toString() else JSONObject.NULL)
        grants.add(row); return row
    }
    fun seedLedger(owner: String = "alpha", count: Int = 105) {
        repeat(count) { i -> transactions.add(JSONObject().put("transaction_id", UUID.randomUUID().toString()).put("type", if (i % 2 == 0) "GRANT_RECEIVED" else "APPROVAL_SPENT")
            .put("card_id", "card-$owner").put("owner_id", owner).put("granted_by", if (i % 2 == 0) "admin" else JSONObject.NULL).put("project_id", if (i % 2 == 1) "p1" else JSONObject.NULL)
            .put("request_id", if (i % 2 == 1) "request-$i" else JSONObject.NULL).put("revision", if (i % 2 == 1) 1 else JSONObject.NULL).put("decision", if (i % 2 == 1) "RELEASE" else JSONObject.NULL)
            .put("delta", if (i % 2 == 0) "10" else "-1").put("grant_id", JSONObject.NULL).put("operation_id", UUID.randomUUID().toString()).put("key_version", 1).put("sign_counter", (i + 1).toString())
            .put("created_at", now() - i).put("status", "RECONCILED").put("descriptor_hash", "a".repeat(64)).put("signature_hex", "b".repeat(140))
            .put("balance_before", if (i % 2 == 0) "0" else "10").put("balance_after", if (i % 2 == 0) "10" else "9")) }
    }
    private fun view(row: JSONObject) = JSONObject(row.toString()).also { if (it.getString("status") == "PENDING_ACCEPTANCE" && it.getLong("claim_expires_at") <= now()) it.put("status", "EXPIRED") }
    private fun page(rows: List<JSONObject>, query: Map<String, String>, id: String, grants: Boolean): ReleaseContractRoutes.Reply {
        val ordered = rows.sortedWith(compareByDescending<JSONObject> { it.getLong("created_at") }.thenByDescending { it.getString(id) })
        val cursor = query["cursor"]; val offset = if (cursor == null) 0 else ordered.indexOfFirst { it.getString(id) == cursor }.let { if (it < 0) return error(422, "VALIDATION_ERROR") else it + 1 }
        val size = query["limit"]?.toInt() ?: 50
        val items = ordered.drop(offset).take(size)
        val next = if (offset + size < ordered.size) items.last().getString(id) else null
        return reply(JSONObject().put("items", JSONArray(items)).put("next_cursor", if (repeatCursor && cursor != null) cursor else next ?: JSONObject.NULL))
    }
    private fun card(owner: String) = JSONObject().put("id", "card-$owner").put("owner_id", owner).put("status", "ACTIVE").put("key_version", 1)
        .put("fingerprint", "f".repeat(64)).put("key_status", "VALID").put("pin_status", "VALID").put("last_sign_counter", "0")
    private fun reply(body: Any) = ReleaseContractRoutes.Reply(body = body.toString())
    private fun error(status: Int, code: String) = ReleaseContractRoutes.Reply(status, JSONObject().put("error", JSONObject().put("code", code)).toString())
}
