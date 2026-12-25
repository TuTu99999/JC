package com.example.smartcard

import com.example.smartcard.core.session.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import com.example.smartcard.ui.deployments.*
import com.example.smartcard.ui.releases.ReleaseScreenState
import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.data.repository.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import org.junit.Assert.*
import org.junit.Test
import java.lang.reflect.Proxy

class DeveloperRollbackTest {
    private val actor=Account("developer","Developer",true,false,listOf(Membership("p1","Project",ProjectRole.DEVELOPER)))
    private fun request(id:String,artifact:String)=ReleaseRequest(id,id,"p1",artifact,"env","device","author",listOf("reviewer"),"Reason","RELEASE","APPROVED",1,listOf("reviewer"),1,1,"APPROVED",true,false)
    private fun job(id:String,requestId:String)=Deployment(id,requestId,null,"group","device","runner","operator","SUCCEEDED","hash","1",1000,1000,1001,null)
    private val target=job("target","r-old")
    private val current=job("current","r-new")
    private fun snapshot(currentJob:Deployment=current):DeploymentSnapshot {
        val catalog=ReleaseCatalog(listOf(Artifact("apk-old","p1","com.example.app","1.0","1","a".repeat(64),"b".repeat(64),3,emptyList(),26,37),Artifact("apk-new","p1","com.example.app","2.0","2","c".repeat(64),"b".repeat(64),3,emptyList(),26,37)),
            listOf(ReleaseEnvironment("env","p1","Testing")),listOf(ReleaseDevice("device","env","Pixel","emulator-5554","runner")),listOf(ProjectMember("reviewer","Reviewer",null,setOf(ProjectRole.APPROVER))),mapOf("env" to 1),false)
        return DeploymentSnapshot(ProjectHistory(listOf(request("r-old","apk-old"),request("r-new","apk-new")),emptyList(),listOf(target,currentJob),emptyList()),catalog,mapOf("device" to DeviceJobs(currentJob.id,listOf(target,currentJob))))
    }
    private fun rollbackRow(base:String="current")=request("rollback","apk-old").copy(action="ROLLBACK",status="DRAFT",requesterId=actor.id,signedApproverIds=emptyList(),targetDeploymentId=target.id,baseDeploymentId=base)
    private class Auth(actor:Account):AuthRepository {
        override val state=MutableStateFlow(AuthState(AccountSession(1,actor,Long.MAX_VALUE)))
        override suspend fun login(serverUrl:String,username:String,password:String)=AppResult.Success(state.value.session!!)
        override suspend fun refreshAccount()=AppResult.Success(state.value.session!!)
        override suspend fun logout():AppResult<Unit>{state.value=AuthState();return AppResult.Success(Unit)}
    }
    private class Projects(generation:Long=1):ProjectRepository {
        override val state=MutableStateFlow(ProjectState(generation,selected=Project("p1","Project")))
        override suspend fun refresh()=AppResult.Success(emptyList<Project>())
        override fun select(projectId:String):AppResult<Project>{val p=Project(projectId,projectId);state.value=state.value.copy(selected=p);return AppResult.Success(p)}
        override fun clear(){state.value=ProjectState()}
    }
    private class Runner:DeploymentRunner {
        var runs=0
        override fun configure(scope:ProjectScope,url:String,pairing:String)=AppResult.Success(Unit)
        override suspend fun run(scope:ProjectScope,job:Deployment):AppResult<Unit>{runs++;return AppResult.Success(Unit)}
        override fun retain(scope:ProjectScope?){}
    }
    private class Connections:ConnectionRepository {
        override val state=MutableStateFlow(ConnectionStatus(ConnectionConfiguration("","")))
        override fun save(configuration:ConnectionConfiguration,pairing:String,generation:Long?)=AppResult.Success(Unit)
        override fun configure(scope:ProjectScope,target:(String,String)->AppResult<Unit>)=AppResult.Success(Unit)
    }
    private inner class Repo:DeploymentRepository {
        var data=snapshot();var lose=false;var base="current";val keys=mutableListOf<String>();val replays=mutableListOf<Boolean>()
        override suspend fun snapshot(scope:ProjectScope)=AppResult.Success(data)
        override suspend fun detail(scope:ProjectScope,id:String)=AppResult.Success(target)
        override suspend fun context(scope:ProjectScope,requestId:String):AppResult<PrepareContext> = error("No deployment preparation in rollback flow")
        override suspend fun prepare(scope:ProjectScope,draft:PrepareDraft,key:String,replay:Boolean):AppResult<Deployment> = error("No deployment preparation")
        override suspend fun rollback(scope:ProjectScope,draft:RollbackDraft,key:String,replay:Boolean):AppResult<ReleaseRequest>{keys+=key;replays+=replay;return if(lose)AppResult.Failure(AppFailure("NETWORK_ERROR"))else AppResult.Success(rollbackRow(base))}
    }
    private inner class Fixture {
        val work=CoroutineScope(SupervisorJob()+Dispatchers.Unconfined);val auth=Auth(actor);val projects=Projects();val repo=Repo();val runner=Runner();val operations=DeploymentOperations(repo,runner)
        val vm=DeploymentViewModel("rollback",null,target.id,"device",auth,projects,repo,operations,runner,Connections(),work)
        fun ready():RollbackConfirmation {vm.choose("approvers",listOf("reviewer"));vm.reason("Reason");return requireNotNull(vm.rollbackConfirmation())}
    }
    private fun fixture(block:Fixture.()->Unit){val f=Fixture();try{f.block()}finally{f.work.cancel()}}
    @Test fun creatingRollbackOnlyCreatesANewDraftAndNeverRunsTheEmulator()=fixture {
        vm.rollback(ready())
        val saved=vm.state.value.saved as DeploymentSaved.Request
        assertEquals("DRAFT",saved.value.status);assertEquals("ROLLBACK",saved.value.action);assertEquals(0,runner.runs)
    }
    @Test fun changedBaselineInvalidatesTheOldConfirmationBeforeWriting()=fixture {
        val expected=ready();repo.data=snapshot(current.copy(id="new-current"));vm.refresh();vm.rollback(expected)
        assertTrue(repo.keys.isEmpty())
    }
    @Test fun unknownRollbackReplaysItsKeyAndKeepsItsOriginalBaseline()=fixture {
        val expected=ready();repo.lose=true;vm.rollback(expected);vm.rollback(expected)
        assertEquals(1,repo.keys.size);val pending=requireNotNull(vm.state.value.pending)
        assertEquals(current.id,(pending.mutation as DeploymentMutation.Rollback).baselineId)
        repo.lose=false;vm.resume(pending.mutation.key)
        assertEquals(1,repo.keys.distinct().size);assertEquals(listOf(false,true),repo.replays);assertEquals(0,runner.runs)
    }
    @Test fun serverBaselineDriftIsReportedOnTheSavedDraft()=fixture {
        repo.base="changed-during-write";vm.rollback(ready())
        assertTrue((vm.state.value.saved as DeploymentSaved.Request).baselineChanged)
    }
    @Test fun rollbackSubmissionRequiresCurrentVersionContext() {
        val row=rollbackRow()
        assertFalse(ReleaseScreenState(detail=row).rollbackReady)
        assertTrue(ReleaseScreenState(detail=row,rollbackSnapshot=snapshot()).rollbackReady)
        assertFalse(ReleaseScreenState(detail=row,rollbackSnapshot=snapshot(current.copy(id="new-current"))).rollbackReady)
        assertFalse(ReleaseScreenState(detail=row.copy(artifactId="other"),rollbackSnapshot=snapshot()).rollbackReady)
    }
    @Test fun repositoryRechecksBaselineBeforeCallingCreateRollback()=runBlocking {
        val work=CoroutineScope(SupervisorJob()+Dispatchers.Unconfined)
        try {
            val sessions=SessionStore(work,EpochClock {1000});val session=sessions.establish(sessions.beginAttempt(),"token","https://backend.example",actor,2000)!!
            val data=snapshot();var writes=0
            val release=fake<ReleaseApi>{name,args->when(name){"detail"->data.history.requests.single { it.id==args!![2] };"catalog"->data.catalog;"allArtifacts"->data.catalog.artifacts;else->error(name)}}
            val deployment=fake<DeploymentApi>{name,args->when(name){"detail"->data.history.deployments.single { it.id==args!![2] };"history"->data.history;"devices"->data.devices.getValue("device");"rollback"->{writes++;rollbackRow()};else->error(name)}}
            val approvals=fake<ApprovalRepository>{name,_->error("Unexpected approval call $name")}
            val repo=DefaultDeploymentRepository(deployment,release,approvals,ProjectAccess(sessions,Projects(session.generation)))
            val result=repo.rollbackReviewed(ProjectScope(session.generation,"p1"),RollbackDraft(target.id,listOf("reviewer"),"Reason"),"old-baseline","key")
            assertEquals("REQUEST_REVIEW_CHANGED",(result as AppResult.Failure).error.code);assertEquals(0,writes)
        }finally{work.cancel()}
    }
    private inline fun <reified T> fake(noinline call:(String,Array<out Any?>?)->Any?):T=Proxy.newProxyInstance(T::class.java.classLoader,arrayOf(T::class.java)){_,method,args->call(method.name,args)} as T
}
