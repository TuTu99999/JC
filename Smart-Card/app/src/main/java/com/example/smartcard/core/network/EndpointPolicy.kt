package com.example.smartcard.core.network

import java.net.URI

interface EndpointPreferences { var baseUrl: String }

object EndpointPolicy {
    fun normalize(value: String, allowLocalHttp: Boolean): String? = runCatching {
        val uri = URI(value.trim())
        require(uri.rawUserInfo == null && uri.rawQuery == null && uri.rawFragment == null)
        require(!uri.host.isNullOrBlank())
        require(uri.scheme == "https" || (allowLocalHttp && uri.scheme == "http" && uri.host in setOf("10.0.2.2", "127.0.0.1", "localhost")))
        uri.toASCIIString().trimEnd('/')
    }.getOrNull()
}
