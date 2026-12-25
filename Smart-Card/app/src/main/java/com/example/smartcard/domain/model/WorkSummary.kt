package com.example.smartcard.domain.model

data class WorkSummary(val assignedPending: Int, val ownRequests: Map<String, Int>, val started: Int, val unknown: Int,
    val keyWarnings: Int, val pinWarnings: Int)
