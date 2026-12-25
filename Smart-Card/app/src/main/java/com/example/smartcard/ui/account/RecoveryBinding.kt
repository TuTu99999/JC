package com.example.smartcard.ui.account

import android.os.Bundle
import android.view.View
import android.widget.TextView
import androidx.core.view.isVisible
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.lifecycle.*
import androidx.recyclerview.widget.RecyclerView
import com.example.smartcard.*
import com.example.smartcard.core.recovery.RecoveryRecord
import com.example.smartcard.core.recovery.MobileRecoveryPolicy
import com.example.smartcard.data.remote.backend.apiId
import com.example.smartcard.domain.model.AppResult
import com.example.smartcard.core.permissions.RoleUiPolicy
import com.example.smartcard.domain.model.AppFailure
import com.example.smartcard.ui.common.LiveUiText
import com.example.smartcard.ui.releases.*
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.example.smartcard.ui.common.showForView
import com.example.smartcard.ui.common.AppGuides
import com.example.smartcard.ui.common.GuideTopic
import com.google.android.material.textfield.TextInputEditText
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.launch

object RecoveryBinding {
    fun bind(fragment:Fragment,view:View) {
        val host=fragment.requireActivity() as MainActivity
        val container=(host.application as ReleasePassApplication).container
        view.findViewById<View>(R.id.account_help).apply { isVisible = true; setOnClickListener { AppGuides.show(fragment, GuideTopic.RECOVERY) } }
        var query=""
        var readFailure:AppFailure?=null
        fun records()=container.recoveryJournal.state.value.filter { it.owner==container.recoveryNetwork.owner() }
        fun details(record:RecoveryRecord)=fragment.getString(R.string.account_recovery_details,record.method,record.path,AccountRows.time(record.at),record.projectId ?: "—",record.reference ?: "—")
        lateinit var adapter:ReleaseRowAdapter
        fun render() {
            val rows=records().filter { query.isBlank()||details(it).contains(query,true) }
            adapter.submitList(rows.map { ReleaseRow(it.id,fragment.getString(if(it.guarded)R.string.account_recovery_guarded else R.string.account_recovery_pending),details(it)) })
            view.findViewById<View>(R.id.account_empty).isVisible=rows.isEmpty()
            view.findViewById<TextView>(R.id.account_summary).setText(R.string.account_recovery_pending)
            view.findViewById<TextView>(R.id.account_error).apply {
                isVisible=!container.recoveryJournal.available||readFailure!=null
                text=if(!container.recoveryJournal.available)fragment.getString(R.string.account_recovery_storage_error)else readFailure?.let { LiveUiText.error(context,it) }.orEmpty()
            }
        }
        fun related(record:RecoveryRecord) {
            val path=record.path.substringBefore('?');val parts=path.split('/')
            if (MobileRecoveryPolicy.requiresWeb(path)) {
                MaterialAlertDialogBuilder(fragment.requireContext()).setMessage(R.string.mobile_admin_recovery).setPositiveButton(R.string.action_understood, null).showForView(fragment)
                return
            }
            val tool=when {
                path.startsWith("/runners")->com.example.smartcard.domain.model.BackendTool.RUNNERS
                path.startsWith("/cards/enrollments")->com.example.smartcard.domain.model.BackendTool.ENROLLMENT
                path.endsWith("/revocation-sync")->com.example.smartcard.domain.model.BackendTool.REVOCATION_SYNC
                path.endsWith("/pin-events")->com.example.smartcard.domain.model.BackendTool.PIN_EVENT
                path.endsWith("/receipt-archives")->com.example.smartcard.domain.model.BackendTool.CARD_ARCHIVES
                path.endsWith("/quota-reconcile")->com.example.smartcard.domain.model.BackendTool.QUOTA_RECONCILE
                path.startsWith("/quota-reconciliation")->com.example.smartcard.domain.model.BackendTool.QUOTA_RESTORE
                path.endsWith("/emergency-revoke")->com.example.smartcard.domain.model.BackendTool.EMERGENCY_REVOKE
                path.endsWith("/mark-unknown")->com.example.smartcard.domain.model.BackendTool.MARK_UNKNOWN
                path.startsWith("/signing-challenges/")->com.example.smartcard.domain.model.BackendTool.DECISION_COMPLETE
                else->null
            }
            if(tool!=null){
                val actor = container.auth.state.value.session?.account ?: return
                if (!RoleUiPolicy.toolVisible(tool, actor, container.projects.state.value.selected?.id)) return
                if(tool.project&&record.projectId!=container.projects.state.value.selected?.id){host.navigate("projects");return}
                com.example.smartcard.ui.backend.LiveBackendToolsController.open(host,tool,parts.getOrNull(2));return
            }
            val route=when {
                record.bridge && path in setOf("/enrollments/personalize", "/profile", "/profile/sync", "/profile/photo", "/profile/change", "/receipts/archive", "/control/sync") -> "card"
                path=="/decisions/sign"->"requests"
                path.endsWith("/run")->"deployment_detail"
                path=="/change-pin"->"change_pin"
                path.startsWith("/me/profile")->if(path.endsWith("/photo"))"photo" else "profile"
                path.contains("quota-grants")->"recovery"
                path.startsWith("/deployments")||path.startsWith("/v2/deployments")->"deployments"
                path.startsWith("/artifacts")->"artifacts"
                else->"requests"
            }
            if(route !in LiveAccountController.accountRoutes&&record.projectId!=container.projects.state.value.selected?.id){host.navigate("projects");return}
            val args=Bundle()
            if(route=="deployment_detail")args.putString("deployment_id",record.reference?.substringBefore('~'))
            host.navigate(route,args)
        }
        suspend fun check(record:RecoveryRecord) {
            if (MobileRecoveryPolicy.requiresWeb(record.path)) { related(record); return }
            val path=when {
                record.path.endsWith("/run")->record.reference?.substringBefore('~')?.let { "/deployments/${apiId(it)}" }
                record.path=="/decisions/sign"->record.reference?.split('~')?.let { if(it.size==5)"/release-requests/${apiId(it[1])}/approvals" else "/signing-challenges/${apiId(it.first())}" }
                record.path=="/change-pin"->record.reference?.substringBefore('~')?.let { "/cards/${apiId(it)}" }
                record.path=="/profile/change"->record.reference?.substringBefore('~')?.let { "/profile-changes/${apiId(it)}" }
                record.path=="/enrollments/personalize"->record.reference?.let { "/cards/${apiId(it)}" }
                else->null
            }
            if(path==null){related(record);return}
            view.findViewById<View>(R.id.account_loading).isVisible=true
            val result=container.checkRecovery(path)
            if(fragment.view!==view)return
            view.findViewById<View>(R.id.account_loading).isVisible=false
            readFailure=(result as? AppResult.Failure)?.error
            render()
        }
        adapter=ReleaseRowAdapter { id->records().find { it.id==id }?.let { record ->
            val dialog=MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(R.string.account_recovery_title).setMessage(details(record))
                .setNegativeButton(R.string.account_recovery_open){_,_->related(record)}
                .setPositiveButton(R.string.account_recovery_check){_,_->fragment.viewLifecycleOwner.lifecycleScope.launch { check(record) }}
            if(!record.guarded)dialog.setNeutralButton(R.string.account_recovery_ack){_,_->
                MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(R.string.account_recovery_ack).setMessage(R.string.account_recovery_ack_confirm)
                    .setNegativeButton(R.string.picker_cancel,null).setPositiveButton(R.string.picker_apply){_,_->
                        val owner=container.recoveryNetwork.owner() ?: return@setPositiveButton
                        try { container.recoveryJournal.acknowledge(owner,record.id) }catch(_:Exception){view.findViewById<TextView>(R.id.account_error).apply { isVisible=true;setText(R.string.account_recovery_storage_error) }}
                        render()
                    }.showForView(fragment)
            }
            dialog.showForView(fragment)
        } }
        view.findViewById<RecyclerView>(R.id.account_list).adapter=adapter
        view.findViewById<TextInputEditText>(R.id.account_search).doAfterTextChanged { query=it.toString();render() }
        view.findViewById<View>(R.id.account_refresh).setOnClickListener { fragment.viewLifecycleOwner.lifecycleScope.launch { records().filter { it.guarded }.forEach { check(it) };render() } }
        fragment.viewLifecycleOwner.lifecycle.addObserver(object:DefaultLifecycleObserver{override fun onDestroy(owner:LifecycleOwner){view.findViewById<RecyclerView>(R.id.account_list).adapter=null}})
        fragment.viewLifecycleOwner.lifecycleScope.launch { fragment.viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED){
            combine(container.auth.state,container.recoveryJournal.state){_,_->Unit}.collect { render() }
        } }
        render()
    }
}
