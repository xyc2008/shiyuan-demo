# 拾愿 Android 端（与 `/demo` 并行推进）

Kotlin + Jetpack Compose 原生工程，只通过 HTTP 调后端接口（`docs/API约定.md`），不直连数据库、不调模型服务（模型密钥只在后端）。

> 当前状态：**已编译通过，未上真机/模拟器**。本机装了 Android SDK platform 34（`../.toolchain/android-sdk`），用 Gradle 8.13 编出 `app/build/outputs/apk/debug/app-debug.apk`（约 8.3 MB）；界面交互和联调还没在真机/模拟器上点过。页面已扩到：首页探活与改服务器地址、愿望输入、确认、追问、候选卡、任务卡、难度确认弹层、完成页、我的作品、出错页；匿名 token 与服务器地址存本地，重启不用重领。

## 命令行编译（本机已验证）

```bash
cd /c/Users/xyc/Desktop/shiyuan-demo/android/ShiyuanApp
export JAVA_HOME="C:\\Program Files\\Java\\jdk-17.0.18"
export ANDROID_HOME="C:\\Users\\xyc\\Desktop\\shiyuan-demo\\.toolchain\\android-sdk"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
./gradlew assembleDebug --no-daemon
# 产物：app/build/outputs/apk/debug/app-debug.apk（约 8.3 MB）
```

`local.properties` 已写好 `sdk.dir`，`gradle/wrapper` 已生成（Gradle 8.13），用 Android Studio 打开可直接同步；换机器时先确认 JDK 17 与 `local.properties` 里的 SDK 路径。

## 打开与运行

1. Android Studio（Ladybug 或更新）→ Open → 选 `android/ShiyuanApp` 目录；JDK 17。
2. 工程已带 `gradle/wrapper`（Gradle 8.13），Studio 直接同步即可；命令行用 `./gradlew assembleDebug`（需先设 `ANDROID_HOME` / 写好 `local.properties`）。
3. 先按根目录 `README.md` 把后端起在 `http://127.0.0.1:8011`。
4. 模拟器直接用默认 `API_BASE = http://10.0.2.2:8011`；真机把 `app/build.gradle.kts` 里的 `API_BASE` 改成电脑局域网 IP（如 `http://192.168.1.8:8011`），并确认手机和电脑同一 Wi-Fi。
5. 首版 `network_security_config.xml` 放开了明文 http，只为局域网联调；上线换 https 时去掉。

## 页面顺序（对应后端状态机）

| 页面 | 调用 | 说明 |
| --- | --- | --- |
| 首页 | `GET /healthz` | 显示「已连接 / 未连接」与当前服务器地址；可「再试一次」重新探活；「改服务器地址」保存后清掉旧 token。首页不领 token。 |
| 许愿输入 | 无 | 大白字输入框 +「下一步，确认一下」；语音入口是占位按钮，点了只弹提示「语音输入还在准备中，先打字吧」。 |
| 确认页（我听到的是这句） | `POST /api/v1/wishes`（首次需要时先 `POST /api/v1/users/anonymous` 领 token） | 把原文再给人看一遍，可以改；点「就这一句，确认」才发愿望。返回 `NEEDS_CLARIFICATION` 进追问页，否则直接进候选卡。 |
| 追问（最多一题） | `POST /api/v1/wishes/{id}/clarifications` | `selected_value` 取 `options[].value` 字符串；也可跳过（`skipped:true`）。 |
| 三张候选卡 | `GET /api/v1/wishes/{id}/recommendations` | 每张显示标题、难度几级、大约多少分钟、推荐理由；`fallback=true` 时提示「还在学，先给通用入门小事」。 |
| 任务卡 | `POST /api/v1/plans` → `GET /api/v1/plans/{id}/current-task` | 显示第几件/共几件、怎么做、做完的样子、手边要有。进页面只拉当前任务，不创建尝试。 |
| 我做好了 | `POST /api/v1/attempts` →（可选 `POST /api/v1/assets`）→ `POST /api/v1/attempts/{id}/complete` | 点按钮才建尝试（同一任务后端幂等复用）；可选一张照片随完成上传（系统选图 `GetContent("image/*")`，≤5 MB，只收 JPG/PNG/WebP）；返回 `next` 是下一张任务卡，`next=null` 进完成页并展示返回的 `work`。 |
| 帮我一下 / 有点难 | `POST /api/v1/attempts/{id}/feedback` | 「帮我一下」发 `{"used_help":true}`（同一任务累计 2 次出 `HELP_THRESHOLD` 建议），「有点难」发 `{"self_rating":"TOO_HARD"}`；返回 `suggestion` 就弹难度确认弹层，没有就留在当前卡。 |
| 先不做了 | `POST /api/v1/attempts/{id}/abandon` | 同一任务连续 2 次放弃出 `INCOMPLETE_STREAK` 建议，有建议同样弹层。 |
| 难度确认弹层 | `POST /api/v1/difficulty-decisions/{adjustment_id}` | 写明「原来做什么 / 换成什么」（或只换讲法），并强调「您同意才会换」：「同意，换一换」=`ACCEPT`、「还是按原来的做」=`DECLINE`、点外面/返回=`DISMISS`。决定后重新拉 `current-task`。 |
| 完成页 | 展示 `complete` 返回的 `work` → `GET /api/v1/assets/{id}/file` | 标题、备注、照片（有 `image_url` 时带 Bearer 取图，`BitmapFactory` 解码，没引图片库）；可去「看看我的作品」或「再许一个愿望」。 |
| 我的作品 | `GET /api/v1/works` → `GET /api/v1/assets/{id}/file` | 按完成时间倒序列出标题、完成日期与照片；没有作品时给空态文案。 |
| 出错页 | 无 | 网络/接口错误不显示英文堆栈，只给中文说明；可「回到刚才那页」或「回首页」。 |

接口字段与错误码以 `docs/API约定.md` 为准；错误响应统一 `{"error":{"code","message"}}`，`ShiyuanApi` 直接把 `message` 抛给界面显示。

- **token 与服务器地址持久化**：存在 `SharedPreferences`（`shiyuan_prefs`：`access_token`、`base_url`），重启 App 不用重新领匿名用户。遇到 `401 INVALID_TOKEN` 会自动重领一次匿名 token 并重试；改服务器地址会清掉旧 token。
- **尝试被后端关掉**：`complete` 返回 `409 ATTEMPT_STALE`（任务已被换掉）或 `409 ATTEMPT_NOT_ACTIVE`（只换了讲法或尝试已不在进行中）时，界面自动清掉旧尝试并重新拉 `current-task`，不会卡在旧卡上。
- **适老化基线**：正文与按钮 19–22sp；主按钮 64dp 高、次按钮 56dp；愿望先给确认页再发；错误一律中文短句；照片限 5 MB。

## 这里没做 / 留给 B

- 语音输入（ASR）、语音播报（TTS）、讲解音频：首版不做（裁决 D5）；语音按钮只占位，点了弹提示。
- 示例图：`example_image_url` 后端当前恒为 `null`，界面不预留位置。
- 作品详情页、跨进程断点续做：重进 App 回首页（token 还在，但不会恢复上次做到哪一件）。
- 大字体/深色模式适配与老年志愿者走查。
- 还没在真机/模拟器上跑过，上表按代码现状写，真机联调后回填。
