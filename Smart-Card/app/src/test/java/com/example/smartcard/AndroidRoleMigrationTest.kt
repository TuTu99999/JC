package com.example.smartcard

import com.example.smartcard.core.permissions.RoutePermissions
import com.example.smartcard.domain.model.*
import com.example.smartcard.ui.workspace.*
import org.junit.Assert.*
import org.junit.Test

class AndroidRoleMigrationTest {
    private fun account(vararg roles: ProjectRole, admin: Boolean = false) = Account("actor", "Actor", true, admin,
        roles.map { Membership("p1", "Project", it) })
    private fun routes(page: WorkspacePage, actor: Account, project: String? = "p1") =
        WorkspaceContent.sections(page, actor, project).flatMap { it.actions }.map { it.route }

    @Test fun approverCanPrepareAndDispatchWithMigratedNativeBridge() {
        val actor = account(ProjectRole.APPROVER)
        assertTrue(RoutePermissions.allows("prepare", actor, "p1"))
        assertTrue(RoleMigrationPolicy.canDeploy(actor, "p1"))
        assertFalse(RoleMigrationPolicy.deploymentPending(actor, "p1"))
        val deployment = WorkspaceContent.sections(WorkspacePage.WORK, actor, "p1").flatMap { it.actions }.single { it.route == "deployments" }
        assertEquals(0, deployment.body)
        assertFalse(RoleMigrationPolicy.deploymentPending(actor, "p2"))
    }
    @Test fun legacyRolesStayReadableWithoutBecomingNewRoles() {
        val actor = account(ProjectRole.OPERATOR, ProjectRole.AUDITOR)
        assertFalse(RoleMigrationPolicy.canDeploy(actor, "p1"))
        assertFalse(RoleMigrationPolicy.canDeploy(actor, "p2"))
        assertFalse(actor.hasRole("p1", ProjectRole.APPROVER))
        assertFalse(RoutePermissions.allows("sign", actor, "p1"))
        assertEquals(setOf(ProjectRole.OPERATOR, ProjectRole.AUDITOR), RoleMigrationPolicy.legacyRoles(actor, "p1"))
    }
    @Test fun newAssignmentsRejectOldRolesButAllowRemovingAnExistingOldGrant() {
        val admin = account(admin = true)
        val data = Administration(users = listOf(ManagedUser("member", "Member", true, false)),
            members = listOf(ProjectMember("member", "Member", null, setOf(ProjectRole.OPERATOR))))
        for (role in ProjectRole.entries) {
            val result = AccountFeatureRules.validate(AdminCommand(AdminAction.ADD_ROLE, "member", mapOf("role" to role.name)), admin, data)
            if (role in RoleMigrationPolicy.assignableRoles) assertNull(result) else assertEquals("VALIDATION_ERROR", result)
        }
        assertNull(AccountFeatureRules.validate(AdminCommand(AdminAction.REMOVE_ROLE, "member", mapOf("role" to "OPERATOR")), admin, data))
    }
    @Test fun workAndCardHubsRespectProjectMembershipAndKeepAdminSeparate() {
        val actor = account(ProjectRole.DEVELOPER).copy(memberships = listOf(
            Membership("p1", "One", ProjectRole.DEVELOPER), Membership("p2", "Two", ProjectRole.APPROVER)))
        assertTrue("upload" in routes(WorkspacePage.WORK, actor))
        assertFalse("quota" in routes(WorkspacePage.WORK, actor))
        assertTrue(routes(WorkspacePage.CARD, actor).isEmpty())
        assertFalse("quota" in routes(WorkspacePage.CARD, actor, "p2"))
        val admin = account(admin = true)
        assertTrue(routes(WorkspacePage.CARD, admin, null).isEmpty())
        assertFalse(RoleMigrationPolicy.canDeploy(admin, "p1"))
        assertFalse(RoutePermissions.allows("sign", admin, "p1"))
    }
    @Test fun multiRoleHubsHaveDistinctActionsAndNoImplicitAdminAccess() {
        val actor = account(ProjectRole.DEVELOPER, ProjectRole.APPROVER)
        val sections = WorkspaceContent.sections(WorkspacePage.WORK, actor, "p1")
        assertEquals(2, sections.size)
        assertEquals(listOf("mine", "pending"), sections.flatMap { it.actions }.filter { it.route == "requests" }.map { it.filter })
        assertFalse("admin" in routes(WorkspacePage.WORK, actor))
        assertTrue(WorkspaceContent.sections(WorkspacePage.WORK, actor.copy(active = false), "p1").isEmpty())
    }
    @Test fun noProjectDoesNotInferApproverFromAnotherProject() {
        val actor = account(ProjectRole.APPROVER)
        assertTrue(RoutePermissions.allows("home", actor, null))
        assertFalse(RoutePermissions.allows("home", actor, "other"))
        assertFalse(RoutePermissions.allows("card_hub", actor, null))
        assertFalse("quota" in routes(WorkspacePage.WORK, actor, null))
        assertTrue(routes(WorkspacePage.CARD, actor, null).isEmpty())
    }
    @Test fun pinPolicyDistinguishesLegacyAuthenticationFromNewPinCreation() {
        assertTrue(CardPinPolicy.existing("123456789012"))
        assertFalse(CardPinPolicy.new("123456789012"))
        assertTrue(CardPinPolicy.new("012345"))
        for (pin in listOf("12345", "1234567", "１２３４５６", "12345a", " 123456")) assertFalse(CardPinPolicy.new(pin))
    }
    @Test fun personalProfileOnlyAllowsEmailChanges() {
        val profile = PersonalProfile("Owner", "NV001", "old@example.com", "IT", "Approver", null, null, 1, null, null, null)
        val email = ProfileDraft("Owner", "new@example.com", "IT", "Approver", 1)
        assertTrue(AccountFeatureRules.emailOnly(profile, email))
        assertFalse(AccountFeatureRules.emailOnly(profile, email.copy(name = "Someone else")))
        assertFalse(AccountFeatureRules.emailOnly(profile, email.copy(department = "Other")))
        assertFalse(AccountFeatureRules.emailOnly(profile, email.copy(title = "Admin")))
    }
    @Test fun assignedQueueExcludesOwnRequestsCompletedSignaturesAndInvalidatedRounds() {
        val actor = account(ProjectRole.APPROVER)
        val pending = ReleaseRequest("pending", "release", "p1", "apk", "env", "device", "developer", listOf(actor.id),
            "Reason", "RELEASE", "PENDING_APPROVAL", 1, emptyList(), 1, 0, "PENDING", false, false)
        val state = com.example.smartcard.ui.releases.ReleaseScreenState(account = actor, filter = "pending", requests = listOf(
            pending, pending.copy(id = "self", requesterId = actor.id),
            pending.copy(id = "signed", signedApproverIds = listOf(actor.id), status = "PARTIALLY_APPROVED"),
            pending.copy(id = "other", approverIds = listOf("other")), pending.copy(id = "invalidated", invalidated = true),
            pending.copy(id = "approved", status = "APPROVED")))
        assertEquals(listOf(pending), state.visibleRequests)
    }
}
