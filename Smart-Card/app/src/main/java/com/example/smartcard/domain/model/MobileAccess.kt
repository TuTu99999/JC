package com.example.smartcard.domain.model

/** Mobile is for project contributors. Global Admin continues to belong to the web. */
object MobileAccess {
    val roles = setOf(ProjectRole.DEVELOPER, ProjectRole.APPROVER)
    fun canUse(account: Account) = account.active && account.memberships.any { it.role in roles }
    fun canRead(account: Account, projectId: String) = account.active && account.roles(projectId).any { it in roles }
    fun roles(account: Account, projectId: String) = if (account.active) account.roles(projectId).intersect(roles) else emptySet()
}
