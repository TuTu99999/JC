package com.example.smartcard.domain.repository

import com.example.smartcard.domain.model.*
import kotlinx.coroutines.flow.StateFlow

data class ConnectionConfiguration(val backendUrl: String, val bridgeUrl: String, val reader: String = "")
data class ConnectionStatus(val configuration: ConnectionConfiguration, val paired: Boolean = false)
interface ConnectionPreferences {
    var configuration: ConnectionConfiguration
}
interface ConnectionRepository {
    val state: StateFlow<ConnectionStatus>
    fun save(configuration: ConnectionConfiguration, pairing: String, generation: Long?): AppResult<Unit>
    fun configure(scope: ProjectScope, target: (String, String) -> AppResult<Unit>): AppResult<Unit>
}
