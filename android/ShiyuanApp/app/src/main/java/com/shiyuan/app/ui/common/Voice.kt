package com.shiyuan.app.ui.common

const val MAX_VOICE_MS = 60_000
const val VOICE_MIME = "audio/mp4"
const val VOICE_FILENAME = "wish.m4a"

// 识别失败后最多再试一次：只有"没听清 / 服务暂时出错 / 网络断了一下"值得重试；
// 没开通、太大、格式不对这些再试也一样，直接走兜底。
fun shouldRetryAsr(code: String?): Boolean =
    code == null || code == "ASR_FAILED" || code == "ASR_EMPTY_TRANSCRIPT"

// 两次都没听清时给两句常见心愿：都能被规则直接解析完，不用再追问。
fun voiceFallbackPresets(): List<Pair<String, String>> = listOf(
    "我想在阳台上种点花，以前没养过，每天能花 10 分钟" to "preset_garden_1",
    "我想学着养好一盆月季，没种过花，放在窗台上，每天半小时" to "preset_garden_2",
)
