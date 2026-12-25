package com.example.smartcard.domain.repository

import com.example.smartcard.domain.model.*

interface DeploymentRepository {
    suspend fun snapshot(scope: ProjectScope): AppResult<DeploymentSnapshot>
    suspend fun detail(scope: ProjectScope, id: String): AppResult<Deployment>
    suspend fun context(scope: ProjectScope, requestId: String): AppResult<PrepareContext>
    suspend fun prepare(scope: ProjectScope, draft: PrepareDraft, key: String, replay: Boolean = false): AppResult<Deployment>
    suspend fun rollbackReviewed(scope: ProjectScope, draft: RollbackDraft, baselineId: String, key: String, replay: Boolean = false): AppResult<ReleaseRequest> = rollback(scope,draft,key,replay)
    suspend fun rollback(scope: ProjectScope, draft: RollbackDraft, key: String, replay: Boolean = false): AppResult<ReleaseRequest>
}
interface DeploymentRunner {
    fun configure(scope: ProjectScope, url: String, pairing: String): AppResult<Unit>
    suspend fun run(scope: ProjectScope, job: Deployment): AppResult<Unit>
    fun retain(scope: ProjectScope?)
}
