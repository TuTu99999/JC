package com.example.smartcard.ui.ci

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.smartcard.data.repository.CiRepository
import com.example.smartcard.domain.model.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class GithubBuildsState(val link: CiLink? = null, val syncing: Boolean = false, val saving: Boolean = false, val error: AppFailure? = null)

class GithubBuildsViewModel(private val scope: ProjectScope, private val userId: String, private val repository: CiRepository) : ViewModel() {
    private val mutable = MutableStateFlow(GithubBuildsState())
    val state: StateFlow<GithubBuildsState> = mutable
    init { refresh() }
    fun refresh() = viewModelScope.launch { apply(repository.get(scope, userId)) }
    fun sync() {
        if (state.value.syncing) return
        mutable.update { it.copy(syncing = true) }
        viewModelScope.launch { apply(repository.sync(scope, userId)) }
    }
    /** Same steps as the web's settings form: repo first, then this user's GitHub login. [done] gets the failure, or null. */
    fun save(repository: String, artifact: String, token: String, login: String, done: (AppFailure?) -> Unit) {
        val link = state.value.link ?: return
        if (state.value.saving) return
        mutable.update { it.copy(saving = true) }
        viewModelScope.launch {
            var result: AppResult<CiLink> = AppResult.Success(link)
            if (repository != link.repository || artifact != link.artifactName || token.isNotEmpty())
                result = this@GithubBuildsViewModel.repository.connect(scope, userId, repository, artifact, token.ifEmpty { null })
            if (result is AppResult.Success) result = when {
                login.isNotEmpty() && !login.equals(link.myLogin, ignoreCase = true) -> this@GithubBuildsViewModel.repository.linkMe(scope, userId, login)
                login.isEmpty() && link.myLogin != null -> this@GithubBuildsViewModel.repository.unlinkMe(scope, userId)
                else -> result
            }
            mutable.update { it.copy(saving = false) }
            if (result is AppResult.Success) apply(result)
            done((result as? AppResult.Failure)?.error)
        }
    }
    fun disconnect() = viewModelScope.launch { apply(repository.disconnect(scope, userId)) }
    private fun apply(result: AppResult<CiLink>) = when (result) {
        is AppResult.Success -> mutable.update { it.copy(link = result.value, syncing = false, error = null) }
        is AppResult.Failure -> mutable.update { it.copy(syncing = false, error = result.error) }
    }
}
