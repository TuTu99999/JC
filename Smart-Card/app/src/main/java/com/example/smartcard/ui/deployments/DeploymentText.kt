package com.example.smartcard.ui.deployments

import android.content.Context
import com.example.smartcard.R
import com.example.smartcard.domain.model.*
import com.example.smartcard.ui.quota.QuotaText
import com.example.smartcard.ui.releases.ReleaseRow
import com.example.smartcard.ui.releases.ReleaseText

/** One list row. [body] only feeds search, so ids stay searchable without being shown. */
data class DeploymentEvent(val key: String, val kind: String, val status: String, val device: String, val at: Long,
    val route: String, val id: String, val title: String, val body: String, val meta: String = "", val detail: String = "",
    val current: Boolean = false)
object DeploymentText {
    fun time(epoch: Long?) = epoch?.takeIf { it > 0 }?.let(QuotaText::time) ?: "—"
    fun status(c: Context, value: String) = when (value) {
        "PREPARED" -> c.getString(R.string.flow_job_prepared)
        "STARTED" -> c.getString(R.string.flow_job_started)
        "SUCCEEDED" -> c.getString(R.string.deployment_done)
        "FAILED" -> c.getString(R.string.flow_job_failed)
        "UNKNOWN" -> c.getString(R.string.deployment_unknown)
        "CANCELLED" -> c.getString(R.string.flow_job_cancelled)
        "ISSUED" -> c.getString(R.string.deploy_live_event_approval)
        "REVOKED" -> c.getString(R.string.deploy_live_event_revocation)
        "CONSUMED" -> c.getString(R.string.approval_status_consumed)
        "EXPIRED" -> c.getString(R.string.approval_status_expired)
        "INVALIDATED" -> c.getString(R.string.approval_status_invalidated)
        else -> ReleaseText.status(c, value)
    }
    fun name(s: DeploymentState, id: String) = s.snapshot?.catalog?.members?.find { it.id == id }?.let { it.displayName ?: it.username } ?: if (id == s.account?.id) s.account.username else id
    fun job(s: DeploymentState, job: Deployment): String = s.snapshot?.artifact(job)?.let { "${it.packageName} · ${it.versionName} (${it.versionCode})" } ?: job.requestId
    fun kind(c: Context, value: String?) = c.getString(when (value) {
        "request" -> R.string.deploy_live_event_request; "approval" -> R.string.deploy_live_event_approval
        "revocation" -> R.string.deploy_live_event_revocation; "deployment" -> R.string.deploy_live_event_deployment
        else -> R.string.deploy_live_all_events
    })
    fun events(c: Context, s: DeploymentState, route: String): List<DeploymentEvent> {
        val snapshot = s.snapshot ?: return emptyList()
        val history = snapshot.history
        val result = mutableListOf<DeploymentEvent>()
        fun version(request: ReleaseRequest) = snapshot.catalog.artifacts.find { it.id == request.artifactId }
        fun add(key: String, kind: String, status: String, request: ReleaseRequest, time: Long, route: String, id: String, title: String, meta: String, detail: String, current: Boolean = false) {
            val apk = version(request)
            val search = listOf(title, meta, detail, id, request.releaseId, request.action, apk?.packageName.orEmpty(), status(c, status)).joinToString("\n")
            result.add(DeploymentEvent(key, kind, status, request.deviceId, time, route, id, title, search, meta, detail, current))
        }
        fun label(request: ReleaseRequest) = version(request)?.let { "${it.versionName} (${it.versionCode})" } ?: request.releaseId
        fun device(id: String) = snapshot.catalog.devices.find { it.id == id }?.name ?: id
        history.deployments.forEach { job -> snapshot.request(job)?.let { request ->
            add("job:${job.id}", "deployment", job.status, request, job.finishedAt ?: job.startedAt ?: job.preparedAt, "deployment_detail", job.id,
                label(request), listOf(device(job.deviceId), time(job.finishedAt ?: job.startedAt ?: job.preparedAt), name(s, job.preparedBy)).joinToString(" · "),
                listOfNotNull(version(request)?.packageName, if (request.action == "ROLLBACK") c.getString(R.string.deploy_live_event_rollback) else null).joinToString(" · "),
                snapshot.devices[job.deviceId]?.currentId == job.id)
        } }
        if (route == "history") {
            history.requests.forEach { add("request:${it.id}", "request", it.status, it, it.createdAt, "request_detail", it.id,
                kind(c, "request") + " · " + label(it), device(it.deviceId) + " · " + time(it.createdAt), it.reason) }
            history.approvals.forEach { approval -> history.requests.find { it.id == approval.requestId }?.let {
                add("approval:${approval.id}", "approval", approval.status, it, approval.issuedAt, "approval_group", it.id,
                    kind(c, "approval") + " · " + label(it), name(s, approval.approverId) + " · " + time(approval.issuedAt), "")
            } }
            history.revocations.forEach { event -> history.approvals.find { it.id == event.approvalId }?.let { approval -> history.requests.find { it.id == approval.requestId }?.let {
                add("revocation:${event.id}", "revocation", "REVOKED", it, event.createdAt, "approval_group", it.id,
                    kind(c, "revocation") + " · " + label(it), time(event.createdAt), event.reason)
            } } }
        }
        return result.sortedWith(compareByDescending<DeploymentEvent> { it.at }.thenBy { it.key })
    }
    fun visible(c: Context, s: DeploymentState, route: String) = events(c, s, route).filter {
        (s.device == null || s.device == it.device) && (s.kind == null || s.kind == it.kind) && (s.status == null || s.status == it.status) &&
            (s.query.isBlank() || it.body.contains(s.query, true))
    }
    fun choices(c: Context, s: DeploymentState, route: String, kind: String): List<ReleaseRow> = when (kind) {
        "target" -> s.targets.map { ReleaseRow(it.id, job(s, it), "${it.id}\n${time(it.finishedAt)}") }
        "approvers" -> s.eligibleApprovers.map { ReleaseRow(it.id, it.displayName ?: it.username, it.username) }
        "device" -> listOf(ReleaseRow("all", c.getString(R.string.deploy_live_all_devices), "")) + s.snapshot?.catalog?.devices.orEmpty().map { ReleaseRow(it.id, it.name, it.serial) }
        "kind" -> listOf("all", "request", "approval", "deployment", "revocation").map { ReleaseRow(it, kind(c, it), "") }
        else -> listOf(ReleaseRow("all", c.getString(R.string.quota_live_all), "")) + events(c, s, route).map { it.status }.distinct().sorted().map { ReleaseRow(it, status(c, it), "") }
    }
}
