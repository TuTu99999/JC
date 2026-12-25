package com.example.smartcard.ui.approvals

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
import com.example.smartcard.domain.model.*
import com.example.smartcard.ui.common.LiveUiText
import com.example.smartcard.ui.common.AppDialogs
import com.example.smartcard.ui.common.ActionSheet
import com.example.smartcard.ui.common.AppGuides
import com.example.smartcard.ui.common.GuideTopic
import com.example.smartcard.core.permissions.RoleUiPolicy
import com.example.smartcard.ui.releases.*
import com.google.android.material.button.MaterialButton
import com.google.android.material.checkbox.MaterialCheckBox
import com.google.android.material.textfield.TextInputEditText
import kotlinx.coroutines.launch
import java.text.DateFormat
import java.util.Date

class LiveApprovalController(private val fragment: Fragment, private val route: String) {
    private val native = NativeCardBinding(fragment, route)
    private var technical = false
    private var permissions = false
    companion object { val routes = setOf("comparison", "sign", "verification", "approval_group", "card", "card_auth") }
    private val host get() = fragment.requireActivity() as MainActivity
    private val requestId get() = fragment.arguments?.getString("request_id")
    private val revokeId get() = fragment.arguments?.getString("approval_id")
    private fun go(route: String, approvalId: String? = null) {
        host.navigate(route, Bundle().apply {
            requestId?.let { putString("request_id", it) }
            approvalId?.let { putString("approval_id", it); putString("decision", "revoke") }
        })
    }
    fun bind(view: View) {
        val container = (host.application as ReleasePassApplication).container
        val vm = ViewModelProvider(fragment, container.approvalFactory(route, requestId, revokeId))[ApprovalViewModel::class.java]
        native.bind(view, vm)
        view.findViewById<View>(R.id.approval_technical_toggle).setOnClickListener { technical = !technical; vm.presentationChanged() }
        view.findViewById<View>(R.id.approval_permissions_toggle).setOnClickListener { permissions = !permissions; vm.presentationChanged() }

        var currentRows = emptyList<ReleaseRow>()
        val adapter = ReleaseRowAdapter { id ->
            val ui = vm.state.value
            val approval = ui.review?.approvals?.find { "approval:${it.id}" == id }
            if (approval != null && ui.account != null && SigningRules.canRevoke(ui.review, ui.account, approval)) {
                AppDialogs.confirm(fragment, R.string.approval_revoke, approval.id, R.string.approval_revoke, destructive = true) { go("sign", approval.id) }
            } else currentRows.find { it.id == id }?.let { row ->
                (fragment.requireContext().getSystemService(ClipboardManager::class.java)).setPrimaryClip(ClipData.newPlainText(row.title, row.title + "\n" + row.body))
            }
        }
        view.findViewById<RecyclerView>(R.id.approval_rows).adapter = adapter
        view.findViewById<View>(R.id.approval_backend_complete).setOnClickListener { com.example.smartcard.ui.backend.LiveBackendToolsController.open(host,BackendTool.DECISION_COMPLETE,vm.state.value.challenge?.id) }
        view.findViewById<View>(R.id.approval_connection).setOnClickListener { host.navigate("connection") }
        view.findViewById<View>(R.id.approval_reload).setOnClickListener { vm.reload() }
        val topic = if (route in setOf("card", "card_auth")) GuideTopic.PIN else GuideTopic.APPROVAL
        view.findViewById<View>(R.id.approval_help).setOnClickListener { AppGuides.show(fragment, topic) }
        view.findViewById<View>(R.id.approval_error_help).setOnClickListener {
            val ui = vm.state.value
            AppGuides.show(fragment, if (ui.uncertain) GuideTopic.RECOVERY else GuideTopic.forError(ui.error?.code, topic))
        }
        view.findViewById<MaterialCheckBox>(R.id.approval_ack).setOnCheckedChangeListener { _, checked -> vm.acknowledge(checked) }
        view.findViewById<MaterialCheckBox>(R.id.approval_consent).setOnCheckedChangeListener { _, checked -> vm.consent(checked) }
        view.findViewById<View>(R.id.approval_continue).setOnClickListener { go("sign") }
        view.findViewById<View>(R.id.approval_open_compare).setOnClickListener { go("comparison") }
        view.findViewById<View>(R.id.approval_deploy).setOnClickListener { go("prepare") }
        view.findViewById<View>(R.id.approval_open_verify).setOnClickListener { go("verification") }
        view.findViewById<View>(R.id.approval_open_request).setOnClickListener { go("request_detail") }
        view.findViewById<View>(R.id.approval_card_select).setOnClickListener {
            val ui = vm.state.value
            if (ui.busy || ui.challenge != null || ui.creationUnknown || ui.attempted) return@setOnClickListener
            val cards = ui.cards.filter { it.status == "ACTIVE" }
            if (cards.isEmpty()) { AppGuides.show(fragment, GuideTopic.CONNECTION); return@setOnClickListener }
            ActionSheet.show(fragment, R.string.approval_card_select, cards.map {
                ReleaseRow(it.id, it.id, fragment.getString(R.string.modal_card_choice, it.keyVersion, it.counter), it.id == ui.cardId)
            }, valid = { vm.state.value.scope == ui.scope && !vm.state.value.busy }) { id -> vm.selectCard(id) }
        }
        view.findViewById<TextInputEditText>(R.id.approval_revoke_reason).apply { setText(vm.state.value.revocationReason); doAfterTextChanged { vm.reason(it.toString()) } }
        view.findViewById<View>(R.id.approval_auth_submit).setOnClickListener {
            val snapshot = vm.state.value
            AppDialogs.pin(fragment, R.string.approval_bridge_authenticate, fragment.getString(R.string.modal_auth_body)) { pin ->
                if (vm.state.value.scope == snapshot.scope && vm.state.value.bridge.cardId == snapshot.bridge.cardId && vm.state.value.bridge.connectionEpoch == snapshot.bridge.connectionEpoch) vm.verifyPin(pin)
            }
        }
        view.findViewById<View>(R.id.approval_prepare).setOnClickListener { vm.prepare() }
        view.findViewById<View>(R.id.approval_sign).setOnClickListener {
            val snapshot = vm.state.value; val confirmation = vm.signingConfirmation() ?: return@setOnClickListener; val challenge = confirmation.challenge
            val review = snapshot.review ?: return@setOnClickListener
            if (snapshot.busy || snapshot.attempted || !snapshot.consent || snapshot.expired) return@setOnClickListener
            val revocation = challenge.action == "REVOKE_APPROVAL"
            val body = if (revocation) fragment.getString(R.string.modal_revoke_body, review.request.releaseId, challenge.cardId, review.request.deviceId)
                else fragment.getString(R.string.modal_sign_body, review.request.releaseId, review.comparison.proposed.versionName,
                    challenge.cardId, time(challenge.approvalExpiresAt ?: challenge.expiresAt), review.request.deviceId)
            AppDialogs.pin(fragment, if (revocation) R.string.approval_revoke else R.string.modal_sign_title, body, R.string.approval_sign_now) { pin ->
                if (vm.state.value.scope == snapshot.scope && vm.state.value.challenge == challenge) vm.sign(pin, confirmation)
            }
        }
        view.findViewById<View>(R.id.approval_result).setOnClickListener { vm.checkRecorded() }
        fragment.viewLifecycleOwner.lifecycle.addObserver(object : DefaultLifecycleObserver {
            override fun onDestroy(owner: LifecycleOwner) { view.findViewById<RecyclerView>(R.id.approval_rows).adapter = null }
        })
        fragment.viewLifecycleOwner.lifecycleScope.launch {
            fragment.viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED) { vm.state.collect { ui ->
                view.findViewById<View>(R.id.approval_loading).isVisible = ui.loading || ui.busy
                view.findViewById<View>(R.id.approval_help).isEnabled = !ui.busy
                view.findViewById<View>(R.id.approval_error_help).apply { isVisible = ui.error != null || ui.uncertain; isEnabled = !ui.busy }
                view.findViewById<TextView>(R.id.approval_error).apply {
                    isVisible = ui.error != null || ui.uncertain || ui.recorded != null || ui.expired || ui.review?.frozen == true
                    setTextColor(androidx.core.content.ContextCompat.getColor(context, if (ui.recorded != null) R.color.rp_teal else if (ui.uncertain) R.color.rp_amber else R.color.rp_red))
                    text = when {
                        ui.recorded != null -> if (ui.challenge?.action == "REVOKE_APPROVAL") fragment.getString(R.string.p6_revoked)
                            else if (!ui.progressConfirmed) fragment.getString(R.string.p6_progress_pending)
                            else fragment.getString(R.string.p6_recorded, ui.review?.group?.signed ?: ui.review?.request?.signedCount ?: 1, ui.review?.group?.required ?: ui.review?.request?.requiredCount ?: 1)
                        ui.uncertain -> fragment.getString(R.string.approval_pending)
                        ui.error != null -> LiveUiText.error(context, ui.error) + (ui.error.correlationId?.let { "\n" + fragment.getString(R.string.live_correlation, it) } ?: "")
                        ui.expired -> fragment.getString(R.string.approval_expired)
                        ui.review?.frozen == true -> fragment.getString(R.string.live_project_frozen)
                        else -> ""
                    }
                }
                view.findViewById<MaterialButton>(R.id.approval_reload).apply {
                    isEnabled = !ui.busy && !ui.loading
                    setText(when { ui.attempted -> R.string.approval_check_result; ui.creationUnknown -> R.string.live_retry_operation; else -> R.string.live_reload })
                }
                view.findViewById<View>(R.id.approval_content).isVisible = !ui.loading && ui.scope != null &&
                    (ui.review != null || ui.verification != null || route in setOf("card", "card_auth"))
                val rows = render(view, ui)
                native.render(view, ui)
                currentRows = rows; adapter.submitList(rows)
            } }
        }
    }
    private fun render(view: View, ui: ApprovalState): List<ReleaseRow> {
        fun str(id: Int) = fragment.getString(id)
        fun set(id: Int, value: String) { view.findViewById<TextView>(id).text = value }
        view.findViewById<View>(R.id.approval_backend_complete).apply { isVisible=route=="sign"&&ui.uncertain&&ui.recorded==null&&ui.challenge?.nativeDescriptorHex==null;isEnabled=!ui.busy&&!ui.loading }
        val review = ui.review
        val hasTechnical = review != null || ui.verification != null || ui.cards.isNotEmpty()
        view.findViewById<MaterialButton>(R.id.approval_technical_toggle).apply {
            isVisible = hasTechnical; setText(if (technical) R.string.p6_hide_technical else R.string.p6_technical)
        }
        view.findViewById<MaterialButton>(R.id.approval_permissions_toggle).apply {
            isVisible = route == "comparison" && review?.comparison?.let { it.added.isNotEmpty() || it.removed.isNotEmpty() } == true
            text = fragment.getString(if (permissions) R.string.p6_permissions_hide else R.string.p6_permissions_show, review?.comparison?.added?.size ?: 0, review?.comparison?.removed?.size ?: 0)
        }
        view.findViewById<TextView>(R.id.approval_technical).apply {
            isVisible = technical && hasTechnical
            text = buildString {
                review?.comparison?.let { c ->
                    append(fragment.getString(R.string.p6_artifact_technical, c.proposed.sha256, c.proposed.certificateSha256, c.baseDeploymentId ?: "—", c.version))
                    c.baseline?.let { append("\n\n").append(fragment.getString(R.string.p6_baseline_technical, it.sha256, it.certificateSha256)) }
                }
                ui.cards.find { it.id == ui.cardId }?.let { append("\n\n").append(fragment.getString(R.string.approval_counter_fingerprint, it.keyVersion, it.counter, it.fingerprint)) }
                ui.challenge?.let { append("\n\n").append(fragment.getString(R.string.approval_descriptor_metadata, it.id, it.descriptorHash, time(it.expiresAt))).append("\n").append(it.descriptor)
                    it.nativeDescriptorHex?.let { hex -> append("\n").append(hex) } }
                ui.verification?.evidence?.forEach { e -> append("\n\n${e.descriptorHash}\n${e.artifactHash}\n${e.fingerprint}\nv${e.keyVersion} · ${e.counter}\n${e.signature}\n${e.descriptor}") }
            }
        }
        view.findViewById<View>(R.id.approval_deploy).apply {
            isVisible = requestId != null && ui.scope?.let { ui.account?.let { actor -> actor.hasRole(it.projectId, ProjectRole.APPROVER) } } == true && (route in setOf("verification", "approval_group") || route == "sign" && ui.recorded != null && (review?.group?.effective == true || review?.request?.effective == true))
            isEnabled = !ui.loading && !ui.busy
        }
        val showCard = route in setOf("card", "card_auth", "sign")
        set(R.id.approval_summary, when (route) {
            "comparison" -> str(R.string.approval_compare)
            "verification" -> str(if (ui.verification?.canDeploy == true && ui.verification.checks.all { it.ok }) R.string.approval_deploy_allowed else R.string.approval_deploy_denied)
            "approval_group" -> review?.group?.let { "${it.signed}/${it.required} · ${str(if (it.effective) R.string.approval_effective else R.string.approval_ineffective)}" } ?: str(R.string.approval_group_empty)
            "sign" -> str(when { ui.recorded != null -> R.string.p6_result; ui.attempted -> R.string.p6_reconcile; ui.challenge != null -> R.string.p6_check_descriptor; else -> if (revokeId != null) R.string.approval_revoke else R.string.detail_sign })
            else -> str(R.string.approval_card_registry)
        })
        set(R.id.approval_metadata, when {
            review != null -> fragment.getString(R.string.p6_review_summary, review.comparison.proposed.packageName, review.comparison.proposed.versionName,
                review.request.releaseId, review.request.revision, review.request.deviceId, review.request.requesterId, review.request.reason)
            ui.verification != null -> fragment.getString(R.string.approval_checked_at, time(ui.verification.checkedAt))
            else -> ui.account?.username.orEmpty()
        })
        view.findViewById<View>(R.id.approval_ack).isVisible = route == "comparison"
        val comparison = review?.comparison?.takeIf { route == "comparison" }
        view.findViewById<TextView>(R.id.approval_provenance).apply {
            isVisible = comparison != null
            text = comparison?.let { c -> provenance(c.baseline, c.proposed) }.orEmpty()
        }
        val github = comparison?.let { CiProvenance.compareUrl(it.baseline?.ci, it.proposed.ci) }
        view.findViewById<View>(R.id.approval_open_github).apply {
            isVisible = github != null
            setOnClickListener { github?.let { url -> runCatching { fragment.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url))) } } }
        }
        view.findViewById<MaterialCheckBox>(R.id.approval_ack).apply {
            isChecked = ui.acknowledged; isEnabled = review?.comparison?.policyAllowsSigning == true && !ui.busy
        }
        view.findViewById<MaterialButton>(R.id.approval_continue).apply {
            isVisible = route == "comparison" && review != null && ui.account != null && SigningRules.canSign(review, ui.account)
            isEnabled = ui.acknowledged && !ui.busy
            alpha = if (isEnabled) 1f else .45f
        }
        view.findViewById<View>(R.id.approval_sign_section).isVisible = showCard
        view.findViewById<View>(R.id.approval_open_quota).isVisible = false
        view.findViewById<View>(R.id.approval_open_compare).isVisible = requestId != null && route != "comparison"
        view.findViewById<View>(R.id.approval_open_verify).isVisible = requestId != null && route != "verification"
        view.findViewById<View>(R.id.approval_open_request).isVisible = requestId != null
        if (showCard) renderCard(view, ui)
        return when (route) {
            "comparison" -> review?.comparison?.let { c ->
                listOf(ReleaseRow("baseline", str(R.string.approval_baseline), c.baseline?.let(::artifact) ?: str(R.string.approval_no_baseline)),
                    ReleaseRow("proposed", str(R.string.approval_proposed), artifact(c.proposed))) +
                    c.warnings.map { ReleaseRow("warning:$it", str(R.string.approval_warning), if (it == "PERMISSIONS_ADDED") str(R.string.p6_new_permissions) else it) } +
                    (if (permissions) c.added.map { ReleaseRow("added:$it", str(R.string.approval_added), it) } + c.removed.map { ReleaseRow("removed:$it", str(R.string.approval_removed), it) } else emptyList())
            }.orEmpty()
            "approval_group" -> review?.let { r ->
                r.request.approverIds.map { user ->
                    val approval = r.approvals.lastOrNull { it.approverId == user && it.revision == r.request.revision }
                    ReleaseRow(approval?.let { "approval:${it.id}" } ?: "member:$user", user,
                        approval?.let { "${it.status} · ${time(it.expiresAt)}\n${it.id}\n${it.reasons.joinToString(" · ")}" } ?: str(R.string.live_release_pending))
                }
            }.orEmpty()
            "verification" -> ui.verification?.let { result ->
                result.checks.map { check -> ReleaseRow("check:${check.name}", checkLabel(check.name),
                    str(if (check.ok) R.string.approval_check_ok else R.string.approval_check_failed) + (check.reason?.let { "\n$it" } ?: "")) }
            }.orEmpty()
            "card", "card_auth" -> ui.nativeCard?.takeIf { ui.bridge.authenticated && ProjectRole.APPROVER in RoleUiPolicy.roles(ui.account, ui.scope?.projectId) }?.let { card ->
                listOf(ReleaseRow("native:profile", str(R.string.account_profile_title), "${card.profile.displayName}\n${card.profile.employeeCode}\n${card.profile.email}\n${card.profile.department}\n${card.profile.jobTitle}"),
                    ReleaseRow("native:storage", str(R.string.title_receipts), "${card.receiptCount}/${card.receiptCapacity}"))
            }.orEmpty()
            else -> emptyList()
        }
    }
    private fun renderCard(view: View, ui: ApprovalState) {
        val approver = ProjectRole.APPROVER in RoleUiPolicy.roles(ui.account, ui.scope?.projectId)
        val card = ui.cards.find { it.id == ui.cardId }
        view.findViewById<View>(R.id.approval_card_select).isVisible = approver
        view.findViewById<View>(R.id.approval_card_details).isVisible = approver
        view.findViewById<TextView>(R.id.approval_card_details).text = card?.let {
            "${it.id}\n" + fragment.getString(if (it.status == "ACTIVE") R.string.card_status_active_short else R.string.card_status_inactive_short) +
                " · PIN " + fragment.getString(when (it.pinStatus) { "BLOCKED" -> R.string.card_pin_blocked_short; "EXPIRING" -> R.string.card_pin_expiring_short; "EXPIRED" -> R.string.card_pin_expired_short; else -> R.string.card_pin_valid_short })
        } ?: fragment.getString(R.string.approval_card_empty)
        view.findViewById<MaterialButton>(R.id.approval_card_select).isEnabled = !ui.busy && ui.challenge == null && !ui.creationUnknown && !ui.attempted
        view.findViewById<View>(R.id.approval_auth_section).isVisible = approver && ui.bridge.connected && !ui.bridge.authenticated
        view.findViewById<TextView>(R.id.approval_bridge_status).setText(when {
            ui.bridge.pinRetries == 0 || card?.pinStatus == "BLOCKED" -> R.string.p6_pin_blocked
            card?.status == "REVOKED" -> R.string.p6_card_revoked
            ui.bridge.authenticated && ui.bridge.ownerId == ui.account?.id -> R.string.approval_bridge_ready
            ui.bridge.connected && ui.bridge.ownerId == null -> R.string.card_not_enrolled
            ui.bridge.connected && ui.bridge.ownerId != ui.account?.id -> R.string.native_card_mismatch
            ui.bridge.connected -> R.string.approval_bridge_unverified
            else -> R.string.approval_bridge_disconnected
        })
        view.findViewById<TextView>(R.id.approval_pin_retries).apply {
            isVisible = ui.bridge.connected && ui.bridge.ownerId == ui.account?.id && ui.bridge.pinRetries != null
            text = ui.bridge.pinRetries?.let { fragment.getString(R.string.p6_pin_retries, it) }.orEmpty()
        }
        // Bridge address only matters while the card is not reachable.
        view.findViewById<View>(R.id.approval_connection).apply { isEnabled = !ui.busy; isVisible = !ui.bridge.connected }
        view.findViewById<View>(R.id.approval_auth_submit).isEnabled = !ui.busy && ui.bridge.connected &&
            ui.bridge.ownerId == ui.account?.id && ui.bridge.cardId != null && card?.status == "ACTIVE" &&
            card.id == ui.bridge.cardId && ui.bridge.pinRetries != 0 && card.pinStatus != "BLOCKED" && ui.error?.code != "CARD_BLOCKED"
        val signing = route == "sign"
        for (id in listOf(R.id.approval_prepare, R.id.approval_cost)) view.findViewById<View>(id).isVisible = signing
        (view.findViewById<TextInputEditText>(R.id.approval_revoke_reason).parent.parent as View).isVisible = signing && revokeId != null
        view.findViewById<TextInputEditText>(R.id.approval_revoke_reason).isEnabled = !ui.busy && ui.challenge == null && !ui.creationUnknown && !ui.attempted
        val challenge = ui.challenge
        view.findViewById<TextView>(R.id.approval_cost).text = ui.nativeCard?.let {
            fragment.getString(R.string.p6_summary_result, fragment.getString(R.string.approval_cost),
                "${it.receiptCount}/${it.receiptCapacity}")
        } ?: fragment.getString(R.string.approval_cost)
        view.findViewById<MaterialButton>(R.id.approval_prepare).apply {
            isEnabled = signing && !ui.busy && !ui.loading && ui.bridge.authenticated && card != null && ui.bridge.cardId == card.id && ui.bridge.ownerId == ui.account?.id && !ui.attempted && !ui.creationUnknown &&
                (challenge == null || ui.expired) && (revokeId != null || ui.acknowledged && ui.review?.let { ui.account?.let { account -> SigningRules.canSign(it, account) } } == true) &&
                ui.bridge.unlimitedSigning
            alpha = if (isEnabled) 1f else .45f
        }
        view.findViewById<TextView>(R.id.approval_descriptor).apply {
            isVisible = signing && challenge != null
            text = challenge?.let { fragment.getString(R.string.p6_descriptor_summary,
                fragment.getString(if (it.action == "REVOKE_APPROVAL") R.string.approval_revoke else if (reviewAction(ui) == "ROLLBACK") R.string.deploy_live_rollback else R.string.detail_sign),
                ui.review?.comparison?.proposed?.versionName.orEmpty(), ui.review?.request?.deviceId.orEmpty(), it.requestId, it.revision,
                it.cardId, time(it.expiresAt), it.approvalExpiresAt?.let(::time) ?: "—") }.orEmpty()
        }
        for (id in listOf(R.id.approval_consent, R.id.approval_sign)) view.findViewById<View>(id).isVisible = signing && challenge != null
        view.findViewById<MaterialCheckBox>(R.id.approval_consent).apply {
            isChecked = ui.consent; isEnabled = !ui.busy && !ui.attempted && !ui.expired && ui.bridge.authenticated && ui.bridge.cardId == challenge?.cardId && challenge?.let { SigningCardRules.ready(ui.nativeCard, it) } == true
        }
        view.findViewById<MaterialButton>(R.id.approval_sign).apply {
            isEnabled = !ui.busy && !ui.attempted && !ui.expired && ui.consent && ui.bridge.authenticated
            alpha = if (isEnabled) 1f else .45f
        }
        view.findViewById<View>(R.id.approval_result).apply { isVisible = signing && ui.attempted; isEnabled = !ui.busy }
    }
    private fun reviewAction(ui: ApprovalState) = ui.review?.request?.action
    private fun provenance(baseline: Artifact?, proposed: Artifact): String {
        fun line(ci: CiProvenance?) = ci?.let { listOfNotNull(it.shortSha, it.branch, it.actor, "#${it.runNumber}").joinToString(" · ") }
            ?: fragment.getString(R.string.approval_provenance_manual)
        val to = proposed.ci
        return buildString {
            append(fragment.getString(R.string.approval_provenance_title))
            append("\n").append(fragment.getString(R.string.approval_baseline)).append(": ").append(baseline?.let { line(it.ci) } ?: "—")
            append("\n").append(fragment.getString(R.string.approval_proposed)).append(": ").append(line(to))
            to?.commitMessage?.let { append("\n").append(it) }
            if (to == null) append("\n").append(fragment.getString(R.string.approval_provenance_manual_warning))
        }
    }
    private fun artifact(a: Artifact) = "${a.packageName}\n${a.versionName} (${a.versionCode})\n${a.size} byte · SDK ${a.minSdk ?: "—"} / ${a.targetSdk ?: "—"}"
    private fun time(epoch: Long) = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.MEDIUM).format(Date(epoch * 1000))
    private fun checkLabel(name: String) = fragment.getString(when (name) {
        "signature_valid" -> R.string.approval_signature_valid
        "descriptor_matches_request" -> R.string.approval_descriptor_valid
        "artifact_hash_valid" -> R.string.approval_hash_valid
        "quorum_met" -> R.string.approval_quorum_valid
        "card_key_pin_valid" -> R.string.approval_card_valid
        "approval_status" -> R.string.approval_status_valid
        else -> R.string.approval_project_valid
    })
}
