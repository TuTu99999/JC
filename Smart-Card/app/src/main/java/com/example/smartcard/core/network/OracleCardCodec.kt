package com.example.smartcard.core.network

import java.math.BigInteger
import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction
import java.security.MessageDigest
import java.util.UUID

/** Public V3 evidence only. No APDU, private key or PIN processing. */
object OracleCardCodec {
    data class Decision(val hex: String, val hash: String, val fields: Map<String, String>) {
        val expiresAt get() = fields.getValue("expires_at").toLong()
    }
    private val base = listOf(
        Triple("domain", "text", 23), Triple("schema_version", "int", 1), Triple("action", "int", 1),
        Triple("challenge_id", "uuid", 16), Triple("approval_id", "uuid", 16), Triple("nonce", "hex", 32),
        Triple("request_id", "uuid", 16), Triple("release_id", "uuid", 16), Triple("revision", "int", 4),
        Triple("project_id", "uuid", 16), Triple("artifact_id", "uuid", 16), Triple("package_name", "text", 255),
        Triple("version_name", "text", 64), Triple("version_code", "int", 8), Triple("apk_sha256", "hex", 32),
        Triple("apk_size", "int", 8), Triple("apk_certificate_sha256", "hex", 32), Triple("environment_id", "uuid", 16),
        Triple("target_device_id", "uuid", 16), Triple("requester_id", "uuid", 16), Triple("approver_id", "uuid", 16),
        Triple("card_id", "uuid", 16), Triple("key_version", "int", 2), Triple("issued_at", "int", 8), Triple("expires_at", "int", 8))
    fun bytes(hex: String, max: Int): ByteArray {
        require(hex.length in 2..max * 2 && hex.length % 2 == 0 && hex.all { it in "0123456789abcdefABCDEF" })
        return ByteArray(hex.length / 2) { hex.substring(it * 2, it * 2 + 2).toInt(16).toByte() }
    }
    fun hash(bytes: ByteArray) = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
    fun decision(hex: String): Decision {
        val raw = bytes(hex, 900)
        val values = mutableListOf<ByteArray>()
        var offset = 0
        while (offset < raw.size) {
            require(offset + 4 <= raw.size)
            fun u16(at: Int) = ((raw[at].toInt() and 255) shl 8) or (raw[at + 1].toInt() and 255)
            val tag = u16(offset); val size = u16(offset + 2); offset += 4
            require(tag == values.size + 1 && offset + size <= raw.size)
            values += raw.copyOfRange(offset, offset + size); offset += size
        }
        val action = values.getOrNull(2)?.singleOrNull()?.toInt()
        val extra = when (action) {
            1 -> emptyList()
            2 -> listOf(Triple("from_deployment_id", "uuid", 16), Triple("reason_hash", "hex", 32))
            3 -> listOf(Triple("approval_to_revoke_id", "uuid", 16), Triple("original_descriptor_hash", "hex", 32), Triple("reason_hash", "hex", 32))
            else -> error("Unsupported decision action")
        }
        val schema = base + extra + listOf(Triple("approval_group_id", "uuid", 16), Triple("policy_hash", "hex", 32),
            Triple("comparison_hash", "hex", 32), Triple("required_approvals", "int", 1))
        require(values.size == schema.size)
        val fields = schema.zip(values).associate { (field, value) ->
            val (name, kind, size) = field
            require(if (kind == "text") value.size in 1..size else value.size == size)
            val decoded = when (kind) {
                "uuid" -> ByteBuffer.wrap(value).let { UUID(it.long, it.long).toString() }
                "hex" -> value.joinToString("") { "%02x".format(it) }
                "int" -> BigInteger(1, value).also { require(it.signum() > 0) }.toString()
                else -> Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT)
                    .decode(ByteBuffer.wrap(value)).toString().also { require(it.none { c -> c.code < 32 || c.code == 127 }) }
            }
            name to decoded
        }
        require(fields["domain"] == "ReleasePass/Decision/v2" && fields["schema_version"] == "2")
        require(fields["required_approvals"] in setOf("1", "2"))
        require(fields["requester_id"] != fields["approver_id"])
        require(fields.getValue("expires_at").toLong() > fields.getValue("issued_at").toLong())
        require(fields.getValue("package_name").matches(Regex("[A-Za-z_][A-Za-z0-9_]*(?:\\.[A-Za-z_][A-Za-z0-9_]*)+")))
        require(listOf("approval_group_id", "policy_hash", "comparison_hash").all { fields.getValue(it).any { c -> c != '0' && c != '-' } })
        return Decision(hex.lowercase(), hash(raw), fields)
    }
    data class Receipt(val decision: Decision, val counter: String, val signature: String)
    fun decisionReceipt(hex: String): Receipt {
        val raw = bytes(hex, 1104)
        require(raw.size > 28 && raw[0].toInt() == 3)
        val size = ((raw[1].toInt() and 255) shl 8) or (raw[2].toInt() and 255)
        val end = 3 + size
        require(end + 25 < raw.size)
        val length = raw[end + 24].toInt() and 255
        require(length in 8..80 && raw.size == end + 25 + length)
        val counter = BigInteger(1, raw.copyOfRange(end, end + 8)).also { require(it.signum() > 0) }
        val before = BigInteger(1, raw.copyOfRange(end + 8, end + 16))
        val after = BigInteger(1, raw.copyOfRange(end + 16, end + 24))
        val decision = decision(raw.copyOfRange(3, end).joinToString("") { "%02x".format(it) })
        require(after == if (decision.fields["action"] == "3") before else before - BigInteger.ONE)
        return Receipt(decision, counter.toString(), raw.copyOfRange(end + 25, raw.size).joinToString("") { "%02x".format(it) })
    }
}
