package com.example.smartcard

import com.example.smartcard.domain.model.*
import com.example.smartcard.core.permissions.RoutePermissions
import org.junit.Assert.*
import org.junit.Test

class AccountFeatureRulesTest {
    private val actor=Account("admin","Admin",true,true,emptyList())
    private val users=listOf(ManagedUser("admin","Admin",true,true),ManagedUser("member","Member",true,false))
    private val base=Administration(users=users,members=listOf(ProjectMember("member","Member",null,setOf(ProjectRole.APPROVER))),
        environments=listOf(ReleaseEnvironment("env","project","Production")),devices=listOf(ReleaseDevice("device","env","Pixel","emulator-123","runner")),
        runners=listOf(RunnerSummary("runner","Runner",true,1)),apkPolicy=ApkPolicy("com.example.test","a".repeat(64),2),approvalPolicy=ApprovalPolicy(3,mapOf("env" to 2)),control=ReleaseControl(false,4,null,null,null))
    @Test fun adminCannotDisableSelfOrGrantImplicitProjectRoles() {
        assertEquals("FORBIDDEN",validate(AdminCommand(AdminAction.USER_STATE,"admin",mapOf("active" to "false"))))
        assertNull(validate(AdminCommand(AdminAction.USER_STATE,"member",mapOf("active" to "false"))))
        assertFalse(actor.hasRole("project",ProjectRole.OPERATOR))
        assertFalse(RoutePermissions.allows("change_pin",actor,"project"))
        assertFalse(RoutePermissions.allows("profile",actor,null))
        assertFalse(RoutePermissions.allows("recovery",actor,null))
    }
    @Test fun onlyActiveAdminCanMutate() {
        val command=AdminCommand(AdminAction.CREATE_PROJECT,fields=mapOf("name" to "Project"))
        assertNull(validate(command))
        assertEquals("FORBIDDEN",AccountFeatureRules.validate(command,actor.copy(isAdmin=false),base))
        assertEquals("FORBIDDEN",AccountFeatureRules.validate(command,actor.copy(active=false),base))
    }
    @Test fun membershipRemovalRequiresActuallyAssignedRole() {
        assertNull(validate(AdminCommand(AdminAction.REMOVE_ROLE,"member",mapOf("role" to "APPROVER"))))
        assertEquals("VALIDATION_ERROR",validate(AdminCommand(AdminAction.REMOVE_ROLE,"member",mapOf("role" to "OPERATOR"))))
        assertEquals("VALIDATION_ERROR",validate(AdminCommand(AdminAction.ADD_ROLE,"foreign",mapOf("role" to "APPROVER"))))
        assertEquals("VALIDATION_ERROR",validate(AdminCommand(AdminAction.ADD_ROLE,"member",mapOf("role" to "ADMIN"))))
    }
    @Test fun apkAndApprovalPolicyRequireCurrentVersionAndOwnedEnvironments() {
        val apk=AdminCommand(AdminAction.APK_POLICY,fields=mapOf("package_name" to "com.example.app","certificate_sha256" to "b".repeat(64)),version=2)
        assertNull(validate(apk));assertEquals("VERSION_CONFLICT",validate(apk.copy(version=1)))
        assertEquals("VALIDATION_ERROR",validate(apk.copy(fields=apk.fields+ ("certificate_sha256" to "invalid"))))
        val policy=AdminCommand(AdminAction.APPROVAL_POLICY,fields=mapOf("env" to "2"),version=3)
        assertNull(validate(policy));assertEquals("VERSION_CONFLICT",validate(policy.copy(fields=mapOf("foreign" to "2"))))
        assertEquals("VERSION_CONFLICT",validate(policy.copy(fields=mapOf("env" to "3"))))
    }
    @Test fun bindingRejectsForeignDeviceAndDisabledRunner() {
        val command=AdminCommand(AdminAction.BIND_RUNNER,"device",mapOf("runner_id" to "runner"))
        assertNull(validate(command))
        assertEquals("VALIDATION_ERROR",validate(command.copy(resource="other")))
        assertEquals("VALIDATION_ERROR",AccountFeatureRules.validate(command,actor,base.copy(runners=base.runners.map { it.copy(active=false) })))
        assertEquals("FORM_DEVICE",validate(AdminCommand(AdminAction.CREATE_DEVICE,"env",mapOf("name" to "Pixel","serial" to "physical-phone"))))
    }
    @Test fun personalProfileKeepsVersionAndBackendBounds() {
        val profile=ProfileDraft("Name","mail@example.com","Department","Title",1)
        assertTrue(AccountFeatureRules.validProfile(profile))
        assertFalse(AccountFeatureRules.validProfile(profile.copy(name=" ")))
        assertFalse(AccountFeatureRules.validProfile(profile.copy(email="a".repeat(255))))
        assertFalse(AccountFeatureRules.validProfile(profile.copy(title="a".repeat(129))))
        assertFalse(AccountFeatureRules.validProfile(profile.copy(version=0)))
    }
    private fun validate(command:AdminCommand)=AccountFeatureRules.validate(command,actor,base)
}
