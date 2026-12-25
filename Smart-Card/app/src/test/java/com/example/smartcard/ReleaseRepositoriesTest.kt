package com.example.smartcard

import com.example.smartcard.core.session.*
import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.data.repository.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.ProjectRepository
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import org.junit.Assert.*
import org.junit.Test
import java.io.File

class ReleaseRepositoriesTest {
    @Test fun lateResponseFromAnotherProjectIsDiscarded() = runBlocking {
        fixture { sessions, projects, scope ->
            val gate = CompletableDeferred<Unit>()
            val api = object : FakeApi() { override suspend fun list(server: String, token: String, project: String): List<ReleaseRequest> { gate.await(); return listOf(row()) } }
            val repo = DefaultReleaseRepository(api, ProjectAccess(sessions, projects))
            val result = async(start = CoroutineStart.UNDISPATCHED) { repo.list(scope) }
            projects.state.value = projects.state.value.copy(selected = Project("p2", "Two"))
            gate.complete(Unit)
            assertEquals("SCOPE_CHANGED", (result.await() as AppResult.Failure).error.code)
        }
    }
    @Test fun late401DoesNotClearNewAccountOrProjects() = runBlocking {
        fixture { sessions, projects, scope ->
            val gate = CompletableDeferred<Unit>()
            val api = object : FakeApi() { override suspend fun list(server: String, token: String, project: String): List<ReleaseRequest> { gate.await(); throw ApiFailure(AppFailure("AUTH_INVALID", 401)) } }
            val repo = DefaultReleaseRepository(api, ProjectAccess(sessions, projects))
            val result = async(start = CoroutineStart.UNDISPATCHED) { repo.list(scope) }
            val fresh = sessions.establish(sessions.beginAttempt(), "new", "https://example.com", account().copy(id = "new"), 2000)!!
            projects.state.value = ProjectState(fresh.generation, selected = Project("p2", "Two"))
            gate.complete(Unit); result.await()
            assertEquals("new", sessions.state.value.session!!.account.id)
            assertEquals("p2", projects.state.value.selected!!.id)
        }
    }
    @Test fun foreignProjectPayloadIsRejectedAndAdminDoesNotGainDeveloperRole() = runBlocking {
        fixture { sessions, projects, scope ->
            val api = object : FakeApi() { override suspend fun list(server: String, token: String, project: String) = listOf(row().copy(projectId = "other")) }
            val access = ProjectAccess(sessions, projects)
            assertTrue(DefaultReleaseRepository(api, access).list(scope) is AppResult.Failure)
            val fresh = sessions.establish(sessions.beginAttempt(), "admin", "https://example.com", Account("admin", "admin", true, true, emptyList()), 2000)!!
            projects.state.value = ProjectState(fresh.generation, selected = Project("p1", "One"))
            val denied = access.execute(ProjectScope(fresh.generation, "p1"), ProjectRole.DEVELOPER) { error("must not call API") }
            assertEquals("SCOPE_CHANGED", (denied as AppResult.Failure).error.code)
        }
    }
    @Test fun actionsRequireOwnershipAssignedRoleAndKnownStatuses() {
        val account = account()
        assertTrue(ReleaseActions.editable(row(), account))
        assertFalse(ReleaseActions.editable(row().copy(requesterId = "other"), account))
        assertFalse(ReleaseActions.editable(row().copy(status = "FUTURE_STATUS"), account))
        assertFalse(ReleaseActions.editable(row().copy(action = "ROLLBACK"), account))
        assertTrue(ReleaseActions.withdrawable(row(), account.copy(memberships = emptyList())))
        val approver = Account("reviewer", "reviewer", true, false, listOf(Membership("p1", "One", ProjectRole.APPROVER)))
        assertTrue(ReleaseActions.rejectable(row().copy(status = "PENDING_APPROVAL"), approver))
        assertFalse(ReleaseActions.rejectable(row().copy(status = "PENDING_APPROVAL", requesterId = "reviewer"), approver))
        assertFalse(ReleaseActions.rejectable(row().copy(status = "APPROVED"), approver))
    }
    @Test fun crossProjectActionsAreRejectedBeforeAnyMutation() = runBlocking {
        fixture { sessions,projects,scope ->
            var writes=0
            val api=object:FakeApi(){
                override suspend fun detail(server:String,token:String,id:String)=row().copy(projectId="p2")
                override suspend fun act(server:String,token:String,id:String,revision:Int,action:String,reason:String?,key:String):ReleaseRequest{writes++;return row()}
            }
            val result=DefaultReleaseRepository(api,ProjectAccess(sessions,projects)).act(scope,"r",1,"submit",null,"key")
            assertEquals("FORBIDDEN",(result as AppResult.Failure).error.code);assertEquals(0,writes)
        }
    }
    @Test fun staleRevisionCannotBeSubmittedWithANewIntent() = runBlocking {
        fixture { sessions,projects,scope ->
            var writes=0
            val api=object:FakeApi(){
                override suspend fun detail(server:String,token:String,id:String)=row().copy(revision=2)
                override suspend fun act(server:String,token:String,id:String,revision:Int,action:String,reason:String?,key:String):ReleaseRequest{writes++;return row()}
            }
            val result=DefaultReleaseRepository(api,ProjectAccess(sessions,projects)).act(scope,"r",1,"submit",null,"key")
            assertEquals("VERSION_CONFLICT",(result as AppResult.Failure).error.code);assertEquals(0,writes)
        }
    }
    @Test fun exactReplayCanResolveAnAlreadySubmittedRequest() = runBlocking {
        fixture { sessions,projects,scope ->
            var observedKey=""
            val api=object:FakeApi(){
                override suspend fun detail(server:String,token:String,id:String)=row().copy(status="PENDING_APPROVAL")
                override suspend fun act(server:String,token:String,id:String,revision:Int,action:String,reason:String?,key:String):ReleaseRequest{observedKey=key;return row().copy(status="PENDING_APPROVAL")}
            }
            val result=DefaultReleaseRepository(api,ProjectAccess(sessions,projects)).replayAct(scope,"r",1,"submit",null,"original-key")
            assertTrue(result is AppResult.Success);assertEquals("original-key",observedKey)
        }
    }
    private suspend fun fixture(block: suspend (SessionStore, Projects, ProjectScope) -> Unit) {
        val coroutineScope = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        try {
            val sessions = SessionStore(coroutineScope, EpochClock { 1000 })
            val session = sessions.establish(sessions.beginAttempt(), "token", "https://example.com", account(), 2000)!!
            val projects = Projects(ProjectState(session.generation, selected = Project("p1", "One")))
            block(sessions, projects, ProjectScope(session.generation, "p1"))
        } finally { coroutineScope.cancel() }
    }
    private class Projects(initial: ProjectState) : ProjectRepository {
        override val state = MutableStateFlow(initial)
        override suspend fun refresh() = AppResult.Success(emptyList<Project>())
        override fun select(projectId: String) = AppResult.Failure(AppFailure("FORBIDDEN"))
        override fun clear() { state.value = ProjectState() }
    }
    private open class FakeApi : ReleaseApi {
        override suspend fun artifacts(server: String, token: String, project: String): List<Artifact> = error("unused")
        override suspend fun catalog(server: String, token: String, project: String): ReleaseCatalog = error("unused")
        override suspend fun upload(server: String, token: String, project: String, file: File, key: String): Artifact = error("unused")
        override suspend fun list(server: String, token: String, project: String): List<ReleaseRequest> = error("unused")
        override suspend fun detail(server: String, token: String, id: String): ReleaseRequest = error("unused")
        override suspend fun save(server: String, token: String, draft: ReleaseDraft, id: String?, revision: Int?, key: String): ReleaseRequest = error("unused")
        override suspend fun act(server: String, token: String, id: String, revision: Int, action: String, reason: String?, key: String): ReleaseRequest = error("unused")
    }
    private fun account() = Account("creator", "creator", true, false, listOf(Membership("p1", "One", ProjectRole.DEVELOPER), Membership("p2", "Two", ProjectRole.AUDITOR)))
    private fun row() = ReleaseRequest("r", "rel", "p1", "apk", "env", "device", "creator", listOf("reviewer"), "reason", "RELEASE", "DRAFT", 1, emptyList(), null, null, null, null, false)
}
