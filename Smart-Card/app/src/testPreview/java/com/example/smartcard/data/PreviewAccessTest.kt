package com.example.smartcard.data

import org.junit.Assert.assertEquals
import org.junit.Test

class PreviewAccessTest {
    @Test fun backendOrBridgeUrlsCannotPassPreviewBoundaryEvenWithValidPreviewToken() {
        for (server in listOf("https://production.example.com", "http://10.0.2.2:8000", "http://127.0.0.1:8765", PreviewAccess.SERVER + "/extra")) {
            for (method in listOf("GET", "POST")) {
                assertEquals(PreviewOperation.DENIED, PreviewAccess.operation(server, "/health", method, PreviewAccess.TOKEN))
                assertEquals(PreviewOperation.DENIED, PreviewAccess.operation(server, "/auth/login", method, PreviewAccess.TOKEN))
            }
        }
    }
    @Test fun businessMutationsAndBinaryUploadsAreAlwaysDenied() {
        for (method in listOf("POST", "PUT", "PATCH", "DELETE")) {
            for (path in listOf("/v2/release-requests", "/artifacts", "/me/profile/photo", "/runners", "/decisions/sign", "/change-pin", "/deployments/job/run")) {
                assertEquals(PreviewOperation.DENIED, PreviewAccess.operation(PreviewAccess.SERVER, path, method, PreviewAccess.TOKEN))
            }
        }
    }
    @Test fun onlyLocalSessionAndAuthenticatedReadAreAllowed() {
        assertEquals(PreviewOperation.LOGIN, PreviewAccess.operation(PreviewAccess.SERVER, "/auth/login", "POST", null))
        assertEquals(PreviewOperation.LOGOUT, PreviewAccess.operation(PreviewAccess.SERVER, "/auth/logout", "POST", PreviewAccess.TOKEN))
        assertEquals(PreviewOperation.HEALTH, PreviewAccess.operation(PreviewAccess.SERVER, "/health", "GET", null))
        assertEquals(PreviewOperation.UNAUTHENTICATED, PreviewAccess.operation(PreviewAccess.SERVER, "/projects", "GET", "real-token"))
        assertEquals(PreviewOperation.READ, PreviewAccess.operation(PreviewAccess.SERVER, "/projects", "GET", PreviewAccess.TOKEN))
    }
}
