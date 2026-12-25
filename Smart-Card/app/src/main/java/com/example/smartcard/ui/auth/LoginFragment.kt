package com.example.smartcard.ui.auth

import android.os.Bundle
import android.view.View
import android.widget.TextView
import androidx.core.view.isVisible
import androidx.core.widget.doAfterTextChanged
import androidx.fragment.app.Fragment
import androidx.lifecycle.*
import com.example.smartcard.*
import com.example.smartcard.domain.model.SignOutReason
import com.example.smartcard.ui.common.LiveUiText
import com.example.smartcard.ui.common.AppGuides
import com.example.smartcard.ui.common.GuideTopic
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import kotlinx.coroutines.launch

class LoginFragment : Fragment(AppScreens.screens.getValue("login").layout) {
    private lateinit var model: LoginViewModel
    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        val container = (requireActivity().application as ReleasePassApplication).container
        model = ViewModelProvider(this, container.loginFactory)[LoginViewModel::class.java]
        val username = view.findViewById<TextInputEditText>(R.id.login_username)
        val password = view.findViewById<TextInputEditText>(R.id.login_password)
        username.setText(model.state.value.username)
        username.doAfterTextChanged { model.username(it.toString()) }
        view.findViewById<View>(R.id.login_connection).setOnClickListener { (requireActivity() as MainActivity).navigate("connection") }
        view.findViewById<View>(R.id.login_help).setOnClickListener { AppGuides.show(this, GuideTopic.CONNECTION) }
        val submit = { val secret = password.text.toString(); password.text?.clear(); model.submit(secret) }
        view.findViewById<View>(R.id.login_submit).setOnClickListener { submit() }
        password.setOnEditorActionListener { _, action, _ ->
            if (action == android.view.inputmethod.EditorInfo.IME_ACTION_DONE) { submit(); true } else false
        }
        viewLifecycleOwner.lifecycleScope.launch {
            viewLifecycleOwner.repeatOnLifecycle(Lifecycle.State.STARTED) { model.state.collect { state ->
                view.findViewById<View>(R.id.login_loading).isVisible = state.loading
                view.findViewById<View>(R.id.login_submit).apply { isEnabled = !state.loading && state.retrySeconds == 0 && state.serverUrl.isNotBlank(); alpha = if (isEnabled) 1f else .45f }
                username.isEnabled = !state.loading; password.isEnabled = !state.loading
                view.findViewById<View>(R.id.login_connection).isEnabled = !state.loading
                view.findViewById<View>(R.id.login_help).isEnabled = !state.loading
                view.findViewById<TextView>(R.id.login_connection_status).setText(if (state.serverUrl.isBlank()) R.string.connection_not_configured else R.string.connection_server_configured)
                view.findViewById<TextInputLayout>(R.id.login_username_input).error = if ("username" in state.fields) getString(R.string.live_username_required) else null
                view.findViewById<TextInputLayout>(R.id.login_password_input).error = if ("password" in state.fields) getString(R.string.live_password_required) else null
                val reason = container.auth.state.value.reason
                view.findViewById<TextView>(R.id.login_error).apply {
                    text = state.error?.let { LiveUiText.error(requireContext(), it) }
                        ?: if (reason == SignOutReason.EXPIRED || reason == SignOutReason.INVALID) getString(R.string.live_session_expired) else ""
                    isVisible = text.isNotEmpty()
                }
                view.findViewById<TextView>(R.id.login_correlation).apply {
                    isVisible = state.error?.correlationId != null
                    text = getString(R.string.live_correlation, state.error?.correlationId.orEmpty())
                }
                view.findViewById<TextView>(R.id.login_retry).apply {
                    isVisible = state.retrySeconds > 0; text = getString(R.string.live_wait, state.retrySeconds)
                }
            } }
        }
    }
    override fun onResume() {
        super.onResume()
        model.server((requireActivity().application as ReleasePassApplication).container.settings.baseUrl)
    }
    override fun onStop() { view?.findViewById<TextInputEditText>(R.id.login_password)?.text?.clear(); super.onStop() }
}
