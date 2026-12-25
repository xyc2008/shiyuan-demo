package com.shiyuan.app.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.unit.dp

private val LightColors = lightColorScheme(
    primary = ElderGreen,
    onPrimary = WarmSurface,
    primaryContainer = ElderGreenContainer,
    onPrimaryContainer = OnElderGreenContainer,
    secondary = WarmBrown,
    onSecondary = WarmSurface,
    secondaryContainer = WarmBrownContainer,
    onSecondaryContainer = OnWarmBrownContainer,
    background = WarmBackground,
    onBackground = InkPrimary,
    surface = WarmSurface,
    onSurface = InkPrimary,
    surfaceVariant = WarmSurfaceVariant,
    onSurfaceVariant = InkSecondary,
    outline = OutlineStrong,
    error = ErrorRed,
    onError = WarmSurface,
    surfaceContainerLowest = WarmSurface,
    surfaceContainerLow = WarmBackground,
    surfaceContainer = WarmBackground,
    surfaceContainerHigh = WarmSurface,
    surfaceContainerHighest = WarmSurfaceVariant,
)

private val DarkColors = darkColorScheme(
    primary = ElderGreenLight,
    onPrimary = OnElderGreenLight,
    primaryContainer = ElderGreenContainerDark,
    onPrimaryContainer = ElderGreenContainer,
    secondary = WarmBrown,
    secondaryContainer = WarmContainerDark,
    onSecondaryContainer = WarmBrownContainer,
    background = BackgroundDark,
    onBackground = InkOnDark,
    surface = SurfaceDark,
    onSurface = InkOnDark,
    surfaceVariant = SurfaceVariantDark,
    onSurfaceVariant = InkOnDarkSecondary,
    outline = OutlineStrongDark,
    error = ErrorRedDark,
    onError = BackgroundDark,
    surfaceContainerLowest = BackgroundDark,
    surfaceContainerLow = BackgroundDark,
    surfaceContainer = SurfaceDark,
    surfaceContainerHigh = SurfaceDark,
    surfaceContainerHighest = SurfaceVariantDark,
)

private val ShiyuanShapes = Shapes(
    extraSmall = RoundedCornerShape(6.dp),
    small = RoundedCornerShape(10.dp),
    medium = RoundedCornerShape(14.dp),
    large = RoundedCornerShape(18.dp),
    extraLarge = RoundedCornerShape(24.dp),
)

@Composable
fun ShiyuanTheme(
    fontSize: FontSize = FontSize.STANDARD,
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    val typography = remember(fontSize) { shiyuanTypography(fontSize.scale) }
    MaterialTheme(
        colorScheme = if (darkTheme) DarkColors else LightColors,
        typography = typography,
        shapes = ShiyuanShapes,
        content = content,
    )
}
