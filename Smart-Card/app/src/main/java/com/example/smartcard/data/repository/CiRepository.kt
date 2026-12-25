package com.example.smartcard.data.repository

import com.example.smartcard.data.remote.backend.BackendClient
import com.example.smartcard.data.remote.backend.apiId
import com.example.smartcard.domain.model.*
import org.json.JSONObject

/** Read the GitHub link of a project and ask the backend to pull new builds. The backend checks the Developer role. */
class CiRepository(private val client: BackendClient, private val access: ProjectAccess) {
    suspend fun get(scope: ProjectScope, userId: String) = access.execute(scope) { lease ->
        parse(JSONObject(client.call(lease.serverUrl, "/projects/${apiId(scope.projectId)}/ci", token = lease.token)), userId)
    }
    suspend fun sync(scope: ProjectScope, userId: String) = access.execute(scope) { lease ->
        parse(JSONObject(client.call(lease.serverUrl, "/projects/${apiId(scope.projectId)}/ci/sync", "POST", lease.token, "{}")), userId)
    }
    suspend fun connect(scope: ProjectScope, userId: String, repository: String, artifact: String, token: String?) = access.execute(scope) { lease ->
        val body = JSONObject().put("repository", repository).put("artifact_name", artifact).apply { token?.let { put("token", it) } }
        parse(JSONObject(client.call(lease.serverUrl, base(scope), "PUT", lease.token, body.toString())), userId)
    }
    suspend fun disconnect(scope: ProjectScope, userId: String) = access.execute(scope) { lease ->
        client.call(lease.serverUrl, base(scope), "DELETE", lease.token)
        parse(JSONObject(client.call(lease.serverUrl, base(scope), token = lease.token)), userId)
    }
    suspend fun linkMe(scope: ProjectScope, userId: String, login: String) = access.execute(scope) { lease ->
        parse(JSONObject(client.call(lease.serverUrl, base(scope) + "/me", "PUT", lease.token, JSONObject().put("github_login", login).toString())), userId)
    }
    suspend fun unlinkMe(scope: ProjectScope, userId: String) = access.execute(scope) { lease ->
        parse(JSONObject(client.call(lease.serverUrl, base(scope) + "/me", "DELETE", lease.token)), userId)
    }
    private fun base(scope: ProjectScope) = "/projects/${apiId(scope.projectId)}/ci"
    companion object {
        private fun JSONObject.text(key: String) = if (isNull(key)) null else getString(key)
        fun parse(row: JSONObject, userId: String): CiLink {
            val ids = row.getJSONArray("identities"); val builds = row.getJSONArray("builds")
            val mine = (0 until ids.length()).map { ids.getJSONObject(it) }.find { it.getString("user_id") == userId }?.getString("github_login")
            return CiLink(row.text("repository"), row.text("artifact_name"), if (row.isNull("last_sync_at")) null else row.getLong("last_sync_at"), row.text("last_error"), mine,
                (0 until builds.length()).map { builds.getJSONObject(it) }.map { b ->
                    CiBuild(b.getInt("run_number"), b.getString("run_url"), b.getString("status") == "IMPORTED", b.text("reason"), b.text("developer_id"),
                        b.getString("commit_sha"), b.text("branch"), b.getString("actor"), b.text("commit_message"), b.getLong("built_at"))
                }.filter { it.developerId == null || it.developerId == userId })  // as on the web: own builds and unclaimed ones
        }
    }
}
