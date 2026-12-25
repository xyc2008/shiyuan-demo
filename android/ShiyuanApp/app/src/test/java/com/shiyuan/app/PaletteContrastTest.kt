package com.shiyuan.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow

// 参照 For-The-Elder 的做法：不依赖 Compose 运行时，直接读 Color.kt 源码里的色值算 WCAG 对比度，
// 把「正文 ≥ 7:1（AAA）、边界描边 ≥ 3:1」钉成源码级守卫，以后改色改坏会直接红。
class PaletteContrastTest {

    private val mainSrc = File(System.getProperty("shiyuan.mainSrc") ?: "src/main/java")

    private fun read(relPath: String): String {
        val file = File(mainSrc, relPath)
        assertTrue("找不到源文件：${file.absolutePath}", file.isFile)
        return file.readText()
    }

    private fun palette(): Map<String, String> {
        val regex = Regex("""val\s+(\w+)\s*=\s*Color\(0x([0-9A-Fa-f]{8})\)""")
        return regex.findAll(read("com/shiyuan/app/ui/theme/Color.kt")).associate { m ->
            m.groupValues[1] to m.groupValues[2].substring(2)
        }
    }

    private fun channel(value: Int): Double {
        val c = value / 255.0
        return if (c <= 0.03928) c / 12.92 else ((c + 0.055) / 1.055).pow(2.4)
    }

    private fun luminance(hex: String): Double {
        val r = hex.substring(0, 2).toInt(16)
        val g = hex.substring(2, 4).toInt(16)
        val b = hex.substring(4, 6).toInt(16)
        return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)
    }

    private fun contrast(a: String, b: String): Double {
        val la = luminance(a)
        val lb = luminance(b)
        return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)
    }

    private fun assertContrast(palette: Map<String, String>, fg: String, bg: String, minRatio: Double) {
        val fgHex = palette[fg] ?: error("Color.kt 里没有色值 $fg")
        val bgHex = palette[bg] ?: error("Color.kt 里没有色值 $bg")
        val ratio = contrast(fgHex, bgHex)
        assertTrue(
            "$fg (#$fgHex) on $bg (#$bgHex) 对比度 ${"%.2f".format(ratio)} 低于 $minRatio",
            ratio >= minRatio,
        )
    }

    @Test
    fun paletteIsComplete() {
        val palette = palette()
        assertTrue("Color.kt 解析到 ${palette.size} 个色值，至少要 24 个", palette.size >= 24)
    }

    @Test
    fun lightBodyTextPassesAAA() {
        val p = palette()
        for (bg in listOf("WarmSurface", "WarmBackground", "WarmSurfaceVariant")) {
            assertContrast(p, "InkPrimary", bg, 7.0)
            assertContrast(p, "InkSecondary", bg, 7.0)
        }
    }

    @Test
    fun lightContainersPassAAA() {
        val p = palette()
        assertContrast(p, "OnElderGreenContainer", "ElderGreenContainer", 7.0)
        assertContrast(p, "OnWarmBrownContainer", "WarmBrownContainer", 7.0)
        assertContrast(p, "WarmSurface", "ElderGreen", 7.0)
        assertContrast(p, "ElderGreen", "WarmBackground", 7.0)
        assertContrast(p, "ElderGreen", "WarmSurface", 7.0)
        assertContrast(p, "ErrorRed", "WarmBackground", 7.0)
        assertContrast(p, "ErrorRed", "WarmSurface", 7.0)
    }

    @Test
    fun darkBodyTextPassesAAA() {
        val p = palette()
        for (bg in listOf("SurfaceDark", "BackgroundDark", "SurfaceVariantDark")) {
            assertContrast(p, "InkOnDark", bg, 7.0)
            assertContrast(p, "InkOnDarkSecondary", bg, 7.0)
        }
    }

    @Test
    fun darkContainersPassAAA() {
        val p = palette()
        assertContrast(p, "OnElderGreenLight", "ElderGreenLight", 7.0)
        assertContrast(p, "WarmBrownContainer", "ElderGreenContainerDark", 7.0)
        assertContrast(p, "WarmBrownContainer", "WarmContainerDark", 7.0)
        assertContrast(p, "ElderGreenLight", "BackgroundDark", 7.0)
        assertContrast(p, "ElderGreenLight", "SurfaceDark", 7.0)
        assertContrast(p, "ErrorRedDark", "BackgroundDark", 7.0)
        assertContrast(p, "ErrorRedDark", "SurfaceDark", 7.0)
    }

    @Test
    fun outlinesPassNonTextMinimum() {
        val p = palette()
        for (bg in listOf("WarmSurface", "WarmBackground", "WarmSurfaceVariant", "WarmBrownContainer")) {
            assertContrast(p, "OutlineStrong", bg, 3.0)
        }
        for (bg in listOf("SurfaceDark", "BackgroundDark", "SurfaceVariantDark", "WarmContainerDark")) {
            assertContrast(p, "OutlineStrongDark", bg, 3.0)
        }
    }

    @Test
    fun themeWiresOutlineColors() {
        val theme = read("com/shiyuan/app/ui/theme/Theme.kt")
        assertEquals(1, Regex("""\boutline = OutlineStrong\b(?!Dark)""").findAll(theme).count())
        assertEquals(1, Regex("""\boutline = OutlineStrongDark\b""").findAll(theme).count())
    }

    @Test
    fun touchTargetsReachPhysicalMinimum() {
        val dimens = read("com/shiyuan/app/ui/theme/Dimens.kt")
        fun dpValue(name: String): Double {
            val m = Regex("""val\s+$name\s*=\s*([0-9.]+)\.dp""").find(dimens)
                ?: error("Dimens.kt 里没有 $name")
            return m.groupValues[1].toDouble()
        }
        // 160dpi 名义密度下 1cm ≈ 63dp，取 64dp。
        assertTrue("minTouchTarget ${dpValue("minTouchTarget")}dp < 63dp", dpValue("minTouchTarget") >= 63.0)
        assertTrue("buttonHeight ${dpValue("buttonHeight")}dp < 63dp", dpValue("buttonHeight") >= 63.0)
        assertTrue("primaryActionHeight ${dpValue("primaryActionHeight")}dp < 64dp", dpValue("primaryActionHeight") >= 64.0)
        assertTrue("minTouchGap ${dpValue("minTouchGap")}dp < 16dp", dpValue("minTouchGap") >= 16.0)
    }
}
