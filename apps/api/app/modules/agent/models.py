"""Durable agent conversation, run, workflow, and approval records."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AgentConversation(Base):
    """A hotel-scoped, organization-scoped conversation."""

    __tablename__ = "agent_conversations"
    __table_args__ = (
        CheckConstraint(
            "char_length(title) BETWEEN 1 AND 160", name="agent_conversation_title_length"
        ),
        Index("ix_agent_conversations_organization_id", "organization_id"),
        Index("ix_agent_conversations_hotel_updated", "hotel_id", "updated_at"),
        {"implicit_returning": False},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "organizations.id",
            name="fk_agent_conversations_organization_id_organizations",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "hotels.id",
            name="fk_agent_conversations_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "profiles.id",
            name="fk_agent_conversations_created_by_profiles",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentRun(Base):
    """One auditable assistant execution for a user request."""

    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint(
            "mode IN ('llm', 'guided', 'guided_fallback')", name="agent_run_mode_allowed"
        ),
        CheckConstraint(
            "status IN ('running', 'completed', 'awaiting_approval', 'failed')",
            name="agent_run_status_allowed",
        ),
        CheckConstraint("iterations >= 0", name="agent_run_iterations_non_negative"),
        CheckConstraint("tool_call_count >= 0", name="agent_run_tool_calls_non_negative"),
        CheckConstraint("input_chars >= 0", name="agent_run_input_chars_non_negative"),
        Index("ix_agent_runs_conversation_created", "conversation_id", "created_at"),
        Index("ix_agent_runs_organization_created", "organization_id", "created_at"),
        {"implicit_returning": False},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "organizations.id",
            name="fk_agent_runs_organization_id_organizations",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "hotels.id",
            name="fk_agent_runs_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "agent_conversations.id",
            name="fk_agent_runs_conversation_id_agent_conversations",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    run_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "profiles.id",
            name="fk_agent_runs_run_by_profiles",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    mode: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(32))
    model: Mapped[str | None] = mapped_column(String(120))
    prompt_version: Mapped[str] = mapped_column(String(40), nullable=False)
    iterations: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    tool_call_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    completion_tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    input_chars: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    error_code: Mapped[str | None] = mapped_column(String(64))
    execution_summary: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentMessage(Base):
    """Append-only conversation message with visible evidence and tool runs."""

    __tablename__ = "agent_messages"
    __table_args__ = (
        CheckConstraint(
            "role IN ('user', 'assistant', 'system')", name="agent_message_role_allowed"
        ),
        CheckConstraint(
            "char_length(content) BETWEEN 1 AND 12000", name="agent_message_content_length"
        ),
        Index("ix_agent_messages_conversation_created", "conversation_id", "created_at"),
        {"implicit_returning": False},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "organizations.id",
            name="fk_agent_messages_organization_id_organizations",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "hotels.id",
            name="fk_agent_messages_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "agent_conversations.id",
            name="fk_agent_messages_conversation_id_agent_conversations",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "agent_runs.id",
            name="fk_agent_messages_run_id_agent_runs",
            ondelete="SET NULL",
        ),
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    mode: Mapped[str | None] = mapped_column(String(24))
    evidence: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    tool_runs: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    proposed_action: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "profiles.id",
            name="fk_agent_messages_created_by_profiles",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentWorkflowState(Base):
    """Durable LangGraph state used to resume after human approval."""

    __tablename__ = "agent_workflow_states"
    __table_args__ = (
        CheckConstraint(
            "stage IN ('awaiting_approval', 'approved', 'rejected', 'completed', 'failed')",
            name="agent_workflow_stage_allowed",
        ),
        UniqueConstraint("run_id", name="uq_agent_workflow_states_run_id"),
        Index("ix_agent_workflow_states_conversation_id", "conversation_id"),
        {"implicit_returning": False},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "organizations.id",
            name="fk_agent_workflow_states_organization_id_organizations",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "hotels.id",
            name="fk_agent_workflow_states_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "agent_conversations.id",
            name="fk_agent_workflow_states_conversation_id_agent_conversations",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "agent_runs.id",
            name="fk_agent_workflow_states_run_id_agent_runs",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    state: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AgentApproval(Base):
    """A human approval bound to one immutable, validated action proposal."""

    __tablename__ = "agent_approvals"
    __table_args__ = (
        CheckConstraint(
            "action_kind = 'pricing_recommendation_generation'",
            name="agent_approval_action_kind_allowed",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired', 'completed', 'failed')",
            name="agent_approval_status_allowed",
        ),
        CheckConstraint(
            "char_length(parameter_hash) = 64", name="agent_approval_parameter_hash_length"
        ),
        CheckConstraint(
            "(status = 'pending' AND decided_by IS NULL AND decided_at IS NULL) "
            "OR (status <> 'pending' AND decided_by IS NOT NULL AND decided_at IS NOT NULL)",
            name="agent_approval_decision_consistency",
        ),
        UniqueConstraint("run_id", name="uq_agent_approvals_run_id"),
        Index("ix_agent_approvals_conversation_created", "conversation_id", "created_at"),
        Index("ix_agent_approvals_organization_status", "organization_id", "status"),
        {"implicit_returning": False},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "organizations.id",
            name="fk_agent_approvals_organization_id_organizations",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "hotels.id",
            name="fk_agent_approvals_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "agent_conversations.id",
            name="fk_agent_approvals_conversation_id_agent_conversations",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "agent_runs.id",
            name="fk_agent_approvals_run_id_agent_runs",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    action_kind: Mapped[str] = mapped_column(String(64), nullable=False)
    action_title: Mapped[str] = mapped_column(String(160), nullable=False)
    action_description: Mapped[str] = mapped_column(Text, nullable=False)
    action_params: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    parameter_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    requested_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "profiles.id",
            name="fk_agent_approvals_requested_by_profiles",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "profiles.id",
            name="fk_agent_approvals_decided_by_profiles",
            ondelete="RESTRICT",
        ),
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    executed_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "pricing_recommendation_runs.id",
            name="fk_agent_approvals_executed_run_id_pricing_runs",
            ondelete="SET NULL",
        ),
    )
    execution_result: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    error_code: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
