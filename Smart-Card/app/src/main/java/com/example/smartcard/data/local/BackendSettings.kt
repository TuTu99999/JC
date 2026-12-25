package com.example.smartcard.data.local

import android.content.Context
import com.example.smartcard.BuildConfig
import com.example.smartcard.core.network.EndpointPolicy

/** Only an endpoint preference is persisted; never credentials, tokens or account caches. */
class BackendSettings(context: Context) : com.example.smartcard.core.network.EndpointPreferences, com.example.smartcard.domain.repository.ConnectionPreferences {
    private val preferences = context.getSharedPreferences("backend_settings", Context.MODE_PRIVATE)
    override var baseUrl: String
        get() = EndpointPolicy.normalize(preferences.getString("base_url", null).orEmpty(), BuildConfig.DEBUG) ?: BuildConfig.BACKEND_BASE_URL
        set(value) { preferences.edit().putString("base_url", value).apply() }
    override var configuration: com.example.smartcard.domain.repository.ConnectionConfiguration
        get() = com.example.smartcard.domain.repository.ConnectionConfiguration(baseUrl,
            preferences.getString("bridge_url", null) ?: BuildConfig.BRIDGE_BASE_URL, preferences.getString("reader", "").orEmpty())
        set(value) {
            check(preferences.edit().putString("base_url", value.backendUrl).putString("bridge_url", value.bridgeUrl).putString("reader", value.reader).commit())
        }
}
