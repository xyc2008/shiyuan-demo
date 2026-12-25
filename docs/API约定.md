# 拾愿 Demo · API 约定（v1）

基址：`http://127.0.0.1:8011`，全部 JSON。错误统一为：

```json
{ "error": { "code": "CLARIFICATION_REQUIRED", "message": "还需要您回答一个问题" } }
```

校验失败为 `422 VALIDATION_ERROR`。演示页路径为 `/demo/`。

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
adjustment: PENDING -> ACCEPT | DECLINE | DISMISS
```

## 接口列表

### 愿望

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/wishes` | body `{content(1..500), input_mode:"TEXT"|"VOICE"|"PRESET", client_request_id?}` → `201 Wish`。同 (user, client_request_id) 幂等。`content` 先去掉首尾空白再存，全是空白返回 `422 VALIDATION_ERROR`。 |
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

`suggestion`：`{adjustment_id, trigger_type, score, from_task_id, from_task_title, from_difficulty, to_task_id, to_task_title, to_difficulty, variant_after, message}`。

- 规则（阈值 `score >= 2` 才出建议，触发优先级 `SELF_TOO_HARD > INCOMPLETE_STREAK > HELP_THRESHOLD`）：自评 `TOO_HARD` 得 2 分；同一任务连续 2 次放弃得 2 分；每次 `used_help=true` 记 1 分（按任务累计，封顶 2 分），同一任务累计求助 2 次得 2 分触发 `HELP_THRESHOLD`，单次求助 1 分不出建议。
- `message` 给用户看，客户端据此渲染「换成更简单的《…》」「换一种讲法」「先歇一歇」。
- `ACCEPT`：有 `to_task_id` 则换任务；否则有 `variant_after` 则换讲法（`variant_cursor = variant_after`，展示 `variant_no = variant_after + 1`）；否则 `applied=false`。换任务或换讲法都会把该计划项进行中的旧尝试置 `ABANDONED`、计划项回到 `AVAILABLE`，客户端需重新 `POST /api/v1/attempts` 开新一次（`attempt_no` 递增）；旧 `attempt_id` 再调 `complete` 返回 `409 ATTEMPT_STALE`（换了任务）或 `409 ATTEMPT_NOT_ACTIVE`（只换讲法）。`DECLINE / DISMISS` 不改动任务，也不动尝试。
- 建议只算建议，用户不接受就不改任务（D4）。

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
| GET | `/healthz` | → `{"status":"ok"}` |
| GET | `/api/v1/works` | → `{items:[Work]}`，按完成时间倒序 |
| PATCH | `/api/v1/works/{work_id}` | body `{note?, image_asset_id?}`（只改传了的字段）→ `200 Work`。`note` 去首尾空白，空串存 `null`，上限 300 字；`image_asset_id` 非本人或不存在 `422 ASSET_NOT_FOUND`；非本人作品与不存在一律 `404 WORK_NOT_FOUND`。完成页之后补一句话或补一张照片走这个接口。 |
| POST | `/api/v1/asr/transcriptions` | 语音转文字契约占位。首版未接 ASR（D5），一律返回 `503 ASR_NOT_CONFIGURED`「语音转文字还没开通，请先打字告诉我们」；请求体即使带音频也不落盘。客户端收到该码应引导用户先打字输入。 |
