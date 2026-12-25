package com.example.smartcard

import android.graphics.Bitmap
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
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

/** Login and PIN dialogs operate the real backend and Oracle bridge, not fixtures. */
@RunWith(AndroidJUnit4::class)
class OracleUiSmokeTest {
    @Test fun loginSelectProjectConnectAndAuthenticateFromScreens() {
        val instrumentation=InstrumentationRegistry.getInstrumentation()
        val context=instrumentation.targetContext
        val config=File(context.filesDir,"oracle-live-test.json")
        assumeTrue(config.isFile)
        val cfg=JSONObject(config.readText())
        val container=(context.applicationContext as ReleasePassApplication).container
        runBlocking { container.auth.logout() }
        container.settings.baseUrl="http://127.0.0.1:8001"
        try { ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            fun step(work:(MainActivity)->Unit){instrumentation.waitForIdleSync();scenario.onActivity(work);instrumentation.waitForIdleSync()}
            fun await(test:(MainActivity)->Boolean){
                val deadline=System.currentTimeMillis()+30000
                do { var ready=false;scenario.onActivity { ready=test(it) };if(ready)return;Thread.sleep(50) }while(System.currentTimeMillis()<deadline)
                fail("Real Oracle UI did not reach expected state")
            }
            fun model(activity:MainActivity):ApprovalViewModel {
                val fragment=(activity.supportFragmentManager.findFragmentById(R.id.fragment_container) as NavHostFragment).childFragmentManager.primaryNavigationFragment!!
                return ViewModelProvider(fragment)[ApprovalViewModel::class.java]
            }
            await { it.findViewById<View>(R.id.login_submit)!=null }
            step {
                it.findViewById<TextView>(R.id.login_username).text=cfg.getString("approver")
                it.findViewById<TextView>(R.id.login_password).text=cfg.getString("password")
                it.findViewById<View>(R.id.login_submit).performClick()
            }
            await { it.findViewById<RecyclerView>(R.id.live_projects_list)?.findViewWithTag<View>(cfg.getString("project_id"))!=null }
            step { it.findViewById<RecyclerView>(R.id.live_projects_list).findViewWithTag<View>(cfg.getString("project_id")).performClick() }
            await { container.projects.state.value.selected?.id==cfg.getString("project_id") }
            step { it.navigate("connection") }
            await { it.findViewById<View>(R.id.connection_save)!=null }
            step {
                it.findViewById<TextView>(R.id.approval_url).text="http://127.0.0.1:8766"
                it.findViewById<TextView>(R.id.approval_pairing).text=cfg.getString("pairing")
                it.findViewById<TextView>(R.id.approval_reader).text="Oracle Java Card PCSC Reader 0"
                it.findViewById<View>(R.id.connection_save).performClick()
            }
            await { it.findViewById<View>(R.id.approval_connect)?.isEnabled==true }
            step { it.findViewById<View>(R.id.approval_connect).performClick() }
            await { container.bridge.state.value.connected }
            assertEquals(cfg.getString("card_id"),container.bridge.state.value.cardId)
            step { it.navigate("card") }
            await { it.findViewById<View>(R.id.approval_auth_submit)?.isEnabled==true }
            step { it.findViewById<View>(R.id.approval_auth_submit).performClick() }
            Espresso.onView(withId(R.id.modal_pin)).perform(ViewActions.replaceText(cfg.getString("pin")),ViewActions.closeSoftKeyboard())
            Espresso.onView(withId(android.R.id.button1)).perform(ViewActions.click())
            await { container.bridge.state.value.authenticated && !model(it).state.value.busy }
            step { it.findViewById<View>(R.id.native_read).performClick() }
            await { model(it).state.value.nativeCard!=null && !model(it).state.value.busy }
            step { assertEquals("Android owner confirmed",model(it).state.value.nativeCard!!.profile.displayName) }
            val bitmap=instrumentation.uiAutomation.takeScreenshot()
            if(bitmap!=null){File(context.filesDir,"oracle-ui.png").outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG,100,it) };bitmap.recycle()}
        } } finally { runBlocking { container.auth.logout() } }
    }
}
