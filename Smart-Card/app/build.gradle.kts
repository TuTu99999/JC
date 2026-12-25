plugins {
    alias(libs.plugins.android.application)
}

fun configString(value: String) = "\"" + value.replace("\\", "\\\\").replace("\"", "\\\"") + "\""
val configuredBackend = providers.gradleProperty("releasepass.backendUrl")
val configuredBridge = providers.gradleProperty("releasepass.bridgeUrl")

android {
    namespace = "com.example.smartcard"
    compileSdk {
        version = release(37)
    }

    defaultConfig {
        applicationId = "com.example.smartcard"
        minSdk = 26
        targetSdk = 37
        versionCode = 1
        versionName = "1.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    buildFeatures { buildConfig = true }
    flavorDimensions += "mode"
    productFlavors {
        create("live") {
            dimension = "mode"
            manifestPlaceholders["applicationLabel"] = "@string/app_name"
        }
        create("preview") {
            dimension = "mode"
            applicationIdSuffix = ".preview"
            versionNameSuffix = "-preview"
            manifestPlaceholders["applicationLabel"] = "ReleasePass Preview"
        }
    }

    buildTypes {
        debug {
            buildConfigField("String", "BACKEND_BASE_URL", configString(configuredBackend.getOrElse("http://10.0.2.2:8001")))
            buildConfigField("String", "BRIDGE_BASE_URL", configString(configuredBridge.getOrElse("http://127.0.0.1:8766")))
        }
        release {
            buildConfigField("String", "BACKEND_BASE_URL", configString(configuredBackend.getOrElse("")))
            buildConfigField("String", "BRIDGE_BASE_URL", configString(configuredBridge.getOrElse("")))
            optimization {
                enable = false
            }
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
}

androidComponents {
    beforeVariants(selector().withFlavor("mode" to "preview").withBuildType("release")) { it.enable = false }
}

dependencies {
    implementation(libs.androidx.activity.ktx)
    implementation(libs.androidx.appcompat)
    implementation(libs.androidx.constraintlayout)
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.navigation.fragment)
    implementation(libs.androidx.navigation.ui)
    implementation(libs.androidx.recyclerview)
    implementation(libs.androidx.viewpager2)
    implementation(libs.material)
    implementation(libs.androidx.lifecycle.viewmodel)
    implementation(libs.androidx.lifecycle.runtime)
    implementation(libs.kotlinx.coroutines.android)
    testImplementation(libs.junit)
    testImplementation(libs.json)
    androidTestImplementation(libs.androidx.espresso.core)
    androidTestImplementation(libs.androidx.junit)
}
