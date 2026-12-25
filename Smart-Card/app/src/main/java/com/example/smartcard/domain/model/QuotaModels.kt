package com.example.smartcard.domain.model

/** Account-level data: balance/owner ledger must not inherit a project's membership permissions. */
data class AccountScope(val generation: Long, val accountId: String)
data class QuotaBalance(val cardId: String, val balance: String, val asOf: Long, val pending: Int, val syncStatus: String)
data class QuotaGrant(val id: String, val cardId: String, val ownerId: String, val grantedBy: String, val amount: String,
    val reason: String, val expiresAt: Long, val createdAt: Long, val acceptedAt: Long?, val status: String,
    val version: Int, val operationId: String?)
data class QuotaTransaction(val id: String, val type: String, val cardId: String, val ownerId: String,
    val grantedBy: String?, val projectId: String?, val requestId: String?, val revision: Int?, val decision: String?,
    val delta: String, val grantId: String?, val operationId: String, val keyVersion: Int, val counter: String,
    val createdAt: Long, val status: String, val descriptorHash: String, val signature: String,
    val before: String, val after: String)
data class QuotaPage<T>(val items: List<T>, val nextCursor: String?)
data class LedgerQuery(val cardId: String? = null, val type: String? = null, val status: String? = null,
    val from: Long? = null, val to: Long? = null)
data class GrantDraft(val cardId: String, val amount: String, val reason: String, val expiresAt: Long)
data class QuotaDirectory(val cards: List<RegisteredCard>, val usernames: Map<String, String>)
object QuotaAmounts {
    const val MAX = "18446744073709551615"
    fun valid(value: String, positive: Boolean = false) = value.matches(Regex("0|[1-9][0-9]{0,19}")) &&
        (value.length < MAX.length || value <= MAX) && (!positive || value != "0")
}
object QuotaRules {
    fun cancelable(grant: QuotaGrant, account: Account, now: Long) = account.active && account.isAdmin &&
        grant.status == "PENDING_ACCEPTANCE" && grant.operationId == null && grant.expiresAt > now
    fun ownerCanView(grant: QuotaGrant, account: Account) = account.active && grant.ownerId == account.id
    fun adminCanView(account: Account) = account.active && account.isAdmin
}
