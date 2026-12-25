package com.example.smartcard

import com.example.smartcard.core.network.HttpTransport
import java.io.Closeable
import java.io.File
import java.net.InetAddress
import java.net.ServerSocket
import java.net.SocketException
import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

/** Local JVM server only; no backend, Android UI or emulator. */
class BackendDownloadTest {
    @Test fun authenticatedDownloadPreservesBinaryBytesWithoutJsonOrTextConversion() = runBlocking {
        val payload = ByteArray(180_000) { (it % 256).toByte() }
        var authorization: String? = null
        LocalHttpServer { path, headers ->
            check(path == "/artifact")
            authorization = headers["authorization"]
            Reply(body = payload)
        }.use { server ->
            val file = File.createTempFile("releasepass-download-", ".apk")
            try {
                val response = HttpTransport().download(server.url, "/artifact", "session", file, 200_000)
                assertEquals(200, response.status)
                assertEquals("Bearer session", authorization)
                assertArrayEquals(payload, file.readBytes())
                assertEquals("", response.body)
            } finally { file.delete() }
        }
    }

    @Test fun redirectDoesNotForwardCredentialOrDownloadUnreviewedLocation() = runBlocking {
        var followed = false
        LocalHttpServer { path, _ ->
            if (path == "/artifact") Reply(status = 302, headers = mapOf("Location" to "/other"))
            else { followed = true; Reply(body = byteArrayOf(1)) }
        }.use { server ->
            val file = File.createTempFile("releasepass-download-", ".apk")
            try {
                val response = HttpTransport().download(server.url, "/artifact", "session", file, 1024)
                assertEquals(302, response.status)
                assertFalse(followed)
                assertEquals(0L, file.length())
            } finally { file.delete() }
        }
    }

    @Test fun knownOversizedDownloadIsRejectedBeforeWritingAndChunkedTransferCannotExceedLimit() = runBlocking {
        LocalHttpServer { path, _ ->
            Reply(body = ByteArray(2048), chunked = path == "/chunked")
        }.use { server ->
            val file = File.createTempFile("releasepass-download-", ".apk")
            try {
                for (path in listOf("/known", "/chunked")) {
                    file.writeBytes(byteArrayOf())
                    try {
                        HttpTransport().download(server.url, path, "session", file, 1024)
                        fail("Oversized transfer must fail")
                    } catch (_: IllegalStateException) { /* Expected size-limit rejection. */ }
                    assertTrue(file.length() <= 1024)
                }
            } finally { file.delete() }
        }
    }
}

private data class Reply(
    val status: Int = 200,
    val headers: Map<String, String> = emptyMap(),
    val body: ByteArray = byteArrayOf(),
    val chunked: Boolean = false
)

/** Minimal GET-only fixture using APIs available in both the JDK and Android SDK. */
private class LocalHttpServer(private val reply: (String, Map<String, String>) -> Reply) : Closeable {
    private val socket = ServerSocket(0, 8, InetAddress.getByName("127.0.0.1"))
    private val failure = AtomicReference<Throwable?>()
    val url = "http://127.0.0.1:${socket.localPort}"
    private val worker = Thread({
        try {
            while (!socket.isClosed) {
                socket.accept().use { client ->
                    client.soTimeout = 5000
                    val reader = client.getInputStream().bufferedReader(Charsets.ISO_8859_1)
                    val request = requireNotNull(reader.readLine()).split(' ')
                    check(request.size == 3 && request[0] == "GET")
                    val headers = mutableMapOf<String, String>()
                    var headerSize = 0
                    while (true) {
                        val line = requireNotNull(reader.readLine())
                        if (line.isEmpty()) break
                        headerSize += line.length
                        check(headerSize <= 65536)
                        val separator = line.indexOf(':')
                        check(separator > 0)
                        headers[line.substring(0, separator).lowercase()] = line.substring(separator + 1).trim()
                    }
                    val response = reply(request[1], headers)
                    // A size-limit test intentionally closes its connection before the body completes.
                    try {
                        val output = client.getOutputStream()
                        val head = buildString {
                            append("HTTP/1.1 ${response.status} Test\r\nConnection: close\r\n")
                            if (response.chunked) append("Transfer-Encoding: chunked\r\n")
                            else append("Content-Length: ${response.body.size}\r\n")
                            response.headers.forEach { (name, value) -> append("$name: $value\r\n") }
                            append("\r\n")
                        }
                        output.write(head.toByteArray(Charsets.ISO_8859_1))
                        if (response.chunked) {
                            var offset = 0
                            while (offset < response.body.size) {
                                val count = minOf(256, response.body.size - offset)
                                output.write("${count.toString(16)}\r\n".toByteArray(Charsets.ISO_8859_1))
                                output.write(response.body, offset, count)
                                output.write("\r\n".toByteArray(Charsets.ISO_8859_1))
                                offset += count
                            }
                            output.write("0\r\n\r\n".toByteArray(Charsets.ISO_8859_1))
                        } else output.write(response.body)
                        output.flush()
                    } catch (_: SocketException) { /* Client rejected the response early. */ }
                }
            }
        } catch (error: Exception) {
            if (!socket.isClosed) failure.set(error)
        }
    }, "download-test-server").apply { isDaemon = true; start() }

    override fun close() {
        socket.close()
        worker.join(6000)
        check(!worker.isAlive) { "Test server did not stop" }
        failure.get()?.let { throw AssertionError("Test server failed", it) }
    }
}
