package com.example.smartcard.ui.releases

import android.net.Uri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.smartcard.data.local.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import java.util.UUID
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*

typealias DraftFields = RequestFields
data class UploadInfo(val name: String, val size: Long, val sha256: String)
data class ReleaseScreenState(val scope: ProjectScope? = null, val account: Account? = null,
    val includeArchived: Boolean = false, val archiveTarget: Artifact? = null, val loading: Boolean = true, val busy: Boolean = false, val error: AppFailure? = null,
    val catalog: ReleaseCatalog? = null, val artifacts: List<Artifact> = emptyList(), val requests: List<ReleaseRequest> = emptyList(),
    val detail: ReleaseRequest? = null, val draft: DraftFields = DraftFields(), val filter: String = "all", val query: String = "",
    val savedId: String? = null, val upload: UploadInfo? = null, val uploaded: Artifact? = null,
    val uncertain: Boolean = false, val conflict: Boolean = false, val projectName: String = "",
    val formStep: RequestFormStep = RequestFormStep.ARTIFACT, val writePhase: ReleaseWritePhase = ReleaseWritePhase.NONE,
    val transfer: UploadTransfer? = null, val duplicateUpload: Boolean = false, val retryable: Boolean = false, val pendingWrite: ReleaseWriteSummary? = null, val rollbackSnapshot: DeploymentSnapshot? = null, val rollbackError: AppFailure? = null) {
    val developer get() = scope?.let { account?.hasRole(it.projectId, ProjectRole.DEVELOPER) } == true
    val editable get() = !loading && !busy && !uncertain && !conflict && catalog != null && developer && (detail == null || ReleaseActions.editable(detail, account!!))
    val rollbackReady get() = detail?.let { row -> row.action != "ROLLBACK" || rollbackSnapshot?.let { data ->
        val target=data.history.deployments.find { it.id==row.targetDeploymentId }
        target!=null&&target.status=="SUCCEEDED"&&target.deviceId==row.deviceId&&data.request(target)?.artifactId==row.artifactId&&
            data.devices[row.deviceId]?.currentId==row.baseDeploymentId&&row.baseDeploymentId!=null&&row.baseDeploymentId!=row.targetDeploymentId
    } == true } ?: false
    val formDirty get() = draft != RequestFields() && (detail == null || draft != RequestFields(detail.artifactId,detail.environmentId,detail.deviceId,detail.approverIds,detail.reason))
    val visibleRequests get() = requests.filter { row ->
        (filter != "mine" || row.requesterId == account?.id) &&
        (filter != "pending" || account?.let { actor -> SigningRules.assigned(row, actor) &&
            row.status in setOf("PENDING_APPROVAL", "PARTIALLY_APPROVED") && actor.id !in row.signedApproverIds && !row.invalidated } == true) &&
        (query.isBlank() || listOf(row.releaseId, row.reason, row.status).any { it.contains(query, true) })
    }
    val visibleArtifacts get() = artifacts.filter { query.isBlank() || listOf(it.packageName, it.versionName, it.versionCode, it.sha256).any { value -> value.contains(query, true) } }
}

/** One instance per Fragment destination; no token or Activity reference enters UI state. */
class ReleaseFeatureViewModel(private val route: String, private val requestId: String?, private val auth: AuthRepository,
    private val projects: ProjectRepository, private val inventory: InventoryRepository,
    private val releases: ReleaseRepository, private val files: ApkSource, private val initialFilter: String = "all", private val initialArtifact: String? = null, private val deployments: DeploymentRepository? = null, suppliedScope: CoroutineScope? = null,
    /** The Developer's card signs submissions: (scope, challenge id, PIN) -> proof JSON. */
    private val signSubmission: (suspend (ProjectScope, String, String) -> AppResult<String>)? = null) : ViewModel() {
    private val work = suppliedScope ?: viewModelScope
    private var contextVersion = 0L
    private val mutable = MutableStateFlow(ReleaseScreenState())
    val state = mutable.asStateFlow()
    private var load: Job? = null
    private var operation: Job? = null
    private var staged: StagedApk? = null
    private var retry: (() -> Unit)? = null
    private var initializedForm = false
    init {
        work.launch {
            combine(auth.state, projects.state) { auth, project ->
                val session = auth.session
                val selected = project.selected
                if (session != null && selected != null && project.generation == session.generation && session.account.canRead(selected.id))
                    Triple(ProjectScope(session.generation, selected.id), session.account, selected.name) else null
            }.distinctUntilChanged().collect { context ->
                contextVersion++
                load?.cancel(); operation?.cancel(); staged?.file?.delete(); staged = null
                initializedForm = false; retry = null
                mutable.value = ReleaseScreenState(scope = context?.first, account = context?.second, projectName = context?.third.orEmpty(), loading = context != null, filter = initialFilter.takeIf { it in setOf("all", "mine", "pending") } ?: "all")
                if (context != null) refresh()
            }
        }
    }
    fun query(value: String) { mutable.update { it.copy(query = value) } }
    fun filter(value: String) { mutable.update { it.copy(filter = value) } }
    fun reason(value: String) { if (state.value.editable) mutable.update { it.copy(draft = it.draft.copy(reason = value), error = null) } }
    fun choose(kind: String, ids: List<String>) {
        if (!state.value.editable) return
        mutable.update { old ->
            val draft = when (kind) {
                "artifact" -> old.draft.copy(artifact = ids.singleOrNull())
                "environment" -> if (old.draft.environment == ids.singleOrNull()) old.draft else old.draft.copy(environment = ids.singleOrNull(), device = null, approvers = emptyList())
                "device" -> old.draft.copy(device = ids.singleOrNull())
                "approvers" -> old.draft.copy(approvers = ids.distinct())
                else -> old.draft
            }
            old.copy(draft = draft, error = null)
        }
    }
    fun refresh() {
        val scope = state.value.scope ?: return
        if (state.value.busy || state.value.uncertain) return
        load?.cancel()
        load = work.launch {
            mutable.update { it.copy(loading = true, error = null, conflict = false) }
            try {
                when (route) {
                    "artifacts" -> {
                        val rows = (if(state.value.includeArchived)inventory.allArtifacts(scope)else inventory.artifacts(scope)).valueOrThrow()
                        update(scope) { it.copy(artifacts = rows, loading = false) }
                    }
                    "requests" -> {
                        val (rows, apks) = coroutineScope {
                            val list = async { releases.list(scope) }
                            val apks = inventory.artifacts(scope)
                            list.await().valueOrThrow() to apks.valueOrThrow()
                        }
                        update(scope) { it.copy(requests = rows, artifacts = apks, loading = false) }
                    }
                    "request_form", "request_detail" -> {
                        val id = state.value.detail?.id ?: requestId
                        val (catalog, detail) = coroutineScope {
                            val detailCall = id?.let { async { releases.detail(scope, it) } }
                            (if (route == "request_detail") inventory.fullCatalog(scope) else inventory.catalog(scope)).valueOrThrow() to detailCall?.await()?.valueOrThrow()
                        }
                        if (route == "request_detail" && detail == null) throw LoadFailure(AppFailure("NOT_FOUND", 404))
                        val rollback = if(detail?.action=="ROLLBACK")deployments?.snapshot(scope)else null
                        update(scope) { old ->
                            val draft = if (route == "request_form" && !initializedForm && detail != null) DraftFields(detail.artifactId, detail.environmentId, detail.deviceId, detail.approverIds, detail.reason) else if (route == "request_form" && !initializedForm && initialArtifact != null && catalog.artifacts.any { it.id == initialArtifact && it.projectId == scope.projectId }) old.draft.copy(artifact = initialArtifact) else old.draft
                            old.copy(catalog = catalog, artifacts = catalog.artifacts, detail = detail, draft = draft, loading = false,
                                rollbackSnapshot=(rollback as? AppResult.Success)?.value,rollbackError=(rollback as? AppResult.Failure)?.error)
                        }
                        initializedForm = true
                    }
                    else -> update(scope) { it.copy(loading = false) }
                }
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (error: LoadFailure) { update(scope) { it.copy(loading = false, error = error.failure, catalog = null, detail = null, requests = emptyList(), artifacts = emptyList()) } }
        }
    }
    fun includeArchived(value: Boolean) {
        if(route!="artifacts" || state.value.busy || state.value.uncertain || state.value.includeArchived==value) return
        mutable.update { it.copy(includeArchived=value) };refresh()
    }
    fun archive(expectedScope: ProjectScope, artifact: Artifact, reason: String) {
        val s=state.value
        if(route!="artifacts" || s.scope!=expectedScope || s.busy || s.loading || s.uncertain || !s.developer ||
            artifact.uploadedBy!=s.account?.id || s.artifacts.find { it.id==artifact.id }!=artifact) return
        if(reason.trim().isEmpty() || reason.trim().length>4096) { mutable.update { it.copy(error=AppFailure("FORM_REASON")) };return }
        val key=UUID.randomUUID().toString();val body=reason.trim()
        fun send(replay:Boolean) {
            mutable.update { it.copy(busy=true,error=null,archiveTarget=artifact) }
            operation=work.launch {
                val result=inventory.archive(expectedScope,artifact,body,key,replay)
                if(state.value.scope!=expectedScope) return@launch
                when(result) {
                    is AppResult.Success -> {
                        retry=null
                        mutable.update { it.copy(busy=false,uncertain=false,retryable=false,archiveTarget=null,
                            artifacts=it.artifacts.map { row -> if(row.id==artifact.id)result.value else row }.filter { row -> it.includeArchived || row.archivedAt==null }) }
                    }
                    is AppResult.Failure -> {
                        val unknown=result.error.code in setOf("NETWORK_ERROR","INVALID_RESPONSE") || (result.error.status ?: 0)>=500
                        if(!unknown) retry=null
                        mutable.update { it.copy(busy=false,error=result.error,uncertain=unknown,retryable=unknown,archiveTarget=artifact,
                            conflict=result.error.status==409) }
                    }
                }
            }
        }
        retry={send(true)};send(false)
    }
    fun nextStep() {
        val s = state.value; val catalog = s.catalog ?: return; val actor = s.account ?: return; val scope = s.scope ?: return
        if (!s.editable || s.formStep == RequestFormStep.REVIEW) return
        val error = RequestFormRules.error(s.draft,catalog,actor,scope.projectId,s.formStep == RequestFormStep.ARTIFACT)
        if (error != null) { mutable.update { it.copy(error = AppFailure(error)) }; return }
        mutable.update { it.copy(formStep = RequestFormStep.entries[s.formStep.ordinal + 1], error = null) }
    }
    fun previousStep() {
        val s = state.value
        if (!s.busy && !s.loading && !s.uncertain && s.formStep != RequestFormStep.ARTIFACT)
            mutable.update { it.copy(formStep = RequestFormStep.entries[s.formStep.ordinal - 1], error = null) }
    }
    fun reload() {
        if (state.value.busy || state.value.loading) return
        if (state.value.uncertain) { retry?.invoke(); return }
        initializedForm = false
        mutable.update { it.copy(formStep = RequestFormStep.ARTIFACT) }
        refresh()
    }
    fun confirmation(submit: Boolean): RequestConfirmation? {
        val s = state.value; val scope = s.scope ?: return null; val catalog = s.catalog ?: return null; val actor = s.account ?: return null
        if (route != "request_form" || !s.editable || s.formStep != RequestFormStep.REVIEW) return null
        val error = RequestFormRules.error(s.draft,catalog,actor,scope.projectId)
        if (error != null || submit && catalog.frozen) {
            mutable.update { it.copy(error = AppFailure(error ?: "PROJECT_FROZEN")) }; return null
        }
        val d = s.draft
        return RequestConfirmation(scope,ReleaseDraft(scope.projectId,d.artifact!!,d.environment!!,d.device!!,d.approvers,d.reason.trim()),s.detail?.id,s.detail?.revision,submit,catalog)
    }
    fun save() { confirmation(false)?.let { save(it) } }
    fun save(expected: RequestConfirmation, pin: String? = null) {
        if (confirmation(expected.submit) != expected) return
        val existing = state.value.detail
        var dispatched = false
        mutate(ReleaseWritePhase.SAVING,ReleaseWriteSummary(ReleaseWritePhase.SAVING,expected.id,expected.draft,revision = expected.revision), { operationKey,replay ->
            if (!replay) {
                when (val fresh = inventory.catalog(expected.scope)) {
                    is AppResult.Failure -> return@mutate fresh
                    is AppResult.Success -> if (!RequestFormRules.sameReview(expected.catalog,fresh.value,expected.draft)) {
                        update(expected.scope) { it.copy(catalog = fresh.value,formStep = if(expected.catalog.artifacts.find { a -> a.id == expected.draft.artifactId } != fresh.value.artifacts.find { a -> a.id == expected.draft.artifactId })RequestFormStep.ARTIFACT else RequestFormStep.TARGET) }
                        return@mutate AppResult.Failure(AppFailure("REQUEST_REVIEW_CHANGED",409))
                    }
                }
            }
            if (!replay && existing != null && RequestFormRules.matches(existing,expected.draft)) return@mutate AppResult.Success(existing)
            dispatched = true
            if (replay) releases.replaySave(expected.scope,expected.draft,expected.id,expected.revision,operationKey)
            else releases.save(expected.scope,expected.draft,expected.id,expected.revision,operationKey)
        }, { row,old -> old.copy(detail = row,savedId = if (expected.submit) null else row.id) },
            dispatched = { dispatched }, onSuccess = { row -> if (expected.submit) act("submit",expected = row,pin = pin) })
    }
    fun consumedNavigation() { mutable.update { it.copy(savedId = null) } }
    fun act(action: String, reason: String? = null, expected: ReleaseRequest? = null, expectedScope: ProjectScope? = null, pin: String? = null) {
        val s = state.value; val scope = s.scope ?: return; val row = s.detail ?: return; val account = s.account ?: return
        if (s.busy || s.loading || s.conflict || s.uncertain || expectedScope != null && scope != expectedScope || expected != null && row != expected) return
        if(action in setOf("submit","resubmit")&&row.action=="ROLLBACK"&&!s.rollbackReady){mutable.update { it.copy(error=AppFailure("ROLLBACK_REVIEW_REQUIRED")) };return}
        val allowed = when (action) {
            "submit" -> ReleaseActions.submittable(row,account) && s.catalog?.frozen == false
            "withdraw" -> ReleaseActions.withdrawable(row,account)
            "reject" -> ReleaseActions.rejectable(row,account) && !reason.isNullOrBlank() && reason.trim().length <= 4096
            "resubmit" -> ReleaseActions.resubmittable(row,account) && s.catalog?.frozen == false
            else -> false
        }
        if (!allowed) { mutable.update { it.copy(error = AppFailure("FORBIDDEN",403)) }; return }
        val signed = action in setOf("submit","resubmit")
        val sign = signSubmission
        if (signed && (pin == null || sign == null)) { mutable.update { it.copy(error = AppFailure("PIN_REQUIRED")) }; return }
        val phase = if(signed)ReleaseWritePhase.SENDING else ReleaseWritePhase.CHECKING
        var heldPin = pin; var proof: String? = null
        mutate(phase,ReleaseWriteSummary(phase,row.id,action = action,revision = row.revision), { key,replay ->
            if (!signed) return@mutate if(replay)releases.replayAct(scope,row.id,row.revision,action,reason?.trim(),key)else releases.act(scope,row.id,row.revision,action,reason?.trim(),key)
            // The PIN reaches the card once. A retry after a lost reply reuses the proof, never the PIN.
            val ready = proof ?: run {
                val secret = heldPin ?: return@mutate AppResult.Failure(AppFailure("PIN_REQUIRED")); heldPin = null
                val challenge = when (val c = releases.prepareSubmission(scope,row.id,row.revision,action,key)) { is AppResult.Success -> c.value; is AppResult.Failure -> return@mutate c }
                when (val p = sign!!(scope,challenge,secret)) { is AppResult.Success -> p.value.also { proof = it }; is AppResult.Failure -> return@mutate p }
            }
            releases.submitSigned(scope,row.id,row.revision,action,ready,"$key:submit",replay)
        }, { result,old -> old.copy(detail = result,savedId = if(route == "request_form" && action == "submit")result.id else old.savedId) })
    }
    fun selectUpload(uri: Uri) = stageUpload { files.stage(uri) }
    internal fun stageUpload(read: suspend () -> StagedApk) {
        val version = contextVersion
        val s = state.value
        if (!s.developer || s.busy || s.uncertain) return
        operation = work.launch {
            staged?.file?.delete(); staged = null; retry = null
            mutable.update { it.copy(busy = true, error = null, upload = null, uploaded = null, writePhase = ReleaseWritePhase.READING_FILE, transfer = null, duplicateUpload = false) }
            try {
                val selected = read()
                if (state.value.scope != s.scope || contextVersion != version) { selected.file.delete(); return@launch }
                staged = selected
                mutable.update { it.copy(upload = UploadInfo(selected.name, selected.size, selected.sha256)) }
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (error: Exception) { if(state.value.scope == s.scope && contextVersion == version)mutable.update { it.copy(error = AppFailure(if (error is ApkFiles.ApkTooLarge) "APK_TOO_LARGE" else "FILE_UNREADABLE")) } }
            finally { if (state.value.scope == s.scope && contextVersion == version) mutable.update { it.copy(busy = false,writePhase = ReleaseWritePhase.NONE) } }
        }
    }
    fun upload() {
        val s = state.value; val scope = s.scope ?: return; val selected = staged ?: return
        if (!s.developer || s.busy || s.loading || s.uncertain || s.uploaded != null) return
        var dispatched = false
        var duplicate = false
        val version = contextVersion
        mutate(ReleaseWritePhase.CHECKING,ReleaseWriteSummary(ReleaseWritePhase.UPLOADING,hash = selected.sha256), { key,replay ->
            if(!replay) {
                when(val rows = inventory.artifacts(scope)) {
                    is AppResult.Failure -> return@mutate rows
                    is AppResult.Success -> rows.value.find { it.projectId == scope.projectId && it.sha256.equals(selected.sha256,true) && it.size == selected.size }?.let {
                        duplicate = true; return@mutate AppResult.Success(it)
                    }
                }
            }
            dispatched = true
            update(scope) { it.copy(writePhase = ReleaseWritePhase.UPLOADING, transfer = null) }
            inventory.uploadWithProgress(scope,selected.file,selected.sha256,key) { sent,total ->
                if(contextVersion == version && total > 0 && sent in 0..total)update(scope) { it.copy(transfer = UploadTransfer(sent,total),
                    writePhase = if(sent == total)ReleaseWritePhase.ANALYZING else ReleaseWritePhase.UPLOADING) }
            }
        }, { artifact,old -> staged?.file?.delete(); staged = null; old.copy(uploaded = artifact,duplicateUpload = duplicate) }, dispatched = { dispatched })
    }
    private fun <T> mutate(phase: ReleaseWritePhase, summary: ReleaseWriteSummary, call: suspend (String,Boolean) -> AppResult<T>,
        success: (T,ReleaseScreenState) -> ReleaseScreenState, dispatched: () -> Boolean = { true }, onSuccess: (T) -> Unit = {}) {
        val scope = state.value.scope ?: return
        val version = contextVersion
        val operationKey = UUID.randomUUID().toString()
        fun launch(replay: Boolean) {
            if(state.value.scope != scope || contextVersion != version || state.value.busy)return
            mutable.update { it.copy(busy = true,loading = false,error = null,writePhase = phase,pendingWrite = summary,retryable = false) }
            val job = work.launch(start = CoroutineStart.LAZY) mutation@{
                val result = call(operationKey,replay)
                if(state.value.scope != scope || contextVersion != version)return@mutation
                when(result) {
                    is AppResult.Success -> {
                        retry = null
                        update(scope) { success(result.value,it).copy(busy = false,error = null,uncertain = false,conflict = false,writePhase = ReleaseWritePhase.NONE,pendingWrite = null,retryable = false) }
                        onSuccess(result.value)
                    }
                    is AppResult.Failure -> {
                        val unknown = dispatched() && (result.error.code in setOf("NETWORK_ERROR","INVALID_RESPONSE") || (result.error.status ?: 0) >= 500)
                        val recovery = result.error.code in setOf("RECOVERY_REQUIRED","RECOVERY_STORAGE_UNAVAILABLE")
                        if(!unknown)retry = null
                        update(scope) { it.copy(busy = false,error = result.error,uncertain = unknown || recovery,retryable = unknown,
                            pendingWrite = if(unknown || recovery)summary else null,writePhase = ReleaseWritePhase.NONE,
                            catalog = it.catalog?.let { c -> if(result.error.code == "PROJECT_FROZEN")c.copy(frozen = true)else c },
                            conflict = result.error.status == 409 && result.error.code !in setOf("APK_POLICY_MISMATCH","PROJECT_FROZEN","REQUEST_REVIEW_CHANGED")) }
                    }
                }
            }
            operation = job; job.start()
        }
        retry = { launch(true) }
        launch(false)
    }
    private fun update(scope: ProjectScope, transform: (ReleaseScreenState) -> ReleaseScreenState) {
        mutable.update { if (it.scope == scope) transform(it) else it }
    }
    override fun onCleared() { staged?.file?.delete() }
}
private class LoadFailure(val failure: AppFailure) : Exception()
private fun <T> AppResult<T>.valueOrThrow(): T = when (this) {
    is AppResult.Success -> value
    is AppResult.Failure -> throw LoadFailure(error)
}
