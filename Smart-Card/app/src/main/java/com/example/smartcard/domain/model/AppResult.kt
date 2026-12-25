package com.example.smartcard.domain.model

data class AppFailure(val code: String, val status: Int? = null, val fieldErrors: Map<String, String> = emptyMap(),
                      val correlationId: String? = null, val retryAfterSeconds: Int? = null, val pinRetries: Int? = null)
sealed interface AppResult<out T> {
    data class Success<T>(val value: T) : AppResult<T>
    data class Failure(val error: AppFailure) : AppResult<Nothing>
}
