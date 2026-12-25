package com.example.smartcard.domain.repository

import com.example.smartcard.domain.model.*
import java.io.File

interface InventoryRepository {
    suspend fun artifacts(scope: ProjectScope): AppResult<List<Artifact>>
    suspend fun allArtifacts(scope: ProjectScope): AppResult<List<Artifact>> = artifacts(scope)
    suspend fun archive(scope: ProjectScope, artifact: Artifact, reason: String, key: String, replay: Boolean = false): AppResult<Artifact> = AppResult.Failure(AppFailure("FEATURE_UNSUPPORTED"))
    suspend fun catalog(scope: ProjectScope): AppResult<ReleaseCatalog>
    /** The catalog with archived APKs too, for screens that show old requests. */
    suspend fun fullCatalog(scope: ProjectScope): AppResult<ReleaseCatalog> = when (val c = catalog(scope)) {
        is AppResult.Success -> when (val all = allArtifacts(scope)) { is AppResult.Success -> AppResult.Success(c.value.copy(artifacts = all.value)); is AppResult.Failure -> all }
        is AppResult.Failure -> c
    }
    suspend fun upload(scope: ProjectScope, file: File, sha256: String, key: String): AppResult<Artifact>
    suspend fun uploadWithProgress(scope: ProjectScope, file: File, sha256: String, key: String, progress: (Long, Long) -> Unit): AppResult<Artifact> = upload(scope,file,sha256,key)
}
interface ReleaseRepository {
    suspend fun list(scope: ProjectScope): AppResult<List<ReleaseRequest>>
    suspend fun detail(scope: ProjectScope, id: String): AppResult<ReleaseRequest>
    suspend fun save(scope: ProjectScope, draft: ReleaseDraft, id: String?, revision: Int?, key: String): AppResult<ReleaseRequest>
    suspend fun replaySave(scope: ProjectScope, draft: ReleaseDraft, id: String?, revision: Int?, key: String): AppResult<ReleaseRequest> = save(scope,draft,id,revision,key)
    suspend fun replayAct(scope: ProjectScope, id: String, revision: Int, action: String, reason: String?, key: String): AppResult<ReleaseRequest> = act(scope,id,revision,action,reason,key)
    suspend fun act(scope: ProjectScope, id: String, revision: Int, action: String, reason: String?, key: String): AppResult<ReleaseRequest>
    /** The backend takes submit and resubmit only with the Developer's card proof: prepare, let the card sign, then [submitSigned]. */
    suspend fun prepareSubmission(scope: ProjectScope, id: String, revision: Int, action: String, key: String): AppResult<String> = AppResult.Failure(AppFailure("FEATURE_UNSUPPORTED"))
    suspend fun submitSigned(scope: ProjectScope, id: String, revision: Int, action: String, proof: String, key: String, replay: Boolean): AppResult<ReleaseRequest> = AppResult.Failure(AppFailure("FEATURE_UNSUPPORTED"))
}
