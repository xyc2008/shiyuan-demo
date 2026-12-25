-- 拾愿（Shiyuan）初赛 MVP 数据库设计
-- 目标数据库：MySQL 8.0.16+
-- 约定：
--   1. 所有时间字段均为 UTC，应用连接建立后执行 SET time_zone = '+00:00'。
--   2. 业务主键使用应用生成的 UUID（36 位字符串）；本文件不依赖 MySQL 自动生成 UUID。
--   3. 任务内容在 APPROVED 后不可直接修改；纠错通过新建任务并归档旧任务完成。
--   4. 作品默认私有，本设计不包含公开分享字段。
--   5. 所有枚举同时由应用层 Pydantic/SQLAlchemy 校验，CHECK 约束作为第二道保护。

SET NAMES utf8mb4;
SET time_zone = '+00:00';

CREATE TABLE users (
    id CHAR(36) NOT NULL,
    access_token_hash CHAR(64) NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    last_seen_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uk_users_access_token_hash (access_token_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='匿名用户；客户端只保存访问令牌，服务端只保存 HMAC-SHA256 摘要';

CREATE TABLE assets (
    id CHAR(36) NOT NULL,
    kind VARCHAR(16) NOT NULL,
    storage_key VARCHAR(255) NOT NULL,
    mime_type VARCHAR(64) NOT NULL,
    size_bytes BIGINT NOT NULL,
    sha256 CHAR(64) NOT NULL,
    width INT NULL,
    height INT NULL,
    duration_ms INT NULL,
    owner_user_id CHAR(36) NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uk_assets_storage_key (storage_key),
    KEY idx_assets_owner (owner_user_id),
    CONSTRAINT fk_assets_owner FOREIGN KEY (owner_user_id) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT chk_assets_kind CHECK (kind IN ('IMAGE', 'AUDIO')),
    CONSTRAINT chk_assets_size CHECK (size_bytes > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='受控媒体对象；任务素材 owner_user_id 为空，作品图片归属上传用户';

CREATE TABLE wishes (
    id CHAR(36) NOT NULL,
    user_id CHAR(36) NOT NULL,
    raw_text TEXT NOT NULL,
    input_mode VARCHAR(16) NOT NULL,
    status VARCHAR(32) NOT NULL,
    goal VARCHAR(255) NULL,
    interest VARCHAR(32) NULL,
    experience VARCHAR(16) NULL,
    constraints_json JSON NULL,
    preset_id VARCHAR(64) NULL,
    clarification_count TINYINT UNSIGNED NOT NULL DEFAULT 0,
    parse_attempts TINYINT UNSIGNED NOT NULL DEFAULT 0,
    prompt_version VARCHAR(64) NULL,
    last_error_code VARCHAR(64) NULL,
    client_request_id CHAR(36) NOT NULL,
    structured_at DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uk_wishes_client_request (user_id, client_request_id),
    KEY idx_wishes_user_created (user_id, created_at),
    KEY idx_wishes_status (status),
    CONSTRAINT fk_wishes_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT chk_wishes_input_mode CHECK (input_mode IN ('VOICE', 'TEXT', 'PRESET')),
    CONSTRAINT chk_wishes_status CHECK (status IN ('RECEIVED', 'NEEDS_CLARIFICATION', 'STRUCTURED', 'FALLBACK_REQUIRED', 'PLANNED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='用户确认后的愿望文本与结构化结果；原始音频不进入本表';

CREATE TABLE wish_clarifications (
    id CHAR(36) NOT NULL,
    wish_id CHAR(36) NOT NULL,
    field_name VARCHAR(32) NOT NULL,
    question_text VARCHAR(255) NOT NULL,
    options_json JSON NOT NULL,
    selected_value VARCHAR(64) NULL,
    selected_label VARCHAR(64) NULL,
    skipped TINYINT(1) NOT NULL DEFAULT 0,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    answered_at DATETIME(6) NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uk_wish_clarifications_wish (wish_id),
    CONSTRAINT fk_wish_clarifications_wish FOREIGN KEY (wish_id) REFERENCES wishes (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT chk_wish_clarifications_field CHECK (field_name IN ('has_balcony', 'daily_minutes', 'experience')),
    CONSTRAINT chk_wish_clarifications_skipped CHECK (skipped IN (0, 1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='每个愿望最多一次用户可见追问，选项式回答';

CREATE TABLE tasks (
    id CHAR(36) NOT NULL,
    code VARCHAR(32) NOT NULL,
    title VARCHAR(80) NOT NULL,
    interest VARCHAR(32) NOT NULL,
    skill_point VARCHAR(32) NOT NULL,
    action_text VARCHAR(500) NOT NULL,
    criteria_text TEXT NOT NULL,
    materials_json JSON NULL,
    difficulty TINYINT UNSIGNED NOT NULL,
    min_minutes SMALLINT UNSIGNED NOT NULL,
    requires_balcony TINYINT(1) NOT NULL DEFAULT 0,
    sort_order INT NOT NULL DEFAULT 0,
    status VARCHAR(16) NOT NULL,
    content_version INT NOT NULL DEFAULT 1,
    easier_task_id CHAR(36) NULL,
    created_by VARCHAR(64) NULL,
    reviewed_by VARCHAR(64) NULL,
    review_note VARCHAR(500) NULL,
    submitted_at DATETIME(6) NULL,
    reviewed_at DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uk_tasks_code (code),
    KEY idx_tasks_catalog (status, interest, difficulty, min_minutes, requires_balcony),
    KEY idx_tasks_skill (interest, skill_point),
    KEY idx_tasks_easier (easier_task_id),
    CONSTRAINT fk_tasks_easier FOREIGN KEY (easier_task_id) REFERENCES tasks (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT chk_tasks_interest CHECK (interest IN ('gardening', 'calligraphy', 'painting', 'music', 'reading', 'photography', 'cooking', 'handcraft', 'other')),
    CONSTRAINT chk_tasks_skill CHECK (skill_point IN ('identify_plant', 'judge_watering', 'water_thoroughly', 'rotate_light', 'record_new_leaf', 'judge_yellow_leaf', 'other')),
    CONSTRAINT chk_tasks_difficulty CHECK (difficulty BETWEEN 1 AND 5),
    CONSTRAINT chk_tasks_minutes CHECK (min_minutes BETWEEN 1 AND 60),
    CONSTRAINT chk_tasks_balcony CHECK (requires_balcony IN (0, 1)),
    CONSTRAINT chk_tasks_status CHECK (status IN ('DRAFT', 'IN_REVIEW', 'APPROVED', 'REJECTED', 'ARCHIVED')),
    CONSTRAINT chk_tasks_version CHECK (content_version >= 1),
    CONSTRAINT chk_tasks_easier_not_self CHECK (easier_task_id IS NULL OR easier_task_id <> id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='原子任务：一屏一个动作；多动作场景拆成多个有依赖的任务';

CREATE TABLE task_variants (
    id CHAR(36) NOT NULL,
    task_id CHAR(36) NOT NULL,
    variant_no SMALLINT UNSIGNED NOT NULL,
    is_primary TINYINT(1) NOT NULL DEFAULT 0,
    explanation_text TEXT NOT NULL,
    example_asset_id CHAR(36) NOT NULL,
    audio_asset_id CHAR(36) NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uk_task_variants_no (task_id, variant_no),
    KEY idx_task_variants_primary (task_id, is_primary),
    CONSTRAINT fk_task_variants_task FOREIGN KEY (task_id) REFERENCES tasks (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_task_variants_image FOREIGN KEY (example_asset_id) REFERENCES assets (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_task_variants_audio FOREIGN KEY (audio_asset_id) REFERENCES assets (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT chk_task_variants_no CHECK (variant_no >= 1),
    CONSTRAINT chk_task_variants_primary CHECK (is_primary IN (0, 1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='同一任务的示例图/讲解音频/讲法版本；“换讲法”在变体间切换';

CREATE TABLE task_dependencies (
    task_id CHAR(36) NOT NULL,
    depends_on_task_id CHAR(36) NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (task_id, depends_on_task_id),
    KEY idx_task_dependencies_parent (depends_on_task_id),
    CONSTRAINT fk_task_dependencies_task FOREIGN KEY (task_id) REFERENCES tasks (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_task_dependencies_parent FOREIGN KEY (depends_on_task_id) REFERENCES tasks (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT chk_task_dependencies_not_self CHECK (task_id <> depends_on_task_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='任务前置关系；应用层与发布校验共同保证无环';

CREATE TABLE content_requests (
    id CHAR(36) NOT NULL,
    wish_id CHAR(36) NOT NULL,
    goal_snapshot VARCHAR(255) NULL,
    interest VARCHAR(32) NULL,
    reason VARCHAR(32) NOT NULL,
    status VARCHAR(16) NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uk_content_requests_wish (wish_id),
    KEY idx_content_requests_status (status, created_at),
    CONSTRAINT fk_content_requests_wish FOREIGN KEY (wish_id) REFERENCES wishes (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT chk_content_requests_status CHECK (status IN ('OPEN', 'IN_REVIEW', 'PLANNED', 'CLOSED')),
    CONSTRAINT chk_content_requests_reason CHECK (reason IN ('NO_EXACT_MATCH', 'OUT_OF_SCOPE', 'LIBRARY_GAP'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='超出任务库覆盖范围的愿望进入离线内容生产队列；不自动生成任务';

CREATE TABLE plans (
    id CHAR(36) NOT NULL,
    user_id CHAR(36) NOT NULL,
    wish_id CHAR(36) NOT NULL,
    start_task_id CHAR(36) NOT NULL,
    algorithm_version VARCHAR(32) NOT NULL,
    status VARCHAR(16) NOT NULL,
    current_plan_item_id CHAR(36) NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    completed_at DATETIME(6) NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uk_plans_wish (wish_id),
    KEY idx_plans_user_status (user_id, status, created_at),
    CONSTRAINT fk_plans_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_plans_wish FOREIGN KEY (wish_id) REFERENCES wishes (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_plans_start_task FOREIGN KEY (start_task_id) REFERENCES tasks (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT chk_plans_status CHECK (status IN ('ACTIVE', 'COMPLETED', 'ABANDONED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='一个愿望最多生成一条个人任务序列';

CREATE TABLE plan_items (
    id CHAR(36) NOT NULL,
    plan_id CHAR(36) NOT NULL,
    position INT NOT NULL,
    original_task_id CHAR(36) NOT NULL,
    current_task_id CHAR(36) NOT NULL,
    status VARCHAR(16) NOT NULL,
    variant_cursor SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    consecutive_incomplete_count SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    help_count SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    completed_at DATETIME(6) NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uk_plan_items_position (plan_id, position),
    UNIQUE KEY uk_plan_items_task (plan_id, original_task_id),
    KEY idx_plan_items_status (plan_id, status, position),
    KEY idx_plan_items_current_task (current_task_id),
    CONSTRAINT fk_plan_items_plan FOREIGN KEY (plan_id) REFERENCES plans (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_plan_items_original_task FOREIGN KEY (original_task_id) REFERENCES tasks (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_plan_items_current_task FOREIGN KEY (current_task_id) REFERENCES tasks (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT chk_plan_items_position CHECK (position >= 1),
    CONSTRAINT chk_plan_items_status CHECK (status IN ('LOCKED', 'AVAILABLE', 'IN_PROGRESS', 'COMPLETED')),
    CONSTRAINT chk_plan_items_variant_cursor CHECK (variant_cursor >= 0),
    CONSTRAINT chk_plan_items_counters CHECK (consecutive_incomplete_count >= 0 AND help_count >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='序列中的一个任务槽位；降级只替换 current_task_id，不改变用户已确认的槽位';

CREATE TABLE task_attempts (
    id CHAR(36) NOT NULL,
    plan_item_id CHAR(36) NOT NULL,
    task_id CHAR(36) NOT NULL,
    task_content_version INT NOT NULL,
    attempt_no INT NOT NULL,
    status VARCHAR(16) NOT NULL,
    self_rating VARCHAR(16) NULL,
    help_count SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    started_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    ended_at DATETIME(6) NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uk_task_attempts_no (plan_item_id, attempt_no),
    KEY idx_task_attempts_item_status (plan_item_id, status),
    KEY idx_task_attempts_task (task_id),
    CONSTRAINT fk_task_attempts_item FOREIGN KEY (plan_item_id) REFERENCES plan_items (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_task_attempts_task FOREIGN KEY (task_id) REFERENCES tasks (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT chk_task_attempts_status CHECK (status IN ('IN_PROGRESS', 'COMPLETED', 'ABANDONED', 'REPLACED')),
    CONSTRAINT chk_task_attempts_rating CHECK (self_rating IS NULL OR self_rating IN ('TOO_HARD', 'JUST_RIGHT')),
    CONSTRAINT chk_task_attempts_no CHECK (attempt_no >= 1),
    CONSTRAINT chk_task_attempts_help CHECK (help_count >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='任务尝试；未完成尝试用于“连续两次未完成”规则';

CREATE TABLE learning_records (
    id CHAR(36) NOT NULL,
    user_id CHAR(36) NOT NULL,
    plan_id CHAR(36) NOT NULL,
    plan_item_id CHAR(36) NOT NULL,
    task_id CHAR(36) NOT NULL,
    task_content_version INT NOT NULL,
    attempt_id CHAR(36) NOT NULL,
    completed_at DATETIME(6) NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uk_learning_records_item (plan_item_id),
    UNIQUE KEY uk_learning_records_attempt (attempt_id),
    KEY idx_learning_records_user_date (user_id, completed_at),
    CONSTRAINT fk_learning_records_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_learning_records_plan FOREIGN KEY (plan_id) REFERENCES plans (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_learning_records_item FOREIGN KEY (plan_item_id) REFERENCES plan_items (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_learning_records_task FOREIGN KEY (task_id) REFERENCES tasks (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_learning_records_attempt FOREIGN KEY (attempt_id) REFERENCES task_attempts (id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='完成记录；一个计划项最多一条，重复请求返回同一条';

CREATE TABLE difficulty_adjustments (
    id CHAR(36) NOT NULL,
    plan_item_id CHAR(36) NOT NULL,
    attempt_id CHAR(36) NOT NULL,
    trigger_type VARCHAR(24) NOT NULL,
    score TINYINT UNSIGNED NOT NULL,
    from_task_id CHAR(36) NOT NULL,
    to_task_id CHAR(36) NULL,
    evidence_json JSON NOT NULL,
    variant_before SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    variant_after SMALLINT UNSIGNED NULL,
    decision VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    decided_at DATETIME(6) NULL,
    reverted_at DATETIME(6) NULL,
    PRIMARY KEY (id),
    KEY idx_difficulty_item_pending (plan_item_id, decision, created_at),
    KEY idx_difficulty_attempt (attempt_id),
    CONSTRAINT fk_difficulty_item FOREIGN KEY (plan_item_id) REFERENCES plan_items (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_difficulty_attempt FOREIGN KEY (attempt_id) REFERENCES task_attempts (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_difficulty_from_task FOREIGN KEY (from_task_id) REFERENCES tasks (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_difficulty_to_task FOREIGN KEY (to_task_id) REFERENCES tasks (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT chk_difficulty_trigger CHECK (trigger_type IN ('INCOMPLETE_STREAK', 'HELP_THRESHOLD', 'SELF_TOO_HARD', 'COALESCED')),
    CONSTRAINT chk_difficulty_score CHECK (score >= 2),
    CONSTRAINT chk_difficulty_decision CHECK (decision IN ('PENDING', 'ACCEPT', 'DECLINE', 'DISMISS'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='难度建议与用户决定；ACCEPT 之前 plan_items.current_task_id 不得变化';

CREATE TABLE works (
    id CHAR(36) NOT NULL,
    user_id CHAR(36) NOT NULL,
    plan_item_id CHAR(36) NOT NULL,
    task_id CHAR(36) NOT NULL,
    title_snapshot VARCHAR(80) NOT NULL,
    completed_at DATETIME(6) NOT NULL,
    note VARCHAR(300) NULL,
    image_asset_id CHAR(36) NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uk_works_item (plan_item_id),
    KEY idx_works_user_date (user_id, completed_at),
    CONSTRAINT fk_works_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_works_item FOREIGN KEY (plan_item_id) REFERENCES plan_items (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_works_task FOREIGN KEY (task_id) REFERENCES tasks (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_works_image FOREIGN KEY (image_asset_id) REFERENCES assets (id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='作品卡默认仅本人可见；不含分享字段';

-- 计划表与计划项互相引用当前指针，建表后再补外键。
ALTER TABLE plans
    ADD CONSTRAINT fk_plans_current_item
    FOREIGN KEY (current_plan_item_id) REFERENCES plan_items (id)
    ON DELETE SET NULL ON UPDATE RESTRICT;

-- 更容易的任务由内容组在发布前手工关联，发布校验负责检查难度、领域与 DAG 关系。
-- 这里仅补充数据库层级外键；上述业务规则必须在发布服务中执行。
