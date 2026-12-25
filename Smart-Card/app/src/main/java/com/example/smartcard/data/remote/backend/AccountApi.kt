package com.example.smartcard.data.remote.backend

import com.example.smartcard.core.network.HttpTransport
import com.example.smartcard.domain.model.AppFailure
import org.json.JSONObject

class ApiFailure(val failure: AppFailure) : Exception(failure.code)

interface AccountApi {
    suspend fun login(server: String, username: String, password: String): LoginDto
    suspend fun me(server: String, token: String): AccountDto
    suspend fun projects(server: String, token: String): List<ProjectDto>
    suspend fun changePassword(server: String, token: String, current: String, replacement: String, key: String) { throw ApiFailure(AppFailure("FEATURE_UNSUPPORTED")) }
    suspend fun logout(server: String, token: String)
}

class HttpAccountApi(private val transport: HttpTransport) : AccountApi {
    override suspend fun login(server: String, username: String, password: String) =
        AccountJson.login(call(server, "/auth/login", "POST", body = JSONObject().put("username", username).put("password", password).toString()))
    override suspend fun me(server: String, token: String) = AccountJson.me(call(server, "/me", "GET", token))
    override suspend fun projects(server: String, token: String) = AccountJson.projects(call(server, "/projects", "GET", token))
    override suspend fun changePassword(server: String, token: String, current: String, replacement: String, key: String) {
        client.call(server, "/auth/change-password", "POST", token, JSONObject().put("current_password",current).put("new_password",replacement).toString(), key)
    }
    override suspend fun logout(server: String, token: String) { call(server, "/auth/logout", "POST", token) }

    private val client = BackendClient(transport)
    private suspend fun call(server: String, path: String, method: String, token: String? = null, body: String? = null) =
        client.call(server, path, method, token, body)
}
