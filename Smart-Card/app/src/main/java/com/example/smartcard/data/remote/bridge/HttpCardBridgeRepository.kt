package com.example.smartcard.data.remote.bridge

import com.example.smartcard.BuildConfig
import com.example.smartcard.core.network.EndpointPolicy
import com.example.smartcard.core.network.OracleCardCodec
import com.example.smartcard.core.session.SessionStore
import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.data.repository.ProjectAccess
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.CardBridgeRepository
import java.net.URI
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import org.json.JSONObject
import org.json.JSONArray

/** Only documented endpoints/flags are consumed. Bridge owns APDU, private keys, receipts and submission. */
class HttpCardBridgeRepository(private val client: BackendClient, private val access: ProjectAccess) : CardBridgeRepository {
    private class Credentials(val scope: ProjectScope, val url: String, val pairing: CharArray)
    @Volatile private var credentials: Credentials? = null
    private val mutex = Mutex()
    private val connectionEpoch = java.util.concurrent.atomic.AtomicLong()
    private val mutable = MutableStateFlow(BridgeStatus())
    private val authenticationEpoch = java.util.concurrent.atomic.AtomicLong()
    override val state = mutable.asStateFlow()
    override fun configure(scope: ProjectScope, url: String, pairing: String): AppResult<Unit> {
        val actor = access.actor(scope)
        if (actor == null || !actor.hasRole(scope.projectId, ProjectRole.APPROVER)) return AppResult.Failure(AppFailure("FORBIDDEN", 403))
        val endpoint = EndpointPolicy.normalize(url, BuildConfig.DEBUG)?.takeIf { URI(it).host in setOf("127.0.0.1", "localhost", "10.0.2.2") }
            ?: return AppResult.Failure(AppFailure("SERVER_URL_INVALID"))
        if (pairing.isBlank() || pairing.length > 1024 || pairing.any { it.code !in 33..126 }) return AppResult.Failure(AppFailure("BRIDGE_PAIRING_REQUIRED"))
        forget(); credentials = Credentials(scope, endpoint, pairing.toCharArray())
        return AppResult.Success(Unit)
    }
    override suspend fun connect(scope: ProjectScope, reader: String) = execute(scope) { lease, config ->
        require(reader.length <= 200)
        update(config, BridgeStatus())
        client.call(config.url, "/health")
        val selected = reader.takeIf { it.isNotBlank() } ?: run {
            val candidates = readerNames(JSONObject(call(lease, config, "/readers")))
            candidates.filter { it.contains("Oracle", ignoreCase = true) }.singleOrNull()
                ?: candidates.singleOrNull()
                ?: throw ApiFailure(AppFailure("READER_NOT_FOUND"))
        }
        call(lease, config, "/connect", JSONObject().put("reader", selected))
        val session = JSONObject(call(lease, config, "/session"))
        val supported = try { bool(JSONObject(call(lease, config, "/capabilities")), "unlimited_signing") }
        catch (e: ApiFailure) { if (e.failure.status == 404) false else throw e }
        // Connecting never inherits a prior PIN-verification flag from another screen or login.
        bool(session, "backend_authenticated")
        BridgeStatus(connected = true, authenticated = false, unlimitedSigning = supported,
            cardId = session.optString("card_id").takeIf { it.isNotBlank() && it != "null" }, ownerId = session.optString("user_id").takeIf { it.isNotBlank() && it != "null" },
            personalized = session.opt("personalized") as? Boolean, connectionEpoch = connectionEpoch.incrementAndGet(),
            pinRetries = (session.opt("retries") as? Number)?.toInt()).also { update(config, it) }
    }
    override suspend fun inspect(scope: ProjectScope) = execute(scope) { lease, config ->
        if (!mutable.value.connected) throw ApiFailure(AppFailure("CARD_SESSION_EXPIRED"))
        val row = JSONObject(call(lease, config, "/session"))
        val card = row.optString("card_id").takeIf { it.isNotBlank() && it != "null" }
        val owner = row.optString("user_id").takeIf { it.isNotBlank() && it != "null" }
        mutable.value.copy(cardId = card, ownerId = owner, personalized = row.opt("personalized") as? Boolean,
            authenticated = mutable.value.authenticated && card == mutable.value.cardId && owner == mutable.value.ownerId && bool(row, "backend_authenticated"),
            pinRetries = (row.opt("retries") as? Number)?.toInt()).also { update(config, it) }
    }
    override suspend fun verifyPin(scope: ProjectScope, pin: String) = execute(scope) { lease, config ->
        val epoch = authenticationEpoch.get()
        if (!lease.account.hasRole(scope.projectId, ProjectRole.APPROVER)) throw ApiFailure(AppFailure("FORBIDDEN", 403))
        if (!mutable.value.connected) throw ApiFailure(AppFailure("CARD_SESSION_EXPIRED"))
        if (mutable.value.ownerId != lease.account.id || mutable.value.cardId == null) throw ApiFailure(AppFailure("CARD_OWNER_MISMATCH", 403))
        if (!CardPinPolicy.existing(pin)) throw ApiFailure(AppFailure("PIN_FORMAT_INVALID"))
        update(config, mutable.value.copy(authenticated = false))
        val identity = JSONObject(call(lease, config, "/session"))
        if (identity.optString("user_id") != lease.account.id || identity.optString("card_id") != mutable.value.cardId)
            throw ApiFailure(AppFailure("CARD_OWNER_MISMATCH", 403))
        val response = JSONObject(call(lease, config, "/verify-pin", JSONObject().put("pin", pin)))
        if (response.optBoolean("pin_change_required")) throw ApiFailure(AppFailure("PIN_CHANGE_REQUIRED"))
        if (!bool(response, "verified")) throw ApiFailure(AppFailure("PIN_INVALID"))
        val session = JSONObject(call(lease, config, "/session"))
        if (!bool(session, "backend_authenticated")) throw ApiFailure(AppFailure("CARD_SESSION_EXPIRED"))
        if (epoch != authenticationEpoch.get()) throw ApiFailure(AppFailure("CARD_SESSION_EXPIRED"))
        mutable.value.copy(authenticated = true,
            pinRetries = (session.opt("retries") as? Number)?.toInt()?.takeIf { it in 0..3 })
            .also { update(config, it) }
    }
    override suspend fun disconnect(scope: ProjectScope): AppResult<Unit> {
        val previous = credentials?.takeIf { it.scope == scope }
        return try { execute(scope) { lease, config -> call(lease, config, "/disconnect", JSONObject()); Unit } }
        finally { if (previous != null && credentials === previous) forget() }
    }
    override suspend fun sign(scope: ProjectScope, challenge: DecisionChallenge, pin: String) = execute(scope) { lease, config ->
        val status = mutable.value
        if (!lease.account.hasRole(scope.projectId, ProjectRole.APPROVER)) throw ApiFailure(AppFailure("FORBIDDEN", 403))
        if (!status.connected || !status.authenticated) throw ApiFailure(AppFailure("CARD_SESSION_EXPIRED"))
        if (!status.unlimitedSigning) throw ApiFailure(AppFailure("CARD_UPGRADE_REQUIRED"))
        if (!CardPinPolicy.existing(pin)) throw ApiFailure(AppFailure("PIN_FORMAT_INVALID"))
        val session = JSONObject(call(lease, config, "/session"))
        if (!bool(session, "backend_authenticated")) {
            update(config, status.copy(authenticated = false)); throw ApiFailure(AppFailure("CARD_SESSION_EXPIRED"))
        }
        if (challenge.nativeDescriptorHex != null && (session.getString("card_id") != challenge.cardId || session.getString("user_id") != lease.account.id)) throw ApiFailure(AppFailure("CARD_OWNER_MISMATCH", 403))
        // Exactly one request. No retry loop, saved PIN or app-side ECDSA implementation.
        bool(JSONObject(call(lease, config, "/decisions/sign", JSONObject().put("challenge_id", challenge.id).put("pin", pin),"${challenge.id}~${challenge.requestId}~${challenge.action}~${challenge.revokesApprovalId.orEmpty()}~${challenge.descriptorHash}")), "backend_accepted")
    }
    override suspend fun signSubmission(scope: ProjectScope, challengeId: String, pin: String) = execute(scope) { lease, config ->
        if (!lease.account.hasRole(scope.projectId, ProjectRole.DEVELOPER)) throw ApiFailure(AppFailure("FORBIDDEN", 403))
        if (!mutable.value.connected) throw ApiFailure(AppFailure("CARD_SESSION_EXPIRED"))
        if (!CardPinPolicy.existing(pin)) throw ApiFailure(AppFailure("PIN_FORMAT_INVALID"))
        // One request; the bridge checks the card owner and the PIN. The app keeps neither the PIN nor the proof beyond this send.
        val proof = JSONObject(call(lease, config, "/submissions/sign", JSONObject().put("challenge_id", challengeId).put("pin", pin), challengeId))
        if (proof.getString("confirmation_id") != challengeId) throw ApiFailure(AppFailure("INVALID_RESPONSE"))
        JSONObject().put("revision", proof.getInt("revision")).put("confirmation_id", challengeId).put("signature_hex", proof.getString("signature_hex")).toString()
    }
    override suspend fun changePin(scope: ProjectScope, card: ManagedCard, oldPin: String, newPin: String): AppResult<Boolean> {
        val previous = credentials
        try {
            return execute(scope) { lease, config ->
                if (!mutable.value.connected || card.ownerId != lease.account.id || card.status != "ACTIVE") throw ApiFailure(AppFailure("CARD_SESSION_EXPIRED"))
                if (!CardPinPolicy.existing(oldPin) || !CardPinPolicy.new(newPin) || oldPin == newPin) throw ApiFailure(AppFailure("PIN_NEW_FORMAT_INVALID"))
                client.call(config.url,"/change-pin","POST",lease.token,JSONObject().put("old_pin",oldPin).put("new_pin",newPin).toString(),
                    bridgePairing=String(config.pairing), recoveryReference="${card.id}~${card.version}~${card.pinChangedAt}")
                val updated = managedCard(JSONObject(client.call(lease.serverUrl,"/cards/${apiId(card.id)}",token=lease.token)))
                if (updated.id != card.id || updated.ownerId != lease.account.id || updated.version <= card.version || updated.pinChangedAt <= card.pinChangedAt)
                    throw ApiFailure(AppFailure("PIN_CHANGE_PENDING"))
                true
            }
        } finally { if (credentials === previous) forget() }
    }
    private fun bool(json: JSONObject, key: String): Boolean = json.opt(key) as? Boolean
        ?: throw ApiFailure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))

    override suspend fun profileChanges(scope: ProjectScope) = execute(scope) { lease, config ->
        val cardId = mutable.value.cardId ?: throw ApiFailure(AppFailure("CARD_SESSION_EXPIRED"))
        if (mutable.value.ownerId != lease.account.id) throw ApiFailure(AppFailure("CARD_OWNER_MISMATCH", 403))
        val rows = JSONArray(client.call(lease.serverUrl, "/cards/${apiId(cardId)}/profile-changes", token = lease.token))
        (0 until rows.length()).map { index ->
            val row = rows.getJSONObject(index)
            if (row.getString("card_id") != cardId || row.getString("status") != "PENDING") throw ApiFailure(AppFailure("INVALID_RESPONSE"))
            NativeProfileChange(row.getString("id"), cardId,
                row.optJSONObject("fields")?.toString(2).orEmpty() + "\nẢnh: " + row.optJSONObject("photo")?.optString("sha256").orEmpty(), row.getLong("expires_at"))
        }
    }
    override suspend fun consentProfile(scope: ProjectScope, change: NativeProfileChange, pin: String) = execute(scope) { lease, config ->
        if (change.cardId != mutable.value.cardId || mutable.value.ownerId != lease.account.id) throw ApiFailure(AppFailure("CARD_OWNER_MISMATCH", 403))
        if (!CardPinPolicy.existing(pin)) throw ApiFailure(AppFailure("PIN_FORMAT_INVALID"))
        try {
            val result = JSONObject(call(lease, config, "/profile/change", JSONObject().put("change_id", change.id).put("pin", pin), "${change.id}~${change.cardId}"))
            if (!bool(result, "completed")) throw ApiFailure(AppFailure("PROFILE_SYNC_REQUIRED"))
            val recorded = JSONObject(client.call(lease.serverUrl, "/profile-changes/${apiId(change.id)}", token=lease.token))
            if(recorded.getString("status")!="COMPLETED" || recorded.getString("card_id")!=change.cardId) throw ApiFailure(AppFailure("PROFILE_SYNC_REQUIRED"))
            Unit
        } finally { update(config, mutable.value.copy(connected = false, authenticated = false)) }
    }
    private suspend fun call(lease: SessionStore.Lease, config: Credentials, path: String, body: JSONObject? = null, recoveryReference: String? = null): String {
        if (credentials !== config || access.actor(config.scope) != lease.account) throw ApiFailure(AppFailure("SCOPE_CHANGED"))
        return client.call(config.url, path, if (body == null) "GET" else "POST", lease.token, body?.toString(), bridgePairing = String(config.pairing), recoveryReference = recoveryReference)
    }
    private suspend fun <T> execute(scope: ProjectScope, operation: suspend (SessionStore.Lease, Credentials) -> T): AppResult<T> = mutex.withLock {
        val config = credentials?.takeIf { it.scope == scope } ?: return@withLock AppResult.Failure(AppFailure("BRIDGE_PAIRING_REQUIRED"))
        access.execute(scope, invalidateUnauthorized = false) { lease ->
            if (!lease.account.hasRole(scope.projectId, ProjectRole.APPROVER)) throw ApiFailure(AppFailure("FORBIDDEN", 403))
            try { operation(lease, config).also { if (credentials !== config) throw ApiFailure(AppFailure("SCOPE_CHANGED")) } }
            catch (cancelled: CancellationException) { throw cancelled }
            catch (e: Exception) {
                val failure = (e as? ApiFailure)?.failure
                val code = failure?.code
                if (code in setOf("PIN_INVALID", "PIN_CHANGE_REQUIRED", "PIN_CHANGED_SYNC_REQUIRED", "PIN_REQUIRED", "CARD_AUTH_REQUIRED", "BRIDGE_SESSION_MISMATCH", "CARD_SESSION_EXPIRED", "CARD_RESET", "CARD_REMOVED", "NO_CARD", "CARD_BLOCKED", "AUTH_INVALID"))
                    update(config, state.value.copy(authenticated = false,
                        pinRetries = failure?.pinRetries?.takeIf { it in 0..3 } ?: state.value.pinRetries))
                throw e
            }
        }
    }
    private fun update(config: Credentials, status: BridgeStatus) { if (credentials === config) mutable.value = status }
    override suspend fun readers(scope: ProjectScope) = execute(scope) { lease, config ->
        readerNames(JSONObject(call(lease, config, "/readers")))
    }
    private fun readerNames(response: JSONObject): List<String> {
        val rows = response.getJSONArray("readers")
        require(rows.length() <= 100)
        return (0 until rows.length()).map { rows.getString(it).also { name -> require(name.isNotBlank() && name.length <= 200) } }.distinct()
    }
    private suspend fun active(lease: SessionStore.Lease, config: Credentials): String {
        val session = JSONObject(call(lease, config, "/session"))
        if (!bool(session, "backend_authenticated")) throw ApiFailure(AppFailure("CARD_AUTH_REQUIRED", 401))
        val id = session.getString("card_id")
        if (session.getString("user_id") != lease.account.id || mutable.value.cardId != id) throw ApiFailure(AppFailure("CARD_OWNER_MISMATCH", 403))
        return id
    }
    private fun profile(row: JSONObject) = NativeCardProfile(row.getString("display_name"), row.getString("employee_code"),
        row.getString("email"), row.getString("department"), row.getString("job_title")).also { require(it.valid()) }
    private fun profileBody(value: NativeCardProfile, includeEmployee: Boolean = false): JSONObject {
        require(value.valid())
        return JSONObject().put("display_name", value.displayName).put("email", value.email).put("department", value.department).put("job_title", value.jobTitle)
            .also { if (includeEmployee) it.put("employee_code", value.employeeCode) }
    }
    private fun uint(row: JSONObject, name: String) = row.getString(name).also { require(QuotaAmounts.valid(it)) }
    private suspend fun receipts(lease: SessionStore.Lease, config: Credentials): List<NativeCardReceipt> {
        val rows = JSONObject(call(lease, config, "/receipts?offset=0&limit=32"))
        require(rows.getInt("total") in 0..32)
        val decisions = rows.getJSONArray("receipts")
        val grants = rows.getJSONArray("grant_receipts")
        require(decisions.length() + grants.length() == rows.getInt("total"))
        return listOf(decisions, grants).flatMap { list -> (0 until list.length()).map { i ->
            val row = list.getJSONObject(i); val index = row.getInt("index"); require(index in 0..31)
            val raw = row.optString("receipt_hex")
            val decision = if (row.has("descriptor")) OracleCardCodec.decisionReceipt(raw).also {
                require(it.counter == uint(row, "sign_counter") && it.decision.fields["card_id"] == mutable.value.cardId && it.decision.fields["approver_id"] == lease.account.id)
            } else null
            NativeCardReceipt(index, decision?.decision?.fields?.get("challenge_id"), decision?.decision?.hash, uint(row, "sign_counter"), row.getString("kind"), decision?.decision?.fields?.get("action"))
        } }.also { require(it.map { r -> r.index }.distinct().size == it.size) }
    }
    override suspend fun snapshot(scope: ProjectScope) = execute(scope) { lease, config ->
        val id = active(lease, config)
        val profile = profile(JSONObject(call(lease, config, "/profile")).getJSONObject("profile"))
        val checkpoint = JSONObject(call(lease, config, "/signing-state"))
        require(checkpoint.getString("card_id") == id && checkpoint.getString("source") == "card-and-verified-counter")
        val storage = JSONObject(call(lease, config, "/storage"))
        val receipts = receipts(lease, config)
        NativeCardSnapshot(id, profile, "0", "0", uint(checkpoint, "sign_counter"),
            storage.getInt("receipt_count"), storage.getInt("receipt_capacity"), receipts).also {
            require(it.receiptCapacity == 32 && it.receiptCount == receipts.size && uint(storage, "sign_counter") == it.counter)
        }
    }
    override suspend fun saveProfile(scope: ProjectScope, profile: NativeCardProfile) = execute(scope) { lease, config ->
        active(lease, config)
        val original = profile(JSONObject(call(lease, config, "/profile")).getJSONObject("profile"))
        if (original.employeeCode != profile.employeeCode || !profile.valid()) throw ApiFailure(AppFailure("PROFILE_INVALID", 422))
        if (original.copy(email = profile.email) != profile) throw ApiFailure(AppFailure("PROFILE_ADMIN_REQUIRED", 403))
        call(lease, config, "/profile", profileBody(profile))
        require(profile(JSONObject(call(lease, config, "/profile")).getJSONObject("profile")) == profile)
        client.confirmBridge("/profile", lease.token); Unit
    }
    override suspend fun syncProfile(scope: ProjectScope) = execute(scope) { lease, config ->
        active(lease, config)
        require(bool(JSONObject(call(lease, config, "/profile/sync", JSONObject())), "synced"))
        client.confirmBridge("/profile/sync", lease.token); Unit
    }
    override suspend fun photo(scope: ProjectScope) = execute(scope) { lease, config ->
        active(lease, config)
        val row = JSONObject(call(lease, config, "/profile/photo"))
        if (!bool(row, "has_photo")) null else {
            val bytes = java.util.Base64.getDecoder().decode(row.getString("image_base64"))
            require(bytes.size in 1..32000 && OracleCardCodec.hash(bytes) == row.getString("sha256"))
            NativeCardPhoto(bytes, row.getString("mime_type").also { require(it in setOf("image/png", "image/jpeg")) }, row.getString("sha256"))
        }
    }
    // No admin consent proof exists in the current app contract. Do not reuse owner self-upload.
    override suspend fun savePhoto(scope: ProjectScope, bytes: ByteArray): AppResult<Unit> =
        AppResult.Failure(AppFailure("PROFILE_ADMIN_REQUIRED", 403))
    // Legacy interfaces remain for recovery journals; removed operations never send a request.
    override suspend fun grants(scope: ProjectScope): AppResult<List<NativeQuotaGrant>> =
        AppResult.Failure(AppFailure("FEATURE_REMOVED", 410))
    override suspend fun claim(scope: ProjectScope, grant: NativeQuotaGrant, pin: String): AppResult<Unit> =
        AppResult.Failure(AppFailure("FEATURE_REMOVED", 410))
    override suspend fun reconcile(scope: ProjectScope) = execute(scope) { lease, config ->
        val id = active(lease, config)
        val result = JSONObject(call(lease, config, "/signing-state"))
        require(result.getString("card_id") == id && result.getString("source") == "card-and-verified-counter")
        reconcilePending(lease, id, receipts(lease, config)); Unit
    }
    override suspend fun archive(scope: ProjectScope) = execute(scope) { lease, config ->
        val id = active(lease, config)
        val receipts = receipts(lease, config)
        val result = JSONObject(call(lease, config, "/receipts/archive", JSONObject())).getInt("archived")
        require(result in 0..32)
        require(JSONObject(call(lease, config, "/storage")).getInt("receipt_count") == 0)
        reconcilePending(lease, id, receipts)
        client.confirmBridge("/receipts/archive", lease.token); result
    }
    private suspend fun reconcilePending(lease: SessionStore.Lease, cardId: String, receipts: List<NativeCardReceipt>) {
        val checkpoint = JSONObject(client.call(lease.serverUrl, "/oracle/cards/${apiId(cardId)}/signing-state", token = lease.token))
        val counter = java.math.BigInteger(uint(checkpoint, "sign_counter"))
        for (receipt in receipts) if (receipt.action in setOf("1", "2") && java.math.BigInteger(receipt.counter) <= counter)
            client.reconciledNativeSpend(lease.token, receipt.challengeId!!, receipt.descriptorHash!!)
    }
    override suspend fun complete(scope: ProjectScope, challenge: DecisionChallenge) = execute(scope) { lease, config ->
        val id = active(lease, config)
        require(challenge.cardId == id && lease.account.hasRole(scope.projectId, ProjectRole.APPROVER))
        val receipt = receipts(lease, config).singleOrNull { it.challengeId == challenge.id && it.descriptorHash == challenge.descriptorHash }
            ?: throw ApiFailure(AppFailure("DECISION_RECEIPT_NOT_FOUND", 404))
        bool(JSONObject(call(lease, config, "/decisions/complete", JSONObject().put("receipt_index", receipt.index))), "backend_accepted")
    }
    override fun forget() {
        authenticationEpoch.incrementAndGet()
        credentials?.pairing?.fill('\u0000'); credentials = null; mutable.value = BridgeStatus()
    }
    override fun retain(scope: ProjectScope?) { if (credentials?.scope != scope) forget() }
    override fun invalidateAuthentication() { authenticationEpoch.incrementAndGet(); mutable.value = mutable.value.copy(authenticated = false) }
}
