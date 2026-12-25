package com.example.smartcard.ui.quota

import android.app.DatePickerDialog
import android.app.TimePickerDialog
import android.content.ClipData
import android.content.ClipboardManager
import android.os.Bundle
import android.view.View
import android.widget.TextView
import androidx.core.view.isVisible
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.lifecycle.*
import androidx.recyclerview.widget.RecyclerView
import com.example.smartcard.*
import com.example.smartcard.core.session.QuotaMutation
import com.example.smartcard.domain.model.*
import com.example.smartcard.ui.common.LiveUiText
import com.example.smartcard.ui.common.AppDialogs
import com.example.smartcard.ui.common.AppGuides
import com.example.smartcard.ui.common.GuideTopic
import com.example.smartcard.ui.releases.*
import com.google.android.material.button.MaterialButton
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.*
import kotlinx.coroutines.launch
import java.util.Calendar

class LiveQuotaController(private val fragment: Fragment, private val route: String) {
    companion object {
        val routes = setOf("quota", "quota_history", "quota_claim")
    }
    private val host get() = fragment.requireActivity() as MainActivity
    private fun open(route: String, cardId: String? = null, grantId: String? = null) {
        host.navigate(route, Bundle().apply { cardId?.let { putString("card_id", it) }; grantId?.let { putString("grant_id", it) } })
    }
    fun bind(view: View) {
        val container = (host.application as ReleasePassApplication).container
        val vm = ViewModelProvider(fragment, container.quotaFactory(route, fragment.arguments?.getString("card_id"), fragment.arguments?.getString("grant_id")))[QuotaViewModel::class.java]
        view.findViewById<View>(R.id.live_quota_refresh).setOnClickListener { vm.refresh() }
        view.findViewById<View>(R.id.quota_help).setOnClickListener {
            val ui = vm.state.value
            AppGuides.show(fragment, GuideTopic.forError(ui.error?.code, GuideTopic.QUOTA))
        }
        fun choose(kind: String) {
            if (fragment.childFragmentManager.findFragmentByTag("quota-choice") == null && !vm.state.value.loading)
                QuotaChoiceSheet.create(kind, vm.state.value, route).show(fragment.childFragmentManager, "quota-choice")
        }
        view.findViewById<View>(R.id.live_quota_card)?.setOnClickListener { choose("card") }
        view.findViewById<View>(R.id.live_quota_status_filter)?.setOnClickListener { choose(if (route == "quota_history") "status" else "grant") }
        view.findViewById<View>(R.id.live_quota_type_filter)?.setOnClickListener { choose("type") }
        val adapter = if (route in setOf("quota", "quota_history")) ReleaseRowAdapter { id ->
            val state = vm.state.value
            if (route == "quota_history") state.transactions.find { it.id == id }?.let { transaction ->
                val evidence = fragment.getString(R.string.quota_live_transaction_details, transaction.id, transaction.ownerId,
                    transaction.projectId ?: "—", transaction.requestId ?: "—", transaction.operationId, transaction.keyVersion,
                    transaction.counter, transaction.descriptorHash, transaction.signature)
                MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(QuotaText.type(fragment.requireContext(), transaction.type)).setMessage(evidence)
                    .setNegativeButton(R.string.picker_cancel, null).setPositiveButton(R.string.quota_live_copy) { _, _ ->
                        fragment.requireContext().getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText(fragment.getString(R.string.quota_live_ledger), evidence))
                    }.show()
            } else state.grants.find { it.id == id }?.let { open("quota_claim", it.cardId, it.id) }
        }.also { view.findViewById<RecyclerView>(R.id.live_quota_list).adapter = it } else null
        view.findViewById<View>(R.id.live_quota_more)?.setOnClickListener { vm.more() }
        view.findViewById<View>(R.id.live_quota_history)?.setOnClickListener { open("quota_history", vm.state.value.cardId) }
        view.findViewById<View>(R.id.live_quota_claim)?.setOnClickListener {
            val expected = vm.claimConfirmation() ?: return@setOnClickListener
            AppDialogs.pin(fragment, R.string.native_claim, fragment.getString(R.string.modal_claim_body, expected.grant.id, expected.grant.amount, expected.grant.cardId)) { pin -> vm.claim(pin, expected) }
        }
        view.findViewById<View>(R.id.quota_claim_connection)?.setOnClickListener { host.navigate("connection") }
        view.findViewById<View>(R.id.quota_claim_reconcile)?.setOnClickListener { vm.reconcileClaim() }
        view.findViewById<View>(R.id.quota_claim_auth)?.setOnClickListener { host.navigate("card_auth") }
        for (id in listOf(R.id.live_quota_from, R.id.live_quota_to)) view.findViewById<View>(id)?.setOnClickListener {
            val s = vm.state.value; pickTime(if (id == R.id.live_quota_from) s.from else s.to) { epoch ->
                if (id == R.id.live_quota_from) vm.dates(epoch, s.to) else vm.dates(s.from, epoch)
            }
        }
        view.findViewById<View>(R.id.live_quota_clear_dates)?.setOnClickListener { vm.dates(null, null) }
        var initialized = false
        fragment.viewLifecycleOwner.lifecycle.addObserver(object : DefaultLifecycleObserver {
            override fun onResume(owner: LifecycleOwner) {
                if (initialized && !vm.state.value.loading) vm.refresh()
                initialized = true
            }
            override fun onDestroy(owner: LifecycleOwner) { view.findViewById<RecyclerView>(R.id.live_quota_list)?.adapter = null }
        })
        fragment.viewLifecycleOwner.lifecycleScope.launch { fragment.viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED) { vm.state.collect { s ->
            host.findViewById<TextView>(R.id.page_title).setText(when (route) { "quota_claim" -> R.string.quota_live_detail; "quota_history" -> R.string.quota_live_history; else -> R.string.quota_live_owner })
            view.findViewById<View>(R.id.live_quota_loading).isVisible = s.loading || s.loadingMore || s.busy
            view.findViewById<TextView>(R.id.live_quota_error).apply {
                isVisible = s.error != null
                text = when { s.reloadRequired -> fragment.getString(R.string.quota_live_reload_needed); s.error != null -> LiveUiText.error(context, s.error) + (s.error.correlationId?.let { "\n" + fragment.getString(R.string.live_correlation, it) } ?: ""); else -> "" }
            }
            view.findViewById<View>(R.id.live_quota_refresh).isEnabled = !s.busy && !s.loading && !s.loadingMore
            when (route) { "quota_claim" -> renderDetail(view, s, vm); else -> renderList(view, s, adapter!!) }
        } } }
    }
    private fun renderCard(view: View, s: QuotaState) {
        val card = s.selectedCard
        view.findViewById<MaterialButton>(R.id.live_quota_card)?.apply {
            text = card?.let { fragment.getString(R.string.quota_live_card_value, it.id, it.status) } ?: fragment.getString(if (route == "quota_history") R.string.quota_live_all_cards else R.string.quota_live_no_card)
            isEnabled = !s.loading && !s.loadingMore && !s.busy && s.directory.cards.isNotEmpty()
        }
        view.findViewById<TextView>(R.id.live_quota_metadata)?.text = if (card == null) fragment.getString(R.string.quota_live_scope_private) else buildString {
            append(fragment.getString(R.string.quota_live_owner_name, QuotaText.name(s, card.ownerId)))
            s.balance?.let { balance ->
                append("\n").append(fragment.getString(R.string.quota_live_asof, QuotaText.time(balance.asOf)))
                append("\n").append(fragment.getString(when (balance.syncStatus) { "SYNCED" -> R.string.quota_live_synced; "PENDING_RECONCILIATION" -> R.string.quota_live_pending_sync; else -> R.string.quota_live_unknown_sync }))
                append(" · ").append(fragment.getString(R.string.quota_live_pending_count, balance.pending))
            }
        }
    }
    private fun renderList(view: View, s: QuotaState, adapter: ReleaseRowAdapter) {
        renderCard(view, s)
        val history = route == "quota_history"
        view.findViewById<TextView>(R.id.live_quota_value).apply { isVisible = !history && s.balance != null; text = s.balance?.let { fragment.getString(R.string.quota_live_balance, it.balance) }.orEmpty() }
        view.findViewById<View>(R.id.live_quota_history).isVisible = !history
        view.findViewById<View>(R.id.live_quota_type_filter).isVisible = history
        view.findViewById<View>(R.id.live_quota_dates).isVisible = history
        view.findViewById<TextView>(R.id.live_quota_status_filter).text = fragment.getString(R.string.quota_live_status_value, QuotaText.status(view.context, if (history) s.ledgerStatus else s.grantStatus))
        view.findViewById<TextView>(R.id.live_quota_type_filter).text = fragment.getString(R.string.quota_live_type_value, QuotaText.type(view.context, s.ledgerType))
        view.findViewById<TextView>(R.id.live_quota_from).text = s.from?.let { fragment.getString(R.string.quota_live_from_value, QuotaText.time(it)) } ?: fragment.getString(R.string.quota_live_from)
        view.findViewById<TextView>(R.id.live_quota_to).text = s.to?.let { fragment.getString(R.string.quota_live_to_value, QuotaText.time(it)) } ?: fragment.getString(R.string.quota_live_to)
        val rows = if (history) s.transactions.map { tx -> ReleaseRow(tx.id, fragment.getString(R.string.quota_live_change, tx.delta), fragment.getString(R.string.quota_live_transaction_body,
            QuotaText.type(view.context, tx.type), QuotaText.status(view.context, tx.status), tx.cardId, tx.before, tx.after) + "\n" + QuotaText.time(tx.createdAt)) }
        else s.grants.map { grant -> ReleaseRow(grant.id, fragment.getString(R.string.quota_live_grant_title, grant.amount, QuotaText.status(view.context, grant.status)), fragment.getString(R.string.quota_live_grant_body,
            grant.id, QuotaText.name(s, grant.grantedBy), QuotaText.time(grant.expiresAt), grant.reason)) }
        adapter.submitList(rows)
        view.findViewById<TextView>(R.id.live_quota_empty).apply { isVisible = !s.loading && s.error == null && rows.isEmpty(); setText(if (history) R.string.quota_live_empty_ledger else R.string.quota_live_empty_grants) }
        view.findViewById<View>(R.id.live_quota_more).apply { isVisible = s.nextCursor != null; isEnabled = !s.loading && !s.loadingMore && !s.busy }
    }
    private fun renderDetail(view: View, s: QuotaState, vm: QuotaViewModel) {
        val row = s.detail
        view.findViewById<View>(R.id.live_quota_detail_content).isVisible = row != null && !s.loading
        if (row == null) return
        view.findViewById<TextView>(R.id.live_quota_value).text = fragment.getString(R.string.quota_live_grant_title, row.amount, QuotaText.status(view.context, row.status))
        view.findViewById<TextView>(R.id.live_quota_detail).text = fragment.getString(R.string.quota_live_detail_body, row.id, row.cardId, QuotaText.name(s, row.ownerId),
            QuotaText.name(s, row.grantedBy), row.amount, QuotaText.status(view.context, row.status), QuotaText.time(row.expiresAt), row.reason) +
            (row.operationId?.let { "\n" + fragment.getString(R.string.quota_live_operation_id, it) } ?: "") + (row.acceptedAt?.let { "\n" + fragment.getString(R.string.quota_live_received_at, QuotaText.time(it)) } ?: "")
        val pending = row.status in setOf("PENDING_ACCEPTANCE", "CLAIMING", "PENDING_RECONCILIATION")
        view.findViewById<MaterialButton>(R.id.live_quota_claim).apply {
            isVisible = pending && !s.claimUnknown && row.status == "PENDING_ACCEPTANCE"
            isEnabled = vm.claimConfirmation() != null
            text = fragment.getString(R.string.p6_claim_amount, row.amount)
        }
        view.findViewById<View>(R.id.quota_claim_connection).apply { isVisible = pending; isEnabled = !s.busy }
        view.findViewById<View>(R.id.quota_claim_auth).apply { isVisible = pending && s.bridge.connected && !s.bridge.authenticated; isEnabled = !s.busy }
        view.findViewById<View>(R.id.quota_claim_reconcile).apply {
            isVisible = (s.claimUnknown || row.status in setOf("CLAIMING", "PENDING_RECONCILIATION"))
            isEnabled = !s.busy && s.bridge.authenticated && s.bridge.cardId == row.cardId && s.bridge.ownerId == row.ownerId
        }
        view.findViewById<TextView>(R.id.live_quota_claim_note).apply {
            isVisible = true
            text = when {
                s.claimComplete -> fragment.getString(R.string.p6_claim_complete, s.balance?.balance ?: "—")
                s.claimUnknown || row.status in setOf("CLAIMING", "PENDING_RECONCILIATION") -> fragment.getString(R.string.p6_claim_unknown)
                pending -> fragment.getString(R.string.p6_claim_ready)
                else -> ""
            }
        }
    }
    private fun pickTime(initial: Long?, result: (Long) -> Unit) {
        val calendar = Calendar.getInstance(java.util.TimeZone.getTimeZone("Asia/Ho_Chi_Minh")).apply { timeInMillis = (initial ?: System.currentTimeMillis() / 1000) * 1000 }
        DatePickerDialog(fragment.requireContext(), { _, year, month, day ->
            calendar.set(year, month, day)
            TimePickerDialog(fragment.requireContext(), { _, hour, minute ->
                calendar.set(Calendar.HOUR_OF_DAY, hour); calendar.set(Calendar.MINUTE, minute); calendar.set(Calendar.SECOND, 0); calendar.set(Calendar.MILLISECOND, 0)
                result(calendar.timeInMillis / 1000)
            }, calendar.get(Calendar.HOUR_OF_DAY), calendar.get(Calendar.MINUTE), true).show()
        }, calendar.get(Calendar.YEAR), calendar.get(Calendar.MONTH), calendar.get(Calendar.DAY_OF_MONTH)).show()
    }
}
