/*
 * Contrast check for falcon-themes packs.
 *
 * A port of the app's check (PDFViewer: libs/falcon-common-helpers/.../commons/theming/
 * ColorSchemeGenerator.kt, FalconTheme.kt FalconColors, ThemeContrast.kt). Same colour library
 * and version, same roles, same pairs, same thresholds. The app runs its own copy again when a
 * pack loads, so a drift here can only make the store stricter or let the app reject a pack;
 * keep the two in step anyway.
 *
 * Usage: ./gradlew run --args="path/to/theme.json [more...]"   (exit code 1 on any failure)
 */

import com.materialkolor.dynamiccolor.ColorSpec
import com.materialkolor.dynamiccolor.DynamicColor
import com.materialkolor.dynamiccolor.MaterialDynamicColors
import com.materialkolor.hct.Hct
import com.materialkolor.palettes.TonalPalette
import com.materialkolor.scheme.DynamicScheme
import com.materialkolor.scheme.SchemeContent
import com.materialkolor.scheme.SchemeExpressive
import com.materialkolor.scheme.SchemeFidelity
import com.materialkolor.scheme.SchemeMonochrome
import com.materialkolor.scheme.SchemeNeutral
import com.materialkolor.scheme.SchemeTonalSpot
import com.materialkolor.scheme.SchemeVibrant
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.io.File
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.system.exitProcess

const val TEXT_MIN = 4.5
const val NON_TEXT_MIN = 3.0
const val HIGH_CONTRAST_TEXT_MIN = 7.0

fun main(args: Array<String>) {
    if (args.isEmpty()) {
        System.err.println("usage: contrast-check theme.json [...]")
        exitProcess(2)
    }
    var failed = false
    for (path in args) {
        val theme = Json.parseToJsonElement(File(path).readText()).jsonObject
        val id = theme.str("id") ?: path
        val issues = buildList {
            if (theme.bool("supportsLight") != false) addAll(check(theme, isDark = false))
            if (theme.bool("supportsDark") != false) addAll(check(theme, isDark = true))
        }
        if (issues.isEmpty()) {
            println("OK   $id")
        } else {
            failed = true
            println("FAIL $id")
            issues.forEach { println("     $it") }
        }
    }
    exitProcess(if (failed) 1 else 0)
}

private fun JsonObject.str(key: String): String? = this[key]?.jsonPrimitive?.content

private fun JsonObject.bool(key: String): Boolean? = this[key]?.jsonPrimitive?.booleanOrNull

private fun JsonObject.map(key: String): Map<String, String> =
    this[key]?.jsonObject?.mapValues { it.value.jsonPrimitive.content }.orEmpty()

fun parseHex(hex: String): Int? {
    val digits = hex.removePrefix("#")
    val v = digits.toLongOrNull(16) ?: return null
    return when (digits.length) {
        6 -> (0xFF000000 or v).toInt()
        8 -> v.toInt()
        else -> null
    }
}

fun check(theme: JsonObject, isDark: Boolean): List<String> {
    val seeds = theme["seeds"]!!.jsonObject
    fun seed(k: String) = seeds.str(k)?.let(::parseHex)
    val contrast = theme["contrast"]?.jsonPrimitive?.doubleOrNull ?: 0.0
    val style = theme.str("schemeStyle") ?: "TONAL_SPOT"
    val overrides = theme.map(if (isDark) "darkOverrides" else "lightOverrides")
    val s = scheme(seed("primary") ?: 0xFF808080.toInt(), isDark, seed("secondary"), seed("tertiary"),
        seed("neutral"), seed("neutralVariant"), seed("error"), style, contrast).toMutableMap()
    for ((k, v) in overrides) if (k in s) parseHex(v)?.let { s[k] = it }
    val f = extended(s, isDark, overrides, highContrast = contrast >= 1.0)
    val c = s + f
    val textMin = if (theme.str("category") == "ACCESSIBILITY") HIGH_CONTRAST_TEXT_MIN else TEXT_MIN
    val mode = if (isDark) "dark" else "light"
    // Home's title is drawn in onTopBar on the header gradient (app: ThemeContrast.headerPairs).
    val headerStops = theme["header"]?.jsonObject?.get(if (isDark) "darkColors" else "lightColors")
        ?.jsonArray?.mapNotNull { parseHex(it.jsonPrimitive.content) }.orEmpty()
    val header = headerStops.mapIndexed { i, bg -> Triple("onTopBar/header[$i]", ratio(c["onTopBar"]!!, bg), textMin) }
    return (header + TEXT_PAIRS.map { (fg, bg) -> Triple("$fg/$bg", ratio(c[fg]!!, c[bg]!!), textMin) } +
        NON_TEXT_PAIRS.map { (fg, bg) -> Triple("$fg/$bg", ratio(c[fg]!!, c[bg]!!), NON_TEXT_MIN) })
        .filter { it.second < it.third }
        .map { (name, r, req) -> "$mode: $name = ${"%.2f".format(r)} (needs $req)" }
}

val TEXT_PAIRS = listOf(
    "onPrimary" to "primary", "onPrimaryContainer" to "primaryContainer",
    "onSecondary" to "secondary", "onSecondaryContainer" to "secondaryContainer",
    "onTertiary" to "tertiary", "onTertiaryContainer" to "tertiaryContainer",
    "onError" to "error", "onErrorContainer" to "errorContainer",
    "onBackground" to "background", "onSurface" to "surface", "onSurfaceVariant" to "surface",
    "onSurface" to "surfaceContainerLowest", "onSurface" to "surfaceContainerLow",
    "onSurface" to "surfaceContainer", "onSurface" to "surfaceContainerHigh",
    "onSurface" to "surfaceContainerHighest", "onSurfaceVariant" to "surfaceContainer",
    "onSurfaceVariant" to "surfaceContainerHigh", "inverseOnSurface" to "inverseSurface",
    "onSuccess" to "success", "onSuccessContainer" to "successContainer",
    "onWarning" to "warning", "onWarningContainer" to "warningContainer",
    "onInfo" to "info", "onInfoContainer" to "infoContainer", "onTopBar" to "topBar",
)

val NON_TEXT_PAIRS = listOf(
    "primary" to "surface", "primary" to "background", "primary" to "surfaceContainerHigh",
    "error" to "surface", "outline" to "surface",
)

/** WCAG 2.x contrast ratio (same as Compose's Color.luminance()). */
fun ratio(a: Int, b: Int): Double {
    val la = luminance(a)
    val lb = luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)
}

fun luminance(argb: Int): Double {
    fun ch(v: Int): Double {
        val c = v / 255.0
        return if (c <= 0.04045) c / 12.92 else ((c + 0.055) / 1.055).pow(2.4)
    }
    return 0.2126 * ch((argb shr 16) and 0xFF) + 0.7152 * ch((argb shr 8) and 0xFF) + 0.0722 * ch(argb and 0xFF)
}

fun scheme(
    seed: Int, isDark: Boolean, secondary: Int?, tertiary: Int?, neutral: Int?, neutralVariant: Int?,
    error: Int?, style: String, contrast: Double,
): Map<String, Int> {
    val hct = Hct.fromInt(seed)
    val d = when (style) {
        "NEUTRAL" -> SchemeNeutral(hct, isDark, contrast)
        "VIBRANT" -> SchemeVibrant(hct, isDark, contrast)
        "EXPRESSIVE" -> SchemeExpressive(hct, isDark, contrast)
        "FIDELITY" -> SchemeFidelity(hct, isDark, contrast)
        "CONTENT" -> SchemeContent(hct, isDark, contrast)
        "MONOCHROME" -> SchemeMonochrome(hct, isDark, contrast)
        else -> SchemeTonalSpot(hct, isDark, contrast)
    }
    fun pal(c: Int?) = c?.let { TonalPalette.fromInt(it) }
    val s = DynamicScheme(
        sourceColorHct = hct,
        variant = d.variant,
        isDark = isDark,
        contrastLevel = contrast,
        primaryPalette = d.primaryPalette,
        secondaryPalette = pal(secondary) ?: d.secondaryPalette,
        tertiaryPalette = pal(tertiary) ?: d.tertiaryPalette,
        neutralPalette = pal(neutral) ?: d.neutralPalette,
        neutralVariantPalette = pal(neutralVariant) ?: d.neutralVariantPalette,
        platform = DynamicScheme.Platform.Default,
        specVersion = ColorSpec.SpecVersion.Default,
        errorPalette = pal(error) ?: d.errorPalette,
    )
    val r = MaterialDynamicColors()
    fun DynamicColor.c() = getArgb(s)
    return mapOf(
        "primary" to r.primary().c(), "onPrimary" to r.onPrimary().c(),
        "primaryContainer" to r.primaryContainer().c(), "onPrimaryContainer" to r.onPrimaryContainer().c(),
        "inversePrimary" to r.inversePrimary().c(),
        "secondary" to r.secondary().c(), "onSecondary" to r.onSecondary().c(),
        "secondaryContainer" to r.secondaryContainer().c(), "onSecondaryContainer" to r.onSecondaryContainer().c(),
        "tertiary" to r.tertiary().c(), "onTertiary" to r.onTertiary().c(),
        "tertiaryContainer" to r.tertiaryContainer().c(), "onTertiaryContainer" to r.onTertiaryContainer().c(),
        "background" to r.background().c(), "onBackground" to r.onBackground().c(),
        "surface" to r.surface().c(), "onSurface" to r.onSurface().c(),
        "surfaceVariant" to r.surfaceVariant().c(), "onSurfaceVariant" to r.onSurfaceVariant().c(),
        "surfaceTint" to r.surfaceTint().c(),
        "inverseSurface" to r.inverseSurface().c(), "inverseOnSurface" to r.inverseOnSurface().c(),
        "error" to r.error().c(), "onError" to r.onError().c(),
        "errorContainer" to r.errorContainer().c(), "onErrorContainer" to r.onErrorContainer().c(),
        "outline" to r.outline().c(), "outlineVariant" to r.outlineVariant().c(), "scrim" to r.scrim().c(),
        "surfaceBright" to r.surfaceBright().c(), "surfaceDim" to r.surfaceDim().c(),
        "surfaceContainer" to r.surfaceContainer().c(), "surfaceContainerHigh" to r.surfaceContainerHigh().c(),
        "surfaceContainerHighest" to r.surfaceContainerHighest().c(), "surfaceContainerLow" to r.surfaceContainerLow().c(),
        "surfaceContainerLowest" to r.surfaceContainerLowest().c(),
    )
}

/** FalconColors.from(): success / warning / info from fixed seeds, plus app background, top bar, viewer. */
fun extended(s: Map<String, Int>, isDark: Boolean, overrides: Map<String, String>, highContrast: Boolean): Map<String, Int> {
    fun tones(seed: Long): List<Int> {
        val p = TonalPalette.fromInt(seed.toInt())
        val h = highContrast
        return listOf(
            p.tone(if (isDark) (if (h) 90 else 80) else (if (h) 30 else 40)),
            p.tone(if (isDark) (if (h) 10 else 20) else 100),
            p.tone(if (isDark) (if (h) 20 else 30) else (if (h) 95 else 90)),
            p.tone(if (isDark) (if (h) 100 else 90) else (if (h) 0 else 10)),
        )
    }
    val out = mutableMapOf<String, Int>()
    for ((name, seed) in listOf("success" to 0xFF2E7D32, "warning" to 0xFFB26A00, "info" to 0xFF0277BD)) {
        val t = tones(seed)
        val cap = name.replaceFirstChar { it.uppercase() }
        out[name] = t[0]
        out["on$cap"] = t[1]
        out["${name}Container"] = t[2]
        out["on${cap}Container"] = t[3]
    }
    out["appBackground"] = s["background"]!!
    out["topBar"] = s["surface"]!!
    out["onTopBar"] = s["onSurface"]!!
    out["viewerBackdrop"] = if (isDark) s["surfaceContainerLowest"]!! else s["surfaceContainerHighest"]!!
    for (k in out.keys.toList()) overrides[k]?.let(::parseHex)?.let { out[k] = it }
    return out
}
