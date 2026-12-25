package com.example.smartcard.data

internal enum class PreviewOperation { LOGIN, LOGOUT, HEALTH, READ, DENIED, UNAUTHENTICATED }

/** Flavor-only boundary: Preview permits in-memory reads and its own local session. */
internal object PreviewAccess {
    const val SERVER = "https://preview.releasepass.invalid"
    const val TOKEN = "preview-session"
    fun operation(server: String, path: String, method: String, token: String?): PreviewOperation = when {
        server != SERVER -> PreviewOperation.DENIED
        method == "POST" && path == "/auth/login" -> PreviewOperation.LOGIN
        method == "POST" && path == "/auth/logout" -> PreviewOperation.LOGOUT
        method != "GET" -> PreviewOperation.DENIED
        path == "/health" -> PreviewOperation.HEALTH
        token != TOKEN -> PreviewOperation.UNAUTHENTICATED
        else -> PreviewOperation.READ
    }
}
