# 拾愿 · 初赛 MVP Demo

给中老年人用的「许一个愿望，陪您一件一件做」的陪伴式小程序 Demo。本仓库是首版可跑通的骨架：FastAPI 后端 + SQLite 演示库 + 适老化单页 `/demo`（初赛演示形态），Android 原生工程并行推进（`android/ShiyuanApp`，见裁决 D9）。v2（`feature/v2`）加了可配置的语音转写（ASR）与轻量任务库后台 `/admin/`；v2.1 补了任务卡朗读、换个例子（换讲法）、并列对照的降级确认卡与难度调整日志/撤销。

- 冲突裁决与统一口径：[docs/冲突裁决与统一口径.md](docs/冲突裁决与统一口径.md)
- 接口契约：[docs/API约定.md](docs/API约定.md)
- v2 迭代说明：[docs/v2-语音与管理端迭代.md](docs/v2-语音与管理端迭代.md)
- v2.1 迭代说明：[docs/v2.1-任务卡与难度闭环迭代.md](docs/v2.1-任务卡与难度闭环迭代.md)
- 数据库：`docs/db/mysql_schema.sql`（上游原样）+ `docs/db/mysql_patches.sql`（Demo 阶段两处补丁）

## 目录

```
shiyuan-demo/
├── .venv/                     虚拟环境（fastapi / uvicorn / sqlalchemy / pymysql / pytest）
├── backend/
│   ├── app/
│   │   ├── main.py            应用入口：异常处理、路由挂载、/demo 与 /admin 静态页、/ 重定向
│   │   ├── config.py          环境变量配置（backend/.env 可覆盖）
│   │   ├── db.py              engine / Session
│   │   ├── models.py          14 张表的 SQLAlchemy 模型（对齐上游 SQL）
│   │   ├── schemas.py         请求/响应模型
│   │   ├── security.py        anonymous token 生成与 HMAC 存储
│   │   ├── deps.py            鉴权依赖（幂等关键约定：DEMO_MODE 固定演示用户）
│   │   ├── errors.py          ApiError -> {"error":{"code","message"}}
│   │   ├── api/               health / users / wishes / plans / attempts / decisions / adjustments / works / assets / asr / admin
│   │   └── services/
│   │       ├── wish_parser.py 愿望解析（规则 + 可选 LLM，追问顺序 experience→has_balcony→daily_minutes）
│   │       ├── llm.py         OpenAI 兼容接口封装（超时/重试/进程内缓存，MockTransport 可测）
│   │       ├── wishes.py      愿望入库、追问、推荐（含 FALLBACK 内容请求）
│   │       ├── matching.py    起点校验 + 计划序列生成
│   │       ├── difficulty.py  难度调整规则（阈值读配置：未完成 2 次 / 求助 / 自评太难）+ 建议载荷（现在/改小后）
│   │       ├── asr.py         语音转写适配层（provider 预设、格式与时长判定、超时重试、不落盘）
│   │       ├── admin.py       管理端：任务维护/审核/归档、内容缺口队列、总览统计
│   │       └── learning.py    计划推进、尝试、完成、放弃、作品、换讲法、调整日志与撤销
│   ├── data/tasks_seed.json   30 条养花种子任务（覆盖 7 个技能点）
│   ├── scripts/seed.py        灌种子（幂等）
│   ├── scripts/reset_demo.py  删库 → 建表 → 灌种子
│   ├── tests/                 90 条 pytest：规则单测 / 愿望接口 / 素材上传 / 六步全流程 / 计划列表与作品补充 / ASR（test_asr.py）/ 管理端（test_admin.py）/ 换讲法（test_api_variants.py）/ 调整日志与撤销（test_api_adjustments.py）
│   ├── uploads/               用户上传的照片（运行时生成，已 gitignore）
│   ├── web/index.html         适老化演示页（/demo/）
│   ├── web/admin/index.html   任务库与内容缺口后台（/admin/，口令走 ADMIN_TOKEN）
│   ├── requirements.txt
│   └── .env.example
├── android/
│   ├── README.md              对接说明：怎么打开、页面顺序、没做完的部分
│   └── ShiyuanApp/            Android Studio 工程（Kotlin + Compose，已编译出 debug APK）
│       ├── settings.gradle.kts  build.gradle.kts  gradle.properties
│       └── app/
│           ├── build.gradle.kts（API_BASE 在这里改）
│           └── src/
│               ├── main/
│               │   ├── AndroidManifest.xml（含 RECORD_AUDIO）
│               │   ├── java/com/shiyuan/app/{MainActivity.kt,ShiyuanApi.kt}
│               │   ├── java/com/shiyuan/app/ui/theme/{Color,Type,Dimens,Theme}.kt（色板/字号倍率/触控尺寸/主题）
│               │   ├── java/com/shiyuan/app/ui/common/{A11y,ScrollHint,TaskGuide,Voice}.kt（读屏语义/滚动提示判据/朗读稿拼装/语音常量与重试判据）
│               │   └── res/{values,xml}
│               └── test/java/com/shiyuan/app/{PaletteContrastTest,ScrollHintTest,TaskGuideTest,VoiceFlowTest}.kt（JVM 单测 26 条）
├── .github/
│   ├── workflows/ci.yml       CI：后端 pytest + Android debug 编译（push/PR 覆盖 develop/main/feature/**）
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── CODEOWNERS
├── tools/hooks/pre-push       本地防误推钩子（git config core.hooksPath tools/hooks 启用）
└── docs/
    ├── 冲突裁决与统一口径.md
    ├── API约定.md
    ├── v2-语音与管理端迭代.md
    ├── v2.1-任务卡与难度闭环迭代.md
    └── db/{mysql_schema.sql,mysql_patches.sql}
```


## 怎么跑

以下命令在 Git Bash 下、`shiyuan-demo/backend` 目录里执行（PowerShell 把 `../.venv/Scripts/python.exe` 换成 `..\.venv\Scripts\python.exe` 即可）。

```bash
cd /c/Users/xyc/Desktop/shiyuan-demo/backend

# 1. 重置演示库（删掉旧 sqlite 文件，重建 14 张表并灌 30 条任务）
../.venv/Scripts/python.exe scripts/reset_demo.py

# 2. 起服务（默认 http://127.0.0.1:8011）
../.venv/Scripts/python.exe -m uvicorn app.main:app --port 8011
```

浏览器打开 <http://127.0.0.1:8011/demo/>（`/` 会自动跳到 `/demo/`），接口文档 <http://127.0.0.1:8011/docs>，管理后台 <http://127.0.0.1:8011/admin/>。

演示页流程：写愿望（可用示例）→ 需要时回答一次追问 → 从 3 张候选卡里选一件 → 做任务（可拍/选一张照片，不拍也行）→ 做完了 / 帮我一下 / 有点难，帮帮我 / 先不做了 → 有建议时选择接受或拒绝 → 接着做下一件 → 我的作品（带照片的作品会显示照片）。页面会把当前计划记在 `localStorage`，刷新后可续做。

可选配置：`cp .env.example .env` 后修改，改完重启后端。`GET /healthz` 的 `features` 会告诉你哪几项开着。

- `LLM_ENABLED=true` + `LLM_API_KEY`（+ 可选 `LLM_BASE_URL`、`LLM_MODEL`、`LLM_TIMEOUT_SECONDS`、`LLM_MAX_RETRIES`）才调真实大模型，默认全走本地规则解析。
- 语音转文字：`ASR_ENABLED=true` + `ASR_PROVIDER`（`siliconflow` / `openai` / `dashscope` / `local` / `custom`，默认 `disabled`）+ `ASR_API_KEY`。密钥只在服务端；录音只在内存里转写，不落盘不写库；超时 30 秒、失败重试 1 次；未开通时接口返回 `503 ASR_NOT_CONFIGURED`，Android 端自动退回文字输入。各 provider 的默认地址与模型见 `backend/.env.example` 注释与 [docs/API约定.md](docs/API约定.md)。
- 管理后台：`ADMIN_TOKEN=<自定义口令>`。打开 `/admin/` 输入口令（存在浏览器 sessionStorage，请求头带 `X-Admin-Token`）；留空则管理接口一律 `503 ADMIN_NOT_CONFIGURED`。口令请自行改成自己的。
- 难度规则分值与阈值：`DIFFICULTY_THRESHOLD_SCORE`、`DIFFICULTY_SELF_TOO_HARD_SCORE`、`DIFFICULTY_INCOMPLETE_STREAK_SCORE`、`DIFFICULTY_HELP_SCORE`、`DIFFICULTY_INCOMPLETE_STREAK_TRIGGER`、`DIFFICULTY_HELP_TRIGGER`（默认 2/2/2/1/2/2，与 v1 一致）。

## 跑测试

```bash
cd /c/Users/xyc/Desktop/shiyuan-demo/backend
../.venv/Scripts/python.exe -m pytest -q      # 90 passed

cd ../android/ShiyuanApp
./gradlew assembleDebug testDebugUnitTest     # BUILD SUCCESSFUL，26 条 JVM 单测
```

后端测试用临时 SQLite 库，不会碰 `shiyuan_demo.db`。

## 分支与协作约定

采用轻量 Git Flow，两条长期分支 + 三类短分支：

| 分支 | 用途 | 规则 |
| --- | --- | --- |
| `main` | 稳定线，随时可演示、可交初赛 | 只接受 `develop` 的合并，节点上打 tag（`v0.1.0` 是首版基线）；不直接在上面写代码 |
| `develop` | 日常集成线 | 所有改动经 PR 合入；保持可跑、测试为绿 |
| `feature/<主题>` | 新功能 | 从 `develop` 拉出，PR 合回 `develop` 后删掉 |
| `fix/<主题>` | 修 bug | 同上 |
| `chore/<主题>` | 工程杂务（依赖、脚本、配置、文档） | 同上 |

例：`feature/voice-input`、`fix/upload-empty-file`、`chore/repo-conventions`。主题用小写短横线，不要用中文和空格。

当前在做的分支：`feature/v2`（语音输入 + 管理后台 + v2.1 任务卡体验与难度闭环，从 `develop` 拉出，PR 合回 `develop`），见 [docs/v2-语音与管理端迭代.md](docs/v2-语音与管理端迭代.md) 与 [docs/v2.1-任务卡与难度闭环迭代.md](docs/v2.1-任务卡与难度闭环迭代.md)。

### 一次改动的流程

```bash
cd /c/Users/xyc/Desktop/shiyuan-demo
git checkout develop && git pull --ff-only
git checkout -b feature/xxx
# 写代码……
cd backend && ../.venv/Scripts/python.exe -m pytest -q
cd .. && git add -A && git commit -m "feat: 一句话说清改了什么"
git push -u origin feature/xxx
# 到 GitHub 开 PR：base 选 develop，review 通过后 Squash and merge，再删掉这个分支
git checkout develop && git pull --ff-only
git branch -d feature/xxx
```

### 提交信息

`feat: / fix: / chore: / docs: / test: / refactor: ` + 中文一句话（例如 `fix: 上传失败时中止本次完成`）。一个提交只做一件事。

### 合并前检查

- 后端：`cd backend && ../.venv/Scripts/python.exe -m pytest -q` 全绿。
- Android：`cd android/ShiyuanApp && ./gradlew assembleDebug testDebugUnitTest` 通过（改了 `android/` 才需要）。
- 不动 `.venv/`、`.toolchain/`、`local.properties`、`backend/.env`、`*.db`、上传目录，这些都在 `.gitignore` 里。

### 发布节点

```bash
git checkout main && git merge --ff-only develop && git push origin main
git checkout develop
git tag -a v0.2.0 -m "一句话说明这一版多了什么" && git push origin v0.2.0
```

版本号按 `v主.次.修`：能演示的新能力加「次」，小修补「修」。初赛提交（2027-01-08）前把 `develop` 合进 `main` 并打最终 tag。

### 文件层面的约定

- `.gitattributes` 钉住换行符：仓库里一律 LF，`gradlew.bat` 保持 CRLF，二进制文件不参与转换。Windows 上 `core.autocrlf=true` 也不会把 `gradlew` 提交成 CRLF。
- `.editorconfig` 是编辑器格式约定（UTF-8、LF、4 空格缩进、JSON/YAML 2 空格），VS Code / Android Studio / IDEA 会自动识别。

### 仓库设置现状

本仓库已设为 GitHub **公开仓**（public）。目前 `main` 和 `develop` 都还没有开分支保护（2026-12 查接口为 404）：`main` 只从 `develop` 合并、不在 `main` 上直接写，靠人守 + 本地 `tools/hooks/pre-push` 钩子拦一手。公开仓已可在 `Settings → Branches` 免费用规则保护 `main` 和 `develop`，要开的话建议：

- Require a pull request before merging（`main` 可要求至少 1 个 approve）
- Block force pushes
- 禁止直接删除 `main`

### 组内一起开发（邀请与上手）

**邀请成员**：仓库是公开仓，任何有 GitHub 账号的人都能 clone 和提 PR；要直接推分支，维护者在 `Settings → Collaborators → Add people` 输入对方 GitHub 用户名，权限保持 Write。有新成员后把他的账号补进 `.github/CODEOWNERS`，改到对应目录会自动请求 review。

**已经配好的仓库设置**（`Settings → General → Pull Requests`）：只允许 Squash merge、合并后自动删掉 PR 分支。网页合 PR 直接点「Squash and merge」即可。任务用 **Issues** 排：issue 写清要做什么，PR 描述里写 `Closes #编号`，合并后自动关闭。

**每次 push 后的自动检查**：`CI`（`.github/workflows/ci.yml`）在 PR 上跑两个 job —— 后端 `pytest` 和 Android `gradlew assembleDebug`（含 JVM 单测），两个都绿再合。触发分支：`develop`、`main` 和 `feature/**`。公开仓标准 runner 不扣分钟数，但也不要频繁推空提交。PR 模板在 `.github/PULL_REQUEST_TEMPLATE.md`，开 PR 时自动填好。

**本地防误推钩子**：`tools/hooks/pre-push` 拦住直接推 `main`，以及删除/强推 `develop`（发布时确实要推 main 加前缀 `SHIYUAN_ALLOW_MAIN_PUSH=1`）。钩子不入 git 配置，每个 clone 要跑一次 `git config core.hooksPath tools/hooks`。它只是防手滑，不是强制手段。

**新成员克隆与搭环境**（需要 Git、Python 3.13、JDK 17；Android SDK 见 [android/README.md](android/README.md)）：

```bash
git clone https://github.com/xyc2008/shiyuan-demo.git
cd shiyuan-demo
git config core.hooksPath tools/hooks                                  # 启用防误推钩子，每台电脑一次
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r backend/requirements.txt    # Linux/macOS 用 .venv/bin/python
cd backend
../.venv/Scripts/python.exe scripts/reset_demo.py
../.venv/Scripts/python.exe -m pytest -q                               # 应 90 passed
```

公开仓直接 HTTPS clone 即可；要推代码的先把凭据配好（Git Credential Manager 会弹浏览器登录），或先配 SSH key 改用 `git@github.com:xyc2008/shiyuan-demo.git`。之后按上文「分支与协作约定」拉分支干活。

## 本地工具链（`.toolchain/`，不入库）

本机没有全局的 Android SDK / MySQL，为了能真编译 App、真建 MySQL 表，把需要的工具放在工程自有的 `.toolchain/` 下（已加进 `.gitignore`，约 1.8G，别拷进仓库）：

- `.toolchain/android-sdk`：Android SDK（`cmdline-tools`、`platform-tools`、`build-tools/34.0.0`、`platforms/android-34`）。`android/ShiyuanApp/local.properties` 已指向它。
- `.toolchain/mysql-8.0.44-winx64` + `mysql.ini` + `mysql-data`：MySQL 8.0.44 解压版，端口 **3307**（避开本机 3306），`root` 空密码，数据目录 `mysql-data`。
- 编译用的 Gradle 8.13 直接复用本机 `~/.gradle/wrapper/dists/gradle-8.13-bin/...`，没有另存。

起 MySQL（Git Bash）：

```bash
cd /c/Users/xyc/Desktop/shiyuan-demo/.toolchain
./mysql-8.0.44-winx64/bin/mysqld.exe --defaults-file="C:/Users/xyc/Desktop/shiyuan-demo/.toolchain/mysql.ini" --console

# 另一个窗口：建库 + 建表 + 补丁 + 种子
./mysql-8.0.44-winx64/bin/mysql.exe -h127.0.0.1 -P3307 -uroot -e "CREATE DATABASE IF NOT EXISTS shiyuan CHARACTER SET utf8mb4"
./mysql-8.0.44-winx64/bin/mysql.exe -h127.0.0.1 -P3307 -uroot shiyuan < ../docs/db/mysql_schema.sql
./mysql-8.0.44-winx64/bin/mysql.exe -h127.0.0.1 -P3307 -uroot shiyuan < ../docs/db/mysql_patches.sql
```

后端连 MySQL 只需换 `DATABASE_URL`（`db.py` 会自动加 `utf8mb4` 与 `SET time_zone = '+00:00'`）：

```bash
cd /c/Users/xyc/Desktop/shiyuan-demo/backend
export DATABASE_URL="mysql+pymysql://root@127.0.0.1:3307/shiyuan?charset=utf8mb4"
../.venv/Scripts/python.exe scripts/seed.py
```

## 当前范围（与上游文档的差异已裁决）

- 愿望输入：文字与语音两条路。首版只有 TEXT；v2 起 Android 端有语音输入（点一下开始 / 再点一下停、录音前告知同意、60 秒上限、转写后可编辑确认、最多重试一次、失败给两条常见愿望兜底），后端 ASR 适配层按 `ASR_PROVIDER` 配置，默认关闭（`disabled`），未开通时退回文字输入（D5）。v2.1 起 Android 任务卡支持系统本地朗读（`TextToSpeech`，不联网、不花钱；系统没中文语音包时提示「这台手机暂时不能朗读」）；讲解音频与示例图仍不做（D5、D6）。
- 作品照片：做任务时可拍或选一张照片随完成上传（`POST /api/v1/assets`），完成页与我的作品会显示；上传失败会提示并中止本次完成。
- 难度建议只算「建议」，`PENDING` 必须由用户 ACCEPT 才生效（D4）；分值与阈值可用环境变量调整，默认值同 v1。v2.1 起建议载荷带「现在这一步 / 改小后这一步」的文案与难度（`from_action_text`、`from_explanation_text`、`to_action_text`、`variant_explanation_after`），Android 降级确认卡并列展示；另有 `POST /api/v1/plans/{plan_id}/current-task/next-variant`（换个例子，不关闭进行中尝试）与 `GET /api/v1/difficulty-adjustments` + `POST /api/v1/difficulty-adjustments/{adjustment_id}/undo`（调整日志与撤销：只写 `reverted_at`、不改 `decision`，撤销会关闭进行中尝试、计数保持清零）。
- 管理后台：`/admin/` 轻量 Web 页 + `/api/v1/admin/*` 接口，支持任务录入、编辑、提交审核、审核通过/驳回、归档，以及内容缺口队列的状态维护；口令 `ADMIN_TOKEN`，未设置时接口 `503 ADMIN_NOT_CONFIGURED`。管理端未新增数据表。
- 客户端：`/demo/` 单页是初赛演示形态（文字流程）；Android 原生工程 `android/ShiyuanApp` 并行推进，已用 Gradle 8.13 + Android SDK platform 34 编出 debug APK（尚未在真机/模拟器上跑过）。目前包含：首页探活（「继续上次没做完的」靠 `GET /api/v1/plans`）与设置页（字号三档 / 改服务器地址 / 清空本机数据）、愿望输入（语音 + 文字）→ 转写确认页 / 语音失败兜底页 → 确认 → 追问 → 候选卡 → 任务卡（可「听一遍 / 再听一遍」、可「换个例子」换讲法；难度确认弹层并列「现在这一步」与「改小后这一步」，按钮「同意，降一级」/「同意，换讲法」/「先不降」）→ 完成页 / 我的作品（按日期分组，可补一句话或照片，走 `PATCH /api/v1/works/{id}`）、出错兜底页；匿名 token、服务器地址、字号与语音告知同意持久化（`SharedPreferences`）；「帮我一下」与「有点难」分开上报；遇到 `ATTEMPT_STALE` / `ATTEMPT_NOT_ACTIVE` 自动回到当前任务；适老化色板/64–72dp 触控目标/亮暗双主题/读屏语义有 JVM 单测守着。接入说明见 [android/README.md](android/README.md)。
- MySQL 8 是部署目标（已确认按 MySQL 8 落地），Demo 用 SQLite 跑；`mysql_schema.sql` + `mysql_patches.sql` 已在本机 MySQL 8.0.44 上实建 14 张表，后端用 MySQL 连接串跑通全流程（v2、v2.1 均未新增表/列；v2 与 v2.1 都未重跑 MySQL）。
- 提交节点：2027-01-08（D10）。
