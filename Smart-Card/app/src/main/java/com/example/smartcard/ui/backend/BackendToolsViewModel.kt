package com.example.smartcard.ui.backend

import android.net.Uri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.smartcard.data.local.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import java.io.File
import java.util.UUID

class ProvisionSecret(private val now:()->Long={System.currentTimeMillis()}) {
    private var value:CharArray?=null;private var owner:AccountScope?=null;private var expires=0L
    fun put(scope:AccountScope,chars:CharArray){clear();owner=scope;value=chars;expires=now()+120_000}
    fun take(scope:AccountScope):CharArray? {
        if(scope!=owner||now()>=expires){clear();return null}
        return value?.copyOf().also { clear() }
    }
    fun clear(){value?.fill('\u0000');value=null;owner=null;expires=0}
}
data class BackendToolsState(val scope:AccountScope?=null,val account:Account?=null,val projectId:String?=null,val tool:BackendTool?=null,
    val loading:Boolean=true,val busy:Boolean=false,val directory:BackendDirectory=BackendDirectory(),val selected:String?=null,val reference:String="",
    val query:String="",val error:AppFailure?=null,val proofAction:BackendAction?=null,val proofReady:Boolean=false,val document:String?=null,
    val nextCursor:String?=null,val exportReady:Boolean=false,val secretReady:Boolean=false,val exportName:String="result.json",val photo:ByteArray?=null,
    val uncertain:Boolean=false,val retryAvailable:Boolean=false,val saved:Boolean=false,val proofRevision:Int=0) {
    val record get()=directory.items.find { it.id==selected }
    val editable get()=scope!=null&&!loading&&!busy&&!uncertain
}
class BackendToolsViewModel(private val feature:BackendTool?,private val initialReference:String?,private val repository:BackendToolsRepository,
    auth:AuthRepository,private val projects:ProjectRepository,private val transfers:BackendTransfers,private val apks:ApkFiles,private val server:()->String):ViewModel() {
    private val mutable=MutableStateFlow(BackendToolsState(tool=feature))
    val state=mutable.asStateFlow()
    private var work:Job?=null
    private var load:Job?=null
    private var tokenExpiry:Job?=null
    private val pickers=BackendPickerSelections()
    private fun selection(s:BackendToolsState)=s.scope?.let { BackendSelection(it,s.projectId,s.selected) }
    private val token=ProvisionSecret()
    private var provisionRunnerId:String?=null
    private var exportFile:File?=null
    private var exportBytes:ByteArray?=null
    private var proof:String?=null
    private var staged:StagedApk?=null
    private var retry:(suspend ()->Unit)?=null
    var choosingExport=false;private set
    init { viewModelScope.launch {
        combine(auth.state,projects.state){a,p->a.session?.let { Triple(AccountScope(it.generation,it.account.id),it.account,p.selected?.id?.takeIf { _->p.generation==it.generation }) } }.distinctUntilChanged().collect { context->
            load?.cancel();work?.cancel();cleanup()
            mutable.value=BackendToolsState(scope=context?.first,account=context?.second,projectId=context?.third,tool=feature,reference=initialReference.orEmpty(),loading=context!=null)
            if(context!=null)refresh()
        }
    } }
    fun query(value:String){mutable.update { it.copy(query=value) }}
    fun reference(value:String){if(state.value.editable)mutable.update { it.copy(reference=value.trim()) }}
    fun select(id:String){if(state.value.editable){proof=null;clearToken();clearExport();mutable.update { it.copy(selected=id,proofReady=false,proofAction=null,error=null,document=null,photo=null,exportReady=false,nextCursor=if(it.tool==BackendTool.CARD_ARCHIVES)null else it.nextCursor) }}}
    fun refresh() {
        val s=state.value;val scope=s.scope ?: return
        if(s.busy)return
        if(s.tool==null){mutable.update { it.copy(loading=false) };return}
        load?.cancel();retry=null;mutable.update { it.copy(loading=true,error=null,uncertain=false) }
        load=viewModelScope.launch { when(val result=repository.load(scope,s.projectId,s.tool,s.reference)) {
            is AppResult.Success->update(scope){it.copy(loading=false,directory=result.value,selected=it.selected?.takeIf { id->result.value.items.any { row->row.id==id } } ?: result.value.items.find { row->row.id==initialReference }?.id ?: result.value.items.firstOrNull()?.id,nextCursor=result.value.cursor)}
            is AppResult.Failure->update(scope){it.copy(loading=false,error=result.error,directory=BackendDirectory())}
        } }
    }
    fun more() {
        val s=state.value;val scope=s.scope ?: return;val cursor=s.nextCursor ?: return;val tool=s.tool ?: return
        if(s.loading||s.busy)return
        mutable.update { it.copy(busy=true,error=null) }
        work=viewModelScope.launch {
            if(tool==BackendTool.CARD_ARCHIVES){inspect(cursor);return@launch}
            when(val result=repository.load(scope,s.projectId,tool,s.reference,cursor)) {
                is AppResult.Success->if(result.value.cursor==cursor)update(scope){it.copy(busy=false,error=AppFailure("INVALID_RESPONSE"))}else update(scope){it.copy(busy=false,directory=it.directory.copy(items=(it.directory.items+result.value.items).distinctBy { row->row.id }),nextCursor=result.value.cursor)}
                is AppResult.Failure->update(scope){it.copy(busy=false,error=result.error)}
            }
        }
    }
    fun chooseProof(action:BackendAction):Boolean {
        val s=state.value;val selection=selection(s) ?: return false
        if(!s.editable||action.tool!=s.tool)return false
        pickers.begin(action.name,selection);return true
    }
    fun chooseVerification():Boolean {
        val s=state.value;val selection=selection(s) ?: return false
        if(!s.editable||s.tool!=BackendTool.VERIFICATION_TEST||s.record==null)return false
        pickers.begin("apk",selection);return true
    }
    fun importProof(action:BackendAction,uri:Uri) {
        val s=state.value;val scope=s.scope ?: return
        if(!s.editable||action.tool!=s.tool||!pickers.consume(action.name,selection(s) ?: return))return
        proof=null;mutable.update { it.copy(proofReady=false,proofAction=null) }
        mutable.update { it.copy(busy=true,error=null) }
        work=viewModelScope.launch { try {
            val body=transfers.proof(uri)
            when(val result=repository.evidence(action,body)) {
                is AppResult.Success->{proof=result.value;update(scope){it.copy(busy=false,proofReady=true,proofAction=action,proofRevision=it.proofRevision+1)}}
                is AppResult.Failure->update(scope){it.copy(busy=false,error=result.error,proofReady=false)}
            }
        }catch(cancelled:CancellationException){throw cancelled}catch(_:Exception){update(scope){it.copy(busy=false,error=AppFailure("EVIDENCE_INVALID"))}} }
    }
    fun submit(expected:BackendToolsState,action:BackendAction,fields:Map<String,String>,acknowledged:Boolean=false) {
        val s=state.value;val scope=s.scope ?: return;val tool=s.tool ?: return
        if(!s.editable||s.scope!=expected.scope||s.projectId!=expected.projectId||s.selected!=expected.selected||s.directory!=expected.directory||s.proofAction!=expected.proofAction||s.proofRevision!=expected.proofRevision)return
        val request=BackendRequest(action,s.selected,fields,if(action.proof)proof else null,acknowledged)
        if(action.proof&&s.proofAction!=action){mutable.update { it.copy(error=AppFailure("EVIDENCE_INVALID")) };return}
        if(!BackendRules.command(request,s.account!!,s.projectId,s.record)){mutable.update { it.copy(error=AppFailure("VALIDATION_ERROR")) };return}
        val key=UUID.randomUUID().toString()
        val operation:suspend ()->Unit={
            update(scope){it.copy(busy=true,error=null,saved=false)}
            when(val result=repository.execute(scope,s.projectId,tool,s.directory,request,key)) {
                is AppResult.Success->{retry=null;result(scope,result.value,refreshing=true);proof=null
                    val directory=repository.load(scope,s.projectId,tool,s.reference)
                    if(directory is AppResult.Success)update(scope){it.copy(busy=false,directory=directory.value,selected=result.value.resourceId?.takeIf { id->directory.value.items.any { row->row.id==id } } ?: s.selected,nextCursor=directory.value.cursor)}
                    else update(scope){it.copy(busy=false,error=(directory as? AppResult.Failure)?.error)}
                }
                is AppResult.Failure->failure(scope,result.error)
            }
        }
        retry=if(action.keyed)operation else null
        work=viewModelScope.launch { operation() }
    }
    fun retry(){if(!state.value.busy&&retry!=null)work=viewModelScope.launch { retry?.invoke() }}
    fun inspect(cursor:String?=null) {
        val s=state.value;val scope=s.scope ?: return;val tool=s.tool ?: return
        val record=s.record ?: s.reference.takeIf { it.isNotBlank() }?.let { BackendRecord(it,it,emptyMap()) } ?: return
        mutable.update { it.copy(busy=true,error=null) }
        load=viewModelScope.launch { when(val response=repository.inspect(scope,s.projectId,tool,record,cursor)) {
            is AppResult.Success->result(scope,response.value)
            is AppResult.Failure->failure(scope,response.error)
        } }
    }
    fun download() {
        val s=state.value;val scope=s.scope ?: return;val tool=s.tool ?: return;val project=s.projectId ?: return
        if(!s.editable||tool !in setOf(BackendTool.ARTIFACTS,BackendTool.CSV))return
        val file=transfers.temporary(if (tool == BackendTool.CSV) ".csv" else ".apk")
        mutable.update { it.copy(busy=true,error=null) }
        work=viewModelScope.launch {
            val response=if(tool==BackendTool.CSV)repository.csv(scope,project,file)else s.record?.let { repository.artifact(scope,project,it,file) } ?: AppResult.Failure(AppFailure("NOT_FOUND",404))
            when(response){is AppResult.Success->{clearToken();clearExport();exportFile=file;update(scope){it.copy(busy=false,exportReady=true,exportName=if (tool == BackendTool.CSV) "releasepass-history.csv" else "releasepass-${s.record!!.id}.apk",document=null)}}
                is AppResult.Failure->{file.delete();failure(scope,response.error)}}
        }
    }
    fun photo() {
        val s=state.value;val scope=s.scope ?: return;val card=s.record?.id ?: return
        if(!s.editable)return
        mutable.update { it.copy(busy=true,error=null) }
        work=viewModelScope.launch { when(val result=repository.photo(scope,card)) {
            is AppResult.Success->update(scope){it.copy(busy=false,photo=result.value)}
            is AppResult.Failure->failure(scope,result.error)
        } }
    }
    fun verification(uri:Uri) {
        val s=state.value;val scope=s.scope ?: return;val project=s.projectId ?: return;val record=s.record ?: return
        if(!s.editable||s.tool!=BackendTool.VERIFICATION_TEST||!pickers.consume("apk",selection(s) ?: return))return
        mutable.update { it.copy(busy=true,error=null) }
        work=viewModelScope.launch {
            try { staged?.file?.delete();staged=apks.stage(uri)
                val key=UUID.randomUUID().toString()
                when(val result=repository.verification(scope,project,record.id,staged!!.file,key)) {
                    is AppResult.Success->result(scope,result.value)
                    is AppResult.Failure->failure(scope,result.error)
                }
            }catch(cancelled:CancellationException){throw cancelled}catch(_:Exception){failure(scope,AppFailure("FILE_UNREADABLE"))}
            finally{staged?.file?.delete();staged=null}
        }
    }
    private fun result(scope:AccountScope,outcome:BackendOutcome,refreshing:Boolean=false) {
        if(state.value.scope!=scope){outcome.secret?.fill('\u0000');return}
        clearToken();clearExport();provisionRunnerId=outcome.resourceId;exportBytes=outcome.bytes ?: outcome.document.toByteArray()
        outcome.secret?.let { token.put(scope,it);tokenExpiry?.cancel();tokenExpiry=viewModelScope.launch { delay(120_000);clearToken() } }
        update(scope){it.copy(busy=refreshing,uncertain=false,retryAvailable=false,proofReady=false,proofAction=null,document=outcome.document,exportReady=true,secretReady=outcome.secret!=null,
            exportName=outcome.name,reference=if(it.tool==BackendTool.ENROLLMENT)outcome.resourceId ?: it.reference else it.reference,nextCursor=outcome.nextCursor,saved=true)}
    }
    fun choosingExport():Boolean {
        val s=state.value;val selection=selection(s) ?: return false
        if(!s.exportReady||s.busy)return false
        pickers.begin("export",selection);choosingExport=true;return true
    }
    fun export(uri:Uri?) {
        choosingExport=false
        val s=state.value;val scope=s.scope ?: return
        if(!pickers.consume("export",selection(s) ?: return))return
        if(uri==null){if(s.secretReady)clearToken();return}
        mutable.update { it.copy(busy=true,error=null) }
        work=viewModelScope.launch {
            var bytes:ByteArray?=null
            try {
                bytes=if(s.secretReady){val chars=token.take(scope) ?: error("Expired credential")
                    try { transfers.provisioning(requireNotNull(provisionRunnerId),server(),chars) }finally{chars.fill('\u0000')}
                }else exportBytes
                transfers.write(uri,bytes,exportFile){state.value.scope==scope}
                update(scope){it.copy(busy=false,exportReady=false,secretReady=false,saved=true)};clearExport()
            }catch(cancelled:CancellationException){throw cancelled}catch(_:Exception){failure(scope,AppFailure("FILE_UNREADABLE"))}
            finally { if(s.secretReady){bytes?.fill(0);clearToken()} }
        }
    }
    fun background(){if(!choosingExport)clearToken()}
    private fun clearToken(){token.clear();provisionRunnerId=null;mutable.update { it.copy(secretReady=false,exportReady=if(it.secretReady)false else it.exportReady) }}
    private fun failure(scope:AccountScope,error:AppFailure){update(scope){it.copy(busy=false,error=error,retryAvailable=retry!=null,uncertain=error.code in setOf("NETWORK_ERROR","INVALID_RESPONSE")||(error.status ?: 0)>=500)}}
    private fun update(scope:AccountScope,transform:(BackendToolsState)->BackendToolsState){mutable.update { if(it.scope==scope)transform(it)else it }}
    private fun clearExport(){exportFile?.delete();exportFile=null;exportBytes?.fill(0);exportBytes=null}
    private fun cleanup(){pickers.clear();retry=null;proof=null;provisionRunnerId=null;tokenExpiry?.cancel();token.clear();staged?.file?.delete();staged=null;clearExport();choosingExport=false}
    override fun onCleared(){cleanup()}
}
