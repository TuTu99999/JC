package com.example.smartcard.core

import android.content.Context
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.createSavedStateHandle
import androidx.lifecycle.viewmodel.CreationExtras
import com.example.smartcard.core.network.HttpTransport
import com.example.smartcard.core.session.*
import com.example.smartcard.data.local.BackendSettings
import com.example.smartcard.data.remote.backend.HttpAccountApi
import com.example.smartcard.data.remote.backend.BackendClient
import com.example.smartcard.data.remote.backend.HttpReleaseApi
import com.example.smartcard.data.local.ApkFiles
import com.example.smartcard.ui.releases.ReleaseFeatureViewModel
import com.example.smartcard.data.remote.backend.HttpApprovalApi
import com.example.smartcard.data.remote.bridge.HttpCardBridgeRepository
import com.example.smartcard.ui.approvals.ApprovalViewModel
import com.example.smartcard.data.remote.backend.HttpQuotaApi
import com.example.smartcard.core.recovery.RecoveryJournal
import com.example.smartcard.data.local.EncryptedRecoveryStore
import com.example.smartcard.data.local.ProfilePhotos
import com.example.smartcard.data.remote.backend.AccountFeatureApi
import com.example.smartcard.data.remote.backend.NetworkRecovery
import com.example.smartcard.ui.account.AccountFeatureViewModel
import com.example.smartcard.ui.quota.QuotaViewModel
import com.example.smartcard.ui.deployments.DeploymentViewModel
import com.example.smartcard.data.remote.backend.HttpDeploymentApi
import com.example.smartcard.data.remote.bridge.HttpDeploymentRunner
import com.example.smartcard.domain.model.*
import kotlinx.coroutines.flow.*
import com.example.smartcard.data.repository.*
import com.example.smartcard.domain.repository.*
import com.example.smartcard.ui.auth.LoginViewModel
import com.example.smartcard.ui.workspace.WorkspaceViewModel
import kotlinx.coroutines.*

class AppContainer(context: Context) {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val clock = EpochClock { System.currentTimeMillis() / 1000 }
    val settings = BackendSettings(context)
    private val sessions = SessionStore(scope, clock)
    private val variant = com.example.smartcard.data.VariantDataSource(context.applicationContext)
    private val api = HttpAccountApi(variant.transport)
    val auth: AuthRepository = DefaultAuthRepository(api, sessions, settings) { releaseCardBeforeLogout() }
    val projects: ProjectRepository = DefaultProjectRepository(api, sessions, scope)
    val recoveryJournal = RecoveryJournal(EncryptedRecoveryStore(context))
    private val pendingDecisions = PendingDecisions()
    val recoveryNetwork = NetworkRecovery(recoveryJournal, { sessions.lease() }, projects) { generation,challenge -> pendingDecisions.reconciledSpend(generation,challenge) }
    private val backendClient = BackendClient(variant.transport, recoveryNetwork)
    private val releaseApi = HttpReleaseApi(backendClient)
    private val access = ProjectAccess(sessions, projects)
    val inventory: InventoryRepository = DefaultInventoryRepository(releaseApi, access)
    val releases: ReleaseRepository = DefaultReleaseRepository(releaseApi, access)
    val approvalReviews = ComparisonReviews()
    val approvals: ApprovalRepository = DefaultApprovalRepository(HttpApprovalApi(backendClient), access)
    val bridge: CardBridgeRepository = HttpCardBridgeRepository(backendClient, access)
    private suspend fun releaseCardBeforeLogout() {
        val session = auth.state.value.session ?: return
        val project = projects.state.value
        val selected = project.selected ?: return
        if (project.generation == session.generation)
            bridge.disconnect(ProjectScope(session.generation, selected.id))
    }
    val quota: QuotaRepository = DefaultQuotaRepository(HttpQuotaApi(backendClient), AccountAccess(sessions), clock)
    val quotaOperations = QuotaOperations(quota)
    val deployments: DeploymentRepository = DefaultDeploymentRepository(HttpDeploymentApi(backendClient), releaseApi, approvals, access)
    val deploymentRunner: DeploymentRunner = HttpDeploymentRunner(backendClient, access)
    val connections: ConnectionRepository = DefaultConnectionRepository(settings, auth, scope, com.example.smartcard.BuildConfig.DEBUG) {
        bridge.forget(); deploymentRunner.retain(null)
    }
    val connectionFactory get() = factory { com.example.smartcard.ui.connection.ConnectionViewModel(connections, auth, projects, bridge) }
    val deploymentOperations = DeploymentOperations(deployments, deploymentRunner)
    private val accountFeatureApi = AccountFeatureApi(backendClient)
    val personal: PersonalRepository = DefaultPersonalRepository(accountFeatureApi, AccountAccess(sessions))
    val backendTools: BackendToolsRepository = DefaultBackendToolsRepository(com.example.smartcard.data.remote.backend.BackendToolsApi(backendClient), AccountAccess(sessions), projects, releaseApi, HttpApprovalApi(backendClient), quota)
    private val backendTransfers = com.example.smartcard.data.local.BackendTransfers(context.applicationContext)
    fun backendToolsFactory(tool: BackendTool?, reference: String?) = factory {
        com.example.smartcard.ui.backend.BackendToolsViewModel(tool, reference, backendTools, auth, projects, backendTransfers, apkFiles) { settings.baseUrl }
    }
    private val profilePhotos = ProfilePhotos(context.applicationContext)
    fun accountFactory(route: String, cardId: String?, receiptId: String? = null) = factory { AccountFeatureViewModel(route, cardId, personal, auth, projects, profilePhotos, bridge, receiptId) }
    suspend fun checkRecovery(path: String): AppResult<Unit> {
        val lease = sessions.lease() ?: return AppResult.Failure(AppFailure("AUTH_INVALID",401))
        return AccountAccess(sessions).execute(AccountScope(lease.generation,lease.account.id)) { current ->
            require(path.matches(Regex("/(deployments|signing-challenges|cards|profile-changes)/[^/]+")) || path.matches(Regex("/release-requests/[^/]+/approvals")))
            backendClient.call(current.serverUrl,path,token=current.token);Unit
        }
    }

    init {
        scope.launch { combine(auth.state, projects.state) { _, _ -> Unit }.collect {
            val session = auth.state.value.session; val project = projects.state.value
            val selected = project.selected
            val active = if (session != null && selected != null && project.generation == session.generation && MobileAccess.canRead(session.account, selected.id)) ProjectScope(session.generation, selected.id) else null
            approvalReviews.retain(active)
            pendingDecisions.retainGeneration(session?.generation)
            quotaOperations.retain(session?.let { AccountScope(it.generation, it.account.id) })
            deploymentOperations.retainGeneration(session?.generation)
            deploymentRunner.retain(active?.takeIf { session!!.account.hasRole(it.projectId, ProjectRole.APPROVER) })
            bridge.retain(active?.takeIf { session!!.account.hasRole(it.projectId, ProjectRole.APPROVER) })
        } }
    }
    private val apkFiles = ApkFiles(context.applicationContext)
    val passwordFactory get() = factory { com.example.smartcard.ui.auth.ChangePasswordViewModel(auth) }
    val loginFactory get() = factory { LoginViewModel(auth, settings.baseUrl, clock) }
    val workspaceFactory get() = factory { WorkspaceViewModel(auth, projects, DefaultWorkSummaryRepository(backendClient,access)) }
    fun releaseFactory(route: String, requestId: String?, filter: String = "all", artifactId: String? = null) = factory {
        ReleaseFeatureViewModel(route, requestId, auth, projects, inventory, releases, apkFiles, filter, artifactId, deployments = deployments, signSubmission = bridge::signSubmission)
    }
    fun approvalFactory(route: String, requestId: String?, revokeId: String?) = factory {
        ApprovalViewModel(route, requestId, revokeId, auth, projects, approvals, bridge, approvalReviews, pendingDecisions, clock, profilePhotos)
    }
    fun quotaFactory(route: String, cardId: String?, grantId: String?) = factory {
        QuotaViewModel(route, cardId, grantId, auth, quota, clock, projects, bridge,
            pendingClaims = { recoveryJournal.state.value.filter { it.owner == recoveryNetwork.owner() && it.bridge && it.path == "/quota/claim" }.mapNotNull { it.reference }.toSet() })
    }
    fun deploymentFactory(route: String, requestId: String?, deploymentId: String?, deviceId: String?) = factory {
        DeploymentViewModel(route, requestId, deploymentId, deviceId, auth, projects, deployments, deploymentOperations, deploymentRunner, connections)
    }
    private val investigations = com.example.smartcard.data.repository.InvestigationRepository(backendClient, access)
    private val ci = com.example.smartcard.data.repository.CiRepository(backendClient, access)
    fun githubFactory(scope: com.example.smartcard.domain.model.ProjectScope, userId: String) = factory { com.example.smartcard.ui.ci.GithubBuildsViewModel(scope, userId, ci) }
    fun investigationFactory(deploymentId: String) = factory {
        com.example.smartcard.ui.investigation.InvestigationViewModel(deploymentId, auth, projects, investigations)
    }
    init { variant.start(scope, auth, projects) }

    private inline fun <reified T : ViewModel> factory(crossinline create: () -> T) = object : ViewModelProvider.Factory {
        @Suppress("UNCHECKED_CAST") override fun <V : ViewModel> create(modelClass: Class<V>): V {
            require(modelClass.isAssignableFrom(T::class.java)); return create() as V
        }
    }
}
