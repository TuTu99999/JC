package com.example.smartcard.core.permissions

import com.example.smartcard.domain.model.*

enum class WorkspaceFeature {
    GUIDE, TOOLS, PROFILE, RECEIPTS, RECOVERY, CONNECTION, DEPLOYMENTS, HISTORY, QUOTA, ARTIFACTS, REQUESTS, PROJECTS
}

/** Presentation uses the selected project's roles; authorization remains at the operation boundary. */
object RoleUiPolicy {
    fun roles(account: Account?, projectId: String?): Set<ProjectRole> =
        if (account?.active == true && projectId != null && account.canRead(projectId)) MobileAccess.roles(account, projectId) else emptySet()

    fun workspace(account: Account?, projectId: String?): Set<WorkspaceFeature> {
        if (account == null || !MobileAccess.canUse(account)) return emptySet()
        val roles = roles(account, projectId)
        return buildSet {
            addAll(setOf(WorkspaceFeature.GUIDE, WorkspaceFeature.TOOLS, WorkspaceFeature.CONNECTION, WorkspaceFeature.RECOVERY, WorkspaceFeature.PROJECTS))
            if (ProjectRole.APPROVER in roles) addAll(setOf(WorkspaceFeature.PROFILE, WorkspaceFeature.RECEIPTS, WorkspaceFeature.QUOTA))
            if (ProjectRole.APPROVER in roles || ProjectRole.DEVELOPER in roles) add(WorkspaceFeature.DEPLOYMENTS)
            if (projectId != null && MobileAccess.canRead(account, projectId)) addAll(setOf(WorkspaceFeature.ARTIFACTS, WorkspaceFeature.REQUESTS, WorkspaceFeature.HISTORY))
        }
    }

    fun canConfigureService(account: Account?, projectId: String?): Boolean {
        if (account == null || projectId == null || !MobileAccess.canRead(account, projectId)) return false
        return account.hasRole(projectId, ProjectRole.APPROVER)
    }

    fun toolVisible(tool: BackendTool, account: Account, projectId: String?): Boolean {
        if (tool.lab || !BackendRules.permitted(tool, account, projectId, debug = false)) return false
        val roles = roles(account, projectId)
        return when (tool) {
            BackendTool.OWN_QUOTA, BackendTool.QUOTA_CLAIM, BackendTool.PIN_EVENT, BackendTool.DECISION_COMPLETE, BackendTool.QUOTA_RECONCILE -> ProjectRole.APPROVER in roles
            BackendTool.KEY_NOTICES, BackendTool.PIN_NOTICES, BackendTool.CARD_KEYS, BackendTool.CARD_ARCHIVES, BackendTool.CARD_PHOTO -> ProjectRole.APPROVER in roles
            BackendTool.PROJECT_LEDGER -> ProjectRole.APPROVER in roles
            else -> true
        }
    }
}
