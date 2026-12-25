package com.example.smartcard.data.repository

import com.example.smartcard.core.network.EndpointPolicy
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import java.net.URI
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch

/** Persist public endpoints only. Pairing is scoped to one authenticated session. */
class DefaultConnectionRepository(private val preferences: ConnectionPreferences, private val auth: AuthRepository,
    scope: CoroutineScope, private val allowLocalHttp: Boolean, private val invalidate: () -> Unit) : ConnectionRepository {
    private val mutable = MutableStateFlow(ConnectionStatus(preferences.configuration))
    override val state = mutable.asStateFlow()
    private var pairing: CharArray? = null
    private var pairingGeneration: Long? = null
    init {
        scope.launch { auth.state.map { it.session?.generation }.distinctUntilChanged().collect { generation ->
            synchronized(this@DefaultConnectionRepository) {
                if (pairingGeneration != generation) clearPairing()
                mutable.value = ConnectionStatus(preferences.configuration, pairing != null)
            }
        } }
    }
    @Synchronized override fun save(configuration: ConnectionConfiguration, pairing: String, generation: Long?): AppResult<Unit> {
        val session = auth.state.value.session
        if (session?.generation != generation) return AppResult.Failure(AppFailure("SCOPE_CHANGED"))
        val backend = EndpointPolicy.normalize(configuration.backendUrl, allowLocalHttp)
            ?: return AppResult.Failure(AppFailure("SERVER_URL_INVALID"))
        val bridge = configuration.bridgeUrl.trim().takeIf { it.isNotEmpty() }?.let {
            EndpointPolicy.normalize(it, allowLocalHttp)?.takeIf { url -> URI(url).host in setOf("127.0.0.1", "localhost") }
                ?: return AppResult.Failure(AppFailure("BRIDGE_URL_INVALID"))
        }.orEmpty()
        val current = preferences.configuration
        if (session != null && backend != current.backendUrl) return AppResult.Failure(AppFailure("SIGN_OUT_TO_CHANGE_SERVER"))
        if (configuration.reader.length > 200 || configuration.reader.any { it.code < 32 || it.code == 127 })
            return AppResult.Failure(AppFailure("READER_NOT_FOUND"))
        if (pairing.isNotEmpty() && (session == null || pairing.length > 1024 || pairing.any { it.code !in 33..126 }))
            return AppResult.Failure(AppFailure("BRIDGE_PAIRING_REQUIRED"))
        if (pairing.isNotEmpty() && bridge.isBlank()) return AppResult.Failure(AppFailure("BRIDGE_URL_INVALID"))
        val next = ConnectionConfiguration(backend, bridge, configuration.reader.trim())
        try { preferences.configuration = next } catch (_: Exception) { return AppResult.Failure(AppFailure("SETTINGS_SAVE_FAILED")) }
        if (next.bridgeUrl != current.bridgeUrl || next.reader != current.reader || next.backendUrl != current.backendUrl || pairing.isNotEmpty()) {
            if (next.bridgeUrl != current.bridgeUrl || next.backendUrl != current.backendUrl) clearPairing()
            invalidate()
        }
        if (pairing.isNotEmpty()) {
            clearPairing(); this.pairing = pairing.toCharArray(); pairingGeneration = generation
        }
        mutable.value = ConnectionStatus(next, this.pairing != null && pairingGeneration == session?.generation)
        return AppResult.Success(Unit)
    }
    @Synchronized override fun configure(scope: ProjectScope, target: (String, String) -> AppResult<Unit>): AppResult<Unit> {
        val session = auth.state.value.session
        if (session == null || session.generation != scope.sessionGeneration || !session.account.canRead(scope.projectId))
            return AppResult.Failure(AppFailure("SCOPE_CHANGED"))
        if (pairingGeneration != session.generation) { clearPairing(); mutable.value = ConnectionStatus(preferences.configuration) }
        val secret = pairing ?: return AppResult.Failure(AppFailure("CONNECTION_SETUP_REQUIRED"))
        val url = preferences.configuration.bridgeUrl.takeIf { it.isNotBlank() }
            ?: return AppResult.Failure(AppFailure("CONNECTION_SETUP_REQUIRED"))
        return target(url, String(secret))
    }
    private fun clearPairing() { pairing?.fill('\u0000'); pairing = null; pairingGeneration = null }
}
