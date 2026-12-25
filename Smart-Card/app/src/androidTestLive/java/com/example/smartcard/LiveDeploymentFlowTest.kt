package com.example.smartcard

import android.os.Bundle
import android.view.View
import android.widget.TextView
import androidx.lifecycle.ViewModelProvider
import androidx.navigation.fragment.NavHostFragment
import androidx.recyclerview.widget.RecyclerView
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso
import androidx.test.espresso.action.ViewActions.*
import androidx.test.espresso.matcher.ViewMatchers.withId
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.smartcard.domain.model.*
import com.example.smartcard.ui.deployments.*
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

@RunWith(AndroidJUnit4::class)
class LiveDeploymentFlowTest {
    private val instrumentation get() = InstrumentationRegistry.getInstrumentation()
    private val app get() = instrumentation.targetContext.applicationContext as ReleasePassApplication

    @Test fun operatorPreparesGroupRetriesSameKeyAndReadsActualRunnerResult() = session("operator") { server, s ->
        val request = server.deployments.approved()
        step(s) { it.navigate("prepare", Bundle().apply { putString("request_id", request.getString("id")) }) }
        await(s) { state(it)?.context?.draft() != null && state(it)?.loading == false }
        assertFalse(server.calls.any { it.path == "/runners" || it.path == "/users" })
        step(s) { it.findViewById<View>(R.id.prepare_ack).performClick() }
        s.recreate()
        await(s) { state(it)?.acknowledged == true && it.findViewById<View>(R.id.prepare_run)?.isEnabled == true }
        capture("deployment-prepare")
        server.deployments.dropPrepare = true
        Espresso.onView(withId(R.id.prepare_run)).perform(scrollTo(), click()); confirm()
        await(s) { state(it)?.pending?.inFlight == false && state(it)?.busy == false }
        assertEquals(1, server.deployments.jobs.size)
        step(s) { it.onSupportNavigateUp(); it.navigate("deployments") }
        await(s) { it.findViewById<View>(R.id.deploy_resume)?.isEnabled == true }
        Espresso.onView(withId(R.id.deploy_resume)).perform(click()); confirm()
        await(s) { state(it)?.job != null && state(it)?.loading == false }
        val prepares = server.deployments.writes.filter { it.path.endsWith("/prepare") }
        assertEquals(2, prepares.size); assertEquals(prepares[0], prepares[1]); assertEquals(1, server.deployments.jobs.size)
        val body = org.json.JSONObject(prepares.first().body)
        assertEquals("group-${request.getString("id")}", body.getString("approval_group_id")); assertFalse(body.has("approval_id"))
        run(s, server.url)
        await(s) { state(it)?.job?.status == "STARTED" && state(it)?.busy == false }
        step(s) { assertEquals(it.getString(R.string.flow_job_started), it.findViewById<TextView>(R.id.deploy_status).text.toString()) }
        capture("deployment-started")
        val id = server.deployments.jobs.single().getString("id")
        server.deployments.jobs.single().put("status", "UNKNOWN")
        click(s, R.id.deploy_check)
        await(s) { state(it)?.job?.status == "UNKNOWN" }
        step(s) { assertFalse(it.findViewById<View>(R.id.deploy_run).isShown) }
        capture("deployment-unknown")
        server.deployments.finish(id, "SUCCEEDED")
        click(s, R.id.deploy_check)
        await(s) { state(it)?.job?.status == "SUCCEEDED" }
        step(s) { assertTrue(it.findViewById<TextView>(R.id.deploy_details).text.contains("a".repeat(64))); assertFalse(it.findViewById<View>(R.id.deploy_run).isShown) }
        capture("deployment-succeeded")
        assertEquals(1, server.deployments.runCalls)
        assertFalse(server.calls.any { it.path.startsWith("/runner/") })
    }
    @Test fun lostRunResponseCannotResendAfterRecreateOrNavigationAndPairingIsNotInDialog() = session("operator") { server, s ->
        val request = server.deployments.approved(); val job = server.deployments.seedJob(request, "PREPARED")
        openJob(s, job.getString("id")); await(s) { state(it)?.job != null }
        step(s) { configureFixtureBridge(it, server.url) }
        Espresso.onView(withId(R.id.deploy_run)).perform(scrollTo(), click())
        s.recreate()
        await(s) { it.findViewById<View>(R.id.deploy_details) != null }
        step(s) { assertNull(it.findViewById<View>(R.id.approval_pairing)) }
        run(s, server.url, "wrong-pairing")
        await(s) { state(it)?.error?.status == 401 && state(it)?.busy == false }
        step(s) { assertFalse(state(it)!!.runAttempted); assertNotNull(app.container.auth.state.value.session) }
        server.deployments.dropRun = true; server.deployments.leavePrepared = true
        run(s, server.url)
        await(s) { state(it)?.runAttempted == true && state(it)?.busy == false }
        assertEquals(2, server.deployments.runCalls)
        step(s) { assertFalse(it.findViewById<View>(R.id.deploy_run).isEnabled) }
        s.recreate()
        await(s) { state(it)?.runAttempted == true && state(it)?.loading == false }
        step(s) { it.navigate("home") }
        openJob(s, job.getString("id")); await(s) { state(it)?.runAttempted == true && state(it)?.loading == false }
        click(s, R.id.deploy_check)
        step(s) { assertFalse(it.findViewById<View>(R.id.deploy_run).isEnabled) }
        assertEquals(2, server.deployments.runCalls)
        assertEquals(1, server.deployments.jobs.size)
    }
    @Test fun developerCreatesSeparateRollbackDraftAndCanSubmitButCannotEditAsRelease() = session("alpha") { server, s ->
        val source = server.deployments.approved(); val old = server.deployments.seedJob(source)
        val latest = server.deployments.seedJob(server.deployments.approved())
        server.deployments.current[source.getString("device_id")] = latest.getString("id")
        step(s) { it.navigate("rollback", Bundle().apply { putString("deployment_id", old.getString("id")); putString("device_id", old.getString("device_id")) }) }
        await(s) { state(it)?.targetId == old.getString("id") && state(it)?.loading == false }
        step(s) { assertEquals(listOf(old.getString("id")), state(it)!!.targets.map { it.id }) }
        choose(s, R.id.rollback_approvers, listOf("reviewer1", "reviewer2"))
        step(s) { it.findViewById<TextView>(R.id.rollback_reason).text = "Restore stable build" }
        s.recreate()
        await(s) { state(it)?.approvers?.size == 2 && state(it)?.reason == "Restore stable build" }
        capture("rollback-form")
        server.deployments.dropRollback = true
        Espresso.onView(withId(R.id.rollback_submit)).perform(scrollTo(), click()); confirm()
        await(s) { state(it)?.pending?.inFlight == false && state(it)?.busy == false }
        step(s) { assertFalse(it.findViewById<View>(R.id.rollback_reason).isEnabled) }
        s.recreate()
        await(s) { it.findViewById<View>(R.id.deploy_resume)?.isEnabled == true }
        Espresso.onView(withId(R.id.deploy_resume)).perform(scrollTo(), click()); confirm()
        await(s) { it.findViewById<View>(R.id.detail_submit)?.isShown == true }
        val rollback = server.releases.rows.single { it.getString("action") == "ROLLBACK" }
        assertEquals("DRAFT", rollback.getString("status")); assertEquals(old.getString("id"), rollback.getString("target_deployment_id"))
        val writes = server.deployments.writes.filter { it.path == "/v2/rollback-requests" }
        assertEquals(2, writes.size); assertEquals(writes.first(), writes.last())
        step(s) { assertFalse(it.findViewById<View>(R.id.detail_edit).isShown) }
        step(s) {
            val text = it.findViewById<TextView>(R.id.detail_reason).text
            assertTrue(text.contains(old.getString("id"))); assertTrue(text.contains(latest.getString("id")))
        }
        Espresso.onView(withId(R.id.detail_submit)).perform(scrollTo(), click()); confirm()
        await(s) { rollback.getString("status") == "PENDING_APPROVAL" }
        assertEquals(0, server.deployments.runCalls)
        capture("rollback-pending-approval")
    }
    @Test fun historyShowsAllSixDeploymentStatesFiltersAndRemainsReadOnlyForAuditor() = session("beta", "p3") { server, s ->
        val row = server.deployments.approved("p3")
        val states = listOf("PREPARED", "STARTED", "SUCCEEDED", "FAILED", "UNKNOWN", "CANCELLED")
        states.forEach { status -> server.deployments.seedJob(row, status) }
        server.deployments.current[row.getString("device_id")] = server.deployments.jobs[2].getString("id")
        server.deployments.revocations.add(org.json.JSONObject().put("id", "revocation").put("approval_id", server.approvals.approvals.first().getString("id")).put("actor_id", "reviewer1").put("reason", "Changed").put("created_at", System.currentTimeMillis()/1000))
        step(s) { it.navigate("history") }
        await(s) { state(it)?.snapshot?.history?.deployments?.size == 6 && state(it)?.loading == false }
        step(s) { assertEquals(10, DeploymentText.events(it, state(it)!!, "history").size) }
        choose(s, R.id.deploy_kind_filter, listOf("deployment"))
        choose(s, R.id.deploy_status_filter, listOf("UNKNOWN"))
        step(s) { assertEquals(1, DeploymentText.visible(it, state(it)!!, "history").size) }
        await(s) { it.findViewById<RecyclerView>(R.id.deploy_list).adapter?.itemCount == 1 }
        Espresso.onView(withId(R.id.deploy_list_content)).perform(swipeUp())
        await(s) { it.findViewById<RecyclerView>(R.id.deploy_list).let { list -> list.childCount > 0 && list.getChildAt(0).getGlobalVisibleRect(android.graphics.Rect()) } }
        capture("history-filtered")
        val job = server.deployments.jobs.first()
        openJob(s, job.getString("id")); await(s) { state(it)?.job != null && state(it)?.loading == false }
        step(s) { assertFalse(it.findViewById<View>(R.id.deploy_run).isShown); assertFalse(it.findViewById<View>(R.id.deploy_rollback).isShown) }
        server.deployments.nextReadStatus = 401
        click(s, R.id.deploy_refresh)
        await(s) { it.findViewById<View>(R.id.login_submit) != null }
        assertNull(app.container.auth.state.value.session); assertNull(app.container.deploymentOperations.state.value)
    }
    @Test fun freezeAndStaleRollbackTargetAreRecheckedBeforeMutation() = session("opsdev") { server, s ->
        val row = server.deployments.approved()
        step(s) { it.navigate("prepare", Bundle().apply { putString("request_id", row.getString("id")) }) }
        await(s) { state(it)?.context?.draft() != null }
        step(s) { it.findViewById<View>(R.id.prepare_ack).performClick() }
        Espresso.onView(withId(R.id.prepare_run)).perform(scrollTo(), click())
        server.releases.frozen = true; confirm()
        await(s) { state(it)?.conflict == true }
        assertTrue(server.deployments.writes.isEmpty())
        click(s, R.id.deploy_refresh)
        await(s) { state(it)?.loading == false && state(it)?.snapshot?.catalog?.frozen == true }
        step(s) { assertFalse(it.findViewById<View>(R.id.prepare_run).isEnabled) }
        server.releases.frozen = false
        val old = server.deployments.seedJob(row)
        val current = server.deployments.seedJob(server.deployments.approved())
        server.deployments.current[old.getString("device_id")] = current.getString("id")
        step(s) { it.navigate("rollback", Bundle().apply { putString("deployment_id", old.getString("id")) }) }
        await(s) { state(it)?.target != null && state(it)?.loading == false }
        choose(s, R.id.rollback_approvers, listOf("reviewer1", "reviewer2"))
        step(s) { it.findViewById<TextView>(R.id.rollback_reason).text = "Restore" }
        Espresso.onView(withId(R.id.rollback_submit)).perform(scrollTo(), click())
        server.deployments.current[old.getString("device_id")] = old.getString("id")
        confirm()
        await(s) { state(it)?.conflict == true }
        assertTrue(server.deployments.writes.isEmpty())
    }
    @Test fun directRepositoryCallsRejectForeignProjectAndAdminWithoutOperator() = session("admin") { server, s ->
        val scope = app.container.projects.state.value.let { ProjectScope(it.generation!!, it.selected!!.id) }
        val foreign = server.deployments.seedJob(server.deployments.approved("p2"), "PREPARED")
        val denied = runBlocking { app.container.deployments.detail(scope, foreign.getString("id")) }
        assertTrue(denied is AppResult.Failure)
        val operator = runBlocking { app.container.deployments.context(scope, "request") }
        assertEquals("FORBIDDEN", (operator as AppResult.Failure).error.code)
        step(s) { it.navigate("prepare", Bundle().apply { putString("request_id", "request") }) }
        assertTrue(server.deployments.writes.isEmpty()); assertEquals(0, server.deployments.runCalls)
        server.deployments.foreignHistory = true
        server.deployments.approved()
        step(s) { it.navigate("history") }
        await(s) { state(it)?.error?.code == "INVALID_RESPONSE" }
        step(s) { assertNull(state(it)!!.snapshot) }
    }
    private fun run(s: ActivityScenario<MainActivity>, url: String, pairing: String = "fixture-pairing") {
        await(s) { it.findViewById<View>(R.id.deploy_run)?.isEnabled == true }
        step(s) { configureFixtureBridge(it, url, pairing) }
        Espresso.onView(withId(R.id.deploy_run)).perform(scrollTo(), click())
        Espresso.onView(withId(R.id.deploy_run_ack)).perform(click())
        confirm()
    }
    private fun confirm() = Espresso.onView(withId(android.R.id.button1)).perform(click())
    private fun openJob(s: ActivityScenario<MainActivity>, id: String) = step(s) { it.navigate("deployment_detail", Bundle().apply { putString("deployment_id", id) }) }
    private fun session(user: String, project: String = "p1", block: (ContractBackend, ActivityScenario<MainActivity>) -> Unit) {
        runBlocking { app.container.auth.logout() }
        ContractBackend().use { server -> try { ActivityScenario.launch(MainActivity::class.java).use { s ->
            await(s) { it.findViewById<View>(R.id.login_submit) != null }
            step(s) {
                configureFixtureBackend(it, server.url); it.findViewById<TextView>(R.id.login_username).text = user
                it.findViewById<TextView>(R.id.login_password).text = "fixture-password"; it.findViewById<View>(R.id.login_submit).performClick()
            }
            await(s) { it.findViewById<RecyclerView>(R.id.live_projects_list)?.findViewWithTag<View>(project) != null }
            step(s) { it.findViewById<RecyclerView>(R.id.live_projects_list).findViewWithTag<View>(project).performClick() }
            await(s) { it.findViewById<View>(R.id.workspace_deployments) != null }
            block(server, s)
        } } finally { runBlocking { app.container.auth.logout() }; app.container.settings.baseUrl = BuildConfig.BACKEND_BASE_URL } }
    }
    private fun choose(s: ActivityScenario<MainActivity>, id: Int, choices: List<String>) {
        if (id == R.id.rollback_approvers) Espresso.onView(withId(id)).perform(scrollTo(), click())
        else Espresso.onView(withId(id)).perform(click())
        await(s) { current(it).childFragmentManager.findFragmentByTag("deployment-picker")?.view?.findViewById<RecyclerView>(R.id.picker_list)?.adapter?.itemCount?.let { count -> count > 0 } == true }
        step(s) {
            val list = current(it).childFragmentManager.findFragmentByTag("deployment-picker")!!.requireView().findViewById<RecyclerView>(R.id.picker_list)
            val rows = (list.adapter as com.example.smartcard.ui.releases.ReleaseRowAdapter).currentList
            list.scrollToPosition(rows.indexOfFirst { row -> row.id == choices.first() }.coerceAtLeast(0))
        }
        await(s) { current(it).childFragmentManager.findFragmentByTag("deployment-picker")?.view?.findViewById<RecyclerView>(R.id.picker_list)?.findViewWithTag<View>(choices.first()) != null }
        step(s) {
            val root = current(it).childFragmentManager.findFragmentByTag("deployment-picker")!!.requireView()
            choices.forEach { key -> root.findViewById<RecyclerView>(R.id.picker_list).findViewWithTag<View>(key).performClick() }
            root.findViewById<View>(R.id.picker_apply).performClick()
        }
    }
    private fun current(a: MainActivity) = (a.supportFragmentManager.findFragmentById(R.id.fragment_container) as NavHostFragment).childFragmentManager.primaryNavigationFragment!!
    private fun state(a: MainActivity): DeploymentState? {
        val nav = (a.supportFragmentManager.findFragmentById(R.id.fragment_container) as NavHostFragment).navController
        return if (AppNavigation.routeFor(nav.currentDestination?.id ?: 0) in LiveDeploymentController.routes) ViewModelProvider(current(a))[DeploymentViewModel::class.java].state.value else null
    }
    private fun click(s: ActivityScenario<MainActivity>, id: Int) = step(s) { it.findViewById<View>(id).performClick() }
    private fun step(s: ActivityScenario<MainActivity>, block: (MainActivity) -> Unit) { instrumentation.waitForIdleSync(); s.onActivity(block); instrumentation.waitForIdleSync() }
    private fun await(s: ActivityScenario<MainActivity>, condition: (MainActivity) -> Boolean) {
        val until = System.currentTimeMillis() + 15000
        do { var ready = false; s.onActivity { ready = condition(it) }; if (ready) return; instrumentation.waitForIdleSync(); Thread.sleep(40) } while (System.currentTimeMillis() < until)
        fail("Deployment screen did not reach expected state")
    }
    private fun capture(name: String) {
        if (InstrumentationRegistry.getArguments().getString("capture_layouts") != "true") return
        instrumentation.waitForIdleSync(); Thread.sleep(100)
        val bitmap = instrumentation.uiAutomation.takeScreenshot() ?: return
        val dir = File(app.getExternalFilesDir(null), "deployment-previews").apply { mkdirs() }
        File(dir, "$name.png").outputStream().use { bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }; bitmap.recycle()
    }
}
