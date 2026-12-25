package com.example.smartcard

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.smartcard.domain.model.*
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.security.MessageDigest
import java.util.UUID

/** Explicit opt-in. Uses disposable users/project/card, real HTTP, Oracle and ADB. */
@RunWith(AndroidJUnit4::class)
class OracleLiveIntegrationTest {
    private fun <T> AppResult<T>.ok(step: String): T = when (this) {
        is AppResult.Success -> value
        is AppResult.Failure -> throw AssertionError("$step: ${error.code} (${error.status})")
    }
    @Test fun ownerConsentQuotaPinAndArchiveUseOracleCard() = runBlocking {
        val context=InstrumentationRegistry.getInstrumentation().targetContext
        val file=File(context.filesDir,"oracle-live-test.json")
        assumeTrue("Supply isolated Oracle test configuration",file.isFile)
        val cfg=JSONObject(file.readText())
        assumeTrue("Supply Admin-staged consent",cfg.has("profile_change_id"))
        val container=(context.applicationContext as ReleasePassApplication).container
        container.auth.logout()
        try {
            val session=container.auth.login("http://127.0.0.1:8001",cfg.getString("approver"),cfg.getString("password")).ok("login")
            container.projects.refresh().ok("projects");container.projects.select(cfg.getString("project_id")).ok("select")
            delay(300)
            val scope=ProjectScope(session.generation,cfg.getString("project_id"))
            if(cfg.has("web_deployment_id")) {
                val shared=container.deployments.detail(scope,cfg.getString("web_deployment_id")).ok("web deployment visible in Android")
                assertEquals("SUCCEEDED",shared.status)
                assertEquals("2",shared.observedVersion)
            }
            container.bridge.configure(scope,"http://127.0.0.1:8766",cfg.getString("pairing")).ok("configure")
            val reader=container.bridge.readers(scope).ok("readers").single { it.contains("Oracle") }
            container.bridge.connect(scope,reader).ok("connect")
            val change=container.bridge.profileChanges(scope).ok("pending profile changes").single { it.id==cfg.getString("profile_change_id") }
            container.bridge.consentProfile(scope,change,cfg.getString("pin")).ok("consent on card")
            assertFalse(container.bridge.state.value.authenticated)
            assertTrue(container.recoveryJournal.state.value.none { it.path=="/profile/change" })
            container.bridge.connect(scope,reader).ok("reconnect")
            container.bridge.verifyPin(scope,cfg.getString("pin")).ok("PIN")
            val before=container.bridge.snapshot(scope).ok("profile readback")
            assertEquals("Android owner confirmed",before.profile.displayName)
            val grant=container.bridge.grants(scope).ok("quota grants").single { it.id==cfg.getString("grant_id") }
            container.bridge.claim(scope,grant,cfg.getString("pin")).ok("claim quota")
            val after=container.bridge.snapshot(scope).ok("quota readback")
            assertEquals(before.balance.toLong()+grant.amount.toLong(),after.balance.toLong())
            container.bridge.archive(scope).ok("archive signed receipts")
            assertEquals(0,container.bridge.snapshot(scope).ok("archive ACK").receiptCount)
            val cards=container.personal.cards(AccountScope(session.generation,session.account.id)).ok("own card")
            val card=cards.single { it.id==cfg.getString("card_id") }
            assertTrue(container.bridge.changePin(scope,card,cfg.getString("pin"),"789012").ok("change PIN"))
            cfg.put("pin","789012");file.writeText(cfg.toString())
            container.bridge.configure(scope,"http://127.0.0.1:8766",cfg.getString("pairing")).ok("configure new PIN session")
            container.bridge.connect(scope,reader).ok("reconnect new PIN")
            container.bridge.verifyPin(scope,"789012").ok("verify new PIN")
            assertEquals(after.balance,container.bridge.snapshot(scope).ok("data reencrypted after PIN change").balance)
            File(context.filesDir,"oracle-profile-result.json").writeText(JSONObject().put("status","passed").put("checks",org.json.JSONArray(listOf("owner-profile-consent","profile-readback","quota-claim","archive-ack","change-pin","reencrypted-data-readback"))).toString())
        } finally { container.auth.logout() }
    }
    @Test fun developerToOracleApprovalInstallationAndRollback() = runBlocking {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val configFile = File(context.filesDir, "oracle-live-test.json")
        assumeTrue("Supply an isolated Oracle test configuration", configFile.isFile)
        val cfg = JSONObject(configFile.readText())
        val container = (context.applicationContext as ReleasePassApplication).container
        val project = cfg.getString("project_id")
        val owner = cfg.getString("approver_id")
        val password = cfg.getString("password")
        val backend = "http://127.0.0.1:8001"
        val bridgeUrl = "http://127.0.0.1:8766"
        val pairing = cfg.getString("pairing")
        val pin = cfg.getString("pin")
        val checks = mutableListOf<String>()
        val installed = org.json.JSONArray()
        suspend fun login(username: String): ProjectScope {
            container.auth.logout()
            val session = container.auth.login(backend, username, password).ok("login")
            container.projects.refresh().ok("projects")
            container.projects.select(project).ok("select project")
            delay(300) // Let generation-bound credential cleanup observe the selection.
            return ProjectScope(session.generation, project)
        }
        suspend fun connect(scope: ProjectScope) {
            container.bridge.configure(scope, bridgeUrl, pairing).ok("bridge configure")
            val reader = container.bridge.readers(scope).ok("readers").single { it.contains("Oracle") }
            val status = container.bridge.connect(scope, reader).ok("connect")
            assertEquals(cfg.getString("card_id"), status.cardId)
            assertEquals(owner, status.ownerId)
            container.bridge.verifyPin(scope, pin).ok("PIN authentication")
        }
        suspend fun request(version: Int): String {
            val scope = login(cfg.getString("developer"))
            val file = File(context.filesDir, "oracle-v$version.apk")
            val hash = MessageDigest.getInstance("SHA-256").digest(file.readBytes()).joinToString("") { "%02x".format(it) }
            val artifact = container.inventory.upload(scope, file, hash, UUID.randomUUID().toString()).ok("APK upload")
            val draft = ReleaseDraft(project, artifact.id, cfg.getString("environment_id"), cfg.getString("device_id"), listOf(owner), "Android real Oracle release $version")
            val row = container.releases.save(scope, draft, null, null, UUID.randomUUID().toString()).ok("create request")
            container.releases.act(scope, row.id, row.revision, "submit", null, UUID.randomUUID().toString()).ok("submit request")
            checks += "developer-upload-request-v$version"
            return row.id
        }
        suspend fun approveAndDeploy(requestId: String): Deployment {
            val scope = login(cfg.getString("approver"))
            connect(scope)
            val snapshot = container.bridge.snapshot(scope).ok("read encrypted profile and quota")
            assertTrue(snapshot.balance.toLong() > 0)
            val review = container.approvals.review(scope, requestId).ok("review APK comparison")
            val card = container.approvals.cards(scope).ok("own cards").single { it.id == snapshot.cardId }
            val challenge = container.approvals.challenge(scope, review, card, true, null, null, UUID.randomUUID().toString()).ok("signing challenge")
            assertNotNull(challenge.nativeDescriptorHex)
            assertTrue(container.bridge.sign(scope, challenge, pin).ok("Oracle ECDSA signature"))
            assertNotNull(container.approvals.recorded(scope, challenge).ok("recorded signature"))
            val signed = container.bridge.snapshot(scope).ok("quota after signature")
            assertEquals("A new approval consumes exactly one credit", snapshot.balance.toLong() - 1, signed.balance.toLong())
            val verified = container.approvals.verify(scope, requestId).ok("verify signature")
            assertTrue(verified.canDeploy)
            val draft = container.deployments.context(scope, requestId).ok("deployment context").draft()
            assertNotNull(draft)
            val job = container.deployments.prepare(scope, draft!!, UUID.randomUUID().toString()).ok("prepare deployment")
            container.deploymentRunner.configure(scope, bridgeUrl, pairing).ok("runner configure")
            container.deploymentRunner.run(scope, job).ok("native ADB installation")
            val result = container.deployments.detail(scope, job.id).ok("read installation result")
            assertEquals("SUCCEEDED", result.status)
            assertTrue(container.deploymentRunner.run(scope, job) is AppResult.Failure)
            assertEquals("Rejected replay must not consume another credit", signed.balance,
                container.bridge.snapshot(scope).ok("quota after rejected replay").balance)
            installed.put(JSONObject().put("deployment_id",result.id).put("request_id",requestId)
                .put("status",result.status).put("observed_version",result.observedVersion))
            container.bridge.disconnect(scope)
            checks += "approver-ecc-install-${result.observedVersion}"
            return result
        }
        try {
            val first = approveAndDeploy(request(1))
            approveAndDeploy(request(2))
            val developer = login(cfg.getString("developer"))
            val rollback = container.deployments.rollback(developer, RollbackDraft(first.id, listOf(owner), "Restore version 1"), UUID.randomUUID().toString()).ok("create rollback")
            container.releases.act(developer, rollback.id, rollback.revision, "submit", null, UUID.randomUUID().toString()).ok("submit rollback")
            val restored = approveAndDeploy(rollback.id)
            assertEquals("1", restored.observedVersion)
            checks += "rollback-requires-new-oracle-signature"
            File(context.filesDir, "oracle-live-result.json").writeText(JSONObject().put("checks", org.json.JSONArray(checks))
                .put("deployments",installed).put("status", "passed").toString())
        } finally { container.auth.logout() }
    }
}
