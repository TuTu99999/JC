package com.example.smartcard.core.session

import com.example.smartcard.domain.model.*

/** No credential/PIN. Survives navigation as well as Activity recreation within this login/process. */
class PendingDecisions {
    private data class Key(val scope: ProjectScope, val requestId: String, val revokeId: String?)
    private val reconciledMutable = kotlinx.coroutines.flow.MutableStateFlow<Set<Pair<Long,String>>>(emptySet())
    val reconciled: kotlinx.coroutines.flow.StateFlow<Set<Pair<Long,String>>> = reconciledMutable
    @Synchronized fun reconciledSpend(generation:Long,challengeId:String) {
        entries.entries.removeAll { it.key.scope.sessionGeneration==generation&&it.value.id==challengeId }
        reconciledMutable.value=(reconciledMutable.value+(generation to challengeId)).toList().takeLast(128).toSet()
    }
    private val entries = mutableMapOf<Key, DecisionChallenge>()
    @Synchronized fun remember(scope: ProjectScope, challenge: DecisionChallenge) {
        entries[Key(scope, challenge.requestId, challenge.revokesApprovalId)] = challenge
    }
    @Synchronized fun find(scope: ProjectScope, requestId: String?, revokeId: String?) = entries[Key(scope, requestId ?: "", revokeId)]
    @Synchronized fun remove(scope: ProjectScope, challenge: DecisionChallenge) {
        val key = Key(scope, challenge.requestId, challenge.revokesApprovalId)
        if (entries[key]?.id == challenge.id) entries.remove(key)
    }
    @Synchronized fun retainGeneration(generation: Long?) { entries.keys.removeAll { it.scope.sessionGeneration != generation };reconciledMutable.value=reconciledMutable.value.filter { it.first==generation }.toSet() }
}
