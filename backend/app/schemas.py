from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, PlainSerializer, field_validator


def _iso_utc(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


UtcDatetime = Annotated[datetime, PlainSerializer(_iso_utc, return_type=str)]


class AnonymousUserResponse(BaseModel):
    user_id: str
    access_token: str


class ClarificationOption(BaseModel):
    value: str
    label: str


class ClarificationOut(BaseModel):
    id: str
    field_name: str
    question_text: str
    options: list[ClarificationOption]


class WishCreateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=500, description="用户确认后的愿望原文")
    input_mode: Literal["TEXT", "VOICE", "PRESET"] = "TEXT"
    client_request_id: str | None = Field(default=None, max_length=36, description="客户端幂等键")
    preset_id: str | None = Field(default=None, max_length=64)

    @field_validator("content", mode="before")
    @classmethod
    def _strip_content(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


class ClarificationAnswerRequest(BaseModel):
    selected_value: str | None = Field(default=None, max_length=64)
    skipped: bool = False


class WishResponse(BaseModel):
    wish_id: str
    status: str
    raw_text: str
    goal: str | None
    interest: str | None
    experience: str | None
    constraints: dict[str, Any]
    clarification: ClarificationOut | None
    prompt_version: str | None
    last_error_code: str | None
    created_at: UtcDatetime


class RecommendationItem(BaseModel):
    task_id: str
    code: str
    title: str
    skill_point: str
    difficulty: int
    min_minutes: int
    requires_balcony: bool
    reason: str


class RecommendationResponse(BaseModel):
    wish_id: str
    goal: str | None
    interest: str | None
    fallback: bool
    content_request_id: str | None
    candidates: list[RecommendationItem]


class PlanCreateRequest(BaseModel):
    wish_id: str
    start_task_id: str


class PlanResponse(BaseModel):
    plan_id: str
    wish_id: str
    status: str
    start_task_id: str
    total_items: int
    current_plan_item_id: str | None


class PlanSummary(BaseModel):
    plan_id: str
    wish_id: str
    status: str
    total_items: int
    completed_items: int
    current_plan_item_id: str | None
    current_task_title: str | None
    created_at: UtcDatetime
    completed_at: UtcDatetime | None


class PlanListResponse(BaseModel):
    items: list[PlanSummary]


class TaskCard(BaseModel):
    task_id: str
    code: str
    title: str
    skill_point: str
    action_text: str
    criteria_text: str
    materials: list[str]
    difficulty: int
    min_minutes: int
    variant_no: int
    explanation_text: str
    example_image_url: str | None
    audio_url: str | None


class CurrentTaskResponse(BaseModel):
    plan_id: str
    plan_item_id: str
    position: int
    item_status: str
    total_items: int
    completed_items: int
    task: TaskCard


class AttemptCreateRequest(BaseModel):
    plan_item_id: str


class AttemptResponse(BaseModel):
    attempt_id: str
    plan_item_id: str
    task_id: str
    attempt_no: int
    status: str
    started_at: UtcDatetime


class AttemptCompleteRequest(BaseModel):
    self_rating: Literal["TOO_HARD", "JUST_RIGHT"] | None = None
    note: str | None = Field(default=None, max_length=300)
    image_asset_id: str | None = None


class AssetUploadResponse(BaseModel):
    asset_id: str
    url: str
    mime_type: str
    size_bytes: int


class WorkOut(BaseModel):
    work_id: str
    plan_item_id: str
    task_id: str
    title: str
    completed_at: UtcDatetime
    note: str | None
    image_asset_id: str | None
    image_url: str | None = None


class CompleteResponse(BaseModel):
    learning_record_id: str
    attempt_id: str
    work: WorkOut
    plan_status: str
    next: CurrentTaskResponse | None


class FeedbackRequest(BaseModel):
    self_rating: Literal["TOO_HARD", "JUST_RIGHT"] | None = None
    used_help: bool = False


class SuggestionOut(BaseModel):
    adjustment_id: str
    trigger_type: str
    score: int
    from_task_id: str
    from_task_title: str
    from_difficulty: int
    from_action_text: str
    from_explanation_text: str | None
    to_task_id: str | None
    to_task_title: str | None
    to_difficulty: int | None
    to_action_text: str | None
    variant_after: int | None
    variant_explanation_after: str | None
    message: str


class FeedbackResponse(BaseModel):
    attempt_id: str
    plan_item_id: str
    suggestion: SuggestionOut | None


class AbandonResponse(BaseModel):
    attempt_id: str
    plan_item_id: str
    consecutive_incomplete_count: int
    suggestion: SuggestionOut | None


class DecisionRequest(BaseModel):
    decision: Literal["ACCEPT", "DECLINE", "DISMISS"]


class DecisionResponse(BaseModel):
    adjustment_id: str
    decision: str
    applied: bool
    current_task: TaskCard | None


class NextVariantResponse(BaseModel):
    changed: bool
    current_task: CurrentTaskResponse


class AdjustmentOut(BaseModel):
    adjustment_id: str
    plan_id: str
    plan_item_id: str
    trigger_type: str
    score: int
    from_task_id: str
    from_task_title: str
    from_difficulty: int
    to_task_id: str | None
    to_task_title: str | None
    to_difficulty: int | None
    variant_before: int
    variant_after: int | None
    decision: str
    can_undo: bool
    undo_block_reason: str | None
    created_at: UtcDatetime
    decided_at: UtcDatetime | None
    reverted_at: UtcDatetime | None


class AdjustmentListResponse(BaseModel):
    items: list[AdjustmentOut]
    total: int


class AdjustmentUndoResponse(BaseModel):
    adjustment_id: str
    reverted_at: UtcDatetime
    current_task: TaskCard | None


class WorkUpdateRequest(BaseModel):
    note: str | None = Field(default=None, max_length=300)
    image_asset_id: str | None = None

    @field_validator("note", mode="before")
    @classmethod
    def _strip_note(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip() or None
        return value


class WorksResponse(BaseModel):
    items: list[WorkOut]


class TranscriptionResponse(BaseModel):
    text: str
    provider: str
    model: str


def _strip_text(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip()
    return value


class AdminVariantInput(BaseModel):
    variant_no: int = Field(ge=1)
    is_primary: bool = False
    explanation_text: str = Field(min_length=1, max_length=2000)


class AdminTaskCreate(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    title: str = Field(min_length=1, max_length=80)
    interest: str = Field(min_length=1, max_length=32)
    skill_point: str = Field(min_length=1, max_length=32)
    action_text: str = Field(min_length=1, max_length=500)
    criteria_text: str = Field(min_length=1, max_length=2000)
    materials: list[str] = Field(default_factory=list)
    difficulty: int = Field(ge=1, le=5)
    min_minutes: int = Field(ge=1, le=60)
    requires_balcony: bool = False
    sort_order: int = 0
    easier_task_id: str | None = None
    variants: list[AdminVariantInput] = Field(default_factory=list)

    @field_validator("code", "title", "action_text", "criteria_text", mode="before")
    @classmethod
    def _trim(cls, value: Any) -> Any:
        return _strip_text(value)


class AdminTaskUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=32)
    title: str | None = Field(default=None, min_length=1, max_length=80)
    interest: str | None = Field(default=None, min_length=1, max_length=32)
    skill_point: str | None = Field(default=None, min_length=1, max_length=32)
    action_text: str | None = Field(default=None, min_length=1, max_length=500)
    criteria_text: str | None = Field(default=None, min_length=1, max_length=2000)
    materials: list[str] | None = None
    difficulty: int | None = Field(default=None, ge=1, le=5)
    min_minutes: int | None = Field(default=None, ge=1, le=60)
    requires_balcony: bool | None = None
    sort_order: int | None = None
    easier_task_id: str | None = None
    variants: list[AdminVariantInput] | None = None

    @field_validator("code", "title", "action_text", "criteria_text", mode="before")
    @classmethod
    def _trim(cls, value: Any) -> Any:
        return _strip_text(value)


class AdminTaskOut(BaseModel):
    id: str
    code: str
    title: str
    interest: str
    skill_point: str
    action_text: str
    criteria_text: str
    materials: list[str]
    difficulty: int
    min_minutes: int
    requires_balcony: bool
    sort_order: int
    status: str
    content_version: int
    easier_task_id: str | None
    review_note: str | None
    submitted_at: UtcDatetime | None
    reviewed_at: UtcDatetime | None
    created_at: UtcDatetime
    updated_at: UtcDatetime
    variant_count: int


class AdminTaskListResponse(BaseModel):
    items: list[AdminTaskOut]
    total: int


class AdminReviewRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT"]
    note: str | None = Field(default=None, max_length=500)


class ContentRequestOut(BaseModel):
    id: str
    wish_id: str
    goal_snapshot: str | None
    interest: str | None
    reason: str
    status: str
    created_at: UtcDatetime
    updated_at: UtcDatetime


class ContentRequestListResponse(BaseModel):
    items: list[ContentRequestOut]
    total: int


class ContentRequestUpdateRequest(BaseModel):
    status: Literal["OPEN", "IN_REVIEW", "PLANNED", "CLOSED"]
