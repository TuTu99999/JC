package com.example.smartcard.ui.deployments

import android.app.Dialog
import androidx.activity.OnBackPressedCallback
import android.os.Bundle
import android.view.View
import android.widget.TextView
import androidx.core.view.isVisible
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.lifecycle.*
import androidx.recyclerview.widget.RecyclerView
import com.example.smartcard.*
import com.example.smartcard.core.session.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.ui.common.LiveUiText
import com.example.smartcard.ui.common.showForView
import com.example.smartcard.ui.common.AppDialogs
import com.example.smartcard.ui.common.AppGuides
import com.example.smartcard.ui.common.GuideTopic
import com.example.smartcard.ui.releases.ReleaseRow
import com.example.smartcard.ui.releases.ReleaseRowAdapter
import com.google.android.material.checkbox.MaterialCheckBox
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.*
import kotlinx.coroutines.launch

class LiveDeploymentController(private val fragment: Fragment, private val route: String) {
    companion object {
        val routes = setOf("history", "deployments", "prepare", "deployment_detail", "rollback")

    }
    private val host get() = fragment.requireActivity() as MainActivity
    private var runnerDialog: Dialog? = null
    private fun open(route: String, key: String, id: String, device: String? = null) = host.navigate(route, Bundle().apply {
        putString(key, id); device?.let { putString("device_id", it) }
    })
    fun bind(view: View) {
        val container = (host.application as ReleasePassApplication).container
        val vm = ViewModelProvider(fragment, container.deploymentFactory(route, fragment.arguments?.getString("request_id"),
            fragment.arguments?.getString("deployment_id"), fragment.arguments?.getString("device_id")))[DeploymentViewModel::class.java]
        view.findViewById<View>(R.id.deploy_csv)?.apply { isVisible=true;setOnClickListener { com.example.smartcard.ui.backend.LiveBackendToolsController.open(host,BackendTool.CSV) } }
        view.findViewById<View>(R.id.deploy_refresh).setOnClickListener { vm.refresh() }
        view.findViewById<View>(R.id.deploy_help).setOnClickListener {
            val ui = vm.state.value
            AppGuides.show(fragment, if (ui.job?.status == "UNKNOWN") GuideTopic.RECOVERY else GuideTopic.forError(ui.error?.code, GuideTopic.DEPLOYMENT))
        }
        view.findViewById<View>(R.id.deploy_resume).setOnClickListener {
            val pending = vm.state.value.pending ?: return@setOnClickListener
            val operation = pending.mutation
            val payload = when (operation) {
                is DeploymentMutation.Prepare -> fragment.getString(R.string.deploy_live_prepare_confirm, operation.draft.requestId, "—", operation.draft.runnerId)
                is DeploymentMutation.Rollback -> fragment.getString(R.string.deploy_live_rollback_confirm, operation.draft.targetId, operation.draft.approverIds.joinToString(), operation.draft.reason)
            }
            MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(R.string.live_retry_operation)
                .setMessage(fragment.getString(R.string.deploy_live_resume_confirm, operation.scope.projectId, payload))
                .setNegativeButton(R.string.picker_cancel, null).setPositiveButton(R.string.picker_apply) { _, _ -> vm.resume(operation.key) }.show()
        }
        fun choose(kind: String) {
            if (!vm.state.value.loading && !vm.state.value.busy && fragment.childFragmentManager.findFragmentByTag("deployment-picker") == null)
                DeploymentPicker.create(kind, vm.state.value, route).show(fragment.childFragmentManager, "deployment-picker")
        }
        val adapter = if (route in setOf("history", "deployments")) DeploymentRowAdapter({ row ->
            open(row.route, if (row.route == "deployment_detail") "deployment_id" else "request_id", row.id)
        }, { row: DeploymentEvent -> open("investigation", "deployment_id", row.id) }.takeIf { host.allows("investigation") }).also { rows ->
            view.findViewById<RecyclerView>(R.id.deploy_list).adapter = rows
            view.findViewById<TextInputEditText>(R.id.deploy_search).apply { setText(vm.state.value.query); doAfterTextChanged { vm.query(it.toString()) } }
            for ((id, kind) in listOf(R.id.deploy_device_filter to "device", R.id.deploy_status_filter to "status", R.id.deploy_kind_filter to "kind"))
                view.findViewById<View>(id).setOnClickListener { choose(kind) }
        } else null
        if (route == "prepare") {
            view.findViewById<MaterialCheckBox>(R.id.prepare_ack).setOnCheckedChangeListener { _, checked -> vm.acknowledge(checked) }
            view.findViewById<View>(R.id.prepare_run).setOnClickListener {
                val draft = vm.prepareDraft() ?: return@setOnClickListener
                val context = vm.state.value.context ?: return@setOnClickListener
                AppDialogs.confirm(fragment, R.string.deploy_live_prepare,
                    fragment.getString(R.string.deploy_live_prepare_confirm, context.request.releaseId, context.request.deviceId, draft.second.runnerId)) { vm.prepare(draft) }
            }
        }
        if (route == "rollback") {
            view.findViewById<View>(R.id.mode_release)?.setOnClickListener {
                val nav = androidx.navigation.fragment.NavHostFragment.findNavController(fragment)
                if (nav.previousBackStackEntry?.destination?.id == R.id.requestFormFragment) nav.popBackStack() else host.navigate("request_form")
            }
            fragment.requireActivity().onBackPressedDispatcher.addCallback(fragment.viewLifecycleOwner,object:OnBackPressedCallback(true){
                override fun handleOnBackPressed(){
                    val s=vm.state.value
                    fun close(){androidx.navigation.fragment.NavHostFragment.findNavController(fragment).popBackStack()}
                    if(s.busy||s.pending!=null||s.reason.isNotBlank()||s.approvers.isNotEmpty())AppDialogs.confirm(fragment,R.string.dev_leave_title,fragment.getString(if(s.busy||s.pending!=null)R.string.dev_leave_pending else R.string.dev_leave_draft),R.string.dev_leave){close()}else close()
                }
            })
            view.findViewById<View>(R.id.rollback_choose_target).setOnClickListener { choose("target") }
            view.findViewById<View>(R.id.rollback_approvers).setOnClickListener { choose("approvers") }
            view.findViewById<TextInputEditText>(R.id.rollback_reason).apply { setText(vm.state.value.reason); doAfterTextChanged { vm.reason(it.toString()) } }
            view.findViewById<View>(R.id.rollback_submit).setOnClickListener {
                val expected = vm.rollbackConfirmation() ?: return@setOnClickListener
                AppDialogs.confirm(fragment,R.string.dev_rollback_create,rollbackSummary(vm.state.value)+"\n\n"+fragment.getString(R.string.dev_rollback_note),R.string.dev_rollback_create){vm.rollback(expected)}
            }
        }
        if (route == "deployment_detail") {
            view.findViewById<View>(R.id.deploy_investigate)?.apply {
                isVisible = host.allows("investigation")
                setOnClickListener { vm.state.value.job?.let { open("investigation", "deployment_id", it.id) } }
            }
            view.findViewById<TextView>(R.id.deploy_technical_toggle).setOnClickListener {
                val details = view.findViewById<View>(R.id.deploy_details); details.isVisible = !details.isVisible
            }
            view.findViewById<View>(R.id.deploy_check).setOnClickListener { vm.checkResult() }
            view.findViewById<View>(R.id.deploy_run).setOnClickListener { showRunner(vm) }
            view.findViewById<View>(R.id.deploy_request).setOnClickListener { vm.state.value.job?.let { open("request_detail", "request_id", it.requestId) } }
            view.findViewById<View>(R.id.deploy_rollback).setOnClickListener { vm.state.value.job?.let { open("rollback", "deployment_id", it.id, it.deviceId) } }
        }
        var resumed = false
        fragment.viewLifecycleOwner.lifecycle.addObserver(object : DefaultLifecycleObserver {
            override fun onResume(owner: LifecycleOwner) {
                vm.visible(true)
                if (resumed && route in setOf("history", "deployments", "deployment_detail")) vm.refresh()
                resumed = true
            }
            override fun onStop(owner: LifecycleOwner) {
                vm.visible(false)
                runnerDialog?.dismiss(); runnerDialog = null
            }
            override fun onDestroy(owner: LifecycleOwner) { view.findViewById<RecyclerView>(R.id.deploy_list)?.adapter = null }
        })
        fragment.viewLifecycleOwner.lifecycleScope.launch { fragment.viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED) { vm.state.collect { s ->
            view.findViewById<View>(R.id.deploy_loading).isVisible = s.loading || s.busy
            view.findViewById<TextView>(R.id.deploy_error).apply {
                isVisible = s.error != null || s.snapshot?.catalog?.frozen == true
                text = when {
                    s.conflict -> fragment.getString(R.string.deploy_live_conflict)
                    s.error != null -> LiveUiText.error(context, s.error) + (s.error.correlationId?.let { "\n" + fragment.getString(R.string.live_correlation, it) } ?: "")
                    s.snapshot?.catalog?.frozen == true -> fragment.getString(R.string.live_project_frozen)
                    else -> ""
                }
            }
            view.findViewById<View>(R.id.deploy_refresh).isEnabled = !s.loading && !s.busy
            view.findViewById<View>(R.id.deploy_pending).isVisible = s.pending != null
            view.findViewById<View>(R.id.deploy_resume).apply { isVisible = s.pending != null; isEnabled = !s.busy && s.pending?.inFlight == false && s.pending.mutation.scope == s.scope }
            view.findViewById<View>(R.id.deploy_role_notice).isVisible = route != "rollback" && s.account?.let { actor ->
                s.scope?.let { RoleMigrationPolicy.deploymentPending(actor, it.projectId) }
            } == true
            when (route) {
                "history", "deployments" -> renderList(view, s, adapter!!)
                "prepare" -> renderPrepare(view, s)
                "rollback" -> renderRollback(view, s)
                else -> renderDetail(view, s)
            }
            s.saved?.let { saved ->
                vm.consumeSaved()
                when (saved) {
                    is DeploymentSaved.Job -> host.showDeploymentJob(saved.value.id, route == "prepare")
                    is DeploymentSaved.Request -> host.showRollbackRequest(saved.value.id, route == "rollback", saved.baselineChanged)
                }
            }
        } } }
    }
    private fun renderList(view: View, s: DeploymentState, adapter: DeploymentRowAdapter) {
        val rows = DeploymentText.visible(view.context, s, route)
        adapter.submitList(rows)
        view.findViewById<View>(R.id.deploy_empty).isVisible = !s.loading && s.error == null && rows.isEmpty()
        view.findViewById<View>(R.id.deploy_kind_filter).isVisible = route == "history"
        view.findViewById<TextView>(R.id.deploy_kind_filter).text = DeploymentText.kind(view.context, s.kind)
        view.findViewById<TextView>(R.id.deploy_status_filter).text = s.status?.let { DeploymentText.status(view.context, it) } ?: fragment.getString(R.string.deploy_filter_status_all)
        view.findViewById<TextView>(R.id.deploy_device_filter).text = s.snapshot?.catalog?.devices?.find { it.id == s.device }?.name ?: fragment.getString(R.string.deploy_live_all_devices)
    }
    private fun renderPrepare(view: View, s: DeploymentState) {
        val context = s.context
        val ready = context?.draft() != null && context.request.let { s.account?.let { actor -> DeploymentRules.canPrepare(it, actor) } } == true
        view.findViewById<TextView>(R.id.prepare_readiness).setText(if (ready) R.string.deploy_live_ready else R.string.deploy_live_not_ready)
        view.findViewById<TextView>(R.id.prepare_operator).text = fragment.getString(R.string.deploy_live_preparer, s.account?.username ?: "—")
        view.findViewById<TextView>(R.id.prepare_app).text = context?.review?.comparison?.proposed?.let { "${it.packageName} · ${it.versionName} (${it.versionCode})\n${it.sha256}" }.orEmpty()
        view.findViewById<TextView>(R.id.prepare_device).text = context?.request?.let { row -> s.snapshot?.catalog?.devices?.find { it.id == row.deviceId }?.let { "${it.name} · ${it.serial}" } ?: row.deviceId }.orEmpty()
        view.findViewById<TextView>(R.id.prepare_group).text = context?.review?.group?.let { fragment.getString(R.string.deploy_live_group, it.id, it.signed, it.required, DeploymentText.status(view.context, it.status)) }
            ?: context?.draft()?.approvalId?.let { fragment.getString(R.string.deploy_live_approval, it) }.orEmpty()
        view.findViewById<TextView>(R.id.prepare_runner).text = context?.runnerId?.let { fragment.getString(R.string.deploy_live_bound_runner, it) } ?: fragment.getString(R.string.deploy_live_no_runner)
        view.findViewById<TextInputLayout>(R.id.prepare_runner_input).apply { endIconMode = TextInputLayout.END_ICON_NONE; isEnabled = false }
        view.findViewById<MaterialCheckBox>(R.id.prepare_ack).apply { isChecked = s.acknowledged; isEnabled = s.editable && ready && s.approver }
        view.findViewById<View>(R.id.prepare_run).isEnabled = s.editable && ready && s.approver && s.acknowledged
        view.findViewById<TextView>(R.id.prepare_consumed).setText(R.string.flow_job_prepared_body)
    }
    private fun rollbackSummary(s:DeploymentState):String {
        val target=s.target;val catalog=s.snapshot?.catalog
        val current=target?.let { s.snapshot?.devices?.get(it.deviceId)?.currentId }?.let { id->s.snapshot?.history?.deployments?.find { it.id==id } }
        return fragment.getString(R.string.dev_rollback_context,target?.let { t->catalog?.devices?.find { it.id==t.deviceId }?.let { "${it.name} · ${it.serial}" } } ?: "—",
            s.targetRequest?.let { r->catalog?.environments?.find { it.id==r.environmentId }?.name } ?: "—",
            current?.let { DeploymentText.job(s,it) } ?: "—",target?.let { DeploymentText.job(s,it) } ?: "—",s.approvers.joinToString { DeploymentText.name(s,it) },s.reason)
    }
    private fun renderRollback(view: View, s: DeploymentState) {
        view.findViewById<TextView>(R.id.rollback_review_context).text=rollbackSummary(s)
        view.findViewById<TextView>(R.id.rollback_submit).setText(R.string.dev_rollback_create)
        val current = s.target?.let { s.snapshot?.devices?.get(it.deviceId)?.currentId }?.let { id -> s.snapshot?.history?.deployments?.find { it.id == id } }
        view.findViewById<TextView>(R.id.rollback_current).text = current?.let { fragment.getString(R.string.deploy_live_current, DeploymentText.job(s, it) + "\n" + it.id) } ?: fragment.getString(R.string.deploy_live_no_current)
        view.findViewById<TextView>(R.id.rollback_target).text = s.target?.let { fragment.getString(R.string.deploy_live_target, DeploymentText.job(s, it) + "\n" + it.id) } ?: fragment.getString(R.string.deploy_live_no_target)
        view.findViewById<TextView>(R.id.rollback_approvers_sub).text = fragment.getString(R.string.form_approvers_count, s.approvers.size, s.required)
        view.findViewById<TextView>(R.id.rollback_names).text = s.approvers.joinToString("\n") { DeploymentText.name(s, it) }
        view.findViewById<TextInputEditText>(R.id.rollback_reason).apply { if (text.toString() != s.reason) setText(s.reason); isEnabled = s.editable && s.developer }
        view.findViewById<TextInputLayout>(R.id.rollback_reason_input).error = if (s.error?.code == "FORM_REASON") fragment.getString(R.string.live_reason_required) else null
        for (id in listOf(R.id.rollback_choose_target, R.id.rollback_approvers, R.id.rollback_submit)) view.findViewById<View>(id).isEnabled = s.editable && s.developer && (id != R.id.rollback_approvers || s.target != null)
    }
    private fun renderDetail(view: View, s: DeploymentState) {
        val job = s.job
        view.findViewById<View>(R.id.deploy_detail_content).isVisible = job != null && !s.loading
        if (job == null) return
        val c = view.context; val device = s.snapshot?.catalog?.devices?.find { it.id == job.deviceId }
        view.findViewById<TextView>(R.id.deploy_status).apply {
            text = DeploymentText.status(c, job.status)
            com.example.smartcard.ui.common.StatusBadge.apply(this, job.status)
        }
        val apk = s.snapshot?.artifact(job)
        view.findViewById<TextView>(R.id.deploy_target).text = fragment.getString(R.string.deploy_detail_target_body, device?.name ?: job.deviceId,
            apk?.packageName ?: "—", apk?.let { "${it.versionName} (${it.versionCode})" } ?: "—")
        view.findViewById<TextView>(R.id.deploy_steps).text = listOf(R.string.deploy_detail_prepared to job.preparedAt, R.string.deploy_detail_started to job.startedAt,
            R.string.deploy_detail_finished to job.finishedAt).joinToString("\n") { (label, at) ->
            if (at != null && at > 0) fragment.getString(R.string.deploy_detail_step_done, fragment.getString(label), DeploymentText.time(at))
            else fragment.getString(R.string.deploy_detail_step_wait, fragment.getString(label)) }
        view.findViewById<TextView>(R.id.deploy_reason).apply { text = job.reason.orEmpty(); isVisible = !job.reason.isNullOrBlank() }
        view.findViewById<TextView>(R.id.deploy_result).apply {
            isVisible = job.status == "SUCCEEDED"; text = fragment.getString(R.string.deploy_detail_installed, device?.name ?: job.deviceId, job.observedVersion ?: "—")
        }
        view.findViewById<TextView>(R.id.deploy_details).text = fragment.getString(R.string.deploy_live_job_body, job.id, job.requestId, DeploymentText.job(s, job),
            s.snapshot?.catalog?.devices?.find { it.id == job.deviceId }?.let { "${it.name} · ${it.serial}" } ?: job.deviceId,
            job.runnerId, DeploymentText.name(s, job.preparedBy), DeploymentText.time(job.preparedAt), DeploymentText.time(job.startedAt), DeploymentText.time(job.finishedAt),
            job.installedHash ?: "—", job.observedVersion ?: "—", job.reason ?: "—")
        view.findViewById<TextView>(R.id.deploy_run_notice).setText(when {
            job.status == "PREPARED" && !RoleMigrationPolicy.bridgeRunAvailable -> R.string.backend_bridge_pending
            job.status == "SUCCEEDED" -> R.string.p6_deploy_success
            job.status == "FAILED" -> R.string.p6_deploy_failed
            job.status == "UNKNOWN" -> R.string.deploy_live_unknown
            job.status == "STARTED" -> R.string.deploy_live_waiting
            s.runAttempted && job.status == "PREPARED" -> R.string.deploy_live_run_uncertain
            else -> R.string.deploy_live_run_explanation
        })
        view.findViewById<View>(R.id.deploy_run).apply {
            isVisible = job.status == "PREPARED" && s.approver && job.preparedBy == s.account?.id
            isEnabled = RoleMigrationPolicy.bridgeRunAvailable && s.editable && !s.runAttempted && s.snapshot?.catalog?.frozen == false
        }
        view.findViewById<View>(R.id.deploy_check).apply { isVisible = job.status in setOf("PREPARED", "STARTED", "UNKNOWN"); isEnabled = !s.busy }
        view.findViewById<View>(R.id.deploy_rollback).isVisible = s.developer && s.snapshot?.rollbackTargets(job.deviceId)?.any { it.id == job.id } == true
    }
    private fun showRunner(vm: DeploymentViewModel) {
        val s = vm.state.value; val scope = s.scope ?: return; val job = s.job ?: return
        if (!s.editable || s.runAttempted || runnerDialog != null) return
        val connections = (host.application as ReleasePassApplication).container.connections
        if (!connections.state.value.paired) {
            MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(R.string.connection_not_configured)
                .setMessage(R.string.connection_setup_required).setNegativeButton(R.string.picker_cancel, null)
                .setPositiveButton(R.string.title_connection) { _, _ -> host.navigate("connection") }
                .showForView(fragment)
            return
        }
        val input = fragment.layoutInflater.inflate(R.layout.dialog_deployment_runner, null)
        input.findViewById<TextView>(R.id.deploy_run_confirmation).text = fragment.getString(R.string.deploy_live_run_confirm, job.id, job.deviceId, job.runnerId)
        val dialog = MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(R.string.deploy_live_run).setView(input)
            .setNegativeButton(R.string.picker_cancel, null).setPositiveButton(R.string.deploy_live_run, null).create()
        dialog.setOnDismissListener { runnerDialog = null }
        runnerDialog = dialog; dialog.show()
        val button = dialog.getButton(androidx.appcompat.app.AlertDialog.BUTTON_POSITIVE)
        val ack = input.findViewById<MaterialCheckBox>(R.id.deploy_run_ack)
        button.isEnabled = false
        ack.setOnCheckedChangeListener { _, checked -> button.isEnabled = checked }
        var submitted = false
        button.setOnClickListener {
            if (!ack.isChecked || submitted) return@setOnClickListener
            submitted = true; button.isEnabled = false; dialog.dismiss(); vm.run(scope, job)
        }
    }
}
