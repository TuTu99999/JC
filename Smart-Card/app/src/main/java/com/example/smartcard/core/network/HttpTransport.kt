package com.example.smartcard.core.network

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID
import java.io.File

/** No response/body logging, shared cookies, caches or automatic redirects. */
open class HttpTransport {
    open suspend fun download(server:String,path:String,token:String,file:File,maxBytes:Long):Response=withContext(Dispatchers.IO) {
        val connection=URL(server+path).openConnection() as HttpURLConnection
        try {
            connection.instanceFollowRedirects=false;connection.useCaches=false
            connection.connectTimeout=10_000;connection.readTimeout=60_000
            connection.setRequestProperty("Authorization","Bearer $token")
            connection.setRequestProperty("X-Correlation-ID",UUID.randomUUID().toString())
            val status=connection.responseCode
            if(status !in 200..299) {
                val bytes=connection.errorStream?.use { input->
                    val output=java.io.ByteArrayOutputStream();val buffer=ByteArray(4096)
                    while(true){ensureActive();val count=input.read(buffer);if(count<0)break;check(output.size()+count<=1_048_576);output.write(buffer,0,count)}
                    output.toByteArray()
                } ?: byteArrayOf()
                Response(status,bytes.toString(Charsets.UTF_8),connection.getHeaderField("X-Correlation-ID"),null,bytes)
            } else {
                val length=connection.contentLengthLong
                check(length<=maxBytes)
                var size=0L
                connection.inputStream.use { input->file.outputStream().use { output->
                    val buffer=ByteArray(64*1024)
                    while(true){ensureActive();val count=input.read(buffer);if(count<0)break;size+=count;check(size<=maxBytes);output.write(buffer,0,count)}
                } }
                check(size>0&&(length<0||length==size))
                Response(status,"",connection.getHeaderField("X-Correlation-ID"),null)
            }
        } finally { connection.disconnect() }
    }
    class Response(val status: Int, val body: String, val correlationId: String?, val retryAfter: Int?, val bytes: ByteArray = body.toByteArray())
    open suspend fun request(server: String, path: String, method: String, token: String? = null, body: String? = null,
                        idempotencyKey: String? = null, upload: File? = null, bridgePairing: String? = null,
                        binary: ByteArray? = null, contentType: String = "application/octet-stream"): Response =
        withContext(Dispatchers.IO) {
            val correlation = UUID.randomUUID().toString()
            val connection = URL(server + path).openConnection() as HttpURLConnection
            try {
                connection.connectTimeout = 10_000; connection.readTimeout = if (bridgePairing != null) 120_000 else 10_000
                connection.instanceFollowRedirects = false; connection.useCaches = false
                connection.requestMethod = method
                connection.setRequestProperty("Accept", "application/json")
                connection.setRequestProperty("X-Correlation-ID", correlation)
                if (token != null) connection.setRequestProperty("Authorization", "Bearer $token")
                if (idempotencyKey != null) connection.setRequestProperty("Idempotency-Key", idempotencyKey)
                if (bridgePairing != null) connection.setRequestProperty("X-Bridge-Token", bridgePairing)
                if (binary != null) {
                    connection.doOutput = true
                    connection.setRequestProperty("Content-Type", contentType)
                    connection.setFixedLengthStreamingMode(binary.size)
                    connection.outputStream.use { it.write(binary) }
                } else if (upload != null) {
                    connection.doOutput = true
                    connection.readTimeout = 60_000
                    connection.setRequestProperty("Content-Type", "application/octet-stream")
                    connection.setFixedLengthStreamingMode(upload.length())
                    val progress = currentCoroutineContext()[UploadProgressContext]
                    var sent = 0L
                    progress?.report?.invoke(0L,upload.length())
                    upload.inputStream().use { input -> connection.outputStream.use { output ->
                        val buffer = ByteArray(64 * 1024)
                        while (true) {
                            ensureActive()
                            val count = input.read(buffer)
                            if (count < 0) break
                            output.write(buffer, 0, count)
                            sent += count
                            progress?.report?.invoke(sent,upload.length())
                        }
                    } }
                } else if (body != null) {
                    connection.doOutput = true
                    connection.setRequestProperty("Content-Type", "application/json; charset=utf-8")
                    val bytes = body.toByteArray(Charsets.UTF_8)
                    connection.setFixedLengthStreamingMode(bytes.size)
                    connection.outputStream.use { it.write(bytes) }
                }
                val status = connection.responseCode
                val stream = if (status in 200..299) connection.inputStream else connection.errorStream
                val bytes = stream?.use { input ->
                    val output = java.io.ByteArrayOutputStream()
                    val buffer = ByteArray(4096)
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        check(output.size() + count <= 1_048_576) { "Response exceeds limit" }
                        output.write(buffer, 0, count)
                    }
                    output.toByteArray()
                } ?: byteArrayOf()
                ensureActive()
                Response(status, bytes.toString(Charsets.UTF_8), connection.getHeaderField("X-Correlation-ID") ?: correlation,
                    connection.getHeaderField("Retry-After")?.toIntOrNull()?.coerceIn(0, 86_400), bytes)
            } finally { connection.disconnect() }
        }
}
