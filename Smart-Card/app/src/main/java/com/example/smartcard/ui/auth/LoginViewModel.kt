package com.example.smartcard.ui.auth

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.smartcard.core.session.EpochClock
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.AuthRepository
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class LoginUiState(val serverUrl: String, val username: String = "", val loading: Boolean = false,
                        val error: AppFailure? = null, val fields: Set<String> = emptySet(), val retrySeconds: Int = 0)

class LoginViewModel(private val auth: AuthRepository, serverUrl: String, private val clock: EpochClock) : ViewModel() {
    private val mutable = MutableStateFlow(LoginUiState(serverUrl))
    val state = mutable.asStateFlow()
    private var countdown: Job? = null
    fun username(value: String) { mutable.update { it.copy(username = value, fields = it.fields - "username") } }
    fun server(value: String) { mutable.update { it.copy(serverUrl = value, fields = it.fields - "server") } }
    /** Password exists only as an argument to this in-flight operation, never in observable/saved state. */
    fun submit(password: String) {
        val current = state.value
        if (current.loading || current.retrySeconds > 0) return
        val fields = buildSet {
            if (current.username.trim().isEmpty() || current.username.trim().length > 128) add("username")
            if (password.isEmpty() || password.length > 1024) add("password")
            if (current.serverUrl.isBlank()) add("server")
        }
        if (fields.isNotEmpty()) { mutable.update { it.copy(fields = fields, error = null) }; return }
        mutable.update { it.copy(loading = true, error = null, fields = emptySet()) }
        viewModelScope.launch {
            when (val result = auth.login(current.serverUrl, current.username, password)) {
                is AppResult.Success -> mutable.update { it.copy(loading = false, error = null) }
                is AppResult.Failure -> {
                    val error = result.error
                    val invalid = error.fieldErrors.keys.mapNotNull { key ->
                        when { key.endsWith("username") -> "username"; key.endsWith("password") -> "password"; else -> null }
                    }.toSet() + if (error.code == "SERVER_URL_INVALID") setOf("server") else emptySet()
                    mutable.update { it.copy(loading = false, error = error, fields = invalid) }
                    if (error.code in setOf("LOGIN_RATE_LIMITED", "BACKUP_IN_PROGRESS")) startCountdown(error.retryAfterSeconds ?: 60)
                }
            }
        }
    }
    private fun startCountdown(seconds: Int) {
        countdown?.cancel()
        val until = clock.seconds() + seconds
        countdown = viewModelScope.launch {
            do {
                val remaining = (until - clock.seconds()).coerceIn(0, 86_400).toInt()
                mutable.update { it.copy(retrySeconds = remaining) }
                if (remaining == 0) break
                delay(1000)
            } while (true)
        }
    }
}
