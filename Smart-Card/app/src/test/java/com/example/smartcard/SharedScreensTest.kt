package com.example.smartcard

import org.junit.Assert.*
import org.junit.Test

class SharedScreensTest {
    @Test fun everyNavigationRouteHasOneSharedLayoutAndHeaderDefinition() {
        assertEquals(AppNavigation.destinations.keys, AppScreens.screens.keys)
        AppScreens.screens.forEach { (route, screen) ->
            assertTrue("Missing layout for $route", screen.layout != 0)
            assertTrue("Missing header for $route", screen.title != 0)
        }
    }
}
