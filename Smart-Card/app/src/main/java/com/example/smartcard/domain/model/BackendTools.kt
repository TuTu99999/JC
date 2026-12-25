package com.example.smartcard.domain.model

/** Only user-facing backend capabilities. Runner commit/report remain a runner responsibility. */
enum class BackendTool(val admin:Boolean=false,val project:Boolean=false,val lab:Boolean=false) {
    HEALTH, ARTIFACTS(project=true), CSV(project=true), PROJECT_LEDGER(project=true), RUNNERS(admin=true),
    KEY_NOTICES, PIN_NOTICES, CARD_KEYS, CARD_ARCHIVES, CARD_PHOTO, OWN_QUOTA,
    ENROLLMENT(admin=true), QUOTA_CLAIM, PIN_EVENT, REVOCATION_SYNC(admin=true), DECISION_COMPLETE(project=true),
    QUOTA_RECONCILE, QUOTA_RESTORE(admin=true), EMERGENCY_REVOKE(admin=true,project=true), MARK_UNKNOWN(admin=true,project=true),
    VERIFICATION_TEST(project=true,lab=true)
}
enum class BackendAction(val tool:BackendTool,val proof:Boolean=false,val keyed:Boolean=true) {
    CREATE_RUNNER(BackendTool.RUNNERS), DISABLE_RUNNER(BackendTool.RUNNERS), ROTATE_RUNNER(BackendTool.RUNNERS),
    START_ENROLLMENT(BackendTool.ENROLLMENT,keyed=false), FINISH_ENROLLMENT(BackendTool.ENROLLMENT,proof=true,keyed=false),
    CLAIM_TICKET(BackendTool.QUOTA_CLAIM), COMPLETE_GRANT(BackendTool.QUOTA_CLAIM,proof=true),
    ARCHIVE_RECEIPTS(BackendTool.CARD_ARCHIVES,proof=true), PIN_EVENT(BackendTool.PIN_EVENT,proof=true),
    REVOCATION_SYNC(BackendTool.REVOCATION_SYNC,proof=true), COMPLETE_DECISION(BackendTool.DECISION_COMPLETE,proof=true),
    RECONCILE_SPEND(BackendTool.QUOTA_RECONCILE,proof=true), CONFIRM_RESTORE(BackendTool.QUOTA_RESTORE),
    EMERGENCY_REVOKE(BackendTool.EMERGENCY_REVOKE,keyed=false), MARK_UNKNOWN(BackendTool.MARK_UNKNOWN,keyed=false)
}
data class BackendRecord(val id:String,val title:String,val fields:Map<String,String>,val ownerId:String?=null,val status:String?=null,val version:Int?=null)
data class BackendDirectory(val items:List<BackendRecord> = emptyList(),val cards:List<ManagedCard> = emptyList(),val cursor:String?=null)
data class BackendRequest(val action:BackendAction,val resourceId:String?,val fields:Map<String,String>,val proofBody:String?=null,val acknowledged:Boolean=false)
data class BackendOutcome(val document:String,val name:String="result.json",val bytes:ByteArray?=null,val secret:CharArray?=null,val resourceId:String?=null,val nextCursor:String?=null)
object BackendRules {
    fun permitted(tool: BackendTool, actor: Account, projectId: String?, debug: Boolean = true): Boolean {
        if (!MobileAccess.canUse(actor) || tool.admin || tool.lab && !debug) return false
        if (tool.project && (projectId == null || !MobileAccess.canRead(actor, projectId))) return false
        val cardTools = setOf(BackendTool.KEY_NOTICES, BackendTool.PIN_NOTICES, BackendTool.CARD_KEYS, BackendTool.CARD_ARCHIVES,
            BackendTool.CARD_PHOTO, BackendTool.OWN_QUOTA, BackendTool.QUOTA_CLAIM, BackendTool.PIN_EVENT, BackendTool.DECISION_COMPLETE, BackendTool.QUOTA_RECONCILE, BackendTool.PROJECT_LEDGER)
        if (tool in cardTools && (projectId == null || !actor.hasRole(projectId, ProjectRole.APPROVER))) return false
        return true
    }
    fun reason(fields:Map<String,String>)=fields["reason"]?.trim()?.length in 1..4096
    fun command(request:BackendRequest,actor:Account,projectId:String?,record:BackendRecord?):Boolean {
        if(!permitted(request.action.tool,actor,projectId))return false
        if(request.action.proof&&request.proofBody.isNullOrBlank())return false
        return when(request.action) {
            BackendAction.CREATE_RUNNER->request.fields["name"]?.trim()?.length in 1..128
            BackendAction.DISABLE_RUNNER,BackendAction.ROTATE_RUNNER->record!=null&&record.version!=null&&record.fields["active"]=="true"
            BackendAction.START_ENROLLMENT->record!=null&&request.fields["key_validity_days"]?.toIntOrNull() in 1..365&&request.fields["pin_validity_days"]?.toIntOrNull() in 1..365
            BackendAction.FINISH_ENROLLMENT->!request.fields["enrollment_id"].isNullOrBlank()
            BackendAction.CLAIM_TICKET->record!=null&&record.ownerId==actor.id&&record.status in setOf("PENDING_ACCEPTANCE","CLAIMING","PENDING_RECONCILIATION")
            BackendAction.COMPLETE_GRANT->record!=null&&record.ownerId==actor.id&&record.status in setOf("CLAIMING","PENDING_RECONCILIATION")&& !record.fields["operation_id"].isNullOrBlank()
            BackendAction.ARCHIVE_RECEIPTS,BackendAction.PIN_EVENT->record?.ownerId==actor.id
            BackendAction.REVOCATION_SYNC->record?.status=="REVOKED"
            BackendAction.COMPLETE_DECISION,BackendAction.RECONCILE_SPEND->!request.fields["challenge_id"].isNullOrBlank()
            BackendAction.CONFIRM_RESTORE->record?.fields?.get("reconciliation_required")=="true"&&record.version!=null&&request.acknowledged&&reason(request.fields)
            BackendAction.EMERGENCY_REVOKE->record!=null&&record.status in setOf("ISSUED","INVALIDATED")&&reason(request.fields)
            BackendAction.MARK_UNKNOWN->record?.status in setOf("STARTED","UNKNOWN")&&reason(request.fields)
        }
    }
}

/** Shape checks only; the server verifies ECC signatures and binding to the live operation. */
object BackendEvidenceRules {
    private val forbidden=setOf("pin","old_pin","new_pin","password","token","private_key","private_key_hex","privatekey","access_token","pairing")
    private fun safe(value:Any?):Boolean=when(value){is Map<*,*>->value.all { (k,v)->k is String&&k.lowercase() !in forbidden&&safe(v) };is List<*>->value.all(::safe);else->true}
    private fun signature(value:Any?)=value is String&&value.matches(Regex("(?:[a-fA-F0-9]{2}){8,80}"))
    private fun digest(value:Any?)=value is String&&value.matches(Regex("[a-fA-F0-9]{64}"))
    private fun positive(value:Any?)=value is Number&&value !is Double&&value !is Float&&value.toLong() in 1..Int.MAX_VALUE.toLong()
    private fun counter(value:Any?)=value is String&&QuotaAmounts.valid(value)
    private fun fields(v:Map<String,Any?>,required:Set<String>,optional:Set<String> = emptySet())=v.keys.containsAll(required)&&v.keys.all { it in required||it in optional }
    private fun signed(v:Map<String,Any?>)=positive(v["key_version"])&&counter(v["sign_counter"])&&signature(v["signature_hex"])
    private fun balance(v:Map<String,Any?>)=signed(v)&&!((v["operation_id"] as? String).isNullOrBlank())&&counter(v["balance_before"])&&counter(v["balance_after"])
    private val signed=setOf("key_version","sign_counter","signature_hex")
    private val balance=signed+setOf("operation_id","balance_before","balance_after")
    fun valid(action:BackendAction,v:Map<String,Any?>):Boolean {
        if(!safe(v))return false
        return when(action) {
            BackendAction.FINISH_ENROLLMENT->fields(v,setOf("public_key_hex","proof_signature_hex"))&&
                (v["public_key_hex"] as? String)?.matches(Regex("04[a-fA-F0-9]{128}"))==true&&signature(v["proof_signature_hex"])
            BackendAction.ARCHIVE_RECEIPTS->fields(v,setOf("receipts"))&&(v["receipts"] as? List<*>)?.let { rows->rows.size in 1..32&&rows.all { row->
                @Suppress("UNCHECKED_CAST") val proof=row as? Map<String,Any?> ?: return@all false
                fields(proof,signed+"descriptor_hash")&&signed(proof)&&digest(proof["descriptor_hash"])
            } }==true
            BackendAction.PIN_EVENT->fields(v,signed)&&signed(v)
            BackendAction.REVOCATION_SYNC->fields(v,setOf("expected_version","key_version","signature_hex"))&&positive(v["expected_version"])&&positive(v["key_version"])&&signature(v["signature_hex"])
            BackendAction.COMPLETE_GRANT->fields(v,balance+"card_id")&&balance(v)&&!((v["card_id"] as? String).isNullOrBlank())
            BackendAction.RECONCILE_SPEND->fields(v,balance)&&balance(v)
            BackendAction.COMPLETE_DECISION->fields(v,setOf("sign_counter","signature_hex"),setOf("quota_receipt","receipt_hex"))&&counter(v["sign_counter"])&&signature(v["signature_hex"])&&
                (v["receipt_hex"]==null || run {
                    val raw = v["receipt_hex"] as? String ?: return@run false
                    val receipt = runCatching { com.example.smartcard.core.network.OracleCardCodec.decisionReceipt(raw) }.getOrNull()
                    v["quota_receipt"]==null && receipt!=null && receipt.counter==v["sign_counter"] && receipt.signature.equals(v["signature_hex"] as String, true)
                })&&
                (v["quota_receipt"]==null||run { @Suppress("UNCHECKED_CAST") val receipt=v["quota_receipt"] as? Map<String,Any?>;receipt!=null&&fields(receipt,balance)&&balance(receipt)&&receipt["sign_counter"]==v["sign_counter"] })
            else->false
        }
    }
}
