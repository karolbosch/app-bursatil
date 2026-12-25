plugins { id("com.android.application") }

android {
    namespace = "es.karolbosch.bolsa"
    compileSdk = 34
    defaultConfig {
        applicationId = "es.karolbosch.bolsa"
        minSdk = 24
        targetSdk = 34
        versionCode = 1
        versionName = "0.2.0"
    }
    buildTypes {
        release { isMinifyEnabled = false }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    implementation("androidx.appcompat:appcompat:1.7.0")
}
