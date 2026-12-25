package com.example.smartcard

import com.example.smartcard.domain.model.AccountScope
import com.example.smartcard.ui.backend.ProvisionSecret
import org.junit.Assert.*
import org.junit.Test

class ProvisionSecretTest {
    private val owner=AccountScope(1,"owner")
    @Test fun exportingConsumesSecretAndWipesOriginalBuffer() {
        val secret=ProvisionSecret { 1000 };val original="credential".toCharArray()
        secret.put(owner,original)
        val exported=secret.take(owner)!!
        assertEquals("credential",String(exported));assertTrue(original.all { it=='\u0000' })
        assertNull(secret.take(owner));exported.fill('\u0000')
    }
    @Test fun newSessionOrOtherAccountCannotExportOldProvisioningSecret() {
        for(other in listOf(AccountScope(2,"owner"),AccountScope(1,"other"))) {
            val secret=ProvisionSecret { 1000 };val buffer="credential".toCharArray();secret.put(owner,buffer)
            assertNull(secret.take(other));assertTrue(buffer.all { it=='\u0000' });assertNull(secret.take(owner))
        }
    }
    @Test fun expiryAndBackgroundClearWipeSecretWhileReplacementWipesOldCredential() {
        var now=1000L;val secret=ProvisionSecret { now };val buffer="old".toCharArray();secret.put(owner,buffer)
        now=121000;assertNull(secret.take(owner));assertTrue(buffer.all { it=='\u0000' })
        val replacement="next".toCharArray();secret.put(owner,replacement);secret.put(owner,"last".toCharArray());assertTrue(replacement.all { it=='\u0000' })
        secret.clear();assertNull(secret.take(owner))
    }
}
