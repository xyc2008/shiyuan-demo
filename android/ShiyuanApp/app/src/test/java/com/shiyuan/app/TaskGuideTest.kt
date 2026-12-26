package com.shiyuan.app

import com.shiyuan.app.ui.common.taskSpeechText
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class TaskGuideTest {

    private val mainSrc = File(System.getProperty("shiyuan.mainSrc") ?: "src/main/java")

    @Test
    fun speechTextReadsWholeCardInOrder() {
        val text = taskSpeechText(
            title = "给花浇水",
            explanation = "先用手指摸一下土，干了再浇。",
            action = "接一杯水，慢慢浇在根部",
            criteria = "土是湿的，盆底没有积水！",
            materials = listOf("水杯", "抹布"),
        )
        assertEquals(
            "给花浇水。先用手指摸一下土，干了再浇。怎么做：接一杯水，慢慢浇在根部。做完的样子：土是湿的，盆底没有积水！手边要有：水杯、抹布。",
            text,
        )
    }

    @Test
    fun speechTextSkipsBlankParts() {
        assertEquals("叠衣服。", taskSpeechText("叠衣服", "  ", "", "", emptyList()))
    }

    @Test
    fun speechTextFiltersBlankMaterials() {
        val text = taskSpeechText("包饺子", "", "把馅放进皮里", "", listOf("", " 饺子皮 ", "肉馅 "))
        assertEquals("包饺子。怎么做：把馅放进皮里。手边要有：饺子皮、肉馅。", text)
    }

    @Test
    fun speechTextStaysEmptyWhenNothingToSay() {
        assertEquals("", taskSpeechText("", "", "", "", emptyList()))
    }

    @Test
    fun guideStaysFreeOfAndroidTypes() {
        val file = File(mainSrc, "com/shiyuan/app/ui/common/TaskGuide.kt")
        assertTrue("找不到 TaskGuide.kt", file.isFile)
        val source = file.readText()
        assertFalse("TaskGuide.kt 不能 import android.*", source.contains("import android."))
        assertFalse("TaskGuide.kt 不能 import androidx.*", source.contains("import androidx."))
    }

    @Test
    fun mainActivityWiresTaskGuideAndAdjustmentFlow() {
        val source = File(mainSrc, "com/shiyuan/app/MainActivity.kt").readText()
        val tokens = listOf(
            "current-task/next-variant",
            "TextToSpeech",
            "听一遍",
            "再听一遍",
            "换个例子",
            "现在这一步",
            "改小后这一步",
            "同意，降一级",
            "同意，换讲法",
            "先不降",
            "暂时只有这一种讲法",
            "这台手机暂时不能朗读",
            "taskSpeechText",
        )
        for (token in tokens) {
            assertTrue("MainActivity 缺少：$token", source.contains(token))
        }
    }
}
