package com.example.smartcard.core.session

import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.util.UUID

sealed interface DeploymentMutation {
    val scope: ProjectScope
    val key: String
    data class Prepare(override val scope: ProjectScope, val draft: PrepareDraft, override val key: String = UUID.randomUUID().toString()) : DeploymentMutation
    data class Rollback(override val scope: ProjectScope, val draft: RollbackDraft, override val key: String = UUID.randomUUID().toString(), val baselineId: String? = null) : DeploymentMutation
}
data class PendingDeployment(val mutation: DeploymentMutation, val inFlight: Boolean)
sealed interface DeploymentSaved {
    data class Job(val value: Deployment) : DeploymentSaved
    data class Request(val value: ReleaseRequest, val baselineChanged: Boolean = false) : DeploymentSaved
}
data class RunAttempt(val scope: ProjectScope, val jobId: String)
class DeploymentOperations(private val repository: DeploymentRepository, private val runner: DeploymentRunner) {
    private val mutable = MutableStateFlow<PendingDeployment?>(null)
    val state = mutable.asStateFlow()
    private val attempted = MutableStateFlow<Set<RunAttempt>>(emptySet())
    val runs = attempted.asStateFlow()
    private val mutex = Mutex()
    fun retainGeneration(generation: Long?) {
        mutable.update { it?.takeIf { it.mutation.scope.sessionGeneration == generation } }
        attempted.update { entries -> entries.filter { it.scope.sessionGeneration == generation }.toSet() }
    }
    suspend fun start(operation: DeploymentMutation): AppResult<DeploymentSaved> = mutex.withLock {
        if (mutable.value != null) return@withLock AppResult.Failure(AppFailure("DEPLOYMENT_OPERATION_PENDING"))
        execute(operation, false)
    }
    suspend fun resume(scope: ProjectScope, key: String): AppResult<DeploymentSaved> = mutex.withLock {
        val operation = mutable.value?.mutation?.takeIf { it.scope == scope && it.key == key }
            ?: return@withLock AppResult.Failure(AppFailure("SCOPE_CHANGED"))
        execute(operation, true)
    }
    private suspend fun execute(operation: DeploymentMutation, replay: Boolean): AppResult<DeploymentSaved> {
        mutable.value = PendingDeployment(operation, true)
        try {
            val result = when (operation) {
                is DeploymentMutation.Prepare -> repository.prepare(operation.scope, operation.draft, operation.key, replay).map { DeploymentSaved.Job(it) }
                is DeploymentMutation.Rollback -> (operation.baselineId?.let { repository.rollbackReviewed(operation.scope,operation.draft,it,operation.key,replay) }
                    ?: repository.rollback(operation.scope,operation.draft,operation.key,replay)).map { DeploymentSaved.Request(it,operation.baselineId!=null&&it.baseDeploymentId!=operation.baselineId) }
            }
            val uncertain = result is AppResult.Failure && (result.error.code in setOf("NETWORK_ERROR", "INVALID_RESPONSE") || (result.error.status ?: 0) >= 500 || replay && result.error.status == 403)
            mutable.update { if (it?.mutation == operation) if (uncertain) PendingDeployment(operation, false) else null else it }
            return result
        } catch (cancelled: CancellationException) {
            mutable.update { if (it?.mutation == operation) PendingDeployment(operation, false) else it }
            throw cancelled
        }
    }
    suspend fun run(scope: ProjectScope, job: Deployment, actor: Account): AppResult<Unit> = mutex.withLock {
        val attempt = RunAttempt(scope, job.id)
        if (attempt in attempted.value) return@withLock AppResult.Failure(AppFailure("DEPLOYMENT_RUN_UNCERTAIN"))
        val latest = when (val response = repository.detail(scope, job.id)) { is AppResult.Success -> response.value; is AppResult.Failure -> return@withLock response }
        val context = when (val response = repository.context(scope, latest.requestId)) { is AppResult.Success -> response.value; is AppResult.Failure -> return@withLock response }
        val draft = context.draft()
        if (!DeploymentRules.canPrepare(context.request,actor) || !DeploymentRules.canRun(latest, actor, scope.projectId, context.review.frozen) || latest != job || draft == null ||
            draft.runnerId != job.runnerId || draft.groupId != job.groupId || draft.approvalId != job.approvalId)
            return@withLock AppResult.Failure(AppFailure("DEPLOYMENT_NOT_READY", 409))
        attempted.update { it + attempt }
        val result = runner.run(scope, latest)
        // An explicit authorization/validation refusal did not dispatch a job. Allow corrected input after another confirmation.
        if (result is AppResult.Failure && (result.error.status in setOf(401, 403, 422) || result.error.code=="BRIDGE_ROLE_CONTRACT_PENDING")) attempted.update { it - attempt }
        result
    }
}
private fun <T, R> AppResult<T>.map(transform: (T) -> R): AppResult<R> = when (this) { is AppResult.Success -> AppResult.Success(transform(value)); is AppResult.Failure -> this }
