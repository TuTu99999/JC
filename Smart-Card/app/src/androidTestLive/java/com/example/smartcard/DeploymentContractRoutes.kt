package com.example.smartcard

import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.CopyOnWriteArrayList

/** Backend and Bridge run contract fixture. It does not install an APK or execute runner credentials. */
class DeploymentContractRoutes(private val releases: ReleaseContractRoutes, private val approvals: ApprovalContractRoutes) {
    data class Write(val path: String, val key: String, val body: String)
    val writes = CopyOnWriteArrayList<Write>()
    val jobs = CopyOnWriteArrayList<JSONObject>()
    val current = mutableMapOf<String, String>()
    val revocations = CopyOnWriteArrayList<JSONObject>()
    var dropPrepare = false
    var dropRollback = false
    var dropRun = false
    var leavePrepared = false
    var autoFinish = false
    var nextReadStatus = 200
    var nextWriteStatus = 200
    var foreignHistory = false
    var runCalls = 0
    private val replays = mutableMapOf<String, String>()
    private fun now() = System.currentTimeMillis() / 1000
    @Synchronized fun handle(raw: String, method: String, user: String, headers: Map<String, String>, bytes: ByteArray): ReleaseContractRoutes.Reply? {
        val path = raw.substringBefore('?')
        val owned = path.matches(Regex("/projects/[^/]+/history")) || path.matches(Regex("/devices/[^/]+/deployments")) ||
            path.startsWith("/deployments/") || path == "/v2/deployments/prepare" || path == "/v2/rollback-requests"
        if (!owned) return null
        if (method == "GET" && nextReadStatus != 200) { val code = nextReadStatus; nextReadStatus = 200; return failure(code, if (code == 401) "AUTH_INVALID" else "FORBIDDEN") }
        if (path.endsWith("/history")) {
            val project = path.split('/')[2]
            val rows = releases.rows.filter { it.getString("project_id") == project }.map { JSONObject(it.toString()) }
            if (foreignHistory && rows.isNotEmpty()) rows.first().put("project_id", "foreign")
            val ids = rows.map { it.getString("id") }
            val relevant = approvals.approvals.filter { it.getString("request_id") in ids }
            return reply(JSONObject().put("requests", JSONArray(rows)).put("approvals", JSONArray(relevant))
                .put("deployments", JSONArray(jobs.filter { it.getString("request_id") in ids }))
                .put("revocations", JSONArray(revocations.filter { event -> relevant.any { it.getString("id") == event.getString("approval_id") } })))
        }
        if (path.startsWith("/devices/")) {
            val id = path.split('/')[2]
            return reply(JSONObject().put("current_deployment_id", current[id] ?: JSONObject.NULL).put("jobs", JSONArray(jobs.filter { it.getString("device_id") == id })))
        }
        if (path.endsWith("/run")) {
            runCalls++
            val job = jobs.find { it.getString("id") == path.split('/')[2] } ?: return failure(404, "NOT_FOUND")
            if (headers["x-bridge-token"] != "fixture-pairing") return failure(401, "BRIDGE_PAIRING_REQUIRED")
            require(bytes.isEmpty())
            if (job.getString("prepared_by") != user) return failure(403, "FORBIDDEN")
            if (job.getString("status") != "PREPARED" || releases.frozen) return failure(409, "INVALID_STATE")
            if (!leavePrepared) job.put("status", "STARTED").put("started_at", now())
            if (autoFinish) finish(job.getString("id"), "SUCCEEDED")
            if (dropRun) { dropRun = false; return ReleaseContractRoutes.Reply(body = "", drop = true) }
            // Even a response that looks successful must not overwrite the backend state in Android.
            return reply(JSONObject().put("status", "SUCCEEDED"))
        }
        if (path.startsWith("/deployments/") && method == "GET") return jobs.find { it.getString("id") == path.substringAfterLast('/') }?.let(::reply) ?: failure(404, "NOT_FOUND")
        val body = JSONObject(bytes.toString(Charsets.UTF_8)); val key = headers["idempotency-key"].orEmpty()
        writes.add(Write(path, key, body.toString()))
        require(key.length >= 8)
        replays["$user:$path:$key"]?.let { return ReleaseContractRoutes.Reply(body = it) }
        if (nextWriteStatus != 200) { val status = nextWriteStatus; nextWriteStatus = 200; return failure(status, "VERSION_CONFLICT") }
        val result = if (path.endsWith("/prepare")) {
            if (user !in setOf("operator", "opsdev")) return failure(403, "FORBIDDEN")
            require(body.has("approval_group_id") && !body.has("approval_id") && !body.has("request_id"))
            val requestId = body.getString("approval_group_id").removePrefix("group-")
            val row = releases.rows.single { it.getString("id") == requestId }
            if (releases.frozen || !approvals.permitted || !approvals.hashValid) return failure(409, "PROJECT_FROZEN")
            if (body.getString("runner_id") != "runner-${row.getString("device_id")}") return failure(403, "FORBIDDEN")
            seedJob(row, "PREPARED", user)
        } else {
            if (user !in setOf("alpha", "opsdev")) return failure(403, "FORBIDDEN")
            require(body.has("approver_ids") && !body.has("approver_id"))
            val target = jobs.single { it.getString("id") == body.getString("target_deployment_id") }
            if (target.getString("status") != "SUCCEEDED" || current[target.getString("device_id")] == target.getString("id")) return failure(409, "INVALID_STATE")
            val source = releases.rows.single { it.getString("id") == target.getString("request_id") }
            releases.seed(source.getString("project_id"), user).put("action", "ROLLBACK").put("target_deployment_id", target.getString("id"))
                .put("base_deployment_id", current[target.getString("device_id")]).put("artifact_id", source.getString("artifact_id"))
                .put("approver_ids", body.getJSONArray("approver_ids")).put("reason", body.getString("reason"))
        }
        replays["$user:$path:$key"] = result.toString()
        val drop = if (path.endsWith("/prepare")) dropPrepare.also { dropPrepare = false } else dropRollback.also { dropRollback = false }
        return ReleaseContractRoutes.Reply(body = result.toString(), drop = drop)
    }
    fun seedJob(row: JSONObject, status: String = "SUCCEEDED", user: String = "operator"): JSONObject {
        val job = JSONObject().put("id", "deployment-${jobs.size}").put("request_id", row.getString("id")).put("approval_id", JSONObject.NULL)
            .put("approval_group_id", "group-${row.getString("id")}").put("device_id", row.getString("device_id"))
            .put("runner_id", "runner-${row.getString("device_id")}").put("prepared_by", user).put("status", status)
            .put("prepared_at", now() - jobs.size * 60).put("started_at", if (status != "PREPARED") now() - 20 else JSONObject.NULL)
            .put("finished_at", if (status in setOf("SUCCEEDED", "FAILED", "CANCELLED")) now() - 10 else JSONObject.NULL)
            .put("installed_sha256", if (status == "SUCCEEDED") "a".repeat(64) else JSONObject.NULL)
            .put("observed_version_code", if (status == "SUCCEEDED") "20" else JSONObject.NULL).put("reason", JSONObject.NULL)
        jobs.add(job); return job
    }
    fun approved(project: String = "p1"): JSONObject {
        val row = releases.seed(project, "alpha", "APPROVED").put("created_at", now()).put("approval_group", JSONObject().put("required_count", 2).put("signed_count", 2).put("status", "APPROVED").put("effective", true))
        repeat(2) { i -> approvals.approvals.add(JSONObject().put("id", "approved-${row.getString("id") }-$i").put("request_id", row.getString("id"))
            .put("revision", 1).put("approver_id", "reviewer${i+1}").put("card_id", "card-${i+1}").put("key_version", 1).put("descriptor_hash", "f".repeat(64))
            .put("sign_counter", "1").put("status", "ISSUED").put("expires_at", now()+3600).put("issued_at", now()).put("effective", true).put("effective_reasons", JSONArray())) }
        approvals.permitted = true
        return row
    }
    fun finish(id: String, status: String) {
        val job = jobs.single { it.getString("id") == id }; job.put("status", status).put("finished_at", now())
        if (status == "SUCCEEDED") {
            job.put("installed_sha256", "a".repeat(64)).put("observed_version_code", "20")
            current[job.getString("device_id")] = id
        }
    }
    private fun reply(value: JSONObject) = ReleaseContractRoutes.Reply(body = value.toString())
    private fun failure(status: Int, code: String) = ReleaseContractRoutes.Reply(status, JSONObject().put("error", JSONObject().put("code", code)).toString())
}
