package com.shiyuan.app

import com.shiyuan.app.ui.common.shouldShowScrollHint
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class ScrollHintTest {

    private val mainSrc = File(System.getProperty("shiyuan.mainSrc") ?: "src/main/java")

    private fun read(relPath: String): String {
        val file = File(mainSrc, relPath)
        assertTrue("找不到源文件：${file.absolutePath}", file.isFile)
        return file.readText()
    }

    @Test
    fun truthTableIsPinned() {
        // viewportSize, scrollValue, canScrollForward -> 期望是否显示提示
        val cases = listOf(
            Triple(Triple(0, 0, true), true, false),   // 还没量出视口大小
            Triple(Triple(1080, 0, true), true, true), // 停在顶端且下面还有内容：显示
            Triple(Triple(1080, 0, false), false, false), // 一屏放得下，不需要提示
            Triple(Triple(1080, 12, true), true, false),  // 已经往下滑了一点：退场
            Triple(Triple(1080, 12, false), false, false), // 滑到底：不显示
            Triple(Triple(1080, 400, true), true, false), // 滑到中间：不显示
            Triple(Triple(1080, 0, false), false, false), // 短页：不显示
            Triple(Triple(-1, 0, true), true, false),     // 非法视口：不显示
        )
        for ((input, _, expected) in cases) {
            val (viewport, scroll, canForward) = input
            val actual = shouldShowScrollHint(viewport, scroll, canForward)
            assertTrue(
                "shouldShowScrollHint($viewport, $scroll, $canForward) 期望 $expected，实际 $actual",
                actual == expected,
            )
        }
    }

    @Test
    fun hintComesBackAfterScrollingUp() {
        assertTrue(shouldShowScrollHint(1080, 0, true))
        assertFalse(shouldShowScrollHint(1080, 200, true))
        assertTrue(shouldShowScrollHint(1080, 0, true))
    }

    @Test
    fun ruleStaysFreeOfAndroidTypes() {
        val source = read("com/shiyuan/app/ui/common/ScrollHint.kt")
        assertFalse("ScrollHint.kt 不能 import android.*", source.contains("import android."))
        assertFalse("ScrollHint.kt 不能 import androidx.*", source.contains("import androidx."))
    }

    @Test
    fun mainActivityUsesTheRule() {
        val source = read("com/shiyuan/app/MainActivity.kt")
        assertTrue(source.contains("shouldShowScrollHint("))
        assertTrue(source.contains("下面还有，往下滑"))
    }

    @Test
    fun screenUsesSemanticHeadings() {
        val a11y = read("com/shiyuan/app/ui/common/A11y.kt")
        assertTrue(a11y.contains("heading()"))
        assertTrue(a11y.contains("LiveRegionMode.Polite"))
        val activity = read("com/shiyuan/app/MainActivity.kt")
        assertTrue(activity.contains("asScreenTitle"))
        assertTrue(activity.contains("asSectionTitle"))
    }
}
