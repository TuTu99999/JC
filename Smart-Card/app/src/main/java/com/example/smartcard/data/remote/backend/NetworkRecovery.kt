package com.example.smartcard.data.remote.backend

import com.example.smartcard.core.recovery.*
import com.example.smartcard.core.session.SessionStore
import com.example.smartcard.domain.model.AppFailure
import com.example.smartcard.domain.repository.ProjectRepository
import org.json.JSONObject

class NetworkRecovery(private val journal:RecoveryJournal,private val lease:()->SessionStore.Lease?,private val projects:ProjectRepository,private val spendReconciled:(Long,String)->Unit={_,_->}) {
    fun owner():String?=lease()?.let { RecoveryJournal.owner(it.serverUrl,it.account.id) }
    fun confirmedBridge(path: String, token: String) {
        val session = lease()?.takeIf { it.token == token } ?: return
        journal.confirmedBridge(RecoveryJournal.owner(session.serverUrl, session.account.id), path)
    }
    fun reconciledNativeSpend(token: String, challengeId: String, descriptorHash: String) {
        val session = lease()?.takeIf { it.token == token } ?: return
        journal.reconciledNativeSpend(RecoveryJournal.owner(session.serverUrl, session.account.id), challengeId, descriptorHash)
        spendReconciled(session.generation, challengeId)
    }
    fun begin(server:String,path:String,method:String,token:String?,body:String?,key:String?,binaryHash:String?,bridge:Boolean,explicitReference:String?=null):String? {
        val session=lease()?.takeIf { it.token==token } ?: return null
        if(method=="GET"||path.startsWith("/auth/")||bridge&&path !in setOf("/decisions/sign","/change-pin","/profile","/profile/sync","/profile/photo","/profile/change","/quota/claim","/quota/reconcile","/receipts/archive","/enrollments/personalize","/control/sync")&&!path.endsWith("/run"))return null
        if(!bridge&&server!=session.serverUrl)return null
        val json=body?.let { runCatching { JSONObject(it) }.getOrNull() }
        val public=JSONObject()
        json?.keys()?.forEach { field -> if(field !in setOf("password","pin","old_pin","new_pin","token"))public.put(field,json.get(field)) }
        val reference=explicitReference ?: listOf("challenge_id","grant_id","operation_id","target_deployment_id","approval_group_id","approval_id","request_id","card_id").firstNotNullOfOrNull { field -> json?.optString(field)?.takeIf { it.isNotEmpty() } }
            ?: path.substringBefore('?').split('/').let { parts -> if(parts.size>=3 && parts[1] in setOf("deployments","cards","release-requests","users","runners","signing-challenges","quota-grants"))parts[2] else null }
        val project=json?.optString("project_id")?.takeIf { it.isNotEmpty() } ?: path.split('/').takeIf { it.size>=3&&it[1]=="projects" }?.get(2)
            ?: projects.state.value.selected?.id?.takeIf { projects.state.value.generation==session.generation }
        return try { journal.begin(RecoveryJournal.owner(session.serverUrl,session.account.id),path,method,key,RecoveryJournal.hash(public.toString()+binaryHash.orEmpty()),reference,project,bridge) }
        catch(_:RecoveryConflict){throw ApiFailure(AppFailure("RECOVERY_REQUIRED"))}
        catch(_:Exception){throw ApiFailure(AppFailure("RECOVERY_STORAGE_UNAVAILABLE"))}
    }
    fun response(id:String?,status:Int,code:String?){if(id!=null)try{journal.response(id,status,code)}catch(_:Exception){throw ApiFailure(AppFailure("RECOVERY_STORAGE_UNAVAILABLE"))}}
    fun observe(server:String,path:String,token:String?,body:String) {
        val session=lease()?.takeIf { it.serverUrl==server&&it.token==token } ?: return
        val owner=RecoveryJournal.owner(session.serverUrl,session.account.id)
        if (path.matches(Regex("/oracle/cards/[^/]+/quota-grants"))) {
            val rows = org.json.JSONArray(body)
            for (index in 0 until rows.length()) {
                val row = rows.getJSONObject(index)
                if (row.getString("card_id") == path.split('/')[3] && row.getString("owner_id") == session.account.id && row.getString("status") == "ACCEPTED")
                    journal.observed(owner, row.getString("id"), "grant", "ACCEPTED")
            }
            return
        }
        if(path.matches(Regex("/release-requests/[^/]+/approvals"))) {
            try {
                val rows=org.json.JSONArray(body)
                for(i in 0 until rows.length()) {
                    val row=rows.getJSONObject(i)
                    if(row.getString("request_id")!=path.split('/')[2])continue
                    journal.decisionEvidence(owner,row.getString("request_id"),row.getString("descriptor_hash"),row.getString("id"),row.getString("status"),row.optString("revoked_by")==session.account.id)
                }
            }catch(_:Exception){}
            return
        }
        val json=runCatching { JSONObject(body) }.getOrNull() ?: return
        try {
            if(path.matches(Regex("/profile-changes/[^/]+")) && json.getString("id")==path.split('/')[2] &&
                json.getJSONObject("descriptor").getString("owner_user_id")==session.account.id)
                journal.profileChangeObserved(owner,json.getString("id"),json.getString("card_id"),json.getString("status"))
            if (path.matches(Regex("/cards/[^/]+")) && json.getString("id") == path.split('/')[2] && json.optString("status") == "ACTIVE") journal.enrolled(owner, json.getString("id"))
            when {
                (path.matches(Regex("/cards/[^/]+"))||path.matches(Regex("/cards/[^/]+/pin-events"))&&json.optString("owner_id")==session.account.id) && json.has("pin_changed_at") -> journal.observed(owner,json.getString("id"),"pin","${json.getInt("version")}:${json.getLong("pin_changed_at")}")
                path.matches(Regex("/deployments/[^/]+")) -> journal.observed(owner,json.getString("id"),"deployment",json.getString("status"))
                path.matches(Regex("/signing-challenges/[^/]+/quota-reconcile")) && json.optString("owner_id")==session.account.id && json.optString("operation_id")==path.split('/')[2] -> {
                    journal.reconciledSpend(owner,json.getString("operation_id"),json.getString("type"),json.getString("status"))
                    if(json.getString("type")=="APPROVAL_SPENT"&&json.getString("status")=="RECONCILED")spendReconciled(session.generation,json.getString("operation_id"))
                }
                path.matches(Regex("/quota-grants/[^/]+/complete"))&&json.optString("owner_id")==session.account.id&&json.optString("grant_id")==path.split('/')[2]&&json.optString("type")=="GRANT_RECEIVED"&&json.optString("status")=="RECONCILED" -> journal.observed(owner,json.getString("grant_id"),"grant","ACCEPTED")
                path.startsWith("/signing-challenges/") && !json.isNull("completed_at") -> journal.observed(owner,json.getString("id"),"challenge","COMPLETED")
            }
        } catch(_:Exception){ /* A read remains available; an unresolved journal is kept if it cannot be updated. */ }
    }
}
