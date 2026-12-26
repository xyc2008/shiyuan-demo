package com.shiyuan.app

import com.shiyuan.app.ui.common.MAX_VOICE_MS
import com.shiyuan.app.ui.common.VOICE_FILENAME
import com.shiyuan.app.ui.common.VOICE_MIME
import com.shiyuan.app.ui.common.shouldRetryAsr
import com.shiyuan.app.ui.common.voiceFallbackPresets
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class VoiceFlowTest {

    private val mainSrc = File(System.getProperty("shiyuan.mainSrc") ?: "src/main/java")

    private fun read(relPath: String): String {
        val file = File(mainSrc, relPath)
        assertTrue("找不到源文件：${file.absolutePath}", file.isFile)
        return file.readText()
    }

    @Test
    fun manifestAsksForMicrophone() {
        val file = File(mainSrc, "../AndroidManifest.xml")
        val manifest = file.takeIf { it.isFile }?.readText()
            ?: File("src/main/AndroidManifest.xml").readText()
        assertTrue(manifest.contains("android.permission.RECORD_AUDIO"))
    }

    @Test
    fun retryRuleTruthTableIsPinned() {
        val retryCodes = listOf(null, "ASR_FAILED", "ASR_EMPTY_TRANSCRIPT")
        val giveUpCodes = listOf(
            "ASR_NOT_CONFIGURED",
            "ASR_FILE_TOO_LARGE",
            "ASR_UNSUPPORTED_FORMAT",
            "ASR_AUDIO_TOO_LONG",
            "ASR_EMPTY_FILE",
            "ASR_FORBIDDEN",
            "INVALID_TOKEN",
            "HTTP_500",
            "",
        )
        for (code in retryCodes) {
            assertTrue("shouldRetryAsr($code) 应该重试", shouldRetryAsr(code))
        }
        for (code in giveUpCodes) {
            assertFalse("shouldRetryAsr($code) 不该重试", shouldRetryAsr(code))
        }
    }

    @Test
    fun fallbackPresetsAreTwoDistinctWishes() {
        val presets = voiceFallbackPresets()
        assertEquals(2, presets.size)
        assertEquals(2, presets.map { it.first }.toSet().size)
        assertEquals(2, presets.map { it.second }.toSet().size)
        for ((content, presetId) in presets) {
            assertTrue("愿望着力点不能为空", content.isNotBlank())
            assertTrue("预设编号不能为空", presetId.isNotBlank())
        }
    }

    @Test
    fun voiceConstantsFitBackendLimit() {
        assertEquals(60_000, MAX_VOICE_MS)
        assertEquals("audio/mp4", VOICE_MIME)
        assertEquals("wish.m4a", VOICE_FILENAME)
    }

    @Test
    fun ruleStaysFreeOfAndroidTypes() {
        val source = read("com/shiyuan/app/ui/common/Voice.kt")
        assertFalse("Voice.kt 不能 import android.*", source.contains("import android."))
        assertFalse("Voice.kt 不能 import androidx.*", source.contains("import androidx."))
    }

    @Test
    fun apiTargetsAsrEndpoint() {
        val source = read("com/shiyuan/app/ShiyuanApi.kt")
        assertTrue(source.contains("/api/v1/asr/transcriptions"))
        assertTrue(source.contains("fun transcribe("))
    }

    @Test
    fun mainActivityWiresVoiceFlow() {
        val source = read("com/shiyuan/app/MainActivity.kt")
        val tokens = listOf(
            "\"VOICE\"",
            "\"PRESET\"",
            "input_mode",
            "preset_id",
            "就是这样",
            "再说一次",
            "asrAvailable",
            "RECORD_AUDIO",
            "说完了，转成字",
            "点一下，开始说话",
        )
        for (token in tokens) {
            assertTrue("MainActivity 缺少：$token", source.contains(token))
        }
        assertFalse(
            "语音不再是占位按钮",
            source.contains("语音输入还在准备中") || source.contains("即将开放"),
        )
    }
}
