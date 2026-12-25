package com.example.smartcard

import android.app.Application
import com.example.smartcard.core.AppContainer

class ReleasePassApplication : Application() {
    val container by lazy { AppContainer(this) }
}
