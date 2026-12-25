package com.example.smartcard.ui.investigation

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.smartcard.data.repository.InvestigationRepository
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.AuthRepository
import com.example.smartcard.domain.repository.ProjectRepository
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import java.util.UUID

data class InvestigationState(val loading: Boolean = true, val busy: Boolean = false, val error: AppFailure? = null,
    val page: InvestigationPage? = null, val description: String = "", val invalid: Boolean = false) {
    val latest get() = page?.items?.firstOrNull()
    val canStart get() = page?.canCreate == true && latest?.active != true && !busy
}

class InvestigationViewModel(private val deploymentId: String, auth: AuthRepository, projects: ProjectRepository,
    private val repository: InvestigationRepository) : ViewModel() {
    private val mutable = MutableStateFlow(InvestigationState())
    val state: StateFlow<InvestigationState> = mutable
    private var scope: ProjectScope? = null
    private var poll: Job? = null
    // One key per typed description, so a retried tap never opens a second case.
    private var pendingKey: Pair<String, String>? = null

    init { viewModelScope.launch {
        combine(auth.state, projects.state) { account, project ->
            val session = account.session; val selected = project.selected
            if (session != null && selected != null && project.generation == session.generation && MobileAccess.canRead(session.account, selected.id))
                ProjectScope(session.generation, selected.id) else null
        }.distinctUntilChanged().collect { scope = it; if (it == null) mutable.value = InvestigationState(loading = false, error = AppFailure("SCOPE_CHANGED")) else refresh() }
    } }

    fun refresh() { val current = scope ?: return; viewModelScope.launch {
        mutable.update { it.copy(loading = it.page == null) }
        when (val result = repository.list(current, deploymentId)) {
            is AppResult.Success -> { mutable.update { it.copy(loading = false, error = null, page = result.value) }; schedule() }
            is AppResult.Failure -> mutable.update { it.copy(loading = false, error = result.error) }
        }
    } }
    private fun schedule() {
        poll?.cancel()
        if (state.value.latest?.active == true) poll = viewModelScope.launch { delay(4000); refresh() }
    }
    fun describe(value: String) = mutable.update { it.copy(description = value, invalid = false) }
    fun start() {
        val current = scope ?: return; val text = state.value.description.trim()
        if (text.length !in 3..1000) { mutable.update { it.copy(invalid = true) }; return }
        if (!state.value.canStart) return
        val key = pendingKey?.takeIf { it.first == text }?.second ?: UUID.randomUUID().toString().also { pendingKey = text to it }
        mutate { repository.create(current, deploymentId, text, key) }
    }
    fun cancel() {
        val current = scope ?: return; val item = state.value.latest ?: return
        if (!item.canCancel || state.value.busy) return
        mutate { repository.cancel(current, item, UUID.randomUUID().toString()) }
    }
    private fun mutate(call: suspend () -> AppResult<InvestigationCase>) { viewModelScope.launch {
        mutable.update { it.copy(busy = true, error = null) }
        when (val result = call()) {
            is AppResult.Success -> { pendingKey = null; mutable.update { it.copy(busy = false, description = "") }; refresh() }
            is AppResult.Failure -> mutable.update { it.copy(busy = false, error = result.error) }
        }
    } }
    override fun onCleared() { poll?.cancel() }
}
