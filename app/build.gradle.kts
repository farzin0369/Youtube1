plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}
android {
    namespace = "ir.azarm.compass"
    compileSdk = 35
    defaultConfig {
        applicationId = "ir.azarm.compass"
        minSdk = 23
        targetSdk = 35
        versionCode = 1
        versionName = "1.0"
    }
}
// CI build trigger: verify APK packaging on the feature branch.
