package com.example.smartcard.ui.workspace

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.*

data class WorkspaceUiState(val session: AccountSession? = null, val projects: List<Project> = emptyList(),
    val selected: Project? = null, val loading: Boolean = false, val error: AppFailure? = null,
    val signedOutReason: SignOutReason? = null, val summary: WorkSummary? = null, val summaryLoading: Boolean = false, val summaryError: AppFailure? = null) {
    val scope get() = session?.let { account -> selected?.let { ProjectScope(account.generation, it.id) } }
}

private data class SummarySnapshot(val scope: ProjectScope? = null, val data: WorkSummary? = null, val loading: Boolean = false, val error: AppFailure? = null)
class WorkspaceViewModel(private val auth: AuthRepository, private val projects: ProjectRepository,
    private val summaries: WorkSummaryRepository? = null, suppliedScope: CoroutineScope? = null) : ViewModel() {
    private val work=suppliedScope ?: viewModelScope
    private val summary=MutableStateFlow(SummarySnapshot())
    private var summaryJob: Job?=null
    private val mutableNotice = MutableStateFlow<AppFailure?>(null)
    val notice = mutableNotice.asStateFlow()
    val state: StateFlow<WorkspaceUiState> = combine(auth.state, projects.state, notice, summary) { account, data, notice, counts ->
        val session = account.session
        val matching = session != null && session.generation == data.generation
        WorkspaceUiState(session, if (matching) data.projects.filter { MobileAccess.canRead(session!!.account, it.id) } else emptyList(),
            if (matching) data.selected?.takeIf { MobileAccess.canRead(session!!.account, it.id) } else null,
            session != null && (!matching || data.loading), if (matching) data.error ?: notice else notice, account.reason,
            summary=counts.data.takeIf { matching && counts.scope==data.selected?.let { ProjectScope(session!!.generation,it.id) } },
            summaryLoading=counts.loading && counts.scope?.projectId==data.selected?.id && counts.scope?.sessionGeneration==session?.generation,
            summaryError=counts.error.takeIf { counts.scope?.projectId==data.selected?.id && counts.scope?.sessionGeneration==session?.generation })
    }.stateIn(work, SharingStarted.Eagerly, WorkspaceUiState())
    init {
        work.launch { combine(auth.state,projects.state) { a,p ->
            val session=a.session
            val project=p.selected
            if(session!=null && project!=null && p.generation==session.generation && MobileAccess.canRead(session.account,project.id))
                ProjectScope(session.generation,project.id) to session.account else null
        }.distinctUntilChanged().collect { loadSummary() } }
        work.launch { auth.state.map { it.session?.generation }.distinctUntilChanged().collectLatest {
            mutableNotice.value = null
            if (it == null) projects.clear() else projects.refresh()
        } }
    }
    private fun currentScope(): ProjectScope? {
        val session=auth.state.value.session ?: return null;val p=projects.state.value
        val selected=p.selected ?: return null
        return if(p.generation==session.generation && MobileAccess.canRead(session.account,selected.id)) ProjectScope(session.generation,selected.id) else null
    }
    fun loadSummary() {
        summaryJob?.cancel();val scope=currentScope();val repository=summaries
        if(scope==null || repository==null) { summary.value=SummarySnapshot();return }
        summary.value=SummarySnapshot(scope=scope,loading=true)
        summaryJob=work.launch { when(val result=repository.get(scope)) {
            is AppResult.Success -> if(currentScope()==scope) summary.value=SummarySnapshot(scope,result.value)
            is AppResult.Failure -> if(currentScope()==scope) summary.value=SummarySnapshot(scope,error=result.error)
        } }
    }
    fun select(id: String) = projects.select(id) is AppResult.Success
    fun refresh() { work.launch {
        mutableNotice.value = null
        when (val result = auth.refreshAccount()) {
            is AppResult.Success -> { projects.refresh();loadSummary() }
            is AppResult.Failure -> mutableNotice.value = result.error
        }
    } }
    fun retryProjects() { work.launch { projects.refresh() } }
    fun logout() {
        work.launch {
            projects.clear()
            mutableNotice.value = (auth.logout() as? AppResult.Failure)?.error
        }
    }
}
