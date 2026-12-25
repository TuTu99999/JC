package com.example.smartcard.data.local

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream

class ProfilePhotos(private val context: Context) {
    suspend fun read(uri: Uri): ByteArray = withContext(Dispatchers.IO) {
        val bounds=BitmapFactory.Options().apply { inJustDecodeBounds=true }
        context.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it,null,bounds) }
        require(bounds.outWidth in 1..20000 && bounds.outHeight in 1..20000)
        var sample=1
        while(maxOf(bounds.outWidth,bounds.outHeight)/sample>512)sample*=2
        val decoded=context.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it,null,BitmapFactory.Options().apply { inSampleSize=sample }) } ?: error("Invalid image")
        val ratio=(256f/maxOf(decoded.width,decoded.height)).coerceAtMost(1f)
        val scaled=Bitmap.createScaledBitmap(decoded,(decoded.width*ratio).toInt().coerceAtLeast(1),(decoded.height*ratio).toInt().coerceAtLeast(1),true)
        try {
            for(quality in listOf(90,80,65,45,25)) {
                val output=ByteArrayOutputStream();scaled.compress(Bitmap.CompressFormat.JPEG,quality,output)
                if(output.size()<=32000)return@withContext output.toByteArray()
            }
            error("Photo too large")
        } finally { if(scaled!==decoded)scaled.recycle();decoded.recycle() }
    }
}
