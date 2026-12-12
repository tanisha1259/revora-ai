"""Revenue AI assistant routes: conversations, analysis, and approvals."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query

from app.api.deps import AppSettings, CurrentUser, TenantDb
from app.core.rate_limit import enforce_rate_limit
from app.modules.agent import service
from app.modules.agent.schemas import (
    AgentApprovalDecision,
    AgentApprovalSummary,
    AgentConversationDetail,
    AgentConversationSummary,
    AgentProviderStatus,
    AgentQueryRequest,
    AgentQueryResponse,
)
from app.modules.hotels import service as hotel_service

router = APIRouter(prefix="/hotels/{hotel_id}/agent", tags=["agent"])


@router.get("/status", response_model=AgentProviderStatus, summary="Agent provider status")
def agent_status(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    settings: AppSettings,
) -> AgentProviderStatus:
    hotel = hotel_service.get_hotel(session, hotel_id)
    hotel_service.require_member(session, hotel.organization_id, user.id)
    return service.provider_status(settings)


@router.get(
    "/conversations",
    response_model=list[AgentConversationSummary],
    summary="List my agent conversations",
)
def list_conversations(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
) -> list[AgentConversationSummary]:
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.list_conversations(session, hotel, user.id)


@router.get(
    "/conversations/{conversation_id}",
    response_model=AgentConversationDetail,
    summary="Read a conversation with evidence and approval history",
)
def get_conversation(
    hotel_id: uuid.UUID,
    conversation_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
) -> AgentConversationDetail:
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.get_conversation(session, hotel, user.id, conversation_id)


@router.post("/query", response_model=AgentQueryResponse, summary="Ask the revenue assistant")
def agent_query(
    hotel_id: uuid.UUID,
    payload: AgentQueryRequest,
    user: CurrentUser,
    session: TenantDb,
    settings: AppSettings,
) -> AgentQueryResponse:
    hotel = hotel_service.get_hotel(session, hotel_id)
    if settings.rate_limit_enabled:
        enforce_rate_limit("agent", str(user.id), settings.agent_rate_limit_per_minute, 60)
    result = service.query(session, hotel, user.id, settings, payload)
    session.commit()
    return result


@router.get(
    "/approvals",
    response_model=list[AgentApprovalSummary],
    summary="List approval history",
)
def list_approvals(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    limit: int = Query(default=20, ge=1, le=100),
) -> list[AgentApprovalSummary]:
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.list_approvals(session, hotel, user.id, limit)


@router.post(
    "/approvals/{approval_id}/decision",
    response_model=AgentApprovalSummary,
    summary="Approve or reject a proposed pricing generation",
)
def decide_approval(
    hotel_id: uuid.UUID,
    approval_id: uuid.UUID,
    payload: AgentApprovalDecision,
    user: CurrentUser,
    session: TenantDb,
    settings: AppSettings,
) -> AgentApprovalSummary:
    hotel = hotel_service.get_hotel(session, hotel_id)
    result = service.decide_approval(
        session, hotel, user.id, settings, approval_id, payload.decision
    )
    session.commit()
    return result
