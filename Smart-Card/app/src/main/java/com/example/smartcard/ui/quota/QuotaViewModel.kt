package com.example.smartcard.ui.quota

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.smartcard.core.session.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*

data class QuotaState(val scope: AccountScope? = null, val account: Account? = null, val loading: Boolean = true, val loadingMore: Boolean = false,
    val busy: Boolean = false, val dataReady: Boolean = false, val error: AppFailure? = null, val reloadRequired: Boolean = false,
    val directory: QuotaDirectory = QuotaDirectory(emptyList(), emptyMap()), val cardId: String? = null,
    val balance: QuotaBalance? = null, val grants: List<QuotaGrant> = emptyList(), val transactions: List<QuotaTransaction> = emptyList(),
    val detail: QuotaGrant? = null, val nextCursor: String? = null, val grantStatus: String? = null, val ledgerType: String? = null,
    val ledgerStatus: String? = null, val from: Long? = null, val to: Long? = null,
    val claimUnknown: Boolean = false, val claimComplete: Boolean = false, val bridge: BridgeStatus = BridgeStatus()) {
    val selectedCard get() = directory.cards.find { it.id == cardId }
}

class QuotaViewModel(private val route: String, private val requestedCard: String?, private val grantId: String?,
    private val auth: AuthRepository, private val repository: QuotaRepository, private val clock: EpochClock,
    private val projects: ProjectRepository, private val bridge: CardBridgeRepository, suppliedScope: CoroutineScope? = null,
    private val pendingClaims: () -> Set<String> = { emptySet() }) : ViewModel() {
    private val workScope = suppliedScope ?: viewModelScope
    private val mutable = MutableStateFlow(QuotaState())
    val state = combine(mutable, bridge.state) { ui, connection -> ui.copy(bridge = connection) }
        .stateIn(workScope, SharingStarted.Eagerly, QuotaState())
    private var load: Job? = null
    private var mutation: Job? = null
    private var revision = 0
    private val cursors = mutableSetOf<String>()
    init {
        workScope.launch { auth.state.map { it.session }.distinctUntilChanged().collect { session ->
            load?.cancel(); mutation?.cancel(); revision++; cursors.clear()
            mutable.value = QuotaState(scope = session?.let { AccountScope(it.generation, it.account.id) }, account = session?.account,
                cardId = requestedCard, loading = session != null)
            if (session != null) refresh()
        } }
    }
    fun chooseCard(id: String?) {
        val current = mutable.value
        if (current.busy || current.loadingMore) return
        if (id != null && current.directory.cards.none { it.id == id }) return
        if (id == null && route != "quota_history") return
        if (current.cardId != id) { mutable.update { it.copy(cardId = id) }; refresh(resetDirectory = false) }
    }
    fun filter(kind: String, value: String?) {
        val current = mutable.value
        if (current.busy) return
        mutable.update { when (kind) {
            "grant" -> it.copy(grantStatus = value)
            "type" -> it.copy(ledgerType = value)
            "status" -> it.copy(ledgerStatus = value)
            else -> it
        } }
        refresh(resetDirectory = false)
    }
    fun dates(from: Long?, to: Long?) {
        if (mutable.value.busy) return
        if (from != null && to != null && from > to) { mutable.update { it.copy(error = AppFailure("QUOTA_DATE_RANGE")) }; return }
        mutable.update { it.copy(from = from, to = to) }; refresh(resetDirectory = false)
    }
    fun refresh(resetDirectory: Boolean = true) {
        val current = mutable.value; val scope = current.scope ?: return
        if (current.busy) return
        load?.cancel(); val version = ++revision; cursors.clear()
        mutable.update { it.copy(loading = true, dataReady = false, loadingMore = false, error = null, reloadRequired = false, nextCursor = null, grants = emptyList(), transactions = emptyList(), detail = null, balance = null) }
        load = workScope.launch {
            try {
                val directory = if (resetDirectory) repository.directory(scope, false).data() else current.directory
                val desired = current.cardId
                if (desired != null && directory.cards.none { it.id == desired }) throw QuotaFailure(AppFailure("FORBIDDEN", 403))
                val card = desired ?: if (route == "quota_history") null else directory.cards.firstOrNull { it.status == "ACTIVE" }?.id ?: directory.cards.firstOrNull()?.id
                if (requestedCard != null && route == "quota_claim" && card != requestedCard) throw QuotaFailure(AppFailure("FORBIDDEN", 403))
                update(scope, version) { it.copy(directory = directory, cardId = card) }
                when (route) {
                    "quota_history" -> {
                        val page = repository.ledger(scope, false, LedgerQuery(card, current.ledgerType, current.ledgerStatus, current.from, current.to), null).data()
                        update(scope, version) { it.copy(transactions = page.items, nextCursor = page.nextCursor) }
                    }
                    "quota_claim" -> {
                        if (card == null || grantId == null) throw QuotaFailure(AppFailure("NOT_FOUND", 404))
                        val row = repository.grant(scope, card, grantId, false).data()
                        update(scope, version) { it.copy(detail = row, claimUnknown = it.claimUnknown || row.id in pendingClaims()) }
                    }
                    "quota" -> if (card != null) {
                        val balance = repository.balance(scope, card, false).data()
                        val page = repository.grants(scope, card, false, current.grantStatus, null).data()
                        update(scope, version) { it.copy(balance = balance, grants = page.items, nextCursor = page.nextCursor) }
                    }
                    else -> throw QuotaFailure(AppFailure("FORBIDDEN",403))
                }
                update(scope, version) { it.copy(loading = false, dataReady = true) }
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (failure: QuotaFailure) { update(scope, version) { it.copy(loading = false, error = failure.failure, grants = emptyList(), transactions = emptyList(), detail = null) } }
        }
    }
    fun more() {
        val current = mutable.value; val scope = current.scope ?: return; val cursor = current.nextCursor ?: return
        if (current.loading || current.loadingMore || current.busy) return
        val version = revision
        mutable.update { it.copy(loadingMore = true, error = null) }
        load = workScope.launch {
            try {
                if (route == "quota_history") {
                    val page = repository.ledger(scope, false, LedgerQuery(current.cardId, current.ledgerType, current.ledgerStatus, current.from, current.to), cursor).data()
                    validateCursor(cursor, page.nextCursor)
                    update(scope, version) { it.copy(transactions = (it.transactions + page.items).distinctBy { row -> row.id }, nextCursor = page.nextCursor, loadingMore = false) }
                } else {
                    val page = repository.grants(scope, requireNotNull(current.cardId), false, current.grantStatus, cursor).data()
                    validateCursor(cursor, page.nextCursor)
                    update(scope, version) { it.copy(grants = (it.grants + page.items).distinctBy { row -> row.id }, nextCursor = page.nextCursor, loadingMore = false) }
                }
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (failure: QuotaFailure) { update(scope, version) { it.copy(loadingMore = false, error = failure.failure) } }
        }
    }
    private fun validateCursor(cursor: String, next: String?) {
        if (next != null && (next == cursor || next in cursors)) throw QuotaFailure(AppFailure("INVALID_RESPONSE"))
        cursors.add(cursor)
    }
    private fun projectScope(): ProjectScope? {
        val s = mutable.value; val session = auth.state.value.session ?: return null
        val p = projects.state.value
        if (s.scope != AccountScope(session.generation, session.account.id) || p.generation != session.generation ||
            p.selected?.id?.let { session.account.hasRole(it, ProjectRole.APPROVER) } != true) return null
        return ProjectScope(session.generation, p.selected!!.id)
    }
    fun claimConfirmation(): QuotaClaimConfirmation? {
        val s = mutable.value; val scope = s.scope ?: return null; val row = s.detail ?: return null
        val project = projectScope() ?: return null; val connection = bridge.state.value
        if (s.busy || s.loading || s.claimUnknown || row.id in pendingClaims() || row.status != "PENDING_ACCEPTANCE" || row.expiresAt <= clock.seconds() ||
            row.ownerId != scope.accountId || s.selectedCard?.status != "ACTIVE" || !connection.connected ||
            connection.cardId != row.cardId || connection.ownerId != row.ownerId || connection.pinRetries == 0) return null
        return QuotaClaimConfirmation(scope, project, row, connection.connectionEpoch)
    }
    fun claim(pin: String, expected: QuotaClaimConfirmation) {
        if (expected != claimConfirmation()) return
        if (!CardPinPolicy.existing(pin)) { mutable.update { it.copy(error = AppFailure("PIN_FORMAT_INVALID")) }; return }
        mutable.update { it.copy(busy = true, error = null, claimComplete = false) }
        mutation = workScope.launch {
            var sent = false
            try {
                val project = expected.project
                if (!bridge.state.value.authenticated) bridge.verifyPin(project, pin).data()
                if (projectScope() != project || bridge.state.value.cardId != expected.grant.cardId ||
                    bridge.state.value.connectionEpoch != expected.connectionEpoch) throw QuotaFailure(AppFailure("SCOPE_CHANGED"))
                val current = repository.grant(expected.scope, expected.grant.cardId, expected.grant.id, false).data()
                if (current != expected.grant) throw QuotaFailure(AppFailure("INVALID_STATE", 409))
                val native = bridge.grants(project).data().singleOrNull { it.id == current.id }
                    ?: throw QuotaFailure(AppFailure("GRANT_NOT_FOUND", 404))
                if (native.cardId != current.cardId || native.ownerId != current.ownerId || native.amount != current.amount || native.expiresAt != current.expiresAt || native.status != current.status)
                    throw QuotaFailure(AppFailure("INVALID_RESPONSE"))
                if (projectScope() != project || mutable.value.scope != expected.scope || bridge.state.value.connectionEpoch != expected.connectionEpoch ||
                    bridge.state.value.cardId != native.cardId || bridge.state.value.ownerId != native.ownerId || !bridge.state.value.authenticated)
                    throw QuotaFailure(AppFailure("SCOPE_CHANGED"))
                sent = true
                bridge.claim(project, native, pin).data()
                readClaim(expected)
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (failure: QuotaFailure) {
                val safe = failure.failure.code in setOf("PIN_INVALID", "PIN_FORMAT_INVALID", "CARD_BLOCKED", "PIN_CHANGE_REQUIRED")
                mutable.update { if (it.scope == expected.scope) it.copy(busy = false, error = failure.failure, claimUnknown = sent && !safe) else it }
            }
        }
    }
    private suspend fun readClaim(expected: QuotaClaimConfirmation) {
        val row = repository.grant(expected.scope, expected.grant.cardId, expected.grant.id, false).data()
        val card = bridge.snapshot(expected.project).data()
        if (card.cardId != row.cardId) throw QuotaFailure(AppFailure("INVALID_RESPONSE"))
        val balance = repository.balance(expected.scope, row.cardId, false).data()
        val complete = row.status == "ACCEPTED" && balance.cardId == card.cardId && balance.syncStatus == "SYNCED" && balance.balance == card.balance
        mutable.update { if (it.scope == expected.scope) it.copy(busy = false, detail = row, balance = balance,
            claimComplete = complete, claimUnknown = !complete, error = null) else it }
    }
    fun reconcileClaim() {
        val s = mutable.value; val project = projectScope() ?: return; val scope = s.scope ?: return; val row = s.detail ?: return
        val connection = bridge.state.value
        if (s.busy || s.loading || !connection.authenticated || connection.cardId != row.cardId || connection.ownerId != scope.accountId) return
        mutable.update { it.copy(busy = true, error = null) }
        mutation = workScope.launch {
            try {
                bridge.reconcile(project).data()
                readClaim(QuotaClaimConfirmation(scope, project, row, connection.connectionEpoch))
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (failure: QuotaFailure) { mutable.update { if (it.scope == scope) it.copy(busy = false, error = failure.failure, claimUnknown = true) else it } }
        }
    }
    private fun update(scope: AccountScope, version: Int, transform: (QuotaState) -> QuotaState) { mutable.update { if (it.scope == scope && revision == version) transform(it) else it } }
}
private class QuotaFailure(val failure: AppFailure) : Exception()
private fun <T> AppResult<T>.data(): T = when (this) { is AppResult.Success -> value; is AppResult.Failure -> throw QuotaFailure(error) }

data class QuotaClaimConfirmation(val scope: AccountScope, val project: ProjectScope, val grant: QuotaGrant, val connectionEpoch: Long)
