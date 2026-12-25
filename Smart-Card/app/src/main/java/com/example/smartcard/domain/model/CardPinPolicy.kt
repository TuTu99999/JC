package com.example.smartcard.domain.model

/** Existing cards may keep their old PIN; provisioning and changes use six digits. */
object CardPinPolicy {
    fun existing(pin: String) = pin.matches(Regex("[0-9]{6,12}"))
    fun new(pin: String) = pin.matches(Regex("[0-9]{6}"))
}
