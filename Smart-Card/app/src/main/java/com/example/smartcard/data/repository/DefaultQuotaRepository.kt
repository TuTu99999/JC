package com.example.smartcard.data.repository

import com.example.smartcard.core.session.EpochClock
import com.example.smartcard.core.session.SessionStore
import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.QuotaRepository

class DefaultQuotaRepository(private val api: QuotaApi, private val access: AccountAccess, private val clock: EpochClock) : QuotaRepository {
    private suspend fun card(lease: SessionStore.Lease, id: String, admin: Boolean): RegisteredCard {
        return api.card(lease.serverUrl, lease.token, id).also {
            if (it.id != id || !admin && it.ownerId != lease.account.id) throw ApiFailure(AppFailure("FORBIDDEN", 403))
        }
    }
    override suspend fun directory(scope: AccountScope, admin: Boolean) = access.execute(scope, admin) { lease ->
        api.directory(lease.serverUrl, lease.token, admin).let { it.copy(cards = it.cards.filter { row -> admin || row.ownerId == lease.account.id }) }
    }
    override suspend fun balance(scope: AccountScope, cardId: String, admin: Boolean) = access.execute(scope, admin) { lease ->
        card(lease, cardId, admin)
        api.balance(lease.serverUrl, lease.token, cardId).also { require(it.cardId == cardId) }
    }
    override suspend fun grants(scope: AccountScope, cardId: String, admin: Boolean, status: String?, cursor: String?) = access.execute(scope, admin) { lease ->
        val card = card(lease, cardId, admin)
        api.grants(lease.serverUrl, lease.token, cardId, status, cursor).also { page ->
            require(page.items.all { it.cardId == cardId && it.ownerId == card.ownerId })
        }
    }
    override suspend fun grant(scope: AccountScope, cardId: String, id: String, admin: Boolean) = access.execute(scope, admin) { lease ->
        val card = card(lease, cardId, admin)
        var cursor: String? = null
        val visited = mutableSetOf<String>()
        var found: QuotaGrant? = null
        do {
            val page = api.grants(lease.serverUrl, lease.token, cardId, null, cursor)
            require(page.items.all { it.cardId == cardId && it.ownerId == card.ownerId })
            found = page.items.find { it.id == id }
            if (found != null) break
            cursor = page.nextCursor
            if (cursor != null) require(visited.add(cursor))
        } while (cursor != null)
        found ?: throw ApiFailure(AppFailure("NOT_FOUND", 404))
    }
    override suspend fun ledger(scope: AccountScope, admin: Boolean, query: LedgerQuery, cursor: String?) = access.execute(scope, admin) { lease ->
        if (query.from != null && query.to != null && query.from > query.to) throw ApiFailure(AppFailure("QUOTA_DATE_RANGE"))
        if (admin) card(lease, requireNotNull(query.cardId), true)
        api.ledger(lease.serverUrl, lease.token, admin, query, cursor).also { page ->
            require(page.items.all { (admin || it.ownerId == lease.account.id) && (query.cardId == null || it.cardId == query.cardId) })
        }
    }
    override suspend fun reconciliation(scope: AccountScope) = access.execute(scope, true) { lease -> api.reconciliation(lease.serverUrl, lease.token) }
    override suspend fun create(scope: AccountScope, draft: GrantDraft, key: String, replay: Boolean) = access.execute(scope, true) { lease ->
        if (!QuotaAmounts.valid(draft.amount, true)) throw ApiFailure(AppFailure("QUOTA_AMOUNT_INVALID"))
        if (draft.reason.trim().isEmpty() || draft.reason.trim().length > 4096) throw ApiFailure(AppFailure("FORM_REASON"))
        if (!replay && draft.expiresAt <= clock.seconds()) throw ApiFailure(AppFailure("GRANT_EXPIRED"))
        val card = card(lease, draft.cardId, true)
        if (!replay && card.status != "ACTIVE") throw ApiFailure(AppFailure("INVALID_STATE", 409))
        api.create(lease.serverUrl, lease.token, draft.copy(reason = draft.reason.trim()), key).also {
            require(it.cardId == card.id && it.ownerId == card.ownerId && it.amount == draft.amount && it.status == "PENDING_ACCEPTANCE")
        }
    }
    override suspend fun cancel(scope: AccountScope, grant: QuotaGrant, reason: String, key: String, replay: Boolean) = access.execute(scope, true) { lease ->
        if (!replay && !QuotaRules.cancelable(grant, lease.account, clock.seconds())) throw ApiFailure(AppFailure("INVALID_STATE", 409))
        if (reason.trim().isEmpty() || reason.trim().length > 4096) throw ApiFailure(AppFailure("FORM_REASON"))
        val card = card(lease, grant.cardId, true)
        require(grant.ownerId == card.ownerId)
        api.cancel(lease.serverUrl, lease.token, grant, reason.trim(), key).also {
            require(it.id == grant.id && it.cardId == card.id && it.ownerId == grant.ownerId && it.status == "CANCELLED")
        }
    }
}
