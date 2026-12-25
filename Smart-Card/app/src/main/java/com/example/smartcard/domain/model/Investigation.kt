package com.example.smartcard.domain.model

/** One AI investigation of a single deployment, as the backend reports it (read-only for the app). */
data class InvestigationContext(val deploymentId: String, val packageName: String, val versionName: String, val versionCode: String,
    val deviceName: String, val deploymentStatus: String, val baselineVersion: String?)
data class InvestigationFinding(val text: String)
data class InvestigationReport(val summary: String, val facts: List<InvestigationFinding>, val hypotheses: List<InvestigationFinding>,
    val missing: List<String>, val recommendations: List<String>)
data class InvestigationAgent(val role: String, val status: String)
data class InvestigationCase(val id: String, val status: String, val version: Int, val createdAt: Long, val updatedAt: Long, val errorCode: String?,
    val description: String, val contextChanged: Boolean, val report: InvestigationReport?, val agents: List<InvestigationAgent>, val canCancel: Boolean) {
    val active get() = status in setOf("QUEUED", "COLLECTING", "ANALYZING", "REVIEWING")
}
data class InvestigationPage(val items: List<InvestigationCase>, val total: Int, val canCreate: Boolean, val providerReady: Boolean, val context: InvestigationContext)
