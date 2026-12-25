package com.example.smartcard.data.remote.backend

import com.example.smartcard.core.network.HttpTransport
import com.example.smartcard.domain.model.AppFailure
import java.io.File
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject

/** Shared error contract for JSON calls and streaming APK uploads. */
class BackendClient(private val transport: HttpTransport, private val recovery: NetworkRecovery? = null) {
    suspend fun confirmBridge(path: String, token: String) = withContext(Dispatchers.IO) { recovery?.confirmedBridge(path, token); Unit }
    suspend fun reconciledNativeSpend(token: String, challengeId: String, descriptorHash: String) = withContext(Dispatchers.IO) { recovery?.reconciledNativeSpend(token, challengeId, descriptorHash); Unit }
    suspend fun download(server:String,path:String,token:String,file:File,maxBytes:Long) {
        try { checked(transport.download(server,path,token,file,maxBytes)) }
        catch(cancelled:CancellationException){file.delete();throw cancelled}
        catch(error:Exception){file.delete();if(error is ApiFailure)throw error;throw ApiFailure(AppFailure(if(error is IOException)"NETWORK_ERROR" else "INVALID_RESPONSE"))}
    }
    suspend fun bytes(server: String, path: String, method: String = "GET", token: String? = null, binary: ByteArray? = null,
        contentType: String = "application/octet-stream", key: String? = null): ByteArray {
        val record = withContext(Dispatchers.IO) { recovery?.begin(server,path,method,token,null,key,binary?.let { java.security.MessageDigest.getInstance("SHA-256").digest(it).joinToString("") { b -> "%02x".format(b) } },false) }
        val response = try { transport.request(server,path,method,token,idempotencyKey=key,binary=binary,contentType=contentType) }
        catch(cancelled: CancellationException) { throw cancelled }
        catch(_: IOException) { throw ApiFailure(AppFailure("NETWORK_ERROR")) }
        if(response.status !in 200..299 || response.body.isBlank()&&method=="DELETE" || runCatching { org.json.JSONTokener(response.body).nextValue() }.getOrNull().let { it is JSONObject || it is org.json.JSONArray })
            withContext(Dispatchers.IO) { recovery?.response(record,response.status,error(response.body, false)?.optString("code")) }
        checked(response)
        return response.bytes
    }
    suspend fun call(server: String, path: String, method: String = "GET", token: String? = null,
                     body: String? = null, key: String? = null, file: File? = null, bridgePairing: String? = null, recoveryReference: String? = null): String {
        val record = withContext(Dispatchers.IO) { recovery?.begin(server,path,method,token,body,key,file?.let { "${it.length()}:${it.lastModified()}" },bridgePairing!=null,recoveryReference) }
        val response = try { transport.request(server, path, method, token, body, key, file, bridgePairing) }
        catch (cancelled: CancellationException) { throw cancelled }
        catch (_: IOException) { throw ApiFailure(AppFailure("NETWORK_ERROR")) }
        if(response.status !in 200..299 || response.body.isBlank()&&method=="DELETE" || runCatching { org.json.JSONTokener(response.body).nextValue() }.getOrNull().let { it is JSONObject || it is org.json.JSONArray })
            withContext(Dispatchers.IO) { recovery?.response(record,response.status,error(response.body, bridgePairing != null)?.optString("code")) }
        checked(response, bridgePairing != null)
        if((method=="GET"||method=="POST"&&path.matches(Regex("/signing-challenges/[^/]+/quota-reconcile|/quota-grants/[^/]+/complete|/cards/[^/]+/pin-events")))&&bridgePairing==null)withContext(Dispatchers.IO) { recovery?.observe(server,path,token,response.body) }
        return response.body
    }
    private fun error(body: String, bridge: Boolean): JSONObject? = runCatching {
        val json = JSONObject(body)
        if (bridge) json.optJSONObject("detail") else json.optJSONObject("error")
    }.getOrNull()
    private fun checked(response: HttpTransport.Response, bridge: Boolean = false) {
        if (response.status !in 200..299) {
            val error = error(response.body, bridge)
            val fields = error?.optJSONArray("field_errors")
            throw ApiFailure(AppFailure(error?.optString("code")?.takeIf { it.isNotBlank() } ?: "HTTP_ERROR", response.status,
                if (fields == null) emptyMap() else (0 until fields.length()).mapNotNull { index ->
                    fields.optJSONObject(index)?.let { it.optString("field") to it.optString("message") }
                }.toMap(), response.correlationId, response.retryAfter,
                (error?.opt("retries") as? Int)?.takeIf { bridge && it in 0..15 }))
        }
    }
}
