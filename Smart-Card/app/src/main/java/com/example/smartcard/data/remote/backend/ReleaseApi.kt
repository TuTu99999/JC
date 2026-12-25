package com.example.smartcard.data.remote.backend

import com.example.smartcard.domain.model.*
import java.io.File
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import java.net.URLEncoder
import org.json.JSONArray
import org.json.JSONObject

/** JSON DTOs are owned by the remote layer and mapped before reaching repositories/UI. */
class ArtifactDto(private val json: JSONObject) {
    fun toDomain() = Artifact(json.getString("id"), json.getString("project_id"), json.getString("package_name"),
        json.getString("version_name"), json.getString("version_code"), json.getString("sha256"),
        json.getString("certificate_sha256"), json.getLong("size"), json.getJSONArray("permissions").strings(),
        json.nullInt("min_sdk"), json.nullInt("target_sdk"), json.nullString("uploaded_by"), json.optLong("created_at",0),
        json.optInt("version",1), if(json.isNull("archived_at"))null else json.getLong("archived_at"), json.nullString("archive_reason"),
        json.optJSONObject("ci")?.let { CiProvenance(it.getInt("run_number"), it.getString("run_url"), it.getString("repository"), it.getString("commit_sha"),
            it.nullString("branch"), it.getString("actor"), it.nullString("commit_message"), it.getLong("built_at")) })
}
class ReleaseDto(private val json: JSONObject) {
    fun toDomain(): ReleaseRequest {
        val group = json.optJSONObject("approval_group")
        return ReleaseRequest(json.getString("id"), json.getString("release_id"), json.getString("project_id"),
            json.getString("artifact_id"), json.getString("environment_id"), json.getString("device_id"),
            json.getString("requester_id"), json.optJSONArray("approver_ids")?.strings()
                ?: listOfNotNull(json.nullString("approver_id")), json.getString("reason"), json.getString("action"),
            json.getString("status"), json.getInt("revision"), json.optJSONArray("signed_approver_ids")?.strings().orEmpty(),
            group?.nullInt("required_count"), group?.nullInt("signed_count"), group?.nullString("status"),
            group?.let { if (it.isNull("effective")) null else it.getBoolean("effective") }, json.optBoolean("approval_round_invalidated"),
            json.nullString("target_deployment_id"), json.nullString("base_deployment_id"), json.optLong("created_at", 0))
    }
}
private fun JSONArray.strings() = (0 until length()).map { getString(it) }
private fun JSONObject.nullInt(key: String) = if (isNull(key)) null else getInt(key)
private fun JSONObject.nullString(key: String) = if (isNull(key)) null else getString(key)
fun apiId(value: String): String = URLEncoder.encode(value, "UTF-8").replace("+", "%20")
private fun objects(body: String) = JSONArray(body).let { rows -> (0 until rows.length()).map { rows.getJSONObject(it) } }

interface ReleaseApi {
    suspend fun artifacts(server: String, token: String, project: String): List<Artifact>
    suspend fun allArtifacts(server: String, token: String, project: String): List<Artifact> = artifacts(server,token,project)
    suspend fun archive(server: String, token: String, artifact: Artifact, reason: String, key: String): Artifact = throw ApiFailure(AppFailure("FEATURE_UNSUPPORTED"))
    suspend fun catalog(server: String, token: String, project: String): ReleaseCatalog
    /** [archived] also lists archived APKs, so old requests and rollbacks can name them. */
    suspend fun catalog(server: String, token: String, project: String, archived: Boolean): ReleaseCatalog =
        catalog(server, token, project).let { if (archived) it.copy(artifacts = allArtifacts(server, token, project)) else it }
    suspend fun upload(server: String, token: String, project: String, file: File, key: String): Artifact
    suspend fun list(server: String, token: String, project: String): List<ReleaseRequest>
    suspend fun detail(server: String, token: String, id: String): ReleaseRequest
    suspend fun save(server: String, token: String, draft: ReleaseDraft, id: String?, revision: Int?, key: String): ReleaseRequest
    suspend fun act(server: String, token: String, id: String, revision: Int, action: String, reason: String?, key: String): ReleaseRequest
    /** Opens the challenge the Developer's card signs; returns its id. */
    suspend fun prepareSubmission(server: String, token: String, id: String, revision: Int, action: String, key: String): String = throw ApiFailure(AppFailure("FEATURE_UNSUPPORTED"))
    /** Submit or resubmit with the card's proof (revision, confirmation_id, signature_hex). */
    suspend fun submitSigned(server: String, token: String, id: String, action: String, proof: String, key: String): ReleaseRequest = throw ApiFailure(AppFailure("FEATURE_UNSUPPORTED"))
}
class HttpReleaseApi(private val client: BackendClient) : ReleaseApi {
    override suspend fun artifacts(server: String, token: String, project: String) = artifactPages(server,token,project,false)
    override suspend fun allArtifacts(server: String, token: String, project: String) = artifactPages(server,token,project,true)
    private suspend fun artifactPages(server: String, token: String, project: String, archived: Boolean): List<Artifact> {
        val result=mutableListOf<Artifact>();val seen=mutableSetOf<String>();var offset=0
        while(true) {
            require(offset<=100000)
            val rows=objects(client.call(server,"/projects/${apiId(project)}/artifacts?include_archived=$archived&limit=100&offset=$offset",token=token)).map { ArtifactDto(it).toDomain() }
            require(rows.all { it.projectId==project && seen.add(it.id) })
            result+=rows
            if(rows.size<100) return result
            offset+=rows.size
        }
    }
    override suspend fun archive(server: String, token: String, artifact: Artifact, reason: String, key: String): Artifact {
        val action=if(artifact.archivedAt==null)"archive" else "restore"
        val body=JSONObject().put("reason",reason).put("expected_version",artifact.version)
        return ArtifactDto(JSONObject(client.call(server,"/artifacts/${apiId(artifact.id)}/$action","POST",token,body.toString(),key))).toDomain()
    }
    override suspend fun catalog(server: String, token: String, project: String) = catalog(server, token, project, false)
    // The reads are independent, so they go out together: one round trip instead of six or more.
    override suspend fun catalog(server: String, token: String, project: String, archived: Boolean): ReleaseCatalog = coroutineScope {
        val prefix = "/projects/${apiId(project)}"
        val artifactsCall = async { artifactPages(server, token, project, archived) }
        val placesCall = async {
            val environments = objects(client.call(server, "$prefix/environments", token = token)).map {
                ReleaseEnvironment(it.getString("id"), it.getString("project_id"), it.getString("name"))
            }
            environments to environments.map { env -> async {
                objects(client.call(server, "/environments/${apiId(env.id)}/devices", token = token)).map {
                    ReleaseDevice(it.getString("id"), it.getString("environment_id"), it.getString("name"), it.getString("serial"), it.nullString("runner_id"))
                }
            } }.awaitAll().flatten()
        }
        val policyCall = async { JSONObject(client.call(server, "$prefix/approval-policy", token = token)) }
        val controlCall = async { JSONObject(client.call(server, "$prefix/release-control", token = token)) }
        val members = objects(client.call(server, "$prefix/members", token = token)).map { row ->
            ProjectMember(row.getString("id"), row.getString("username"), row.nullString("display_name"),
                row.getJSONArray("roles").strings().mapNotNull { runCatching { ProjectRole.valueOf(it) }.getOrNull() }.toSet())
        }
        val (environments, devices) = placesCall.await()
        val artifacts = artifactsCall.await()
        val policy = policyCall.await()
        require(policy.getString("project_id") == project)
        val counts = policy.getJSONArray("environments").let { rows -> (0 until rows.length()).associate { index ->
            rows.getJSONObject(index).let { it.getString("environment_id") to it.getInt("required_approvals").also { count -> require(count in 1..2) } }
        } }
        val control = controlCall.await()
        require(control.getString("project_id") == project)
        require(environments.all { it.projectId == project } && artifacts.all { it.projectId == project })
        require(devices.all { device -> environments.any { it.id == device.environmentId } })
        require(environments.all { it.id in counts })
        ReleaseCatalog(artifacts, environments, devices, members, counts, control.getBoolean("frozen"))
    }
    override suspend fun upload(server: String, token: String, project: String, file: File, key: String) =
        ArtifactDto(JSONObject(client.call(server, "/artifacts?project_id=${apiId(project)}", "POST", token, key = key, file = file))).toDomain()
    override suspend fun list(server: String, token: String, project: String) =
        objects(client.call(server, "/release-requests?project_id=${apiId(project)}", token = token)).map { ReleaseDto(it).toDomain() }
    override suspend fun detail(server: String, token: String, id: String) =
        ReleaseDto(JSONObject(client.call(server, "/release-requests/${apiId(id)}", token = token))).toDomain()
    override suspend fun save(server: String, token: String, draft: ReleaseDraft, id: String?, revision: Int?, key: String): ReleaseRequest {
        val body = JSONObject().put("project_id", draft.projectId).put("artifact_id", draft.artifactId)
            .put("environment_id", draft.environmentId).put("device_id", draft.deviceId)
            .put("approver_ids", JSONArray(draft.approverIds)).put("reason", draft.reason)
        if (id != null) body.put("revision", requireNotNull(revision))
        val path = "/v2/release-requests" + if (id == null) "" else "/${apiId(id)}"
        return ReleaseDto(JSONObject(client.call(server, path, if (id == null) "POST" else "PUT", token, body.toString(), key))).toDomain()
    }
    override suspend fun act(server: String, token: String, id: String, revision: Int, action: String, reason: String?, key: String): ReleaseRequest {
        require(action in setOf("submit", "withdraw", "reject", "resubmit"))
        val body = JSONObject().put("revision", revision)
        if (reason != null) body.put("reason", reason)
        return ReleaseDto(JSONObject(client.call(server, "/release-requests/${apiId(id)}/$action", "POST", token, body.toString(), key))).toDomain()
    }
    override suspend fun prepareSubmission(server: String, token: String, id: String, revision: Int, action: String, key: String): String {
        require(action in setOf("submit", "resubmit"))
        val body = JSONObject().put("revision", revision).put("action", action)
        val challenge = JSONObject(client.call(server, "/release-requests/${apiId(id)}/submission-challenges", "POST", token, body.toString(), key))
        require(challenge.getString("request_id") == id && challenge.getInt("revision") == revision && challenge.getString("action") == action)
        return challenge.getString("id")
    }
    override suspend fun submitSigned(server: String, token: String, id: String, action: String, proof: String, key: String): ReleaseRequest {
        require(action in setOf("submit", "resubmit"))
        return ReleaseDto(JSONObject(client.call(server, "/release-requests/${apiId(id)}/$action", "POST", token, proof, key))).toDomain()
    }
}
