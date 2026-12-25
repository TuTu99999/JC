package com.example.smartcard.ui.deployments

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.smartcard.core.session.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*

data class DeploymentState(val scope: ProjectScope? = null, val account: Account? = null, val loading: Boolean = true, val busy: Boolean = false,
    val error: AppFailure? = null, val conflict: Boolean = false, val snapshot: DeploymentSnapshot? = null, val context: PrepareContext? = null,
    val job: Deployment? = null, val targetId: String? = null, val approvers: List<String> = emptyList(), val reason: String = "", val acknowledged: Boolean = false,
    val query: String = "", val status: String? = null, val device: String? = null, val kind: String? = null,
    val pending: PendingDeployment? = null, val runAttempted: Boolean = false, val saved: DeploymentSaved? = null) {
    val developer get() = scope?.let { account?.hasRole(it.projectId, ProjectRole.DEVELOPER) } == true
    val approver get() = scope?.let { account?.let { actor -> RoleMigrationPolicy.canDeploy(actor, it.projectId) } } == true
    val editable get() = !loading && !busy && !conflict && snapshot != null && pending == null
    val target get() = snapshot?.history?.deployments?.find { it.id == targetId }
    val targetRequest get() = target?.let { snapshot?.request(it) }
    val required get() = targetRequest?.let { snapshot?.catalog?.requiredApprovals?.get(it.environmentId) } ?: 0
    val targets get() = snapshot?.rollbackTargets(device).orEmpty()
    val eligibleApprovers get() = snapshot?.catalog?.members.orEmpty().filter { it.id != account?.id && ProjectRole.APPROVER in it.roles }.distinctBy { it.id }
}

class DeploymentViewModel(private val route: String, private val requestId: String?, private val deploymentId: String?, private val deviceId: String?,
    auth: AuthRepository, projects: ProjectRepository, private val repository: DeploymentRepository, private val operations: DeploymentOperations,
    private val runner: DeploymentRunner, private val connections: ConnectionRepository, suppliedScope: CoroutineScope? = null) : ViewModel() {
    private val work = suppliedScope ?: viewModelScope
    private val mutable = MutableStateFlow(DeploymentState())
    val state = combine(mutable, operations.state, operations.runs) { value, pending, runs -> value.copy(
        pending = pending?.takeIf { it.mutation.scope.sessionGeneration == value.scope?.sessionGeneration }, runAttempted = value.job?.let { RunAttempt(value.scope!!, it.id) in runs } == true)
    }.stateIn(work, SharingStarted.Eagerly, DeploymentState())
    private var load: Job? = null
    private var mutation: Job? = null
    private var poll: Job? = null
    private var active = false
    init { work.launch {
        combine(auth.state, projects.state) { account, project ->
            val session = account.session; val selected = project.selected
            if (session != null && selected != null && project.generation == session.generation && session.account.canRead(selected.id))
                ProjectScope(session.generation, selected.id) to session.account else null
        }.distinctUntilChanged().collect { context ->
            load?.cancel(); mutation?.cancel(); poll?.cancel()
            mutable.value = DeploymentState(scope = context?.first, account = context?.second, device = deviceId,
                targetId = if (route == "rollback") deploymentId else null, loading = context != null)
            if (context != null) refresh()
        }
    } }
    fun query(value: String) { mutable.update { it.copy(query = value) } }
    fun filter(kind: String, value: String?) { mutable.update { when (kind) {
        "status" -> it.copy(status = value); "device" -> it.copy(device = value); else -> it.copy(kind = value)
    } } }
    fun reason(value: String) { if (state.value.editable) mutable.update { it.copy(reason = value, error = null) } }
    fun acknowledge(value: Boolean) { if (state.value.editable) mutable.update { it.copy(acknowledged = value) } }
    fun choose(kind: String, ids: List<String>) {
        val s = state.value
        if (!s.editable || !s.developer) return
        if (kind == "target") {
            val id = ids.singleOrNull()?.takeIf { id -> s.targets.any { it.id == id } } ?: return
            if (s.targetId != id) mutable.update { it.copy(targetId = id, approvers = emptyList(), error = null) }
        } else if (kind == "approvers" && ids.distinct().size == ids.size && ids.all { id -> s.eligibleApprovers.any { it.id == id } })
            mutable.update { it.copy(approvers = ids, error = null) }
    }
    fun refresh() {
        val s = mutable.value; val scope = s.scope ?: return
        if (s.busy) return
        load?.cancel(); poll?.cancel()
        mutable.update { it.copy(loading = true, error = null, conflict = false, acknowledged = false, context = null, job = null) }
        load = work.launch {
            try {
                val context = if (route == "prepare") repository.context(scope, requestId ?: throw LoadError(AppFailure("NOT_FOUND", 404))).data() else null
                val jobId = if (route == "deployment_detail") deploymentId ?: throw LoadError(AppFailure("NOT_FOUND", 404)) else null
                val (snapshot, jobResult) = coroutineScope {
                    val jobCall = jobId?.let { async { repository.detail(scope, it) } }
                    (context?.snapshot ?: repository.snapshot(scope).data()) to jobCall?.await()
                }
                val job = jobResult?.data()
                val pending = operations.state.value?.mutation?.takeIf { it.scope == scope }
                update(scope) { old ->
                    val restored = (pending as? DeploymentMutation.Rollback)?.draft?.takeIf { route == "rollback" }
                    val targets = snapshot.rollbackTargets(old.device)
                    val target = restored?.targetId ?: old.targetId?.takeIf { id -> targets.any { it.id == id } }
                    old.copy(loading = false, snapshot = snapshot, context = context, job = job, targetId = target,
                        approvers = restored?.approverIds ?: old.approvers.takeIf { target == old.targetId }.orEmpty(), reason = restored?.reason ?: old.reason)
                }
                schedulePoll()
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (error: LoadError) { update(scope) { it.copy(loading = false, error = error.failure, snapshot = null, context = null, job = null) } }
        }
    }
    fun prepareDraft(): Pair<ProjectScope, PrepareDraft>? {
        val s = state.value
        if (!s.editable || !s.approver || !s.acknowledged) return invalid("DEPLOYMENT_CONFIRM_REQUIRED")
        if (s.context?.request?.let { DeploymentRules.canPrepare(it, s.account!!) } != true) return invalid("SELF_DEPLOY_FORBIDDEN")
        val draft = s.context?.draft() ?: return invalid("DEPLOYMENT_NOT_READY")
        return s.scope!! to draft
    }
    fun rollbackDraft(): Pair<ProjectScope, RollbackDraft>? {
        val s = state.value
        if (!s.editable || !s.developer) return null
        if (s.target == null || s.targets.none { it.id == s.targetId }) return invalid("ROLLBACK_TARGET_INVALID")
        if (s.required !in 1..2 || s.approvers.size != s.required || s.approvers.distinct().size != s.required ||
            s.approvers.any { id -> s.eligibleApprovers.none { it.id == id } }) return invalid("FORM_APPROVERS")
        if (s.reason.trim().isEmpty() || s.reason.trim().length > 4096) return invalid("FORM_REASON")
        return s.scope!! to RollbackDraft(s.targetId!!, s.approvers, s.reason.trim())
    }
    private fun <T> invalid(code: String): T? { mutable.update { it.copy(error = AppFailure(code)) }; return null }
    fun prepare(expected: Pair<ProjectScope, PrepareDraft>) { if (prepareDraft() == expected) mutate { operations.start(DeploymentMutation.Prepare(expected.first, expected.second)) } }
    fun rollbackConfirmation(): RollbackConfirmation? {
        val (scope,draft)=rollbackDraft() ?: return null
        val s=state.value;val target=s.target ?: return null
        val currentId=s.snapshot?.devices?.get(target.deviceId)?.currentId ?: return null
        val current=s.snapshot.history.deployments.find { it.id==currentId } ?: return null
        return RollbackConfirmation(scope,draft,target,current,s.required)
    }
    fun rollback(expected: RollbackConfirmation) {
        if(rollbackConfirmation()==expected)mutate { operations.start(DeploymentMutation.Rollback(expected.scope,expected.draft,baselineId=expected.current.id)) }
    }
    fun resume(key: String) {
        val s = state.value; val pending = s.pending ?: return
        if (s.busy || pending.inFlight || pending.mutation.scope != s.scope || pending.mutation.key != key) return
        mutate { operations.resume(s.scope!!, key) }
    }
    private fun mutate(call: suspend () -> AppResult<DeploymentSaved>) {
        val scope = mutable.value.scope ?: return
        mutable.update { it.copy(busy = true, error = null) }
        mutation = work.launch { when (val result = call()) {
            is AppResult.Success -> update(scope) { it.copy(busy = false, saved = result.value) }
            is AppResult.Failure -> update(scope) { it.copy(busy = false, error = result.error, conflict = result.error.status == 409) }
        } }
    }
    fun run(expectedScope: ProjectScope, expectedJob: Deployment) {
        val s = state.value; val job = s.job ?: return
        if (!RoleMigrationPolicy.bridgeRunAvailable) { mutable.update { it.copy(error = AppFailure("BRIDGE_ROLE_CONTRACT_PENDING")) }; return }
        if (s.snapshot?.request(job)?.let { DeploymentRules.canPrepare(it, s.account!!) } != true) return
        if (s.scope != expectedScope || job != expectedJob || !s.editable || s.runAttempted || !DeploymentRules.canRun(job, s.account!!, s.scope.projectId, s.snapshot!!.catalog.frozen)) return
        when (val configured = connections.configure(s.scope) { url, pairing -> runner.configure(s.scope, url, pairing) }) {
            is AppResult.Failure -> { mutable.update { it.copy(error = configured.error) }; return }; else -> Unit
        }
        mutable.update { it.copy(busy = true, error = null) }; poll?.cancel()
        mutation = work.launch {
            val result = operations.run(s.scope, job, s.account)
            update(s.scope) { it.copy(busy = false, error = (result as? AppResult.Failure)?.error, conflict = (result as? AppResult.Failure)?.error?.status == 409) }
            checkResult()
        }
    }
    fun visible(active: Boolean) { this.active = active; if (active) schedulePoll() else poll?.cancel() }
    fun checkResult() {
        val s = mutable.value; val scope = s.scope ?: return; val job = s.job ?: return
        if (s.busy) return
        load?.cancel()
        load = work.launch {
            when (val result = repository.detail(scope, job.id)) {
                is AppResult.Success -> update(scope) { it.copy(job = result.value, error = if (result.value.status != "PREPARED") null else it.error) }
                is AppResult.Failure -> update(scope) { it.copy(error = result.error) }
            }
            schedulePoll()
        }
    }
    private fun schedulePoll() {
        poll?.cancel()
        val s = mutable.value
        val attempted = s.job?.let { RunAttempt(s.scope!!, it.id) in operations.runs.value } == true
        if (active && route == "deployment_detail" && !s.busy && (s.job?.status == "STARTED" || s.job?.status == "PREPARED" && attempted))
            poll = work.launch { delay(3000); checkResult() }
    }
    fun consumeSaved() { mutable.update { it.copy(saved = null) } }
    private fun update(scope: ProjectScope, transform: (DeploymentState) -> DeploymentState) { mutable.update { if (it.scope == scope) transform(it) else it } }
}
private class LoadError(val failure: AppFailure) : Exception()
private fun <T> AppResult<T>.data(): T = when (this) { is AppResult.Success -> value; is AppResult.Failure -> throw LoadError(error) }
