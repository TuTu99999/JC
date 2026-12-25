package com.example.smartcard

import com.example.smartcard.core.session.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import com.example.smartcard.ui.approvals.*
import com.example.smartcard.ui.quota.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import org.junit.Assert.*
import org.junit.Test

class ApproverFlowTest {
    private val actor = Account("owner", "Owner", true, false, listOf(Membership("p1", "Project", ProjectRole.APPROVER)))
    private val apk = Artifact("apk", "p1", "com.example.app", "2.0", "2", "hash", "cert", 10, emptyList(), 26, 37)
    private val review = ApprovalReview(ReleaseRequest("r", "Release", "p1", "apk", "env", "device", "dev", listOf("owner"), "Reason", "RELEASE", "PENDING_APPROVAL", 1, emptyList(), 2, 0, "PENDING", false, false),
        ApkComparison("baseline", apk.copy(versionName = "1.0"), apk, emptyList(), emptyList(), emptyList(), "v1"), emptyList(), null, false)
    private val challenge = DecisionChallenge("challenge", "r", 1, "RELEASE", "card", 1, "{}", "hash", 1100, null)
    private val registered = RegisteredCard("card", "owner", "ACTIVE", 1, "fingerprint", "CURRENT", "CURRENT", "18446744073709551614")
    private val grant = QuotaGrant("grant", "card", "owner", "admin", "7", "Reason", 1200, 900, null, "PENDING_ACCEPTANCE", 1, null)
    private val profile = NativeCardProfile("Owner", "NV1", "a@example.com", "IT", "Reviewer")
    private val card = NativeCardSnapshot("card", profile, "7", "1", "18446744073709551615", 1, 32,
        listOf(NativeCardReceipt(0, "challenge", "hash", "18446744073709551615", "DECISION", "1")))
    private class Auth(actor: Account) : AuthRepository {
        override val state = MutableStateFlow(AuthState(AccountSession(1, actor, Long.MAX_VALUE)))
        override suspend fun login(serverUrl: String, username: String, password: String) = AppResult.Success(state.value.session!!)
        override suspend fun refreshAccount() = AppResult.Success(state.value.session!!)
        override suspend fun logout(): AppResult<Unit> { state.value = AuthState(); return AppResult.Success(Unit) }
    }
    private class Projects : ProjectRepository {
        override val state = MutableStateFlow(ProjectState(1, selected = Project("p1", "Project")))
        override suspend fun refresh() = AppResult.Success(emptyList<Project>())
        override fun select(projectId: String): AppResult<Project> { val p = Project(projectId, projectId); state.value = state.value.copy(selected = p); return AppResult.Success(p) }
        override fun clear() { state.value = ProjectState() }
    }
    private inner class Bridge : CardBridgeRepository {
        override val state = MutableStateFlow(BridgeStatus(true, true, true, "card", "owner", true, 1, 3))
        var signatures = 0; var claims = 0; var archives = 0; var reconciles = 0
        var signFailure: AppFailure? = null; var claimFailure: AppFailure? = null; var archiveFailure: AppFailure? = null
        var snapshot = card
        var native = NativeQuotaGrant(grant.id, grant.cardId, grant.ownerId, grant.amount, grant.status, grant.expiresAt)
        override fun configure(scope: ProjectScope, url: String, pairing: String) = AppResult.Success(Unit)
        override suspend fun connect(scope: ProjectScope, reader: String) = AppResult.Success(state.value)
        override suspend fun verifyPin(scope: ProjectScope, pin: String): AppResult<BridgeStatus> { state.value = state.value.copy(authenticated = true); return AppResult.Success(state.value) }
        override suspend fun disconnect(scope: ProjectScope) = AppResult.Success(Unit)
        override suspend fun sign(scope: ProjectScope, challenge: DecisionChallenge, pin: String): AppResult<Boolean> { signatures++; return signFailure?.let { AppResult.Failure(it) } ?: AppResult.Success(true) }
        override suspend fun snapshot(scope: ProjectScope) = AppResult.Success(snapshot)
        override suspend fun grants(scope: ProjectScope) = AppResult.Success(listOf(native))
        override suspend fun claim(scope: ProjectScope, grant: NativeQuotaGrant, pin: String): AppResult<Unit> { claims++; return claimFailure?.let { AppResult.Failure(it) } ?: AppResult.Success(Unit) }
        override suspend fun reconcile(scope: ProjectScope): AppResult<Unit> { reconciles++; return AppResult.Success(Unit) }
        override suspend fun archive(scope: ProjectScope): AppResult<Int> { archives++; archiveFailure?.let { return AppResult.Failure(it) }; snapshot = snapshot.copy(receiptCount = 0, receipts = emptyList()); return AppResult.Success(1) }
        override fun forget() { state.value = BridgeStatus() }
        override fun retain(scope: ProjectScope?) {}
        override fun invalidateAuthentication() { state.value = state.value.copy(authenticated = false) }
    }
    private inner class Approvals : ApprovalRepository {
        var nativeChallenge = false
        var failProgress = false; var completionRead = false
        var current = review; var recorded: RecordedDecision? = RecordedDecision("approval", "APPROVAL", "ISSUED")
        override suspend fun review(scope: ProjectScope, id: String): AppResult<ApprovalReview> = if (failProgress && completionRead) AppResult.Failure(AppFailure("NETWORK_ERROR")) else AppResult.Success(current)
        override suspend fun verify(scope: ProjectScope, id: String) = AppResult.Success(ReleaseVerification(emptyList(), 1000, false, emptyList()))
        override suspend fun cards(scope: ProjectScope) = AppResult.Success(listOf(registered))
        override suspend fun challenge(scope: ProjectScope, review: ApprovalReview, card: RegisteredCard, comparisonAcknowledged: Boolean, revokeId: String?, reason: String?, key: String) = AppResult.Success(if (nativeChallenge) challenge.copy(nativeDescriptorHex = "01") else challenge)
        override suspend fun recorded(scope: ProjectScope, challenge: DecisionChallenge): AppResult<RecordedDecision?> { completionRead = true; return AppResult.Success(recorded) }
    }
    private inner class Quota : QuotaRepository {
        var current = grant; var balance = "7"
        override suspend fun directory(scope: AccountScope, admin: Boolean) = AppResult.Success(QuotaDirectory(listOf(registered), emptyMap()))
        override suspend fun balance(scope: AccountScope, cardId: String, admin: Boolean) = AppResult.Success(QuotaBalance(cardId, balance, 1000, 0, "SYNCED"))
        override suspend fun grants(scope: AccountScope, cardId: String, admin: Boolean, status: String?, cursor: String?) = AppResult.Success(QuotaPage(listOf(current), null))
        override suspend fun grant(scope: AccountScope, cardId: String, id: String, admin: Boolean) = AppResult.Success(current)
        override suspend fun ledger(scope: AccountScope, admin: Boolean, query: LedgerQuery, cursor: String?) = AppResult.Success(QuotaPage<QuotaTransaction>(emptyList(), null))
        override suspend fun reconciliation(scope: AccountScope) = AppResult.Success(false)
        override suspend fun create(scope: AccountScope, draft: GrantDraft, key: String, replay: Boolean): AppResult<QuotaGrant> = error("Owner cannot create grants")
        override suspend fun cancel(scope: AccountScope, grant: QuotaGrant, reason: String, key: String, replay: Boolean): AppResult<QuotaGrant> = error("Owner cannot cancel grants")
    }
    private inner class Personal : PersonalRepository {
        var pages = 0
        override suspend fun receipts(scope: AccountScope, cardId: String?, offset: Int): AppResult<ReceiptPage> { pages++; return AppResult.Success(ReceiptPage(listOf(ArchivedReceipt("archive", "card", 1, "hash", card.counter, "signature", 1000)), offset, 30, 1)) }
        override suspend fun cards(scope: AccountScope) = AppResult.Success(emptyList<ManagedCard>())
        override suspend fun profile(scope: AccountScope): AppResult<PersonalProfile> = error("unused")
        override suspend fun save(scope: AccountScope, draft: ProfileDraft, key: String): AppResult<PersonalProfile> = error("unused")
        override suspend fun photo(scope: AccountScope, expectedHash: String): AppResult<ByteArray> = error("unused")
        override suspend fun uploadPhoto(scope: AccountScope, bytes: ByteArray, mime: String, version: Int, key: String): AppResult<PersonalProfile> = error("unused")
    }
    private inner class Fixture {
        val work = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        val auth = Auth(actor); val projects = Projects(); val bridge = Bridge(); val approvals = Approvals(); val quota = Quota(); val personal = Personal()
        val pendingClaims = mutableSetOf<String>()
        val reviews = ComparisonReviews(); val pending = PendingDecisions(); var now = 1000L
        fun signVm(): ApprovalViewModel {
            reviews.acknowledge(ProjectScope(1, "p1"), review, true)
            return ApprovalViewModel("sign", "r", null, auth, projects, approvals, bridge, reviews, pending, EpochClock { now }, suppliedScope = work)
        }
        fun quotaVm() = QuotaViewModel("quota_claim", "card", "grant", auth, quota, EpochClock { now }, projects, bridge, work, { pendingClaims })
        fun ready(vm: ApprovalViewModel): SigningConfirmation { vm.prepare(); vm.consent(true); return requireNotNull(vm.signingConfirmation()) }
    }
    private fun fixture(block: Fixture.() -> Unit) { val f = Fixture(); try { f.block() } finally { f.work.cancel() } }

    @Test fun connectedAuthenticatedCardCanSignOnlyOnceAndUsesBackendResult() = fixture {
        val vm = signVm(); val expected = ready(vm); vm.sign("012345", expected); vm.sign("012345", expected)
        assertEquals(1, bridge.signatures); assertEquals("approval", vm.state.value.recorded?.id); assertFalse(vm.state.value.uncertain)
    }
    @Test fun failedProgressRefreshRetainsRecordedSignatureWithoutReportingOldQuorum() = fixture {
        approvals.failProgress = true; val vm = signVm(); vm.sign("012345", ready(vm))
        assertNotNull(vm.state.value.recorded); assertFalse(vm.state.value.progressConfirmed); assertFalse(vm.state.value.uncertain)
    }
    @Test fun changedBaselineInvalidatesConsentBeforeAnySignature() = fixture {
        val vm = signVm(); val expected = ready(vm)
        approvals.current = review.copy(comparison = review.comparison.copy(baseDeploymentId = "new-base"))
        vm.sign("012345", expected)
        assertEquals(0, bridge.signatures); assertNull(vm.state.value.challenge); assertFalse(vm.state.value.acknowledged)
    }
    @Test fun changedAssignmentOrFreezePreventsSignature() = fixture {
        val vm = signVm(); val expected = ready(vm); approvals.current = review.copy(frozen = true)
        vm.sign("012345", expected); assertEquals(0, bridge.signatures)
    }
    @Test fun reconnectingSameCardInvalidatesAnOpenPinConfirmation() = fixture {
        val vm = signVm(); val expected = ready(vm); bridge.state.value = bridge.state.value.copy(connectionEpoch = 2)
        vm.sign("012345", expected); assertEquals(0, bridge.signatures); assertFalse(vm.state.value.consent)
    }
    @Test fun expiredChallengeCannotBeSignedEvenBeforeTimerEmits() = fixture {
        val vm = signVm(); val expected = ready(vm); now = 1100; vm.sign("012345", expected); assertEquals(0, bridge.signatures)
    }
    @Test fun uncertainSignatureOnlyChecksTheOriginalOperation() = fixture {
        bridge.signFailure = AppFailure("NETWORK_ERROR"); val vm = signVm(); vm.sign("012345", ready(vm))
        assertTrue(vm.state.value.uncertain); assertEquals(challenge, pending.find(ProjectScope(1, "p1"), "r", null))
        vm.prepare(); vm.sign("012345"); assertEquals(1, bridge.signatures)
        bridge.signFailure = null; vm.checkRecorded(); assertNotNull(vm.state.value.recorded); assertEquals(1, bridge.signatures)
    }
    @Test fun nativeCardCanSignWithZeroLegacyBalance() = fixture {
        approvals.nativeChallenge = true; bridge.snapshot = card.copy(balance = "0")
        val vm = signVm(); val expected = ready(vm)
        vm.sign("012345", expected)
        assertEquals(1, bridge.signatures)
        assertNull(vm.state.value.error)
    }
    @Test fun fullReceiptBatchIsHandledByBridgeBeforeSigning() = fixture {
        approvals.nativeChallenge = true; bridge.snapshot = card.copy(receiptCount = 32)
        val vm = signVm(); val expected = ready(vm)
        vm.sign("012345", expected)
        assertEquals(1, bridge.signatures)
    }
    @Test fun wrongPinClearsConsentAndAllowsExplicitRetryWithoutKeepingPin() = fixture {
        bridge.signFailure = AppFailure("PIN_INVALID"); val vm = signVm(); vm.sign("012345", ready(vm))
        assertFalse(vm.state.value.attempted); assertFalse(vm.state.value.consent); assertNull(pending.find(ProjectScope(1, "p1"), "r", null))
    }
    @Test fun bridgeAcceptanceWithoutRecordedDecisionRemainsUncertain() = fixture {
        approvals.recorded = null; val vm = signVm(); vm.sign("012345", ready(vm))
        assertNull(vm.state.value.recorded); assertTrue(vm.state.value.uncertain)
    }
    @Test fun quotaClaimIsBoundToExactGrantAndConnectionEpoch() = fixture {
        val vm = quotaVm(); val expected = requireNotNull(vm.claimConfirmation()); bridge.state.value = bridge.state.value.copy(connectionEpoch = 2)
        vm.claim("012345", expected); assertEquals(0, bridge.claims)
    }
    @Test fun quotaChangedWhilePinWasOpenNeverGetsClaimed() = fixture {
        val vm = quotaVm(); val expected = requireNotNull(vm.claimConfirmation()); quota.current = grant.copy(amount = "8")
        vm.claim("012345", expected); assertEquals(0, bridge.claims)
    }
    @Test fun ambiguousClaimCannotBeRepeatedAndReconciliationDoesNotClaim() = fixture {
        bridge.claimFailure = AppFailure("NETWORK_ERROR"); val vm = quotaVm(); val expected = requireNotNull(vm.claimConfirmation())
        vm.claim("012345", expected); vm.claim("012345", expected); assertEquals(1, bridge.claims); assertTrue(vm.state.value.claimUnknown)
        quota.current = grant.copy(status = "ACCEPTED"); vm.reconcileClaim()
        assertEquals(1, bridge.claims); assertEquals(1, bridge.reconciles); assertTrue(vm.state.value.claimComplete)
    }
    @Test fun unresolvedClaimSurvivesReopeningTheScreen() = fixture {
        pendingClaims += grant.id
        val vm = quotaVm()
        assertTrue(vm.state.value.claimUnknown); assertNull(vm.claimConfirmation()); assertEquals(0, bridge.claims)
    }
    @Test fun acceptedGrantNeedsMatchingReadbackBalance() = fixture {
        val vm = quotaVm(); val expected = requireNotNull(vm.claimConfirmation()); quota.balance = "6"
        // Acceptance observed after the write, not fabricated by the UI.
        bridge.claimFailure = AppFailure("NETWORK_ERROR"); vm.claim("012345", expected)
        quota.current = grant.copy(status = "ACCEPTED"); vm.reconcileClaim()
        assertFalse(vm.state.value.claimComplete); assertTrue(vm.state.value.claimUnknown)
    }
    @Test fun wrongOwnerAndExpiredGrantCannotOpenClaimPin() = fixture {
        val vm = quotaVm(); bridge.state.value = bridge.state.value.copy(ownerId = "other"); assertNull(vm.claimConfirmation())
        bridge.state.value = bridge.state.value.copy(ownerId = "owner"); now = 1200; assertNull(vm.claimConfirmation())
    }
}
