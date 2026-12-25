package com.example.smartcard.data.remote.backend

import com.example.smartcard.domain.model.*
import org.json.JSONArray
import org.json.JSONObject

interface DeploymentApi {
    suspend fun history(server: String, token: String, project: String): ProjectHistory
    suspend fun devices(server: String, token: String, device: String): DeviceJobs
    suspend fun detail(server: String, token: String, id: String): Deployment
    suspend fun prepare(server: String, token: String, draft: PrepareDraft, key: String): Deployment
    suspend fun rollback(server: String, token: String, draft: RollbackDraft, key: String): ReleaseRequest
}
private fun JSONObject.optionalText(key: String) = if (isNull(key)) null else getString(key)
private fun JSONObject.optionalEpoch(key: String) = if (isNull(key)) null else getLong(key)
private fun deployment(row: JSONObject) = Deployment(row.getString("id"), row.getString("request_id"), row.optionalText("approval_id"), row.optionalText("approval_group_id"),
    row.getString("device_id"), row.getString("runner_id"), row.getString("prepared_by"), row.getString("status"), row.optionalText("installed_sha256"),
    row.optionalText("observed_version_code"), row.getLong("prepared_at"), row.optionalEpoch("started_at"), row.optionalEpoch("finished_at"), row.optionalText("reason"))
private fun <T> JSONArray.rows(mapper: (JSONObject) -> T) = (0 until length()).map { mapper(getJSONObject(it)) }
class HttpDeploymentApi(private val client: BackendClient) : DeploymentApi {
    override suspend fun history(server: String, token: String, project: String) = JSONObject(client.call(server, "/projects/${apiId(project)}/history", token = token)).let { row ->
        val approvals = HttpApprovalApi(client)
        ProjectHistory(row.getJSONArray("requests").rows { ReleaseDto(it).toDomain() }, row.getJSONArray("approvals").rows(approvals::approval),
            row.getJSONArray("deployments").rows(::deployment), row.getJSONArray("revocations").rows {
                RevocationEvent(it.getString("id"), it.getString("approval_id"), it.getString("actor_id"), it.getString("reason"), it.getLong("created_at"))
            })
    }
    override suspend fun devices(server: String, token: String, device: String) = JSONObject(client.call(server, "/devices/${apiId(device)}/deployments", token = token)).let {
        DeviceJobs(it.optionalText("current_deployment_id"), it.getJSONArray("jobs").rows(::deployment))
    }
    override suspend fun detail(server: String, token: String, id: String) = deployment(JSONObject(client.call(server, "/deployments/${apiId(id)}", token = token)))
    override suspend fun prepare(server: String, token: String, draft: PrepareDraft, key: String): Deployment {
        require((draft.groupId != null) xor (draft.approvalId != null))
        val body = JSONObject().put("runner_id", draft.runnerId)
        if (draft.groupId != null) body.put("approval_group_id", draft.groupId) else body.put("approval_id", draft.approvalId)
        return deployment(JSONObject(client.call(server, (if (draft.groupId != null) "/v2" else "") + "/deployments/prepare", "POST", token, body.toString(), key, recoveryReference = draft.requestId)))
    }
    override suspend fun rollback(server: String, token: String, draft: RollbackDraft, key: String) = ReleaseDto(JSONObject(client.call(server, "/v2/rollback-requests", "POST", token,
        JSONObject().put("target_deployment_id", draft.targetId).put("approver_ids", JSONArray(draft.approverIds)).put("reason", draft.reason).toString(), key))).toDomain()
}
