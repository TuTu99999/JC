package com.example.smartcard.core.session

import com.example.smartcard.domain.model.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow

fun interface EpochClock { fun seconds(): Long }

/** Only this process owns tokens. Nothing here is written to preferences or saved state. */
class SessionStore(private val scope: CoroutineScope, private val clock: EpochClock) {
    class Lease internal constructor(val generation: Long, internal val token: String,
        val serverUrl: String, val account: Account, val expiresAt: Long)
    private val mutable = MutableStateFlow(AuthState())
    val state = mutable.asStateFlow()
    private var current: Lease? = null
    private var generation = 0L
    private var expiry: Job? = null

    @Synchronized fun beginAttempt(): Long {
        clear(); return generation
    }
    @Synchronized fun establish(attempt: Long, token: String, server: String, account: Account, expiresAt: Long): AccountSession? {
        if (generation != attempt || expiresAt <= clock.seconds() || !account.active) return null
        val lease = Lease(++generation, token, server, account, expiresAt)
        current = lease
        val session = AccountSession(lease.generation, account, expiresAt)
        mutable.value = AuthState(session)
        expiry?.cancel()
        expiry = scope.launch {
            delay(((expiresAt - clock.seconds()).coerceAtLeast(0)) * 1000)
            invalidate(lease.generation, SignOutReason.EXPIRED)
        }
        return session
    }
    @Synchronized fun lease(): Lease? {
        if (current?.expiresAt?.let { it <= clock.seconds() } == true) clear(SignOutReason.EXPIRED)
        return current
    }
    @Synchronized fun matches(lease: Lease) = lease()?.generation == lease.generation
    @Synchronized fun updateAccount(lease: Lease, account: Account): AccountSession? {
        if (!matches(lease)) return null
        if (!account.active) { clear(SignOutReason.INVALID); return null }
        current = Lease(lease.generation, lease.token, lease.serverUrl, account, lease.expiresAt)
        return AccountSession(lease.generation, account, lease.expiresAt).also { mutable.value = AuthState(it) }
    }
    @Synchronized fun invalidate(expectedGeneration: Long, reason: SignOutReason) {
        if (current?.generation == expectedGeneration) clear(reason)
    }
    @Synchronized fun clear(reason: SignOutReason = SignOutReason.SIGNED_OUT) {
        generation++; current = null; expiry?.cancel(); expiry = null; mutable.value = AuthState(reason = reason)
    }
}
