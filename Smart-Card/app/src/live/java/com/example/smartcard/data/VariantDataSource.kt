package com.example.smartcard.data

import android.content.Context
import com.example.smartcard.core.network.HttpTransport
import com.example.smartcard.domain.repository.AuthRepository
import com.example.smartcard.domain.repository.ProjectRepository
import kotlinx.coroutines.CoroutineScope

/** Live uses real HTTP and explicit user login. */
internal class VariantDataSource(@Suppress("UNUSED_PARAMETER") context: Context) {
    val transport = HttpTransport()
    @Suppress("UNUSED_PARAMETER")
    fun start(scope: CoroutineScope, auth: AuthRepository, projects: ProjectRepository) = Unit
}
