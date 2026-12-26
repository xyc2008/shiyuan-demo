package com.shiyuan.app.ui.common

// 把任务卡上的文字拼成一段能直接朗读的说明：只读这一屏上的内容，空项跳过。
// 每句都以标点收尾，系统朗读的停顿更自然。
fun taskSpeechText(
    title: String,
    explanation: String,
    action: String,
    criteria: String,
    materials: List<String>,
): String {
    val parts = ArrayList<String>()
    sentence(title)?.let { parts.add(it) }
    sentence(explanation)?.let { parts.add(it) }
    sentence(action)?.let { parts.add("怎么做：$it") }
    sentence(criteria)?.let { parts.add("做完的样子：$it") }
    val items = materials.map { it.trim() }.filter { it.isNotEmpty() }
    if (items.isNotEmpty()) {
        parts.add("手边要有：${items.joinToString("、")}。")
    }
    return parts.joinToString("")
}

private fun sentence(text: String): String? {
    val trimmed = text.trim()
    if (trimmed.isEmpty()) return null
    return if (trimmed.last() in "。！？.!?") trimmed else "$trimmed。"
}
