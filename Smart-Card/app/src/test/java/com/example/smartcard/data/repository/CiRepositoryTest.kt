package com.example.smartcard.data.repository

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class CiRepositoryTest {
    private fun build(run: Int, developer: String?) = """{"run_number":$run,"run_url":"https://github.com/o/r/actions/runs/$run","status":"IMPORTED","reason":null,
        "developer_id":${developer?.let { "\"$it\"" } ?: "null"},"commit_sha":"abcdef0123","branch":"main","actor":"x","commit_message":"m","built_at":1}"""

    @Test fun keepsOwnAndUnclaimedBuildsOnly() {
        val link = CiRepository.parse(JSONObject("""{"repository":"o/r","artifact_name":"apk","last_sync_at":5,"last_error":null,
            "identities":[{"user_id":"me","github_login":"octo"},{"user_id":"other","github_login":"cat"}],
            "builds":[${build(1, "me")},${build(2, "other")},${build(3, null)}]}"""), "me")
        assertEquals(listOf(1, 3), link.builds.map { it.runNumber })
        assertEquals("octo", link.myLogin)
        assertEquals("apk", link.artifactName)
    }

    @Test fun notConnectedProjectHasNoRepository() {
        val link = CiRepository.parse(JSONObject("""{"repository":null,"artifact_name":null,"last_sync_at":null,"last_error":null,"identities":[],"builds":[]}"""), "me")
        assertNull(link.repository); assertNull(link.myLogin); assertNull(link.lastSyncAt)
    }
}
