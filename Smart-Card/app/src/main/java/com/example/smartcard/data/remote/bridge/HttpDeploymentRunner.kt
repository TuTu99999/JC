package com.example.smartcard.data.remote.bridge

import com.example.smartcard.BuildConfig
import com.example.smartcard.core.network.EndpointPolicy
import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.data.repository.ProjectAccess
import com.example.smartcard.domain.model.*
import com.example.smartcard.domain.repository.DeploymentRunner
import java.net.URI

/** Approver dispatch only. Never holds runner credentials or calls runner commit/report. */
class HttpDeploymentRunner(private val client: BackendClient, private val access: ProjectAccess) : DeploymentRunner {
    private class Configuration(val scope: ProjectScope, val url: String, val pairing: CharArray)
    @Volatile private var configuration: Configuration? = null
    override fun configure(scope: ProjectScope, url: String, pairing: String): AppResult<Unit> {
        if (access.actor(scope)?.hasRole(scope.projectId, ProjectRole.APPROVER) != true) return AppResult.Failure(AppFailure("FORBIDDEN", 403))
        val endpoint = EndpointPolicy.normalize(url, BuildConfig.DEBUG)?.takeIf { URI(it).host in setOf("127.0.0.1", "localhost", "10.0.2.2") }
            ?: return AppResult.Failure(AppFailure("SERVER_URL_INVALID"))
        if (pairing.isBlank() || pairing.length > 1024 || pairing.any { it.code !in 33..126 }) return AppResult.Failure(AppFailure("BRIDGE_PAIRING_REQUIRED"))
        configuration?.pairing?.fill('\u0000')
        configuration = Configuration(scope, endpoint, pairing.toCharArray())
        return AppResult.Success(Unit)
    }
    override suspend fun run(scope: ProjectScope, job: Deployment): AppResult<Unit> {
        if (!RoleMigrationPolicy.bridgeRunAvailable) return AppResult.Failure(AppFailure("BRIDGE_ROLE_CONTRACT_PENDING"))
        val config = configuration?.takeIf { it.scope == scope } ?: return AppResult.Failure(AppFailure("BRIDGE_PAIRING_REQUIRED"))
        return access.execute(scope, ProjectRole.APPROVER, invalidateUnauthorized = false) { lease ->
            if (job.preparedBy != lease.account.id || job.status != "PREPARED") throw ApiFailure(AppFailure("FORBIDDEN", 403))
            // A successful Bridge HTTP response is only dispatch acknowledgment. Read backend for the installation outcome.
            client.call(config.url, "/card-console/runner/${apiId(job.id)}/run", "POST", lease.token, bridgePairing = String(config.pairing), recoveryReference = "${job.id}~${job.requestId}")
            if (configuration !== config) throw ApiFailure(AppFailure("SCOPE_CHANGED"))
            Unit
        }
    }
    override fun retain(scope: ProjectScope?) { if (configuration?.scope != scope) { configuration?.pairing?.fill('\u0000'); configuration = null } }
}
