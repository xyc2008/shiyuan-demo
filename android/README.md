# 拾愿 Android 端（与 `/demo` 并行推进）

Kotlin + Jetpack Compose 原生工程，只通过 HTTP 调后端接口（`docs/API约定.md`），不直连数据库、不调模型服务（模型密钥只在后端）。

> 当前状态：**已编译通过，未上真机**。本机装了 Android SDK platform 34（`../.toolchain/android-sdk`），用 Gradle 8.13 编出 `app/build/outputs/apk/debug/app-debug.apk`；界面交互和联调还没在真机/模拟器上点过（含这一轮接上的选图上传与作品照片显示）。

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
| 许愿输入 | `POST /api/v1/users/anonymous` → `POST /api/v1/wishes` | 首次进入领匿名 token，存内存，后续请求带 `Authorization: Bearer` |
| 追问（最多一题） | `POST /api/v1/wishes/{id}/clarifications` | `selected_value` 取 `options[].value` 字符串；`skipped:true` 跳过 |
| 三张候选卡 | `GET /api/v1/wishes/{id}/recommendations` | `fallback=true` 时提示“还在学，先给通用入门小事” |
| 任务卡 | `POST /api/v1/plans` → `GET /api/v1/plans/{id}/current-task` | 显示第几件/共几件、怎么做、做完的样子、手边要有 |
| 开始/反馈/放弃 | `POST /api/v1/attempts`、`/feedback`、`/abandon` | 尝试在点按钮时才创建，同一任务后端会幂等复用 |
| 建议卡 | `POST /api/v1/difficulty-decisions/{adjustment_id}` | 只有用户点“听建议”才生效；拒绝则保持原任务 |
| 选照片（可选） | `POST /api/v1/assets`（`multipart/form-data`，字段 `file`） | 系统选图 `GetContent("image/*")`；上传拿到 `asset_id` 再随完成请求带上；上传失败会提示并中止完成 |
| 完成 → 下一件 | `POST /api/v1/attempts/{id}/complete` | body 带 `image_asset_id?`；返回 `next` 即下一张任务卡；`next=null` 进完成页 |
| 完成页 | `GET /api/v1/works` → `GET /api/v1/assets/{id}/file` | 列出作品标题；有 `image_url` 的作品带 Bearer 取图显示（`BitmapFactory` 解码，没引图片库） |

接口字段与错误码以 `docs/API约定.md` 为准；错误响应统一 `{"error":{"code","message"}}`，`ShiyuanApi` 直接把 `message` 抛给界面显示。

## 这里没做 / 留给 B

- 语音入口（ASR）与讲解音频：首版不做（裁决 D5）。
- 作品详情页、我的记录历史、断点续做（目前重进 App 从许愿开始）。
- 大字体/深色模式适配与老年志愿者走查。
