package com.example.smartcard

import android.os.Bundle
import android.view.View
import android.widget.TextView
import androidx.lifecycle.ViewModelProvider
import androidx.navigation.fragment.NavHostFragment
import androidx.recyclerview.widget.RecyclerView
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso
import androidx.test.espresso.action.ViewActions
import androidx.test.espresso.matcher.ViewMatchers.withId
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.smartcard.ui.approvals.ApprovalViewModel
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

@RunWith(AndroidJUnit4::class)
class LiveApprovalFlowTest {
    private val instrumentation get() = InstrumentationRegistry.getInstrumentation()
    private val app get() = instrumentation.targetContext.applicationContext as ReleasePassApplication
    @Test fun reviewAuthenticatePrepareRotateSignAndVerifyKeepDifferentOutcomes() = session { server, scenario, id ->
        reviewAndContinue(scenario, id)
        connect(scenario, server)
        click(scenario, R.id.approval_prepare)
        await(scenario) { model(it).state.value.challenge != null }
        val challenge = server.approvals.challenges.single().getString("id")
        click(scenario, R.id.approval_consent)
        Espresso.onView(withId(R.id.approval_sign)).perform(ViewActions.scrollTo(), ViewActions.click())
        Espresso.onView(withId(R.id.modal_pin)).perform(ViewActions.replaceText("123456"), ViewActions.closeSoftKeyboard())
        scenario.recreate()
        await(scenario) { model(it).state.value.challenge?.id == challenge }
        step(scenario) {
            assertNull(it.findViewById<View>(R.id.modal_pin))
            assertFalse(model(it).state.value.toString().contains("fixture-pairing"))
        }
        sign(scenario)
        await(scenario) { model(it).state.value.recorded != null }
        assertEquals(1, server.approvals.signCalls)
        assertEquals("ISSUED", server.approvals.approvals.single().getString("status"))
        capture("decision-recorded")
        click(scenario, R.id.approval_open_verify)
        await(scenario) { model(it).state.value.verification != null }
        step(scenario) {
            val result = model(it).state.value.verification!!
            assertTrue(result.checks.single { check -> check.name == "signature_valid" }.ok)
            assertFalse(result.canDeploy)
            assertEquals(it.getString(R.string.approval_deploy_denied), it.findViewById<TextView>(R.id.approval_summary).text.toString())
        }
        capture("verification-valid-signature-no-permission")
        server.approvals.hashValid = false; server.approvals.permitted = true
        click(scenario, R.id.approval_reload)
        await(scenario) { model(it).state.value.verification?.checks?.single { check -> check.name == "artifact_hash_valid" }?.ok == false }
        capture("verification-hash-mismatch")
    }
    @Test fun comparisonChangesInvalidateAcknowledgmentAndMandatoryPolicyBlocksContinue() = session { server, scenario, id ->
        open(scenario, "comparison", id)
        await(scenario) { it.findViewById<View>(R.id.approval_ack)?.isEnabled == true }
        click(scenario, R.id.approval_ack)
        server.approvals.version = "9".repeat(64)
        click(scenario, R.id.approval_continue)
        await(scenario) { (it.supportFragmentManager.findFragmentById(R.id.fragment_container) as NavHostFragment).navController.currentDestination?.id == R.id.signFragment && !model(it).state.value.loading }
        step(scenario) { assertFalse(model(it).state.value.acknowledged); assertFalse(it.findViewById<View>(R.id.approval_prepare).isEnabled) }
        assertTrue(server.approvals.challenges.isEmpty())
        server.approvals.warnings = listOf("CERTIFICATE_MISMATCH")
        open(scenario, "comparison", id)
        await(scenario) { model(it).state.value.review?.comparison?.warnings == listOf("CERTIFICATE_MISMATCH") }
        step(scenario) { assertFalse(it.findViewById<View>(R.id.approval_ack).isEnabled); assertFalse(it.findViewById<View>(R.id.approval_continue).isShown) }
        capture("comparison-policy-blocked")
    }
    @Test fun modifiedDescriptorHashCannotReachPinSigning() = session { server, scenario, id ->
        reviewAndContinue(scenario, id); connect(scenario, server)
        server.approvals.badChallengeHash = true
        click(scenario, R.id.approval_prepare)
        await(scenario) { model(it).state.value.error != null && !model(it).state.value.busy }
        step(scenario) { assertNull(model(it).state.value.challenge); assertFalse(it.findViewById<View>(R.id.approval_sign).isShown) }
        assertEquals(0, server.approvals.signCalls)
        server.approvals.badChallengeHash = false; server.approvals.challengeTtl = -1
        click(scenario, R.id.approval_prepare)
        await(scenario) { model(it).state.value.expired }
        step(scenario) { assertFalse(it.findViewById<View>(R.id.approval_sign).isEnabled) }
        assertEquals(0, server.approvals.signCalls)
    }
    @Test fun lostSignReplyIsReadBackWithoutRepeatingPinOrSigningAgain() = session { server, scenario, id ->
        reviewAndContinue(scenario, id); connect(scenario, server)
        click(scenario, R.id.approval_prepare)
        await(scenario) { model(it).state.value.challenge != null }
        server.approvals.dropSignReply = true
        sign(scenario)
        await(scenario) { model(it).state.value.uncertain && !model(it).state.value.busy }
        assertEquals(1, server.approvals.signCalls)
        step(scenario) { assertFalse(it.findViewById<View>(R.id.approval_sign).isEnabled); assertFalse(it.findViewById<View>(R.id.approval_prepare).isEnabled) }
        open(scenario, "request_detail", id)
        await(scenario) { it.findViewById<View>(R.id.detail_compare) != null }
        open(scenario, "sign", id)
        await(scenario) { it.findViewById<View>(R.id.approval_result)?.isShown == true && !model(it).state.value.loading }
        step(scenario) { assertTrue(model(it).state.value.attempted); assertEquals(server.approvals.challenges.single().getString("id"), model(it).state.value.challenge?.id) }
        click(scenario, R.id.approval_result)
        await(scenario) { model(it).state.value.recorded != null }
        assertEquals(1, server.approvals.signCalls)
    }
    @Test fun invalidPinAndDroppedPinResponseAreNeverRetriedAutomatically() = session { server, scenario, id ->
        reviewAndContinue(scenario, id); configure(scenario, server)
        authenticate(scenario, "000000")
        await(scenario) { model(it).state.value.error?.code == "PIN_INVALID" }
        assertEquals(1, server.approvals.pinCalls)
        assertNotNull(app.container.auth.state.value.session)
        Espresso.onView(withId(R.id.modal_pin)).check(androidx.test.espresso.assertion.ViewAssertions.doesNotExist())
        server.approvals.dropPinReply = true
        authenticate(scenario, "123456")
        await(scenario) { model(it).state.value.error?.code == "NETWORK_ERROR" }
        assertEquals(2, server.approvals.pinCalls)
        assertFalse(app.container.bridge.state.value.authenticated)
        assertEquals(0, server.approvals.signCalls)
    }
    @Test fun oldBridgeCannotApproveAndUnacceptedSignatureRemainsPending() = session { server, scenario, id ->
        server.approvals.unlimitedSigning = false
        reviewAndContinue(scenario, id); connect(scenario, server)
        step(scenario) { assertFalse(it.findViewById<View>(R.id.approval_prepare).isEnabled); model(it).prepare() }
        await(scenario) { model(it).state.value.error?.code == "CARD_UPGRADE_REQUIRED" }
        assertTrue(server.approvals.challenges.isEmpty())
        disconnect(scenario)
        await(scenario) { !app.container.bridge.state.value.connected }
        server.approvals.unlimitedSigning = true
        connect(scenario, server)
        click(scenario, R.id.approval_prepare)
        await(scenario) { model(it).state.value.challenge != null }
        server.approvals.backendAccepts = false
        sign(scenario)
        await(scenario) { model(it).state.value.error?.code == "CARD_SIGNED_BACKEND_REJECTED" }
        click(scenario, R.id.approval_result)
        await(scenario) { !model(it).state.value.busy }
        step(scenario) { assertNull(model(it).state.value.recorded); assertTrue(model(it).state.value.uncertain) }
        assertEquals(1, server.approvals.signCalls)
        capture("decision-pending-reconciliation")
    }
    @Test fun ownerCanRevokeDuringFreezeWithoutSigningQuota() = session { server, scenario, id ->
        reviewAndContinue(scenario, id); connect(scenario, server)
        click(scenario, R.id.approval_prepare)
        await(scenario) { model(it).state.value.challenge != null }
        sign(scenario)
        await(scenario) { model(it).state.value.recorded != null }
        server.releases.frozen = true
        open(scenario, "approval_group", id)
        await(scenario) { !model(it).state.value.loading && model(it).state.value.review?.approvals?.size == 1 }
        val approvalId = server.approvals.approvals.single().getString("id")
        await(scenario) { it.findViewById<RecyclerView>(R.id.approval_rows)?.findViewWithTag<View>("approval:$approvalId") != null }
        step(scenario) {
            val state = model(it).state.value
            assertTrue("Owner must be allowed to revoke", com.example.smartcard.domain.model.SigningRules.canRevoke(state.review!!, state.account!!, state.review.approvals.single()))
        }
        Espresso.onView(androidx.test.espresso.matcher.ViewMatchers.withTagValue(org.hamcrest.Matchers.`is`("approval:$approvalId" as Any))).perform(ViewActions.scrollTo(), ViewActions.click())
        Espresso.onView(withId(android.R.id.button1)).perform(ViewActions.click())
        await(scenario) { (it.supportFragmentManager.findFragmentById(R.id.fragment_container) as NavHostFragment).navController.currentDestination?.id == R.id.signFragment && !model(it).state.value.loading }
        disconnect(scenario)
        await(scenario) { !app.container.bridge.state.value.connected }
        server.approvals.unlimitedSigning = false
        connect(scenario, server)
        step(scenario) { it.findViewById<TextView>(R.id.approval_revoke_reason).text = "Withdraw my approval" }
        click(scenario, R.id.approval_prepare)
        await(scenario) { model(it).state.value.challenge?.action == "REVOKE_APPROVAL" }
        sign(scenario)
        await(scenario) { model(it).state.value.recorded?.kind == "REVOCATION" }
        assertEquals("REVOKED", server.approvals.approvals.single().getString("status"))
        assertEquals(2, server.approvals.signCalls)
        capture("revocation-recorded")
    }
    private fun session(block: (ContractBackend, ActivityScenario<MainActivity>, String) -> Unit) {
        runBlocking { app.container.auth.logout() }; app.container.bridge.forget()
        ContractBackend().use { server ->
            val row = server.releases.seed("p2", "other", "PENDING_APPROVAL").put("approver_ids", org.json.JSONArray(listOf("alpha", "reviewer2")))
            try {
                ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                    await(scenario) { it.findViewById<View>(R.id.login_submit) != null }
                    step(scenario) {
                        configureFixtureBackend(it, server.url)
                        it.findViewById<TextView>(R.id.login_username).text = "alpha"
                        it.findViewById<TextView>(R.id.login_password).text = "fixture-password"
                        it.findViewById<View>(R.id.login_submit).performClick()
                    }
                    await(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list)?.findViewWithTag<View>("p2") != null }
                    step(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list).findViewWithTag<View>("p2").performClick() }
                    await(scenario) { it.findViewById<TextView>(R.id.workspace_project)?.text.toString() == "Orion" }
                    block(server, scenario, row.getString("id"))
                }
            } finally { runBlocking { app.container.auth.logout() }; app.container.bridge.forget(); app.container.settings.baseUrl = BuildConfig.BACKEND_BASE_URL }
        }
    }
    private fun open(s: ActivityScenario<MainActivity>, route: String, id: String) = step(s) { it.navigate(route, Bundle().apply { putString("request_id", id) }) }
    private fun reviewAndContinue(s: ActivityScenario<MainActivity>, id: String) {
        open(s, "comparison", id)
        await(s) { it.findViewById<View>(R.id.approval_ack)?.isEnabled == true && !model(it).state.value.loading }
        capture("comparison-no-baseline")
        click(s, R.id.approval_ack); click(s, R.id.approval_continue)
        await(s) { it.findViewById<View>(R.id.approval_card_select)?.isShown == true && !model(it).state.value.loading }
    }
    private fun configure(s: ActivityScenario<MainActivity>, server: ContractBackend) {
        step(s) { configureFixtureBridge(it, server.url); it.navigate("connection") }
        await(s) { it.findViewById<View>(R.id.approval_connect)?.isShown == true }
        click(s, R.id.approval_connect)
        await(s) { app.container.bridge.state.value.connected }
        step(s) { it.onSupportNavigateUp() }
        await(s) { it.findViewById<View>(R.id.approval_auth_submit) != null }
    }
    private fun disconnect(s: ActivityScenario<MainActivity>) {
        step(s) { it.navigate("connection") }
        await(s) { it.findViewById<View>(R.id.approval_disconnect)?.isShown == true }
        click(s, R.id.approval_disconnect)
        Espresso.onView(withId(android.R.id.button1)).perform(ViewActions.click())
        await(s) { !app.container.bridge.state.value.connected }
        step(s) { it.onSupportNavigateUp() }
    }
    private fun connect(s: ActivityScenario<MainActivity>, server: ContractBackend) {
        configure(s, server)
        authenticate(s, "123456")
        await(s) { app.container.bridge.state.value.authenticated && !model(it).state.value.busy }
    }
    private fun authenticate(s: ActivityScenario<MainActivity>, pin: String) {
        click(s, R.id.approval_auth_submit)
        Espresso.onView(withId(R.id.modal_pin)).perform(ViewActions.replaceText(pin), ViewActions.closeSoftKeyboard())
        Espresso.onView(withId(android.R.id.button1)).perform(ViewActions.click())
    }
    private fun sign(s: ActivityScenario<MainActivity>) {
        step(s) { val checkbox = it.findViewById<com.google.android.material.checkbox.MaterialCheckBox>(R.id.approval_consent); if (!checkbox.isChecked) checkbox.performClick() }
        Espresso.onView(withId(R.id.approval_sign)).perform(ViewActions.scrollTo(), ViewActions.click())
        Espresso.onView(withId(R.id.modal_pin)).perform(ViewActions.replaceText("123456"), ViewActions.closeSoftKeyboard())
        Espresso.onView(withId(android.R.id.button1)).perform(ViewActions.click())
    }
    private fun model(a: MainActivity): ApprovalViewModel {
        val fragment = (a.supportFragmentManager.findFragmentById(R.id.fragment_container) as NavHostFragment).childFragmentManager.primaryNavigationFragment!!
        return ViewModelProvider(fragment)[ApprovalViewModel::class.java]
    }
    private fun click(s: ActivityScenario<MainActivity>, id: Int) = step(s) { it.findViewById<View>(id).performClick() }
    private fun step(s: ActivityScenario<MainActivity>, block: (MainActivity) -> Unit) { instrumentation.waitForIdleSync(); s.onActivity(block); instrumentation.waitForIdleSync() }
    private fun await(s: ActivityScenario<MainActivity>, condition: (MainActivity) -> Boolean) {
        val until = System.currentTimeMillis() + 15_000
        do { var ready = false; s.onActivity { ready = condition(it) }; if (ready) return; instrumentation.waitForIdleSync(); Thread.sleep(30) } while (System.currentTimeMillis() < until)
        fail("Approval screen did not reach expected state")
    }
    private fun capture(name: String) {
        if (InstrumentationRegistry.getArguments().getString("capture_layouts") != "true") return
        instrumentation.waitForIdleSync()
        instrumentation.runOnMainSync {
            val activity = androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(androidx.test.runner.lifecycle.Stage.RESUMED).firstOrNull() as? MainActivity
            val fragment = (activity?.supportFragmentManager?.findFragmentById(R.id.fragment_container) as? NavHostFragment)?.childFragmentManager?.primaryNavigationFragment
            (fragment?.view as? androidx.core.widget.NestedScrollView)?.scrollTo(0, 0)
        }
        Thread.sleep(150)
        val bitmap = instrumentation.uiAutomation.takeScreenshot() ?: return
        val dir = File(app.getExternalFilesDir(null), "approval-previews").apply { mkdirs() }
        File(dir, "$name.png").outputStream().use { bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }; bitmap.recycle()
    }
}
