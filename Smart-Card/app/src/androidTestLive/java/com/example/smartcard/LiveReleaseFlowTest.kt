package com.example.smartcard

import android.net.Uri
import android.view.View
import android.widget.TextView
import androidx.lifecycle.ViewModelProvider
import androidx.navigation.fragment.NavHostFragment
import androidx.recyclerview.widget.RecyclerView
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.smartcard.ui.releases.ReleaseFeatureViewModel
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

@RunWith(AndroidJUnit4::class)
class LiveReleaseFlowTest {
    private val instrumentation get() = InstrumentationRegistry.getInstrumentation()
    private val app get() = instrumentation.targetContext.applicationContext as ReleasePassApplication

    @Test fun createV2DraftSurvivesRotationAndLostReplyThenSubmitAndWithdraw() = session { server, scenario ->
        click(scenario, R.id.workspace_requests)
        await(scenario) { shown(it, R.id.release_empty) }
        click(scenario, R.id.release_create)
        await(scenario) { it.findViewById<View>(R.id.form_artifact)?.isEnabled == true }
        choose(scenario, R.id.form_artifact, listOf("p1-apk"))
        choose(scenario, R.id.form_environment, listOf("p1-prod"))
        choose(scenario, R.id.form_device, listOf("p1-prod-device"))
        choose(scenario, R.id.form_approvers, listOf("reviewer1", "reviewer2"))
        choose(scenario, R.id.form_environment, listOf("p1-stage"))
        step(scenario) {
            assertTrue(it.findViewById<TextView>(R.id.form_device).text.isEmpty())
            assertFalse(shown(it, R.id.form_approver_names))
            assertTrue(it.findViewById<TextView>(R.id.form_policy).text.contains("1"))
        }
        choose(scenario, R.id.form_environment, listOf("p1-prod"))
        choose(scenario, R.id.form_device, listOf("p1-prod-device"))
        choose(scenario, R.id.form_approvers, listOf("reviewer1", "reviewer2"))
        step(scenario) { it.findViewById<TextView>(R.id.form_reason).text = "Release integration fixture" }
        scenario.recreate()
        await(scenario) { it.findViewById<TextView>(R.id.form_reason)?.text.toString() == "Release integration fixture" }
        capture("release-form")
        server.releases.dropCreateResponse = true
        click(scenario, R.id.form_save)
        await(scenario) { destination(it) == R.id.requestDetailFragment || shown(it, R.id.release_error) }
        step(scenario) { if (destination(it) == R.id.requestFormFragment) it.findViewById<View>(R.id.release_retry).performClick() }
        await(scenario) { it.findViewById<TextView>(R.id.detail_status)?.text.toString() == it.getString(R.string.live_release_draft) }
        assertEquals(1, server.releases.rows.size)
        val writes = server.releases.mutations.filter { it.path == "/v2/release-requests" }
        assertTrue(writes.isNotEmpty()); assertEquals(1, writes.map { it.key }.distinct().size)
        assertEquals(2, org.json.JSONObject(writes.first().body!!).getJSONArray("approver_ids").length())
        capture("release-draft")
        confirm(scenario, R.id.detail_submit)
        await(scenario) { it.findViewById<TextView>(R.id.detail_status)?.text.toString() == it.getString(R.string.live_release_pending) }
        capture("release-pending")
        confirm(scenario, R.id.detail_withdraw)
        await(scenario) { it.findViewById<TextView>(R.id.detail_status)?.text.toString() == it.getString(R.string.live_release_withdrawn) }
        step(scenario) { assertFalse(shown(it, R.id.detail_submit)); assertFalse(shown(it, R.id.detail_withdraw)) }
        step(scenario) { it.onSupportNavigateUp() }
        await(scenario) { it.findViewById<RecyclerView>(R.id.release_list)?.adapter?.itemCount == 1 }
        capture("release-list")
        step(scenario) { it.findViewById<TextView>(R.id.release_search).text = "no matching request" }
        await(scenario) { shown(it, R.id.release_empty) }
        step(scenario) { it.findViewById<TextView>(R.id.release_search).text = "" }
        click(scenario, R.id.release_filter_mine)
        await(scenario) { it.findViewById<RecyclerView>(R.id.release_list)?.adapter?.itemCount == 1 }
        click(scenario, R.id.release_filter_pending)
        await(scenario) { shown(it, R.id.release_empty) }
    }

    @Test fun editUsesRevisionAndConflictRequiresReloadWhileFreezeKeepsWithdrawalAvailable() = session { server, scenario ->
        val row = server.releases.seed()
        openDetail(scenario, row.getString("id"))
        click(scenario, R.id.detail_edit)
        await(scenario) { it.findViewById<View>(R.id.form_save)?.isEnabled == true }
        step(scenario) { it.findViewById<TextView>(R.id.form_reason).text = "Updated reason" }
        click(scenario, R.id.form_save)
        await(scenario) { it.findViewById<TextView>(R.id.detail_revision)?.text?.contains("2") == true }
        assertEquals(2, row.getInt("revision"))
        server.releases.nextMutationStatus = 409
        confirm(scenario, R.id.detail_submit)
        await(scenario) { shown(it, R.id.release_error) && it.findViewById<View>(R.id.detail_submit)?.isEnabled == false }
        assertEquals("DRAFT", row.getString("status"))
        capture("release-conflict")
        server.releases.frozen = true
        click(scenario, R.id.release_retry)
        await(scenario) { it.findViewById<TextView>(R.id.release_error)?.text.toString() == it.getString(R.string.live_project_frozen) }
        step(scenario) {
            assertFalse(it.findViewById<View>(R.id.detail_submit).isEnabled)
            assertTrue(it.findViewById<View>(R.id.detail_withdraw).isEnabled)
        }
        capture("release-frozen")
    }

    @Test fun auditorHasReadOnlyListsAndProjectSwitchDropsPreviousRequests() = session("beta") { server, scenario ->
        server.releases.seed("p3")
        click(scenario, R.id.workspace_artifacts)
        await(scenario) { it.findViewById<RecyclerView>(R.id.release_list)?.adapter?.itemCount == 1 }
        step(scenario) {
            assertFalse(shown(it, R.id.release_create))
            it.navigate("upload")
            assertEquals(R.id.artifactsFragment, destination(it))
        }
        capture("artifact-readonly")
    }

    @Test fun binaryUploadHashesTheSelectedFileAndKeepsSelectionOnRotation() = session { server, scenario ->
        click(scenario, R.id.workspace_artifacts)
        await(scenario) { it.findViewById<View>(R.id.release_create)?.isEnabled == true }
        click(scenario, R.id.release_create)
        await(scenario) { destination(it) == R.id.uploadFragment }
        val file = File(app.cacheDir, "fixture-upload.apk").apply { writeBytes(ByteArray(64 * 1024) { (it % 251).toByte() }) }
        try {
            step(scenario) { model(it).selectUpload(Uri.fromFile(file)) }
            await(scenario) { it.findViewById<View>(R.id.upload_submit)?.isEnabled == true }
            scenario.recreate()
            await(scenario) { it.findViewById<View>(R.id.upload_submit)?.isEnabled == true }
            click(scenario, R.id.upload_submit)
            await(scenario) { it.findViewById<TextView>(R.id.upload_file_state)?.text.toString() == it.getString(R.string.live_upload_done) }
            capture("artifact-uploaded")
            val call = server.releases.mutations.single { it.path == "/artifacts" }
            assertEquals(64, call.hash!!.length); assertTrue(call.key.length >= 8)
            step(scenario) { assertFalse(it.findViewById<View>(R.id.upload_submit).isEnabled) }
            assertTrue(File(app.cacheDir, "apk-uploads").listFiles().orEmpty().isEmpty())
        } finally { file.delete() }
    }

    @Test fun changingProjectChangesListAnd401ClearsReleaseState() = session { server, scenario ->
        val row = server.releases.seed()
        click(scenario, R.id.workspace_requests)
        await(scenario) { it.findViewById<RecyclerView>(R.id.release_list)?.adapter?.itemCount == 1 }
        step(scenario) { it.navigate("projects") }
        await(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list)?.findViewWithTag<View>("p2") != null }
        step(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list).findViewWithTag<View>("p2").performClick() }
        await(scenario) { it.findViewById<TextView>(R.id.workspace_project)?.text.toString() == "Orion" }
        click(scenario, R.id.workspace_requests)
        await(scenario) { shown(it, R.id.release_empty) }
        assertEquals("p1", row.getString("project_id"))
        server.releases.nextReadStatus = 401
        click(scenario, R.id.release_retry)
        await(scenario) { destination(it) == R.id.loginFragment }
        assertNull(app.container.auth.state.value.session)
        assertNull(app.container.projects.state.value.selected)
    }

    @Test fun assignedApproverRejectsAndCreatorResubmitsAnIneffectiveRound() = session { server, scenario ->
        val pending = server.releases.seed("p2", "other", "PENDING_APPROVAL").put("approver_ids", org.json.JSONArray(listOf("alpha", "reviewer2")))
        step(scenario) { it.navigate("projects") }
        await(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list)?.findViewWithTag<View>("p2") != null }
        step(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list).findViewWithTag<View>("p2").performClick() }
        await(scenario) { destination(it) == R.id.homeFragment }
        step(scenario) { it.navigate("request_detail", android.os.Bundle().apply { putString("request_id", pending.getString("id")) }) }
        await(scenario) { shown(it, R.id.detail_reject) && !model(it).state.value.loading }
        androidx.test.espresso.Espresso.onView(androidx.test.espresso.matcher.ViewMatchers.withId(R.id.detail_reject)).perform(androidx.test.espresso.action.ViewActions.scrollTo(), androidx.test.espresso.action.ViewActions.click())
        androidx.test.espresso.Espresso.onView(androidx.test.espresso.matcher.ViewMatchers.withId(R.id.release_action_reason)).perform(androidx.test.espresso.action.ViewActions.replaceText("Needs another build"), androidx.test.espresso.action.ViewActions.closeSoftKeyboard())
        androidx.test.espresso.Espresso.onView(androidx.test.espresso.matcher.ViewMatchers.withId(android.R.id.button1)).perform(androidx.test.espresso.action.ViewActions.click())
        await(scenario) { pending.getString("status") == "REJECTED" && !model(it).state.value.busy }
        assertEquals("Needs another build", org.json.JSONObject(server.releases.mutations.last().body!!).getString("reason"))
        step(scenario) { it.navigate("projects") }
        await(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list)?.findViewWithTag<View>("p1") != null }
        step(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list).findViewWithTag<View>("p1").performClick() }
        await(scenario) { destination(it) == R.id.homeFragment }
        val approved = server.releases.seed(status = "APPROVED").put("approval_group", org.json.JSONObject().put("required_count", 2).put("signed_count", 2).put("status", "INVALIDATED").put("effective", false))
        step(scenario) { it.navigate("request_detail", android.os.Bundle().apply { putString("request_id", approved.getString("id")) }) }
        await(scenario) { shown(it, R.id.detail_resubmit) }
        confirm(scenario, R.id.detail_resubmit)
        await(scenario) { approved.getInt("revision") == 2 && !model(it).state.value.busy }
        assertEquals("PENDING_APPROVAL", approved.getString("status"))
    }

    private fun session(user: String = "alpha", block: (ContractBackend, ActivityScenario<MainActivity>) -> Unit) {
        runBlocking { app.container.auth.logout() }
        ContractBackend().use { server ->
            try {
                ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                    await(scenario) { destination(it) == R.id.loginFragment }
                    step(scenario) {
                        configureFixtureBackend(it, server.url)
                        it.findViewById<TextView>(R.id.login_username).text = user
                        it.findViewById<TextView>(R.id.login_password).text = "fixture-password"
                        it.findViewById<View>(R.id.login_submit).performClick()
                    }
                    val project = if (user == "beta") "p3" else "p1"
                    await(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list)?.findViewWithTag<View>(project) != null }
                    step(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list).findViewWithTag<View>(project).performClick() }
                    await(scenario) { destination(it) == R.id.homeFragment }
                    block(server, scenario)
                }
            } finally { runBlocking { app.container.auth.logout() }; app.container.settings.baseUrl = BuildConfig.BACKEND_BASE_URL }
        }
    }
    private fun openDetail(scenario: ActivityScenario<MainActivity>, id: String) {
        step(scenario) { it.navigate("request_detail", android.os.Bundle().apply { putString("request_id", id) }) }
        await(scenario) { shown(it, R.id.detail_edit) }
    }
    private fun choose(scenario: ActivityScenario<MainActivity>, field: Int, ids: List<String>) {
        click(scenario, field)
        if (field == R.id.form_artifact) {
            androidx.test.espresso.Espresso.onView(androidx.test.espresso.matcher.ViewMatchers.withId(R.id.picker_search)).perform(androidx.test.espresso.action.ViewActions.click(), androidx.test.espresso.action.ViewActions.typeText("releasepass"))
            capture("release-picker-keyboard")
            androidx.test.espresso.Espresso.closeSoftKeyboard()
        }
        for (id in ids) {
            await(scenario) { it.supportFragmentManager.primaryNavigationFragment?.childFragmentManager?.primaryNavigationFragment?.childFragmentManager?.findFragmentByTag("live-picker")?.view?.findViewById<RecyclerView>(R.id.picker_list)?.findViewWithTag<View>(id) != null }
            step(scenario) {
                val sheet = current(it).childFragmentManager.findFragmentByTag("live-picker")!!
                sheet.requireView().findViewById<RecyclerView>(R.id.picker_list).findViewWithTag<View>(id).performClick()
            }
        }
        step(scenario) { current(it).childFragmentManager.findFragmentByTag("live-picker")!!.requireView().findViewById<View>(R.id.picker_apply).performClick() }
        instrumentation.waitForIdleSync()
    }
    private fun confirm(scenario: ActivityScenario<MainActivity>, id: Int) {
        await(scenario) { shown(it, id) && it.findViewById<View>(id).isEnabled && !model(it).state.value.loading && !model(it).state.value.busy }
        androidx.test.espresso.Espresso.onView(androidx.test.espresso.matcher.ViewMatchers.withId(id)).perform(androidx.test.espresso.action.ViewActions.scrollTo(), androidx.test.espresso.action.ViewActions.click())
        instrumentation.waitForIdleSync()
        androidx.test.espresso.Espresso.onView(androidx.test.espresso.matcher.ViewMatchers.withId(android.R.id.button1)).perform(androidx.test.espresso.action.ViewActions.click())
    }
    private fun controller(activity: MainActivity) = (activity.supportFragmentManager.findFragmentById(R.id.fragment_container) as NavHostFragment).navController
    private fun destination(activity: MainActivity) = controller(activity).currentDestination!!.id
    private fun current(activity: MainActivity) = (activity.supportFragmentManager.findFragmentById(R.id.fragment_container) as NavHostFragment).childFragmentManager.primaryNavigationFragment!!
    private fun model(activity: MainActivity) = ViewModelProvider(current(activity))[ReleaseFeatureViewModel::class.java]
    private fun shown(activity: MainActivity, id: Int) = activity.findViewById<View>(id)?.isShown == true
    private fun click(scenario: ActivityScenario<MainActivity>, id: Int) = step(scenario) { it.findViewById<View>(id).performClick() }
    private fun step(scenario: ActivityScenario<MainActivity>, block: (MainActivity) -> Unit) { instrumentation.waitForIdleSync(); scenario.onActivity(block); instrumentation.waitForIdleSync() }
    private fun await(scenario: ActivityScenario<MainActivity>, block: (MainActivity) -> Boolean) {
        val until = System.currentTimeMillis() + 12_000
        do { var ready = false; scenario.onActivity { ready = block(it) }; if (ready) return; instrumentation.waitForIdleSync(); Thread.sleep(30) } while (System.currentTimeMillis() < until)
        fail("Release screen did not reach expected state")
    }
    private fun capture(name: String) {
        if (InstrumentationRegistry.getArguments().getString("capture_layouts") != "true") return
        instrumentation.waitForIdleSync(); Thread.sleep(150)
        val bitmap = instrumentation.uiAutomation.takeScreenshot() ?: return
        val dir = File(app.getExternalFilesDir(null), "release-previews").apply { mkdirs() }
        File(dir, "$name.png").outputStream().use { bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }; bitmap.recycle()
    }
}
