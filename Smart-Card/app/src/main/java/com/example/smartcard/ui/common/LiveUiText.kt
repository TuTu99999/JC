package com.example.smartcard.ui.common

import android.content.Context
import com.example.smartcard.R
import com.example.smartcard.domain.model.*

object LiveUiText {
    fun error(context: Context, failure: AppFailure): String {
        if (failure.code == "PIN_INVALID" && failure.pinRetries != null) return context.getString(R.string.native_pin_retries, failure.pinRetries)
        return context.getString(when {
        failure.code == "BRIDGE_ROLE_CONTRACT_PENDING" -> R.string.backend_bridge_pending
        failure.code == "SELF_DEPLOY_FORBIDDEN" -> R.string.backend_self_deploy
        failure.code == "PREPARER_MISMATCH" -> R.string.backend_preparer_mismatch
        failure.code == "PASSWORD_INVALID" -> R.string.backend_password_invalid
        failure.code == "PASSWORD_FORMAT_INVALID" -> R.string.backend_password_format
        failure.code == "PASSWORD_CONFIRMATION_MISMATCH" -> R.string.backend_password_mismatch
        failure.code == "ARTIFACT_IN_USE" -> R.string.backend_artifact_in_use
        failure.code == "ARTIFACT_ARCHIVED" -> R.string.backend_artifact_archived
        failure.code == "ROLLBACK_REVIEW_REQUIRED" -> R.string.dev_rollback_review_missing
        failure.code == "REQUEST_REVIEW_CHANGED" -> R.string.dev_review_changed
        failure.code == "CONNECTION_SETUP_REQUIRED" -> R.string.connection_setup_required
        failure.code == "SIGN_OUT_TO_CHANGE_SERVER" -> R.string.connection_server_locked
        failure.code == "BRIDGE_URL_INVALID" -> R.string.connection_bridge_invalid
        failure.code == "SETTINGS_SAVE_FAILED" -> R.string.connection_save_failed
        failure.code == "PIN_NEW_FORMAT_INVALID" -> R.string.pin_new_format
        failure.code == "ADMIN_WEB_REQUIRED" -> R.string.mobile_admin_recovery
        failure.code == "ADMIN_LOGIN_WEB_ONLY" -> R.string.mobile_admin_login_web
        failure.code == "MOBILE_ACCESS_REQUIRED" -> R.string.mobile_login_role_required
        failure.code == "PROFILE_ADMIN_REQUIRED" -> R.string.profile_admin_required
        failure.code == "RECEIPT_STORAGE_FULL" -> R.string.p6_storage_full
        failure.code == "RECEIPTS_CHANGED" -> R.string.p6_receipts_changed
        failure.code == "CARD_PROJECT_REQUIRED" -> R.string.p6_project_required
        failure.code == "PROFILE_INVALID" -> R.string.native_profile_invalid
        failure.code == "DECISION_RECEIPT_NOT_FOUND" -> R.string.native_receipt_missing
        failure.code == "CARD_OWNER_MISMATCH" -> R.string.native_card_mismatch
        failure.code == "PIN_CHANGED_SYNC_REQUIRED" -> R.string.native_pin_sync_pending
        failure.code == "CARD_NOT_REVOKED" -> R.string.native_not_revoked
        failure.code == "PIN_REUSED" -> R.string.native_pin_reused
        failure.code == "PREVIEW_READ_ONLY" -> R.string.preview_read_only
        failure.code == "DEPLOYMENT_CONFIRM_REQUIRED" -> R.string.deploy_live_confirm_required
        failure.code == "DEPLOYMENT_NOT_READY" -> R.string.deploy_live_not_ready
        failure.code == "ROLLBACK_TARGET_INVALID" -> R.string.deploy_live_target_invalid
        failure.code == "DEPLOYMENT_RUN_UNCERTAIN" -> R.string.deploy_live_run_uncertain
        failure.code == "DEPLOYMENT_OPERATION_PENDING" -> R.string.deploy_live_pending
        failure.code == "QUOTA_SPEND_RECONCILED" -> R.string.backend_spend_reconciled
        failure.code == "EVIDENCE_INVALID" -> R.string.backend_evidence_error
        failure.code == "APK_HASH_MISMATCH" -> R.string.backend_hash_error
        failure.code == "PHOTO_INVALID" -> R.string.account_photo_invalid
        failure.code == "PHOTO_TOO_LARGE" -> R.string.account_photo_invalid
        failure.code == "RECOVERY_REQUIRED" -> R.string.account_recovery_pending
        failure.code == "RECOVERY_STORAGE_UNAVAILABLE" -> R.string.account_recovery_storage_error
        failure.code == "PIN_CHANGE_PENDING" -> R.string.account_pin_pending
        failure.code == "FORM_PROJECT" -> R.string.account_admin_project_required
        failure.code == "SERVER_URL_INVALID" -> R.string.live_server_invalid
        failure.code == "QUOTA_AMOUNT_INVALID" -> R.string.quota_live_amount_error
        failure.code == "QUOTA_CARD_REQUIRED" -> R.string.quota_live_card_required
        failure.code == "QUOTA_BALANCE_UNAVAILABLE" -> R.string.quota_live_balance_unavailable
        failure.code == "QUOTA_DATE_RANGE" -> R.string.quota_live_date_range
        failure.code == "QUOTA_OPERATION_PENDING" -> R.string.quota_live_unknown
        failure.code == "GRANT_EXPIRED" -> R.string.quota_live_grant_expired
        failure.code in setOf("GRANT_CANCELLED", "GRANT_ALREADY_ACCEPTED") -> R.string.quota_live_grant_unavailable
        failure.code == "COMPARISON_STALE" -> R.string.approval_stale
        failure.code == "BRIDGE_PAIRING_REQUIRED" -> R.string.approval_pairing_required
        failure.code == "PIN_INVALID" -> R.string.approval_pin_invalid
        failure.code == "PIN_FORMAT_INVALID" -> R.string.approval_pin_format
        failure.code == "PIN_CHANGE_REQUIRED" -> R.string.approval_pin_change_required
        failure.code == "CARD_BLOCKED" -> R.string.approval_card_blocked
        failure.code == "CARD_UPGRADE_REQUIRED" -> R.string.approval_upgrade
        failure.code == "QUOTA_INSUFFICIENT" -> R.string.approval_quota_insufficient
        failure.code == "QUOTA_RECONCILIATION_REQUIRED" -> R.string.approval_quota_reconciliation
        failure.code in setOf("READER_NOT_FOUND", "NO_CARD", "CARD_REMOVED", "CARD_RESET") -> R.string.approval_reader_missing
        failure.code in setOf("CARD_SESSION_EXPIRED", "CARD_AUTH_REQUIRED", "PIN_REQUIRED", "BRIDGE_SESSION_MISMATCH") -> R.string.approval_bridge_unverified
        failure.code == "CARD_SIGNED_BACKEND_REJECTED" -> R.string.approval_pending
        failure.code == "BRIDGE_CONTRACT_UNSUPPORTED" -> R.string.approval_contract_unsupported
        failure.code in setOf("SESSION_BUSY", "READER_BUSY") -> R.string.approval_operation_busy
        failure.code == "SCOPE_CHANGED" -> R.string.live_scope_changed
        failure.code == "APK_TOO_LARGE" -> R.string.live_apk_too_large
        failure.code == "APK_POLICY_MISMATCH" -> R.string.live_apk_policy_mismatch
        failure.code == "FILE_UNREADABLE" -> R.string.live_file_unreadable
        failure.code == "PROJECT_FROZEN" -> R.string.live_project_frozen
        failure.code == "FORM_ARTIFACT" -> R.string.form_error_artifact
        failure.code == "FORM_ENVIRONMENT" -> R.string.form_error_environment
        failure.code == "FORM_DEVICE" -> R.string.form_error_device
        failure.code == "FORM_APPROVERS" -> R.string.form_select_approvers
        failure.code == "FORM_REASON" -> R.string.live_reason_required
        failure.status == 401 -> R.string.live_auth_invalid
        failure.status == 403 -> R.string.live_forbidden
        failure.code == "NETWORK_ERROR" -> R.string.live_network_error
        failure.code == "LOGIN_RATE_LIMITED" -> R.string.live_rate_limited
        failure.code == "BACKUP_IN_PROGRESS" -> R.string.live_maintenance
        failure.code == "VALIDATION_ERROR" -> R.string.live_check_fields
        failure.code == "VERSION_CONFLICT" -> R.string.live_conflict
        else -> R.string.live_request_error
    })
    }
    fun roles(context: Context, account: Account, projectId: String): String {
        val roles = MobileAccess.roles(account, projectId).map { role -> context.getString(when (role) {
            ProjectRole.DEVELOPER -> R.string.flow_role_developer
            ProjectRole.APPROVER -> R.string.flow_role_approver
            ProjectRole.OPERATOR -> R.string.flow_role_operator
            ProjectRole.AUDITOR -> R.string.flow_role_auditor
        }) }.toMutableList()
        return roles.ifEmpty { listOf(context.getString(R.string.live_read_only)) }.joinToString(" · ")
    }
}
