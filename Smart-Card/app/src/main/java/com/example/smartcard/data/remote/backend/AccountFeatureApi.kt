package com.example.smartcard.data.remote.backend

import com.example.smartcard.domain.model.*
import org.json.JSONArray
import org.json.JSONObject

private fun JSONObject.text(key: String) = if (isNull(key)) null else getString(key)
private fun JSONObject.epochOrNull(key: String) = if (isNull(key)) null else getLong(key)
private fun <T> list(body: String, mapper: (JSONObject) -> T) = JSONArray(body).let { rows -> (0 until rows.length()).map { mapper(rows.getJSONObject(it)) } }
fun profileModel(j: JSONObject) = PersonalProfile(j.getString("display_name"), j.getString("employee_code"), j.text("email"), j.text("department"), j.text("job_title"),
    j.text("card_id"), j.text("card_status"), j.getInt("profile_version"), j.epochOrNull("synced_at"), j.text("photo_sha256"), j.text("photo_content_type"))
fun managedCard(j: JSONObject) = ManagedCard(j.getString("id"), j.getString("owner_id"), j.getString("status"), j.getInt("version"), j.getInt("key_version"), j.getString("fingerprint"),
    j.getInt("key_validity_days"), j.getInt("pin_validity_days"), j.getString("key_status"), j.getString("pin_status"), j.getLong("key_expires_at"), j.getLong("pin_expires_at"),
    j.getLong("pin_changed_at"), j.getString("last_sign_counter").also { require(QuotaAmounts.valid(it)) }, j.text("revoked_reason"), j.epochOrNull("revoked_at"), j.epochOrNull("revocation_synced_to_card_at"))
class AccountFeatureApi(private val client: BackendClient) {
    suspend fun get(server: String, token: String, path: String) = client.call(server, path, token = token)
    suspend fun profile(server: String, token: String) = profileModel(JSONObject(get(server, token, "/me/profile")))
    suspend fun ownCards(server: String, token: String) = OwnCardsApi(client).current(server, token)
    suspend fun cards(server: String, token: String) = list(get(server, token, "/cards"), ::managedCard)
    suspend fun receipts(server: String, token: String, card: String?, offset: Int): ReceiptPage {
        val path = if (card == null) "/me/receipt-archives" else "/cards/${apiId(card)}/receipt-archives"
        val j = JSONObject(get(server, token, "$path?offset=$offset&limit=30"));val rows = j.getJSONArray("items")
        return ReceiptPage((0 until rows.length()).map { rows.getJSONObject(it).let { r -> ArchivedReceipt(r.getString("id"),r.getString("card_id"),r.getInt("key_version"),
            r.getString("descriptor_hash"),r.getString("sign_counter").also { require(QuotaAmounts.valid(it)) },r.getString("signature_hex"),r.getLong("archived_at")) } },j.getInt("offset"),j.getInt("limit"),j.getInt("total"))
    }
    suspend fun saveProfile(server: String, token: String, d: ProfileDraft, key: String) = profileModel(JSONObject(client.call(server,"/me/profile","PUT",token,
        JSONObject().put("display_name",d.name.trim()).put("email",d.email.trim().takeIf { it.isNotEmpty() } ?: JSONObject.NULL)
            .put("department",d.department.trim().takeIf { it.isNotEmpty() } ?: JSONObject.NULL).put("job_title",d.title.trim().takeIf { it.isNotEmpty() } ?: JSONObject.NULL)
            .put("expected_version",d.version).toString(),key)))
    suspend fun photo(server: String, token: String) = client.bytes(server,"/me/profile/photo",token=token)
    suspend fun uploadPhoto(server: String, token: String, bytes: ByteArray, mime: String, version: Int, key: String) = profileModel(JSONObject(
        client.bytes(server,"/me/profile/photo?expected_version=$version","PUT",token,bytes,mime,key).toString(Charsets.UTF_8)))
    suspend fun users(server: String, token: String) = list(get(server,token,"/users")) { ManagedUser(it.getString("id"),it.getString("username"),it.getBoolean("active"),it.getBoolean("is_admin")) }
    suspend fun members(server: String, token: String, project: String) = list(get(server,token,"/projects/${apiId(project)}/members")) { r ->
        val roles = r.getJSONArray("roles");ProjectMember(r.getString("id"),r.getString("username"),r.text("display_name"),(0 until roles.length()).map { ProjectRole.valueOf(roles.getString(it)) }.toSet()) }
    suspend fun environments(server: String, token: String, project: String) = list(get(server,token,"/projects/${apiId(project)}/environments")) { ReleaseEnvironment(it.getString("id"),it.getString("project_id"),it.getString("name")) }
    suspend fun devices(server: String, token: String, env: String) = list(get(server,token,"/environments/${apiId(env)}/devices")) { ReleaseDevice(it.getString("id"),it.getString("environment_id"),it.getString("name"),it.getString("serial"),it.text("runner_id")) }
    suspend fun runners(server: String, token: String) = list(get(server,token,"/runners")) { RunnerSummary(it.getString("id"),it.getString("name"),it.getBoolean("active"),it.getInt("version")) }
    suspend fun apkPolicy(server: String, token: String, project: String) = try { JSONObject(get(server,token,"/projects/${apiId(project)}/apk-policy")).let { ApkPolicy(it.getString("package_name"),it.getString("certificate_sha256"),it.getInt("version")) } } catch(e: ApiFailure) { if(e.failure.status==404)null else throw e }
    suspend fun approvalPolicy(server: String, token: String, project: String): ApprovalPolicy = JSONObject(get(server,token,"/projects/${apiId(project)}/approval-policy")).let { j ->
        require(j.getString("project_id")==project);val rows=j.getJSONArray("environments");ApprovalPolicy(j.getInt("policy_version"),(0 until rows.length()).associate { rows.getJSONObject(it).let { r -> r.getString("environment_id") to r.getInt("required_approvals").also { require(it in 1..2) } } }) }
    suspend fun control(server: String, token: String, project: String) = JSONObject(get(server,token,"/projects/${apiId(project)}/release-control")).let { require(it.getString("project_id")==project);ReleaseControl(it.getBoolean("frozen"),it.getInt("version"),it.text("reason"),it.text("changed_by_username") ?: it.text("changed_by"),it.epochOrNull("changed_at")) }
    suspend fun audit(server: String, token: String) = list(get(server,token,"/audit-events?limit=500")) { AuditEntry(it.getString("id"),it.getString("actor"),it.getString("action"),it.getString("entity_type"),it.getString("entity_id"),it.text("project_id"),it.getString("correlation_id"),it.getLong("created_at")) }
    suspend fun command(server: String, token: String, project: String?, c: AdminCommand, key: String) {
        val body=JSONObject();val p=project?.let(::apiId);val id=c.resource?.let(::apiId);val f=c.fields
        var method="POST"
        val path=when(c.action) {
            AdminAction.CREATE_USER -> { body.put("username",f.getValue("username").trim()).put("password",f.getValue("password"));"/users" }
            AdminAction.CREATE_PROJECT -> { body.put("name",f.getValue("name").trim());"/projects" }
            AdminAction.USER_STATE -> { body.put("active",f.getValue("active").toBooleanStrict());"/users/$id/state" }
            AdminAction.ADD_ROLE -> { body.put("user_id",c.resource).put("role",f.getValue("role"));"/projects/$p/members" }
            AdminAction.REMOVE_ROLE -> { method="DELETE";"/projects/$p/members/$id/${apiId(f.getValue("role"))}" }
            AdminAction.REVOKE_CARD -> { body.put("reason",f.getValue("reason").trim());"/cards/$id/revoke" }
            AdminAction.KEY_POLICY -> { body.put("key_validity_days",f.getValue("days").toInt());"/cards/$id/rotation-policy" }
            AdminAction.PIN_POLICY -> { body.put("pin_validity_days",f.getValue("days").toInt());"/cards/$id/pin-policy" }
            AdminAction.APK_POLICY -> { method="PUT";body.put("package_name",f.getValue("package_name").trim()).put("certificate_sha256",f.getValue("certificate_sha256").lowercase()).put("expected_version",c.version ?: JSONObject.NULL);"/projects/$p/apk-policy" }
            AdminAction.APPROVAL_POLICY -> { method="PUT";body.put("expected_version",c.version).put("environments",JSONArray(f.map { (id,count) -> JSONObject().put("environment_id",id).put("required_approvals",count.toInt()) }));"/projects/$p/approval-policy" }
            AdminAction.FREEZE,AdminAction.UNFREEZE -> { body.put("expected_version",c.version).put("reason",f.getValue("reason").trim());"/projects/$p/${if(c.action==AdminAction.FREEZE)"freeze" else "unfreeze"}" }
            AdminAction.CREATE_ENVIRONMENT -> { body.put("name",f.getValue("name").trim());"/projects/$p/environments" }
            AdminAction.CREATE_DEVICE -> { body.put("name",f.getValue("name").trim()).put("serial",f.getValue("serial").trim());"/environments/$id/devices" }
            AdminAction.BIND_RUNNER -> { body.put("runner_id",f.getValue("runner_id"));"/devices/$id/runner" }
        }
        val response=client.call(server,path,method,token,if(method=="DELETE")null else body.toString(),if(c.action.idempotent)key else null)
        if (response.isNotBlank()) JSONObject(response) // Never retain user passwords, runner credentials or raw response payloads in UI state.
    }
}
