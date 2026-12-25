package com.example.smartcard

import com.example.smartcard.core.session.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class DeploymentRulesTest {
    @Test fun prepareUsesWholeEffectiveGroupAndBackendVerification() {
        val context = context()
        assertEquals("group", context.draft()!!.groupId)
        assertNull(context.draft()!!.approvalId)
        assertNull(context.copy(verification = context.verification.copy(canDeploy = false)).draft())
        assertNull(context.copy(verification = context.verification.copy(checks = listOf(VerificationCheck("hash", false, null)))).draft())
        assertNull(context.copy(review = context.review.copy(group = context.review.group!!.copy(status = "CONSUMED"))).draft())
        assertNull(context.copy(review = context.review.copy(frozen = true)).draft())
        assertNull(context.copy(snapshot = context.snapshot.copy(catalog = context.snapshot.catalog.copy(devices = emptyList()))).draft())
    }
    @Test fun legacyPrepareCannotBypassGroupPolicy() {
        val context = context()
        val approval = ApprovalRecord("approval", "request", 1, "reviewer", "card", 1, "hash", "1", "ISSUED", 2000, true, emptyList())
        assertNull(context.copy(review = context.review.copy(group = null, approvals = listOf(approval))).draft())
        assertEquals("approval", context.copy(review = context.review.copy(request = row().copy(requiredCount = null), group = null, approvals = listOf(approval))).draft()!!.approvalId)
    }
    @Test fun runRequiresSamePreparerOperatorUnfrozenPreparedJob() {
        val user = actor()
        assertTrue(DeploymentRules.canRun(job(), user, "project", false))
        assertFalse(DeploymentRules.canRun(job(), user, "project", true))
        assertFalse(DeploymentRules.canRun(job().copy(preparedBy = "other"), user, "project", false))
        assertFalse(DeploymentRules.canRun(job(), user.copy(isAdmin = true, memberships = emptyList()), "project", false))
        for (status in listOf("STARTED", "UNKNOWN", "FAILED", "SUCCEEDED", "CANCELLED", "FUTURE")) assertFalse(DeploymentRules.canRun(job().copy(status = status), user, "project", false))
    }
    @Test fun rollbackUsesServerCurrentPointerAndOnlyOldSuccessfulJobs() {
        val old = job().copy(id = "old", status = "SUCCEEDED")
        val current = job().copy(id = "current", status = "SUCCEEDED")
        val snapshot = context().snapshot.copy(history = history().copy(deployments = listOf(old, current, job().copy(id = "failed", status = "FAILED"))),
            devices = mapOf("device" to DeviceJobs("current", listOf(old, current))))
        assertEquals(listOf("old"), snapshot.rollbackTargets("device").map { it.id })
        assertTrue(snapshot.copy(devices = emptyMap()).rollbackTargets("device").isEmpty())
        assertTrue(snapshot.rollbackTargets("other").isEmpty())
    }
    @Test fun rollbackDraftCanSubmitButCannotUseNormalEditForm() {
        val rollback = row().copy(action = "ROLLBACK", status = "DRAFT", requesterId = "operator")
        assertTrue(ReleaseActions.submittable(rollback, actor()))
        assertFalse(ReleaseActions.editable(rollback, actor()))
        assertFalse(ReleaseActions.submittable(rollback.copy(requesterId = "other"), actor()))
    }
    @Test fun uncertainPrepareReplaysOriginalKeyAndDraftAcrossNavigation() = runBlocking {
        val repo = Repository(); val coordinator = DeploymentOperations(repo, Runner())
        val operation = DeploymentMutation.Prepare(ProjectScope(1, "project"), PrepareDraft("request", "runner", "group", null))
        repo.fail = true
        assertTrue(coordinator.start(operation) is AppResult.Failure)
        coordinator.retainGeneration(1)
        assertNotNull(coordinator.state.value)
        assertTrue(coordinator.start(operation.copy(draft = operation.draft.copy(runnerId = "other"))) is AppResult.Failure)
        repo.fail = false
        assertTrue(coordinator.resume(operation.scope, operation.key) is AppResult.Success)
        assertEquals(listOf(operation.key, operation.key), repo.keys)
        assertEquals(listOf(false, true), repo.replays)
        assertNull(coordinator.state.value)
        coordinator.retainGeneration(null)
    }
    @Test fun runIsNeverRetriedWhenBridgeReplyIsLostAndJournalSurvivesProjectSwitch() = runBlocking {
        val runner = Runner(); val coordinator = DeploymentOperations(Repository(), runner)
        val scope = ProjectScope(1, "project")
        assertTrue(coordinator.run(scope, job(), actor()) is AppResult.Failure)
        coordinator.retainGeneration(1)
        assertTrue(coordinator.run(scope, job(), actor()) is AppResult.Failure)
        assertEquals(1, runner.calls)
        assertEquals(1, coordinator.runs.value.size)
        coordinator.retainGeneration(2)
        assertTrue(coordinator.runs.value.isEmpty())
    }
    @Test fun explicitBridgePairingRefusalAllowsCorrectedConfiguration() = runBlocking {
        val runner = Runner().apply { status = 401 }
        val coordinator = DeploymentOperations(Repository(), runner)
        val scope = ProjectScope(1, "project")
        assertTrue(coordinator.run(scope, job(), actor()) is AppResult.Failure)
        assertTrue(coordinator.runs.value.isEmpty())
        runner.status = null
        coordinator.run(scope, job(), actor())
        assertEquals(2, runner.calls)
        assertEquals(1, coordinator.runs.value.size)
    }
    private class Repository : DeploymentRepository {
        var fail = false; val keys = mutableListOf<String>(); val replays = mutableListOf<Boolean>()
        override suspend fun snapshot(scope: ProjectScope) = AppResult.Success(context().snapshot)
        override suspend fun detail(scope: ProjectScope, id: String) = AppResult.Success(job())
        override suspend fun context(scope: ProjectScope, requestId: String) = AppResult.Success(DeploymentRulesTest.context())
        override suspend fun prepare(scope: ProjectScope, draft: PrepareDraft, key: String, replay: Boolean): AppResult<Deployment> {
            keys.add(key); replays.add(replay)
            return if (fail) AppResult.Failure(AppFailure("NETWORK_ERROR")) else AppResult.Success(job())
        }
        override suspend fun rollback(scope: ProjectScope, draft: RollbackDraft, key: String, replay: Boolean): AppResult<ReleaseRequest> = error("unused")
    }
    private class Runner : DeploymentRunner {
        var calls = 0
        var status: Int? = null
        override fun configure(scope: ProjectScope, url: String, pairing: String) = AppResult.Success(Unit)
        override fun retain(scope: ProjectScope?) = Unit
        override suspend fun run(scope: ProjectScope, job: Deployment): AppResult<Unit> { calls++; return AppResult.Failure(AppFailure(if (status == null) "NETWORK_ERROR" else "BRIDGE_PAIRING_REQUIRED", status)) }
    }
    companion object {
        private fun actor() = Account("operator", "operator", true, false, listOf(Membership("project", "Project", ProjectRole.APPROVER), Membership("project", "Project", ProjectRole.DEVELOPER)))
        private fun row() = ReleaseRequest("request", "release", "project", "apk", "env", "device", "creator", listOf("a", "b"), "Reason", "RELEASE", "APPROVED", 1, listOf("a", "b"), 2, 2, "APPROVED", true, false)
        private fun job() = Deployment("job", "request", null, "group", "device", "runner", "operator", "PREPARED", null, null, 1000, null, null, null)
        private fun history() = ProjectHistory(listOf(row()), emptyList(), listOf(job()), emptyList())
        private fun context(): PrepareContext {
            val catalog = ReleaseCatalog(emptyList(), emptyList(), listOf(ReleaseDevice("device", "env", "Device", "emulator-1", "runner")), emptyList(), mapOf("env" to 2), false)
            val apk = Artifact("apk", "project", "app", "1", "1", "hash", "cert", 10, emptyList(), null, null)
            val review = ApprovalReview(row(), ApkComparison(null, null, apk, emptyList(), emptyList(), emptyList(), "version"), emptyList(),
                ApprovalGroup("group", "request", 1, 2, 2, "APPROVED", true, emptyList(), emptyList(), "hash"), false)
            return PrepareContext(DeploymentSnapshot(history(), catalog, emptyMap()), review, ReleaseVerification(emptyList(), 1000, true, emptyList()))
        }
    }
}
