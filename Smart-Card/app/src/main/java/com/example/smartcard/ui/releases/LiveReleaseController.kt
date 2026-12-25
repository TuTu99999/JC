package com.example.smartcard.ui.releases

import android.os.Bundle
import android.view.View
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.OnBackPressedCallback
import com.example.smartcard.ui.common.AppDialogs
import com.example.smartcard.ui.common.ModalHost
import com.example.smartcard.ui.common.showForView
import com.google.android.material.progressindicator.LinearProgressIndicator
import androidx.core.view.isVisible
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.lifecycle.*
import androidx.recyclerview.widget.RecyclerView
import com.example.smartcard.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.ui.common.LiveUiText
import com.google.android.material.button.MaterialButton
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.*
import kotlinx.coroutines.launch

class LiveReleaseController(private val fragment: Fragment, private val route: String) {
    companion object {
        val routes = setOf("requests", "request_form", "request_detail", "artifacts", "upload")

    }
    private var model: ReleaseFeatureViewModel? = null
    private val picker = if (route == "upload") fragment.registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) model?.selectUpload(uri)
    } else null
    private val host get() = fragment.requireActivity() as MainActivity
    fun bind(view: View) {
        val container = (host.application as ReleasePassApplication).container
        val vm = ViewModelProvider(fragment, container.releaseFactory(route, fragment.arguments?.getString("request_id"), fragment.arguments?.getString("request_filter") ?: "all", fragment.arguments?.getString("artifact_id")))[ReleaseFeatureViewModel::class.java]
        model = vm
        view.findViewById<View>(R.id.release_retry).setOnClickListener {
            val snapshot=vm.state.value
            if(snapshot.archiveTarget!=null && snapshot.uncertain && snapshot.retryable) {
                AppDialogs.confirm(fragment,R.string.dev_retry_title,fragment.getString(R.string.backend_archive_retry,snapshot.archiveTarget.id,snapshot.archiveTarget.version),R.string.live_retry_operation) { if(vm.state.value.scope==snapshot.scope)vm.reload() }
            } else if(snapshot.uncertain && snapshot.retryable)AppDialogs.confirm(fragment,R.string.dev_retry_title,
                fragment.getString(R.string.dev_retry_body,pendingDescription(snapshot)),R.string.live_retry_operation) {
                if(vm.state.value.scope==snapshot.scope&&vm.state.value.pendingWrite==snapshot.pendingWrite&&!vm.state.value.busy)vm.reload()
            } else vm.reload()
        }
        view.findViewById<View>(R.id.release_recovery)?.setOnClickListener { host.navigate("recovery") }
        view.findViewById<View>(R.id.release_open_saved)?.setOnClickListener {
            val row=vm.state.value.detail ?: return@setOnClickListener
            AppDialogs.confirm(fragment,R.string.dev_open_saved,fragment.getString(if(vm.state.value.uncertain)R.string.dev_leave_pending else R.string.dev_leave_draft),R.string.dev_open_saved) { host.showSavedRelease(row.id) }
        }
        if(route in setOf("request_form","upload"))fragment.requireActivity().onBackPressedDispatcher.addCallback(fragment.viewLifecycleOwner,object:OnBackPressedCallback(true){
            override fun handleOnBackPressed() {
                val ui=vm.state.value
                if(route=="request_form"&&!ui.busy&&!ui.uncertain&&ui.formStep!=RequestFormStep.ARTIFACT){vm.previousStep();return}
                fun close(){androidx.navigation.fragment.NavHostFragment.findNavController(fragment).popBackStack()}
                if(ui.busy||ui.uncertain||route=="request_form"&&ui.formDirty||route=="upload"&&ui.upload!=null&&ui.uploaded==null)
                    AppDialogs.confirm(fragment,R.string.dev_leave_title,fragment.getString(if(ui.uncertain||ui.busy&&ui.writePhase!=ReleaseWritePhase.READING_FILE)R.string.dev_leave_pending else R.string.dev_leave_draft),R.string.dev_leave){close()}
                else close()
            }
        })
        val adapter = if (route in setOf("requests", "artifacts")) bindList(view, vm) else null
        if (route == "request_form") bindForm(view, vm)
        if (route == "request_detail") bindDetail(view, vm)
        if (route == "upload") {
            view.findViewById<View>(R.id.upload_choose).setOnClickListener { picker?.launch(arrayOf("application/vnd.android.package-archive", "application/octet-stream", "application/zip")) }
            view.findViewById<View>(R.id.upload_submit).setOnClickListener { vm.upload() }
            view.findViewById<View>(R.id.upload_create_request).setOnClickListener {
                vm.state.value.uploaded?.let { host.navigate("request_form",Bundle().apply { putString("artifact_id",it.id) }) }
            }
        }
        fragment.viewLifecycleOwner.lifecycle.addObserver(object : DefaultLifecycleObserver {
            override fun onResume(owner: LifecycleOwner) {
                if (route in setOf("requests", "artifacts", "request_detail") && !vm.state.value.loading) vm.refresh()
            }
            override fun onDestroy(owner: LifecycleOwner) { view.findViewById<RecyclerView>(R.id.release_list)?.adapter = null }
        })
        fragment.viewLifecycleOwner.lifecycleScope.launch {
            fragment.viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED) { vm.state.collect { state ->
                view.findViewById<View>(R.id.release_loading).isVisible = state.loading || state.busy
                view.findViewById<TextView>(R.id.release_error).apply {
                    isVisible = state.error != null || state.catalog?.frozen == true
                    text = when {
                        state.uncertain -> fragment.getString(if(route=="request_form"&&state.detail!=null)R.string.dev_pending_saved else R.string.live_uncertain)
                        state.conflict -> fragment.getString(R.string.live_revision_conflict)
                        route == "upload" && state.error?.code == "VALIDATION_ERROR" -> fragment.getString(R.string.live_invalid_apk)
                        state.error != null -> LiveUiText.error(context, state.error) + (state.error.correlationId?.let { "\n" + fragment.getString(R.string.live_correlation, it) } ?: "")
                        state.catalog?.frozen == true -> fragment.getString(R.string.live_project_frozen)
                        else -> ""
                    }
                }
                view.findViewById<MaterialButton>(R.id.release_retry).apply {
                    isEnabled = !state.busy && !state.loading
                    isVisible = route in setOf("requests", "artifacts", "request_detail") && !state.uncertain || state.retryable || state.conflict ||
                        route == "request_form" && state.error != null && state.catalog == null
                    setText(if (state.uncertain) R.string.live_retry_operation else R.string.live_reload)
                }
                view.findViewById<TextView>(R.id.release_project_context)?.apply {
                    isVisible=state.projectName.isNotEmpty()
                    text=fragment.getString(R.string.dev_project_context,state.projectName,state.account?.let { account->state.scope?.let { LiveUiText.roles(context,account,it.projectId) } }.orEmpty())
                }
                view.findViewById<TextView>(R.id.release_write_phase)?.apply {
                    isVisible=state.busy
                    setText(when(state.writePhase){
                        ReleaseWritePhase.READING_FILE->R.string.dev_reading_file;ReleaseWritePhase.SAVING->R.string.dev_saving
                        ReleaseWritePhase.SENDING->R.string.dev_sending;ReleaseWritePhase.UPLOADING->R.string.dev_uploading
                        ReleaseWritePhase.ANALYZING->R.string.dev_analyzing;else->R.string.dev_checking
                    })
                }
                view.findViewById<TextView>(R.id.release_draft_checkpoint)?.apply {
                    val changed=route=="request_detail"&&fragment.arguments?.getBoolean("baseline_changed")==true&&state.detail?.status=="DRAFT"
                    isVisible=changed||route=="request_form"&&state.detail!=null
                    text=if(changed)fragment.getString(R.string.dev_rollback_baseline_changed)else state.detail?.let { fragment.getString(R.string.dev_saved_draft,it.releaseId,it.revision) }.orEmpty()
                }
                view.findViewById<View>(R.id.release_open_saved)?.apply {isVisible=route=="request_form"&&state.detail!=null&&state.error!=null;isEnabled=!state.busy}
                view.findViewById<View>(R.id.release_recovery)?.apply {isVisible=state.uncertain;isEnabled=!state.busy}
                when (route) {
                    "requests", "artifacts" -> renderList(view, vm, state, adapter!!)
                    "request_form" -> renderForm(view, state)
                    "request_detail" -> renderDetail(view, state)
                    "upload" -> renderUpload(view, state)
                }
                state.savedId?.let { id -> vm.consumedNavigation(); host.showSavedRelease(id) }
            } }
        }
    }
    private fun archiveDialog(vm:ReleaseFeatureViewModel,artifact:Artifact) {
        val snapshot=vm.state.value;val scope=snapshot.scope ?: return
        val field=fragment.layoutInflater.inflate(R.layout.dialog_release_reason,null) as TextInputLayout
        val dialog=MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(if(artifact.archivedAt==null)R.string.backend_archive else R.string.backend_restore)
            .setMessage(fragment.getString(R.string.backend_archive_confirm,artifact.packageName,artifact.versionName,artifact.id,artifact.version))
            .setView(field).setNegativeButton(R.string.picker_cancel,null).setPositiveButton(R.string.picker_apply,null).showForView(fragment)
        dialog.getButton(androidx.appcompat.app.AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            val reason=field.editText!!.text.toString().trim()
            if(reason.isEmpty() || reason.length>4096)field.error=fragment.getString(R.string.live_reason_required)
            else { dialog.dismiss();vm.archive(scope,artifact,reason) }
        }
    }
    /** The web's "Nguồn gốc bản build" block: commit, branch, who pushed, when, which CI run. */
    private fun provenance(apk: Artifact) = apk.ci?.let { ci ->
        fragment.getString(R.string.artifact_provenance, ci.shortSha, ci.commitMessage.orEmpty(), ci.branch ?: "—", ci.actor,
            ci.repository, com.example.smartcard.ui.deployments.DeploymentText.time(ci.builtAt), ci.runNumber)
    } ?: fragment.getString(R.string.artifact_provenance_manual)
    private fun bindList(view: View, vm: ReleaseFeatureViewModel): ReleaseRowAdapter {
        val adapter = ReleaseRowAdapter { id ->
            if (route == "requests") host.navigate("request_detail", Bundle().apply { putString("request_id", id) })
            else vm.state.value.artifacts.find { it.id == id }?.let { apk ->
                val dialog = MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(apk.packageName)
                    .setMessage(provenance(apk) + "\n\n" + ReleaseText.artifact(fragment.requireContext(), apk) + "\n\n" + fragment.getString(R.string.artifact_certificate, apk.certificateSha256) + "\n" + apk.permissions.joinToString("\n"))
                    .setNegativeButton(R.string.picker_cancel, null).setPositiveButton(R.string.backend_download) { _, _ -> com.example.smartcard.ui.backend.LiveBackendToolsController.open(host,BackendTool.ARTIFACTS,apk.id) }
                if (vm.state.value.developer && apk.archivedAt==null) dialog.setNeutralButton(R.string.title_request_form) { _, _ ->
                    host.navigate("request_form", Bundle().apply { putString("artifact_id", apk.id) })
                }
                val shown=dialog.showForView(fragment)
                if(vm.state.value.developer && apk.uploadedBy==vm.state.value.account?.id) {
                    shown.getButton(androidx.appcompat.app.AlertDialog.BUTTON_NEGATIVE).setText(if(apk.archivedAt==null)R.string.backend_archive else R.string.backend_restore)
                    shown.getButton(androidx.appcompat.app.AlertDialog.BUTTON_NEGATIVE).setOnClickListener {
                        shown.dismiss();archiveDialog(vm,apk)
                    }
                }
            }
        }
        view.findViewById<RecyclerView>(R.id.release_list).adapter = adapter
        view.findViewById<TextInputEditText>(R.id.release_search).apply {
            setText(vm.state.value.query)
            doAfterTextChanged { vm.query(it.toString()) }
            (parent.parent as? TextInputLayout)?.setHint(if (route == "requests") R.string.live_search_releases else R.string.live_search_artifacts)
        }
        view.findViewById<View>(R.id.release_filters).isVisible = route == "requests"
        view.findViewById<com.google.android.material.checkbox.MaterialCheckBox>(R.id.release_archived).apply {
            isVisible=route=="artifacts";setOnCheckedChangeListener { _,checked -> vm.includeArchived(checked) }
        }
        for ((id, filter) in listOf(R.id.release_filter_all to "all", R.id.release_filter_mine to "mine", R.id.release_filter_pending to "pending")) {
            view.findViewById<MaterialButton>(id).apply { isCheckable = true; setOnClickListener { vm.filter(filter) } }
        }
        view.findViewById<MaterialButton>(R.id.release_create).apply {
            setText(if (route == "requests") R.string.live_new_request else R.string.live_upload_apk)
            setOnClickListener { host.navigate(if (route == "requests") "request_form" else "upload") }
        }
        return adapter
    }
    private fun renderList(view: View, vm: ReleaseFeatureViewModel, s: ReleaseScreenState, adapter: ReleaseRowAdapter) {
        view.findViewById<com.google.android.material.checkbox.MaterialCheckBox>(R.id.release_archived).apply {
            isChecked=s.includeArchived;isEnabled=!s.busy && !s.loading && !s.uncertain
        }
        val rows = if (route == "requests") s.visibleRequests.map { row ->
            val apk = s.artifacts.find { it.id == row.artifactId }
            ReleaseRow(row.id, apk?.let { "${it.packageName} · ${it.versionName}" } ?: row.releaseId,
                listOf(if (row.action == "ROLLBACK") fragment.getString(R.string.deploy_live_rollback_badge) else "", row.reason).filter { it.isNotEmpty() }.joinToString("\n"),
                status = row.status, statusText = ReleaseText.status(view.context, row.status))
        } else s.visibleArtifacts.map { ReleaseRow(it.id, "${it.versionName} (${it.versionCode})", listOfNotNull(
            // As on the web: where the build came from, then size and upload time; hashes stay in the detail dialog.
            it.ci?.let { ci -> fragment.getString(R.string.artifact_ci, listOfNotNull(ci.shortSha, ci.branch).joinToString(" · ")) } ?: fragment.getString(R.string.artifact_manual),
            "${it.packageName} · ${android.text.format.Formatter.formatShortFileSize(view.context, it.size)} · ${com.example.smartcard.ui.deployments.DeploymentText.time(it.createdAt)}",
            if (it.archivedAt != null) fragment.getString(R.string.backend_archived) else null).joinToString("\n")) }
        if (route == "artifacts" && s.developer) s.scope?.let { scope -> s.account?.let { com.example.smartcard.ui.ci.GithubBuildsBinding.bind(fragment, view, scope, it.id) } }
        adapter.submitList(rows)
        view.findViewById<View>(R.id.release_list).isVisible = !s.loading && s.error == null
        view.findViewById<TextView>(R.id.release_empty).apply {
            isVisible = rows.isEmpty() && !s.loading && s.error == null
            setText(if (s.query.isNotBlank() || s.filter != "all") R.string.live_no_matches else if (route == "requests") R.string.live_requests_empty else R.string.live_artifacts_empty)
        }
        view.findViewById<View>(R.id.release_create).apply { isVisible = s.developer; isEnabled = !s.loading && !s.busy }
        for ((id, filter) in listOf(R.id.release_filter_all to "all", R.id.release_filter_mine to "mine", R.id.release_filter_pending to "pending")) {
            // Checkable first: the first render can run before the click wiring.
            view.findViewById<MaterialButton>(id).apply { isCheckable = true; isChecked = s.filter == filter }
        }
    }
    private fun bindForm(view: View, vm: ReleaseFeatureViewModel) {
        // The draft stays on the back stack, so coming back from rollback keeps it.
        view.findViewById<View>(R.id.mode_rollback)?.setOnClickListener { host.navigate("rollback") }
        fun open(kind: String) {
            if (!vm.state.value.editable || fragment.childFragmentManager.findFragmentByTag("live-picker") != null) return
            LiveReleasePicker.create(kind, vm.state.value).show(fragment.childFragmentManager, "live-picker")
        }
        view.findViewById<View>(R.id.form_artifact).setOnClickListener { open("artifact") }
        view.findViewById<View>(R.id.form_approvers).setOnClickListener { open("approvers") }
        for ((field, input, kind) in listOf(Triple(R.id.form_environment, R.id.form_environment_input, "environment"), Triple(R.id.form_device, R.id.form_device_input, "device"))) {
            view.findViewById<View>(field).setOnClickListener { open(kind) }
            view.findViewById<TextInputLayout>(input).setEndIconOnClickListener { open(kind) }
        }
        view.findViewById<TextInputEditText>(R.id.form_reason).apply {
            setText(vm.state.value.draft.reason)
            filters = arrayOf(android.text.InputFilter.LengthFilter(4096))
            doAfterTextChanged { vm.reason(it.toString()) }
        }
        view.findViewById<View>(R.id.form_save).setOnClickListener { vm.save() }
        view.findViewById<View>(R.id.form_previous).setOnClickListener { vm.previousStep() }
        view.findViewById<View>(R.id.form_next).setOnClickListener { vm.nextStep() }
        view.findViewById<View>(R.id.form_submit).setOnClickListener {
            val expected=vm.confirmation(true) ?: return@setOnClickListener
            // As on the web: sending needs the Developer's card PIN.
            AppDialogs.pin(fragment,R.string.dev_send_title,reviewSummary(vm.state.value)+"\n\n"+fragment.getString(R.string.dev_send_card_note),R.string.form_submit){ pin -> vm.save(expected,pin) }
        }
    }
    private fun renderForm(view: View, s: ReleaseScreenState) {
        val c = s.catalog; val d = s.draft
        for((id,step) in listOf(R.id.form_step_artifact to RequestFormStep.ARTIFACT,R.id.form_step_target to RequestFormStep.TARGET,R.id.form_step_review to RequestFormStep.REVIEW))view.findViewById<View>(id).isVisible=s.formStep==step
        view.findViewById<TextView>(R.id.form_step_label).text=fragment.getString(R.string.dev_step,s.formStep.ordinal+1,fragment.getString(when(s.formStep){RequestFormStep.ARTIFACT->R.string.dev_artifact_step;RequestFormStep.TARGET->R.string.dev_target_step;RequestFormStep.REVIEW->R.string.dev_review_step}))
        view.findViewById<LinearProgressIndicator>(R.id.form_step_progress).apply {progress=s.formStep.ordinal+1;contentDescription=view.findViewById<TextView>(R.id.form_step_label).text}
        view.findViewById<TextView>(R.id.form_review_summary).text=reviewSummary(s)
        view.findViewById<View>(R.id.form_previous).apply {isVisible=s.formStep!=RequestFormStep.ARTIFACT;isEnabled=s.editable}
        view.findViewById<View>(R.id.form_next).apply {isVisible=s.formStep!=RequestFormStep.REVIEW;isEnabled=s.editable}
        view.findViewById<View>(R.id.form_save).apply {isVisible=s.formStep==RequestFormStep.REVIEW;isEnabled=s.editable}
        view.findViewById<View>(R.id.form_submit).apply {isVisible=s.formStep==RequestFormStep.REVIEW;isEnabled=s.editable&&c?.frozen==false}
        view.findViewById<TextView>(R.id.form_selection_error).apply {isVisible=s.error?.code in setOf("FORM_ARTIFACT","FORM_APPROVERS");text=s.error?.let { LiveUiText.error(context,it) }.orEmpty()}
        view.findViewById<TextInputLayout>(R.id.form_environment_input).error=if(s.error?.code=="FORM_ENVIRONMENT")fragment.getString(R.string.form_error_environment)else null
        view.findViewById<TextInputLayout>(R.id.form_device_input).error=if(s.error?.code=="FORM_DEVICE")fragment.getString(R.string.form_error_device)else null
        view.findViewById<TextView>(R.id.form_availability).apply {
            val missingDevice=d.environment!=null&&c?.devices?.none { it.environmentId==d.environment }==true
            val missingApprover=d.environment!=null&&c!=null&&c.members.count { it.id!=s.account?.id&&ProjectRole.APPROVER in it.roles }<(c.requiredApprovals[d.environment] ?: 0)
            isVisible=missingDevice||missingApprover
            setText(if(missingDevice)R.string.dev_missing_devices else R.string.dev_missing_approvers)
        }
        val apk = c?.artifacts?.find { it.id == d.artifact }
        view.findViewById<TextView>(R.id.form_artifact_title).text = apk?.packageName ?: fragment.getString(R.string.form_artifact_empty)
        view.findViewById<TextView>(R.id.form_artifact_sub).text = apk?.let { "${it.versionName} (${it.versionCode})\n${it.sha256}" } ?: fragment.getString(R.string.form_artifact_empty_sub)
        view.findViewById<TextView>(R.id.form_environment).text = c?.environments?.find { it.id == d.environment }?.name.orEmpty()
        view.findViewById<TextView>(R.id.form_device).text = c?.devices?.find { it.id == d.device }?.name.orEmpty()
        view.findViewById<TextView>(R.id.form_policy).text = c?.requiredApprovals?.get(d.environment)?.let { fragment.getString(R.string.form_policy_count, it) } ?: fragment.getString(R.string.form_policy_unselected)
        view.findViewById<TextView>(R.id.form_approvers_sub).text = fragment.getString(R.string.form_approvers_count, d.approvers.size, c?.requiredApprovals?.get(d.environment) ?: 0)
        view.findViewById<TextView>(R.id.form_approver_names).apply {
            isVisible = d.approvers.isNotEmpty()
            text = d.approvers.joinToString("\n") { id -> c?.members?.find { it.id == id }?.let { it.displayName ?: it.username } ?: id }
        }
        view.findViewById<TextInputEditText>(R.id.form_reason).apply {
            if (text.toString() != d.reason) setText(d.reason)
            isEnabled = s.editable
        }
        for (id in listOf(R.id.form_artifact, R.id.form_environment_input, R.id.form_device_input, R.id.form_approvers)) {
            view.findViewById<View>(id).isEnabled = s.editable && (id !in setOf(R.id.form_device_input, R.id.form_approvers) || d.environment != null)
        }
        view.findViewById<TextInputLayout>(R.id.form_reason_input).error = if (s.error?.code == "FORM_REASON" ||
            s.error?.fieldErrors?.keys?.any { it.endsWith("reason") } == true) fragment.getString(R.string.live_reason_required) else null
        view.findViewById<View>(R.id.form_save).isEnabled = s.editable
    }
    private fun bindDetail(view: View, vm: ReleaseFeatureViewModel) {
        view.findViewById<View>(R.id.detail_prepare_deployment).setOnClickListener {
            vm.state.value.detail?.let { row -> host.navigate("prepare", Bundle().apply { putString("request_id", row.id) }) }
        }
        for ((id, route) in listOf(R.id.detail_compare to "comparison", R.id.detail_approve to "comparison", R.id.detail_verify to "verification",
            R.id.detail_group to "approval_group", R.id.detail_approval_revoke to "approval_group")) {
            view.findViewById<View>(id).setOnClickListener {
                vm.state.value.detail?.let { row -> host.navigate(route, Bundle().apply { putString("request_id", row.id) }) }
            }
        }
        view.findViewById<View>(R.id.detail_edit).setOnClickListener {
            vm.state.value.detail?.let { row ->
                if(row.action=="ROLLBACK")host.navigate("rollback",Bundle().apply {putString("deployment_id",row.targetDeploymentId);putString("device_id",row.deviceId)})
                else host.navigate("request_form", Bundle().apply { putString("request_id", row.id) })
            }
        }
        for ((id, action) in listOf(R.id.detail_submit to "submit", R.id.detail_withdraw to "withdraw", R.id.detail_reject to "reject", R.id.detail_resubmit to "resubmit")) {
            view.findViewById<TextView>(id).setOnClickListener { button ->
                val snapshot=vm.state.value
                val row = snapshot.detail ?: return@setOnClickListener
                if (vm.state.value.uncertain) { vm.reload(); return@setOnClickListener }
                if (action == "reject") {
                    val input = fragment.layoutInflater.inflate(R.layout.dialog_release_reason, null) as TextInputLayout
                    val dialog = MaterialAlertDialogBuilder(fragment.requireContext()).setTitle((button as TextView).text)
                        .setView(input).setNegativeButton(R.string.picker_cancel, null).setPositiveButton(R.string.picker_apply, null).create()
                    dialog.setOnShowListener { dialog.getButton(android.app.AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                        val reason = input.editText!!.text.toString().trim()
                        if (reason.isBlank() || reason.length > 4096) input.error = fragment.getString(R.string.live_reason_required)
                        else { dialog.dismiss(); vm.act(action, reason, row, snapshot.scope) }
                    } }; ModalHost.show(fragment,dialog){input.editText?.text?.clear()}
                } else if (action in setOf("submit","resubmit"))
                    AppDialogs.pin(fragment, if (action == "submit") R.string.form_submit else R.string.detail_resubmit,
                        actionSummary(vm.state.value,row,action)+"\n\n"+fragment.getString(R.string.dev_send_card_note), if (action == "submit") R.string.form_submit else R.string.detail_resubmit) { pin ->
                        vm.act(action,expected=row,expectedScope=snapshot.scope,pin=pin)
                    }
                else MaterialAlertDialogBuilder(fragment.requireContext()).setTitle((button as TextView).text)
                    .setMessage(actionSummary(vm.state.value,row,action))
                    .setNegativeButton(R.string.picker_cancel, null).setPositiveButton(button.text) { _, _ -> vm.act(action,expected=row,expectedScope=snapshot.scope) }.showForView(fragment)
            }
        }
    }
    private fun renderDetail(view: View, s: ReleaseScreenState) {
        val row = s.detail
        view.findViewById<View>(R.id.release_detail_content).isVisible = row != null && s.catalog != null && !s.loading
        if (row == null) return
        val c = s.catalog; val apk = c?.artifacts?.find { it.id == row.artifactId }
        fun set(id: Int, value: String) { view.findViewById<TextView>(id).text = value }
        set(R.id.detail_status, ReleaseText.status(view.context, row.status))
        com.example.smartcard.ui.common.StatusBadge.apply(view.findViewById(R.id.detail_status), row.status)
        set(R.id.detail_app, apk?.packageName ?: row.artifactId)
        set(R.id.detail_version, apk?.let { "${it.versionName} (${it.versionCode})" }.orEmpty())
        set(R.id.detail_revision, fragment.getString(R.string.request_revision_short, row.revision))
        set(R.id.detail_target, fragment.getString(R.string.live_release_target, c?.environments?.find { it.id == row.environmentId }?.name ?: row.environmentId, c?.devices?.find { it.id == row.deviceId }?.let { "${it.name} · ${it.serial}" } ?: row.deviceId))
        fun name(id: String) = c?.members?.find { it.id == id }?.let { it.displayName ?: it.username } ?: id
        set(R.id.detail_requester, fragment.getString(R.string.live_release_people, name(row.requesterId), row.approverIds.joinToString { name(it) }))
        set(R.id.detail_reason, if(row.action=="ROLLBACK")rollbackDescription(s,row)+"\n\n"+row.reason else row.reason)
        view.findViewById<TextView>(R.id.detail_edit).setText(if(row.action=="ROLLBACK")R.string.dev_recreate_rollback else R.string.detail_edit)
        set(R.id.detail_hash, apk?.let { fragment.getString(R.string.request_apk_hash, it.sha256) }.orEmpty())
        set(R.id.detail_review_progress, if (row.requiredCount == null) fragment.getString(R.string.live_group_not_started)
            else fragment.getString(R.string.live_group_progress, row.signedCount ?: 0, row.requiredCount,
                fragment.getString(if (row.effective == true) R.string.live_group_effective else R.string.live_group_ineffective)))
        val account = s.account ?: return
        view.findViewById<View>(R.id.detail_prepare_deployment).apply {
            isVisible = account.hasRole(row.projectId, ProjectRole.APPROVER) && row.status == "APPROVED"
            isEnabled = !s.busy && !s.loading && c?.frozen == false
        }
        view.findViewById<View>(R.id.detail_approve).apply {
            isVisible = SigningRules.assigned(row, account) && row.status in setOf("PENDING_APPROVAL", "PARTIALLY_APPROVED") && account.id !in row.signedApproverIds
            isEnabled = !s.busy && !row.invalidated && c?.frozen == false
        }
        view.findViewById<View>(R.id.detail_approval_revoke).isVisible = SigningRules.assigned(row, account) && account.id in row.signedApproverIds
        val actions = mapOf(R.id.detail_edit to (ReleaseActions.editable(row,account)||row.action=="ROLLBACK"&&s.developer&&!s.rollbackReady&&s.rollbackSnapshot?.rollbackTargets(row.deviceId)?.any { it.id==row.targetDeploymentId }==true),
            R.id.detail_submit to ReleaseActions.submittable(row, account), R.id.detail_withdraw to ReleaseActions.withdrawable(row, account),
            R.id.detail_reject to ReleaseActions.rejectable(row, account), R.id.detail_resubmit to ReleaseActions.resubmittable(row, account))
        actions.forEach { (id, allowed) -> view.findViewById<View>(id).apply {
            isVisible = allowed
            isEnabled = !s.busy && !s.conflict && !s.uncertain && (id !in setOf(R.id.detail_submit, R.id.detail_resubmit) || c?.frozen == false) && (id !in setOf(R.id.detail_submit,R.id.detail_resubmit)||s.rollbackReady)
        } }
    }
    private fun reviewSummary(s:ReleaseScreenState):String {
        val c=s.catalog;val d=s.draft;val apk=c?.artifacts?.find { it.id==d.artifact }
        return fragment.getString(R.string.dev_review_body,s.projectName,apk?.packageName ?: "—",apk?.let { "${it.versionName} (${it.versionCode})" } ?: "—",
            c?.environments?.find { it.id==d.environment }?.name ?: "—",c?.devices?.find { it.id==d.device }?.let { "${it.name} · ${it.serial}" } ?: "—",
            d.approvers.joinToString { id->c?.members?.find { it.id==id }?.let { it.displayName ?: it.username } ?: id },d.reason)
    }
    private fun pendingDescription(s:ReleaseScreenState):String {
        val pending=s.pendingWrite ?: return ""
        return pending.draft?.let { draft->reviewSummary(s.copy(draft=RequestFields(draft.artifactId,draft.environmentId,draft.deviceId,draft.approverIds,draft.reason))) }
            ?: pending.hash?.let { fragment.getString(R.string.dev_retry_apk,it) }
            ?: fragment.getString(R.string.dev_retry_request,pending.requestId.orEmpty(),fragment.getString(when(pending.action){"submit"->R.string.form_submit;"withdraw"->R.string.detail_withdraw;"resubmit"->R.string.detail_resubmit;else->R.string.detail_reject}),pending.revision?.toString() ?: "—")
    }
    private fun rollbackDescription(s:ReleaseScreenState,row:ReleaseRequest):String {
        val snapshot=s.rollbackSnapshot
        if(snapshot==null)return fragment.getString(R.string.dev_rollback_review_missing)
        fun version(id:String?)=snapshot.history.deployments.find { it.id==id }?.let { snapshot.artifact(it) }?.let { "${it.packageName} · ${it.versionName} (${it.versionCode})" } ?: "—"
        val text=fragment.getString(R.string.dev_rollback_versions,version(snapshot.devices[row.deviceId]?.currentId),version(row.targetDeploymentId))
        return if(s.rollbackReady)text else text+"\n\n"+fragment.getString(R.string.dev_rollback_stale)
    }
    private fun actionSummary(s:ReleaseScreenState,row:ReleaseRequest,action:String):String {
        val c=s.catalog
        val summary=fragment.getString(R.string.dev_action_summary,row.releaseId,row.revision,c?.artifacts?.find { it.id==row.artifactId }?.let { "${it.packageName} · ${it.versionName}" } ?: row.artifactId,
            c?.devices?.find { it.id==row.deviceId }?.name ?: row.deviceId,row.approverIds.joinToString { id->c?.members?.find { it.id==id }?.let { it.displayName ?: it.username } ?: id })
        return summary+(if(row.action=="ROLLBACK")"\n\n"+rollbackDescription(s,row)else "")+when(action){"withdraw"->"\n\n"+fragment.getString(R.string.dev_withdraw_note);"resubmit"->"\n\n"+fragment.getString(R.string.dev_resubmit_note);else->""}
    }
    private fun renderUpload(view: View, s: ReleaseScreenState) {
        view.findViewById<TextView>(R.id.upload_file_name).text = s.upload?.name ?: fragment.getString(R.string.flow_no_file)
        view.findViewById<TextView>(R.id.upload_file_size).text = s.upload?.let { fragment.getString(R.string.live_file_metadata, it.name, it.size, it.sha256) }.orEmpty()
        view.findViewById<TextView>(R.id.upload_file_state).setText(when {
            s.busy -> R.string.live_upload_busy
            s.uploaded != null -> R.string.live_upload_done
            else -> R.string.flow_file_not_uploaded
        })
        val transfer=s.transfer
        view.findViewById<LinearProgressIndicator>(R.id.upload_transfer).apply {isVisible=s.busy&&transfer!=null;progress=transfer?.percent ?: 0}
        view.findViewById<TextView>(R.id.upload_transfer_label).apply {isVisible=s.busy&&transfer!=null;text=transfer?.let { fragment.getString(R.string.dev_upload_progress,it.percent,it.sent,it.total) }.orEmpty()}
        view.findViewById<TextView>(R.id.upload_result).apply {isVisible=s.uploaded!=null;text=s.uploaded?.let { fragment.getString(R.string.dev_upload_result,fragment.getString(if(s.duplicateUpload)R.string.dev_upload_existing else R.string.dev_upload_registered),it.packageName,it.versionName,it.versionCode,it.size) }.orEmpty()}
        view.findViewById<View>(R.id.upload_create_request).apply {isVisible=s.uploaded!=null;isEnabled=s.developer&&!s.busy}
        view.findViewById<View>(R.id.upload_choose).isEnabled = s.developer && !s.busy && !s.uncertain
        view.findViewById<View>(R.id.upload_submit).isEnabled = s.developer && !s.busy && !s.loading && !s.uncertain && s.upload != null && s.uploaded == null
    }
}
