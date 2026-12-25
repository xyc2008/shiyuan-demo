"""数据模型：与《拾愿_初赛MVP_数据库设计.sql》的 14 张表一一对应。

裁决 D2/D6/D7 的落地：表名、列名、枚举取值、唯一约束与上游 SQL 保持一致，
`task_variants` 的两个素材列改为可空、`difficulty_adjustments.score` 改为 >= 1。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

TS = DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    """全库统一存 UTC；SQLite 不保存时区，这里落 naive UTC。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    access_token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint("kind IN ('IMAGE', 'AUDIO')", name="chk_assets_kind"),
        CheckConstraint("size_bytes > 0", name="chk_assets_size"),
        Index("idx_assets_owner", "owner_user_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    owner_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="RESTRICT", onupdate="RESTRICT"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)


class Wish(Base):
    __tablename__ = "wishes"
    __table_args__ = (
        UniqueConstraint("user_id", "client_request_id", name="uk_wishes_client_request"),
        Index("idx_wishes_user_created", "user_id", "created_at"),
        Index("idx_wishes_status", "status"),
        CheckConstraint("input_mode IN ('VOICE', 'TEXT', 'PRESET')", name="chk_wishes_input_mode"),
        CheckConstraint(
            "status IN ('RECEIVED', 'NEEDS_CLARIFICATION', 'STRUCTURED', 'FALLBACK_REQUIRED', 'PLANNED')",
            name="chk_wishes_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT", onupdate="RESTRICT"), nullable=False
    )
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    input_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    goal: Mapped[str | None] = mapped_column(String(255), nullable=True)
    interest: Mapped[str | None] = mapped_column(String(32), nullable=True)
    experience: Mapped[str | None] = mapped_column(String(16), nullable=True)
    constraints_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    preset_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    clarification_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    parse_attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    prompt_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    client_request_id: Mapped[str] = mapped_column(String(36), nullable=False, default=new_id)
    structured_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow, onupdate=utcnow)


class WishClarification(Base):
    __tablename__ = "wish_clarifications"
    __table_args__ = (
        UniqueConstraint("wish_id", name="uk_wish_clarifications_wish"),
        CheckConstraint(
            "field_name IN ('has_balcony', 'daily_minutes', 'experience')",
            name="chk_wish_clarifications_field",
        ),
        CheckConstraint("skipped IN (0, 1)", name="chk_wish_clarifications_skipped"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    wish_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("wishes.id", ondelete="RESTRICT", onupdate="RESTRICT"), nullable=False
    )
    field_name: Mapped[str] = mapped_column(String(32), nullable=False)
    question_text: Mapped[str] = mapped_column(String(255), nullable=False)
    options_json: Mapped[list] = mapped_column(JSON, nullable=False)
    selected_value: Mapped[str | None] = mapped_column(String(64), nullable=True)
    selected_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    skipped: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)
    answered_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)


INTERESTS = (
    "gardening",
    "calligraphy",
    "painting",
    "music",
    "reading",
    "photography",
    "cooking",
    "handcraft",
    "other",
)
SKILL_POINTS = (
    "identify_plant",
    "judge_watering",
    "water_thoroughly",
    "rotate_light",
    "record_new_leaf",
    "judge_yellow_leaf",
    "other",
)


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("idx_tasks_catalog", "status", "interest", "difficulty", "min_minutes", "requires_balcony"),
        Index("idx_tasks_skill", "interest", "skill_point"),
        Index("idx_tasks_easier", "easier_task_id"),
        CheckConstraint(
            "interest IN (" + ", ".join(f"'{i}'" for i in INTERESTS) + ")", name="chk_tasks_interest"
        ),
        CheckConstraint(
            "skill_point IN (" + ", ".join(f"'{s}'" for s in SKILL_POINTS) + ")", name="chk_tasks_skill"
        ),
        CheckConstraint("difficulty BETWEEN 1 AND 5", name="chk_tasks_difficulty"),
        CheckConstraint("min_minutes BETWEEN 1 AND 60", name="chk_tasks_minutes"),
        CheckConstraint("requires_balcony IN (0, 1)", name="chk_tasks_balcony"),
        CheckConstraint(
            "status IN ('DRAFT', 'IN_REVIEW', 'APPROVED', 'REJECTED', 'ARCHIVED')", name="chk_tasks_status"
        ),
        CheckConstraint("content_version >= 1", name="chk_tasks_version"),
        CheckConstraint(
            "easier_task_id IS NULL OR easier_task_id <> id", name="chk_tasks_easier_not_self"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    interest: Mapped[str] = mapped_column(String(32), nullable=False)
    skill_point: Mapped[str] = mapped_column(String(32), nullable=False)
    action_text: Mapped[str] = mapped_column(String(500), nullable=False)
    criteria_text: Mapped[str] = mapped_column(Text, nullable=False)
    materials_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    difficulty: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    min_minutes: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    requires_balcony: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    content_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    easier_task_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("tasks.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_tasks_easier"),
        nullable=True,
    )
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow, onupdate=utcnow)


class TaskVariant(Base):
    __tablename__ = "task_variants"
    __table_args__ = (
        UniqueConstraint("task_id", "variant_no", name="uk_task_variants_no"),
        Index("idx_task_variants_primary", "task_id", "is_primary"),
        CheckConstraint("variant_no >= 1", name="chk_task_variants_no"),
        CheckConstraint("is_primary IN (0, 1)", name="chk_task_variants_primary"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="RESTRICT", onupdate="RESTRICT"), nullable=False
    )
    variant_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    is_primary: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    explanation_text: Mapped[str] = mapped_column(Text, nullable=False)
    example_asset_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("assets.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_task_variants_image"),
        nullable=True,
    )
    audio_asset_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("assets.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_task_variants_audio"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow, onupdate=utcnow)


class TaskDependency(Base):
    __tablename__ = "task_dependencies"
    __table_args__ = (
        Index("idx_task_dependencies_parent", "depends_on_task_id"),
        CheckConstraint("task_id <> depends_on_task_id", name="chk_task_dependencies_not_self"),
    )

    task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("tasks.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_task_dependencies_task"),
        primary_key=True,
    )
    depends_on_task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("tasks.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_task_dependencies_parent"),
        primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)


class ContentRequest(Base):
    __tablename__ = "content_requests"
    __table_args__ = (
        UniqueConstraint("wish_id", name="uk_content_requests_wish"),
        Index("idx_content_requests_status", "status", "created_at"),
        CheckConstraint("status IN ('OPEN', 'IN_REVIEW', 'PLANNED', 'CLOSED')", name="chk_content_requests_status"),
        CheckConstraint(
            "reason IN ('NO_EXACT_MATCH', 'OUT_OF_SCOPE', 'LIBRARY_GAP')", name="chk_content_requests_reason"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    wish_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("wishes.id", ondelete="RESTRICT", onupdate="RESTRICT"), nullable=False
    )
    goal_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    interest: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reason: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow, onupdate=utcnow)


class Plan(Base):
    __tablename__ = "plans"
    __table_args__ = (
        UniqueConstraint("wish_id", name="uk_plans_wish"),
        Index("idx_plans_user_status", "user_id", "status", "created_at"),
        CheckConstraint("status IN ('ACTIVE', 'COMPLETED', 'ABANDONED')", name="chk_plans_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT", onupdate="RESTRICT"), nullable=False
    )
    wish_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("wishes.id", ondelete="RESTRICT", onupdate="RESTRICT"), nullable=False
    )
    start_task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("tasks.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_plans_start_task"),
        nullable=False,
    )
    algorithm_version: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")
    current_plan_item_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey(
            "plan_items.id",
            ondelete="SET NULL",
            onupdate="RESTRICT",
            name="fk_plans_current_item",
            use_alter=True,
        ),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow, onupdate=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)


class PlanItem(Base):
    __tablename__ = "plan_items"
    __table_args__ = (
        UniqueConstraint("plan_id", "position", name="uk_plan_items_position"),
        UniqueConstraint("plan_id", "original_task_id", name="uk_plan_items_task"),
        Index("idx_plan_items_status", "plan_id", "status", "position"),
        Index("idx_plan_items_current_task", "current_task_id"),
        CheckConstraint("position >= 1", name="chk_plan_items_position"),
        CheckConstraint(
            "status IN ('LOCKED', 'AVAILABLE', 'IN_PROGRESS', 'COMPLETED')", name="chk_plan_items_status"
        ),
        CheckConstraint("variant_cursor >= 0", name="chk_plan_items_variant_cursor"),
        CheckConstraint(
            "consecutive_incomplete_count >= 0 AND help_count >= 0", name="chk_plan_items_counters"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    plan_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("plans.id", ondelete="RESTRICT", onupdate="RESTRICT"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    original_task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("tasks.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_plan_items_original_task"),
        nullable=False,
    )
    current_task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("tasks.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_plan_items_current_task"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="LOCKED")
    variant_cursor: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    consecutive_incomplete_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    help_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow, onupdate=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)


class TaskAttempt(Base):
    __tablename__ = "task_attempts"
    __table_args__ = (
        UniqueConstraint("plan_item_id", "attempt_no", name="uk_task_attempts_no"),
        Index("idx_task_attempts_item_status", "plan_item_id", "status"),
        Index("idx_task_attempts_task", "task_id"),
        CheckConstraint(
            "status IN ('IN_PROGRESS', 'COMPLETED', 'ABANDONED', 'REPLACED')", name="chk_task_attempts_status"
        ),
        CheckConstraint(
            "self_rating IS NULL OR self_rating IN ('TOO_HARD', 'JUST_RIGHT')", name="chk_task_attempts_rating"
        ),
        CheckConstraint("attempt_no >= 1", name="chk_task_attempts_no"),
        CheckConstraint("help_count >= 0", name="chk_task_attempts_help"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    plan_item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("plan_items.id", ondelete="RESTRICT", onupdate="RESTRICT"), nullable=False
    )
    task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("tasks.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_task_attempts_task"),
        nullable=False,
    )
    task_content_version: Mapped[int] = mapped_column(Integer, nullable=False)
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="IN_PROGRESS")
    self_rating: Mapped[str | None] = mapped_column(String(16), nullable=True)
    help_count: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    started_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow, onupdate=utcnow)


class LearningRecord(Base):
    __tablename__ = "learning_records"
    __table_args__ = (
        UniqueConstraint("plan_item_id", name="uk_learning_records_item"),
        UniqueConstraint("attempt_id", name="uk_learning_records_attempt"),
        Index("idx_learning_records_user_date", "user_id", "completed_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT", onupdate="RESTRICT"), nullable=False
    )
    plan_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("plans.id", ondelete="RESTRICT", onupdate="RESTRICT"), nullable=False
    )
    plan_item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("plan_items.id", ondelete="RESTRICT", onupdate="RESTRICT"), nullable=False
    )
    task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("tasks.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_learning_records_task"),
        nullable=False,
    )
    task_content_version: Mapped[int] = mapped_column(Integer, nullable=False)
    attempt_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("task_attempts.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_learning_records_attempt"),
        nullable=False,
    )
    completed_at: Mapped[datetime] = mapped_column(TS, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)


class DifficultyAdjustment(Base):
    __tablename__ = "difficulty_adjustments"
    __table_args__ = (
        Index("idx_difficulty_item_pending", "plan_item_id", "decision", "created_at"),
        Index("idx_difficulty_attempt", "attempt_id"),
        CheckConstraint(
            "trigger_type IN ('INCOMPLETE_STREAK', 'HELP_THRESHOLD', 'SELF_TOO_HARD', 'COALESCED')",
            name="chk_difficulty_trigger",
        ),
        CheckConstraint("score >= 1", name="chk_difficulty_score"),
        CheckConstraint(
            "decision IN ('PENDING', 'ACCEPT', 'DECLINE', 'DISMISS')", name="chk_difficulty_decision"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    plan_item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("plan_items.id", ondelete="RESTRICT", onupdate="RESTRICT"), nullable=False
    )
    attempt_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("task_attempts.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_difficulty_attempt"),
        nullable=False,
    )
    trigger_type: Mapped[str] = mapped_column(String(24), nullable=False)
    score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    from_task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("tasks.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_difficulty_from_task"),
        nullable=False,
    )
    to_task_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("tasks.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_difficulty_to_task"),
        nullable=True,
    )
    evidence_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    variant_before: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    variant_after: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    decision: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    created_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    reverted_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)


class Work(Base):
    __tablename__ = "works"
    __table_args__ = (
        UniqueConstraint("plan_item_id", name="uk_works_item"),
        Index("idx_works_user_date", "user_id", "completed_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT", onupdate="RESTRICT"), nullable=False
    )
    plan_item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("plan_items.id", ondelete="RESTRICT", onupdate="RESTRICT"), nullable=False
    )
    task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("tasks.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_works_task"),
        nullable=False,
    )
    title_snapshot: Mapped[str] = mapped_column(String(80), nullable=False)
    completed_at: Mapped[datetime] = mapped_column(TS, nullable=False)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    image_asset_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("assets.id", ondelete="RESTRICT", onupdate="RESTRICT", name="fk_works_image"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TS, nullable=False, default=utcnow, onupdate=utcnow)
