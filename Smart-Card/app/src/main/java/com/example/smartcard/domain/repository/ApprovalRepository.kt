package com.example.smartcard.domain.repository

import com.example.smartcard.domain.model.*

interface ApprovalRepository {
    suspend fun review(scope: ProjectScope, id: String): AppResult<ApprovalReview>
    suspend fun verify(scope: ProjectScope, id: String): AppResult<ReleaseVerification>
    suspend fun cards(scope: ProjectScope): AppResult<List<RegisteredCard>>
    suspend fun challenge(scope: ProjectScope, review: ApprovalReview, card: RegisteredCard,
        comparisonAcknowledged: Boolean, revokeId: String?, reason: String?, key: String): AppResult<DecisionChallenge>
    suspend fun recorded(scope: ProjectScope, challenge: DecisionChallenge): AppResult<RecordedDecision?>
}
interface CardBridgeRepository {
    val state: kotlinx.coroutines.flow.StateFlow<BridgeStatus>
    fun configure(scope: ProjectScope, url: String, pairing: String): AppResult<Unit>
    suspend fun connect(scope: ProjectScope, reader: String): AppResult<BridgeStatus>
    suspend fun inspect(scope: ProjectScope): AppResult<BridgeStatus> = AppResult.Failure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))
    suspend fun verifyPin(scope: ProjectScope, pin: String): AppResult<BridgeStatus>
    suspend fun disconnect(scope: ProjectScope): AppResult<Unit>
    suspend fun sign(scope: ProjectScope, challenge: DecisionChallenge, pin: String): AppResult<Boolean>
    /** The Developer's card signs a submission challenge; returns the proof JSON for the backend. */
    suspend fun signSubmission(scope: ProjectScope, challengeId: String, pin: String): AppResult<String> = AppResult.Failure(AppFailure("FEATURE_UNSUPPORTED"))
    suspend fun changePin(scope: ProjectScope, card: ManagedCard, oldPin: String, newPin: String): AppResult<Boolean> = AppResult.Failure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))
    suspend fun readers(scope: ProjectScope): AppResult<List<String>> = AppResult.Failure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))
    suspend fun snapshot(scope: ProjectScope): AppResult<NativeCardSnapshot> = AppResult.Failure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))
    suspend fun saveProfile(scope: ProjectScope, profile: NativeCardProfile): AppResult<Unit> = AppResult.Failure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))
    suspend fun syncProfile(scope: ProjectScope): AppResult<Unit> = AppResult.Failure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))
    suspend fun profileChanges(scope: ProjectScope): AppResult<List<NativeProfileChange>> = AppResult.Failure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))
    suspend fun consentProfile(scope: ProjectScope, change: NativeProfileChange, pin: String): AppResult<Unit> = AppResult.Failure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))
    suspend fun photo(scope: ProjectScope): AppResult<NativeCardPhoto?> = AppResult.Failure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))
    suspend fun savePhoto(scope: ProjectScope, bytes: ByteArray): AppResult<Unit> = AppResult.Failure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))
    suspend fun grants(scope: ProjectScope): AppResult<List<NativeQuotaGrant>> = AppResult.Failure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))
    suspend fun claim(scope: ProjectScope, grant: NativeQuotaGrant, pin: String): AppResult<Unit> = AppResult.Failure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))
    suspend fun reconcile(scope: ProjectScope): AppResult<Unit> = AppResult.Failure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))
    suspend fun archive(scope: ProjectScope): AppResult<Int> = AppResult.Failure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))
    suspend fun complete(scope: ProjectScope, challenge: DecisionChallenge): AppResult<Boolean> = AppResult.Failure(AppFailure("BRIDGE_CONTRACT_UNSUPPORTED"))
    suspend fun enrollmentUsers(scope: ProjectScope): AppResult<List<ManagedUser>> = AppResult.Failure(AppFailure("ADMIN_WEB_REQUIRED"))
    suspend fun prepareEnrollment(scope: ProjectScope, user: ManagedUser): AppResult<NativeEnrollment> = AppResult.Failure(AppFailure("ADMIN_WEB_REQUIRED"))
    suspend fun personalize(scope: ProjectScope, enrollment: NativeEnrollment, profile: NativeCardProfile, pin: String): AppResult<Unit> = AppResult.Failure(AppFailure("ADMIN_WEB_REQUIRED"))
    suspend fun syncRevocation(scope: ProjectScope): AppResult<Boolean> = AppResult.Failure(AppFailure("ADMIN_WEB_REQUIRED"))
    suspend fun syncRevocation(scope: ProjectScope, expectedCardId: String): AppResult<Boolean> = AppResult.Failure(AppFailure("ADMIN_WEB_REQUIRED"))
    fun forget()
    fun retain(scope: ProjectScope?)
    fun invalidateAuthentication()
}
