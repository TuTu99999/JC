package com.example.smartcard

import com.example.smartcard.core.session.*
import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.data.repository.*
import com.example.smartcard.domain.model.*
import org.junit.Assert.*
import org.junit.Test
import kotlinx.coroutines.*

class QuotaRepositoriesTest {
    @Test fun uint64AmountsStayExactAndRejectInvalidRepresentations() {
        assertTrue(QuotaAmounts.valid(QuotaAmounts.MAX, true))
        assertTrue(QuotaAmounts.valid("0"))
        for (value in listOf("0", "-1", "+1", "01", "1.0", "1e4", "18446744073709551616", "999999999999999999999", "")) assertFalse(value, QuotaAmounts.valid(value, true))
    }
    @Test fun cancellationNeedsAdminOpenGrantNoOperationAndFutureDeadline() {
        val admin = account(true); val row = grant()
        assertTrue(QuotaRules.cancelable(row, admin, 1000))
        assertFalse(QuotaRules.cancelable(row, admin.copy(isAdmin = false), 1000))
        assertFalse(QuotaRules.cancelable(row, admin, 2000))
        assertFalse(QuotaRules.cancelable(row.copy(operationId = "op"), admin, 1000))
        for (status in listOf("CLAIMING", "PENDING_RECONCILIATION", "ACCEPTED", "EXPIRED", "CANCELLED", "FUTURE_STATUS")) assertFalse(QuotaRules.cancelable(row.copy(status = status), admin, 1000))
    }
    @Test fun ownerModeNeverReadsAnotherOwnersCardEvenForAnAdmin() = runBlocking {
        fixture { store, scope, _ ->
            var balanceCalls = 0
            val api = object : FakeApi() { override suspend fun balance(server: String, token: String, card: String): QuotaBalance { balanceCalls++; return super.balance(server, token, card) } }
            val repo = DefaultQuotaRepository(api, AccountAccess(store), EpochClock { 1000 })
            val own = (repo.directory(scope, false) as AppResult.Success).value
            assertEquals(listOf("card-owner"), own.cards.map { it.id })
            assertEquals("FORBIDDEN", (repo.balance(scope, "card-other", false) as AppResult.Failure).error.code)
            assertEquals(0, balanceCalls)
        }
    }
    @Test fun nonAdminCannotCreateOrReadAdminDirectoryWithoutCallingApi() = runBlocking {
        fixture(admin = false) { store, scope, _ ->
            var calls = 0
            val api = object : FakeApi() { override suspend fun directory(server: String, token: String, admin: Boolean): QuotaDirectory { calls++; return super.directory(server, token, admin) } }
            val repo = DefaultQuotaRepository(api, AccountAccess(store), EpochClock { 1000 })
            assertEquals("FORBIDDEN", (repo.directory(scope, true) as AppResult.Failure).error.code)
            assertEquals("FORBIDDEN", (repo.create(scope, GrantDraft("card-owner", "5", "Reason", 2000), "key-12345") as AppResult.Failure).error.code)
            assertEquals(0, calls)
        }
    }
    @Test fun lateResponseAnd401CannotOverwriteOrClearAnotherLogin() = runBlocking {
        fixture { store, scope, _ ->
            val gate = CompletableDeferred<Unit>(); val access = AccountAccess(store)
            val old = async(start = CoroutineStart.UNDISPATCHED) { access.execute(scope) { gate.await(); throw ApiFailure(AppFailure("AUTH_INVALID", 401)) } }
            val fresh = store.establish(store.beginAttempt(), "new-token", "https://example.com", account().copy(id = "new"), 2000)!!
            gate.complete(Unit); old.await()
            assertEquals("new", store.state.value.session!!.account.id)
            assertTrue(access.execute(scope) { error("stale scope must not call") } is AppResult.Failure)
            assertEquals(fresh.generation, store.state.value.session!!.generation)
        }
    }
    @Test fun unknownCreateResumesSamePayloadAndKeyEvenAfterOriginalDeadline() = runBlocking {
        fixture { store, scope, _ ->
            var now = 1000L
            val seen = mutableListOf<Pair<GrantDraft, String>>()
            val api = object : FakeApi() {
                override suspend fun create(server: String, token: String, draft: GrantDraft, key: String): QuotaGrant {
                    seen.add(draft to key)
                    if (seen.size == 1) throw ApiFailure(AppFailure("NETWORK_ERROR"))
                    return grant().copy(amount = draft.amount, expiresAt = draft.expiresAt)
                }
            }
            val repo = DefaultQuotaRepository(api, AccountAccess(store), EpochClock { now })
            val operations = QuotaOperations(repo)
            val request = QuotaMutation.Create(scope, GrantDraft("card-owner", QuotaAmounts.MAX, "Reason", 1100))
            assertTrue(operations.start(request) is AppResult.Failure)
            assertNotNull(operations.state.value); assertFalse(operations.state.value!!.inFlight)
            assertEquals("QUOTA_OPERATION_PENDING", (operations.start(request.copy(draft = request.draft.copy(amount = "9"))) as AppResult.Failure).error.code)
            now = 1200
            assertTrue(operations.resume(scope) is AppResult.Success)
            assertEquals(2, seen.size); assertEquals(seen[0], seen[1]); assertNull(operations.state.value)
        }
    }
    @Test fun detailLookupFollowsPagesAndRejectsCursorCycles() = runBlocking {
        fixture { store, scope, _ ->
            var cycle = false; var count = 0
            val api = object : FakeApi() {
                override suspend fun grants(server: String, token: String, card: String, status: String?, cursor: String?): QuotaPage<QuotaGrant> {
                    count++
                    return if (cursor == null) QuotaPage(emptyList(), "cursor") else if (cycle) QuotaPage(emptyList(), "cursor") else QuotaPage(listOf(grant()), null)
                }
            }
            val repo = DefaultQuotaRepository(api, AccountAccess(store), EpochClock { 1000 })
            assertEquals("grant", (repo.grant(scope, "card-owner", "grant", false) as AppResult.Success).value.id)
            assertEquals(2, count)
            cycle = true
            assertTrue(repo.grant(scope, "card-owner", "missing", false) is AppResult.Failure)
            assertEquals(4, count)
        }
    }
    private suspend fun fixture(admin: Boolean = true, block: suspend (SessionStore, AccountScope, CoroutineScope) -> Unit) {
        val coroutineScope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        try {
            val store = SessionStore(coroutineScope, EpochClock { 1000 })
            val session = store.establish(store.beginAttempt(), "token", "https://example.com", account(admin), 2000)!!
            block(store, AccountScope(session.generation, session.account.id), coroutineScope)
        } finally { coroutineScope.cancel() }
    }
    private open class FakeApi : QuotaApi {
        override suspend fun directory(server: String, token: String, admin: Boolean) = QuotaDirectory(listOf(card("owner"), card("other")), emptyMap())
        override suspend fun balance(server: String, token: String, card: String) = QuotaBalance(card, "7", 1000, 0, "SYNCED")
        override suspend fun grants(server: String, token: String, card: String, status: String?, cursor: String?) = QuotaPage(emptyList<QuotaGrant>(), null)
        override suspend fun ledger(server: String, token: String, admin: Boolean, query: LedgerQuery, cursor: String?) = QuotaPage(emptyList<QuotaTransaction>(), null)
        override suspend fun reconciliation(server: String, token: String) = false
        override suspend fun create(server: String, token: String, draft: GrantDraft, key: String): QuotaGrant = error("unused")
        override suspend fun cancel(server: String, token: String, grant: QuotaGrant, reason: String, key: String): QuotaGrant = error("unused")
        private fun card(owner: String) = RegisteredCard("card-$owner", owner, "ACTIVE", 1, "fingerprint", "VALID", "VALID", "0")
    }
    companion object {
        private fun account(admin: Boolean = true) = Account("owner", "owner", true, admin, emptyList())
        private fun grant() = QuotaGrant("grant", "card-owner", "owner", "admin", "5", "Reason", 2000, 1000, null, "PENDING_ACCEPTANCE", 1, null)
    }
}
