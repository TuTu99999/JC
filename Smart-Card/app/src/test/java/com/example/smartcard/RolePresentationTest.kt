package com.example.smartcard

import com.example.smartcard.core.permissions.*
import com.example.smartcard.domain.model.*
import org.junit.Assert.*
import org.junit.Test

class RolePresentationTest {
    private fun account(vararg roles: ProjectRole, admin: Boolean = false) = Account("actor", "Actor", true, admin, roles.map { Membership("p1", "Project", it) })
    @Test fun adminOnlyHasNoMobileFeaturesOrCardService() {
        val actor = account(admin = true)
        assertTrue(RoleUiPolicy.workspace(actor, "p1").isEmpty())
        assertFalse(RoleUiPolicy.canConfigureService(actor, "p1"))
    }
    @Test fun globalAdminDoesNotChangeDeveloperOrApproverPresentation() {
        for (role in listOf(ProjectRole.DEVELOPER, ProjectRole.APPROVER)) {
            val member = account(role)
            assertEquals(RoleUiPolicy.workspace(member, "p1"), RoleUiPolicy.workspace(member.copy(isAdmin = true), "p1"))
        }
    }
    @Test fun multipleRolesCombine() {
        val developer = account(ProjectRole.DEVELOPER); val approver = account(ProjectRole.APPROVER)
        val combined = account(ProjectRole.DEVELOPER, ProjectRole.APPROVER)
        assertEquals(RoleUiPolicy.workspace(developer, "p1") + RoleUiPolicy.workspace(approver, "p1"), RoleUiPolicy.workspace(combined, "p1"))
    }
    @Test fun legacyRolesAloneDoNotBecomeMobileRoles() {
        for (role in listOf(ProjectRole.OPERATOR, ProjectRole.AUDITOR)) {
            val actor = account(role, admin = true)
            assertTrue(RoleUiPolicy.workspace(actor, "p1").isEmpty())
            assertFalse(RoleUiPolicy.canConfigureService(actor, "p1"))
            assertFalse(RoleUiPolicy.toolVisible(BackendTool.CSV, actor, "p1"))
        }
    }
    @Test fun noProjectDoesNotInferRoleFromAnotherMembership() {
        val actor = account(ProjectRole.DEVELOPER, ProjectRole.APPROVER)
        assertFalse(RoleUiPolicy.workspace(actor, null).any { it in setOf(WorkspaceFeature.QUOTA, WorkspaceFeature.PROFILE, WorkspaceFeature.DEPLOYMENTS, WorkspaceFeature.ARTIFACTS) })
    }
    @Test fun membershipRemovalClosesMobileAccessWithoutPromotingAdmin() {
        val actor = account(ProjectRole.APPROVER, admin = true).copy(memberships = emptyList())
        assertTrue(RoleUiPolicy.workspace(actor, "p1").isEmpty())
        assertFalse(RoleUiPolicy.toolVisible(BackendTool.DECISION_COMPLETE, actor, "p1"))
        assertFalse(RoleUiPolicy.canConfigureService(actor, "p1"))
    }
    @Test fun advancedToolsStayFiltered() {
        val developer = account(ProjectRole.DEVELOPER, admin = true)
        assertFalse(RoleUiPolicy.toolVisible(BackendTool.RUNNERS, developer, "p1"))
        assertFalse(RoleUiPolicy.toolVisible(BackendTool.OWN_QUOTA, developer, "p1"))
        assertTrue(RoleUiPolicy.toolVisible(BackendTool.ARTIFACTS, developer, "p1"))
    }
}
