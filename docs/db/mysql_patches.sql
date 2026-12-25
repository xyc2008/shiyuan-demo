-- 拾愿 初赛 MVP 数据库：Demo 阶段对上游 SQL 的两处修正
-- 对应 docs/冲突裁决与统一口径.md 的 D6 / D7，在 docs/db/mysql_schema.sql 之后执行
-- 目标库：MySQL 8.0.16+（ALTER TABLE ... DROP CHECK 需要 8.0.16）

-- D6：首版不做示例图和讲解音频，task_variants 的两列允许为 NULL
ALTER TABLE task_variants
    MODIFY COLUMN example_asset_id CHAR(36) NULL,
    MODIFY COLUMN audio_asset_id CHAR(36) NULL;

-- D7：难度建议分值门槛按实现口径放宽到 1（上游为 score >= 2）
ALTER TABLE difficulty_adjustments
    DROP CHECK chk_difficulty_score,
    ADD CONSTRAINT chk_difficulty_score CHECK (score >= 1);
