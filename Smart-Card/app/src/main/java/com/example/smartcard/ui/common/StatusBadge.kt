package com.example.smartcard.ui.common

import android.widget.TextView
import androidx.core.content.ContextCompat
import com.example.smartcard.R

/** One colour per outcome, as the web's status pills: done teal, failed red, waiting amber. */
internal object StatusBadge {
    fun apply(view: TextView, status: String) {
        val (background, color) = when (status) {
            "SUCCEEDED", "ISSUED", "APPROVED", "CONSUMED" -> R.drawable.bg_badge_teal to R.color.rp_teal
            "FAILED", "REVOKED", "REJECTED", "EXPIRED", "INVALIDATED" -> R.drawable.bg_badge_red to R.color.rp_red
            "UNKNOWN", "PENDING_APPROVAL", "PARTIALLY_APPROVED" -> R.drawable.bg_badge_amber to R.color.rp_amber
            else -> R.drawable.bg_badge_neutral to R.color.rp_neutral
        }
        view.setBackgroundResource(background); view.setTextColor(ContextCompat.getColor(view.context, color))
    }
}
