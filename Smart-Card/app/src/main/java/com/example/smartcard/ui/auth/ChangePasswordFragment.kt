package com.example.smartcard.ui.auth

import android.os.Bundle
import android.view.View
import android.widget.TextView
import androidx.core.view.isVisible
import androidx.fragment.app.Fragment
import androidx.lifecycle.*
import com.example.smartcard.*
import com.example.smartcard.ui.common.*
import com.google.android.material.textfield.TextInputEditText
import kotlinx.coroutines.launch

class ChangePasswordFragment : Fragment(R.layout.fragment_change_password) {
    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        val host=requireActivity() as MainActivity
        val container=(host.application as ReleasePassApplication).container
        val vm=ViewModelProvider(this,container.passwordFactory)[ChangePasswordViewModel::class.java]
        val fields=listOf(R.id.password_current,R.id.password_new,R.id.password_confirmation).map { view.findViewById<TextInputEditText>(it) }
        fun clear()=fields.forEach { it.text?.clear() }
        view.findViewById<View>(R.id.password_submit).setOnClickListener {
            val scope=vm.state.value.scope ?: return@setOnClickListener
            val current=fields[0].text.toString();val replacement=fields[1].text.toString();val confirmation=fields[2].text.toString()
            clear();vm.submit(current,replacement,confirmation,scope)
        }
        view.findViewById<View>(R.id.password_relogin).setOnClickListener {
            AppDialogs.confirm(this,R.string.modal_logout_title,getString(R.string.modal_logout_body),R.string.live_logout,destructive=true) { host.workspaceModel.logout() }
        }
        viewLifecycleOwner.lifecycle.addObserver(object:DefaultLifecycleObserver { override fun onStop(owner:LifecycleOwner) { clear() } })
        viewLifecycleOwner.lifecycleScope.launch { viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED) { vm.state.collect { s ->
            view.findViewById<View>(R.id.password_loading).isVisible=s.busy
            view.findViewById<TextView>(R.id.password_status).apply {
                isVisible=s.error!=null || s.success || s.uncertain
                text=when { s.success -> getString(R.string.backend_password_success);s.uncertain -> getString(R.string.backend_password_unknown);else -> s.error?.let { LiveUiText.error(context,it) }.orEmpty() }
            }
            fields.forEach { it.isEnabled=s.scope!=null && !s.busy && !s.success && !s.uncertain }
            view.findViewById<View>(R.id.password_submit).isEnabled=s.scope!=null && !s.busy && !s.success && !s.uncertain
            view.findViewById<View>(R.id.password_relogin).isVisible=s.uncertain
        } } }
    }
}
