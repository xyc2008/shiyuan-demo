package com.shiyuan.app.ui.common

import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription

// 读屏软件靠语义节点判断页面结构；每个修饰符只挂一个 semantics{}，避免节点被拆散。
fun Modifier.asScreenTitle(state: String? = null): Modifier = semantics {
    heading()
    if (state != null) stateDescription = state
}

fun Modifier.asSectionTitle(): Modifier = semantics { heading() }

// 状态文字变化时（连接中 → 已连接）让读屏主动念出来。
fun Modifier.announcesWhenItChanges(): Modifier = semantics { liveRegion = LiveRegionMode.Polite }
