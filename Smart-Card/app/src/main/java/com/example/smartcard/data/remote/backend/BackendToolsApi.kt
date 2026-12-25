package com.example.smartcard.data.remote.backend

import com.example.smartcard.core.network.CanonicalJson
import com.example.smartcard.domain.model.*
import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest

internal fun jsonTree(value:Any?):Any?=when(value){null,JSONObject.NULL->null;is JSONObject->value.keys().asSequence().associateWith { jsonTree(value.get(it)) };is JSONArray->(0 until value.length()).map { jsonTree(value.get(it)) };else->value}
internal fun publicRecord(row:JSONObject,titleKey:String="id"):BackendRecord {
    require(!row.has("token"))
    val fields=row.keys().asSequence().filter { key->row.opt(key) !is JSONObject&&row.opt(key) !is JSONArray }.associateWith { key->if(row.isNull(key))"—" else row.get(key).toString() }
    val id=row.optString("id").ifEmpty { row.optString("transaction_id") }.ifEmpty { row.optString("card_id") }
    return BackendRecord(id,row.optString(titleKey).ifEmpty { id },fields,row.optString("owner_id").ifEmpty { null },row.optString("status").ifEmpty { null },if(row.isNull("version"))null else row.getInt("version"))
}
class BackendToolsApi(val client:BackendClient) {
    suspend fun get(server:String,token:String,path:String)=client.call(server,path,token=token)
    suspend fun rows(server:String,token:String,path:String,titleKey:String="id")=JSONArray(get(server,token,path)).let { rows->(0 until rows.length()).map { publicRecord(rows.getJSONObject(it),titleKey) } }
    suspend fun post(server:String,token:String,path:String,body:JSONObject,key:String?,reference:String?=null)=JSONObject(client.call(server,path,"POST",token,body.toString(),key,recoveryReference=reference))
    fun proof(action:BackendAction,body:String):String {
        require(body.toByteArray().size<=65536)
        val json=JSONObject(body)
        @Suppress("UNCHECKED_CAST") val tree=jsonTree(json) as Map<String,Any?>
        if(!BackendEvidenceRules.valid(action,tree))throw ApiFailure(AppFailure("EVIDENCE_INVALID"))
        return CanonicalJson.encode(tree)
    }
    fun ticket(body:JSONObject,grant:BackendRecord,owner:String):BackendOutcome {
        val ticket=body.getJSONObject("ticket")
        require(ticket.getString("domain")=="releasepass.quota.grant-ticket.v1"&&ticket.getString("grant_id")==grant.id&&
            ticket.getString("card_id")==grant.fields["card_id"]&&ticket.getString("owner_id")==owner&&ticket.getString("amount")==grant.fields["amount"])
        val hash=MessageDigest.getInstance("SHA-256").digest(CanonicalJson.encode(jsonTree(ticket)).toByteArray()).joinToString(""){"%02x".format(it)}
        require(hash.equals(body.getString("ticket_hash"),true))
        return BackendOutcome(body.toString(2),"quota-${grant.id}.json",resourceId=grant.id)
    }
}
