package com.example.smartcard.core.recovery

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.io.*
import java.security.MessageDigest
import java.util.UUID

interface RecoveryStore { fun read():ByteArray?; fun write(bytes:ByteArray) }
data class RecoveryRecord(val id:String,val owner:String,val path:String,val method:String,val key:String?,val fingerprint:String,
    val reference:String?,val projectId:String?,val bridge:Boolean,val at:Long,val attempts:Int=1) {
    val guarded get()=bridge && (path.endsWith("/run")||path=="/decisions/sign"||path=="/change-pin"||path=="/quota/claim"||path=="/enrollments/personalize"||path=="/profile/change")
    val family get()=if(bridge&&path.endsWith("/run"))reference?.split('~')?.getOrNull(1)?.let { "bridge-run:$it" } ?: path else path.substringBefore('?')
}
class RecoveryConflict:Exception()
class RecoveryJournal(private val store:RecoveryStore,private val now:()->Long={System.currentTimeMillis()/1000}) {
    private val initial=runCatching { decode(store.read()) }
    val available get()=initial.isSuccess
    private val mutable=MutableStateFlow(initial.getOrDefault(emptyList()))
    val state=mutable.asStateFlow()
    @Synchronized fun begin(owner:String,path:String,method:String,key:String?,fingerprint:String,reference:String?,projectId:String?,bridge:Boolean):String {
        check(available) { "Recovery store unavailable" }
        val candidate=RecoveryRecord(UUID.randomUUID().toString(),owner,path,method,key,fingerprint,reference,projectId,bridge,now())
        if(!bridge&&path.endsWith("/deployments/prepare")&&reference!=null&&mutable.value.any {
            it.owner==owner&&it.bridge&&it.path.endsWith("/run")&&it.reference?.split('~')?.getOrNull(1)==reference
        })throw RecoveryConflict()
        val same=mutable.value.find { it.owner==owner&&(it.family==candidate.family||it.path==candidate.path) }
        if(same!=null) {
            if(key!=null&&same.key==key&&same.path==path&&same.method==method&&same.fingerprint==fingerprint){
                commit(mutable.value.map { if(it.id==same.id)it.copy(attempts=if(it.attempts==Int.MAX_VALUE)Int.MAX_VALUE else it.attempts+1)else it });return same.id
            }
            throw RecoveryConflict()
        }
        if(mutable.value.size>=128)throw RecoveryConflict()
        commit(mutable.value+candidate)
        return candidate.id
    }
    @Synchronized fun response(id:String,status:Int,code:String?=null) {
        val record=mutable.value.find { it.id==id } ?: return
        val definiteRefusal=if(record.bridge)code in setOf("BRIDGE_PAIRING_REQUIRED","PIN_INVALID","PIN_FORMAT_INVALID") ||
            record.path in setOf("/decisions/sign", "/quota/claim", "/change-pin") && code in setOf("CARD_BLOCKED", "PIN_CHANGE_REQUIRED") ||
            record.path == "/change-pin" && code == "PIN_REUSED"
            else record.attempts==1&&status in 400..499&&status!=408
        if(definiteRefusal || status in 200..299&&!record.bridge)commit(mutable.value.filterNot { it.id==id })
    }
    @Synchronized fun observed(owner:String,reference:String,kind:String,status:String) {
        if(kind=="pin") {
            val actual=status.split(':')
            if(actual.size!=2)return
            commit(mutable.value.filterNot { record ->
                val baseline=record.reference?.split('~').orEmpty()
                record.owner==owner&&record.bridge&&record.path=="/change-pin"&&baseline.size==3&&baseline[0]==reference&&
                    (actual[0].toLongOrNull() ?: 0)>(baseline[1].toLongOrNull() ?: Long.MAX_VALUE)&&
                    (actual[1].toLongOrNull() ?: 0)>(baseline[2].toLongOrNull() ?: Long.MAX_VALUE)
            });return
        }
        val terminal=when(kind){"deployment"->status in setOf("SUCCEEDED","FAILED","CANCELLED");"challenge"->status=="COMPLETED";"grant"->status=="ACCEPTED";else->false}
        if(!terminal)return
        commit(mutable.value.filterNot { it.owner==owner&&it.bridge&&it.reference?.substringBefore('~')==reference&&when(kind){"deployment"->it.path.endsWith("/run");"challenge"->it.path=="/decisions/sign";"grant"->it.path=="/quota/claim";else->false} })
    }
    @Synchronized fun decisionEvidence(owner:String,requestId:String,descriptorHash:String,approvalId:String,status:String,revokedByOwner:Boolean) {
        commit(mutable.value.filterNot { record ->
            val parts=record.reference?.split('~').orEmpty()
            record.owner==owner&&record.bridge&&record.path=="/decisions/sign"&&parts.size==5&&parts[1]==requestId&&
                if(parts[2]=="REVOKE_APPROVAL")parts[3]==approvalId&&status=="REVOKED"&&revokedByOwner else parts[4].equals(descriptorHash,true)
        })
    }
    @Synchronized fun reconciledSpend(owner:String,challengeId:String,type:String,status:String) {
        if(type!="APPROVAL_SPENT"||status!="RECONCILED")return
        commit(mutable.value.filterNot { it.owner==owner&&it.bridge&&it.path=="/decisions/sign"&&it.reference?.substringBefore('~')==challengeId })
    }
    @Synchronized fun reconciledNativeSpend(owner: String, challengeId: String, descriptorHash: String) {
        commit(mutable.value.filterNot {
            val parts = it.reference?.split('~').orEmpty()
            it.owner == owner && it.bridge && it.path == "/decisions/sign" && parts.size == 5 && parts[0] == challengeId &&
                parts[2] in setOf("RELEASE", "ROLLBACK") && parts[4].equals(descriptorHash, true)
        })
    }
    @Synchronized fun acknowledge(owner:String,id:String):Boolean {
        val record=mutable.value.find { it.owner==owner&&it.id==id } ?: return false
        if(record.guarded)return false
        commit(mutable.value.filterNot { it.id==id });return true
    }
    @Synchronized fun confirmedBridge(owner: String, path: String) {
        require(path in setOf("/profile", "/profile/sync", "/profile/photo", "/quota/reconcile", "/receipts/archive", "/control/sync"))
        commit(mutable.value.filterNot { it.owner == owner && it.bridge && it.path == path })
    }
    @Synchronized fun enrolled(owner: String, cardId: String) {
        commit(mutable.value.filterNot { it.owner == owner && it.bridge && it.path == "/enrollments/personalize" && it.reference == cardId })
    }
    @Synchronized fun profileChangeObserved(owner: String, changeId: String, cardId: String, status: String) {
        if(status!="COMPLETED")return
        commit(mutable.value.filterNot { it.owner==owner && it.bridge && it.path=="/profile/change" && it.reference=="$changeId~$cardId" })
    }
    private fun commit(records:List<RecoveryRecord>){if(records==mutable.value)return;store.write(encode(records));mutable.value=records}
    companion object {
        fun owner(server:String,account:String)=hash("$server\n$account")
        fun hash(value:String)=MessageDigest.getInstance("SHA-256").digest(value.toByteArray()).joinToString("") { "%02x".format(it) }
        fun encode(records:List<RecoveryRecord>):ByteArray=ByteArrayOutputStream().also { output -> DataOutputStream(output).use { data ->
            data.writeInt(2);data.writeInt(records.size)
            records.forEach { r -> listOf(r.id,r.owner,r.path,r.method,r.key.orEmpty(),r.fingerprint,r.reference.orEmpty(),r.projectId.orEmpty()).forEach(data::writeUTF);data.writeBoolean(r.bridge);data.writeLong(r.at);data.writeInt(r.attempts) }
        } }.toByteArray()
        fun decode(bytes:ByteArray?):List<RecoveryRecord> {
            if(bytes==null)return emptyList()
            return DataInputStream(ByteArrayInputStream(bytes)).use { data ->
                val version=data.readInt();require(version in 1..2);val count=data.readInt();require(count in 0..128)
                List(count){ val fields=List(8){data.readUTF()};RecoveryRecord(fields[0],fields[1],fields[2],fields[3],fields[4].ifEmpty { null },fields[5],fields[6].ifEmpty { null },fields[7].ifEmpty { null },data.readBoolean(),data.readLong(),if(version==2)data.readInt().also { require(it>=1) }else 1) }
            }
        }
    }
}
