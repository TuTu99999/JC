package com.example.smartcard.data.repository

import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.ApprovalRepository
import org.json.JSONObject
import org.json.JSONArray

class DefaultApprovalRepository(private val api: HttpApprovalApi, private val access: ProjectAccess) : ApprovalRepository {
    private suspend fun challenge(server: String, token: String, body: String, revokeId: String?): DecisionChallenge {
        val native = if (api.needsNativeDescriptor(body)) api.get(server, token, "/oracle/signing-challenges/${apiId(JSONObject(body).getString("id"))}") else null
        return api.challenge(body, revokeId, native)
    }
    override suspend fun review(scope: ProjectScope, id: String) = access.execute(scope) { lease ->
        val path = "/release-requests/${apiId(id)}"
        suspend fun row() = ReleaseDto(JSONObject(api.get(lease.serverUrl, lease.token, path))).toDomain().also { require(it.projectId == scope.projectId && it.id == id) }
        val release = row()
        val comparison = api.comparison(api.get(lease.serverUrl, lease.token, "$path/comparison"))
        require(comparison.proposed.id == release.artifactId && comparison.proposed.projectId == scope.projectId)
        require(comparison.baseline == null || comparison.baseline.projectId == scope.projectId)
        val approvals = api.approvals(api.get(lease.serverUrl, lease.token, "$path/approvals"))
        require(approvals.all { it.requestId == id })
        val group = try { api.group(api.get(lease.serverUrl, lease.token, "$path/approval-group")) }
        catch (e: ApiFailure) { if (e.failure.status == 404 && release.requiredCount == null) null else throw e }
        require(group == null || group.requestId == id && group.revision == release.revision)
        val control = JSONObject(api.get(lease.serverUrl, lease.token, "/projects/${apiId(scope.projectId)}/release-control"))
        require(control.getString("project_id") == scope.projectId)
        val latest = row()
        if (latest != release) throw ApiFailure(AppFailure("COMPARISON_STALE", 409))
        ApprovalReview(release, comparison, approvals, group, control.getBoolean("frozen"))
    }
    override suspend fun verify(scope: ProjectScope, id: String) = access.execute(scope) { lease ->
        val path = "/release-requests/${apiId(id)}"
        val release = ReleaseDto(JSONObject(api.get(lease.serverUrl, lease.token, path))).toDomain()
        require(release.projectId == scope.projectId && release.id == id)
        api.verification(api.get(lease.serverUrl, lease.token, "$path/verification")).also { result ->
            require(result.evidence.all { JSONObject(it.descriptor).getString("project_id") == scope.projectId && JSONObject(it.descriptor).getString("request_id") == id })
            val latest = ReleaseDto(JSONObject(api.get(lease.serverUrl, lease.token, path))).toDomain()
            if (latest != release) throw ApiFailure(AppFailure("COMPARISON_STALE", 409))
        }
    }
    override suspend fun cards(scope: ProjectScope) = access.execute(scope) { lease ->
        JSONObject(api.get(lease.serverUrl, lease.token, "/me/profile")).let { profile ->
            val id = profile.optString("card_id").takeIf { !profile.isNull("card_id") && it.isNotBlank() }
            if (id == null) emptyList() else api.cards(JSONArray().put(JSONObject(api.get(lease.serverUrl, lease.token, "/cards/${apiId(id)}"))).toString())
                .also { require(it.single().id == id && it.single().ownerId == lease.account.id) }
        }
    }
    override suspend fun challenge(scope: ProjectScope, review: ApprovalReview, card: RegisteredCard,
        comparisonAcknowledged: Boolean, revokeId: String?, reason: String?, key: String) = access.execute(scope, ProjectRole.APPROVER) { lease ->
        require(review.request.projectId == scope.projectId && card.ownerId == lease.account.id && card.status == "ACTIVE")
        val approval = revokeId?.let { id -> review.approvals.find { it.id == id } }
        if (revokeId != null) {
            if (approval == null || !SigningRules.canRevoke(review, lease.account, approval) || approval.cardId != card.id || reason.isNullOrBlank())
                throw ApiFailure(AppFailure("FORBIDDEN", 403))
        } else if (!comparisonAcknowledged || !SigningRules.canSign(review, lease.account)) throw ApiFailure(AppFailure("COMPARISON_STALE", 409))
        val body = JSONObject().put("card_id", card.id)
        val path = if (revokeId != null) {
            body.put("reason", reason!!.trim())
            "/approvals/${apiId(revokeId)}/revocation-challenges"
        } else {
            body.put("revision", review.request.revision).put("comparison_version", review.comparison.version).put("comparison_ack", true)
            (if (review.group != null) "/v2" else "") + "/release-requests/${apiId(review.request.id)}/signing-challenges"
        }
        challenge(lease.serverUrl, lease.token, api.post(lease.serverUrl, lease.token, path, body, key), revokeId).also { challenge ->
            val descriptor = JSONObject(challenge.descriptor)
            require(challenge.requestId == review.request.id && challenge.revision == review.request.revision && challenge.cardId == card.id)
            require(challenge.action == if (revokeId == null) review.request.action else "REVOKE_APPROVAL")
            require(descriptor.getString("project_id") == scope.projectId && descriptor.getString("approver_user_id") == lease.account.id)
            require(descriptor.getString("artifact_id") == review.comparison.proposed.id && descriptor.getString("artifact_sha256") == review.comparison.proposed.sha256)
            require(descriptor.getString("environment_id") == review.request.environmentId && descriptor.getString("device_id") == review.request.deviceId)
            require(descriptor.getString("package_name") == review.comparison.proposed.packageName && descriptor.getString("version_code") == review.comparison.proposed.versionCode)
            require(descriptor.getString("certificate_sha256") == review.comparison.proposed.certificateSha256)
            require(challenge.keyVersion == card.keyVersion)
            challenge.nativeDescriptorHex?.let { hex ->
                val fields = com.example.smartcard.core.network.OracleCardCodec.decision(hex).fields
                require(fields["release_id"] == review.request.releaseId && fields["requester_id"] == review.request.requesterId)
                require(fields["version_name"] == review.comparison.proposed.versionName && fields["apk_size"] == review.comparison.proposed.size.toString())
                require(fields["required_approvals"] == (if (revokeId != null) 1 else review.group?.required ?: 1).toString())
                if (revokeId != null) require(fields["original_descriptor_hash"] == approval!!.descriptorHash)
                if (revokeId != null || challenge.action == "ROLLBACK") require(fields["reason_hash"] == com.example.smartcard.core.network.OracleCardCodec.hash((if (revokeId != null) reason!!.trim() else review.request.reason).toByteArray(Charsets.UTF_8)))
            }
            if (revokeId == null) {
                require(descriptor.getString("comparison_version") == review.comparison.version)
                val base = if (descriptor.isNull("base_deployment_id")) null else descriptor.getString("base_deployment_id")
                require(base == review.comparison.baseDeploymentId)
                if (review.group != null) require(descriptor.getString("approval_group_id") == review.group.id && descriptor.getString("policy_hash") == review.group.policyHash)
            }
        }
    }
    override suspend fun recorded(scope: ProjectScope, challenge: DecisionChallenge) = access.execute(scope, ProjectRole.APPROVER) { lease ->
        val current = challenge(lease.serverUrl, lease.token, api.get(lease.serverUrl, lease.token, "/signing-challenges/${apiId(challenge.id)}"), challenge.revokesApprovalId)
        require(current.copy(descriptor = challenge.descriptor, completedAt = challenge.completedAt) == challenge)
        if (current.completedAt == null) null
        else if (challenge.revokesApprovalId != null) {
            val approval = api.approval(JSONObject(api.get(lease.serverUrl, lease.token, "/approvals/${apiId(challenge.revokesApprovalId)}")))
            require(approval.requestId == challenge.requestId && approval.approverId == lease.account.id && approval.cardId == challenge.cardId && approval.status == "REVOKED")
            RecordedDecision(approval.id, "REVOCATION", approval.status)
        } else {
            val approvals = api.approvals(api.get(lease.serverUrl, lease.token, "/release-requests/${apiId(challenge.requestId)}/approvals"))
            val approval = approvals.single { it.requestId == challenge.requestId && it.revision == challenge.revision &&
                it.approverId == lease.account.id && it.cardId == challenge.cardId && it.keyVersion == challenge.keyVersion && it.descriptorHash == challenge.descriptorHash }
            RecordedDecision(approval.id, "APPROVAL", approval.status)
        }
    }
}
