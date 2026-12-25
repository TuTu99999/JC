package com.example.smartcard

import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CopyOnWriteArrayList

/** Stateful contract fixture; validates exact v2 fields, expected revisions, binary bodies and keys. */
class ReleaseContractRoutes {
    data class Reply(val status: Int = 200, val body: String, val drop: Boolean = false)
    data class Mutation(val path: String, val method: String, val key: String, val body: String?, val hash: String?)
    val mutations = CopyOnWriteArrayList<Mutation>()
    val rows = CopyOnWriteArrayList<JSONObject>()
    private val replays = ConcurrentHashMap<String, Reply>()
    @Volatile var frozen = false
    @Volatile var nextMutationStatus = 200
    @Volatile var nextReadStatus = 200
    @Volatile var emptyArtifacts = false
    @Volatile var dropCreateResponse = false
    @Volatile var required = 2
    @Synchronized fun handle(rawPath: String, method: String, user: String, headers: Map<String, String>, bytes: ByteArray): Reply? {
        val path = rawPath.substringBefore('?')
        val project = rawPath.substringAfter("project_id=", "p1")
        val body = if (method in setOf("POST", "PUT") && path.contains("release-requests")) JSONObject(bytes.toString(Charsets.UTF_8)) else null
        val mutation = method in setOf("POST", "PUT") && (path == "/artifacts" || path.contains("release-requests"))
        val key = headers["idempotency-key"].orEmpty()
        if (mutation) {
            mutations.add(Mutation(path, method, key, body?.toString(), if (path == "/artifacts") digest(bytes) else null))
            if (key.length < 8) return error(422, "IDEMPOTENCY_KEY_REQUIRED")
            replays["$user:$path:$key"]?.let { return it }
            if (nextMutationStatus != 200) {
                val status = nextMutationStatus; nextMutationStatus = 200
                return error(status, if (status == 409) "VERSION_CONFLICT" else if (status == 403) "FORBIDDEN" else "VALIDATION_ERROR")
            }
        } else if (path in setOf("/artifacts", "/release-requests") && nextReadStatus != 200) {
            val status = nextReadStatus; nextReadStatus = 200
            return error(status, if (status == 401) "AUTH_INVALID" else "FORBIDDEN")
        }
        val reply: Reply = when {
            path == "/artifacts" && method == "GET" -> Reply(body = JSONArray(if (emptyArtifacts) emptyList<JSONObject>() else listOf(artifact(project))).toString())
            path == "/artifacts" && method == "POST" -> {
                if (headers["content-type"] != "application/octet-stream") return error(422, "VALIDATION_ERROR")
                Reply(body = artifact(project).put("sha256", digest(bytes)).put("size", bytes.size).toString())
            }
            path.matches(Regex("/projects/[^/]+/environments")) -> {
                val p = path.split('/')[2]
                Reply(body = JSONArray(listOf(JSONObject().put("id", "$p-prod").put("project_id", p).put("name", "Production"), JSONObject().put("id", "$p-stage").put("project_id", p).put("name", "Staging"))).toString())
            }
            path.matches(Regex("/environments/[^/]+/devices")) -> {
                val env = path.split('/')[2]
                Reply(body = JSONArray(listOf(JSONObject().put("id", "$env-device").put("environment_id", env).put("name", "Pixel Test").put("serial", "emulator-9000").put("runner_id", "runner-$env-device"))).toString())
            }
            path.matches(Regex("/projects/[^/]+/members")) -> Reply(body = JSONArray(listOf(
                member("alpha", "DEVELOPER"), member("reviewer1", "APPROVER"), member("reviewer2", "APPROVER"), member("alpha", "APPROVER")
            )).toString())
            path.endsWith("/approval-policy") -> {
                val p = path.split('/')[2]
                Reply(body = JSONObject().put("project_id", p).put("policy_version", 1).put("environments", JSONArray(listOf(
                    JSONObject().put("environment_id", "$p-prod").put("required_approvals", required), JSONObject().put("environment_id", "$p-stage").put("required_approvals", 1)
                ))).toString())
            }
            path.endsWith("/release-control") -> Reply(body = JSONObject().put("project_id", path.split('/')[2]).put("frozen", frozen).put("version", 1).toString())
            path == "/release-requests" && method == "GET" -> Reply(body = JSONArray(rows.filter { it.getString("project_id") == project }).toString())
            path == "/v2/release-requests" && method == "POST" -> {
                require(body!!.has("approver_ids") && !body.has("approver_id"))
                val row = newRow("request-${rows.size + 1}", body, user)
                rows.add(row); Reply(body = row.toString())
            }
            path.startsWith("/v2/release-requests/") && method == "PUT" -> {
                val row = rows.find { it.getString("id") == path.substringAfterLast('/') } ?: return error(404, "NOT_FOUND")
                if (body!!.getInt("revision") != row.getInt("revision")) return error(409, "VERSION_CONFLICT")
                body.keys().forEach { k -> if (k != "revision") row.put(k, body.get(k)) }
                row.put("revision", row.getInt("revision") + 1); Reply(body = row.toString())
            }
            path.startsWith("/release-requests/") -> {
                val id = path.split('/')[2]
                val row = rows.find { it.getString("id") == id } ?: return error(404, "NOT_FOUND")
                if (method == "GET") Reply(body = row.toString())
                else {
                    val action = path.substringAfterLast('/')
                    if (body!!.getInt("revision") != row.getInt("revision")) return error(409, "VERSION_CONFLICT")
                    if (frozen && action in setOf("submit", "resubmit")) return error(409, "PROJECT_FROZEN")
                    if (action == "resubmit") row.put("revision", row.getInt("revision") + 1)
                    row.put("status", when (action) { "submit", "resubmit" -> "PENDING_APPROVAL"; "withdraw" -> "WITHDRAWN"; "reject" -> "REJECTED"; else -> error("Unexpected action") })
                    if (action == "submit") row.put("approval_group", JSONObject().put("required_count", row.getJSONArray("approver_ids").length()).put("signed_count", 0).put("status", "OPEN").put("effective", false))
                    Reply(body = row.toString())
                }
            }
            else -> return null
        }
        if (mutation) replays["$user:$path:$key"] = reply
        if (path == "/v2/release-requests" && method == "POST" && dropCreateResponse) {
            dropCreateResponse = false; return reply.copy(drop = true)
        }
        return reply
    }
    private fun member(id: String, role: String) = JSONObject().put("id", id).put("username", id).put("display_name", id).put("roles", JSONArray(listOf(role)))
    private fun newRow(id: String, draft: JSONObject, user: String) = JSONObject(draft.toString()).put("id", id).put("release_id", "release-$id")
        .put("requester_id", user).put("status", "DRAFT").put("revision", 1).put("action", "RELEASE")
        .put("signed_approver_ids", JSONArray()).put("approval_round_invalidated", false)
    fun seed(project: String = "p1", requester: String = "alpha", status: String = "DRAFT"): JSONObject {
        val row = newRow("seed-${rows.size}", JSONObject().put("project_id", project).put("artifact_id", "$project-apk").put("environment_id", "$project-prod")
            .put("device_id", "$project-prod-device").put("approver_ids", JSONArray(listOf("reviewer1", "reviewer2"))).put("reason", "Fixture release reason"), requester).put("status", status)
        rows.add(row); return row
    }
    private fun artifact(project: String) = JSONObject().put("id", "$project-apk").put("project_id", project).put("package_name", "com.releasepass.$project")
        .put("version_name", "2.0").put("version_code", "20").put("sha256", "a".repeat(64)).put("certificate_sha256", "b".repeat(64))
        .put("size", 1024).put("permissions", JSONArray(listOf("android.permission.INTERNET"))).put("min_sdk", 26).put("target_sdk", 35)
    private fun digest(bytes: ByteArray) = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
    private fun error(status: Int, code: String) = Reply(status, JSONObject().put("error", JSONObject().put("code", code).put("field_errors", JSONArray())).toString())
}
