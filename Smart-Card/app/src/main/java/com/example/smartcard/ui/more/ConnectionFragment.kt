package com.example.smartcard.ui.more

import android.os.Bundle
import android.view.View
import android.widget.TextView
import androidx.core.view.isVisible
import androidx.fragment.app.Fragment
import androidx.lifecycle.*
import com.example.smartcard.*
import com.example.smartcard.ui.common.LiveUiText
import com.example.smartcard.ui.common.ActionSheet
import com.example.smartcard.ui.common.AppDialogs
import com.example.smartcard.ui.common.AppGuides
import com.example.smartcard.ui.common.GuideTopic
import com.example.smartcard.ui.releases.ReleaseRow
import com.example.smartcard.ui.connection.ConnectionViewModel
import com.google.android.material.textfield.TextInputEditText
import kotlinx.coroutines.launch

class ConnectionFragment : Fragment(R.layout.fragment_connection) {
    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        val container = (requireActivity().application as ReleasePassApplication).container
        val vm = ViewModelProvider(this, container.connectionFactory)[ConnectionViewModel::class.java]
        val backend = view.findViewById<TextInputEditText>(R.id.login_server)
        val url = view.findViewById<TextInputEditText>(R.id.approval_url)
        val reader = view.findViewById<TextInputEditText>(R.id.approval_reader)
        val pairing = view.findViewById<TextInputEditText>(R.id.approval_pairing)
        val config = container.connections.state.value.configuration
        backend.setText(config.backendUrl); url.setText(config.bridgeUrl); reader.setText(config.reader)
        fun save(): Boolean {
            val secret = pairing.text.toString(); pairing.text?.clear()
            return vm.save(backend.text.toString(), url.text.toString(), reader.text.toString(), secret)
        }
        view.findViewById<View>(R.id.connection_save).setOnClickListener { save() }
        view.findViewById<View>(R.id.native_readers).setOnClickListener { if (save()) vm.discover() }
        view.findViewById<View>(R.id.approval_connect).setOnClickListener { if (save()) vm.connect() }
        view.findViewById<View>(R.id.approval_disconnect).setOnClickListener {
            val scope = vm.state.value.scope
            AppDialogs.confirm(this, R.string.modal_disconnect_title, getString(R.string.modal_disconnect_body), R.string.approval_bridge_disconnect) {
                if (vm.state.value.scope == scope) vm.disconnect()
            }
        }
        view.findViewById<View>(R.id.connection_logout).setOnClickListener {
            val generation = vm.state.value.session?.generation
            AppDialogs.confirm(this, R.string.modal_logout_title, getString(R.string.modal_logout_body), R.string.live_logout, destructive = true) {
                if (vm.state.value.session?.generation == generation) vm.logout()
            }
        }
        view.findViewById<View>(R.id.connection_help).setOnClickListener { AppGuides.show(this, GuideTopic.CONNECTION) }
        view.findViewById<View>(R.id.connection_error_help).setOnClickListener { AppGuides.show(this, GuideTopic.forError(vm.state.value.error?.code, GuideTopic.CONNECTION)) }
        viewLifecycleOwner.lifecycle.addObserver(object : DefaultLifecycleObserver {
            override fun onStop(owner: LifecycleOwner) { pairing.text?.clear() }
        })
        viewLifecycleOwner.lifecycleScope.launch { repeatOnLifecycle(Lifecycle.State.STARTED) { vm.state.collect { ui ->
            view.findViewById<View>(R.id.connection_loading).isVisible = ui.busy
            view.findViewById<View>(R.id.connection_help).isEnabled = !ui.busy
            view.findViewById<View>(R.id.connection_error_help).apply { isVisible = ui.error != null; isEnabled = !ui.busy }
            view.findViewById<TextView>(R.id.connection_error).apply {
                isVisible = ui.error != null; text = ui.error?.let { LiveUiText.error(context, it) }.orEmpty()
            }
            view.findViewById<View>(R.id.connection_saved).isVisible = ui.saved && ui.error == null && !ui.busy
            view.findViewById<View>(R.id.connection_server_locked).isVisible = ui.session != null
            view.findViewById<View>(R.id.connection_bridge_fields).isVisible = ui.canConfigureService
            if (!ui.canConfigureService) pairing.text?.clear()
            view.findViewById<View>(R.id.connection_card_fields).isVisible = ui.canConnectCard
            view.findViewById<TextView>(R.id.connection_pairing_status).setText(if (ui.paired) R.string.connection_paired else R.string.connection_not_paired)
            view.findViewById<TextView>(R.id.connection_card_status).setText(when {
                ui.bridge.authenticated -> R.string.approval_bridge_ready
                ui.bridge.connected -> R.string.approval_bridge_unverified
                else -> R.string.approval_bridge_disconnected
            })
            backend.isEnabled = !ui.busy && ui.session == null
            for (field in listOf(url, reader, pairing)) field.isEnabled = !ui.busy
            for (id in listOf(R.id.connection_save, R.id.connection_logout, R.id.approval_disconnect)) view.findViewById<View>(id).isEnabled = !ui.busy
            view.findViewById<View>(R.id.connection_logout).isVisible = ui.session != null
            view.findViewById<View>(R.id.native_readers).isEnabled = !ui.busy && !ui.bridge.connected
            view.findViewById<View>(R.id.approval_connect).apply { isVisible = !ui.bridge.connected; isEnabled = !ui.busy }
            view.findViewById<View>(R.id.approval_disconnect).isVisible = ui.bridge.connected
            if (ui.readers.isNotEmpty() && !ui.busy) {
                val readers = ui.readers; vm.consumeReaders()
                ActionSheet.show(this@ConnectionFragment, R.string.connection_choose_reader, readers.map { ReleaseRow(it, it, "", it == ui.configuration.reader) },
                    valid = { vm.state.value.scope == ui.scope && vm.state.value.session == ui.session && !vm.state.value.busy }) { id -> reader.setText(id); save() }
            }
        } } }
    }
}
