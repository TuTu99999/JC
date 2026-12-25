package com.example.smartcard.ui.workspace

import com.example.smartcard.R
import com.example.smartcard.domain.model.*

internal enum class WorkspacePage { HOME, WORK, PROJECT, CARD, ACCOUNT }
internal data class WorkspaceAction(val route: String, val title: Int, val body: Int = 0, val filter: String? = null)
internal data class WorkspaceSection(val title: Int, val actions: List<WorkspaceAction>)

/** Menu composition only. Repositories keep enforcing the current backend contract. */
internal object WorkspaceContent {
    fun sections(page: WorkspacePage, account: Account, projectId: String?): List<WorkspaceSection> {
        if (!MobileAccess.canUse(account)) return emptyList()
        val roles = projectId?.let { MobileAccess.roles(account, it) }.orEmpty()
        val reader = projectId != null && MobileAccess.canRead(account, projectId)
        val developer = reader && ProjectRole.DEVELOPER in roles
        val approver = reader && ProjectRole.APPROVER in roles
        fun action(route: String, title: Int, body: Int = 0, filter: String? = null) = WorkspaceAction(route, title, body, filter)
        val development = listOf(action("upload", R.string.title_upload),
            action("requests", R.string.work_my_requests, filter = "mine"), action("request_form", R.string.title_request_form),
            action("history", R.string.work_history_rollback))
        val approval = listOf(action("requests", R.string.work_assigned, filter = "pending"),
            action("deployments", R.string.title_deployments, if (projectId != null && RoleMigrationPolicy.deploymentPending(account, projectId)) R.string.deployment_role_pending else 0))
        return when (page) {
            WorkspacePage.WORK -> buildList {
                if (developer) add(WorkspaceSection(R.string.flow_role_developer, development))
                if (approver) add(WorkspaceSection(R.string.flow_role_approver, approval))
                if (!developer && !approver) add(WorkspaceSection(R.string.work_read_group, listOf(action("projects", R.string.change_project))))
            }
            WorkspacePage.PROJECT -> if (!reader) emptyList() else listOf(WorkspaceSection(R.string.work_project_content, listOf(
                action("artifacts", R.string.title_artifacts), action("requests", R.string.title_requests),
                action("deployments", R.string.title_deployments), action("history", R.string.title_history))))
            WorkspacePage.CARD -> buildList {
                if (approver) add(WorkspaceSection(R.string.work_personal_card, listOf(action("card", R.string.work_card_connect),
                    action("profile", R.string.title_profile), action("change_pin", R.string.title_change_pin))))
            }
            // As on the web: the account page only changes the password. Server address stays on the login screen.
            WorkspacePage.ACCOUNT -> listOf(WorkspaceSection(R.string.nav_account, listOf(action("change_password", R.string.backend_password_title))))
            WorkspacePage.HOME -> {
                val primary = when {
                    approver -> action("requests", R.string.work_assigned, R.string.work_home_approver, "pending")
                    developer -> action("requests", R.string.work_my_requests, R.string.work_home_developer, "mine")
                    else -> action("projects", R.string.nav_projects, R.string.work_home_reader)
                }
                // The bottom bar already reaches Công việc, Dự án and Thẻ.
                listOf(WorkspaceSection(R.string.work_next_action, listOf(primary)))
            }
        }
    }
}
