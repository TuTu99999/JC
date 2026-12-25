package com.example.smartcard.core.permissions

import com.example.smartcard.domain.model.*

object RoutePermissions {
    private val removed = setOf("admin", "members", "admin_cards", "card_detail", "enrollment", "admin_grant", "quota_grants", "quota", "quota_claim", "quota_history", "policy", "release_control", "audit")
    private val developer = setOf("request_form", "upload", "rollback")
    private val approver = setOf("sign", "card_hub", "card", "card_auth", "change_pin", "profile", "photo")
    fun allows(route: String, account: Account, projectId: String?): Boolean {
        if (!account.active || route in removed) return false
        if (route in setOf("login", "access_required")) return true
        if (!MobileAccess.canUse(account)) return false
        if (route in setOf("home", "projects", "work", "more", "connection", "backend_tools", "recovery", "change_password"))
            return projectId == null || MobileAccess.canRead(account, projectId)
        // Own archived evidence/profile remain available without an active project.
        if (route in setOf("profile", "photo") && projectId == null)
            return account.memberships.any { it.role == ProjectRole.APPROVER }
        if (projectId == null || !MobileAccess.canRead(account, projectId)) return false
        return when (route) {
            in developer -> account.hasRole(projectId, ProjectRole.DEVELOPER)
            in approver -> account.hasRole(projectId, ProjectRole.APPROVER)
            "prepare" -> account.hasRole(projectId, ProjectRole.APPROVER)
            else -> route in setOf("project_overview", "requests", "request_detail", "comparison", "approval_group", "verification", "artifacts", "deployments", "deployment_detail", "investigation", "history")
        }
    }
}
