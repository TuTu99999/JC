package com.example.smartcard.ui.releases

import android.content.Context
import com.example.smartcard.R
import com.example.smartcard.domain.model.*

object ReleaseText {
    fun status(context: Context, value: String) = context.getString(when (value) {
        "DRAFT" -> R.string.live_release_draft
        "PENDING_APPROVAL" -> R.string.live_release_pending
        "PARTIALLY_APPROVED" -> R.string.live_release_partial
        "APPROVED" -> R.string.live_release_approved
        "REJECTED" -> R.string.live_release_rejected
        "WITHDRAWN" -> R.string.live_release_withdrawn
        else -> R.string.live_release_unknown
    })
    fun artifact(context: Context, row: Artifact) = context.getString(R.string.live_artifact_metadata,
        row.packageName, row.versionName, row.versionCode, row.sha256)
    fun choices(state: ReleaseScreenState, kind: String): List<ReleaseRow> {
        val c = state.catalog ?: return emptyList()
        return when (kind) {
            "artifact" -> c.artifacts.map { ReleaseRow(it.id, "${it.packageName} · ${it.versionName} (${it.versionCode})", it.sha256) }
            "environment" -> c.environments.map { ReleaseRow(it.id, it.name, "") }
            "device" -> c.devices.filter { it.environmentId == state.draft.environment }.map { ReleaseRow(it.id, it.name, it.serial) }
            "approvers" -> c.members.filter { it.id != state.account?.id && ProjectRole.APPROVER in it.roles }.map { ReleaseRow(it.id, it.displayName ?: it.username, it.username) }
            else -> emptyList()
        }
    }
}
