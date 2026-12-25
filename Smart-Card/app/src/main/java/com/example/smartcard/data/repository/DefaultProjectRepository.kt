package com.example.smartcard.data.repository

import com.example.smartcard.core.session.SessionStore
import com.example.smartcard.data.mapper.toDomain
import com.example.smartcard.data.remote.backend.AccountApi
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.ProjectRepository
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*

class DefaultProjectRepository(private val api: AccountApi, private val sessions: SessionStore,
                               scope: CoroutineScope) : ProjectRepository {
    private val mutable = MutableStateFlow(ProjectState())
    override val state = mutable.asStateFlow()
    init {
        scope.launch { sessions.state.collect {
            mutable.update { old ->
                val generation = sessions.state.value.session?.generation ?: 0
                if (old.generation != generation) ProjectState(generation) else old
            }
        } }
    }
    override suspend fun refresh(): AppResult<List<Project>> {
        val lease = sessions.lease() ?: return AppResult.Failure(AppFailure("AUTH_INVALID", 401))
        mutable.update { if (it.generation == lease.generation) it.copy(loading = true, error = null) else ProjectState(lease.generation, loading = true) }
        return try {
            val projects = api.projects(lease.serverUrl, lease.token).map { it.toDomain() }
                .filter { MobileAccess.canRead(lease.account, it.id) }.distinctBy { it.id }
            if (!sessions.matches(lease)) return AppResult.Failure(AppFailure("AUTH_INVALID", 401))
            mutable.update { if (it.generation != lease.generation || !sessions.matches(lease)) it else
                it.copy(projects = projects, selected = it.selected?.let { selected -> projects.find { project -> project.id == selected.id } }, loading = false, error = null) }
            AppResult.Success(projects)
        } catch (cancelled: CancellationException) { throw cancelled }
        catch (error: Exception) {
            val failure = error.asFailure()
            if (failure.status == 401) sessions.invalidate(lease.generation, SignOutReason.INVALID)
            mutable.update { if (it.generation == lease.generation && sessions.matches(lease)) it.copy(loading = false, error = failure) else it }
            AppResult.Failure(failure)
        }
    }
    override fun select(projectId: String): AppResult<Project> {
        val lease = sessions.lease() ?: return AppResult.Failure(AppFailure("AUTH_INVALID", 401))
        val project = state.value.takeIf { it.generation == lease.generation }?.projects?.find { it.id == projectId && MobileAccess.canRead(lease.account, it.id) }
            ?: return AppResult.Failure(AppFailure("FORBIDDEN", 403))
        mutable.update { if (it.generation == lease.generation && sessions.matches(lease)) it.copy(selected = project) else it }
        return if (sessions.matches(lease) && state.value.selected?.id == project.id) AppResult.Success(project) else AppResult.Failure(AppFailure("AUTH_INVALID", 401))
    }
    override fun clear() { mutable.value = ProjectState() }
}
