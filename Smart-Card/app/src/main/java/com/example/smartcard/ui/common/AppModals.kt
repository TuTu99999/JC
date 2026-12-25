package com.example.smartcard.ui.common

import android.app.Dialog
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.widget.AppCompatImageView
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.isVisible
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.lifecycle.*
import androidx.recyclerview.widget.RecyclerView
import com.example.smartcard.R
import com.example.smartcard.ui.releases.ReleaseRow
import com.example.smartcard.ui.releases.ReleaseRowAdapter
import com.google.android.material.bottomsheet.BottomSheetBehavior
import com.google.android.material.bottomsheet.BottomSheetDialog
import com.google.android.material.checkbox.MaterialCheckBox
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout

/** Private modals close with their screen and never stack on top of one another. */
internal object ModalHost {
    fun show(fragment: Fragment, dialog: Dialog, cleanup: () -> Unit = {}): Boolean {
        val view = fragment.view ?: return false
        val lifecycle = fragment.viewLifecycleOwner.lifecycle
        if (!fragment.isAdded || fragment.activity?.isFinishing == true || !lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED) || view.getTag(R.id.rp_active_modal) != null) return false
        view.setTag(R.id.rp_active_modal, dialog)
        val observer = object : DefaultLifecycleObserver {
            override fun onStop(owner: LifecycleOwner) { cleanup(); dialog.dismiss() }
        }
        lifecycle.addObserver(observer)
        dialog.setOnDismissListener {
            release(view, dialog); lifecycle.removeObserver(observer); cleanup()
        }
        dialog.show()
        return true
    }
    private fun release(view: View, dialog: Dialog) { if (view.getTag(R.id.rp_active_modal) === dialog) view.setTag(R.id.rp_active_modal, null) }
    fun close(fragment: Fragment, dialog: Dialog) { fragment.view?.let { release(it, dialog) }; dialog.dismiss() }
    fun sheet(fragment: Fragment, content: View, cleanup: () -> Unit = {}): BottomSheetDialog? {
        val dialog = BottomSheetDialog(fragment.requireContext())
        dialog.setContentView(content)
        val bottom = content.paddingBottom
        ViewCompat.setOnApplyWindowInsetsListener(content) { view, insets ->
            val typing = insets.isVisible(WindowInsetsCompat.Type.ime())
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars()).bottom
            view.setPadding(view.paddingLeft, view.paddingTop, view.paddingRight, bottom + if (typing) 0 else bars)
            insets
        }
        dialog.setOnShowListener {
            dialog.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
            val sheet = dialog.findViewById<View>(com.google.android.material.R.id.design_bottom_sheet) ?: return@setOnShowListener
            sheet.layoutParams = sheet.layoutParams.apply { height = ViewGroup.LayoutParams.MATCH_PARENT }
            dialog.behavior.apply {
                maxHeight = (fragment.resources.displayMetrics.heightPixels * .84).toInt()
                skipCollapsed = true; state = BottomSheetBehavior.STATE_EXPANDED
            }
            ViewCompat.requestApplyInsets(content)
        }
        return if (show(fragment, dialog, cleanup)) dialog else null
    }
}

object AppDialogs {
    fun confirm(fragment: Fragment, title: Int, body: String, positive: Int = R.string.picker_apply,
        destructive: Boolean = false, acknowledgement: Int? = null, action: () -> Unit) {
        val content = fragment.layoutInflater.inflate(R.layout.dialog_confirmation, null)
        content.findViewById<TextView>(R.id.modal_body).text = body
        val ack = content.findViewById<MaterialCheckBox>(R.id.modal_ack)
        ack.isVisible = acknowledgement != null
        acknowledgement?.let(ack::setText)
        if (destructive) content.findViewById<AppCompatImageView>(R.id.modal_icon).apply {
            setImageResource(R.drawable.ic_lucide_circle_alert); setColorFilter(ContextCompat.getColor(context, R.color.rp_red))
        }
        val dialog = MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(title).setView(content)
            .setNegativeButton(R.string.picker_cancel, null).setPositiveButton(positive, null).create()
        if (!ModalHost.show(fragment, dialog)) return
        val button = dialog.getButton(AlertDialog.BUTTON_POSITIVE)
        if (destructive) button.setTextColor(ContextCompat.getColor(fragment.requireContext(), R.color.rp_red))
        button.isEnabled = acknowledgement == null
        ack.setOnCheckedChangeListener { _, checked -> button.isEnabled = checked }
        var submitted = false
        button.setOnClickListener {
            if (submitted || acknowledgement != null && !ack.isChecked) return@setOnClickListener
            submitted = true; button.isEnabled = false
            ModalHost.close(fragment, dialog); action()
        }
    }

    fun pin(fragment: Fragment, title: Int, body: String, positive: Int = R.string.picker_apply, newPin: Boolean = false, action: (String) -> Unit) {
        val content = fragment.layoutInflater.inflate(R.layout.dialog_card_pin, null)
        content.findViewById<TextView>(R.id.modal_body).text = body
        val input = content.findViewById<TextInputEditText>(R.id.modal_pin)
        input.filters = arrayOf(android.text.InputFilter.LengthFilter(if (newPin) 6 else 12))
        val field = content.findViewById<TextInputLayout>(R.id.modal_pin_input)
        field.helperText = fragment.getString(if (newPin) R.string.pin_initial_format else R.string.approval_pin_format)
        val confirmation = content.findViewById<TextInputEditText>(R.id.modal_pin_confirm)
        val confirmationField = content.findViewById<TextInputLayout>(R.id.modal_pin_confirm_input)
        confirmationField.isVisible = newPin
        if (newPin) { field.setHint(R.string.ew_initial_pin); confirmationField.setHint(R.string.ew_confirm_initial_pin) }
        val dialog = MaterialAlertDialogBuilder(fragment.requireContext()).setTitle(title).setView(content)
            .setNegativeButton(R.string.picker_cancel, null).setPositiveButton(positive, null).create()
        if (!ModalHost.show(fragment, dialog) { input.text?.clear(); confirmation.text?.clear() }) return
        var submitted = false
        val button = dialog.getButton(AlertDialog.BUTTON_POSITIVE)
        input.doAfterTextChanged { field.error = null }
        confirmation.doAfterTextChanged { confirmationField.error = null }
        confirmation.setOnEditorActionListener { _, id, _ -> if (id == EditorInfo.IME_ACTION_DONE) { button.performClick(); true } else false }
        button.setOnClickListener {
            if (submitted) return@setOnClickListener
            val value = input.text.toString()
            if (!(if (newPin) com.example.smartcard.domain.model.CardPinPolicy.new(value) else com.example.smartcard.domain.model.CardPinPolicy.existing(value))) { field.error = fragment.getString(if (newPin) R.string.pin_new_format else R.string.approval_pin_format); return@setOnClickListener }
            if (newPin && value != confirmation.text.toString()) { confirmationField.error = fragment.getString(R.string.pin_confirmation_mismatch); return@setOnClickListener }
            submitted = true; button.isEnabled = false; input.text?.clear(); confirmation.text?.clear()
            ModalHost.close(fragment, dialog); action(value)
        }
        input.setOnEditorActionListener { _, id, _ -> if (id == EditorInfo.IME_ACTION_DONE) { button.performClick(); true } else false }
        input.requestFocus()
    }
}

object ActionSheet {
    fun show(fragment: Fragment, title: Int, rows: List<ReleaseRow>, searchable: Boolean = true,
        description: String? = null, valid: () -> Boolean = { true }, selected: (String) -> Unit) {
        if (rows.isEmpty()) return
        val content = fragment.layoutInflater.inflate(R.layout.bottom_sheet_actions, null)
        content.findViewById<TextView>(R.id.sheet_title).setText(title)
        content.findViewById<TextView>(R.id.sheet_description).apply { isVisible = !description.isNullOrBlank(); text = description.orEmpty() }
        content.findViewById<View>(R.id.sheet_search_input).isVisible = searchable && rows.size > 5
        val list = content.findViewById<RecyclerView>(R.id.sheet_list)
        var dialog: BottomSheetDialog? = null
        var handled = false
        val adapter = ReleaseRowAdapter { id ->
            if (!handled && rows.any { it.id == id }) {
                handled = true; dialog?.let { ModalHost.close(fragment, it) }
                if (valid()) selected(id)
            }
        }
        list.adapter = adapter; adapter.submitList(rows)
        content.findViewById<TextInputEditText>(R.id.sheet_search).doAfterTextChanged { value ->
            val query = value.toString().trim()
            val filtered = rows.filter { query.isEmpty() || it.title.contains(query, true) || it.body.contains(query, true) }
            adapter.submitList(filtered); content.findViewById<View>(R.id.sheet_empty).isVisible = filtered.isEmpty()
        }
        content.findViewById<View>(R.id.sheet_close).setOnClickListener { dialog?.let { ModalHost.close(fragment, it) } }
        dialog = ModalHost.sheet(fragment, content) { list.adapter = null; content.findViewById<TextInputEditText>(R.id.sheet_search).text?.clear() }
    }
}
