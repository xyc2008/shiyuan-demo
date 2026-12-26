# 拾愿 Android 端（与 `/demo` 并行推进）

Kotlin + Jetpack Compose 原生工程，只通过 HTTP 调后端接口（`docs/API约定.md`），不直连数据库、不调模型服务（模型密钥只在后端）。

> 当前状态：**已编译通过，未上真机/模拟器**。本机装了 Android SDK platform 34（`../.toolchain/android-sdk`），用 Gradle 8.13 离线编出 `app/build/outputs/apk/debug/app-debug.apk`（约 8.4 MB），`./gradlew testDebugUnitTest` 20 条 JVM 单测全绿；界面交互和联调还没在真机/模拟器上点过。页面已扩到：首页探活与「继续上次」、愿望输入（打字或语音）、确认、转写确认页（「我听到的是这句」）、语音失败兜底页、追问、候选卡、任务卡、难度确认弹层、完成页、我的作品（按日期分组并可补一句话/照片）、设置页（字号三档 / 改服务器地址 / 清空本机数据）、出错页；匿名 token、服务器地址、字号与语音告知同意存本地，重启不用重领也不再丢字号。

## 命令行编译（本机已验证）

```bash
cd /c/Users/xyc/Desktop/shiyuan-demo/android/ShiyuanApp
export JAVA_HOME="C:\\Program Files\\Java\\jdk-17.0.18"
export ANDROID_HOME="C:\\Users\\xyc\\Desktop\\shiyuan-demo\\.toolchain\\android-sdk"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
./gradlew assembleDebug --offline --no-daemon
./gradlew testDebugUnitTest --offline --no-daemon
# 产物：app/build/outputs/apk/debug/app-debug.apk（约 8.4 MB）
```

`local.properties` 已写好 `sdk.dir`，`gradle/wrapper` 已生成（Gradle 8.13），用 Android Studio 打开可直接同步；换机器时先确认 JDK 17 与 `local.properties` 里的 SDK 路径。本机依赖都在 Gradle 缓存里，所以可以加 `--offline`；新机器第一次同步需要联网。

## 打开与运行

1. Android Studio（Ladybug 或更新）→ Open → 选 `android/ShiyuanApp` 目录；JDK 17。
2. 工程已带 `gradle/wrapper`（Gradle 8.13），Studio 直接同步即可；命令行用 `./gradlew assembleDebug`（需先设 `ANDROID_HOME` / 写好 `local.properties`）。
3. 先按根目录 `README.md` 把后端起在 `http://127.0.0.1:8011`。
4. 模拟器直接用默认 `API_BASE = http://10.0.2.2:8011`；真机把 `app/build.gradle.kts` 里的 `API_BASE` 改成电脑局域网 IP（如 `http://192.168.1.8:8011`），并确认手机和电脑同一 Wi-Fi。也可以不改代码，进 App 的「设置 → 改服务器地址」当场填。
5. 首版 `network_security_config.xml` 放开了明文 http，只为局域网联调；上线换 https 时去掉。

## 页面顺序（对应后端状态机）

| 页面 | 调用 | 说明 |
| --- | --- | --- |
| 首页 | `GET /healthz` | 显示「服务已连接 / 未连接」与当前服务器地址；未连接时可「再试一次」重新探活；四个入口：记录我的愿望 / 继续上次没做完的 / 我的作品 / 设置。首页不领 token。「改服务器地址」已挪进设置页。 |
| 设置 | `GET /healthz`（清空后重新探活） | 字号三档「标准 / 大一点 / 更大」（倍率 1.0 / 1.15 / 1.3，乘进 Typography，选完马上生效并存本地；当前档显示「（正在用）」）；服务器地址与「改服务器地址」弹窗（保存后清旧 token）；「清空本机数据，重新来一遍」有二次确认，只清本机登录/地址/字号，不动服务器上的作品；关于与版本号；回首页。 |
| 「继续上次没做完的」 | `GET /api/v1/plans` → `GET /api/v1/plans/{id}/current-task` | 在 `plans` 里找最新一条 `status=ACTIVE` 且 `current_plan_item_id` 非空的计划，直接回到当前任务卡；没有可续做的计划就弹提示「还没有没做完的任务，先记录一个愿望吧」。 |
| 许愿输入 | 无（点语音才 `POST /api/v1/asr/transcriptions`） | 大白字输入框 +「下一步，确认一下」。服务器 `healthz.features.asr=true` 时语音是主按钮「点一下，开始说话」（再点「说完了，转成字」结束，不用按住说话；最多 60 秒）；首次点语音先弹告知弹窗「知道啦，开始说」才申请麦克风权限并上传；没开通时只显示「语音输入还没开通，先打字吧」，`下一步` 仍是主按钮（单屏只留一个主按钮）；录音文件写在 `cacheDir/wish_voice.m4a`，传完或取消即删。 |
| 转写确认页（我听到的是这句） | `POST /api/v1/asr/transcriptions` → `POST /api/v1/wishes`（`input_mode=VOICE`） | 转写文字可改；主按钮「就是这样」才发愿望；「再说一次」回输入页重录，「回去打字改」把转写文字带回输入框，「回首页」放弃。 |
| 语音失败兜底页（我还没听清） | `POST /api/v1/wishes`（`input_mode=PRESET` + `preset_id`） | 识别失败只自动重试一次（仅 `ASR_FAILED` / `ASR_EMPTY_TRANSCRIPT` / 网络抖动值得重试）；还是不行才进这页：给两句最常见的园艺心愿点选（`preset_garden_1` / `preset_garden_2`，规则解析能直接出卡、不会再追问），或「还是打字吧」「回首页」。 |
| 确认页（我听到的是这句） | `POST /api/v1/wishes`（首次需要时先 `POST /api/v1/users/anonymous` 领 token） | 把原文再给人看一遍，可以改；点「就这一句，确认」才发愿望。返回 `NEEDS_CLARIFICATION` 进追问页，否则直接进候选卡。 |
| 追问（最多一题） | `POST /api/v1/wishes/{id}/clarifications` | `selected_value` 取 `options[].value` 字符串；也可跳过（`skipped:true`）。 |
| 三张候选卡 | `GET /api/v1/wishes/{id}/recommendations` | 每张显示标题、难度几级、大约多少分钟、推荐理由；`fallback=true` 时提示「还在学，先给通用入门小事」。每张卡底部「就做这一件」。 |
| 任务卡 | `POST /api/v1/plans` → `GET /api/v1/plans/{id}/current-task` | 标题带「第 x 件，共 y 件」；显示怎么做、做完的样子、手边要有。进页面只拉当前任务，不创建尝试。 |
| 我做好了 | `POST /api/v1/attempts` →（可选 `POST /api/v1/assets`）→ `POST /api/v1/attempts/{id}/complete` | 点按钮才建尝试（同一任务后端幂等复用）；备注最多 300 字；可选一张照片随完成上传（系统选图 `GetContent("image/*")`，≤5 MB，只收 JPG/PNG/WebP）；返回 `next` 是下一张任务卡，`next=null` 进完成页并展示返回的 `work`。 |
| 帮我一下 / 有点难 | `POST /api/v1/attempts/{id}/feedback` | 「帮我一下」发 `{"used_help":true}`（同一任务累计 2 次出 `HELP_THRESHOLD` 建议），「有点难」发 `{"self_rating":"TOO_HARD"}`；返回 `suggestion` 就弹难度确认弹层，没有就留在当前卡。 |
| 先不做了 | `POST /api/v1/attempts/{id}/abandon` | 同一任务连续 2 次放弃出 `INCOMPLETE_STREAK` 建议，有建议同样弹层。 |
| 难度确认弹层 | `POST /api/v1/difficulty-decisions/{adjustment_id}` | 写明「原来做什么 / 换成什么」（或只换讲法），并强调「您同意才会换」：「同意，换一换」=`ACCEPT`、「还是按原来的做」=`DECLINE`、点外面/返回=`DISMISS`。决定后重新拉 `current-task`。 |
| 完成页 | 展示 `complete` 返回的 `work` → `GET /api/v1/assets/{id}/file` | 标题、备注、照片（有 `image_url` 时带 Bearer 取图，`BitmapFactory` 解码，没引图片库）；「补一句话或加张照片」可当场补记（走 `PATCH /api/v1/works/{id}`）；可去「看看我的作品」「再许一个愿望」或「回首页」。 |
| 我的作品 | `GET /api/v1/works` → `GET /api/v1/assets/{id}/file` | 按完成日期分组（日期作小节标题，`2026-12-05` 显示为「2026年12月5日」），卡片内是标题、备注、照片与「补一句话或加张照片」；空态给文案「还没有作品。做完一件，这里就会记下来。」 |
| 补一句话或加张照片 | `PATCH /api/v1/works/{work_id}`（有照片先 `POST /api/v1/assets`） | 弹窗预填已有备注（上限 300 字），可加/换一张照片；只改传了的字段，备注清空即存空；保存后就地更新列表里的那张卡。 |
| 出错页 | 无 | 网络/接口错误不显示英文堆栈，只给中文说明；可「回到刚才那页」或「回首页」。 |

接口字段与错误码以 `docs/API约定.md` 为准；错误响应统一 `{"error":{"code","message"}}`，`ShiyuanApi` 直接把 `message` 抛给界面显示。

- **本地持久化**：`SharedPreferences`（`shiyuan_prefs`：`access_token`、`base_url`、`font_size`、`voice_notice`），重启 App 不用重新领匿名用户，字号也记得住，同意过一次语音告知不再重复问（「清空本机数据」会一并清掉 `voice_notice`）。`asrAvailable` 不落盘，每次探活 `GET /healthz` 现取。
- **尝试被后端关掉**：`complete` 返回 `409 ATTEMPT_STALE`（任务已被换掉）或 `409 ATTEMPT_NOT_ACTIVE`（只换了讲法或尝试已不在进行中）时，界面自动清掉旧尝试并重新拉 `current-task`，不会卡在旧卡上。
- **适老化基线**（可借鉴 `For-The-Elder`，部分已由 JVM 单测守住）：
  - 正文 20sp 起（bodyLarge 30/20、bodyMedium 18/27、bodySmall 16/24），标题 19–40sp；语义字号三档「标准 / 大一点 / 更大」= 倍率 1.0 / 1.15 / 1.3 **乘进 Typography**（不是改系统 fontScale，界面内部一致可控）。
  - 触控目标：主操作 `primaryActionHeight = 72dp`、次按钮 `buttonHeight = 64dp`（160dpi 名义密度下 1cm ≈ 63dp），相邻可点净间隙 ≥ 16dp（`ShiyuanDimens`）。
  - 色板：亮色 `WarmBackground / WarmSurface / InkPrimary / ElderGreen`，暗色 `BackgroundDark / SurfaceDark / InkOnDark / ElderGreenLight`；正文与容器文字 ≥ 7:1（AAA）、不透明描边 `OutlineStrong / OutlineStrongDark` ≥ 3:1；`PaletteContrastTest` 逐对断言，`Theme.kt` 的 `outline` 接线也有断言。
  - 亮 / 暗双主题跟随系统（无手动开关），`surfaceContainer*` 也钉在我们的暖色上，对话框不再落到 M3 默认淡紫。
  - 读屏语义：页面标题 `asScreenTitle()`、小节标题 `asSectionTitle()`（`heading()`）、首页状态文字 `announcesWhenItChanges()`（`liveRegion = Polite`）；图片带 `contentDescription`；所有操作按钮都是真按钮（弹窗操作按钮也放在正文列里用 64/72dp 的 `BigButton` / `QuietButton`，不用文字链）。
  - 底部浮标「下面还有，往下滑」：判据 `shouldShowScrollHint(viewportSize, scrollValue, canScrollForward)` 是纯 Kotlin（`ui/common/ScrollHint.kt`，零 Android import），`ScrollHintTest` 钉了 8 格真值表；浮标不拦截点击。
  - 卡片用 1dp 不透明描边界定边界（不用阴影分层），按钮/弹窗圆角来自 `ShiyuanShapes`。
  - 错误一律中文短句；愿望先给确认页再发；照片限 5 MB；备注上限 300 字。

## 单测（JVM，不依赖设备）

`app/src/test/java/com/shiyuan/app/` 三条，`./gradlew testDebugUnitTest` 跑，共 20 条：

- `PaletteContrastTest`：读 `ui/theme/Color.kt` 源码解析色值算 WCAG 对比度（亮/暗正文 ≥7、容器文字 ≥7、描边 ≥3、error 红 ≥7），并断言 `Theme.kt` 的 `outline` 接线与 `Dimens.kt` 的 64/72/16dp。（8 条）
- `ScrollHintTest`：`shouldShowScrollHint` 的 8 格真值表 + 滑走退场/滑回再出 + `ScrollHint.kt` 不许 import `android.*` / `androidx.*` + `MainActivity.kt` 确实用了它和语义标题。（5 条）
- `VoiceFlowTest`：Manifest 声明了 `RECORD_AUDIO`、`ShiyuanApi` 打的是 `/api/v1/asr/transcriptions`、`MainActivity` 接好了语音流程（`VOICE` / `PRESET` / `input_mode` / `preset_id` / 「就是这样」/「再说一次」/ `asrAvailable` / 「说完了，转成字」/「点一下，开始说话」，且旧占位提示已删）、`Voice.kt` 不许 import `android.*` / `androidx.*`、`shouldRetryAsr` 真值表（3 条重试 + 10 条不重试）、兜底预设 2 条互不相同、语音常量与后端上限一致（60 秒 / `audio/mp4` / `wish.m4a`）。（7 条）

## 这里没做 / 留给 B

- 语音播报（TTS）、讲解音频：仍未做。语音**转文字**（ASR）v2 已接：客户端录到 `cacheDir/wish_voice.m4a`（AAC in MP4，最多 60 秒）后传 `POST /api/v1/asr/transcriptions`，由后端统一调云端识别（密钥只在服务端），服务端不长期保存音频，客户端传完就删；后端 `ASR_ENABLED=false` 时返回 `503 ASR_NOT_CONFIGURED`，输入页自动退回「语音输入还没开通，先打字吧」。
- 语音交互取舍：用「点一下开始 / 点一下停」而不是按住说话（手抖按不住）；到 60 秒由 `MediaRecorder.setMaxDuration` 自动停并转写；没有波形、音量条和倒计时数字，只有「正在听您说，最多 60 秒」。
- 录音只在真机上才验得了：文件格式（MP4/AAC → `audio/mp4`）和后端按文件头做的格式校验按代码对齐，但本机没真机/模拟器，**录出来的文件能不能被真实 ASR 服务接受尚未验证**。
- 示例图：`example_image_url` 后端当前恒为 `null`，界面不预留位置。
- 跨进程断点续做只做到「计划级」：重进 App 回首页，点「继续上次没做完的」靠 `GET /api/v1/plans` 找回最新进行中的任务；更细的（比如上次停在任务卡的滚动位置、正在填的备注草稿）不保存。
- 字号档只影响应用内文字，不覆盖系统字号设置；暗色只跟随系统，没有 App 内开关；没有横屏/平板专门布局（单列滚动，宽屏上内容直接拉满）。
- 还没在真机/模拟器上跑过，上表按代码现状写，真机联调后回填。
