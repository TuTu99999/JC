package com.example.smartcard.ui.common

/** Routes that inherit request identifiers when opening related workflow screens. */
internal object WorkflowContext {
    val requestRoutes = setOf("request_detail", "comparison", "sign", "approval_group", "verification", "prepare")
}
