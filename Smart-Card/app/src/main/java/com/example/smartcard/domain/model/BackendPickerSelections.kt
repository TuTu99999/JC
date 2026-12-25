package com.example.smartcard.domain.model

/** A SAF result is usable only by the account and object that opened its picker. */
data class BackendSelection(val scope: AccountScope, val projectId: String?, val resourceId: String?)
class BackendPickerSelections {
    private val pending = mutableMapOf<String, BackendSelection>()
    @Synchronized fun begin(kind: String, selection: BackendSelection) { pending[kind] = selection }
    @Synchronized fun consume(kind: String, selection: BackendSelection): Boolean = pending.remove(kind) == selection
    @Synchronized fun clear() { pending.clear() }
}
