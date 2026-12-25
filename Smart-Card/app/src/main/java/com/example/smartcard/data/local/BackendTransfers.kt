package com.example.smartcard.data.local

import android.content.Context
import android.net.Uri
import android.provider.DocumentsContract
import kotlinx.coroutines.*
import java.io.File
import java.nio.charset.CodingErrorAction

class BackendTransfers(private val context:Context) {
    private val dir=File(context.cacheDir,"backend-transfers").apply { mkdirs();listFiles()?.forEach { it.delete() } }
    fun provisioning(runnerId:String,server:String,token:CharArray):ByteArray = org.json.JSONObject()
        .put("runner_id",runnerId).put("backend_url",server).put("token",String(token)).toString(2).toByteArray(Charsets.UTF_8)
    fun temporary(suffix:String)=File.createTempFile("transfer-",suffix,dir)
    suspend fun proof(uri:Uri):String=withContext(Dispatchers.IO) {
        val bytes=context.contentResolver.openInputStream(uri)?.use { input->
            val out=java.io.ByteArrayOutputStream();val buffer=ByteArray(4096)
            while(true){currentCoroutineContext().ensureActive();val count=input.read(buffer);if(count<0)break;require(out.size()+count<=65536);out.write(buffer,0,count)};out.toByteArray()
        } ?: error("Unreadable evidence")
        Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).decode(java.nio.ByteBuffer.wrap(bytes)).toString()
    }
    suspend fun write(uri:Uri,bytes:ByteArray?,file:File?,current:()->Boolean)=withContext(Dispatchers.IO) {
        check(current())
        try {
            requireNotNull(context.contentResolver.openOutputStream(uri,"wt")).use { output->
                if(file!=null)file.inputStream().use { input->val buffer=ByteArray(65536);while(true){currentCoroutineContext().ensureActive();check(current());val n=input.read(buffer);if(n<0)break;output.write(buffer,0,n)} }
                else {check(current());output.write(requireNotNull(bytes))}
                output.flush();check(current())
            }
        }catch(error:Throwable){runCatching{DocumentsContract.deleteDocument(context.contentResolver,uri)};throw error}
    }
}
