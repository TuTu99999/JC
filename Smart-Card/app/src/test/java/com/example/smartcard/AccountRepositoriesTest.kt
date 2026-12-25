package com.example.smartcard

import com.example.smartcard.core.network.*
import com.example.smartcard.core.permissions.RoutePermissions
import com.example.smartcard.core.session.*
import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.data.repository.*
import com.example.smartcard.domain.model.*
import kotlinx.coroutines.*
import org.junit.Assert.*
import org.junit.Test

class AccountRepositoriesTest {
    private val admin = Account("admin", "admin", true, true, emptyList())
    private fun account(id: String = "a") = Account(id, id, true, false,
        listOf(Membership("p1", "One", ProjectRole.DEVELOPER), Membership("p2", "Two", ProjectRole.APPROVER)))

    @Test fun staleAccountResultIsDisposedBeforeItCanExposeOneTimeCredential() = runBlocking {
        val context = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        try {
            val store=SessionStore(context,EpochClock {1000})
            val session=store.establish(store.beginAttempt(),"token","https://example.com",account(),1100)!!
            val secret="credential".toCharArray()
            val result=AccountAccess(store).execute(AccountScope(session.generation,session.account.id),discard={ value:CharArray->value.fill('\u0000') }) {
                store.clear();secret
            }
            assertTrue(result is AppResult.Failure);assertTrue(secret.all { it=='\u0000' })
        } finally {context.cancel()}
    }
    @Test fun adminAndProjectRolesAreIndependentAndInactiveAccountsAreDenied() {
        assertTrue(admin.canRead("any"))
        assertFalse(RoutePermissions.allows("admin", admin, null))
        assertFalse(RoutePermissions.allows("upload", admin, "p1"))
        assertFalse(RoutePermissions.allows("sign", admin, "p1"))
        assertTrue(RoutePermissions.allows("upload", account(), "p1"))
        assertFalse(RoutePermissions.allows("upload", account(), "p2"))
        assertFalse(RoutePermissions.allows("home", account(), "other"))
        assertFalse(RoutePermissions.allows("projects", admin.copy(active = false), null))
    }

    @Test fun endpointPolicyRejectsCredentialsRedirectStyleUrlsAndNonLocalHttp() {
        assertNull(EndpointPolicy.normalize("http://example.com", true))
        assertNull(EndpointPolicy.normalize("https://user:password@example.com", true))
        assertNull(EndpointPolicy.normalize("https://example.com?token=secret", true))
        assertNull(EndpointPolicy.normalize("http://127.0.0.1:8000", false))
        assertEquals("http://127.0.0.1:8000", EndpointPolicy.normalize("http://127.0.0.1:8000/", true))
        assertEquals("https://example.com/api", EndpointPolicy.normalize("https://example.com/api/", false))
    }

    @Test fun sessionExpiryAndLateUnauthorizedCannotClearANewerSession() {
        var now = 1000L
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        try {
            val store = SessionStore(scope, EpochClock { now })
            val first = store.establish(store.beginAttempt(), "token-a", "https://example.com", account(), 1100)!!
            val second = store.establish(store.beginAttempt(), "token-b", "https://example.com", account("b"), 1200)!!
            store.invalidate(first.generation, SignOutReason.INVALID)
            assertEquals(second, store.state.value.session)
            now = 1200
            assertNull(store.lease())
            assertEquals(SignOutReason.EXPIRED, store.state.value.reason)
            assertFalse(second.toString().contains("token-b"))
        } finally { scope.cancel() }
    }

    @Test fun logoutInvalidatesAnyUnfinishedLoginAttempt() {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        try {
            val store = SessionStore(scope, EpochClock { 1000 })
            val attempt = store.beginAttempt()
            store.clear()
            assertNull(store.establish(attempt, "late-token", "https://example.com", account(), 1100))
            assertNull(store.state.value.session)
        } finally { scope.cancel() }
    }

    @Test fun loginDoesNotPublishSessionUntilMeSucceeds() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        try {
            val store = SessionStore(scope, EpochClock { 1000 })
            val gate = CompletableDeferred<Unit>()
            val api = object : FakeApi() { override suspend fun me(server: String, token: String): AccountDto { gate.await(); throw ApiFailure(AppFailure("AUTH_INVALID", 401)) } }
            val repo = DefaultAuthRepository(api, store, MemorySettings())
            val result = async(start = CoroutineStart.UNDISPATCHED) { repo.login("https://example.com", "a", "password") }
            assertNull(repo.state.value.session)
            gate.complete(Unit)
            assertTrue(result.await() is AppResult.Failure)
            assertNull(repo.state.value.session)
        } finally { scope.cancel() }
    }

    @Test fun logoutReleasesReaderBeforeInvalidatingLogin() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        try {
            val store=SessionStore(scope,EpochClock {1000})
            store.establish(store.beginAttempt(),"token","https://example.com",account(),1100)
            val events=mutableListOf<String>()
            val api=object:FakeApi(){override suspend fun logout(server:String,token:String){
                assertNull(store.lease());events += "logout"
            }}
            val repo=DefaultAuthRepository(api,store,MemorySettings()) {
                assertNotNull(store.lease());events += "release"
            }
            assertTrue(repo.logout() is AppResult.Success)
            assertEquals(listOf("release","logout"),events)
        } finally {scope.cancel()}
    }

    @Test fun pureAdminLoginStaysSignedOutAndRevokesOnlyTheAttemptToken() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        try {
            val store = SessionStore(scope, EpochClock { 1000 })
            val revoked = mutableListOf<String>()
            val api = object : FakeApi() {
                override suspend fun me(server: String, token: String) = AccountDto("admin", "admin", true, true, emptyList())
                override suspend fun logout(server: String, token: String) {
                    assertNull(store.state.value.session)
                    revoked += token
                }
            }
            val result = DefaultAuthRepository(api, store, MemorySettings()).login("https://example.com", "admin", "password")
            assertEquals("ADMIN_LOGIN_WEB_ONLY", (result as AppResult.Failure).error.code)
            assertEquals(listOf("a"), revoked)
            assertNull(store.lease())
            assertNull(store.state.value.session)
        } finally { scope.cancel() }
    }

    @Test fun unsupportedAccountIsStillDeniedIfAttemptRevocationFails() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        try {
            val store = SessionStore(scope, EpochClock { 1000 })
            val api = object : FakeApi() {
                override suspend fun me(server: String, token: String) = AccountDto("user", "user", true, false, emptyList())
                override suspend fun logout(server: String, token: String): Unit = throw java.io.IOException("offline")
            }
            val result = DefaultAuthRepository(api, store, MemorySettings()).login("https://example.com", "user", "password")
            assertEquals("MOBILE_ACCESS_REQUIRED", (result as AppResult.Failure).error.code)
            assertNull(store.lease())
        } finally { scope.cancel() }
    }

    @Test fun mobileRolesCanLoginIncludingAdminWithAnExplicitMobileRole() = runBlocking {
        for (role in listOf("DEVELOPER", "APPROVER")) for (isAdmin in listOf(false, true)) {
            val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
            try {
                val store = SessionStore(scope, EpochClock { 1000 })
                var revoked = false
                val api = object : FakeApi() {
                    override suspend fun me(server: String, token: String) = AccountDto("user", "user", true, isAdmin, listOf(MembershipDto("p1", "One", role)))
                    override suspend fun logout(server: String, token: String) { revoked = true }
                }
                val result = DefaultAuthRepository(api, store, MemorySettings()).login("https://example.com", "user", "password")
                assertTrue(result is AppResult.Success)
                assertNotNull(store.state.value.session)
                assertFalse(revoked)
            } finally { scope.cancel() }
        }
    }

    @Test fun unavailableReaderDoesNotPreventLogout() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        try {
            val store=SessionStore(scope,EpochClock {1000})
            store.establish(store.beginAttempt(),"token","https://example.com",account(),1100)
            var revoked=false
            val api=object:FakeApi(){override suspend fun logout(server:String,token:String){revoked=true}}
            val repo=DefaultAuthRepository(api,store,MemorySettings()) {throw java.io.IOException("Reader offline")}
            assertTrue(repo.logout() is AppResult.Success)
            assertTrue(revoked);assertNull(store.lease())
        } finally {scope.cancel()}
    }

    @Test fun delayedReaderReleaseCannotSignOutANewerLogin() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        try {
            val store=SessionStore(scope,EpochClock {1000})
            store.establish(store.beginAttempt(),"old","https://example.com",account(),1100)
            val gate=CompletableDeferred<Unit>()
            val repo=DefaultAuthRepository(FakeApi(),store,MemorySettings()){gate.await()}
            val pending=async(start=CoroutineStart.UNDISPATCHED){repo.logout()}
            val newer=store.establish(store.beginAttempt(),"new","https://example.com",account("b"),1200)!!
            gate.complete(Unit);assertTrue(pending.await() is AppResult.Success)
            assertEquals(newer,store.state.value.session)
        } finally {scope.cancel()}
    }

    @Test fun projectRefreshDropsLateDataAndUnauthorizedFromPreviousAccount() = runBlocking {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        try {
            val store = SessionStore(scope, EpochClock { 1000 })
            store.establish(store.beginAttempt(), "a", "https://example.com", account(), 1100)
            val gate = CompletableDeferred<Unit>()
            val api = object : FakeApi() {
                override suspend fun projects(server: String, token: String): List<ProjectDto> {
                    if (token == "a") { gate.await(); throw ApiFailure(AppFailure("AUTH_INVALID", 401)) }
                    return listOf(ProjectDto("p2", "Two"))
                }
            }
            val repo = DefaultProjectRepository(api, store, scope)
            val old = async(start = CoroutineStart.UNDISPATCHED) { repo.refresh() }
            val newer = store.establish(store.beginAttempt(), "b", "https://example.com", account("b"), 1200)!!
            assertTrue(repo.refresh() is AppResult.Success)
            gate.complete(Unit); old.await()
            assertEquals(newer, store.state.value.session)
            assertEquals(listOf("p2"), repo.state.value.projects.map { it.id })
            assertTrue(repo.select("p1") is AppResult.Failure)
            assertTrue(repo.select("p2") is AppResult.Success)
            store.clear(); yield()
            assertNull(repo.state.value.selected)
            assertTrue(repo.state.value.projects.isEmpty())
        } finally { scope.cancel() }
    }

    private class MemorySettings : EndpointPreferences { override var baseUrl = "https://example.com" }
    private open class FakeApi : AccountApi {
        override suspend fun login(server: String, username: String, password: String) = LoginDto("a", 1100)
        override suspend fun me(server: String, token: String) = AccountDto("a", "a", true, false, listOf(MembershipDto("p1", "One", "DEVELOPER")))
        override suspend fun projects(server: String, token: String) = listOf(ProjectDto("p1", "One"))
        override suspend fun logout(server: String, token: String) = Unit
    }
}
