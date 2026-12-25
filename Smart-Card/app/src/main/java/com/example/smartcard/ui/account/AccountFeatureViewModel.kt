package com.example.smartcard.ui.account

import android.net.Uri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.smartcard.data.local.ProfilePhotos
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import java.util.UUID

data class AccountFeatureState(val scope: AccountScope?=null,val account: Account?=null,val projectId: String?=null,val loading:Boolean=true,val busy:Boolean=false,val ready:Boolean=false,
    val error:AppFailure?=null,val conflict:Boolean=false,val uncertain:Boolean=false,val profile:PersonalProfile?=null,
    val draft:ProfileDraft?=null,val photo:ByteArray?=null,val selectedPhoto:ByteArray?=null,val cards:List<ManagedCard> = emptyList(),val receipts:List<ArchivedReceipt> = emptyList(),
    val nextOffset:Int?=null,val query:String="",val message:String?=null,val projectName:String?=null) {
    val editable get()=scope!=null && ready && !loading && !busy && !conflict && !uncertain
}
class AccountFeatureViewModel(private val route:String,private val cardId:String?,private val personal:PersonalRepository,
    private val auth:AuthRepository,private val projects:ProjectRepository,private val photos:ProfilePhotos,private val bridge:CardBridgeRepository,private val receiptId:String?):ViewModel() {
    private val mutable=MutableStateFlow(AccountFeatureState())
    val state=mutable.asStateFlow()
    private var load:Job?=null
    private var operation:Job?=null
    private var retry:(suspend ()->Unit)?=null
    init { viewModelScope.launch {
        combine(auth.state,projects.state) { a,p -> a.session?.let { session -> Triple(AccountScope(session.generation,session.account.id),session.account,
            p.selected?.takeIf { p.generation==session.generation && session.account.canRead(it.id) }) } }.distinctUntilChanged().collect { current ->
            load?.cancel();operation?.cancel();retry=null
            mutable.value=AccountFeatureState(scope=current?.first,account=current?.second,projectId=current?.third?.id,projectName=current?.third?.name,loading=current!=null)
            if(current!=null)refresh()
        }
    } }
    fun query(value:String){mutable.update { it.copy(query=value) }}
    fun draft(name:String,email:String,department:String,title:String){if(state.value.editable)mutable.update { it.copy(draft=it.draft?.copy(name=name,email=email,department=department,title=title),error=null) }}
    fun refresh(preserveMessage:Boolean=false) {
        val current=state.value;val scope=current.scope ?: return
        if(current.busy)return
        // Reload is read-only. Discard the in-memory retry, while the durable journal still blocks a new duplicate write.
        if(current.uncertain)retry=null
        load?.cancel();mutable.update { it.copy(loading=true,ready=false,uncertain=false,error=null,conflict=false,message=if(preserveMessage)it.message else null) }
        load=viewModelScope.launch { try {
            when(route){
                "profile","photo" -> {
                    val profile=personal.profile(scope).data()
                    val photo=if(route=="photo" && profile.photoHash!=null)personal.photo(scope,profile.photoHash).data() else null
                    update(scope){it.copy(profile=profile,draft=ProfileDraft(profile.name,profile.email.orEmpty(),profile.department.orEmpty(),profile.title.orEmpty(),profile.version),photo=photo,selectedPhoto=null,loading=false,ready=true)}
                }
                "receipts","archives","receipt_detail" -> {
                    val cards=personal.cards(scope).data();var page=personal.receipts(scope,cardId,0).data()
                    if(route=="receipt_detail"&&receiptId!=null) {
                        var pages=0
                        while(page.items.none { it.id==receiptId }&&next(page)!=null) {
                            if(++pages>1000)throw FeatureFailure(AppFailure("INVALID_RESPONSE"))
                            page=personal.receipts(scope,cardId,next(page)!!).data()
                        }
                        val record=page.items.find { it.id==receiptId } ?: throw FeatureFailure(AppFailure("NOT_FOUND",404))
                        update(scope){it.copy(cards=cards,receipts=listOf(record),nextOffset=null,loading=false,ready=true)}
                    } else update(scope){it.copy(cards=cards,receipts=page.items,nextOffset=next(page),loading=false,ready=true)}
                }
                "change_pin" -> { val cards=personal.cards(scope).data();update(scope){it.copy(cards=cards,loading=false,ready=true)} }
                "connection" -> update(scope){it.copy(loading=false,ready=true)}
                else -> throw FeatureFailure(AppFailure("FORBIDDEN",403))
            }
        } catch(cancelled:CancellationException){throw cancelled}
          catch(failure:FeatureFailure){update(scope){it.copy(loading=false,ready=false,error=failure.failure,profile=null,photo=null,cards=emptyList(),receipts=emptyList())}} }
    }
    fun more() {
        val s=state.value;val scope=s.scope ?: return;val offset=s.nextOffset ?: return
        if(s.loading||s.busy)return
        mutable.update { it.copy(busy=true,error=null) }
        load=viewModelScope.launch { when(val result=personal.receipts(scope,cardId,offset)) {
            is AppResult.Success -> update(scope){it.copy(busy=false,receipts=(it.receipts+result.value.items).distinctBy { row->row.id },nextOffset=next(result.value))}
            is AppResult.Failure -> update(scope){it.copy(busy=false,error=result.error)}
        } }
    }
    private fun next(page:ReceiptPage)=if(page.items.isNotEmpty()&&page.offset+page.items.size<page.total)page.offset+page.items.size else null
    fun save() {
        val s=state.value;val scope=s.scope ?: return;val d=s.draft ?: return
        if(!s.editable)return
        if(!AccountFeatureRules.validProfile(d)){mutable.update { it.copy(error=AppFailure("VALIDATION_ERROR")) };return}
        val key=UUID.randomUUID().toString()
        retry={saveProfile(scope,d,key)};operation=viewModelScope.launch { retry?.invoke() }
    }
    private suspend fun saveProfile(scope:AccountScope,d:ProfileDraft,key:String) {
        update(scope){it.copy(busy=true,error=null)}
        when(val result=personal.save(scope,d,key)) {
            is AppResult.Success -> {retry=null;update(scope){it.copy(busy=false,uncertain=false,profile=result.value,draft=d.copy(version=result.value.version),message="saved")}}
            is AppResult.Failure -> failed(scope,result.error,true)
        }
    }
    fun selectPhoto(uri:Uri) {
        val s=state.value;val scope=s.scope ?: return
        if(!s.editable)return
        mutable.update { it.copy(busy=true,error=null) }
        operation=viewModelScope.launch {
            try { val bytes=photos.read(uri);update(scope){it.copy(selectedPhoto=bytes,busy=false)} }
            catch(cancelled:CancellationException){throw cancelled}
            catch(_:Exception){update(scope){it.copy(busy=false,error=AppFailure("PHOTO_INVALID"))}}
        }
    }
    fun uploadPhoto() {
        val s=state.value;val scope=s.scope ?: return;val bytes=s.selectedPhoto ?: return;val version=s.profile?.version ?: return
        if(!s.editable)return
        val key=UUID.randomUUID().toString()
        retry={
            update(scope){it.copy(busy=true,error=null)}
            when(val result=personal.uploadPhoto(scope,bytes,"image/jpeg",version,key)) {
                is AppResult.Success -> {retry=null;update(scope){it.copy(busy=false,uncertain=false,profile=result.value,selectedPhoto=null,message="saved")};refresh(true)}
                is AppResult.Failure -> failed(scope,result.error,true)
            }
        }
        operation=viewModelScope.launch { retry?.invoke() }
    }
    fun changePin(oldPin:String,newPin:String,confirmation:String) {
        val s=state.value;val scope=s.scope ?: return;val project=s.projectId
        if(!s.editable)return
        if(project==null||s.account?.hasRole(project,ProjectRole.APPROVER)!=true){mutable.update { it.copy(error=AppFailure("FORBIDDEN",403)) };return}
        if(newPin!=confirmation||newPin==oldPin||!CardPinPolicy.existing(oldPin)||!CardPinPolicy.new(newPin)){mutable.update { it.copy(error=AppFailure("PIN_NEW_FORMAT_INVALID")) };return}
        val card=s.cards.singleOrNull { it.status=="ACTIVE" } ?: run { mutable.update { it.copy(error=AppFailure("QUOTA_CARD_REQUIRED")) };return }
        mutable.update { it.copy(busy=true,error=null) }
        operation=viewModelScope.launch {
            when(val result=bridge.changePin(ProjectScope(scope.generation,project),card,oldPin,newPin)) {
                is AppResult.Success -> { update(scope){it.copy(busy=false,message="pin_changed")};refresh(true) }
                is AppResult.Failure -> update(scope){it.copy(busy=false,error=result.error,uncertain=result.error.code in setOf("NETWORK_ERROR","PIN_CHANGE_PENDING","INVALID_RESPONSE"))}
            }
        }
    }
    fun retry(){if(!state.value.busy&&retry!=null)operation=viewModelScope.launch { retry?.invoke() }}
    private fun failed(scope:AccountScope,error:AppFailure,idempotent:Boolean) {
        val uncertain=error.code in setOf("NETWORK_ERROR","INVALID_RESPONSE")||(error.status ?: 0)>=500
        if(!uncertain||!idempotent)retry=null
        update(scope){it.copy(busy=false,error=error,uncertain=uncertain,conflict=error.status==409)}
    }
    private fun update(scope:AccountScope,transform:(AccountFeatureState)->AccountFeatureState){mutable.update { if(it.scope==scope)transform(it) else it }}
}
private class FeatureFailure(val failure:AppFailure):Exception()
private fun <T> AppResult<T>.data():T=when(this){is AppResult.Success->value;is AppResult.Failure->throw FeatureFailure(error)}
