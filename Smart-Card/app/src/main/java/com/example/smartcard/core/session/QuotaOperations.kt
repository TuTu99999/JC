package com.example.smartcard.core.session

import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.QuotaRepository
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.util.UUID

sealed interface QuotaMutation {
    val scope: AccountScope
    val key: String
    val cardId: String
    data class Create(override val scope: AccountScope, val draft: GrantDraft, override val key: String = UUID.randomUUID().toString()) : QuotaMutation {
        override val cardId get() = draft.cardId
    }
    data class Cancel(override val scope: AccountScope, val grant: QuotaGrant, val reason: String, override val key: String = UUID.randomUUID().toString()) : QuotaMutation {
        override val cardId get() = grant.cardId
    }
}
data class PendingQuota(val mutation: QuotaMutation, val inFlight: Boolean)

/** One unresolved operation per login. No silent retries and no balance changes in the client. */
class QuotaOperations(private val repository: QuotaRepository) {
    private val mutable = MutableStateFlow<PendingQuota?>(null)
    val state = mutable.asStateFlow()
    private val mutex = Mutex()
    fun retain(scope: AccountScope?) { mutable.update { if (it?.mutation?.scope == scope) it else null } }
    suspend fun start(mutation: QuotaMutation): AppResult<QuotaGrant> = mutex.withLock {
        if (mutable.value != null) return@withLock AppResult.Failure(AppFailure("QUOTA_OPERATION_PENDING"))
        execute(mutation, false)
    }
    suspend fun resume(scope: AccountScope): AppResult<QuotaGrant> = mutex.withLock {
        val current = mutable.value?.takeIf { it.mutation.scope == scope }
            ?: return@withLock AppResult.Failure(AppFailure("SCOPE_CHANGED"))
        execute(current.mutation, true)
    }
    private suspend fun execute(mutation: QuotaMutation, replay: Boolean): AppResult<QuotaGrant> {
        val entry = PendingQuota(mutation, true)
        mutable.value = entry
        try {
            val result = when (mutation) {
                is QuotaMutation.Create -> repository.create(mutation.scope, mutation.draft, mutation.key, replay)
                is QuotaMutation.Cancel -> repository.cancel(mutation.scope, mutation.grant, mutation.reason, mutation.key, replay)
            }
            val uncertain = result is AppResult.Failure && (result.error.code in setOf("NETWORK_ERROR", "INVALID_RESPONSE") || (result.error.status ?: 0) >= 500 || replay && result.error.status == 403)
            mutable.update { if (it?.mutation == mutation) if (uncertain) entry.copy(inFlight = false) else null else it }
            return result
        } catch (cancelled: CancellationException) {
            mutable.update { if (it?.mutation == mutation) entry.copy(inFlight = false) else it }
            throw cancelled
        }
    }
}
