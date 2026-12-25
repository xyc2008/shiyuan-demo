package com.shiyuan.app.ui.common

// 纯 Kotlin 判据，不 import 任何 Android / Compose 类型，所以能在 JVM 单测里逐格钉住。
// 「下面还有内容」且「滚动区停在顶端」才出提示：一滑动就退场，滑回顶端再回来。
internal fun shouldShowScrollHint(viewportSize: Int, scrollValue: Int, canScrollForward: Boolean): Boolean =
    viewportSize > 0 && canScrollForward && scrollValue == 0
