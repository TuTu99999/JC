package com.example.smartcard

import androidx.lifecycle.ViewModelProvider
import androidx.navigation.fragment.NavHostFragment
import com.example.smartcard.domain.repository.ConnectionConfiguration
import com.example.smartcard.ui.auth.LoginViewModel

/** Fixture endpoints are configured outside the cleaned business forms. */
internal fun configureFixtureBackend(activity: MainActivity, server: String) {
    val container = (activity.application as ReleasePassApplication).container
    container.settings.baseUrl = server
    val fragment = (activity.supportFragmentManager.findFragmentById(R.id.fragment_container) as NavHostFragment).childFragmentManager.primaryNavigationFragment!!
    ViewModelProvider(fragment, container.loginFactory)[LoginViewModel::class.java].server(server)
}
internal fun configureFixtureBridge(activity: MainActivity, server: String, pairing: String = "fixture-pairing") {
    val container = (activity.application as ReleasePassApplication).container
    val generation = container.auth.state.value.session!!.generation
    check(container.connections.save(ConnectionConfiguration(container.settings.baseUrl, server, "Test Reader"), pairing, generation) is com.example.smartcard.domain.model.AppResult.Success)
}
