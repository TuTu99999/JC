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
import com.example.smartcard.domain.model.QuotaAmounts
import com.example.smartcard.ui.quota.QuotaViewModel
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

@RunWith(AndroidJUnit4::class)
class LiveQuotaFlowTest {
    private val instrumentation get() = InstrumentationRegistry.getInstrumentation()
    private val app get() = instrumentation.targetContext.applicationContext as ReleasePassApplication

    @Test fun ownerSeesExactUint64BalancePagedGrantsAndCannotClaimWithoutBridge() = session { server, s ->
        repeat(55) { server.quota.seed() }
        step(s) { it.navigate("quota") }
        await(s) { model(it).state.value.grants.size == 50 && !model(it).state.value.loading }
        step(s) { assertTrue(it.findViewById<TextView>(R.id.live_quota_value).text.contains(QuotaAmounts.MAX)) }
        capture("quota-owner")
        Espresso.onView(withId(R.id.live_quota_content)).perform(ViewActions.swipeUp())
        await(s) { it.findViewById<RecyclerView>(R.id.live_quota_list).let { list ->
            list.childCount > 0 && list.getChildAt(0).getGlobalVisibleRect(android.graphics.Rect())
        } }
        capture("quota-owner-list")
        click(s, R.id.live_quota_more)
        await(s) { model(it).state.value.grants.size == 55 }
        step(s) { assertNull(model(it).state.value.nextCursor) }
        val id = server.quota.grants.first().getString("id")
        openGrant(s, "card-alpha", id, false)
        await(s) { model(it).state.value.detail?.id == id && !model(it).state.value.loading }
        step(s) { assertFalse(it.findViewById<View>(R.id.live_quota_claim).isEnabled) }
        capture("quota-owner-grant")
        assertTrue(server.quota.writes.isEmpty())
        assertFalse(server.calls.any { it.path.endsWith("/claim") || it.path.endsWith("/complete") })
    }
    @Test fun ownerLedgerPaginatesFiltersAndRejectsForeignCardAndForgedAdminMode() = session { server, s ->
        server.quota.seedLedger(); server.quota.seedLedger("beta", 3)
        step(s) { it.navigate("quota_history") }
        await(s) { model(it).state.value.transactions.size == 50 }
        click(s, R.id.live_quota_more)
        await(s) { model(it).state.value.transactions.size == 100 }
        click(s, R.id.live_quota_more)
        await(s) { model(it).state.value.transactions.size == 105 }
        step(s) { assertTrue(model(it).state.value.transactions.all { row -> row.ownerId == "alpha" }) }
        capture("quota-ledger")
        choose(s, R.id.live_quota_type_filter, "APPROVAL_SPENT")
        await(s) { !model(it).state.value.loading && model(it).state.value.ledgerType == "APPROVAL_SPENT" }
        step(s) { assertTrue(model(it).state.value.transactions.all { row -> row.type == "APPROVAL_SPENT" }) }
        val from = System.currentTimeMillis() / 1000 - 10
        step(s) { model(it).dates(from, null) }
        await(s) { !model(it).state.value.loading && model(it).state.value.from == from }
        step(s) { assertTrue(model(it).state.value.transactions.all { row -> row.createdAt >= from }) }
        assertTrue(server.quota.queries.any { "type=APPROVAL_SPENT" in it && "from=$from" in it })
        val foreign = server.quota.seed("beta")
        openGrant(s, "card-beta", foreign.getString("id"), false)
        await(s) { model(it).state.value.error?.code == "FORBIDDEN" }
        step(s) { assertNull(model(it).state.value.detail) }
        openGrant(s, "card-beta", foreign.getString("id"), true)
        await(s) { model(it).state.value.error?.code == "FORBIDDEN" }
        assertFalse(server.quota.queries.any { "/cards/card-beta/" in it })
        assertFalse(server.calls.any { it.path == "/users" })
    }
    @Test fun repeatedLedgerCursorReportsErrorAndDoesNotAppendDuplicateRows() = session { server, s ->
        server.quota.seedLedger()
        step(s) { it.navigate("quota_history") }
        await(s) { model(it).state.value.transactions.size == 50 }
        server.quota.repeatCursor = true
        click(s, R.id.live_quota_more)
        await(s) { model(it).state.value.error?.code == "INVALID_RESPONSE" }
        step(s) { assertEquals(50, model(it).state.value.transactions.size); assertFalse(model(it).state.value.loadingMore) }
        server.quota.repeatCursor = false
        click(s, R.id.live_quota_more)
        await(s) { model(it).state.value.transactions.size == 100 }
    }
    private fun session(user: String = "alpha", noProjects: Boolean = false, block: (ContractBackend, ActivityScenario<MainActivity>) -> Unit) {
        runBlocking { app.container.auth.logout() }
        ContractBackend().use { server ->
            server.emptyProjects = noProjects
            try { ActivityScenario.launch(MainActivity::class.java).use { s ->
                await(s) { it.findViewById<View>(R.id.login_submit) != null }
                step(s) {
                    configureFixtureBackend(it, server.url); it.findViewById<TextView>(R.id.login_username).text = user
                    it.findViewById<TextView>(R.id.login_password).text = "fixture-password"; it.findViewById<View>(R.id.login_submit).performClick()
                }
                if (!noProjects) {
                    await(s) { it.findViewById<RecyclerView>(R.id.live_projects_list)?.findViewWithTag<View>("p1") != null }
                    step(s) { it.findViewById<RecyclerView>(R.id.live_projects_list).findViewWithTag<View>("p1").performClick() }
                    await(s) { it.findViewById<View>(R.id.workspace_quota) != null }
                }
                block(server, s)
            } } finally { runBlocking { app.container.auth.logout() }; app.container.settings.baseUrl = BuildConfig.BACKEND_BASE_URL }
        }
    }
    private fun openGrant(s: ActivityScenario<MainActivity>, card: String, grant: String, admin: Boolean) = step(s) {
        it.navigate("quota_claim", Bundle().apply { putString("card_id", card); putString("grant_id", grant); putBoolean("quota_admin", admin) })
    }
    private fun choose(s: ActivityScenario<MainActivity>, button: Int, id: String) {
        click(s, button)
        await(s) { current(it).childFragmentManager.findFragmentByTag("quota-choice")?.view?.findViewById<RecyclerView>(R.id.picker_list)?.findViewWithTag<View>(id) != null }
        step(s) {
            val root = current(it).childFragmentManager.findFragmentByTag("quota-choice")!!.requireView()
            root.findViewById<RecyclerView>(R.id.picker_list).findViewWithTag<View>(id).performClick(); root.findViewById<View>(R.id.picker_apply).performClick()
        }
    }
    private fun current(a: MainActivity) = (a.supportFragmentManager.findFragmentById(R.id.fragment_container) as NavHostFragment).childFragmentManager.primaryNavigationFragment!!
    private fun model(a: MainActivity) = ViewModelProvider(current(a))[QuotaViewModel::class.java]
    private fun click(s: ActivityScenario<MainActivity>, id: Int) = step(s) { it.findViewById<View>(id).performClick() }
    private fun step(s: ActivityScenario<MainActivity>, block: (MainActivity) -> Unit) { instrumentation.waitForIdleSync(); s.onActivity(block); instrumentation.waitForIdleSync() }
    private fun await(s: ActivityScenario<MainActivity>, condition: (MainActivity) -> Boolean) {
        val until = System.currentTimeMillis() + 15_000
        do { var ready = false; s.onActivity { ready = condition(it) }; if (ready) return; instrumentation.waitForIdleSync(); Thread.sleep(30) } while (System.currentTimeMillis() < until)
        fail("Quota screen did not reach expected state")
    }
    private fun capture(name: String) {
        if (InstrumentationRegistry.getArguments().getString("capture_layouts") != "true") return
        instrumentation.waitForIdleSync(); Thread.sleep(150)
        val bitmap = instrumentation.uiAutomation.takeScreenshot() ?: return
        val dir = File(app.getExternalFilesDir(null), "quota-previews").apply { mkdirs() }
        File(dir, "$name.png").outputStream().use { bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }; bitmap.recycle()
    }
}
