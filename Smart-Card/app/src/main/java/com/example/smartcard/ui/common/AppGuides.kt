package com.example.smartcard.ui.common

import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import androidx.fragment.app.Fragment
import androidx.recyclerview.widget.RecyclerView
import com.example.smartcard.MainActivity
import com.example.smartcard.R
import com.example.smartcard.ReleasePassApplication
import com.example.smartcard.core.permissions.RoutePermissions

enum class GuideTopic {
    CONNECTION, PIN, APPROVAL, QUOTA, DEPLOYMENT, RECOVERY;
    companion object {
        fun forError(code: String?, fallback: GuideTopic): GuideTopic = when (code) {
            "PIN_INVALID", "PIN_FORMAT_INVALID", "PIN_CHANGE_REQUIRED", "PIN_CHANGED_SYNC_REQUIRED", "PIN_REUSED", "CARD_BLOCKED" -> PIN
            "CONNECTION_SETUP_REQUIRED", "BRIDGE_PAIRING_REQUIRED", "BRIDGE_URL_INVALID", "READER_NOT_FOUND", "NO_CARD", "CARD_REMOVED", "CARD_SESSION_EXPIRED", "CARD_AUTH_REQUIRED", "NETWORK_ERROR", "BACKEND_UNAVAILABLE" -> CONNECTION
            "RECOVERY_REQUIRED", "CARD_SIGNED_BACKEND_REJECTED", "QUOTA_OPERATION_PENDING", "DEPLOYMENT_RUN_UNCERTAIN", "PIN_CHANGE_PENDING" -> RECOVERY
            "QUOTA_INSUFFICIENT", "QUOTA_RECONCILIATION_REQUIRED", "GRANT_EXPIRED", "GRANT_ALREADY_ACCEPTED" -> RECOVERY
            else -> fallback
        }
    }
}

/** Guidance is requested by the user; opening it never sends a business operation. */
object AppGuides {
    private data class Guide(val title: Int, val summary: Int, val steps: List<Pair<Int, Int>>, val route: String, val action: Int)
    private fun guide(topic: GuideTopic): Guide = when (topic) {
        GuideTopic.CONNECTION -> Guide(R.string.guide_connection_title, R.string.guide_connection_summary, listOf(
            R.string.guide_connection_1_title to R.string.guide_connection_1,
            R.string.guide_connection_2_title to R.string.guide_connection_2,
            R.string.guide_connection_3_title to R.string.guide_connection_3), "connection", R.string.title_connection)
        GuideTopic.PIN -> Guide(R.string.guide_pin_title, R.string.guide_pin_summary, listOf(
            R.string.guide_pin_1_title to R.string.guide_pin_1,
            R.string.guide_pin_2_title to R.string.guide_pin_2,
            R.string.guide_pin_3_title to R.string.guide_pin_3), "connection", R.string.title_connection)
        GuideTopic.APPROVAL -> Guide(R.string.guide_approval_title, R.string.guide_approval_summary, listOf(
            R.string.guide_approval_1_title to R.string.guide_approval_1,
            R.string.guide_approval_2_title to R.string.guide_approval_2,
            R.string.guide_approval_3_title to R.string.guide_approval_3), "card", R.string.title_card)
        GuideTopic.QUOTA -> guide(GuideTopic.RECOVERY)
        GuideTopic.DEPLOYMENT -> Guide(R.string.guide_deploy_title, R.string.guide_deploy_summary, listOf(
            R.string.guide_deploy_1_title to R.string.guide_deploy_1,
            R.string.guide_deploy_2_title to R.string.guide_deploy_2,
            R.string.guide_deploy_3_title to R.string.guide_deploy_3), "connection", R.string.title_connection)
        GuideTopic.RECOVERY -> Guide(R.string.guide_recovery_title, R.string.guide_recovery_summary, listOf(
            R.string.guide_recovery_1_title to R.string.guide_recovery_1,
            R.string.guide_recovery_2_title to R.string.guide_recovery_2,
            R.string.guide_recovery_3_title to R.string.guide_recovery_3), "recovery", R.string.account_recovery_title)
    }
    fun show(fragment: Fragment, topic: GuideTopic) {
        val data = guide(topic)
        val view = fragment.layoutInflater.inflate(R.layout.bottom_sheet_guide, null)
        view.findViewById<TextView>(R.id.guide_title).setText(data.title)
        view.findViewById<TextView>(R.id.guide_summary).setText(data.summary)
        val list = view.findViewById<RecyclerView>(R.id.guide_steps)
        list.adapter = Steps(data.steps)
        var dialog: com.google.android.material.bottomsheet.BottomSheetDialog? = null
        val container = (fragment.requireActivity().application as ReleasePassApplication).container
        fun destination(): String {
            val account = container.auth.state.value.session?.account ?: return "connection"
            return if (RoutePermissions.allows(data.route, account, container.projects.state.value.selected?.id)) data.route else "connection"
        }
        view.findViewById<TextView>(R.id.guide_action).apply {
            setText(if (destination() == data.route) data.action else R.string.title_connection)
            setOnClickListener {
                dialog?.let { ModalHost.close(fragment, it) }
                val host = fragment.requireActivity() as MainActivity
                host.navigate(destination())
            }
        }
        view.findViewById<View>(R.id.guide_close).setOnClickListener { dialog?.let { ModalHost.close(fragment, it) } }
        dialog = ModalHost.sheet(fragment, view) { list.adapter = null }
    }
    private class Steps(private val rows: List<Pair<Int, Int>>) : RecyclerView.Adapter<Steps.Holder>() {
        class Holder(view: View) : RecyclerView.ViewHolder(view)
        override fun getItemCount() = rows.size
        override fun onCreateViewHolder(parent: ViewGroup, type: Int) = Holder(LayoutInflater.from(parent.context).inflate(R.layout.item_guide_step, parent, false))
        override fun onBindViewHolder(holder: Holder, position: Int) {
            holder.itemView.findViewById<TextView>(R.id.guide_number).text = (position + 1).toString()
            holder.itemView.findViewById<TextView>(R.id.guide_step_title).setText(rows[position].first)
            holder.itemView.findViewById<TextView>(R.id.guide_step_body).setText(rows[position].second)
        }
    }
}
