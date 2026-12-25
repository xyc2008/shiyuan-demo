package com.shiyuan.app.ui.theme

import androidx.compose.material3.Typography
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

// 字号档：倍率乘进每个语义槽位的 sp，而不是改 LocalDensity.fontScale
// （实测后者对 30sp 以上完全不放大，对 20sp 只放大不到 10%）。
// 系统字号设置仍会叠加在倍率之上。
enum class FontSize(val label: String, val scale: Float) {
    STANDARD("标准", 1f),
    LARGE("大一点", 1.15f),
    XLARGE("更大", 1.3f),
}

private val materialBase = Typography()

private fun TextStyle.scaled(
    sizeSp: Float,
    lineHeightSp: Float,
    scale: Float,
    weight: FontWeight? = null,
): TextStyle = copy(
    fontSize = (sizeSp * scale).sp,
    lineHeight = (lineHeightSp * scale).sp,
    fontWeight = weight ?: fontWeight,
)

fun shiyuanTypography(scale: Float = 1f): Typography = materialBase.copy(
    displaySmall = materialBase.displaySmall.scaled(40f, 54f, scale, FontWeight.Medium),
    headlineLarge = materialBase.headlineLarge.scaled(34f, 46f, scale, FontWeight.Medium),
    headlineMedium = materialBase.headlineMedium.scaled(30f, 42f, scale),
    headlineSmall = materialBase.headlineSmall.scaled(26f, 36f, scale),
    titleLarge = materialBase.titleLarge.scaled(24f, 34f, scale),
    titleMedium = materialBase.titleMedium.scaled(21f, 30f, scale),
    titleSmall = materialBase.titleSmall.scaled(19f, 27f, scale),
    bodyLarge = materialBase.bodyLarge.scaled(20f, 30f, scale),
    bodyMedium = materialBase.bodyMedium.scaled(18f, 27f, scale),
    bodySmall = materialBase.bodySmall.scaled(16f, 24f, scale),
    labelLarge = materialBase.labelLarge.scaled(20f, 26f, scale, FontWeight.Medium),
    labelMedium = materialBase.labelMedium.scaled(17f, 23f, scale),
    labelSmall = materialBase.labelSmall.scaled(15f, 21f, scale),
)
