package com.example.smartcard

import com.example.smartcard.core.permissions.RoutePermissions
import com.example.smartcard.domain.model.*
import org.junit.Assert.*
import org.junit.Test

class BackendToolsRulesTest {
    private val owner=Account("owner","Owner",true,false,listOf(Membership("p","P",ProjectRole.APPROVER)))
    private val admin=Account("admin","Admin",true,true,emptyList())
    private fun request(action:BackendAction,fields:Map<String,String> = emptyMap(),proof:String?=null)=BackendRequest(action,"id",fields,proof)
    @Test fun advancedCardToolsNeedSelectedApproverProject() {
        assertTrue(RoutePermissions.allows("backend_tools",owner,null))
        assertFalse(BackendRules.permitted(BackendTool.OWN_QUOTA,owner,null))
        assertTrue(BackendRules.permitted(BackendTool.OWN_QUOTA,owner,"p"))
        assertFalse(BackendRules.permitted(BackendTool.CSV,owner,"other"))
        assertTrue(BackendRules.permitted(BackendTool.CSV,owner,"p"))
    }
    @Test fun administrativeToolsAreRejectedForAllMobileAccounts() {
        for (actor in listOf(admin, owner, owner.copy(isAdmin=true))) {
            BackendTool.entries.filter { it.admin }.forEach { assertFalse(it.name, BackendRules.permitted(it,actor,"p")) }
            BackendAction.entries.filter { it.tool.admin }.forEach { assertFalse(it.name, BackendRules.command(request(it, mapOf("reason" to "Reason"),"proof"),actor,"p",BackendRecord("id","Record",emptyMap(),actor.id,"ACTIVE",1))) }
        }
    }
    @Test fun adminOnlyAndInactiveAccountsCannotOpenAnyAdvancedTool() {
        for(actor in listOf(admin, owner.copy(active=false))) BackendTool.entries.forEach { assertFalse(BackendRules.permitted(it,actor,"p")) }
        assertFalse(BackendRules.permitted(BackendTool.VERIFICATION_TEST,owner,"p",false))
    }
    @Test fun ownerCannotSubmitAnotherCardsReceiptsEvenWithGlobalAdminFlag() {
        val other=BackendRecord("c","Card",emptyMap(),"other","ACTIVE",1)
        val actor=owner.copy(isAdmin=true)
        assertFalse(BackendRules.command(request(BackendAction.ARCHIVE_RECEIPTS,proof="proof"),actor,"p",other))
        assertTrue(BackendRules.command(request(BackendAction.ARCHIVE_RECEIPTS,proof="proof"),actor,"p",other.copy(ownerId=actor.id)))
    }
    @Test fun claimTicketNeedsPendingOwnedGrant() {
        val grant=BackendRecord("g","Grant",emptyMap(),owner.id,"PENDING_ACCEPTANCE")
        assertTrue(BackendRules.command(request(BackendAction.CLAIM_TICKET),owner,"p",grant))
        assertFalse(BackendRules.command(request(BackendAction.CLAIM_TICKET),owner,"p",grant.copy(ownerId="other")))
        assertFalse(BackendRules.command(request(BackendAction.CLAIM_TICKET),owner,"p",grant.copy(status="ACCEPTED")))
    }
    @Test fun completedGrantCannotBeSubmittedAgainAndTicketAloneIsNotCompletion() {
        val grant=BackendRecord("g","Grant",mapOf("operation_id" to "op"),owner.id,"CLAIMING")
        assertTrue(BackendRules.command(request(BackendAction.COMPLETE_GRANT,proof="proof"),owner,"p",grant))
        assertFalse(BackendRules.command(request(BackendAction.COMPLETE_GRANT),owner,"p",grant))
        assertFalse(BackendRules.command(request(BackendAction.COMPLETE_GRANT,proof="proof"),owner,"p",grant.copy(status="ACCEPTED")))
        assertFalse(BackendRules.command(request(BackendAction.COMPLETE_GRANT,proof="proof"),owner,"p",grant.copy(fields=emptyMap())))
    }
}
