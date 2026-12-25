package com.example.smartcard.ui.account

import android.content.Context
import com.example.smartcard.R
import com.example.smartcard.domain.model.*
import com.example.smartcard.ui.quota.QuotaText
import com.example.smartcard.ui.releases.ReleaseRow

object AccountRows {
    fun cardStatus(c:Context,status:String)=when(status){"ACTIVE"->c.getString(R.string.registry_active);"REVOKED"->c.getString(R.string.registry_revoked);else->status}
    fun time(epoch:Long?)=epoch?.let(QuotaText::time) ?: "—"
    fun rows(c:Context,s:AccountFeatureState,route:String,cardId:String?):List<ReleaseRow> {
        val rows = if (route in setOf("receipts", "archives", "receipt_detail")) s.receipts.map {
            ReleaseRow("receipt:${it.id}", "${it.cardId} · ${it.counter}", receiptBody(c, it))
        } else emptyList()
        return rows.filter { s.query.isBlank()||"${it.title}\n${it.body}".contains(s.query,true) }
    }
    fun receiptBody(c:Context,r:ArchivedReceipt)=c.getString(R.string.account_receipt_metadata,r.id,r.cardId,r.keyVersion,r.counter,r.hash,r.signature,time(r.at))
    fun roleName(c:Context,role:ProjectRole)=c.getString(when(role){ProjectRole.DEVELOPER->R.string.flow_role_developer;ProjectRole.APPROVER->R.string.flow_role_approver;ProjectRole.OPERATOR->R.string.flow_role_operator;ProjectRole.AUDITOR->R.string.flow_role_auditor})
}
