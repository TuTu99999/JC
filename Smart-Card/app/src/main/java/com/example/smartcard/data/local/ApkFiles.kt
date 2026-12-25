package com.example.smartcard.data.local

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import java.io.File
import java.security.MessageDigest
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext

class StagedApk(val file: File, val name: String, val size: Long, val sha256: String)
/** Copies a SAF stream once; unknown provider sizes are bounded while reading. Never loads an APK into RAM. */
interface ApkSource { suspend fun stage(uri: Uri): StagedApk }
class ApkFiles(private val context: Context) : ApkSource {
    companion object { const val MAX_BYTES = 100L * 1024 * 1024 }
    init { File(context.cacheDir, "apk-uploads").listFiles()?.forEach { it.delete() } }
    override suspend fun stage(uri: Uri): StagedApk = withContext(Dispatchers.IO) {
        val dir = File(context.cacheDir, "apk-uploads").apply { mkdirs() }
        val file = File.createTempFile("apk-", ".apk", dir)
        try {
            val name = context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
                if (it.moveToFirst()) it.getString(0) else null
            } ?: "package.apk"
            val digest = MessageDigest.getInstance("SHA-256")
            var size = 0L
            requireNotNull(context.contentResolver.openInputStream(uri)).use { input -> file.outputStream().use { output ->
                val buffer = ByteArray(64 * 1024)
                while (true) {
                    currentCoroutineContext().ensureActive()
                    val count = input.read(buffer)
                    if (count < 0) break
                    size += count
                    if (size > MAX_BYTES) throw ApkTooLarge()
                    digest.update(buffer, 0, count); output.write(buffer, 0, count)
                }
            } }
            require(size > 0)
            StagedApk(file, name, size, digest.digest().joinToString("") { "%02x".format(it) })
        } catch (error: Throwable) { file.delete(); throw error }
    }
    class ApkTooLarge : Exception()
}
