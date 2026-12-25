package com.example.smartcard.ui.connection

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import com.example.smartcard.core.permissions.RoleUiPolicy
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch

data class ConnectionUiState(val configuration: ConnectionConfiguration, val session: AccountSession? = null,
    val scope: ProjectScope? = null, val paired: Boolean = false, val bridge: BridgeStatus = BridgeStatus(),
    val busy: Boolean = false, val saved: Boolean = false, val error: AppFailure? = null, val readers: List<String> = emptyList()) {
    val canConnectCard get() = session?.account?.let { actor -> scope?.let { actor.hasRole(it.projectId, ProjectRole.APPROVER) } } == true
    val canConfigureService get() = RoleUiPolicy.canConfigureService(session?.account, scope?.projectId)
}

class ConnectionViewModel(private val repository: ConnectionRepository, private val auth: AuthRepository,
    private val projects: ProjectRepository, private val bridge: CardBridgeRepository) : ViewModel() {
    private val mutable = MutableStateFlow(ConnectionUiState(repository.state.value.configuration))
    val state = combine(mutable, repository.state, auth.state, projects.state, bridge.state) { ui, connection, login, project, card ->
        val session = login.session
        val scope = project.selected?.takeIf { session != null && project.generation == session.generation && MobileAccess.canRead(session.account, it.id) }
            ?.let { ProjectScope(session!!.generation, it.id) }
        ui.copy(configuration = connection.configuration, session = session, scope = scope, paired = connection.paired && session != null, bridge = card)
    }.stateIn(viewModelScope, SharingStarted.Eagerly, mutable.value)

    fun save(backend: String, url: String, reader: String, pairing: String): Boolean {
        val s = state.value
        if (mutable.value.busy) return false
        val result = repository.save(ConnectionConfiguration(backend, url, reader), pairing, s.session?.generation)
        mutable.update { it.copy(error = (result as? AppResult.Failure)?.error, saved = result is AppResult.Success) }
        return result is AppResult.Success
    }
    fun discover() = cardWork { scope ->
        configure(scope)
        when (val result = bridge.readers(scope)) {
            is AppResult.Success -> mutable.update { it.copy(readers = result.value, error = if (result.value.isEmpty()) AppFailure("READER_NOT_FOUND") else null) }
            is AppResult.Failure -> mutable.update { it.copy(error = result.error) }
        }
    }
    fun consumeReaders() { mutable.update { it.copy(readers = emptyList()) } }
    fun connect() = cardWork { scope ->
        val reader = repository.state.value.configuration.reader
        configure(scope)
        val result = bridge.connect(scope, reader)
        if (result is AppResult.Failure) throw ConnectionFailure(result.error)
    }
    fun disconnect() = cardWork { scope ->
        val result = bridge.disconnect(scope)
        if (result is AppResult.Failure) throw ConnectionFailure(result.error)
    }
    fun logout() {
        if (mutable.value.busy) return
        mutable.update { it.copy(busy = true, error = null, saved = false) }
        viewModelScope.launch { try { auth.logout() } finally { mutable.update { it.copy(busy = false) } } }
    }
    private fun configure(scope: ProjectScope) {
        val result = repository.configure(scope) { url, pairing -> bridge.configure(scope, url, pairing) }
        if (result is AppResult.Failure) throw ConnectionFailure(result.error)
    }
    private fun cardWork(action: suspend (ProjectScope) -> Unit) {
        val s = state.value; val scope = s.scope ?: return
        if (mutable.value.busy || !s.canConnectCard) return
        mutable.update { it.copy(busy = true, error = null, saved = false) }
        viewModelScope.launch {
            try { action(scope) }
            catch (cancelled: CancellationException) { throw cancelled }
            catch (failure: ConnectionFailure) { mutable.update { it.copy(error = failure.failure) } }
            finally { mutable.update { it.copy(busy = false) } }
        }
    }
}
private class ConnectionFailure(val failure: AppFailure) : Exception()
