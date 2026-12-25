package com.example.smartcard.ui.backend
import com.example.smartcard.R
import com.example.smartcard.domain.model.*
object BackendToolsText {
    fun title(tool:BackendTool):Int=when(tool) {
        BackendTool.HEALTH->R.string.backend_tool_health
        BackendTool.ARTIFACTS->R.string.backend_tool_artifacts
        BackendTool.CSV->R.string.backend_tool_csv
        BackendTool.PROJECT_LEDGER->R.string.backend_tool_project_ledger
        BackendTool.RUNNERS->R.string.backend_tool_runners
        BackendTool.KEY_NOTICES->R.string.backend_tool_key_notices
        BackendTool.PIN_NOTICES->R.string.backend_tool_pin_notices
        BackendTool.CARD_KEYS->R.string.backend_tool_card_keys
        BackendTool.CARD_ARCHIVES->R.string.backend_tool_card_archives
        BackendTool.CARD_PHOTO->R.string.backend_tool_card_photo
        BackendTool.OWN_QUOTA->R.string.backend_tool_own_quota
        BackendTool.ENROLLMENT->R.string.backend_tool_enrollment
        BackendTool.QUOTA_CLAIM->R.string.backend_tool_quota_claim
        BackendTool.PIN_EVENT->R.string.backend_tool_pin_event
        BackendTool.REVOCATION_SYNC->R.string.backend_tool_revocation_sync
        BackendTool.DECISION_COMPLETE->R.string.backend_tool_decision_complete
        BackendTool.QUOTA_RECONCILE->R.string.backend_tool_quota_reconcile
        BackendTool.QUOTA_RESTORE->R.string.backend_tool_quota_restore
        BackendTool.EMERGENCY_REVOKE->R.string.backend_tool_emergency_revoke
        BackendTool.MARK_UNKNOWN->R.string.backend_tool_mark_unknown
        BackendTool.VERIFICATION_TEST->R.string.backend_tool_verification_test
    }
    fun action(action:BackendAction):Int=when(action) {
        BackendAction.CREATE_RUNNER->R.string.backend_action_create_runner
        BackendAction.DISABLE_RUNNER->R.string.backend_action_disable_runner
        BackendAction.ROTATE_RUNNER->R.string.backend_action_rotate_runner
        BackendAction.START_ENROLLMENT->R.string.backend_action_start_enrollment
        BackendAction.FINISH_ENROLLMENT->R.string.backend_action_finish_enrollment
        BackendAction.CLAIM_TICKET->R.string.backend_action_claim_ticket
        BackendAction.COMPLETE_GRANT->R.string.backend_action_complete_grant
        BackendAction.ARCHIVE_RECEIPTS->R.string.backend_action_archive_receipts
        BackendAction.PIN_EVENT->R.string.backend_action_pin_event
        BackendAction.REVOCATION_SYNC->R.string.backend_action_revocation_sync
        BackendAction.COMPLETE_DECISION->R.string.backend_action_complete_decision
        BackendAction.RECONCILE_SPEND->R.string.backend_action_reconcile_spend
        BackendAction.CONFIRM_RESTORE->R.string.backend_action_confirm_restore
        BackendAction.EMERGENCY_REVOKE->R.string.backend_action_emergency_revoke
        BackendAction.MARK_UNKNOWN->R.string.backend_action_mark_unknown
    }
}
