package com.example.smartcard.core.network

/** Python json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False) for descriptor types. */
object CanonicalJson {
    fun encode(value: Any?): String = when (value) {
        null -> "null"
        is String -> quote(value)
        is Boolean -> value.toString()
        is Byte, is Short, is Int, is Long -> value.toString()
        is Map<*, *> -> value.keys.map { it as String }.sorted().joinToString(",", "{", "}") { quote(it) + ":" + encode(value[it]) }
        is List<*> -> value.joinToString(",", "[", "]") { encode(it) }
        else -> error("Unsupported canonical type")
    }
    private fun quote(value: String): String = buildString {
        append('"')
        value.forEach { c -> when (c) {
            '"' -> append("\\\"")
            '\\' -> append("\\\\")
            '\b' -> append("\\b")
            '\u000c' -> append("\\f")
            '\n' -> append("\\n")
            '\r' -> append("\\r")
            '\t' -> append("\\t")
            else -> if (c.code < 32) append("\\u%04x".format(c.code)) else append(c)
        } }
        append('"')
    }
}
