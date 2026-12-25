package com.example.smartcard.ui.quota

import android.content.Context
import com.example.smartcard.R
import com.example.smartcard.domain.model.*
import com.example.smartcard.ui.releases.ReleaseRow
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

object QuotaText {
    fun time(epoch: Long) = SimpleDateFormat("dd/MM/yyyy HH:mm", Locale.forLanguageTag("vi-VN")).apply { timeZone = java.util.TimeZone.getTimeZone("Asia/Ho_Chi_Minh") }.format(Date(epoch * 1000))
    fun status(context: Context, value: String?): String = when (value) {
        null, "all" -> context.getString(R.string.quota_live_all)
        else -> statusResource(value)?.let(context::getString) ?: value
    }
    private fun statusResource(value: String): Int? = when (value) {
        "PENDING_ACCEPTANCE" -> R.string.quota_live_pending_acceptance
        "CLAIMING" -> R.string.quota_live_claiming
        "PENDING_RECONCILIATION" -> R.string.quota_live_reconciliation
        "ACCEPTED" -> R.string.quota_live_accepted
        "EXPIRED" -> R.string.quota_live_expired
        "CANCELLED" -> R.string.quota_live_cancelled
        "RECONCILED" -> R.string.quota_live_reconciled
        else -> null
    }
    fun type(context: Context, value: String?): String = when (value) {
        null, "all" -> context.getString(R.string.quota_live_all)
        else -> typeResource(value)?.let(context::getString) ?: value
    }
    private fun typeResource(value: String): Int? = when (value) {
        "GRANT_RECEIVED" -> R.string.quota_live_grant_received
        "APPROVAL_SPENT" -> R.string.quota_live_approval_spent
        else -> null
    }
    fun name(state: QuotaState, id: String) = state.directory.usernames[id] ?: if (state.account?.id == id) state.account.username else id
    fun choices(context: Context, state: QuotaState, kind: String, route: String): List<ReleaseRow> = when (kind) {
        "card" -> (if (route == "quota_history") listOf(ReleaseRow("all", context.getString(R.string.quota_live_all_cards), "")) else emptyList()) +
            state.directory.cards.map {
                ReleaseRow(it.id, name(state, it.ownerId), "${it.id}\n${it.status}")
            }
        "grant" -> listOf("all", "PENDING_ACCEPTANCE", "CLAIMING", "PENDING_RECONCILIATION", "ACCEPTED", "EXPIRED", "CANCELLED").map { ReleaseRow(it, status(context, it), "") }
        "type" -> listOf("all", "GRANT_RECEIVED", "APPROVAL_SPENT").map { ReleaseRow(it, type(context, it), "") }
        else -> listOf("all", "RECONCILED", "PENDING_RECONCILIATION").map { ReleaseRow(it, status(context, it), "") }
    }
}
