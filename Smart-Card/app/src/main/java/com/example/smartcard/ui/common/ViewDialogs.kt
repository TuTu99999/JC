package com.example.smartcard.ui.common

import androidx.appcompat.app.AlertDialog
import androidx.fragment.app.Fragment
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleOwner
import com.google.android.material.dialog.MaterialAlertDialogBuilder

/** A dialog must not outlive the private screen that opened it. */
fun MaterialAlertDialogBuilder.showForView(fragment: Fragment, onDismiss: () -> Unit = {}): AlertDialog {
    val dialog = create()
    val lifecycle = fragment.viewLifecycleOwner.lifecycle
    if (!lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) return dialog
    val observer = object : DefaultLifecycleObserver {
        override fun onStop(owner: LifecycleOwner) { dialog.dismiss() }
    }
    lifecycle.addObserver(observer)
    dialog.setOnDismissListener {
        lifecycle.removeObserver(observer)
        onDismiss()
    }
    dialog.show()
    return dialog
}
