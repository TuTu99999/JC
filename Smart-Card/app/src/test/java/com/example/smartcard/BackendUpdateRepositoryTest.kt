package com.example.smartcard

import com.example.smartcard.core.network.*
import com.example.smartcard.core.recovery.*
import com.example.smartcard.core.session.*
import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.data.repository.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import org.json.*
import org.junit.Assert.*
import org.junit.Test
import java.io.File

class BackendUpdateRepositoryTest {
    private val actor=Account("owner","Owner",true,false,listOf(Membership("p","Project",ProjectRole.APPROVER),Membership("p","Project",ProjectRole.DEVELOPER)))
    private class Projects(generation:Long=1):ProjectRepository {
        override val state=MutableStateFlow(ProjectState(generation,selected=Project("p","Project")))
        override suspend fun refresh()=AppResult.Success(emptyList<Project>())
        override fun select(projectId:String):AppResult<Project>{val p=Project(projectId,projectId);state.value=state.value.copy(selected=p);return AppResult.Success(p)}
        override fun clear(){state.value=ProjectState()}
    }
    private data class Call(val path:String,val method:String,val body:String?,val key:String?,val token:String?)
    private class Transport(val handle:(Call)->String):HttpTransport() {
        val calls=mutableListOf<Call>()
        override suspend fun request(server:String,path:String,method:String,token:String?,body:String?,idempotencyKey:String?,upload:File?,bridgePairing:String?,binary:ByteArray?,contentType:String):Response {
            val call=Call(path,method,body,idempotencyKey,token);calls+=call
            return Response(if(path=="/auth/change-password")204 else 200,handle(call),null,null)
        }
    }
    private inner class Fixture(handle:(Call)->String) {
        val work=CoroutineScope(SupervisorJob()+Dispatchers.Unconfined)
        val sessions=SessionStore(work,EpochClock {1000})
        val session=sessions.establish(sessions.beginAttempt(),"token","https://backend.example",actor,2000)!!
        val projects=Projects(session.generation);val http=Transport(handle);val client=BackendClient(http)
        val accountScope=AccountScope(session.generation,actor.id);val scope=ProjectScope(session.generation,"p")
        val access=ProjectAccess(sessions,projects)
    }
    private fun fixture(handle:(Call)->String,block:suspend Fixture.()->Unit)=runBlocking {
        val f=Fixture(handle);try{f.block()}finally{f.work.cancel()}
    }
    private fun card(id:String="card",owner:String="owner")=JSONObject().put("id",id).put("owner_id",owner).put("status","ACTIVE")
        .put("version",1).put("key_version",1).put("fingerprint","fingerprint").put("key_validity_days",30).put("pin_validity_days",14)
        .put("key_status","CURRENT").put("pin_status","CURRENT").put("key_expires_at",2000).put("pin_expires_at",2000).put("pin_changed_at",900)
        .put("last_sign_counter","18446744073709551615").put("revoked_reason",JSONObject.NULL).put("revoked_at",JSONObject.NULL).put("revocation_synced_to_card_at",JSONObject.NULL)
    private fun artifact(id:String="apk",owner:String="owner",version:Int=1,archived:Boolean=false)=JSONObject().put("id",id).put("project_id","p")
        .put("package_name","com.example.app").put("version_name","2.0").put("version_code","2").put("sha256","a".repeat(64))
        .put("certificate_sha256","b".repeat(64)).put("size",3).put("permissions",JSONArray()).put("min_sdk",26).put("target_sdk",37)
        .put("uploaded_by",owner).put("created_at",900).put("version",version).put("archived_at",if(archived)1000 else JSONObject.NULL)
        .put("archive_reason",if(archived)"Reason" else JSONObject.NULL)

    @Test fun personalAndApprovalCardDiscoveryNeverCallAdminRegistry()=fixture({call->when(call.path){"/me/profile"->"{\"card_id\":\"card\"}";"/cards/card"->card().toString();else->error("Unexpected ${call.path}")}}) {
        val personal=DefaultPersonalRepository(AccountFeatureApi(client),AccountAccess(sessions))
        val approvals=DefaultApprovalRepository(HttpApprovalApi(client),access)
        assertEquals("card",(personal.cards(accountScope) as AppResult.Success).value.single().id)
        assertEquals("card",(approvals.cards(scope) as AppResult.Success).value.single().id)
        assertFalse(http.calls.any {it.path=="/cards"})
    }
    @Test fun noIssuedCardIsAnEmptyOwnerDirectoryWithoutRegistryRequest()=fixture({call->require(call.path=="/me/profile");"{\"card_id\":null}"}) {
        assertTrue(OwnCardsApi(client).current("https://backend.example","token").isEmpty())
        assertEquals(1,http.calls.size)
    }
    @Test fun foreignCardInOwnerDiscoveryIsRejectedBeforeItCanBeSelected()=fixture({call->if(call.path=="/me/profile")"{\"card_id\":\"card\"}" else card(owner="other").toString()}) {
        val result=DefaultApprovalRepository(HttpApprovalApi(client),access).cards(scope)
        assertTrue(result is AppResult.Failure)
    }
    @Test fun ownerQuotaDirectoryCanIncludeOldCardsWithoutAdminAccess()=fixture({call->when(call.path){"/me/profile"->"{\"card_id\":\"card\"}";"/me/quota-grants"->"[{\"card_id\":\"old-card\"}]";"/cards/card"->card().toString();"/cards/old-card"->card("old-card").toString();else->error(call.path)}}) {
        val result=DefaultQuotaRepository(HttpQuotaApi(client),AccountAccess(sessions),EpochClock {1000}).directory(accountScope,false) as AppResult.Success
        assertEquals(listOf("card","old-card"),result.value.cards.map {it.id})
        assertFalse(http.calls.any {it.path=="/cards" || it.path=="/users"})
    }
    @Test fun realWorkSummaryIsBoundToSelectedProject()=fixture({call->require(call.path=="/projects/p/work-summary");"{\"assigned_to_me_pending\":3,\"my_requests_by_status\":{\"DRAFT\":2},\"deployments\":{\"started\":1,\"unknown\":0},\"card_warnings\":{\"key\":0,\"pin\":1}}"}) {
        val repository=DefaultWorkSummaryRepository(client,access)
        val result=repository.get(scope) as AppResult.Success
        assertEquals(3,result.value.assignedPending);assertEquals(2,result.value.ownRequests["DRAFT"])
        assertTrue(repository.get(scope.copy(projectId="other")) is AppResult.Failure);assertEquals(1,http.calls.size)
    }
    @Test fun negativeSummaryCountsAreRejectedInsteadOfDisplayedAsZero()=fixture({"{\"assigned_to_me_pending\":-1,\"my_requests_by_status\":{},\"deployments\":{\"started\":0,\"unknown\":0},\"card_warnings\":{\"key\":0,\"pin\":0}}"}) {
        assertTrue(DefaultWorkSummaryRepository(client,access).get(scope) is AppResult.Failure)
    }
    @Test fun nativeRunnerUsesAuthenticatedConsoleAndRejectsAnotherPreparer()=fixture({ call ->
        assertEquals("/card-console/runner/job/run", call.path)
        assertEquals("POST", call.method)
        assertEquals("token", call.token)
        "{}"
    }) {
        val runner=com.example.smartcard.data.remote.bridge.HttpDeploymentRunner(client,access)
        assertTrue(runner.configure(scope,"http://127.0.0.1:8766","pairing") is AppResult.Success)
        val job=Deployment("job","request",null,"group","device","runner",actor.id,"PREPARED",null,null,1000,null,null,null)
        assertTrue(runner.run(scope,job.copy(preparedBy="other")) is AppResult.Failure)
        assertTrue(http.calls.isEmpty())
        assertTrue(runner.run(scope,job) is AppResult.Success)
        assertEquals(1,http.calls.size)
    }
    @Test fun artifactCatalogReadsAllPagesWithArchiveMetadata()=fixture({call->
        require(call.path.startsWith("/projects/p/artifacts?"))
        if(call.path.endsWith("offset=0"))JSONArray((0 until 100).map {artifact("a$it")}).toString()
        else JSONArray().put(artifact("last",archived=true)).toString()
    }) {
        val rows=HttpReleaseApi(client).allArtifacts("https://backend.example","token","p")
        assertEquals(101,rows.size);assertNotNull(rows.last().archivedAt)
        assertTrue(http.calls.all {it.path.contains("include_archived=true")})
    }
    @Test fun archiveSendsExpectedVersionReasonAndStableIdempotencyKey()=fixture({call->
        if(call.method=="GET")JSONArray().put(artifact()).toString() else {
            assertEquals("/artifacts/apk/archive",call.path);assertEquals("archive-key",call.key)
            val body=JSONObject(call.body!!);assertEquals(1,body.getInt("expected_version"));assertEquals("Reason",body.getString("reason"))
            artifact(version=2,archived=true).toString()
        }
    }) {
        val repository=DefaultInventoryRepository(HttpReleaseApi(client),access)
        val apk=ArtifactDto(artifact()).toDomain()
        assertNotNull((repository.archive(scope,apk," Reason ","archive-key") as AppResult.Success).value.archivedAt)
        assertEquals(1,http.calls.count {it.method=="POST"})
        assertTrue(repository.archive(scope,apk.copy(uploadedBy="other"),"Reason","foreign") is AppResult.Failure)
        assertEquals(1,http.calls.count {it.method=="POST"})
    }
    @Test fun archiveRevisionChangedBeforeConfirmationCannotWrite()=fixture({JSONArray().put(artifact(version=2)).toString()}) {
        val result=DefaultInventoryRepository(HttpReleaseApi(client),access).archive(scope,ArtifactDto(artifact()).toDomain(),"Reason","archive-key")
        assertEquals("VERSION_CONFLICT",(result as AppResult.Failure).error.code)
        assertFalse(http.calls.any {it.method=="POST"})
    }
    @Test fun passwordChangeUsesCurrentSessionAndNeverJournalsCredentials()=fixture({call->
        assertEquals("/auth/change-password",call.path);assertEquals("POST",call.method);assertEquals("token",call.token)
        val body=JSONObject(call.body!!);assertEquals("old-secret",body.getString("current_password"));assertEquals("replacement-secret",body.getString("new_password"));""
    }) {
        val journal=RecoveryJournal(object:RecoveryStore{var data:ByteArray?=null;override fun read()=data;override fun write(bytes:ByteArray){data=bytes}})
        val recovery=NetworkRecovery(journal,{sessions.lease()},projects)
        val api=HttpAccountApi(object:HttpTransport(){override suspend fun request(server:String,path:String,method:String,token:String?,body:String?,idempotencyKey:String?,upload:File?,bridgePairing:String?,binary:ByteArray?,contentType:String)=http.request(server,path,method,token,body,idempotencyKey,upload,bridgePairing,binary,contentType)})
        val settings=object:EndpointPreferences{override var baseUrl="https://backend.example"}
        // The shared recovery policy excludes all auth routes before fingerprinting request bodies.
        assertNull(recovery.begin("https://backend.example","/auth/change-password","POST","token","{\"current_password\":\"old-secret\"}","password-key",null,false))
        val repo=DefaultAuthRepository(api,sessions,settings)
        assertTrue(repo.changePassword("old-secret","replacement-secret","password-key") is AppResult.Success)
        assertEquals(session,sessions.state.value.session);assertTrue(journal.state.value.isEmpty())
    }
}
