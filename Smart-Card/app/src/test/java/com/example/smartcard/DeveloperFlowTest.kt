package com.example.smartcard

import android.net.Uri
import com.example.smartcard.data.local.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import com.example.smartcard.ui.releases.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import org.junit.Assert.*
import org.junit.Test
import java.io.File

class DeveloperFlowTest {
    private val actor=Account("developer","Developer",true,false,listOf(Membership("p1","Project",ProjectRole.DEVELOPER)))
    private val apk=Artifact("apk","p1","com.example.app","2.0","2","a".repeat(64),"b".repeat(64),3,emptyList(),26,37)
    private val catalog=ReleaseCatalog(listOf(apk),listOf(ReleaseEnvironment("env","p1","Testing")),listOf(ReleaseDevice("device","env","Pixel","emulator-5554","runner")),
        listOf(ProjectMember("approver","Reviewer","Reviewer",setOf(ProjectRole.APPROVER)),ProjectMember(actor.id,actor.username,null,setOf(ProjectRole.DEVELOPER,ProjectRole.APPROVER))),mapOf("env" to 1),false)
    private class Auth(account:Account):AuthRepository {
        override val state=MutableStateFlow(AuthState(AccountSession(1,account,Long.MAX_VALUE)))
        override suspend fun login(serverUrl:String,username:String,password:String)=AppResult.Success(state.value.session!!)
        override suspend fun refreshAccount()=AppResult.Success(state.value.session!!)
        override suspend fun logout():AppResult<Unit>{state.value=AuthState();return AppResult.Success(Unit)}
    }
    private class Projects:ProjectRepository {
        override val state=MutableStateFlow(ProjectState(1,selected=Project("p1","Project")))
        override suspend fun refresh()=AppResult.Success(emptyList<Project>())
        override fun select(projectId:String):AppResult<Project>{val p=Project(projectId,projectId);state.value=state.value.copy(selected=p);return AppResult.Success(p)}
        override fun clear(){state.value=ProjectState()}
    }
    private inner class Inventory:InventoryRepository {
        var current=catalog;var rows=emptyList<Artifact>();var uploads=0;var lookupFailure:AppFailure?=null;var loseUpload=false
        val keys=mutableListOf<String>();var gate:CompletableDeferred<Unit>?=null
        override suspend fun artifacts(scope:ProjectScope):AppResult<List<Artifact>> = lookupFailure?.let { AppResult.Failure(it) } ?: AppResult.Success(rows)
        override suspend fun catalog(scope:ProjectScope)=AppResult.Success(current)
        override suspend fun upload(scope:ProjectScope,file:File,sha256:String,key:String):AppResult<Artifact>{uploads++;keys+=key;gate?.await();return if(loseUpload)AppResult.Failure(AppFailure("NETWORK_ERROR"))else AppResult.Success(apk)}
        override suspend fun uploadWithProgress(scope:ProjectScope,file:File,sha256:String,key:String,progress:(Long,Long)->Unit):AppResult<Artifact>{progress(file.length(),file.length());return upload(scope,file,sha256,key)}
    }
    private inner class Releases:ReleaseRepository {
        var saves=0;var actions=0;var loseSave=false;var loseSend=false;var saveFailure:AppFailure?=null;var gate:CompletableDeferred<Unit>?=null
        val saveKeys=mutableListOf<String>();val actionKeys=mutableListOf<String>();var row:ReleaseRequest?=null
        override suspend fun list(scope:ProjectScope)=AppResult.Success(listOfNotNull(row))
        override suspend fun detail(scope:ProjectScope,id:String)=AppResult.Success(requireNotNull(row))
        override suspend fun save(scope:ProjectScope,draft:ReleaseDraft,id:String?,revision:Int?,key:String):AppResult<ReleaseRequest>{
            saves++;saveKeys+=key;gate?.await()
            saveFailure?.let { return AppResult.Failure(it) }
            row=ReleaseRequest(id ?: "request","release","p1",draft.artifactId,draft.environmentId,draft.deviceId,actor.id,draft.approverIds,draft.reason,"RELEASE","DRAFT",(revision ?: 0)+1,emptyList(),null,null,null,null,false)
            return if(loseSave)AppResult.Failure(AppFailure("NETWORK_ERROR"))else AppResult.Success(row!!)
        }
        override suspend fun act(scope:ProjectScope,id:String,revision:Int,action:String,reason:String?,key:String):AppResult<ReleaseRequest>{
            actions++;actionKeys+=key
            if(loseSend)return AppResult.Failure(AppFailure("NETWORK_ERROR"))
            row=requireNotNull(row).copy(status=if(action=="withdraw")"WITHDRAWN" else "PENDING_APPROVAL")
            return AppResult.Success(row!!)
        }
        override suspend fun prepareSubmission(scope:ProjectScope,id:String,revision:Int,action:String,key:String)=AppResult.Success("challenge")
        override suspend fun submitSigned(scope:ProjectScope,id:String,revision:Int,action:String,proof:String,key:String,replay:Boolean)=act(scope,id,revision,action,null,key)
    }
    private inner class Fixture(route:String="request_form") {
        val work=CoroutineScope(SupervisorJob()+Dispatchers.Unconfined)
        val auth=Auth(actor);val projects=Projects();val inventory=Inventory();val releases=Releases()
        val source=object:ApkSource{override suspend fun stage(uri:Uri):StagedApk=error("Use staged test stream")}
        var signs=0
        val vm=ReleaseFeatureViewModel(route,null,auth,projects,inventory,releases,source,initialArtifact=apk.id,suppliedScope=work,
            signSubmission={ _,challenge,_ -> signs++; AppResult.Success("""{"confirmation_id":"$challenge"}""") })
        var file:File?=null
        fun ready():RequestConfirmation {
            vm.nextStep();vm.choose("environment",listOf("env"));vm.choose("device",listOf("device"));vm.choose("approvers",listOf("approver"));vm.reason("Release reason");vm.nextStep()
            return requireNotNull(vm.confirmation(true))
        }
        fun stage(){
            val f=File.createTempFile("developer-upload-",".apk").apply { writeBytes(byteArrayOf(1,2,3)) };file=f
            vm.stageUpload { StagedApk(f,"package.apk",3,apk.sha256) }
        }
        fun close(){work.cancel();file?.delete()}
    }
    private fun fixture(route:String="request_form",block:Fixture.()->Unit){val f=Fixture(route);try{f.block()}finally{f.close()}}

    @Test fun movingThroughStepsDoesNotWriteUntilExplicitConfirmation()=fixture {
        ready();vm.previousStep();vm.nextStep();assertEquals(0,releases.saves);assertEquals(0,releases.actions)
    }
    @Test fun saveDraftDoesNotSubmitIt()=fixture {
        ready();vm.save();assertEquals(1,releases.saves);assertEquals(0,releases.actions);assertEquals("request",vm.state.value.savedId)
    }
    @Test fun saveAndSendUsesTheSavedRequestInsteadOfCreatingAnotherDraft()=fixture {
        val expected=ready();vm.save(expected,"1234")
        assertEquals(1,releases.saves);assertEquals(1,releases.actions)
        assertEquals("PENDING_APPROVAL",vm.state.value.detail?.status);assertEquals("request",vm.state.value.savedId)
    }
    @Test fun lostSendKeepsDraftAndRetriesOnlyTheOriginalSendKey()=fixture {
        val expected=ready();releases.loseSend=true;vm.save(expected,"1234")
        assertTrue(vm.state.value.uncertain);assertEquals("DRAFT",vm.state.value.detail?.status)
        vm.save(expected,"1234");assertEquals(1,releases.saves);assertEquals(1,releases.actions)
        releases.loseSend=false;vm.reload()
        assertEquals(1,releases.saves);assertEquals(2,releases.actions);assertEquals(1,releases.actionKeys.distinct().size)
        assertEquals("PENDING_APPROVAL",vm.state.value.detail?.status)
    }
    @Test fun lostSaveUsesTheOriginalKeyAndDoesNotAutoSubmit()=fixture {
        ready();releases.loseSave=true;vm.save()
        assertTrue(vm.state.value.uncertain);assertEquals(0,releases.actions)
        releases.loseSave=false;vm.reload();assertEquals(1,releases.saveKeys.distinct().size);assertEquals(0,releases.actions)
    }
    @Test fun changedPolicyAfterReviewRequiresReviewAgainWithoutSaving()=fixture {
        val expected=ready();inventory.current=catalog.copy(requiredApprovals=mapOf("env" to 2))
        vm.save(expected,"1234");assertEquals(0,releases.saves);assertEquals(RequestFormStep.TARGET,vm.state.value.formStep)
        assertEquals("REQUEST_REVIEW_CHANGED",vm.state.value.error?.code);assertFalse(vm.state.value.conflict)
    }
    @Test fun duplicateTapWhileSaveIsInFlightDoesNotCreateTwoRequests()=fixture {
        val expected=ready();releases.gate=CompletableDeferred();vm.save(expected,"1234");vm.save(expected,"1234")
        assertEquals(1,releases.saves);releases.gate!!.complete(Unit);assertEquals(1,releases.actions)
    }
    @Test fun projectChangeDisposesDraftAndOldConfirmation()=fixture {
        val expected=ready();projects.select("p2");vm.save(expected,"1234")
        assertEquals(0,releases.saves);assertEquals(RequestFields(),vm.state.value.draft);assertEquals(RequestFormStep.ARTIFACT,vm.state.value.formStep)
    }
    @Test fun anOldSessionConfirmationCannotSubmitTheCurrentDraft()=fixture {
        ready();vm.save();val row=requireNotNull(vm.state.value.detail)
        vm.act("submit",expected=row,expectedScope=ProjectScope(0,"p1"))
        assertEquals(0,releases.actions)
    }
    @Test fun sendingWithoutTheCardPinSendsNothing()=fixture {
        ready();vm.save();val row=requireNotNull(vm.state.value.detail)
        vm.act("submit",expected=row);assertEquals(0,releases.actions);assertEquals(0,signs)
        assertEquals("PIN_REQUIRED",vm.state.value.error?.code)
    }
    @Test fun retryAfterLostSendReusesTheCardProofWithoutSigningAgain()=fixture {
        val expected=ready();releases.loseSend=true;vm.save(expected,"1234")
        releases.loseSend=false;vm.reload()
        assertEquals(1,signs);assertEquals(2,releases.actions);assertEquals("PENDING_APPROVAL",vm.state.value.detail?.status)
    }
    @Test fun environmentChangeClearsDeviceAndAssignedApprovers()=fixture {
        ready();vm.previousStep();vm.choose("environment",listOf("other"))
        assertNull(vm.state.value.draft.device);assertTrue(vm.state.value.draft.approvers.isEmpty())
    }
    @Test fun selfApprovalAndDuplicateApproversAreRejectedAtReview() {
        val fields=RequestFields("apk","env","device",listOf(actor.id),"Reason")
        assertEquals("FORM_APPROVERS",RequestFormRules.error(fields,catalog,actor,"p1"))
        assertEquals("FORM_APPROVERS",RequestFormRules.error(fields.copy(approvers=listOf("approver","approver")),catalog.copy(requiredApprovals=mapOf("env" to 2)),actor,"p1"))
    }
    @Test fun existingApkIsReusedWithoutCreatingAnotherArtifact()=fixture("upload") {
        stage();inventory.rows=listOf(apk);vm.upload()
        assertEquals(0,inventory.uploads);assertEquals(apk,vm.state.value.uploaded);assertTrue(vm.state.value.duplicateUpload);assertFalse(file!!.exists())
    }
    @Test fun allBytesSentDoesNotMeanBackendHasAcceptedTheApk()=fixture("upload") {
        stage();inventory.gate=CompletableDeferred();vm.upload()
        assertEquals(ReleaseWritePhase.ANALYZING,vm.state.value.writePhase);assertEquals(100,vm.state.value.transfer?.percent)
        assertNull(vm.state.value.uploaded)
        inventory.gate!!.complete(Unit);assertEquals(apk,vm.state.value.uploaded)
    }
    @Test fun lostUploadRetainsTheFileAndReplaysOnlyItsOriginalKey()=fixture("upload") {
        stage();inventory.loseUpload=true;vm.upload();assertTrue(vm.state.value.uncertain);assertTrue(file!!.exists())
        inventory.loseUpload=false;vm.reload();assertEquals(1,inventory.keys.distinct().size);assertFalse(file!!.exists())
    }
    @Test fun lookupFailureBeforeUploadDoesNotBecomeAnUnknownWrite()=fixture("upload") {
        stage();inventory.lookupFailure=AppFailure("NETWORK_ERROR");vm.upload()
        assertFalse(vm.state.value.uncertain);assertEquals(0,inventory.uploads)
    }
}
