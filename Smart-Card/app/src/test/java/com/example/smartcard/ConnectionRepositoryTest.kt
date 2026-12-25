package com.example.smartcard

import com.example.smartcard.data.repository.DefaultConnectionRepository
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import org.junit.Assert.*
import org.junit.Test

class ConnectionRepositoryTest {
    private val original = ConnectionConfiguration("https://backend.example", "http://127.0.0.1:8766", "Oracle Reader")
    private class Preferences(override var configuration: ConnectionConfiguration) : ConnectionPreferences
    private class Auth : AuthRepository {
        override val state = MutableStateFlow(AuthState())
        fun login(generation: Long) { state.value = AuthState(AccountSession(generation,
            Account("user", "user", true, false, listOf(Membership("project", "Project", ProjectRole.APPROVER))), 4102444800)) }
        override suspend fun login(serverUrl: String, username: String, password: String): AppResult<AccountSession> = error("unused")
        override suspend fun refreshAccount(): AppResult<AccountSession> = error("unused")
        override suspend fun logout(): AppResult<Unit> { state.value = AuthState(); return AppResult.Success(Unit) }
    }
    private fun fixture(block: (DefaultConnectionRepository, Auth, Preferences, () -> Int) -> Unit) {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        try {
            val auth = Auth(); val preferences = Preferences(original); var invalidations = 0
            val repository = DefaultConnectionRepository(preferences, auth, scope, true) { invalidations++ }
            block(repository, auth, preferences) { invalidations }
        } finally { scope.cancel() }
    }
    @Test fun serverCanBeConfiguredBeforeLoginWithoutCreatingPairing() = fixture { repository, auth, preferences, _ ->
        val next = original.copy(backendUrl = "https://new.example/")
        assertTrue(repository.save(next, "", null) is AppResult.Success)
        assertEquals("https://new.example", preferences.configuration.backendUrl)
        assertFalse(repository.state.value.paired)
        assertEquals("BRIDGE_PAIRING_REQUIRED", (repository.save(next, "secret", null) as AppResult.Failure).error.code)
        auth.login(1)
        assertFalse(repository.state.value.paired)
    }
    @Test fun pairingStaysInMemoryAndIsSuppliedOnlyToCurrentAuthorizedSession() = fixture { repository, auth, preferences, _ ->
        auth.login(1)
        assertTrue(repository.save(original, "session-secret", 1) is AppResult.Success)
        assertEquals(original, preferences.configuration)
        assertFalse(repository.state.value.toString().contains("session-secret"))
        var configured = false
        assertTrue(repository.configure(ProjectScope(1, "project")) { url, pairing ->
            assertEquals(original.bridgeUrl, url); assertEquals("session-secret", pairing); configured = true; AppResult.Success(Unit)
        } is AppResult.Success)
        assertTrue(configured)
        assertEquals("SCOPE_CHANGED", (repository.configure(ProjectScope(2, "project")) { _, _ -> error("must not expose pairing") } as AppResult.Failure).error.code)
        assertEquals("SCOPE_CHANGED", (repository.configure(ProjectScope(1, "other")) { _, _ -> error("must not expose pairing") } as AppResult.Failure).error.code)
    }
    @Test fun logoutAndNewLoginRequirePairingAgain() = fixture { repository, auth, _, _ ->
        auth.login(1); repository.save(original, "secret", 1)
        runBlocking { auth.logout() }
        assertFalse(repository.state.value.paired)
        auth.login(2)
        assertEquals("CONNECTION_SETUP_REQUIRED", (repository.configure(ProjectScope(2, "project")) { _, _ -> error("old secret must be erased") } as AppResult.Failure).error.code)
    }
    @Test fun unchangedSaveRetainsPairingButEndpointChangeInvalidatesIt() = fixture { repository, auth, _, invalidations ->
        auth.login(1); repository.save(original, "secret", 1)
        val count = invalidations()
        repository.save(original, "", 1)
        assertEquals(count, invalidations()); assertTrue(repository.state.value.paired)
        repository.save(original.copy(bridgeUrl = "http://localhost:8766"), "", 1)
        assertFalse(repository.state.value.paired); assertEquals(count + 1, invalidations())
    }
    @Test fun changingBackendRequiresLogoutAndLateAnonymousSaveCannotChangeNewSession() = fixture { repository, auth, preferences, _ ->
        auth.login(1)
        assertEquals("SIGN_OUT_TO_CHANGE_SERVER", (repository.save(original.copy(backendUrl = "https://other.example"), "", 1) as AppResult.Failure).error.code)
        assertEquals("SCOPE_CHANGED", (repository.save(original, "", null) as AppResult.Failure).error.code)
        assertEquals(original, preferences.configuration)
    }
    @Test fun invalidAddressesAndPairingNeverPartiallySave() = fixture { repository, auth, preferences, _ ->
        auth.login(1)
        for (url in listOf("http://192.168.1.2:8766", "http://10.0.2.2:8766", "http://user:password@localhost:8766", "http://localhost:8766?token=secret"))
            assertEquals("BRIDGE_URL_INVALID", (repository.save(original.copy(bridgeUrl = url), "secret", 1) as AppResult.Failure).error.code)
        assertEquals("BRIDGE_PAIRING_REQUIRED", (repository.save(original, "bad secret", 1) as AppResult.Failure).error.code)
        assertEquals("BRIDGE_URL_INVALID", (repository.save(original.copy(bridgeUrl = ""), "secret", 1) as AppResult.Failure).error.code)
        assertEquals(original, preferences.configuration); assertFalse(repository.state.value.paired)
    }
}
