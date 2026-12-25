package com.example.smartcard.ui.ci

import android.content.Intent
import android.net.Uri
import android.view.View
import androidx.appcompat.app.AlertDialog
import android.widget.TextView
import androidx.core.view.isVisible
import androidx.fragment.app.Fragment
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.example.smartcard.R
import com.example.smartcard.domain.model.CiLink
import com.example.smartcard.domain.model.ProjectScope
import com.example.smartcard.ui.common.ActionSheet
import com.example.smartcard.ui.common.AppDialogs
import com.example.smartcard.ui.common.ModalHost
import com.example.smartcard.ui.releases.ReleaseRow
import com.example.smartcard.ui.common.LiveUiText
import com.example.smartcard.ui.deployments.DeploymentText
import com.google.android.material.button.MaterialButton
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import kotlinx.coroutines.launch

/** The web's "Bản build từ GitHub" panel above the APK list, for Developers. */
object GithubBuildsBinding {
    fun bind(fragment: Fragment, view: View, scope: ProjectScope, userId: String) {
        val card = view.findViewById<View>(R.id.gh_card) ?: return
        if (card.tag == scope) return
        card.tag = scope
        val container = (fragment.requireActivity().application as com.example.smartcard.ReleasePassApplication).container
        val vm = ViewModelProvider(fragment, container.githubFactory(scope, userId))["github:${scope.projectId}", GithubBuildsViewModel::class.java]
        val sync = view.findViewById<MaterialButton>(R.id.gh_sync).apply { setOnClickListener { vm.sync() } }
        view.findViewById<View>(R.id.gh_settings).setOnClickListener { vm.state.value.link?.let { settings(fragment, vm, it) } }
        val hint = view.findViewById<TextView>(R.id.gh_builds)
        // The builds open in a sheet, so the APK list below keeps its room.
        val toggle = view.findViewById<MaterialButton>(R.id.gh_toggle).apply { setOnClickListener { vm.state.value.link?.let { builds(fragment, it) } } }
        fragment.viewLifecycleOwner.lifecycleScope.launch {
            fragment.viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED) { vm.state.collect { s ->
                val c = view.context; val link = s.link
                card.isVisible = link != null || s.error != null
                sync.isVisible = link?.repository != null
                sync.isEnabled = !s.syncing
                sync.contentDescription = c.getString(if (s.syncing) R.string.gh_syncing else R.string.gh_sync)
                if (s.syncing) view.findViewById<TextView>(R.id.gh_meta).text = c.getString(R.string.gh_syncing)
                if (!s.syncing) view.findViewById<TextView>(R.id.gh_meta).text = when {
                    link == null -> ""
                    link.repository == null -> c.getString(R.string.gh_not_connected)
                    else -> c.getString(R.string.gh_meta, link.repository,
                        listOfNotNull(link.myLogin?.let { c.getString(R.string.gh_me, it) } ?: c.getString(R.string.gh_me_missing),
                            link.lastSyncAt?.takeIf { it > 0 }?.let { c.getString(R.string.gh_synced, DeploymentText.time(it)) }).joinToString(" · "))
                }
                view.findViewById<TextView>(R.id.gh_error).apply {
                    val text = s.error?.let { LiveUiText.error(c, it) } ?: link?.lastError
                    isVisible = text != null; this.text = text.orEmpty()
                }
                val shown = link?.builds.orEmpty()
                toggle.isVisible = link?.repository != null && shown.isNotEmpty()
                toggle.text = c.getString(R.string.gh_recent, shown.size)
                hint.isVisible = link?.repository != null && shown.isEmpty()
            } }
        }
    }

    private fun builds(fragment: Fragment, link: CiLink) {
        val c = fragment.requireContext()
        val rows = link.builds.mapIndexed { index, b ->
            ReleaseRow(index.toString(), c.getString(R.string.gh_build_title, if (b.imported) "✓" else "✕", b.commitSha.take(7), b.runNumber),
                listOfNotNull(b.commitMessage, listOfNotNull(b.branch, b.actor, DeploymentText.time(b.builtAt)).joinToString(" · "),
                    b.reason?.let { c.getString(R.string.gh_rejected, it) }).joinToString("\n"))
        }
        ActionSheet.show(fragment, R.string.gh_title, rows, description = c.getString(R.string.gh_open_run)) { id ->
            val url = link.builds[id.toInt()].runUrl
            // Only a GitHub page leaves the app; the URL comes from the backend.
            if (url.startsWith("https://github.com/")) runCatching { fragment.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) }
        }
    }

    private fun settings(fragment: Fragment, vm: GithubBuildsViewModel, link: CiLink) {
        val content = fragment.layoutInflater.inflate(R.layout.dialog_github_settings, null)
        fun field(id: Int) = content.findViewById<TextInputEditText>(id)
        fun box(id: Int) = content.findViewById<TextInputLayout>(id)
        val repo = field(R.id.gh_repo).apply { setText(link.repository.orEmpty()) }
        val artifact = field(R.id.gh_artifact).apply { setText(link.artifactName ?: "releasepass-apk") }
        val token = field(R.id.gh_token)
        val login = field(R.id.gh_login).apply { setText(link.myLogin.orEmpty()) }
        box(R.id.gh_token_input).helperText = fragment.getString(if (link.repository == null) R.string.gh_token_new else R.string.gh_token_keep)
        val error = content.findViewById<TextView>(R.id.gh_settings_error)
        val builder = MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(R.string.gh_settings).setView(content)
            .setNegativeButton(R.string.picker_cancel, null).setPositiveButton(R.string.gh_save, null)
        if (link.repository != null) builder.setNeutralButton(R.string.gh_disconnect, null)
        val dialog = builder.create()
        // The token never outlives the dialog.
        if (!ModalHost.show(fragment, dialog) { token.text?.clear() }) return
        dialog.getButton(AlertDialog.BUTTON_NEUTRAL)?.setOnClickListener {
            ModalHost.close(fragment, dialog)
            AppDialogs.confirm(fragment, R.string.gh_disconnect, fragment.getString(R.string.gh_disconnect_body, link.repository), R.string.gh_disconnect, destructive = true) { vm.disconnect() }
        }
        val save = dialog.getButton(AlertDialog.BUTTON_POSITIVE)
        save.setOnClickListener {
            val values = listOf(repo, artifact).map { it.text.toString().trim() }
            var valid = true
            listOf(R.id.gh_repo_input to values[0], R.id.gh_artifact_input to values[1]).forEach { (id, value) ->
                box(id).error = if (value.isEmpty()) fragment.getString(R.string.gh_required).also { valid = false } else null
            }
            box(R.id.gh_token_input).error = if (link.repository == null && token.text.isNullOrEmpty()) fragment.getString(R.string.gh_required).also { valid = false } else null
            if (!valid) return@setOnClickListener
            save.isEnabled = false; error.isVisible = false
            vm.save(values[0], values[1], token.text.toString(), login.text.toString().trim()) { failure ->
                save.isEnabled = true
                if (failure == null) { token.text?.clear(); ModalHost.close(fragment, dialog) }
                else { error.text = LiveUiText.error(fragment.requireContext(), failure); error.isVisible = true }
            }
        }
    }
}
