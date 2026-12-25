package com.example.smartcard.domain.model

/** Project roles supported by the backend and the native Oracle runner bridge. */
object RoleMigrationPolicy {
    val assignableRoles = setOf(ProjectRole.DEVELOPER, ProjectRole.APPROVER)
    const val bridgeRunAvailable = true
    fun canDeploy(account: Account, projectId: String) = account.hasRole(projectId, ProjectRole.APPROVER)
    fun deploymentPending(account: Account, projectId: String) = canDeploy(account, projectId) && !bridgeRunAvailable
    fun legacyRoles(account: Account, projectId: String) = account.roles(projectId) - assignableRoles
}
