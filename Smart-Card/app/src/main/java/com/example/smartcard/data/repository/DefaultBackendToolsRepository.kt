package com.example.smartcard.data.repository

import com.example.smartcard.BuildConfig
import com.example.smartcard.core.session.SessionStore
import com.example.smartcard.data.local.ApkFiles
import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.ensureActive
import kotlin.coroutines.coroutineContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest

class DefaultBackendToolsRepository(private val api:BackendToolsApi,private val access:AccountAccess,private val projects:ProjectRepository,
    private val releaseApi:ReleaseApi,private val approvalApi:HttpApprovalApi,private val quota:QuotaRepository):BackendToolsRepository {
    private fun guard(scope:AccountScope,project:String?,tool:BackendTool,actor:Account) {
        if(!BackendRules.permitted(tool,actor,project,BuildConfig.DEBUG))throw ApiFailure(AppFailure("FORBIDDEN",403))
        if(tool.project&&(projects.state.value.generation!=scope.generation||projects.state.value.selected?.id!=project))throw ApiFailure(AppFailure("SCOPE_CHANGED"))
    }
    private suspend fun cards(lease:SessionStore.Lease)=OwnCardsApi(api.client).current(lease.serverUrl,lease.token).also { require(it.all { card -> card.ownerId==lease.account.id }) }
    private fun own(card:ManagedCard,actor:Account){if(card.ownerId!=actor.id)throw ApiFailure(AppFailure("FORBIDDEN",403))}
    override suspend fun load(scope:AccountScope,projectId:String?,tool:BackendTool,reference:String?,cursor:String?)=access.execute(scope,tool.admin) { lease->
        guard(scope,projectId,tool,lease.account)
        val s=lease.serverUrl;val t=lease.token;val p=projectId?.let(::apiId)
        val data=when(tool) {
            BackendTool.HEALTH->BackendDirectory(listOf(BackendRecord("health","health",mapOf("status" to JSONObject(api.get(s,t,"/health")).toString()))))
            BackendTool.ARTIFACTS->BackendDirectory(releaseApi.artifacts(s,t,projectId!!).also { require(it.all { row->row.projectId==projectId }) }.map { BackendRecord(it.id,it.packageName,mapOf("version_name" to it.versionName,"version_code" to it.versionCode,"sha256" to it.sha256,"size" to it.size.toString())) })
            BackendTool.CSV->BackendDirectory(listOf(BackendRecord(projectId!!,projectId,emptyMap())))
            BackendTool.PROJECT_LEDGER->{val page=JSONObject(api.get(s,t,"/projects/$p/quota-transactions?limit=50"+(cursor?.let { "&cursor=${apiId(it)}" } ?: "")));val rows=page.getJSONArray("items")
                val items=(0 until rows.length()).map { index->val row=rows.getJSONObject(index);require(row.getString("project_id")==projectId&&!row.has("balance_before")&&!row.has("balance_after"));publicRecord(row,"type") }
                BackendDirectory(items,cursor=if(page.isNull("next_cursor"))null else page.getString("next_cursor"))}
            BackendTool.RUNNERS->BackendDirectory(api.rows(s,t,"/runners","name"))
            BackendTool.KEY_NOTICES,BackendTool.PIN_NOTICES->{
                val ownIds=cards(lease).filter { it.ownerId==lease.account.id }.map { it.id }.toSet()
                BackendDirectory(api.rows(s,t,if (tool == BackendTool.KEY_NOTICES) "/cards/key-notices" else "/cards/pin-notices").filter { it.ownerId==lease.account.id || it.fields["card_id"] in ownIds || it.id in ownIds })
            }
            BackendTool.CARD_KEYS,BackendTool.CARD_ARCHIVES,BackendTool.CARD_PHOTO,BackendTool.REVOCATION_SYNC->{val cards=cards(lease).filter { it.ownerId == lease.account.id };BackendDirectory(cards.map { BackendRecord(it.id,it.id,mapOf("owner_id" to it.ownerId,"key_version" to it.keyVersion.toString()),it.ownerId,it.status,it.version) },cards)}
            BackendTool.PIN_EVENT->{val cards=cards(lease).filter { it.ownerId==lease.account.id };BackendDirectory(cards.map { BackendRecord(it.id,it.id,emptyMap(),it.ownerId,it.status,it.version) },cards)}
            BackendTool.OWN_QUOTA->BackendDirectory(listOf(publicRecord(JSONObject(api.get(s,t,"/me/quota")),"balance")))
            BackendTool.ENROLLMENT->BackendDirectory(api.rows(s,t,"/users","username").filter { it.fields["active"]=="true" })
            BackendTool.QUOTA_CLAIM->{val cards=cards(lease).filter { it.ownerId==lease.account.id };val grants=cards.flatMap { card->
                val result=quota.grants(scope,card.id,false,null,null);val rows=mutableListOf<QuotaGrant>();var page=result.value();rows.addAll(page.items);val seen=mutableSetOf<String>()
                while(page.nextCursor!=null){require(seen.add(page.nextCursor!!));page=quota.grants(scope,card.id,false,null,page.nextCursor).value();rows.addAll(page.items)}
                rows.map { BackendRecord(it.id,it.amount,mapOf("card_id" to it.cardId,"amount" to it.amount,"reason" to it.reason,"operation_id" to it.operationId.orEmpty()),it.ownerId,it.status,it.version) }
            };BackendDirectory(grants,cards)}
            BackendTool.DECISION_COMPLETE,BackendTool.QUOTA_RECONCILE->BackendDirectory(emptyList(),cards(lease).filter { it.ownerId==lease.account.id })
            BackendTool.QUOTA_RESTORE->BackendDirectory(listOf(publicRecord(JSONObject(api.get(s,t,"/quota-reconciliation"))).copy(id="quota-control",title="quota-control")))
            BackendTool.EMERGENCY_REVOKE->{val requests=releaseApi.list(s,t,projectId!!).also { require(it.all { row->row.projectId==projectId }) };BackendDirectory(requests.flatMap { request->
                api.rows(s,t,"/release-requests/${apiId(request.id)}/approvals").onEach { require(it.fields["request_id"]==request.id) }
            })}
            BackendTool.MARK_UNKNOWN->{val history=JSONObject(api.get(s,t,"/projects/$p/history"));val req=history.getJSONArray("requests");val ids=(0 until req.length()).map { req.getJSONObject(it).also { row->require(row.getString("project_id")==projectId) }.getString("id") }.toSet();val jobs=history.getJSONArray("deployments")
                BackendDirectory((0 until jobs.length()).map { publicRecord(jobs.getJSONObject(it)).also { row->require(ids.contains(requireNotNull(row.fields["request_id"]))) } }.filter { it.status in setOf("STARTED","UNKNOWN") })}
            BackendTool.VERIFICATION_TEST->BackendDirectory(releaseApi.list(s,t,projectId!!).onEach { require(it.projectId==projectId) }.map { BackendRecord(it.id,it.releaseId,mapOf("action" to it.action,"revision" to it.revision.toString()),status=it.status) })
        }
        guard(scope,projectId,tool,lease.account);data
    }
    override fun evidence(action:BackendAction,body:String):AppResult<String> = try { AppResult.Success(api.proof(action,body)) }catch(_:Exception){AppResult.Failure(AppFailure("EVIDENCE_INVALID"))}
    override suspend fun execute(scope:AccountScope,projectId:String?,tool:BackendTool,directory:BackendDirectory,request:BackendRequest,key:String)=access.execute(scope,tool.admin,discard={outcome:BackendOutcome->outcome.secret?.fill('\u0000')}) { lease->
        guard(scope,projectId,tool,lease.account)
        require(request.action.tool==tool)
        val record=directory.items.find { it.id==request.resourceId }
        if(!BackendRules.command(request,lease.account,projectId,record))throw ApiFailure(AppFailure("VALIDATION_ERROR"))
        val s=lease.serverUrl;val t=lease.token;val id=request.resourceId?.let(::apiId);val f=request.fields
        var body=if(request.action.proof)JSONObject(api.proof(request.action,request.proofBody!!)) else JSONObject()
        val path=when(request.action) {
            BackendAction.CREATE_RUNNER->{body.put("name",f.getValue("name").trim());"/runners"}
            BackendAction.DISABLE_RUNNER,BackendAction.ROTATE_RUNNER->{body.put("expected_version",record!!.version);"/runners/$id/${if (request.action == BackendAction.DISABLE_RUNNER) "disable" else "rotate-token"}"}
            BackendAction.START_ENROLLMENT->{body.put("user_id",request.resourceId).put("key_validity_days",f.getValue("key_validity_days").toInt()).put("pin_validity_days",f.getValue("pin_validity_days").toInt());"/cards/enrollments"}
            BackendAction.FINISH_ENROLLMENT->"/cards/enrollments/${apiId(f.getValue("enrollment_id"))}/complete"
            BackendAction.CLAIM_TICKET,BackendAction.COMPLETE_GRANT->{val grant=record!!;val card=directory.cards.single { it.id==grant.fields["card_id"] };own(card,lease.account)
                if(request.action==BackendAction.CLAIM_TICKET)body.put("card_id",card.id)
                else require(body.getString("card_id")==card.id&&body.getString("operation_id")==grant.fields["operation_id"])
                "/quota-grants/$id/${if (request.action == BackendAction.CLAIM_TICKET) "claim" else "complete"}"}
            BackendAction.ARCHIVE_RECEIPTS,BackendAction.PIN_EVENT->{val card=directory.cards.single { it.id==request.resourceId };own(card,lease.account);"/cards/$id/${if (request.action == BackendAction.PIN_EVENT) "pin-events" else "receipt-archives"}"}
            BackendAction.REVOCATION_SYNC->{require(body.getInt("expected_version")==record!!.version);"/cards/$id/revocation-sync"}
            BackendAction.COMPLETE_DECISION->{val challenge=f.getValue("challenge_id");val row=JSONObject(api.get(s,t,"/signing-challenges/${apiId(challenge)}"));val checked=checkedChallenge(s,t,row.toString());val release=releaseApi.detail(s,t,row.getString("request_id"))
                require(release.projectId==projectId&&lease.account.id in release.approverIds&&release.requesterId!=lease.account.id)
                require(directory.cards.any { it.id==row.getString("card_id")&&it.ownerId==lease.account.id })
                if(!body.isNull("quota_receipt"))require(body.getJSONObject("quota_receipt").getString("operation_id")==challenge)
                if (checked.nativeDescriptorHex != null) {
                    val receipt = com.example.smartcard.core.network.OracleCardCodec.decisionReceipt(body.getString("receipt_hex"))
                    require(receipt.decision.hex == checked.nativeDescriptorHex && receipt.decision.hash == checked.descriptorHash)
                } else require(body.isNull("receipt_hex"))
                "/signing-challenges/${apiId(challenge)}/complete"}
            BackendAction.RECONCILE_SPEND->{val challenge=f.getValue("challenge_id");require(body.getString("operation_id")==challenge);"/signing-challenges/${apiId(challenge)}/quota-reconcile"}
            BackendAction.CONFIRM_RESTORE->{body.put("expected_version",record!!.version).put("reason",f.getValue("reason").trim());"/quota-reconciliation/confirm"}
            BackendAction.EMERGENCY_REVOKE->{val approval=JSONObject(api.get(s,t,"/approvals/$id"));val release=releaseApi.detail(s,t,approval.getString("request_id"));require(release.projectId==projectId);body.put("reason",f.getValue("reason").trim());"/approvals/$id/emergency-revoke"}
            BackendAction.MARK_UNKNOWN->{val job=JSONObject(api.get(s,t,"/deployments/$id"));val release=releaseApi.detail(s,t,job.getString("request_id"));require(release.projectId==projectId);body.put("reason",f.getValue("reason").trim());"/deployments/$id/mark-unknown"}
        }
        val raw=api.client.call(s,path,"POST",t,body.toString(),if(request.action.keyed)key else null)
        if(request.action==BackendAction.COMPLETE_DECISION) {
            try {
                val challenge=JSONObject(api.get(s,t,"/signing-challenges/${apiId(f.getValue("challenge_id"))}"))
                api.get(s,t,"/release-requests/${apiId(challenge.getString("request_id"))}/approvals")
            } catch(cancelled:kotlinx.coroutines.CancellationException) { throw cancelled } catch(_:Exception) { /* The write already returned success; recovery can read it later. */ }
        }
        val parsed=org.json.JSONTokener(raw).nextValue()
        val result=if(request.action==BackendAction.CREATE_RUNNER||request.action==BackendAction.ROTATE_RUNNER) {
            val json=parsed as JSONObject;val secret=json.getString("token").toCharArray();json.remove("token")
            BackendOutcome(json.toString(2),"runner-${json.getString("id")}.json",secret=secret,resourceId=json.getString("id"))
        } else if(request.action==BackendAction.CLAIM_TICKET)api.ticket(parsed as JSONObject,record!!,lease.account.id)
        else BackendOutcome(if(parsed is JSONObject)parsed.toString(2) else (parsed as JSONArray).toString(2),resourceId=(parsed as? JSONObject)?.optString("id")?.ifEmpty { null })
        try { guard(scope,projectId,tool,lease.account);result } catch(error:Throwable) { result.secret?.fill('\u0000');throw error }
    }
    override suspend fun inspect(scope:AccountScope,projectId:String?,tool:BackendTool,record:BackendRecord,cursor:String?)=access.execute(scope,tool.admin){lease->
        guard(scope,projectId,tool,lease.account)
        val s=lease.serverUrl;val t=lease.token;val id=apiId(record.id)
        val result=when(tool){
            BackendTool.CARD_KEYS->{val card=cards(lease).single { it.id==record.id };require(card.ownerId==lease.account.id)
                val rows=JSONArray(api.get(s,t,"/cards/$id/keys"));for(i in 0 until rows.length())require(rows.getJSONObject(i).getString("card_id")==record.id)
                BackendOutcome(rows.toString(2),"keys-${record.id}.json")}
            BackendTool.CARD_ARCHIVES->{val card=cards(lease).single { it.id==record.id };require(card.ownerId==lease.account.id)
                val offset=cursor?.toIntOrNull() ?: 0;require(offset>=0)
                val page=JSONObject(api.get(s,t,"/cards/$id/receipt-archives?offset=$offset&limit=30"));require(page.getInt("offset")==offset)
                val items=page.getJSONArray("items");for(i in 0 until items.length())require(items.getJSONObject(i).getString("card_id")==record.id)
                val next=offset+items.length();BackendOutcome(page.toString(2),"receipts-${record.id}-$offset.json",nextCursor=if(items.length()>0&&next<page.getInt("total"))next.toString()else null)}
            BackendTool.DECISION_COMPLETE->{val raw=api.get(s,t,"/signing-challenges/$id");val json=JSONObject(raw);val checked=checkedChallenge(s,t,raw);require(json.getString("id")==record.id)
                val release=releaseApi.detail(s,t,json.getString("request_id"));require(release.projectId==projectId&&lease.account.id in release.approverIds&&lease.account.id!=release.requesterId)
                checked.nativeDescriptorHex?.let { json.put("descriptor_hex", it) }
                BackendOutcome(json.toString(2),"challenge-${record.id}.json",resourceId=record.id)}
            else->BackendOutcome(JSONObject(record.fields).toString(2))
        }
        guard(scope,projectId,tool,lease.account);result
    }
    private suspend fun checkedChallenge(server: String, token: String, body: String): DecisionChallenge {
        val native = if (approvalApi.needsNativeDescriptor(body)) api.get(server, token, "/oracle/signing-challenges/${apiId(JSONObject(body).getString("id"))}") else null
        return approvalApi.challenge(body, nativeBody = native)
    }
    override suspend fun artifact(scope:AccountScope,projectId:String,record:BackendRecord,file:File)=access.execute(scope) { lease->
        guard(scope,projectId,BackendTool.ARTIFACTS,lease.account)
        try { val artifact=ArtifactDto(JSONObject(api.get(lease.serverUrl,lease.token,"/artifacts/${apiId(record.id)}"))).toDomain();require(artifact.projectId==projectId&&artifact.id==record.id&&artifact.size in 1..ApkFiles.MAX_BYTES)
            api.client.download(lease.serverUrl,"/artifacts/${apiId(record.id)}/download",lease.token,file,ApkFiles.MAX_BYTES)
            val digest=withContext(Dispatchers.IO){file.inputStream().use { input->val md=MessageDigest.getInstance("SHA-256");val buffer=ByteArray(65536);while(true){coroutineContext.ensureActive();val n=input.read(buffer);if(n<0)break;md.update(buffer,0,n)};md.digest().joinToString(""){"%02x".format(it)} } }
            if(file.length()!=artifact.size||!digest.equals(artifact.sha256,true))throw ApiFailure(AppFailure("APK_HASH_MISMATCH"))
            guard(scope,projectId,BackendTool.ARTIFACTS,lease.account);Unit
        }catch(error:Throwable){file.delete();throw error}
    }
    override suspend fun csv(scope:AccountScope,projectId:String,file:File)=access.execute(scope){lease->guard(scope,projectId,BackendTool.CSV,lease.account)
        try{api.client.download(lease.serverUrl,"/projects/${apiId(projectId)}/history.csv",lease.token,file,ApkFiles.MAX_BYTES);guard(scope,projectId,BackendTool.CSV,lease.account);Unit}catch(error:Throwable){file.delete();throw error}}
    override suspend fun photo(scope:AccountScope,cardId:String)=access.execute(scope){lease->
        val card=cards(lease).single { it.id==cardId };require(card.ownerId==lease.account.id)
        api.client.bytes(lease.serverUrl,"/cards/${apiId(cardId)}/profile/photo",token=lease.token).also { require(it.size in 1..32768) }
    }
    override suspend fun verification(scope:AccountScope,projectId:String,requestId:String,file:File,key:String)=access.execute(scope){lease->
        guard(scope,projectId,BackendTool.VERIFICATION_TEST,lease.account)
        require(releaseApi.detail(lease.serverUrl,lease.token,requestId).projectId==projectId)
        val body=api.client.call(lease.serverUrl,"/release-requests/${apiId(requestId)}/verification-tests","POST",lease.token,key=key,file=file)
        val result=approvalApi.verification(body);BackendOutcome(JSONObject(body).toString(2),"verification-$requestId.json",resourceId=requestId).also { require(result.checkedAt>0) }
    }
}
private fun <T> AppResult<T>.value():T=when(this){is AppResult.Success->value;is AppResult.Failure->throw ApiFailure(error)}
