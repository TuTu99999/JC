package com.example.smartcard

import com.example.smartcard.core.network.HttpTransport
import com.example.smartcard.core.session.*
import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.data.repository.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.ProjectRepository
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.io.File

class AdminRevocationContractTest {
    private class Projects(generation:Long) : ProjectRepository {
        override val state = MutableStateFlow(ProjectState(generation, selected = Project("project", "Project")))
        override suspend fun refresh() = AppResult.Success(emptyList<Project>())
        override fun select(projectId: String) = AppResult.Failure(AppFailure("UNUSED"))
        override fun clear() {}
    }
    private class Transport(private val status: String) : HttpTransport() {
        val calls = mutableListOf<String>()
        override suspend fun request(server: String, path: String, method: String, token: String?, body: String?, idempotencyKey: String?, upload: File?, bridgePairing: String?, binary: ByteArray?, contentType: String): Response {
            calls += "$method $path"
            return Response(200, if(method=="POST")"{}" else card(status).toString(), null, null)
        }
    }
    private suspend fun execute(status: String, block: (AppResult<Unit>, List<String>) -> Unit) {
        val coroutines = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        try {
            val store = SessionStore(coroutines, EpochClock { 1000 })
            val actor = Account("admin", "Admin", true, true, emptyList())
            val session = store.establish(store.beginAttempt(),"token","https://backend.example",actor,2000)!!
            val transport = Transport(status)
            val repository = DefaultAdministrationRepository(AccountFeatureApi(BackendClient(transport)), AccountAccess(store), Projects(session.generation))
            val initial = managedCard(card("ACTIVE"))
            val result = repository.execute(AccountScope(session.generation,actor.id),"project",Administration(cards=listOf(initial)),AdminCommand(AdminAction.REVOKE_CARD,initial.id,mapOf("reason" to "Revoked by admin")),"key")
            block(result,transport.calls)
        } finally { coroutines.cancel() }
    }
    @Test fun httpSuccessWithoutRevokedReadbackIsNotReportedAsRevoked() = runBlocking {
        execute("ACTIVE") { result,calls ->
            assertEquals("REVOCATION_UNCONFIRMED",(result as AppResult.Failure).error.code)
            assertEquals(listOf("POST /cards/card/revoke","GET /cards/card"),calls)
        }
    }
    @Test fun confirmedBackendRevocationDoesNotPretendToWriteTheCard() = runBlocking {
        execute("REVOKED") { result,calls ->
            assertTrue(result is AppResult.Success)
            assertFalse(calls.any { it.contains("/control/sync") })
        }
    }
    companion object {
        private fun card(status:String)=JSONObject().put("id","card").put("owner_id","owner").put("status",status)
            .put("version",1).put("key_version",1).put("fingerprint","fingerprint").put("key_validity_days",30).put("pin_validity_days",30)
            .put("key_status","CURRENT").put("pin_status","CURRENT").put("key_expires_at",2000).put("pin_expires_at",2000)
            .put("pin_changed_at",1000).put("last_sign_counter","0").put("revoked_reason",JSONObject.NULL).put("revoked_at",JSONObject.NULL).put("revocation_synced_to_card_at",JSONObject.NULL)
    }
}
