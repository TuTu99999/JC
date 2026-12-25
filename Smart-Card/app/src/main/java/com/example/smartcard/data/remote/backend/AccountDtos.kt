package com.example.smartcard.data.remote.backend

import org.json.JSONArray
import org.json.JSONObject

class LoginDto(val token: String, val expiresAt: Long)
data class MembershipDto(val projectId: String, val projectName: String, val role: String)
data class AccountDto(val id: String, val username: String, val active: Boolean, val isAdmin: Boolean, val memberships: List<MembershipDto>)
data class ProjectDto(val id: String, val name: String)

internal object AccountJson {
    fun login(body: String): LoginDto = JSONObject(body).let {
        LoginDto(it.getString("token").also { token -> require(token.isNotBlank()) }, it.getLong("expires_at"))
    }
    fun me(body: String): AccountDto = JSONObject(body).let { json ->
        val rows = json.getJSONArray("memberships")
        AccountDto(json.getString("id"), json.getString("username"), json.getBoolean("active"), json.getBoolean("is_admin"),
            (0 until rows.length()).map { index -> rows.getJSONObject(index).let {
                MembershipDto(it.getString("project_id"), it.getString("project_name"), it.getString("role"))
            } })
    }
    fun projects(body: String): List<ProjectDto> = JSONArray(body).let { rows ->
        (0 until rows.length()).map { rows.getJSONObject(it).let { row -> ProjectDto(row.getString("id"), row.getString("name")) } }
    }
}
