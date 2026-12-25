package com.example.smartcard.data.repository

import com.example.smartcard.core.session.SessionStore
import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope

class DefaultDeploymentRepository(private val api: DeploymentApi, private val releases: ReleaseApi, private val approvals: ApprovalRepository,
    private val access: ProjectAccess) : DeploymentRepository {
    private suspend fun read(scope: ProjectScope, lease: SessionStore.Lease, id: String): Deployment {
        val job = api.detail(lease.serverUrl, lease.token, id)
        val row = releases.detail(lease.serverUrl, lease.token, job.requestId)
        require(job.id == id && row.id == job.requestId && row.projectId == scope.projectId && job.deviceId == row.deviceId)
        return job
    }
    override suspend fun snapshot(scope: ProjectScope) = access.execute(scope) { lease -> snapshot(scope, lease) }
    private suspend fun snapshot(scope: ProjectScope, lease: SessionStore.Lease): DeploymentSnapshot = coroutineScope {
        val historyCall = async { api.history(lease.serverUrl, lease.token, scope.projectId) }
        val catalog = releases.catalog(lease.serverUrl, lease.token, scope.projectId, archived = true)
        val history = historyCall.await()
        require(history.requests.all { it.projectId == scope.projectId })
        val requests = history.requests.associateBy { it.id }
        require(history.approvals.all { it.requestId in requests })
        require(history.revocations.all { event -> history.approvals.any { it.id == event.approvalId } })
        fun valid(job: Deployment) = requests[job.requestId]?.let { it.deviceId == job.deviceId && catalog.devices.any { device -> device.id == job.deviceId } } == true
        require(history.deployments.all(::valid))
        val devices = catalog.devices.map { device -> async { device.id to api.devices(lease.serverUrl, lease.token, device.id).also { result ->
            require(result.jobs.all { it.deviceId == device.id && valid(it) })
            require(result.currentId == null || result.jobs.any { it.id == result.currentId && it.status == "SUCCEEDED" })
        } } }.awaitAll().toMap()
        // Device endpoints may show a fresher status than the project history snapshot.
        val fresh = devices.values.flatMap { it.jobs }.associateBy { it.id }
        DeploymentSnapshot(history.copy(deployments = (history.deployments.map { fresh[it.id] ?: it } + fresh.values).distinctBy { it.id }), catalog, devices)
    }
    override suspend fun detail(scope: ProjectScope, id: String) = access.execute(scope) { read(scope, it, id) }
    override suspend fun context(scope: ProjectScope, requestId: String) = access.execute(scope) { lease ->
        val snapshot = snapshot(scope, lease)
        val review = approvals.review(scope, requestId).unwrap()
        val verification = approvals.verify(scope, requestId).unwrap()
        require(snapshot.history.requests.any { it.id == requestId && it.deviceId == review.request.deviceId })
        PrepareContext(snapshot, review, verification)
    }
    override suspend fun prepare(scope: ProjectScope, draft: PrepareDraft, key: String, replay: Boolean) = access.execute(scope, ProjectRole.APPROVER) { lease ->
        val row = releases.detail(lease.serverUrl, lease.token, draft.requestId)
        require(row.id == draft.requestId && row.projectId == scope.projectId)
        if (row.requesterId == lease.account.id) throw ApiFailure(AppFailure("SELF_DEPLOY_FORBIDDEN",403))
        if (!replay && context(scope, draft.requestId).unwrap().draft() != draft) throw ApiFailure(AppFailure("DEPLOYMENT_NOT_READY", 409))
        api.prepare(lease.serverUrl, lease.token, draft, key).also {
            require(it.requestId == row.id && it.deviceId == row.deviceId && it.runnerId == draft.runnerId && it.preparedBy == lease.account.id &&
                it.groupId == draft.groupId && it.approvalId == draft.approvalId)
        }
    }
    override suspend fun rollback(scope: ProjectScope, draft: RollbackDraft, key: String, replay: Boolean) = rollback(scope,draft,key,replay,null)
    override suspend fun rollbackReviewed(scope: ProjectScope, draft: RollbackDraft, baselineId: String, key: String, replay: Boolean) = rollback(scope,draft,key,replay,baselineId)
    private suspend fun rollback(scope: ProjectScope, draft: RollbackDraft, key: String, replay: Boolean, baselineId: String?) = access.execute(scope, ProjectRole.DEVELOPER) { lease ->
        if (draft.reason.isBlank() || draft.reason.length > 4096) throw ApiFailure(AppFailure("FORM_REASON"))
        val target = read(scope, lease, draft.targetId)
        val source = releases.detail(lease.serverUrl, lease.token, target.requestId)
        if (!replay) {
            val snapshot = snapshot(scope, lease)
            if (snapshot.rollbackTargets(target.deviceId).none { it.id == target.id }) throw ApiFailure(AppFailure("ROLLBACK_TARGET_INVALID", 409))
            if (baselineId != null && snapshot.devices[target.deviceId]?.currentId != baselineId) throw ApiFailure(AppFailure("REQUEST_REVIEW_CHANGED",409))
            val count = snapshot.catalog.requiredApprovals[source.environmentId]
            require(draft.approverIds.size == count && draft.approverIds.distinct().size == count && draft.approverIds.all { id ->
                id != lease.account.id && snapshot.catalog.members.any { it.id == id && ProjectRole.APPROVER in it.roles }
            })
        }
        api.rollback(lease.serverUrl, lease.token, draft, key).also {
            require(it.projectId == scope.projectId && it.action == "ROLLBACK" && it.targetDeploymentId == target.id && it.deviceId == target.deviceId &&
                it.artifactId == source.artifactId && it.requesterId == lease.account.id && it.approverIds == draft.approverIds && it.status == "DRAFT")
        }
    }
}
private fun <T> AppResult<T>.unwrap(): T = when (this) { is AppResult.Success -> value; is AppResult.Failure -> throw ApiFailure(error) }
