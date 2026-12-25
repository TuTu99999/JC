package com.example.smartcard.ui.auth

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.AuthRepository
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import java.util.UUID

data class PasswordState(val scope: AccountScope? = null, val busy: Boolean = false, val success: Boolean = false,
    val uncertain: Boolean = false, val error: AppFailure? = null)

class ChangePasswordViewModel(private val auth: AuthRepository, suppliedScope: CoroutineScope? = null) : ViewModel() {
    private val work=suppliedScope ?: viewModelScope
    private val mutable=MutableStateFlow(PasswordState())
    val state=mutable.asStateFlow()
    private var operation: Job?=null
    init { work.launch { auth.state.map { it.session?.let { s -> AccountScope(s.generation,s.account.id) } }.distinctUntilChanged().collect {
        operation?.cancel(); mutable.value=PasswordState(scope=it)
    } } }
    fun submit(current: String, replacement: String, confirmation: String, expected: AccountScope) {
        val s=state.value
        if (s.scope!=expected || s.busy || s.uncertain || s.success) return
        if (current.isEmpty() || current.length>1024 || replacement.length !in 10..1024 || current==replacement) {
            mutable.update { it.copy(error=AppFailure("PASSWORD_FORMAT_INVALID")) };return
        }
        if (replacement!=confirmation) { mutable.update { it.copy(error=AppFailure("PASSWORD_CONFIRMATION_MISMATCH")) };return }
        mutable.update { it.copy(busy=true,error=null) }
        operation=work.launch {
            val result=auth.changePassword(current,replacement,UUID.randomUUID().toString())
            if (mutable.value.scope!=expected) return@launch
            when(result) {
                is AppResult.Success -> mutable.update { it.copy(busy=false,success=true) }
                is AppResult.Failure -> mutable.update { it.copy(busy=false,error=result.error,
                    uncertain=result.error.code in setOf("NETWORK_ERROR","INVALID_RESPONSE") || (result.error.status ?: 0)>=500) }
            }
        }
    }
}
