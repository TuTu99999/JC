package com.example.smartcard.data.remote.backend

import com.example.smartcard.domain.model.*
import org.json.JSONArray
import org.json.JSONObject

/** Owner discovery never calls the administrator registry GET /cards. */
class OwnCardsApi(private val client: BackendClient) {
    suspend fun current(server: String, token: String): List<ManagedCard> {
        val profile = JSONObject(client.call(server, "/me/profile", token = token))
        val id = profile.optString("card_id").takeIf { !profile.isNull("card_id") && it.isNotBlank() } ?: return emptyList()
        return listOf(card(server, token, id))
    }
    suspend fun card(server: String, token: String, id: String): ManagedCard =
        managedCard(JSONObject(client.call(server, "/cards/${apiId(id)}", token = token))).also { require(it.id == id) }
    suspend fun quotaCards(server: String, token: String): List<ManagedCard> {
        val current = current(server, token)
        val grants = JSONArray(client.call(server, "/me/quota-grants", token = token))
        val ids = (0 until grants.length()).map { grants.getJSONObject(it).getString("card_id") }.distinct()
        return current + ids.filter { id -> current.none { it.id == id } }.map { card(server, token, it) }
    }
}
fun ManagedCard.registered() = RegisteredCard(id, ownerId, status, keyVersion, fingerprint, keyStatus, pinStatus, counter)
