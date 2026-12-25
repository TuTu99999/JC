package com.example.smartcard.data

import android.content.Context
import com.example.smartcard.core.network.HttpTransport
import com.example.smartcard.domain.model.AppResult
import com.example.smartcard.domain.repository.AuthRepository
import com.example.smartcard.domain.repository.ProjectRepository
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

/** Preview changes only data; layouts, navigation, controllers and ViewModels are shared. */
internal class VariantDataSource(context: Context) {
    val transport: HttpTransport = PreviewTransport(context.assets.open("preview_catalog.json").bufferedReader().use { it.readText() })
    fun start(scope: CoroutineScope, auth: AuthRepository, projects: ProjectRepository) {
        scope.launch {
            if (auth.login(PreviewAccess.SERVER, "preview", "") is AppResult.Success) {
                if (projects.refresh() is AppResult.Success) projects.select("preview-project")
            }
        }
    }
}
