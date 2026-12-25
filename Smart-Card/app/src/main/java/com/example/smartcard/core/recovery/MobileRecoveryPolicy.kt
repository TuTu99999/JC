package com.example.smartcard.core.recovery

/** Old administrative evidence is retained, but recovery of those operations belongs to the web. */
object MobileRecoveryPolicy {
    fun requiresWeb(raw: String): Boolean {
        val path = raw.substringBefore('?')
        if (path.startsWith("/runners") || path.startsWith("/cards/enrollments") ||
            path in setOf("/enrollments/personalize", "/control/sync", "/users", "/projects", "/quota-grants") ||
            path.startsWith("/users/") || path.startsWith("/quota-reconciliation")) return true
        if (listOf("/revocation-sync", "/emergency-revoke", "/mark-unknown").any(path::endsWith) ||
            listOf("/members", "freeze", "policy", "/environments", "/devices").any(path::contains)) return true
        if (path.startsWith("/cards/") && path !in setOf("/cards/key-notices", "/cards/pin-notices") &&
            !path.endsWith("/pin-events") && !path.endsWith("/receipt-archives")) return true
        return path.startsWith("/quota-grants/") && !path.endsWith("/claim") && !path.endsWith("/complete")
    }
}
