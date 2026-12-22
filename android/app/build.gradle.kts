plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// Salin file launchpad dari folder utama ke dalam APK, supaya APK bisa jalan sendiri
val copyWeb by tasks.registering(Copy::class) {
    from(rootDir.parentFile) {
        include("index.html", "styles.css", "config.js", "obs.js", "app.js")
    }
    into(layout.buildDirectory.dir("generated/web"))
}

tasks.configureEach {
    if (name.startsWith("merge") && name.endsWith("Assets")) {
        dependsOn(copyWeb)
    }
}

android {
    namespace = "com.khincc.virtuallaunchpad"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.khincc.virtuallaunchpad"
        minSdk = 30
        targetSdk = 36
        versionCode = 2
        versionName = "1.1.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    sourceSets {
        getByName("main") {
            assets.srcDir(layout.buildDirectory.dir("generated/web"))
        }
    }
}

dependencies {
    implementation("androidx.webkit:webkit:1.12.1")
}
