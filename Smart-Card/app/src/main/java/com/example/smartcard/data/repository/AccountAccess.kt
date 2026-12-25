package com.example.smartcard.data.repository

import com.example.smartcard.core.session.SessionStore
import com.example.smartcard.domain.model.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive

class AccountAccess(private val sessions: SessionStore) {
    private fun current(scope: AccountScope, admin: Boolean) = sessions.lease()?.takeIf {
        it.generation == scope.generation && it.account.id == scope.accountId && it.account.active && (!admin || it.account.isAdmin)
    }
    suspend fun <T> execute(scope: AccountScope, admin: Boolean = false, discard: (T) -> Unit = {}, call: suspend (SessionStore.Lease) -> T): AppResult<T> {
        val lease = current(scope, false) ?: return AppResult.Failure(AppFailure("SCOPE_CHANGED"))
        if (admin && !lease.account.isAdmin) return AppResult.Failure(AppFailure("FORBIDDEN", 403))
        return try {
            val value = call(lease)
            try {
                currentCoroutineContext().ensureActive()
                if (current(scope, admin) == null) { discard(value); AppResult.Failure(AppFailure("SCOPE_CHANGED")) } else AppResult.Success(value)
            } catch (error: Throwable) { discard(value); throw error }
        } catch (cancelled: CancellationException) { throw cancelled }
        catch (error: Exception) {
            val failure = error.asFailure()
            if (failure.status == 401) sessions.invalidate(lease.generation, SignOutReason.INVALID)
            AppResult.Failure(if (sessions.matches(lease)) failure else AppFailure("SCOPE_CHANGED"))
        }
    }
}
