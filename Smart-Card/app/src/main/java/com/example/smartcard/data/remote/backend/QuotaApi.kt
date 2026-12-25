package com.example.smartcard.data.remote.backend

import com.example.smartcard.domain.model.*
import org.json.JSONArray
import org.json.JSONObject

interface QuotaApi {
    suspend fun directory(server: String, token: String, admin: Boolean): QuotaDirectory
    suspend fun card(server: String, token: String, id: String): RegisteredCard = directory(server, token, false).cards.singleOrNull { it.id == id } ?: throw ApiFailure(AppFailure("FORBIDDEN",403))
    suspend fun balance(server: String, token: String, card: String): QuotaBalance
    suspend fun grants(server: String, token: String, card: String, status: String?, cursor: String?): QuotaPage<QuotaGrant>
    suspend fun ledger(server: String, token: String, admin: Boolean, query: LedgerQuery, cursor: String?): QuotaPage<QuotaTransaction>
    suspend fun reconciliation(server: String, token: String): Boolean
    suspend fun create(server: String, token: String, draft: GrantDraft, key: String): QuotaGrant
    suspend fun cancel(server: String, token: String, grant: QuotaGrant, reason: String, key: String): QuotaGrant
}
private fun JSONObject.textOrNull(key: String) = if (isNull(key)) null else getString(key)
private fun JSONObject.longOrNull(key: String) = if (isNull(key)) null else getLong(key)
private fun JSONObject.intOrNull(key: String) = if (isNull(key)) null else getInt(key)
private fun uint(value: String) = value.also { require(QuotaAmounts.valid(it)) }
private fun grantDto(row: JSONObject) = QuotaGrant(row.getString("id"), row.getString("card_id"), row.getString("owner_id"), row.getString("granted_by"),
    uint(row.getString("amount")), row.getString("reason"), row.getLong("claim_expires_at"), row.getLong("created_at"), row.longOrNull("accepted_at"),
    row.getString("status"), row.getInt("version"), row.textOrNull("operation_id"))
private fun transactionDto(row: JSONObject) = QuotaTransaction(row.getString("transaction_id"), row.getString("type"), row.getString("card_id"), row.getString("owner_id"),
    row.textOrNull("granted_by"), row.textOrNull("project_id"), row.textOrNull("request_id"), row.intOrNull("revision"), row.textOrNull("decision"),
    row.getString("delta").also { require(it.matches(Regex("-?(0|[1-9][0-9]{0,19})"))) }, row.textOrNull("grant_id"), row.getString("operation_id"), row.getInt("key_version"),
    uint(row.getString("sign_counter")), row.getLong("created_at"), row.getString("status"), row.getString("descriptor_hash"), row.getString("signature_hex"),
    uint(row.getString("balance_before")), uint(row.getString("balance_after")))
class HttpQuotaApi(private val client: BackendClient) : QuotaApi {
    private suspend fun get(server: String, token: String, path: String) = client.call(server, path, token = token)
    override suspend fun directory(server: String, token: String, admin: Boolean): QuotaDirectory {
        val cards = if (admin) HttpApprovalApi(client).cards(get(server, token, "/cards")) else OwnCardsApi(client).quotaCards(server, token).map { it.registered() }
        val users = if (admin) JSONArray(get(server, token, "/users")).let { rows -> (0 until rows.length()).associate { rows.getJSONObject(it).let {
            it.getString("id") to it.getString("username")
        } } } else emptyMap()
        return QuotaDirectory(cards, users)
    }
    override suspend fun card(server: String, token: String, id: String) = OwnCardsApi(client).card(server, token, id).registered()
    override suspend fun balance(server: String, token: String, card: String) = JSONObject(get(server, token, "/cards/${apiId(card)}/quota")).let {
        QuotaBalance(it.getString("card_id"), uint(it.getString("balance")), it.getLong("as_of"), it.getInt("pending_transactions"), it.getString("sync_status"))
    }
    override suspend fun grants(server: String, token: String, card: String, status: String?, cursor: String?) =
        page(get(server, token, "/cards/${apiId(card)}/quota-grants" + query("limit" to "50", "status" to status, "cursor" to cursor)), ::grantDto)
    override suspend fun ledger(server: String, token: String, admin: Boolean, query: LedgerQuery, cursor: String?): QuotaPage<QuotaTransaction> {
        val path = if (admin) "/cards/${apiId(requireNotNull(query.cardId))}/quota-transactions" else "/me/quota-transactions"
        return page(get(server, token, path + query("limit" to "50", "card_id" to query.cardId, "type" to query.type, "status" to query.status,
            "from" to query.from?.toString(), "to" to query.to?.toString(), "cursor" to cursor)), ::transactionDto)
    }
    override suspend fun reconciliation(server: String, token: String) = JSONObject(get(server, token, "/quota-reconciliation")).getBoolean("reconciliation_required")
    override suspend fun create(server: String, token: String, draft: GrantDraft, key: String) = grantDto(JSONObject(client.call(server,
        "/cards/${apiId(draft.cardId)}/quota-grants", "POST", token, JSONObject().put("amount", draft.amount).put("reason", draft.reason).put("claim_expires_at", draft.expiresAt).toString(), key)))
    override suspend fun cancel(server: String, token: String, grant: QuotaGrant, reason: String, key: String) = grantDto(JSONObject(client.call(server,
        "/quota-grants/${apiId(grant.id)}/cancel", "POST", token, JSONObject().put("expected_version", grant.version).put("reason", reason).toString(), key)))
    private fun <T> page(body: String, mapper: (JSONObject) -> T) = JSONObject(body).let { json ->
        val rows = json.getJSONArray("items")
        QuotaPage((0 until rows.length()).map { mapper(rows.getJSONObject(it)) }, json.textOrNull("next_cursor"))
    }
    private fun query(vararg fields: Pair<String, String?>) = fields.filter { it.second != null }.joinToString("&", "?") { apiId(it.first) + "=" + apiId(it.second!!) }
}
