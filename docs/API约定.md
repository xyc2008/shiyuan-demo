# 拾愿 Demo · API 约定（v2.1）

基址：`http://127.0.0.1:8011`，全部 JSON。错误统一为：

```json
{ "error": { "code": "CLARIFICATION_REQUIRED", "message": "还需要您回答一个问题" } }
```

校验失败为 `422 VALIDATION_ERROR`。演示页路径为 `/demo/`，管理后台为 `/admin/`（见文末「管理端」）。

## 鉴权

- `POST /api/v1/users/anonymous` → `201 { "user_id", "access_token" }`，token 只返回一次。
- 之后每个请求带 `Authorization: Bearer <access_token>`。
- `DEMO_MODE=true`（默认）时，未带 token 的请求落到固定演示用户 `demo-token`；`DEMO_MODE=false` 时无 token 返回 `401 TOKEN_REQUIRED`。
- 访问别人的资源一律 `404`（不泄露存在性）。

## 状态机

```
wish:   NEEDS_CLARIFICATION -> STRUCTURED -> PLANNED
                               STRUCTURED -> FALLBACK_REQUIRED -> PLANNED   （兴趣超出内容范围时）
plan:   ACTIVE -> COMPLETED
plan_item: LOCKED -> AVAILABLE -> IN_PROGRESS -> COMPLETED
attempt: IN_PROGRESS -> COMPLETED | ABANDONED
adjustment: PENDING -> ACCEPT | DECLINE | DISMISS   （撤销是另一回事：不改 decision，只写 reverted_at）
```

## 接口列表

### 愿望

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/wishes` | body `{content(1..500), input_mode:"TEXT"|"VOICE"|"PRESET", client_request_id?, preset_id?}` → `201 Wish`。同 (user, client_request_id) 幂等。`content` 先去掉首尾空白再存，全是空白返回 `422 VALIDATION_ERROR`。`preset_id`（≤64 字符）仅在 `input_mode=PRESET` 时有意义，如语音失败兜底的两条常见愿望 `preset_garden_1` / `preset_garden_2`。 |
| POST | `/api/v1/wishes/{wish_id}/clarifications` | body `{selected_value?}` 或 `{skipped:true}` → `200 Wish`。重复调用幂等；选项非法 `422 INVALID_OPTION`；未在追问中 `409 NO_PENDING_CLARIFICATION`。 |
| GET | `/api/v1/wishes/{wish_id}/recommendations` | → `200 {wish_id, goal, interest, fallback, content_request_id, candidates[]}`。未答完追问 `409 CLARIFICATION_REQUIRED`。 |

`Wish` 结构：

```json
{
  "wish_id": "…", "status": "NEEDS_CLARIFICATION|STRUCTURED|FALLBACK_REQUIRED|PLANNED",
  "raw_text": "…", "goal": "…", "interest": "gardening",
  "experience": "beginner|intermediate|advanced|null",
  "constraints": { "has_balcony": true, "daily_minutes": 30 },
  "clarification": { "id": "…", "field_name": "experience", "question_text": "…",
                     "options": [ { "value": "beginner", "label": "…" } ] },
  "prompt_version": "wish-parse-v1", "last_error_code": null, "created_at": "…"
}
```

- 追问只问一次，顺序 `experience → has_balcony → daily_minutes`；回答（或跳过）后愿望即 `STRUCTURED`，此后再调用返回 `200` 同一份 Wish（幂等）。`selected_value` 一律取 `clarification.options[].value` 的字符串（如 `"beginner"` / `"true"` / `"30"`），不是布尔或数字。追问文案按兴趣给：`interest="gardening"` 用园艺口径，其他兴趣用通用问法（如 `experience` 问「您以前做过类似的事吗？」），`options[].value` 不变。
- 候选 `candidates[]`：`{task_id, code, title, skill_point, difficulty, min_minutes, requires_balcony, reason}`，固定 3 条。
- `fallback=true` 表示兴趣超出当前内容范围（如书法）：返回通用入门任务，同时在 `content_requests` 落一条记录，`content_request_id` 为它。
- `has_balcony=null` 不按阳台筛选；`daily_minutes=null` 按 15 分钟处理。
- 起始任务难度上限：beginner 2 / intermediate 3 / advanced 4。
- 所有时间字段（`created_at` / `started_at` / `completed_at`）均为 UTC 的 ISO-8601 字符串，以 `Z` 结尾。

### 计划

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/plans` | → `200 {items:[{plan_id, wish_id, status, total_items, completed_items, current_plan_item_id, current_task_title, created_at, completed_at}]}`，按 `created_at` 倒序，只列本人计划（断点续做用）。 |
| POST | `/api/v1/plans` | body `{wish_id, start_task_id}` → `201 {plan_id, wish_id, status, start_task_id, total_items, current_plan_item_id}`。同一 wish 重复调用返回旧计划（幂等）。起点校验：`404 TASK_NOT_FOUND` / `422 TASK_NOT_APPROVED`（未审核）/ `422 TASK_NOT_START`（有前置任务）/ `422 TASK_NOT_IN_WISH`（兴趣对不上；`FALLBACK_REQUIRED` 的愿望允许起它的 3 个回退候选）；未 STRUCTURED `409 CLARIFICATION_REQUIRED`。 |
| GET | `/api/v1/plans/{plan_id}/current-task` | → `200 {plan_id, plan_item_id, position, item_status, total_items, completed_items, task}`；全部完成 `409 PLAN_COMPLETED`。 |
| POST | `/api/v1/plans/{plan_id}/current-task/next-variant` | → `200 {changed, current_task}`。不换任务，只把当前任务卡换到下一种讲法（`variant_cursor` 前进，`variant_no` 递增）；`current_task` 与 `GET current-task` 同结构。已是最后一种讲法 `changed=false`，`current_task` 原样。进行中的尝试不受影响（`POST /api/v1/attempts` 仍复用同一个 `attempt_id`）。错误：无当前任务 / 计划已完成 `409 PLAN_COMPLETED`；当前任务已完成 `409 TASK_ALREADY_COMPLETED`；跨用户 / 不存在 `404 PLAN_NOT_FOUND`。 |

`task`（任务卡）：`{task_id, code, title, skill_point, action_text, criteria_text, materials[], difficulty, min_minutes, variant_no, explanation_text, example_image_url, audio_url}`。首版暂无示例图与讲解音频素材，`example_image_url`、`audio_url` 当前为 `null`（有素材时与作品图同走 `/api/v1/assets/{id}/file`）；`variant_no > 1` 表示换了一种讲法。

### 练习

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/attempts` | body `{plan_item_id}` → `201 {attempt_id, plan_item_id, task_id, attempt_no, status, started_at}`。当前任务已有 IN_PROGRESS 尝试则复用（幂等，换讲法也复用，`attempt_no` 不变）；当前任务换成了另一个 `task_id` 则旧尝试置 `ABANDONED`、新开一次且 `attempt_no` 递增。`LOCKED → 409 TASK_LOCKED`；`COMPLETED → 409 TASK_ALREADY_COMPLETED`。 |
| POST | `/api/v1/attempts/{attempt_id}/complete` | body `{self_rating?:"TOO_HARD"|"JUST_RIGHT", note?, image_asset_id?}` → `200 {learning_record_id, attempt_id, work, plan_status, next}`。重复调用返回同一份作品与记录；`next` 为 null 表示计划完成。尝试对应的任务已被换掉返回 `409 ATTEMPT_STALE`；尝试已不在进行中（含只换了讲法）返回 `409 ATTEMPT_NOT_ACTIVE`；客户端遇到这两种应重新拉 `current-task`。 |
| POST | `/api/v1/attempts/{attempt_id}/feedback` | body `{self_rating?, used_help:bool}` → `200 {attempt_id, plan_item_id, suggestion|null}`。仅 IN_PROGRESS，否则 `409 ATTEMPT_NOT_ACTIVE`。`used_help:true` 可单独发（不传 `self_rating`）。 |
| POST | `/api/v1/attempts/{attempt_id}/abandon` | → `200 {attempt_id, plan_item_id, consecutive_incomplete_count, suggestion|null}`。 |

`work`：`{work_id, plan_item_id, task_id, title, completed_at, note, image_asset_id, image_url}`。`image_url` 为 `/api/v1/assets/{image_asset_id}/file`（没传照片时两个字段均为 `null`）。

### 难度建议

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/difficulty-decisions/{adjustment_id}` | body `{decision:"ACCEPT"|"DECLINE"|"DISMISS"}` → `200 {adjustment_id, decision, applied, current_task}`。仅 PENDING 时生效；重复调用幂等返回原决定。 |

`suggestion`：`{adjustment_id, trigger_type, score, from_task_id, from_task_title, from_difficulty, from_action_text, from_explanation_text, to_task_id, to_task_title, to_difficulty, to_action_text, variant_after, variant_explanation_after, message}`。

- 规则（默认阈值 `score >= 2` 才出建议，触发优先级 `SELF_TOO_HARD > INCOMPLETE_STREAK > HELP_THRESHOLD`）：自评 `TOO_HARD` 得 2 分；同一任务连续 2 次放弃得 2 分；每次 `used_help=true` 记 1 分（按任务累计，封顶 2 分），同一任务累计求助 2 次得 2 分触发 `HELP_THRESHOLD`，单次求助 1 分不出建议。v2 起分值/阈值可用环境变量覆盖：`DIFFICULTY_THRESHOLD_SCORE`、`DIFFICULTY_SELF_TOO_HARD_SCORE`、`DIFFICULTY_INCOMPLETE_STREAK_SCORE`、`DIFFICULTY_HELP_SCORE`、`DIFFICULTY_INCOMPLETE_STREAK_TRIGGER`、`DIFFICULTY_HELP_TRIGGER`（默认 2/2/2/1/2/2，见 `backend/.env.example`）。
- `message` 给用户看，客户端据此渲染「换成更简单的《…》」「换一种讲法」「先歇一歇」。
- 载荷口径（v2.1）：`from_*` 是用户现在看到的这一步（`from_action_text` 当前任务的动作，`from_explanation_text` 当前讲法的讲解）；`to_*` / `variant_explanation_after` 是接受后要看的（换任务分支给 `to_task_title` / `to_difficulty` / `to_action_text`；纯换讲法分支给 `variant_explanation_after`；先歇一歇三者皆 `null`）。Android 降级确认卡按此并列「现在这一步」与「改小后这一步」。
- `ACCEPT`：有 `to_task_id` 则换任务；否则有 `variant_after` 则换讲法（`variant_cursor = variant_after`，展示 `variant_no = variant_after + 1`）；否则 `applied=false`。换任务或换讲法都会把该计划项进行中的旧尝试置 `ABANDONED`、计划项回到 `AVAILABLE`，客户端需重新 `POST /api/v1/attempts` 开新一次（`attempt_no` 递增）；旧 `attempt_id` 再调 `complete` 返回 `409 ATTEMPT_STALE`（换了任务）或 `409 ATTEMPT_NOT_ACTIVE`（只换讲法）。`DECLINE / DISMISS` 不改动任务，也不动尝试。
- 建议只算建议，用户不接受就不改任务（D4）。

### 难度日志与撤销

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/difficulty-adjustments` | 查询参数 `plan_id?` → `200 {items:[Adjustment], total}`，只列本人的调整记录，按 `created_at desc, id desc`。不带 `plan_id` 列全部；不是本人的或不存在 `plan_id` 返回空列表（不报 404）。 |
| POST | `/api/v1/difficulty-adjustments/{adjustment_id}/undo` | 撤销一条已采纳的难度调整 → `200 {adjustment_id, reverted_at, current_task}`（`current_task` 为 `TaskCard` 或 `null`）。 |

`Adjustment`：`{adjustment_id, plan_id, plan_item_id, trigger_type, score, from_task_id, from_task_title, from_difficulty, to_task_id, to_task_title, to_difficulty, variant_before, variant_after, decision, can_undo, undo_block_reason, created_at, decided_at, reverted_at}`（时间均为 UTC、`Z` 结尾）。

- 只写 `reverted_at`，不改 `decision`（`decision` 是用户当时的选择，撤销是另一件事）。
- 可撤销条件（全部满足时 `can_undo=true`、`undo_block_reason=null`）：该条已是 `ACCEPT`、尚未撤销过、计划项未 `COMPLETED`，且当前状态仍是这条调整的结果（换上任务时 `current_task_id == to_task_id`；纯换讲法时 `variant_cursor == variant_after`）。否则 `can_undo=false`，`undo_block_reason` 给中文原因（「这条建议还没有处理，不用撤销」「这条建议当时没有采纳，不用撤销」「这条调整已经撤销过了」「这个任务已经完成了，不能再改回去」「后面的操作已经把任务换过了，这条调整不能单独撤销」「后面的操作已经换过讲法了，这条调整不能单独撤销」「这条建议当时没有改动任务」）。
- 撤销效果：换任务的 `current_task_id` 回到 `from_task_id`；`variant_cursor` 一律回到 `variant_before`（`null` 按 0）。同时关闭该计划项进行中的尝试（置 `ABANDONED`、计划项回到 `AVAILABLE`），之后 `POST /api/v1/attempts` 重开一次（`attempt_no` 递增），旧 `attempt_id` 再 `complete` 返回 `409 ATTEMPT_STALE`（任务不同）或 `409 ATTEMPT_NOT_ACTIVE`（同一任务）。难度计数保持清零，不反填调整前的分值。
- 错误：不存在 / 别人的 `404 ADJUSTMENT_NOT_FOUND`（「没有找到这条建议」）；不满足可撤销条件 `409 ADJUSTMENT_NOT_REVERTIBLE`（`message` 为上列中文原因）。

### 素材（照片）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/assets` | `multipart/form-data`，字段名 `file` → `201 {asset_id, url, mime_type, size_bytes}`；`url` 即 `/api/v1/assets/{asset_id}/file`。 |
| GET | `/api/v1/assets/{asset_id}/file` | 需 Bearer，返回图片二进制，`Cache-Control: private, max-age=3600`。 |

- 只收照片：按文件头判定 JPEG / PNG / WebP，不看文件名与客户端 `Content-Type`。
- 上限 5 MB（`MAX_UPLOAD_BYTES` 可调），落盘 `backend/uploads/`（`UPLOAD_DIR` 可调）。
- 错误：空文件 `422 EMPTY_FILE`；不是 JPG/PNG/WebP `422 UNSUPPORTED_MEDIA_TYPE`；超过 5 MB `413 FILE_TOO_LARGE`；鉴权同全局（`DEMO_MODE=true` 默认未带 token 时走下固定演示用户，`DEMO_MODE=false` 时 `401 TOKEN_REQUIRED`）。
- 归属：上传时记 `owner_user_id`；取图只允许本人，非本人与不存在一律 `404 ASSET_NOT_FOUND`（不泄露存在性）。
- 作品图：先 `POST /api/v1/assets` 拿 `asset_id`，再在 `POST /api/v1/attempts/{id}/complete` 带 `image_asset_id`；返回的 `work.image_url` 与 `GET /api/v1/works` 每项里的 `image_url` 都指向上面的取图接口，客户端带 Bearer 取图。

### 其他

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/healthz` | → `{"status":"ok","features":{"asr":bool,"llm":bool,"admin":bool}}`。`asr` = `ASR_ENABLED=true` 且 provider 不是 disabled 且（云端 provider 配了 `ASR_API_KEY` 或本地 provider 有 base_url/model）；`llm` = `LLM_ENABLED=true` 且有 `LLM_API_KEY`；`admin` = `ADMIN_TOKEN` 非空。客户端据此决定是否显示语音入口。 |
| GET | `/api/v1/works` | → `{items:[Work]}`，按完成时间倒序 |
| PATCH | `/api/v1/works/{work_id}` | body `{note?, image_asset_id?}`（只改传了的字段）→ `200 Work`。`note` 去首尾空白，空串存 `null`，上限 300 字；`image_asset_id` 非本人或不存在 `422 ASSET_NOT_FOUND`；非本人作品与不存在一律 `404 WORK_NOT_FOUND`。完成页之后补一句话或补一张照片走这个接口。 |

### 语音转写（ASR）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/asr/transcriptions` | `multipart/form-data`，字段名 `file`，鉴权同全局（需 Bearer）→ `200 {text, provider, model}`。 |

- 录音只用于本次转写：**服务端不落盘、不写库**，转完即弃；密钥只在服务端（`ASR_API_KEY`），App 只认这一个入口。
- 格式按文件头判定（不看文件名与客户端 `Content-Type`）：WAV / M4A(MP4) / 3GP / MP3 / OGG / AMR / WebM。
- 上限：单次 2 MB（`ASR_MAX_BYTES`）、最长 60 秒（`ASR_MAX_SECONDS`；WAV 读文件头精确判，M4A 等格式由客户端限时）。
- 云端调用超时 30 秒（`ASR_TIMEOUT_SECONDS`），超时 / 429 / 5xx 自动重试 1 次（`ASR_MAX_RETRIES`）。
- `ASR_PROVIDER` 预设：`siliconflow` / `openai` / `dashscope` / `local` / `custom` / `disabled`（默认）；`ASR_BASE_URL`、`ASR_MODEL` 留空时取预设，也可手动覆盖。对应默认模型见 `backend/.env.example`。
- 未开通（`ASR_ENABLED=false`、`ASR_PROVIDER=disabled` 或缺 key/模型）：一律 `503 ASR_NOT_CONFIGURED`「语音转文字还没开通，请先打字告诉我们」。

| 状态码 | 错误码 | 含义 |
| --- | --- | --- |
| 503 | `ASR_NOT_CONFIGURED` | 未开通，提示用户先打字 |
| 422 | `ASR_EMPTY_FILE` | 没收到音频或空文件 |
| 413 | `ASR_FILE_TOO_LARGE` | 超过 2 MB |
| 422 | `ASR_UNSUPPORTED_FORMAT` | 文件头不是支持的音频格式 |
| 422 | `ASR_AUDIO_TOO_LONG` | WAV 时长超过 60 秒 |
| 422 | `ASR_EMPTY_TRANSCRIPT` | 云端返回空文本，文案「没听清，请再说一次」 |
| 502 | `ASR_FAILED` | 云端不可用（超时/网络/HTTP 错误），文案「没听清，请再说一次」 |

- 客户端约定（Android）：首次录音前先弹告知并取得同意（只用于转文字、转完不留在服务器上），同意后才上传；录音上限 60 秒；转写结果进可编辑确认页（「就是这样」下一步 / 「再说一次」重录）；失败时最多自动重试一次，仍失败给 2 条常见愿望（`preset_garden_1` / `preset_garden_2`）点选兜底。

### 管理端（`/api/v1/admin`）

任务库与内容缺口队列的轻量 Web 后台，页面在 `/admin/`（口令存在浏览器 sessionStorage，请求头带 `X-Admin-Token`）。

- 鉴权：`X-Admin-Token: <ADMIN_TOKEN>` 或 `Authorization: Bearer <ADMIN_TOKEN>`，服务端用常量时间比较。`ADMIN_TOKEN` 为空 → `503 ADMIN_NOT_CONFIGURED`；没带或口令不对 → `403 ADMIN_FORBIDDEN`。
- 任务状态流转：`DRAFT | REJECTED --submit--> IN_REVIEW --review--> APPROVED | REJECTED`；`submit` 仅接受 `DRAFT | REJECTED`；`review` 仅接受 `IN_REVIEW`（`decision: "APPROVE" | "REJECT"`，可选 `note` ≤500 字；重新提交会清空 `review_note`）；任意状态 `archive` 后为 `ARCHIVED`，`ARCHIVED` 不能再提交。非法流转 `409 INVALID_STATUS_TRANSITION`。
- 版本号：新建 `content_version=1`；`PATCH` 只有在字段真的变了才 `+1`（空 body 不变）。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/admin/tasks` | 查询参数 `status?`、`q?`、`limit∈[1,200]`（默认 50）、`offset≥0` → `{items:[AdminTask], total}` |
| POST | `/api/v1/admin/tasks` | body `{code, title, interest, skill_point, action_text, criteria_text, difficulty(1..5), min_minutes(1..60), materials?[], requires_balcony?=false, sort_order?=0, easier_task_id?, variants?[]}` → `201 AdminTask`，初始 `DRAFT`。`variants` 省略时自动建一条 `variant_no=1, is_primary=true, explanation_text=action_text`。`code` 重复 `409 TASK_CODE_EXISTS`。 |
| PATCH | `/api/v1/admin/tasks/{task_id}` | 只改传了的字段，字段不可为 `null`（传 `null` 且非清空语义 → `422 INVALID_FIELD`；`easier_task_id` 可显式传 `null` 清空）。`variants` 传了就整体替换，`variant_no` 不能重复。 |
| POST | `/api/v1/admin/tasks/{task_id}/submit` | `DRAFT|REJECTED → IN_REVIEW`，写 `submitted_at` |
| POST | `/api/v1/admin/tasks/{task_id}/review` | body `{decision:"APPROVE"|"REJECT", note?}` → `APPROVED` / `REJECTED`，写 `reviewed_at`、`review_note`（去首尾空白，空串存 `null`） |
| POST | `/api/v1/admin/tasks/{task_id}/archive` | 任意状态 → `ARCHIVED` |
| GET | `/api/v1/admin/content-requests` | 查询参数 `status?`（`OPEN|IN_REVIEW|PLANNED|CLOSED`）→ `{items:[ContentRequest], total}` |
| PATCH | `/api/v1/admin/content-requests/{request_id}` | body `{status:"OPEN"|"IN_REVIEW"|"PLANNED"|"CLOSED"}` → `ContentRequest`（内容缺口队列的状态维护） |
| GET | `/api/v1/admin/stats` | `{tasks:{按状态计数}, content_requests:{按状态计数}, wishes:{total, by_status, by_interest, by_error_code}, users, plans, works, attempts, learning_records}` |

`AdminTask`：`{id, code, title, interest, skill_point, action_text, criteria_text, materials[], difficulty, min_minutes, requires_balcony, sort_order, status, content_version, easier_task_id, review_note, submitted_at, reviewed_at, created_at, updated_at, variant_count}`。
`ContentRequest`：`{id, wish_id, goal_snapshot, interest, reason, status, created_at, updated_at}`（`reason` 如 `OUT_OF_SCOPE`）。

- 管理端错误码：`404 TASK_NOT_FOUND`、`409 TASK_CODE_EXISTS`、`409 INVALID_STATUS_TRANSITION`、`422 INVALID_FIELD`（受控字段取值非法，如 `interest` / `skill_point` 不在允许集合、`variants` 的 `variant_no` 重复、自引用 `easier_task_id`）、`422 TASK_REF_NOT_FOUND`（`easier_task_id` 指向不存在的任务）、`404 CONTENT_REQUEST_NOT_FOUND`。管理端未新增数据表，直接读写 14 张表里的任务与内容缺口记录。
