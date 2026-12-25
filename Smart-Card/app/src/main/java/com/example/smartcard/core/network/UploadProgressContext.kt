package com.example.smartcard.core.network

import kotlin.coroutines.AbstractCoroutineContextElement
import kotlin.coroutines.CoroutineContext

/** Follows the upload coroutine into IO; never shared between accounts or requests. */
class UploadProgressContext(val report: (Long, Long) -> Unit) : AbstractCoroutineContextElement(Key) {
    companion object Key : CoroutineContext.Key<UploadProgressContext>
}
