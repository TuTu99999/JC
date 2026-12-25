package com.example.smartcard.domain.model

/** Legacy OPERATOR/AUDITOR values can still be decoded from old local data; neither grants mobile actions. */
enum class ProjectRole { DEVELOPER, APPROVER, OPERATOR, AUDITOR }
data class Membership(val projectId: String, val projectName: String, val role: ProjectRole)
data class Account(val id: String, val username: String, val active: Boolean, val isAdmin: Boolean, val memberships: List<Membership>) {
    fun roles(projectId: String) = memberships.filter { it.projectId == projectId }.map { it.role }.toSet()
    fun canRead(projectId: String) = active && (isAdmin || roles(projectId).isNotEmpty())
    fun hasRole(projectId: String, role: ProjectRole) = active && role in roles(projectId)
}
data class Project(val id: String, val name: String)
/** Contains no credential and can safely be observed by ViewModels. */
data class AccountSession(val generation: Long, val account: Account, val expiresAt: Long)
enum class SignOutReason { SIGNED_OUT, EXPIRED, INVALID }
data class AuthState(val session: AccountSession? = null, val reason: SignOutReason? = null)
data class ProjectState(val generation: Long = 0, val projects: List<Project> = emptyList(),
                        val selected: Project? = null, val loading: Boolean = false, val error: AppFailure? = null)
data class ProjectScope(val sessionGeneration: Long, val projectId: String)
