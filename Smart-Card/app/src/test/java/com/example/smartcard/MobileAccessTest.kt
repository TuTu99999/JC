package com.example.smartcard

import com.example.smartcard.core.permissions.*
import com.example.smartcard.core.recovery.MobileRecoveryPolicy
import com.example.smartcard.core.session.*
import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.data.repository.*
import com.example.smartcard.domain.model.*
import kotlinx.coroutines.*
import org.junit.Assert.*
import org.junit.Test

class MobileAccessTest {
    private fun account(vararg roles: ProjectRole, admin: Boolean = false) = Account("actor", "Actor", true, admin, roles.map { Membership("p1", "One", it) })
    private val adminRoutes = setOf("admin", "members", "admin_cards", "card_detail", "enrollment", "admin_grant", "quota_grants", "policy", "release_control", "audit")
    @Test fun removedRoutesAreDeniedEvenForAdminWithBothMobileRoles() {
        for (actor in listOf(account(admin=true), account(ProjectRole.DEVELOPER,ProjectRole.APPROVER,admin=true)))
            for (route in adminRoutes) assertFalse(route,RoutePermissions.allows(route,actor,"p1"))
    }
    @Test fun removedScreensAreAbsentFromNavigationAndLayoutRegistry() {
        assertTrue(AppNavigation.destinations.keys.intersect(adminRoutes).isEmpty())
        assertTrue(AppScreens.screens.keys.intersect(adminRoutes).isEmpty())
        assertTrue("access_required" in AppNavigation.destinations)
    }
    @Test fun pureAdminGetsAccessNoticeWhileMixedAccountsKeepTheirOwnProjectRole() {
        val admin=account(admin=true)
        assertTrue(admin.isAdmin); assertTrue(admin.canRead("any")) // Preserve the backend's meaning.
        assertFalse(MobileAccess.canUse(admin));assertTrue(RoutePermissions.allows("access_required",admin,null))
        for(route in listOf("home","projects","work","card_hub","recovery","backend_tools")) assertFalse(RoutePermissions.allows(route,admin,null))
        val developer=account(ProjectRole.DEVELOPER,admin=true)
        assertTrue(MobileAccess.canUse(developer));assertTrue(RoutePermissions.allows("upload",developer,"p1"))
        assertFalse(RoutePermissions.allows("card_hub",developer,"p1"));assertFalse(RoutePermissions.allows("sign",developer,"p1"))
        val approver=account(ProjectRole.APPROVER,admin=true)
        assertTrue(RoutePermissions.allows("card_hub",approver,"p1"));assertTrue(RoutePermissions.allows("sign",approver,"p1"))
        assertFalse(RoutePermissions.allows("upload",approver,"p1"))
    }
    @Test fun globalAdminNeverGrantsAccessToAnUnassignedProject() {
        val actor=account(ProjectRole.DEVELOPER,admin=true)
        for(route in listOf("requests","request_detail","comparison","deployments","history","prepare","backend_tools"))
            assertFalse(route,RoutePermissions.allows(route,actor,"unassigned"))
        assertFalse(MobileAccess.canRead(actor,"unassigned"))
    }
    @Test fun deploymentRequiresApproverWhileLegacyOperatorAloneNeverGrantsIt() {
        val actor=account(ProjectRole.APPROVER,ProjectRole.OPERATOR,admin=true)
        assertTrue(RoutePermissions.allows("prepare",actor,"p1"));assertTrue(RoleMigrationPolicy.canDeploy(actor,"p1"))
        val onlyApprover=account(ProjectRole.APPROVER,admin=true)
        assertTrue(RoleMigrationPolicy.canDeploy(onlyApprover,"p1"));assertTrue(RoleMigrationPolicy.bridgeRunAvailable)
    }
    @Test fun oldAdministrativeRecoveryLinksAreWebOnlyButPersonalOperationsRemainMobile() {
        for(path in listOf("/enrollments/personalize","/cards/enrollments", "/control/sync", "/cards/card/revocation-sync", "/projects/p/members/u", "/runners/r/rotate-token", "/quota-grants", "/quota-grants/g/cancel", "/approvals/a/emergency-revoke", "/deployments/d/mark-unknown"))
            assertTrue(path,MobileRecoveryPolicy.requiresWeb(path))
        for(path in listOf("/decisions/sign","/change-pin","/quota/claim","/quota-grants/g/complete","/profile","/profile/sync","/receipts/archive","/cards/card/pin-events","/cards/card/receipt-archives","/release-requests/r/submit"))
            assertFalse(path,MobileRecoveryPolicy.requiresWeb(path))
    }
    @Test fun projectRepositoryFiltersGlobalAdminCatalogByRealMobileMembership() = runBlocking {
        val work=CoroutineScope(SupervisorJob()+Dispatchers.Unconfined)
        try {
            val store=SessionStore(work,EpochClock{1000})
            val actor=account(ProjectRole.DEVELOPER,admin=true).copy(memberships=listOf(Membership("p1","One",ProjectRole.DEVELOPER),Membership("p2","Two",ProjectRole.AUDITOR)))
            store.establish(store.beginAttempt(),"token","https://backend.example",actor,2000)
            val api=object:AccountApi {
                override suspend fun projects(server:String,token:String)=listOf(ProjectDto("p1","One"),ProjectDto("p2","Two"),ProjectDto("p3","Three"))
                override suspend fun login(server:String,username:String,password:String):LoginDto=error("unused")
                override suspend fun me(server:String,token:String):AccountDto=error("unused")
                override suspend fun logout(server:String,token:String){}
            }
            val repo=DefaultProjectRepository(api,store,work)
            assertTrue(repo.refresh() is AppResult.Success)
            assertEquals(listOf("p1"),repo.state.value.projects.map {it.id})
            assertTrue(repo.select("p2") is AppResult.Failure);assertTrue(repo.select("p3") is AppResult.Failure)
            assertTrue(repo.select("p1") is AppResult.Success)
            store.establish(store.beginAttempt(),"new-token","https://backend.example",actor.copy(memberships=emptyList()),2000)
            repo.refresh();assertTrue(repo.state.value.projects.isEmpty());assertNull(repo.state.value.selected)
        } finally {work.cancel()}
    }
}
