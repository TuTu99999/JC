package com.example.smartcard.domain.model

data class NativeCardProfile(val displayName: String, val employeeCode: String, val email: String, val department: String, val jobTitle: String) {
    fun valid(): Boolean {
        val fields = listOf(displayName to 128, employeeCode to 64, email to 128, department to 128, jobTitle to 128)
        return fields.all { (value, limit) -> value.toByteArray(Charsets.UTF_8).size <= limit && value.none { it.code < 32 || it.code == 127 } } &&
            fields.sumOf { it.first.toByteArray(Charsets.UTF_8).size } + 25 <= 640
    }
}
data class NativeCardReceipt(val index: Int, val challengeId: String?, val descriptorHash: String?, val counter: String, val kind: String, val action: String? = null)
data class NativeCardSnapshot(val cardId: String, val profile: NativeCardProfile, val balance: String, val sequence: String, val counter: String,
    val receiptCount: Int, val receiptCapacity: Int, val receipts: List<NativeCardReceipt>)
data class NativeQuotaGrant(val id: String, val cardId: String, val ownerId: String, val amount: String, val status: String, val expiresAt: Long)
data class NativeEnrollment(val id: String, val cardId: String, val ownerId: String, val expiresAt: Long)
data class NativeProfileChange(val id: String, val cardId: String, val summary: String, val expiresAt: Long)
data class NativeCardPhoto(val bytes: ByteArray, val mimeType: String, val hash: String)
