package com.example.smartcard.domain.model

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class CiProvenanceTest {
    private fun ci(sha: String, at: Long, repo: String = "team/app") = CiProvenance(1, "https://github.com/$repo/actions/runs/1", repo, sha, "main", "dev", null, at)

    @Test fun ordersOlderToNewerEvenForRollback() {
        val installed = ci("bbbbbbb", 200); val proposed = ci("aaaaaaa", 100)
        assertEquals("https://github.com/team/app/compare/aaaaaaa...bbbbbbb", CiProvenance.compareUrl(installed, proposed))
        assertEquals("https://github.com/team/app/compare/aaaaaaa...bbbbbbb", CiProvenance.compareUrl(proposed, installed))
    }

    @Test fun noLinkWithoutTwoBuildsOfOneRepository() {
        assertNull(CiProvenance.compareUrl(null, ci("a", 1)))
        assertNull(CiProvenance.compareUrl(ci("a", 1), ci("a", 2)))
        assertNull(CiProvenance.compareUrl(ci("a", 1, "x/one"), ci("b", 2, "x/two")))
    }
}
