package com.example.smartcard.domain.repository

import com.example.smartcard.domain.model.*

interface QuotaRepository {
    suspend fun directory(scope: AccountScope, admin: Boolean): AppResult<QuotaDirectory>
    suspend fun balance(scope: AccountScope, cardId: String, admin: Boolean): AppResult<QuotaBalance>
    suspend fun grants(scope: AccountScope, cardId: String, admin: Boolean, status: String?, cursor: String?): AppResult<QuotaPage<QuotaGrant>>
    suspend fun grant(scope: AccountScope, cardId: String, id: String, admin: Boolean): AppResult<QuotaGrant>
    suspend fun ledger(scope: AccountScope, admin: Boolean, query: LedgerQuery, cursor: String?): AppResult<QuotaPage<QuotaTransaction>>
    suspend fun reconciliation(scope: AccountScope): AppResult<Boolean>
    suspend fun create(scope: AccountScope, draft: GrantDraft, key: String, replay: Boolean = false): AppResult<QuotaGrant>
    suspend fun cancel(scope: AccountScope, grant: QuotaGrant, reason: String, key: String, replay: Boolean = false): AppResult<QuotaGrant>
}
