package com.example.smartcard.ui.approvals

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.text.InputType
import android.view.View
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.view.isVisible
import androidx.fragment.app.Fragment
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.LifecycleOwner
import com.example.smartcard.MainActivity
import com.example.smartcard.R
import com.example.smartcard.domain.model.*
import com.example.smartcard.ui.common.showForView
import com.example.smartcard.ui.common.AppDialogs
import com.example.smartcard.ui.common.ActionSheet
import com.example.smartcard.ui.releases.ReleaseRow
import com.example.smartcard.core.permissions.RoleUiPolicy
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout

/** Native operations reuse the card screen and its authenticated Bridge session. */
class NativeCardBinding(private val fragment: Fragment, private val route: String) {
    private var model: ApprovalViewModel? = null
    private var bitmap: Bitmap? = null
    private var displayed: ByteArray? = null
    private val picker = fragment.registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) confirm(R.string.native_photo_write, fragment.getString(R.string.account_photo_confirm)) { model?.uploadNativePhoto(uri) }
    }
    fun bind(view: View, vm: ApprovalViewModel) {
        model = vm
        for ((id, destination) in listOf(R.id.native_profile to "profile", R.id.native_pin to "change_pin"))
            view.findViewById<View>(id).setOnClickListener { (fragment.requireActivity() as MainActivity).navigate(destination) }
        view.findViewById<View>(R.id.native_read).setOnClickListener { vm.refreshNative() }
        view.findViewById<View>(R.id.native_actions).setOnClickListener { menu(vm) }
        view.findViewById<View>(R.id.native_complete).setOnClickListener {
            confirm(R.string.native_complete, fragment.getString(R.string.native_complete_confirm)) { vm.recoverDecision() }
        }
        fragment.viewLifecycleOwner.lifecycle.addObserver(object : DefaultLifecycleObserver {
            override fun onStop(owner: LifecycleOwner) { clearPhoto(view) }
            override fun onDestroy(owner: LifecycleOwner) { clearPhoto(view); model = null }
        })
    }
    private fun clearPhoto(view: View) {
        view.findViewById<ImageView>(R.id.native_photo).setImageDrawable(null)
        bitmap?.recycle(); bitmap = null; displayed = null
    }
    fun render(view: View, ui: ApprovalState) {
        val native = route in setOf("card", "card_auth")
        val approver = ProjectRole.APPROVER in RoleUiPolicy.roles(ui.account, ui.scope?.projectId)
        view.findViewById<View>(R.id.native_card_section).isVisible = native && approver
        for (id in listOf(R.id.native_profile, R.id.native_pin)) view.findViewById<View>(id).apply { isVisible = approver; isEnabled = !ui.busy }
        view.findViewById<View>(R.id.native_read).isEnabled = !ui.busy && ui.bridge.authenticated
        view.findViewById<View>(R.id.native_read).isVisible = approver
        view.findViewById<View>(R.id.native_actions).isEnabled = !ui.busy && ui.bridge.connected
        view.findViewById<View>(R.id.native_complete).apply {
            isVisible = route == "sign" && ui.attempted && ui.recorded == null && ui.challenge?.nativeDescriptorHex != null
            isEnabled = !ui.busy && ui.bridge.authenticated
        }
        view.findViewById<TextView>(R.id.native_message).apply {
            isVisible = ui.message != null && ui.error == null
            text = ui.message?.let { fragment.getString(when (it) {
                "profile_saved" -> R.string.native_profile_saved
                "profile_synced" -> R.string.native_profile_synced
                "grant_received" -> R.string.native_grant_received
                "quota_reconciled" -> R.string.native_quota_reconciled
                "receipts_archived" -> R.string.native_archived
                "photo_loaded" -> if (ui.nativePhoto == null) R.string.native_photo_empty else R.string.native_photo_loaded
                "photo_saved" -> R.string.native_photo_saved
                else -> R.string.native_revoked
            }) }.orEmpty()
        }
        val photo = ui.nativePhoto?.bytes?.takeIf { native && approver && ui.bridge.authenticated }
        val image = view.findViewById<ImageView>(R.id.native_photo)
        image.isVisible = photo != null
        if (photo !== displayed) {
            clearPhoto(view); displayed = photo
            bitmap = photo?.let { BitmapFactory.decodeByteArray(it, 0, it.size) }
            image.setImageBitmap(bitmap)
        }
    }
    private fun confirm(title: Int, text: String, action: () -> Unit) {
        val revoke = title == R.string.native_revoke_sync
        AppDialogs.confirm(fragment, title, if (revoke) fragment.getString(R.string.modal_revoke_sync_body, text) else text,
            destructive = revoke, acknowledgement = if (revoke) R.string.modal_revoke_ack else null) { action() }
    }
    private fun menu(vm: ApprovalViewModel) {
        val ui = vm.state.value
        val approver = ProjectRole.APPROVER in RoleUiPolicy.roles(ui.account, ui.scope?.projectId)
        val actions = mutableListOf<Pair<Int, () -> Unit>>()
        fun add(label: Int, action: () -> Unit) { actions += label to action }
        if (approver && ui.bridge.authenticated) {
            if (ui.nativeCard != null) {
                add(R.string.native_profile_edit) { editProfile(vm, ui.nativeCard.profile) }
                add(R.string.native_profile_sync) { confirm(R.string.native_profile_sync, ui.nativeCard.profile.displayName) { vm.syncNativeProfile() } }
            }
            add(R.string.native_photo_read) { vm.loadNativePhoto() }

            add(R.string.native_reconcile) { confirm(R.string.native_reconcile, ui.bridge.cardId.orEmpty()) { vm.reconcileNative() } }
            // The card holds a limited number of receipts; the web frame archives them the same way.
            add(R.string.native_archive) { confirm(R.string.native_archive, ui.bridge.cardId.orEmpty()) { vm.archiveNative() } }
        }
        if (approver && ui.bridge.ownerId == ui.account?.id) {
            add(R.string.native_profile_consent) { vm.pendingProfileChanges { changes ->
                if (!fragment.isAdded || fragment.view == null) return@pendingProfileChanges
                ActionSheet.show(fragment, R.string.native_profile_consent,
                    changes.map { ReleaseRow(it.id, it.summary, it.id) }, searchable = false,
                    valid = { vm.state.value.scope == ui.scope && vm.state.value.bridge.cardId == ui.bridge.cardId }) { id ->
                    changes.find { it.id == id }?.let { change -> consentProfile(vm, change) }
                }
                if (changes.isEmpty()) android.widget.Toast.makeText(fragment.requireContext(), R.string.native_profile_no_changes, android.widget.Toast.LENGTH_LONG).show()
            } }
            add(R.string.pin_change) { (fragment.requireActivity() as MainActivity).navigate("change_pin") }
        }
        ActionSheet.show(fragment, R.string.native_card_operations, actions.map { ReleaseRow(it.first.toString(), fragment.getString(it.first), "") }, searchable = false,
            valid = { val current = vm.state.value; current.scope == ui.scope && current.account == ui.account && current.bridge.cardId == ui.bridge.cardId && !current.busy }) { id ->
            actions.find { it.first.toString() == id }?.second?.invoke()
        }
    }
    private fun field(group: LinearLayout, label: Int, value: String = "", secret: Boolean = false): TextInputEditText {
        val box = fragment.layoutInflater.inflate(R.layout.item_account_field, group, false) as TextInputLayout
        box.setHint(label); group.addView(box)
        return (box.editText as TextInputEditText).apply {
            inputType = if (secret) InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD else InputType.TYPE_CLASS_TEXT
            filters = arrayOf(android.text.InputFilter.LengthFilter(if (secret) 12 else 128))
            setText(value)
        }
    }
    private fun group() = LinearLayout(fragment.requireContext()).apply {
        orientation = LinearLayout.VERTICAL; val padding = (24 * resources.displayMetrics.density).toInt(); setPadding(padding, 0, padding, 0)
    }
    private fun consentProfile(vm: ApprovalViewModel, change: NativeProfileChange) {
        val content = group()
        val pin = field(content, R.string.pin_old_label, secret = true)
        pin.filters = arrayOf(android.text.InputFilter.LengthFilter(6))
        val snapshot = vm.state.value
        val dialog = MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(R.string.native_profile_consent)
            .setMessage(change.summary).setView(content).setNegativeButton(R.string.picker_cancel, null)
            .setPositiveButton(R.string.picker_apply, null).showForView(fragment)
        dialog.setOnDismissListener { pin.text?.clear() }
        val observer = object : DefaultLifecycleObserver { override fun onStop(owner: LifecycleOwner) { dialog.dismiss() } }
        fragment.viewLifecycleOwner.lifecycle.addObserver(observer)
        dialog.getButton(androidx.appcompat.app.AlertDialog.BUTTON_POSITIVE)?.setOnClickListener {
            val value = pin.text.toString(); pin.text?.clear()
            if (!CardPinPolicy.existing(value)) { pin.error = fragment.getString(R.string.native_profile_invalid); return@setOnClickListener }
            dialog.dismiss(); fragment.viewLifecycleOwner.lifecycle.removeObserver(observer)
            if (vm.state.value.scope == snapshot.scope && vm.state.value.bridge.cardId == change.cardId) vm.consentNativeProfile(change, value)
        }
    }
    private fun editProfile(vm: ApprovalViewModel, original: NativeCardProfile) {
        val group = group()
        val fields = listOf(R.string.account_name to original.displayName, R.string.account_email to original.email,
            R.string.account_department to original.department, R.string.account_job_title to original.jobTitle).map { field(group, it.first, it.second) }
        fields.forEachIndexed { index, input -> input.isEnabled = index == 1 }
        val snapshot = vm.state.value
        val dialog = MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(R.string.native_profile_edit)
            .setMessage(R.string.profile_admin_required).setView(group)
            .setNegativeButton(R.string.picker_cancel, null).setPositiveButton(R.string.picker_apply, null).showForView(fragment)
        dialog.getButton(androidx.appcompat.app.AlertDialog.BUTTON_POSITIVE)?.setOnClickListener {
            val profile = NativeCardProfile(fields[0].text.toString(), original.employeeCode, fields[1].text.toString(), fields[2].text.toString(), fields[3].text.toString())
            if (!profile.valid()) { (fields[0].parent.parent as TextInputLayout).error = fragment.getString(R.string.native_profile_invalid); return@setOnClickListener }
            if (vm.state.value.scope != snapshot.scope || vm.state.value.bridge.cardId != snapshot.bridge.cardId) { dialog.dismiss(); return@setOnClickListener }
            dialog.dismiss()
            vm.saveNativeProfile(profile)
        }
    }
}
