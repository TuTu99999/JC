package com.example.smartcard.domain.repository

import com.example.smartcard.domain.model.*
import kotlinx.coroutines.flow.StateFlow

interface ProjectRepository {
    val state: StateFlow<ProjectState>
    suspend fun refresh(): AppResult<List<Project>>
    fun select(projectId: String): AppResult<Project>
    fun clear()
}
