// Contrast check for theme packs: a port of the app's ThemeContrast + ColorSchemeGenerator
// (falcon-common-helpers, commons/theming). Keep the versions in step with the app.
plugins {
    kotlin("jvm") version "2.4.21"
    application
}

dependencies {
    // Same colour library and version as the app (libs.versions.toml: materialColorUtilities).
    implementation("com.materialkolor:material-color-utilities:5.0.1")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.13.0")
}


application { mainClass.set("ContrastCheckKt") }
