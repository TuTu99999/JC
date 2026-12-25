package com.example.smartcard

import android.net.Uri
import com.example.smartcard.data.local.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import com.example.smartcard.ui.auth.ChangePasswordViewModel
import com.example.smartcard.ui.releases.ReleaseFeatureViewModel
import com.example.smartcard.ui.workspace.WorkspaceViewModel
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.lang.reflect.Proxy

class BackendUpdateFlowTest {
    private val actor=Account("owner","Owner",true,false,listOf(Membership("p","One",ProjectRole.DEVELOPER),Membership("p","One",ProjectRole.APPROVER),Membership("p2","Two",ProjectRole.APPROVER)))
    private class Auth(actor:Account):AuthRepository {
        override val state=MutableStateFlow(AuthState(AccountSession(1,actor,Long.MAX_VALUE)))
        var writes=0;var failure:AppFailure?=null;var gate:CompletableDeferred<Unit>?=null
        override suspend fun login(serverUrl:String,username:String,password:String)=AppResult.Success(state.value.session!!)
        override suspend fun refreshAccount()=AppResult.Success(state.value.session!!)
        override suspend fun logout():AppResult<Unit>{state.value=AuthState();return AppResult.Success(Unit)}
        override suspend fun changePassword(current:String,replacement:String,key:String):AppResult<Unit>{writes++;gate?.await();return failure?.let {AppResult.Failure(it)} ?: AppResult.Success(Unit)}
    }
    private class Projects:ProjectRepository {
        override val state=MutableStateFlow(ProjectState(1,selected=Project("p","One")))
        override suspend fun refresh()=AppResult.Success(emptyList<Project>())
        override fun select(projectId:String):AppResult<Project>{val p=Project(projectId,projectId);state.value=state.value.copy(selected=p);return AppResult.Success(p)}
        override fun clear(){state.value=ProjectState()}
    }
    private val apk=Artifact("apk","p","com.example.app","2.0","2","a".repeat(64),"b".repeat(64),3,emptyList(),26,37,uploadedBy="owner")
    private inner class Inventory:InventoryRepository {
        val keys=mutableListOf<String>();val replays=mutableListOf<Boolean>();val reasons=mutableListOf<String>();var failure:AppFailure?=null
        override suspend fun artifacts(scope:ProjectScope)=AppResult.Success(listOf(apk))
        override suspend fun catalog(scope:ProjectScope):AppResult<ReleaseCatalog> = error("Not a request form")
        override suspend fun upload(scope:ProjectScope,file:File,sha256:String,key:String):AppResult<Artifact> = error("No APK upload")
        override suspend fun archive(scope:ProjectScope,artifact:Artifact,reason:String,key:String,replay:Boolean):AppResult<Artifact>{keys+=key;replays+=replay;reasons+=reason;return failure?.let {AppResult.Failure(it)} ?: AppResult.Success(artifact.copy(version=artifact.version+1,archivedAt=1000))}
    }
    private inner class Fixture {
        val work=CoroutineScope(SupervisorJob()+Dispatchers.Unconfined);val auth=Auth(actor);val projects=Projects();val inventory=Inventory()
        val password=ChangePasswordViewModel(auth,work)
        val scope=AccountScope(1,actor.id)
        fun release():ReleaseFeatureViewModel {
            val repository=Proxy.newProxyInstance(ReleaseRepository::class.java.classLoader,arrayOf(ReleaseRepository::class.java)){_,_,_->error("No release request mutation in artifact flow")} as ReleaseRepository
            return ReleaseFeatureViewModel("artifacts",null,auth,projects,inventory,repository,object:ApkSource{override suspend fun stage(uri:Uri):StagedApk=error("No staging")},suppliedScope=work)
        }
    }
    private fun fixture(block:suspend Fixture.()->Unit)=runBlocking {val f=Fixture();try{f.block()}finally{f.work.cancel()}}
    @Test fun passwordRequiresCurrentNewAndMatchingConfirmation()=fixture {
        password.submit("old-secret","short","short",scope);assertEquals(0,auth.writes)
        password.submit("old-secret","replacement-secret","different-secret",scope);assertEquals(0,auth.writes)
        password.submit("old-secret","replacement-secret","replacement-secret",scope);assertEquals(1,auth.writes);assertTrue(password.state.value.success)
    }
    @Test fun passwordCannotSubmitTwiceWhileInFlightOrAfterSuccess()=fixture {
        auth.gate=CompletableDeferred();password.submit("old-secret","replacement-secret","replacement-secret",scope)
        password.submit("old-secret","replacement-secret","replacement-secret",scope);assertEquals(1,auth.writes)
        auth.gate!!.complete(Unit);password.submit("old-secret","replacement-secret","replacement-secret",scope);assertEquals(1,auth.writes)
    }
    @Test fun unknownPasswordResultDoesNotAutomaticallyRetryOrKeepInputInState()=fixture {
        auth.failure=AppFailure("NETWORK_ERROR");password.submit("old-secret","replacement-secret","replacement-secret",scope)
        assertTrue(password.state.value.uncertain);assertFalse(password.state.value.success)
        password.submit("old-secret","replacement-secret","replacement-secret",scope);assertEquals(1,auth.writes)
        assertFalse(password.state.value.toString().contains("old-secret"));assertFalse(password.state.value.toString().contains("replacement-secret"))
    }
    @Test fun changedLoginInvalidatesPasswordConfirmationAndLateResult()=fixture {
        auth.gate=CompletableDeferred();password.submit("old-secret","replacement-secret","replacement-secret",scope)
        auth.state.value=AuthState(AccountSession(2,actor,Long.MAX_VALUE));auth.gate!!.complete(Unit)
        assertEquals(2L,password.state.value.scope?.generation);assertFalse(password.state.value.success)
        password.submit("old-secret","replacement-secret","replacement-secret",scope);assertEquals(1,auth.writes)
    }
    @Test fun artifactRetryKeepsExactlyTheOriginalKeyReasonAndVersion()=fixture {
        val vm=release();inventory.failure=AppFailure("NETWORK_ERROR")
        vm.archive(ProjectScope(1,"p"),apk,"Reason");assertTrue(vm.state.value.uncertain)
        vm.archive(ProjectScope(1,"p"),apk,"Other reason");assertEquals(1,inventory.keys.size)
        inventory.failure=null;vm.reload()
        assertEquals(1,inventory.keys.distinct().size);assertEquals(listOf(false,true),inventory.replays);assertEquals(listOf("Reason","Reason"),inventory.reasons)
        assertFalse(vm.state.value.uncertain);assertTrue(vm.state.value.artifacts.isEmpty())
    }
    @Test fun archiveConfirmationCannotCrossProjectOrArtifactOwner()=fixture {
        val vm=release();vm.archive(ProjectScope(1,"other"),apk,"Reason");vm.archive(ProjectScope(1,"p"),apk.copy(uploadedBy="other"),"Reason")
        assertTrue(inventory.keys.isEmpty());projects.select("p2");vm.archive(ProjectScope(1,"p"),apk,"Reason");assertTrue(inventory.keys.isEmpty())
    }
    @Test fun changingProjectClearsSummaryBeforeNewResponseArrives()=fixture {
        val gate=CompletableDeferred<Unit>()
        val repository=object:WorkSummaryRepository {override suspend fun get(scope:ProjectScope):AppResult<WorkSummary>{if(scope.projectId=="p2")gate.await();return AppResult.Success(WorkSummary(if(scope.projectId=="p")3 else 7,emptyMap(),0,0,0,0))}}
        val vm=WorkspaceViewModel(auth,projects,repository,work)
        assertEquals(3,vm.state.value.summary?.assignedPending)
        projects.select("p2");assertNull(vm.state.value.summary);assertTrue(vm.state.value.summaryLoading)
        gate.complete(Unit);assertEquals(7,vm.state.value.summary?.assignedPending)
    }
    @Test fun failedSummaryShowsErrorInsteadOfZeroCounts()=fixture {
        val vm=WorkspaceViewModel(auth,projects,object:WorkSummaryRepository{override suspend fun get(scope:ProjectScope)=AppResult.Failure(AppFailure("NETWORK_ERROR"))},work)
        assertNull(vm.state.value.summary);assertEquals("NETWORK_ERROR",vm.state.value.summaryError?.code)
    }
    @Test fun approverCannotPrepareOwnRequestEvenWhenAlsoDeveloperOrAdmin() {
        val row=ReleaseRequest("r","R","p","apk","env","device",actor.id,listOf("other"),"Reason","RELEASE","APPROVED",1,emptyList(),1,1,"APPROVED",true,false)
        assertFalse(DeploymentRules.canPrepare(row,actor.copy(isAdmin=true)))
        assertTrue(DeploymentRules.canPrepare(row.copy(requesterId="other"),actor))
        assertTrue(RoleMigrationPolicy.bridgeRunAvailable)
    }
}
