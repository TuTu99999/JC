package com.example.smartcard

import com.example.smartcard.core.network.HttpTransport
import com.example.smartcard.core.recovery.*
import com.example.smartcard.core.session.*
import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.data.remote.bridge.HttpCardBridgeRepository
import com.example.smartcard.data.repository.ProjectAccess
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.ProjectRepository
import java.io.File
import java.io.IOException
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class NativeBridgeRepositoryTest {
    private val card = "00000000-0000-0000-0000-00000000000b"
    private val owner = "00000000-0000-0000-0000-00000000000a"
    private val grant = "00000000-0000-0000-0000-000000000010"
    private class Projects(initial: ProjectState) : ProjectRepository {
        override val state = MutableStateFlow(initial)
        override suspend fun refresh() = AppResult.Success(emptyList<Project>())
        override fun select(projectId: String) = AppResult.Success(Project(projectId, "Project"))
        override fun clear() { state.value = ProjectState() }
    }
    private class Store : RecoveryStore {
        private var bytes: ByteArray? = null
        override fun read() = bytes
        override fun write(bytes: ByteArray) { this.bytes = bytes.copyOf() }
    }
    private data class Call(val path: String, val method: String, val token: String?, val pairing: String?, val body: String?)
    private inner class Transport : HttpTransport() {
        val calls = mutableListOf<Call>()
        var personalized = true
        var lostPersonalize = false
        var cardStatus = "ACTIVE"
        var authenticated = false
        var failPin = false
        var availableReaders = listOf("Oracle Reader")
        var lostClaim = false
        var accepted = false
        var connectedCard = card
        var archived = false
        var profile = JSONObject().put("display_name", "Owner").put("employee_code", "NV001").put("email", "a@b.vn").put("department", "IT").put("job_title", "Approver")
        override suspend fun request(server: String, path: String, method: String, token: String?, body: String?,
            idempotencyKey: String?, upload: File?, bridgePairing: String?, binary: ByteArray?, contentType: String): Response {
            calls += Call(path, method, token, bridgePairing, body)
            val result = when (path) {
                "/health" -> "{}"
                "/readers" -> JSONObject().put("readers", org.json.JSONArray(availableReaders)).toString()
                "/connect", "/disconnect" -> "{}"
                "/capabilities" -> """{"unlimited_signing":true,"applet_version":3}"""
                "/session" -> JSONObject().put("backend_authenticated", authenticated).put("personalized", personalized).put("retries",3).put("card_id", if(personalized)connectedCard else JSONObject.NULL).put("user_id", if(personalized)owner else JSONObject.NULL).toString()
                "/enrollments/prepare" -> """{"id":"ticket","card_id":"$card","user_id":"$owner","expires_at":4102444800}"""
                "/enrollments/personalize" -> {
                    personalized=true
                    if(lostPersonalize)throw IOException("lost personalization response")
                    """{"id":"$card","owner_id":"$owner","status":"ACTIVE"}"""
                }
                "/cards/$card" -> """{"id":"$card","owner_id":"$owner","status":"$cardStatus"}"""
                "/control/sync" -> """{"persisted_on_card":true,"status":"revoked"}"""
                "/verify-pin" -> {
                    if (failPin) return Response(400, """{"detail":{"code":"PIN_INVALID","retries":2,"sw":"63C2"}}""", "correlation", null)
                    authenticated = true; """{"verified":true,"pin_change_required":false}"""
                }
                "/decisions/sign" -> return Response(400, """{"detail":{"code":"PIN_INVALID","retries":1}}""", null, null)
                "/oracle/cards/$card/quota-grants" -> """[{"id":"$grant","card_id":"$card","owner_id":"$owner","amount":"20","status":"${if (accepted) "ACCEPTED" else "PENDING_ACCEPTANCE"}","claim_expires_at":4102444800}]"""
                "/quota/claim" -> {
                    if (lostClaim) throw IOException("response lost")
                    accepted = true; """{"backend_accepted":true}"""
                }
                "/quota/reconcile" -> """{"card_id":"$card","source":"card-and-verified-counter"}"""
                "/oracle/cards/$card/signing-state" -> """{"balance":"4","grant_sequence":"1","sign_counter":"18446744073709551615"}"""
                "/signing-state" -> """{"card_id":"$card","source":"card-and-verified-counter","balance":"4","grant_sequence":"1","sign_counter":"18446744073709551615"}"""
                "/storage" -> """{"receipt_count":${if (archived) 0 else 1},"receipt_capacity":32,"sign_counter":"18446744073709551615"}"""
                "/profile" -> {
                    if (method == "POST") {
                        val fields = JSONObject(body!!); fields.keys().forEach { profile.put(it, fields.get(it)) }
                    }
                    JSONObject().put("profile", profile).put("source", "card").toString()
                }
                "/profile/sync" -> """{"synced":true}"""
                "/receipts/archive" -> { archived = true; """{"archived":1,"counter_preserved":"18446744073709551615"}""" }
                "/decisions/complete" -> """{"backend_accepted":true}"""
                "/receipts?offset=0&limit=32" -> {
                    val raw = javaClass.getResource("/oracle-v3/release-receipt.hex")!!.readText().trim()
                    if (archived) """{"total":0,"receipts":[],"grant_receipts":[]}"""
                    else """{"total":1,"receipts":[{"index":0,"kind":"DECISION","sign_counter":"18446744073709551615","descriptor":{},"receipt_hex":"$raw"}],"grant_receipts":[]}"""
                }
                else -> error("Unexpected call $method $path")
            }
            return Response(200, result, null, null)
        }
    }
    private suspend fun fixture(admin: Boolean = false, block: suspend (HttpCardBridgeRepository, Transport, ProjectScope, RecoveryJournal, SessionStore) -> Unit) {
        val coroutines = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        try {
            val sessions = SessionStore(coroutines, EpochClock { 1000 })
            val actor = Account(owner, "owner", true, admin, if (admin) emptyList() else listOf(Membership("project", "Project", ProjectRole.APPROVER)))
            val session = sessions.establish(sessions.beginAttempt(), "login-token", "https://backend.example", actor, 2000)!!
            val projects = Projects(ProjectState(session.generation, selected = Project("project", "Project")))
            val journal = RecoveryJournal(Store())
            val transport = Transport()
            val recovery = NetworkRecovery(journal, { sessions.lease() }, projects)
            val repository = HttpCardBridgeRepository(BackendClient(transport, recovery), ProjectAccess(sessions, projects))
            val scope = ProjectScope(session.generation, "project")
            assertEquals(!admin, repository.configure(scope, "http://127.0.0.1:8766", "pairing") is AppResult.Success)
            block(repository, transport, scope, journal, sessions)
        } finally { coroutines.cancel() }
    }
    @Test fun discoveryAndPinErrorsUseBridgeEnvelopeWithoutEndingBackendLogin() = runBlocking {
        fixture { repo, http, scope, _, sessions ->
            assertEquals(listOf("Oracle Reader"), (repo.readers(scope) as AppResult.Success).value)
            assertTrue(repo.connect(scope, "Oracle Reader") is AppResult.Success)
            assertFalse(repo.state.value.authenticated)
            http.failPin = true
            val failure = (repo.verifyPin(scope, "123456") as AppResult.Failure).error
            assertEquals("PIN_INVALID", failure.code); assertEquals(2, failure.pinRetries)
            assertEquals(2, repo.state.value.pinRetries)
            assertFalse(repo.state.value.authenticated)
            assertNotNull(sessions.state.value.session)
            assertEquals(1, http.calls.count { it.path == "/verify-pin" })
            assertTrue(http.calls.filter { it.path != "/health" }.all { it.token == "login-token" && it.pairing == "pairing" })
        }
    }
    @Test fun blankReaderAutomaticallySelectsTheOnlyOracleAndKeepsPairingChecks() = runBlocking {
        fixture { repo, http, scope, _, _ ->
            http.availableReaders = listOf("Other Reader", "Oracle Java Card PCSC Reader 0")
            assertTrue(repo.connect(scope, "") is AppResult.Success)
            assertEquals("Oracle Java Card PCSC Reader 0", JSONObject(http.calls.single { it.path == "/connect" }.body!!).getString("reader"))
            assertTrue(http.calls.filter { it.path != "/health" }.all { it.token == "login-token" && it.pairing == "pairing" })
        }
    }
    @Test fun ambiguousOrMissingReadersDoNotConnectToAnArbitraryCard() = runBlocking {
        for (names in listOf(emptyList(), listOf("Oracle A", "Oracle B"))) fixture { repo, http, scope, _, _ ->
            http.availableReaders = names
            assertEquals("READER_NOT_FOUND", (repo.connect(scope, "") as AppResult.Failure).error.code)
            assertFalse(http.calls.any { it.path == "/connect" })
            assertFalse(repo.state.value.connected)
        }
    }
    @Test fun changedCardIsRejectedBeforeAnyPinAttempt() = runBlocking {
        fixture { repo, http, scope, _, _ ->
            repo.connect(scope, "Oracle Reader")
            http.connectedCard = "other"
            assertEquals("CARD_OWNER_MISMATCH", (repo.verifyPin(scope, "123456") as AppResult.Failure).error.code)
            assertEquals(0, http.calls.count { it.path == "/verify-pin" })
            assertFalse(repo.state.value.authenticated)
        }
    }
    @Test fun correctPinRefreshesRetryCountFromTheCardAfterFailure() = runBlocking {
        fixture { repo, http, scope, _, _ ->
            repo.connect(scope, "Oracle Reader")
            http.failPin = true
            assertTrue(repo.verifyPin(scope, "123456") is AppResult.Failure)
            assertEquals(2, repo.state.value.pinRetries)
            http.failPin = false
            assertTrue(repo.verifyPin(scope, "123456") is AppResult.Success)
            assertTrue(repo.state.value.authenticated)
            assertEquals(3, repo.state.value.pinRetries)
            assertEquals(2, http.calls.count { it.path == "/verify-pin" })
        }
    }
    @Test fun administrativeBridgeCommandsNeverSendRequestsFromMobile() = runBlocking {
        for (admin in listOf(false,true)) fixture(admin=admin) { repo,http,scope,_,_->
            val user=ManagedUser(owner,"Owner",true,false)
            val ticket=NativeEnrollment("ticket",card,owner,Long.MAX_VALUE)
            val profile=NativeCardProfile("Owner","NV001","","IT","Reviewer")
            assertEquals("ADMIN_WEB_REQUIRED",(repo.prepareEnrollment(scope,user) as AppResult.Failure).error.code)
            assertTrue(repo.personalize(scope,ticket,profile,"123456") is AppResult.Failure)
            assertTrue(repo.syncRevocation(scope,card) is AppResult.Failure)
            assertTrue(http.calls.isEmpty())
        }
    }
    @Test fun signingNeverRetriesAndRejectsWrongConnectedCard() = runBlocking {
        fixture { repo, http, scope, journal, _ ->
            repo.connect(scope, "Oracle Reader"); repo.verifyPin(scope, "123456")
            val api = HttpApprovalApi(BackendClient(http))
            val body = javaClass.getResource("/oracle-v3/release.json")!!.readText()
            val row = JSONObject(body)
            val envelope = JSONObject().put("id", row.getString("id")).put("card_id", card).put("expires_at", row.getLong("expires_at"))
                .put("descriptor_hex", javaClass.getResource("/oracle-v3/release.hex")!!.readText().trim())
            val challenge = api.challenge(body, nativeBody = envelope.toString())
            http.connectedCard = "other"
            assertEquals("CARD_OWNER_MISMATCH", (repo.sign(scope, challenge, "123456") as AppResult.Failure).error.code)
            assertEquals(0, http.calls.count { it.path == "/decisions/sign" })
            http.connectedCard = card
            assertEquals("PIN_INVALID", (repo.sign(scope, challenge, "123456") as AppResult.Failure).error.code)
            assertEquals(1, repo.state.value.pinRetries)
            assertFalse(repo.state.value.authenticated)
            assertEquals(1, http.calls.count { it.path == "/decisions/sign" })
            assertTrue(journal.state.value.isEmpty())
        }
    }
    @Test fun retiredQuotaOperationsDoNotSendRequests() = runBlocking {
        fixture { repo, http, scope, journal, _ ->
            assertEquals("FEATURE_REMOVED", (repo.grants(scope) as AppResult.Failure).error.code)
            val grant = NativeQuotaGrant("legacy", card, owner, "20", "PENDING_ACCEPTANCE", 4102444800)
            assertEquals("FEATURE_REMOVED", (repo.claim(scope, grant, "123456") as AppResult.Failure).error.code)
            assertTrue(http.calls.isEmpty())
            assertTrue(journal.state.value.isEmpty())
        }
    }
    @Test fun recoverySubmitsMatchingReceiptWithoutSigningAgain() = runBlocking {
        fixture { repo, http, scope, _, _ ->
            repo.connect(scope, "Oracle Reader"); repo.verifyPin(scope, "123456")
            val challenge = DecisionChallenge("00000000-0000-0000-0000-000000000001", "request", 2, "RELEASE", card, 8, "{}",
                com.example.smartcard.core.network.OracleCardCodec.decision(javaClass.getResource("/oracle-v3/release.hex")!!.readText().trim()).hash, 1890000300, null)
            assertEquals(true, (repo.complete(scope, challenge) as AppResult.Success).value)
            assertEquals(0, http.calls.count { it.path == "/decisions/sign" })
            assertEquals(0, JSONObject(http.calls.single { it.path == "/decisions/complete" }.body!!).getInt("receipt_index"))
        }
    }
    @Test fun adminOnlyCannotConnectOrAcquireApproverPermission() = runBlocking {
        fixture(admin = true) { repo, http, scope, _, _ ->
            assertTrue(repo.connect(scope, "Oracle Reader") is AppResult.Failure)
            val challenge = DecisionChallenge("challenge", "request", 1, "RELEASE", card, 1, "{}", "hash", 2000, null)
            assertTrue(repo.sign(scope, challenge, "123456") is AppResult.Failure)
            assertEquals(0, http.calls.count { it.path == "/decisions/sign" })
        }
    }
    @Test fun snapshotAndProfileWritePreserveIdentityAndReadBackCardContent() = runBlocking {
        fixture { repo, http, scope, journal, _ ->
            repo.connect(scope, "Oracle Reader"); repo.verifyPin(scope, "123456")
            val snapshot = (repo.snapshot(scope) as AppResult.Success).value
            assertEquals(card, snapshot.cardId); assertEquals("18446744073709551615", snapshot.counter)
            assertEquals(1, snapshot.receiptCount)
            assertTrue(repo.saveProfile(scope, snapshot.profile.copy(email = "new@example.com")) is AppResult.Success)
            assertEquals("new@example.com", http.profile.getString("email"))
            assertEquals("PROFILE_ADMIN_REQUIRED", (repo.saveProfile(scope, snapshot.profile.copy(displayName = "Changed")) as AppResult.Failure).error.code)
            assertEquals("PROFILE_ADMIN_REQUIRED", (repo.savePhoto(scope, byteArrayOf(1, 2, 3)) as AppResult.Failure).error.code)
            assertTrue(journal.state.value.isEmpty())
            assertEquals("PROFILE_INVALID", (repo.saveProfile(scope, snapshot.profile.copy(employeeCode = "changed")) as AppResult.Failure).error.code)
            assertEquals(1, http.calls.count { it.path == "/profile" && it.method == "POST" })
        }
    }
    @Test fun explicitReconciliationResolvesSpentDecisionButDoesNotSubmitApproval() = runBlocking {
        fixture { repo, http, scope, journal, _ ->
            repo.connect(scope, "Oracle Reader"); repo.verifyPin(scope, "123456")
            val raw = javaClass.getResource("/oracle-v3/release.hex")!!.readText().trim()
            val decision = com.example.smartcard.core.network.OracleCardCodec.decision(raw)
            journal.begin(RecoveryJournal.owner("https://backend.example", owner), "/decisions/sign", "POST", null, "fingerprint",
                "${decision.fields.getValue("challenge_id")}~request~RELEASE~~${decision.hash}", "project", true)
            assertTrue(repo.reconcile(scope) is AppResult.Success)
            assertTrue(journal.state.value.isEmpty())
            assertEquals(0, http.calls.count { it.path == "/decisions/sign" || it.path == "/decisions/complete" })
        }
    }
    @Test fun archiveRequiresReadbackAndPreservesCounter() = runBlocking {
        fixture { repo, http, scope, journal, _ ->
            repo.connect(scope, "Oracle Reader"); repo.verifyPin(scope, "123456")
            assertEquals(1, (repo.archive(scope) as AppResult.Success).value)
            val snapshot = (repo.snapshot(scope) as AppResult.Success).value
            assertEquals(0, snapshot.receiptCount); assertEquals("18446744073709551615", snapshot.counter)
            assertTrue(journal.state.value.isEmpty())
            assertEquals(1, http.calls.count { it.path == "/receipts/archive" })
        }
    }
}
