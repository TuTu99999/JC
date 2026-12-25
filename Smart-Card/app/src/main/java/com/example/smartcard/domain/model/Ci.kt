package com.example.smartcard.domain.model

/** A project's GitHub Actions link as one Developer sees it. The token is write-only: the backend never returns it. */
data class CiBuild(val runNumber: Int, val runUrl: String, val imported: Boolean, val reason: String?, val developerId: String?,
    val commitSha: String, val branch: String?, val actor: String, val commitMessage: String?, val builtAt: Long)
data class CiLink(val repository: String?, val artifactName: String?, val lastSyncAt: Long?, val lastError: String?, val myLogin: String?, val builds: List<CiBuild>)
