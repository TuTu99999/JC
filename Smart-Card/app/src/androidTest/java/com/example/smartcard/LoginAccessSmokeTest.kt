package com.example.smartcard

import android.view.View
import android.widget.TextView
import androidx.lifecycle.Lifecycle
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import kotlinx.coroutines.runBlocking
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test

/** Opt-in live UI check. Credentials arrive via app-private stdin, never in the APK. */
class LoginAccessSmokeTest {
    @Test fun unsupportedAdminStaysAtLoginAndApproverCanStillSignIn() {
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        val context = instrumentation.targetContext
        val input = File(context.filesDir, "login-access-smoke.json")
        assumeTrue("Provide app-private login smoke configuration", input.isFile)
        val config = JSONObject(input.readText())
        val container = (context.applicationContext as ReleasePassApplication).container
        runBlocking { container.auth.logout() }
        try {
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                fun await(check: (MainActivity) -> Boolean) {
                    val deadline = System.currentTimeMillis() + 30000
                    do {
                        var ready = false
                        scenario.onActivity { ready = check(it) }
                        if (ready) return
                        Thread.sleep(100)
                    } while (System.currentTimeMillis() < deadline)
                    var detail = ""
                    scenario.onActivity {
                        detail = "login=" + (it.findViewById<View>(R.id.login_submit)?.isShown == true) +
                            ", error=" + it.findViewById<TextView>(R.id.login_error)?.text?.toString() +
                            ", signedIn=" + (container.auth.state.value.session != null)
                    }
                    fail("Login UI did not reach the expected state: $detail")
                }
                fun submit(username: String) {
                    scenario.onActivity {
                        it.findViewById<TextView>(R.id.login_username).text = username
                        it.findViewById<TextView>(R.id.login_password).text = config.getString("password")
                        it.findViewById<View>(R.id.login_submit).performClick()
                    }
                }
                await { it.findViewById<View>(R.id.login_submit) != null }
                scenario.onActivity { assertFalse(it.findViewById<View>(R.id.login_connection).isShown) }
                submit(config.getString("admin"))
                await { it.findViewById<TextView>(R.id.login_error)?.text?.toString() == context.getString(R.string.mobile_admin_login_web) }
                assertNull(container.auth.state.value.session)
                scenario.onActivity { assertTrue(it.findViewById<View>(R.id.login_submit).isShown) }
                submit(config.getString("approver"))
                await { container.auth.state.value.session?.account?.username == config.getString("approver") }
                assertNotNull(container.auth.state.value.session)
                runBlocking { container.auth.logout() }
                await { it.findViewById<View>(R.id.login_submit) != null }
                scenario.moveToState(Lifecycle.State.RESUMED)
            }
        } finally {
            runBlocking { container.auth.logout() }
            input.delete()
        }
    }
}
