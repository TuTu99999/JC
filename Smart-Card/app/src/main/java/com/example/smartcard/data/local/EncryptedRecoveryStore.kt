package com.example.smartcard.data.local

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.AtomicFile
import com.example.smartcard.core.recovery.RecoveryStore
import java.io.File
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** Keystore-backed metadata journal, excluded from backup and never contains request bodies or credentials. */
class EncryptedRecoveryStore(context:Context):RecoveryStore {
    private val file=AtomicFile(File(context.noBackupFilesDir,"operations-v1.bin"))
    private val alias="releasepass.recovery.v1"
    private fun key():SecretKey {
        val store=KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        return (store.getKey(alias,null) as? SecretKey) ?: KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore").apply {
            init(KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT).setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        }.generateKey()
    }
    override fun read():ByteArray? {
        if(!file.baseFile.exists())return null
        val encrypted=file.readFully();require(encrypted.size in 29..262144)
        val cipher=Cipher.getInstance("AES/GCM/NoPadding");cipher.init(Cipher.DECRYPT_MODE,key(),GCMParameterSpec(128,encrypted.copyOfRange(0,12)))
        return cipher.doFinal(encrypted.copyOfRange(12,encrypted.size))
    }
    override fun write(bytes:ByteArray) {
        val cipher=Cipher.getInstance("AES/GCM/NoPadding");cipher.init(Cipher.ENCRYPT_MODE,key())
        val output=file.startWrite()
        try { output.write(cipher.iv);output.write(cipher.doFinal(bytes));file.finishWrite(output) }
        catch(error:Exception){file.failWrite(output);throw error}
    }
}
