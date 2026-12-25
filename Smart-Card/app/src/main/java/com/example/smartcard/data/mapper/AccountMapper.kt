package com.example.smartcard.data.mapper

import com.example.smartcard.data.remote.backend.*
import com.example.smartcard.domain.model.*

fun AccountDto.toDomain() = Account(id, username, active, isAdmin, memberships.mapNotNull { item ->
    // Unknown roles grant no permission. The API can evolve without becoming an authorization shortcut.
    ProjectRole.entries.find { it.name == item.role }?.let { Membership(item.projectId, item.projectName, it) }
})
fun ProjectDto.toDomain() = Project(id, name)
