package com.example.smartcard

/** Resource IDs used to connect preview links to destinations declared in nav_graph.xml. */
internal object AppNavigation {
    data class Destination(val id: Int, val action: Int, val graph: Int)

    val destinations = mapOf(
        "work" to Destination(R.id.workFragment, R.id.action_open_work, R.id.nav_work),
        "project_overview" to Destination(R.id.projectOverviewFragment, R.id.action_open_project_overview, R.id.nav_projects),
        "card_hub" to Destination(R.id.cardHubFragment, R.id.action_open_card_hub, R.id.nav_card),
        "backend_tools" to Destination(R.id.backendToolsFragment, R.id.action_open_backend_tools, R.id.nav_account),
        "change_password" to Destination(R.id.changePasswordFragment, R.id.action_open_change_password, R.id.nav_account),
        "recovery" to Destination(R.id.recoveryFragment, R.id.action_open_recovery, R.id.nav_account),
        "access_required" to Destination(R.id.mobileAccessFragment, R.id.action_require_mobile_access, R.id.nav_graph),
        "login" to Destination(R.id.loginFragment, R.id.action_open_login, R.id.nav_graph),
        "home" to Destination(R.id.homeFragment, R.id.action_open_home, R.id.nav_home),
        "projects" to Destination(R.id.projectsFragment, R.id.action_open_projects, R.id.nav_projects),
        "requests" to Destination(R.id.requestsFragment, R.id.action_open_requests, R.id.nav_projects),
        "request_form" to Destination(R.id.requestFormFragment, R.id.action_open_request_form, R.id.nav_projects),
        "request_detail" to Destination(R.id.requestDetailFragment, R.id.action_open_request_detail, R.id.nav_projects),
        "comparison" to Destination(R.id.comparisonFragment, R.id.action_open_comparison, R.id.nav_projects),
        "sign" to Destination(R.id.signFragment, R.id.action_open_sign, R.id.nav_projects),
        "approval_group" to Destination(R.id.approvalGroupFragment, R.id.action_open_approval_group, R.id.nav_projects),
        "verification" to Destination(R.id.verificationFragment, R.id.action_open_verification, R.id.nav_projects),
        "card" to Destination(R.id.cardFragment, R.id.action_open_card, R.id.nav_card),
        "card_auth" to Destination(R.id.cardAuthFragment, R.id.action_open_card_auth, R.id.nav_card),
        "profile" to Destination(R.id.profileFragment, R.id.action_open_profile, R.id.nav_card),
        "photo" to Destination(R.id.photoFragment, R.id.action_open_photo, R.id.nav_card),
        "change_pin" to Destination(R.id.changePinFragment, R.id.action_open_change_pin, R.id.nav_card),
        "history" to Destination(R.id.historyFragment, R.id.action_open_history, R.id.nav_projects),
        "more" to Destination(R.id.moreFragment, R.id.action_open_more, R.id.nav_account),
        "connection" to Destination(R.id.connectionFragment, R.id.action_open_connection, R.id.nav_graph),
        "ui_states" to Destination(R.id.uiStatesFragment, R.id.action_open_ui_states, R.id.nav_account),
        "artifacts" to Destination(R.id.artifactsFragment, R.id.action_open_artifacts, R.id.nav_projects),
        "upload" to Destination(R.id.uploadFragment, R.id.action_open_upload, R.id.nav_projects),
        "deployments" to Destination(R.id.deploymentsFragment, R.id.action_open_deployments, R.id.nav_projects),
        "prepare" to Destination(R.id.prepareFragment, R.id.action_open_prepare, R.id.nav_projects),
        "deployment_detail" to Destination(R.id.deploymentDetailFragment, R.id.action_open_deployment_detail, R.id.nav_projects),
        "rollback" to Destination(R.id.rollbackFragment, R.id.action_open_rollback, R.id.nav_projects),
        "investigation" to Destination(R.id.investigationFragment, R.id.action_open_investigation, R.id.nav_projects),
    )

    val topLevelDestinations = setOf(
        R.id.homeFragment, R.id.workFragment, R.id.projectsFragment, R.id.cardHubFragment, R.id.moreFragment
    )

    val tabGraphs = setOf(
        R.id.nav_home, R.id.nav_work, R.id.nav_projects, R.id.nav_card, R.id.nav_account
    )

    fun routeFor(destinationId: Int): String? =
        destinations.entries.firstOrNull { it.value.id == destinationId }?.key
}
