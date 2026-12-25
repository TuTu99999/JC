package com.example.smartcard

import android.view.View
import android.widget.TextView
import androidx.navigation.fragment.NavHostFragment
import androidx.recyclerview.widget.RecyclerView
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.smartcard.core.network.HttpTransport
import com.example.smartcard.data.remote.backend.*
import com.google.android.material.textfield.TextInputLayout
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class LiveAccountFlowTest {
    private val app get() = InstrumentationRegistry.getInstrumentation().targetContext.applicationContext as ReleasePassApplication

    @Test fun loginProjectSwitchRotationAndLogoutUseRealHttpWithoutSampleWorkspace() = withBackend { server ->
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            await(scenario) { destination(it) == R.id.loginFragment }
            login(scenario, server.url, "alpha")
            await(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list)?.adapter?.itemCount == 2 }
            capture("live-projects")
            select(scenario, "p1")
            await(scenario) { it.findViewById<TextView>(R.id.workspace_project)?.text == "Atlas" }
            step(scenario) {
                assertEquals("alpha", it.findViewById<TextView>(R.id.workspace_account).text.toString())
                assertNull(it.findViewById<View>(R.id.workspace_quota))
                assertTrue(it.findViewById<TextView>(R.id.workspace_roles).text.contains(it.getString(R.string.flow_role_developer)))
            }
            capture("live-workspace")
            click(scenario, R.id.workspace_projects)
            await(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list)?.adapter?.itemCount == 2 }
            select(scenario, "p2")
            await(scenario) { it.findViewById<TextView>(R.id.workspace_project)?.text == "Orion" }
            scenario.recreate()
            await(scenario) { it.findViewById<TextView>(R.id.workspace_project)?.text == "Orion" }
            step(scenario) { assertTrue(it.findViewById<TextView>(R.id.workspace_roles).text.contains(it.getString(R.string.flow_role_approver))) }
            click(scenario, R.id.workspace_logout)
            androidx.test.espresso.Espresso.onView(androidx.test.espresso.matcher.ViewMatchers.withId(android.R.id.button1)).perform(androidx.test.espresso.action.ViewActions.click())
            await(scenario) { destination(it) == R.id.loginFragment }
            assertNull(app.container.auth.state.value.session)
            assertNull(app.container.projects.state.value.selected)
            step(scenario) { assertNull(controller(it).previousBackStackEntry) }
            assertTrue(server.calls.filter { it.path in setOf("/me", "/projects", "/auth/logout") }.all { it.bearer })
            assertTrue(server.calls.all { it.correlation.isNotBlank() })
        }
    }

    @Test fun authenticationErrorsFieldValidationRateLimitAndMaintenanceAreRendered() = withBackend { server ->
        for (status in listOf(401, 422, 429, 503)) {
            server.loginStatus = status
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                login(scenario, server.url, "alpha")
                await(scenario) { it.findViewById<View>(R.id.login_error)?.visibility == View.VISIBLE && it.findViewById<View>(R.id.login_loading)?.visibility == View.GONE }
                step(scenario) {
                    assertEquals(R.id.loginFragment, destination(it))
                    assertTrue(it.findViewById<TextView>(R.id.login_password).text.isEmpty())
                    assertTrue(it.findViewById<TextView>(R.id.login_correlation).text.contains("fixture-correlation"))
                    if (status == 422) assertNotNull(it.findViewById<TextInputLayout>(R.id.login_username_input).error)
                    if (status in listOf(429, 503)) {
                        assertFalse(it.findViewById<View>(R.id.login_submit).isEnabled)
                        assertEquals(View.VISIBLE, it.findViewById<View>(R.id.login_retry).visibility)
                    }
                }
                assertNull(app.container.auth.state.value.session)
                capture("live-login-$status")
            }
        }
    }

    @Test fun unauthorizedRefreshClearsPrivateStateAndAnotherAccountGetsOnlyItsProjects() = withBackend { server ->
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            login(scenario, server.url, "alpha")
            await(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list)?.adapter?.itemCount == 2 }
            select(scenario, "p1")
            await(scenario) { it.findViewById<View>(R.id.workspace_refresh) != null }
            server.rejectMe = true
            click(scenario, R.id.workspace_refresh)
            await(scenario) { destination(it) == R.id.loginFragment }
            assertNull(app.container.auth.state.value.session)
            assertNull(app.container.projects.state.value.selected)
            server.rejectMe = false
            login(scenario, server.url, "beta")
            await(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list)?.adapter?.itemCount == 1 }
            select(scenario, "p3")
            await(scenario) { it.findViewById<TextView>(R.id.workspace_account)?.text == "beta" }
            step(scenario) {
                assertEquals("Nova", it.findViewById<TextView>(R.id.workspace_project).text.toString())
                assertFalse(it.findViewById<com.google.android.material.bottomnavigation.BottomNavigationView>(R.id.bottom_navigation).menu.findItem(R.id.nav_card).isVisible)
                it.navigate("admin")
                assertEquals(R.id.homeFragment, destination(it))
            }
        }
    }

    @Test fun projectsCanRecoverFromForbiddenAndEmptyWithoutPublishingFakeData() = withBackend { server ->
        server.projectsStatus = 403
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            login(scenario, server.url, "alpha")
            await(scenario) { it.findViewById<TextView>(R.id.projects_state_title)?.text == it.getString(R.string.live_projects_error) }
            assertNull(app.container.projects.state.value.selected)
            capture("live-projects-error")
            server.projectsStatus = 200; server.emptyProjects = true
            click(scenario, R.id.projects_retry)
            await(scenario) { it.findViewById<TextView>(R.id.projects_state_title)?.text == it.getString(R.string.live_projects_empty) }
            capture("live-projects-empty")
            server.emptyProjects = false
            click(scenario, R.id.projects_retry)
            await(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list)?.adapter?.itemCount == 2 }
        }
    }

    @Test fun transportRejectsRedirectsAndDecodesThePublishedErrorEnvelope() = withBackend { server ->
        val api = HttpAccountApi(HttpTransport())
        server.loginStatus = 302
        val redirect = runCatching { runBlocking { api.login(server.url, "alpha", "fixture-password") } }.exceptionOrNull() as ApiFailure
        assertEquals(302, redirect.failure.status)
        assertFalse(server.calls.any { it.path == "/redirect-target" })
        server.loginStatus = 429
        val error = runCatching { runBlocking { api.login(server.url, "alpha", "fixture-password") } }.exceptionOrNull() as ApiFailure
        assertEquals("LOGIN_RATE_LIMITED", error.failure.code)
        assertEquals(5, error.failure.retryAfterSeconds)
        assertEquals("fixture-correlation", error.failure.correlationId)
    }

    @Test fun directNavigationCannotExposePrivateOrUnimplementedScreens() = withBackend { server ->
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            step(scenario) { controller(it).navigate(R.id.nav_card) }
            await(scenario) { destination(it) == R.id.loginFragment }
            step(scenario) { assertNull(controller(it).previousBackStackEntry) }
            login(scenario, server.url, "alpha")
            await(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list)?.adapter?.itemCount == 2 }
            select(scenario, "p1")
            await(scenario) { destination(it) == R.id.homeFragment }
            step(scenario) { controller(it).navigate(R.id.nav_card) }
            await(scenario) { destination(it) == R.id.homeFragment }
            step(scenario) { assertNull(it.findViewById<View>(R.id.workspace_quota)) }
        }
    }

    private fun withBackend(block: (ContractBackend) -> Unit) {
        runBlocking { app.container.auth.logout() }
        ContractBackend().use { server ->
            try { block(server) }
            finally { runBlocking { app.container.auth.logout() }; app.container.settings.baseUrl = BuildConfig.BACKEND_BASE_URL }
        }
    }
    private fun login(scenario: ActivityScenario<MainActivity>, server: String, user: String) {
        await(scenario) { it.findViewById<View>(R.id.login_submit) != null }
        step(scenario) {
            configureFixtureBackend(it, server)
            it.findViewById<TextView>(R.id.login_username).text = user
            it.findViewById<TextView>(R.id.login_password).text = "fixture-password"
            it.findViewById<View>(R.id.login_submit).performClick()
        }
    }
    private fun select(scenario: ActivityScenario<MainActivity>, key: String) {
        await(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list)?.findViewWithTag<View>(key) != null }
        step(scenario) { it.findViewById<RecyclerView>(R.id.live_projects_list).findViewWithTag<View>(key).performClick() }
    }
    private fun controller(activity: MainActivity) = (activity.supportFragmentManager.findFragmentById(R.id.fragment_container) as NavHostFragment).navController
    private fun destination(activity: MainActivity) = controller(activity).currentDestination!!.id
    private fun click(scenario: ActivityScenario<MainActivity>, id: Int) = step(scenario) { it.findViewById<View>(id).performClick() }
    private fun step(scenario: ActivityScenario<MainActivity>, block: (MainActivity) -> Unit) {
        InstrumentationRegistry.getInstrumentation().waitForIdleSync(); scenario.onActivity(block)
        InstrumentationRegistry.getInstrumentation().waitForIdleSync()
    }
    private fun await(scenario: ActivityScenario<MainActivity>, block: (MainActivity) -> Boolean) {
        val until = System.currentTimeMillis() + 12_000
        do {
            var ready = false; scenario.onActivity { ready = block(it) }
            if (ready) return
            InstrumentationRegistry.getInstrumentation().waitForIdleSync(); Thread.sleep(30)
        } while (System.currentTimeMillis() < until)
        fail("Live UI did not reach expected state")
    }
    private fun capture(name: String) {
        if (InstrumentationRegistry.getArguments().getString("capture_layouts") != "true") return
        InstrumentationRegistry.getInstrumentation().waitForIdleSync()
        // State assertions can complete before the compositor presents the new frame.
        Thread.sleep(150)
        val bitmap = InstrumentationRegistry.getInstrumentation().uiAutomation.takeScreenshot() ?: return
        val dir = java.io.File(app.getExternalFilesDir(null), "live-previews").apply { mkdirs() }
        java.io.File(dir, "$name.png").outputStream().use { bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }
        bitmap.recycle()
    }
}
