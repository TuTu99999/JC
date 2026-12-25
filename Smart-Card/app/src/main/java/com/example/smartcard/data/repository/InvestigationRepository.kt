package com.example.smartcard.data.repository

import com.example.smartcard.data.remote.backend.BackendClient
import com.example.smartcard.data.remote.backend.apiId
import com.example.smartcard.domain.model.*
import org.json.JSONArray
import org.json.JSONObject

/** Diagnostic cases of one deployment. The backend decides who may read or open them. */
class InvestigationRepository(private val client: BackendClient, private val access: ProjectAccess) {
    suspend fun list(scope: ProjectScope, deploymentId: String) = access.execute(scope) { lease ->
        page(JSONObject(client.call(lease.serverUrl, "/deployments/${apiId(deploymentId)}/diagnostic-cases?offset=0&limit=10", token = lease.token)))
            .also { require(it.context.deploymentId == deploymentId) }
    }
    suspend fun create(scope: ProjectScope, deploymentId: String, description: String, key: String) = access.execute(scope) { lease ->
        case(JSONObject(client.call(lease.serverUrl, "/deployments/${apiId(deploymentId)}/diagnostic-cases", "POST", lease.token,
            JSONObject().put("description", description).toString(), key)))
    }
    suspend fun cancel(scope: ProjectScope, item: InvestigationCase, key: String) = access.execute(scope) { lease ->
        case(JSONObject(client.call(lease.serverUrl, "/diagnostic-cases/${apiId(item.id)}/cancel", "POST", lease.token,
            JSONObject().put("expected_version", item.version).toString(), key)))
    }
    companion object {
        private fun JSONObject.text(key: String) = if (isNull(key)) null else getString(key)
        private fun JSONArray.strings() = (0 until length()).map { getString(it) }
        private fun JSONArray.findings() = (0 until length()).map { InvestigationFinding(getJSONObject(it).getString("text")) }
        fun context(row: JSONObject) = InvestigationContext(row.getString("deployment_id"), row.getString("package_name"), row.getString("version_name"),
            row.getString("version_code"), row.getString("device_name"), row.getString("deployment_status"), row.text("baseline_version"))
        fun case(row: JSONObject) = InvestigationCase(row.getString("id"), row.getString("status"), row.getInt("version"), row.getLong("created_at"),
            row.getLong("updated_at"), row.text("error_code"), row.getString("description"), row.optBoolean("context_changed"),
            row.optJSONObject("report")?.let { InvestigationReport(it.getString("summary"), it.getJSONArray("facts").findings(),
                it.getJSONArray("hypotheses").findings(), it.getJSONArray("missing").strings(), it.getJSONArray("recommendations").strings()) },
            row.getJSONArray("agents").let { a -> (0 until a.length()).map { InvestigationAgent(a.getJSONObject(it).getString("role"), a.getJSONObject(it).getString("status")) } },
            row.optBoolean("can_cancel"))
        fun page(row: JSONObject) = InvestigationPage(row.getJSONArray("items").let { a -> (0 until a.length()).map { case(a.getJSONObject(it)) } },
            row.getInt("total"), row.getBoolean("can_create"), row.getBoolean("provider_ready"), context(row.getJSONObject("context")))
    }
}
