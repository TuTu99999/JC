package com.example.smartcard

import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.Closeable
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.Executors

/** Local HTTP fixture for account endpoints and scoped release workflows; not a substitute for backend E2E. */
class ContractBackend : Closeable {
    data class Call(val path: String, val method: String, val bearer: Boolean, val correlation: String)
    private val socket = ServerSocket(0, 20, InetAddress.getByName("127.0.0.1"))
    private val workers = Executors.newCachedThreadPool()
    val url = "http://127.0.0.1:${socket.localPort}"
    val calls = CopyOnWriteArrayList<Call>()
    val releases = ReleaseContractRoutes()
    val approvals = ApprovalContractRoutes(releases)
    val quota = QuotaContractRoutes()
    val deployments = DeploymentContractRoutes(releases, approvals)
    @Volatile var loginStatus = 200
    @Volatile var projectsStatus = 200
    @Volatile var emptyProjects = false
    @Volatile var rejectMe = false
    init { workers.execute {
        while (!socket.isClosed) runCatching { socket.accept() }.getOrNull()?.let { client -> workers.execute { serve(client) } }
    } }
    private fun serve(client: Socket) = client.use { connection ->
        connection.soTimeout = 5000
        val input = connection.getInputStream()
        val bytes = ByteArrayOutputStream()
        while (bytes.size() < 16_384) {
            val byte = input.read(); if (byte < 0) return@use
            bytes.write(byte)
            if (bytes.size() >= 4 && bytes.toByteArray().takeLast(4) == listOf<Byte>(13, 10, 13, 10)) break
        }
        val lines = bytes.toString("UTF-8").split("\r\n")
        val first = lines.first().split(' ')
        val headers = lines.drop(1).filter { ':' in it }.associate { it.substringBefore(':').lowercase() to it.substringAfter(':').trim() }
        val count = headers["content-length"]?.toIntOrNull() ?: 0
        val body = ByteArray(count)
        var read = 0
        while (read < count) { val n = input.read(body, read, count - read); if (n < 0) break; read += n }
        val path = first[1]
        val auth = headers["authorization"].orEmpty()
        val user = auth.removePrefix("Bearer fixture-")
        calls.add(Call(path, first[0], auth.startsWith("Bearer fixture-"), headers["x-correlation-id"].orEmpty()))
        var status = 200
        var json = ""
        val releaseReply = deployments.handle(path, first[0], user, headers, body) ?: quota.handle(path, first[0], user, headers, body) ?: approvals.handle(path, first[0], user, headers, body) ?: releases.handle(path, first[0], user, headers, body)
        if (releaseReply?.drop == true) return@use
        if (releaseReply != null) { status = releaseReply.status; json = releaseReply.body }
        else when (path) {
            "/auth/login" -> {
                status = loginStatus
                if (status == 200) {
                    val username = JSONObject(body.toString(Charsets.UTF_8)).getString("username")
                    json = JSONObject().put("token", "fixture-$username").put("expires_at", System.currentTimeMillis() / 1000 + 3600).toString()
                }
            }
            "/me" -> {
                if (rejectMe || !auth.startsWith("Bearer fixture-")) status = 401
                else {
                    val memberships = JSONArray()
                    if (user == "alpha") {
                        memberships.put(JSONObject().put("project_id", "p1").put("project_name", "Atlas").put("role", "DEVELOPER"))
                        memberships.put(JSONObject().put("project_id", "p2").put("project_name", "Orion").put("role", "APPROVER"))
                    } else if (user in setOf("operator", "opsdev")) {
                        for (project in listOf("p1", "p2")) {
                            memberships.put(JSONObject().put("project_id", project).put("project_name", project).put("role", "OPERATOR"))
                            if (user == "opsdev") memberships.put(JSONObject().put("project_id", project).put("project_name", project).put("role", "DEVELOPER"))
                        }
                    } else if (user == "beta") memberships.put(JSONObject().put("project_id", "p3").put("project_name", "Nova").put("role", "AUDITOR"))
                    json = JSONObject().put("id", user).put("username", user).put("active", true).put("is_admin", user == "admin").put("memberships", memberships).toString()
                }
            }
            "/projects" -> {
                status = projectsStatus
                if (status == 200) {
                    val projects = JSONArray()
                    if (!emptyProjects) for ((id, name) in if (user == "beta") listOf("p3" to "Nova") else listOf("p1" to "Atlas", "p2" to "Orion")) {
                        projects.put(JSONObject().put("id", id).put("name", name))
                    }
                    json = projects.toString()
                }
            }
            "/auth/logout" -> status = 204
            else -> status = 404
        }
        if (status >= 400 && releaseReply == null) {
            val code = when (status) { 401 -> "AUTH_INVALID"; 403 -> "FORBIDDEN"; 429 -> "LOGIN_RATE_LIMITED"; 503 -> "BACKUP_IN_PROGRESS"; 422 -> "VALIDATION_ERROR"; else -> "HTTP_ERROR" }
            val fields = JSONArray()
            if (status == 422) fields.put(JSONObject().put("field", "username").put("message", "Invalid username"))
            json = JSONObject().put("error", JSONObject().put("code", code).put("message", "Fixture error").put("details", JSONObject()).put("field_errors", fields)).toString()
        }
        val output = json.toByteArray(Charsets.UTF_8)
        val extra = if (status in listOf(429, 503)) "Retry-After: 5\r\n" else if (status == 302) "Location: $url/redirect-target\r\n" else ""
        val head = "HTTP/1.1 $status Response\r\nContent-Type: application/json\r\nContent-Length: ${output.size}\r\nX-Correlation-ID: fixture-correlation\r\n${extra}Connection: close\r\n\r\n"
        connection.getOutputStream().apply { write(head.toByteArray()); write(output); flush() }
    }
    override fun close() { socket.close(); workers.shutdownNow() }
}
