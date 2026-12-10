"""Agent state, tool, evidence, and API schemas.

All schemas are framework-independent. The API router and service layer import
these types; LangGraph nodes share the same ``AgentState`` so the persisted
workflow state and in-request state stay identical.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

AgentMode = Literal["llm", "guided", "guided_fallback"]
RunStatus = Literal["running", "completed", "awaiting_approval", "failed"]
ApprovalStatus = Literal["pending", "approved", "rejected", "expired", "completed", "failed"]
ToolStatus = Literal["ok", "empty", "error", "rejected"]

PROMPT_VERSION = "m7.agent.v1"


class AgentEvidence(BaseModel):
    """One sourced factual statement shown to the user."""

    source: str
    label: str
    value: str
    date_range: str | None = None
    model_version: str | None = None
    link: str | None = None
    data_labels: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class AgentToolRun(BaseModel):
    """Execution summary for one allowlisted tool call."""

    tool: str
    status: ToolStatus
    summary: str
    evidence_count: int = 0
    duration_ms: int = 0
    error_code: str | None = None


class AgentProposedAction(BaseModel):
    """An immutable action proposal awaiting owner/admin approval."""

    kind: Literal["pricing_recommendation_generation"]
    title: str
    description: str
    parameters: dict[str, object]
    parameter_hash: str


class AgentAnswer(BaseModel):
    answer: str
    mode: AgentMode
    tool_runs: list[AgentToolRun] = Field(default_factory=list)
    evidence: list[AgentEvidence] = Field(default_factory=list)
    proposed_action: AgentProposedAction | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    data_labels: list[str] = Field(default_factory=list)
    suggested_questions: list[str] = Field(default_factory=list)


class AgentProviderStatus(BaseModel):
    configured: bool
    mode: Literal["llm", "guided"]
    provider: str
    model: str | None = None
    base_url: str | None = None
    message: str
    limits: dict[str, float] = Field(default_factory=dict)


class AgentQueryRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: UUID | None = None

    @model_validator(mode="after")
    def _normalize_message(self) -> AgentQueryRequest:
        self.message = self.message.strip()
        if not self.message:
            raise ValueError("message must not be blank")
        return self


class AgentConversationSummary(BaseModel):
    id: UUID
    hotel_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class AgentMessageSummary(BaseModel):
    id: UUID
    conversation_id: UUID
    role: Literal["user", "assistant", "system"]
    content: str
    mode: str | None = None
    evidence: list[AgentEvidence] = Field(default_factory=list)
    tool_runs: list[AgentToolRun] = Field(default_factory=list)
    proposed_action: AgentProposedAction | None = None
    created_at: datetime


class AgentRunSummary(BaseModel):
    id: UUID
    conversation_id: UUID
    mode: str
    status: str
    provider: str | None = None
    model: str | None = None
    prompt_version: str | None = None
    iterations: int = 0
    tool_call_count: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    error_code: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class AgentApprovalSummary(BaseModel):
    id: UUID
    conversation_id: UUID
    run_id: UUID
    action: AgentProposedAction
    status: ApprovalStatus
    requested_by: UUID
    decided_by: UUID | None = None
    decided_at: datetime | None = None
    expires_at: datetime
    executed_run_id: UUID | None = None
    execution_result: dict[str, object] = Field(default_factory=dict)
    error_code: str | None = None
    created_at: datetime


class AgentQueryResponse(BaseModel):
    conversation: AgentConversationSummary
    user_message: AgentMessageSummary
    assistant_message: AgentMessageSummary
    run: AgentRunSummary
    approval: AgentApprovalSummary | None = None


class AgentApprovalDecision(BaseModel):
    decision: Literal["approved", "rejected"]


class AgentConversationDetail(BaseModel):
    conversation: AgentConversationSummary
    messages: list[AgentMessageSummary] = Field(default_factory=list)
    approvals: list[AgentApprovalSummary] = Field(default_factory=list)
    pending_approval: AgentApprovalSummary | None = None


# ---------------------------------------------------------------------------
# Tool argument schemas. The graph validates every LLM-supplied argument
# against the exact tool schema; unknown fields are rejected.
# ---------------------------------------------------------------------------


class HotelDetailsArgs(BaseModel):
    pass


class RevenueAnalyticsArgs(BaseModel):
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def _bounded_range(self) -> RevenueAnalyticsArgs:
        if self.start_date and self.end_date:
            if self.start_date > self.end_date:
                raise ValueError("start_date must be on or before end_date")
            if (self.end_date - self.start_date).days > 366:
                raise ValueError("analytics ranges are limited to 366 days")
        return self


class ForecastArgs(BaseModel):
    horizon_days: Literal[7, 14, 30, 90] = 30


class CancellationArgs(BaseModel):
    risk_level: Literal["high", "medium", "low"] | None = None


class PricingRecommendationArgs(BaseModel):
    horizon_days: Literal[7, 14, 30, 90] = 30


class PricingScenarioArgs(BaseModel):
    horizon_days: Literal[7, 14, 30, 90] = 30


class RevenueInvestigationArgs(BaseModel):
    horizon_days: Literal[7, 14, 30, 90] = 30
    analytics_days: Literal[30, 90] = 30


class PricingGenerationProposalArgs(BaseModel):
    horizon_days: Literal[7, 14, 30, 90] = 30
    strategy: Literal["conservative", "balanced", "aggressive"] | None = None


class AgentState(BaseModel):
    """Canonical LangGraph state and durable workflow payload."""

    organization_id: str
    hotel_id: str
    user_id: str
    role: str
    hotel_name: str
    currency: str
    timezone: str
    as_of: str
    message: str
    history: list[dict[str, str]] = Field(default_factory=list)

    mode: AgentMode = "guided"
    provider_failed: bool = False
    iterations: int = 0
    tool_call_count: int = 0
    started_at: float = 0.0

    pending_tool_calls: list[dict[str, object]] = Field(default_factory=list)
    llm_messages: list[dict[str, object]] = Field(default_factory=list)
    tool_plan: list[str] = Field(default_factory=list)
    tool_runs: list[AgentToolRun] = Field(default_factory=list)
    evidence: list[AgentEvidence] = Field(default_factory=list)

    draft_answer: str | None = None
    answer: str | None = None
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    data_labels: list[str] = Field(default_factory=list)
    suggested_questions: list[str] = Field(default_factory=list)

    proposed_action: AgentProposedAction | None = None
    approval_id: str | None = None
    approval_decision: str | None = None
    approval_status: str | None = None
    resume_stage: str | None = None
    execution_result: dict[str, object] = Field(default_factory=dict)
    action_run_id: str | None = None

    prompt_version: str = PROMPT_VERSION
    provider: str = "deterministic"
    model: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    provider_latency_ms: int = 0
    error_code: str | None = None
