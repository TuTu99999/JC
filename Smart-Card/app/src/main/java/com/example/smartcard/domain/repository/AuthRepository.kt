package com.example.smartcard.domain.repository

import com.example.smartcard.domain.model.*
import kotlinx.coroutines.flow.StateFlow

interface AuthRepository {
    val state: StateFlow<AuthState>
    suspend fun login(serverUrl: String, username: String, password: String): AppResult<AccountSession>
    suspend fun refreshAccount(): AppResult<AccountSession>
    suspend fun changePassword(current: String, replacement: String, key: String): AppResult<Unit> = AppResult.Failure(AppFailure("FEATURE_UNSUPPORTED"))
    suspend fun logout(): AppResult<Unit>
}
