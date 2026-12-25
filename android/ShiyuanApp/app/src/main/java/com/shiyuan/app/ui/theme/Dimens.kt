package com.shiyuan.app.ui.theme

import androidx.compose.ui.unit.dp

// 触控目标取自 1cm 的物理量度：160dpi 名义密度下 1cm ≈ 63dp，取 64dp；
// 主操作再放宽一档到 72dp；相邻可点控件净间隙不小于 16dp。
object ShiyuanDimens {
    val minTouchTarget = 64.dp
    val buttonHeight = 64.dp
    val primaryActionHeight = 72.dp
    val minTouchGap = 16.dp
    val gapXs = 4.dp
    val gapSm = 8.dp
    val gapMd = 16.dp
    val gapLg = 24.dp
    val gapXl = 32.dp
    val screenPadding = 20.dp
    val cardPadding = 20.dp
}
