"""Agent orchestration, persistence, and human-approval services."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import case, insert, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.modules.agent import llm
from app.modules.agent.graph import AgentRuntime, build_graph, proposal_pending_answer
from app.modules.agent.models import (
    AgentApproval,
    AgentConversation,
    AgentMessage,
    AgentRun,
    AgentWorkflowState,
)
from app.modules.agent.schemas import (
    PROMPT_VERSION,
    AgentApprovalSummary,
    AgentConversationDetail,
    AgentConversationSummary,
    AgentEvidence,
    AgentMessageSummary,
    AgentProposedAction,
    AgentProviderStatus,
    AgentQueryRequest,
    AgentQueryResponse,
    AgentRunSummary,
    AgentState,
    AgentToolRun,
)
from app.modules.agent.tools import ToolContext
from app.modules.hotels import service as hotel_service
from app.modules.hotels.models import Hotel
from app.modules.ml.lifecycle import hotel_today
from app.modules.pricing import service as pricing_service
from app.modules.pricing.schemas import PricingConstraints, PricingGenerateRequest

logger = logging.getLogger(__name__)


def provider_status(settings: Settings) -> AgentProviderStatus:
    return AgentProviderStatus.model_validate(llm.provider_status(settings))


def _conversation_summary(row: AgentConversation) -> AgentConversationSummary:
    return AgentConversationSummary(
        id=row.id,
        hotel_id=row.hotel_id,
        title=row.title,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _message_summary(row: AgentMessage) -> AgentMessageSummary:
    evidence: list[AgentEvidence] = []
    for item in row.evidence or []:
        try:
            evidence.append(AgentEvidence.model_validate(item))
        except Exception:  # noqa: BLE001 - never fail history on one bad row
            continue
    tool_runs: list[AgentToolRun] = []
    for item in row.tool_runs or []:
        try:
            tool_runs.append(AgentToolRun.model_validate(item))
        except Exception:  # noqa: BLE001
            continue
    proposed: AgentProposedAction | None = None
    if row.proposed_action:
        try:
            proposed = AgentProposedAction.model_validate(row.proposed_action)
        except Exception:  # noqa: BLE001
            proposed = None
    return AgentMessageSummary(
        id=row.id,
        conversation_id=row.conversation_id,
        role=row.role,  # type: ignore[arg-type]
        content=row.content,
        mode=row.mode,
        evidence=evidence,
        tool_runs=tool_runs,
        proposed_action=proposed,
        created_at=row.created_at,
    )


def _run_summary(row: AgentRun) -> AgentRunSummary:
    return AgentRunSummary(
        id=row.id,
        conversation_id=row.conversation_id,
        mode=row.mode,
        status=row.status,
        provider=row.provider,
        model=row.model,
        prompt_version=row.prompt_version,
        iterations=row.iterations,
        tool_call_count=row.tool_call_count,
        prompt_tokens=row.prompt_tokens,
        completion_tokens=row.completion_tokens,
        latency_ms=row.latency_ms,
        error_code=row.error_code,
        created_at=row.created_at,
        completed_at=row.completed_at,
    )


def _action_from_approval(row: AgentApproval) -> AgentProposedAction:
    return AgentProposedAction(
        kind=row.action_kind,  # type: ignore[arg-type]
        title=row.action_title,
        description=row.action_description,
        parameters=row.action_params,
        parameter_hash=row.parameter_hash,
    )


def _approval_summary(row: AgentApproval) -> AgentApprovalSummary:
    return AgentApprovalSummary(
        id=row.id,
        conversation_id=row.conversation_id,
        run_id=row.run_id,
        action=_action_from_approval(row),
        status=row.status,  # type: ignore[arg-type]
        requested_by=row.requested_by,
        decided_by=row.decided_by,
        decided_at=row.decided_at,
        expires_at=row.expires_at,
        executed_run_id=row.executed_run_id,
        execution_result=row.execution_result,
        error_code=row.error_code,
        created_at=row.created_at,
    )


def _get_conversation_row(
    session: Session,
    hotel: Hotel,
    conversation_id: uuid.UUID,
    profile_id: uuid.UUID,
) -> AgentConversation:
    row = session.execute(
        select(AgentConversation).where(
            AgentConversation.id == conversation_id,
            AgentConversation.organization_id == hotel.organization_id,
            AgentConversation.hotel_id == hotel.id,
            AgentConversation.created_by == profile_id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise AppError("Conversation not found.", code="conversation_not_found", status_code=404)
    return row


def _insert_message(
    session: Session,
    *,
    hotel: Hotel,
    conversation_id: uuid.UUID,
    profile_id: uuid.UUID,
    role: str,
    content: str,
    run_id: uuid.UUID | None = None,
    mode: str | None = None,
    evidence: list[AgentEvidence] | None = None,
    tool_runs: list[AgentToolRun] | None = None,
    proposed_action: AgentProposedAction | None = None,
) -> AgentMessage:
    message_id = uuid.uuid4()
    session.execute(
        insert(AgentMessage).values(
            id=message_id,
            organization_id=hotel.organization_id,
            hotel_id=hotel.id,
            conversation_id=conversation_id,
            run_id=run_id,
            role=role,
            content=content[:12000],
            mode=mode,
            evidence=[item.model_dump(mode="json") for item in (evidence or [])],
            tool_runs=[item.model_dump(mode="json") for item in (tool_runs or [])],
            proposed_action=(proposed_action.model_dump(mode="json") if proposed_action else None),
            created_by=profile_id,
        )
    )
    return session.execute(select(AgentMessage).where(AgentMessage.id == message_id)).scalar_one()


def _insert_run(
    session: Session,
    *,
    hotel: Hotel,
    conversation_id: uuid.UUID,
    profile_id: uuid.UUID,
    input_chars: int,
    prompt_version: str,
) -> AgentRun:
    run_id = uuid.uuid4()
    session.execute(
        insert(AgentRun).values(
            id=run_id,
            organization_id=hotel.organization_id,
            hotel_id=hotel.id,
            conversation_id=conversation_id,
            run_by=profile_id,
            mode="guided",
            status="running",
            provider="deterministic",
            model=None,
            prompt_version=prompt_version,
            input_chars=input_chars,
        )
    )
    return session.execute(select(AgentRun).where(AgentRun.id == run_id)).scalar_one()


def _finalize_run(
    session: Session,
    run: AgentRun,
    state: AgentState,
    *,
    status: str,
    latency_ms: int,
    error_code: str | None = None,
) -> AgentRun:
    summary = {
        "tool_runs": [item.model_dump(mode="json") for item in state.tool_runs],
        "evidence_count": len(state.evidence),
        "warnings": state.warnings,
        "limitations": state.limitations,
        "data_labels": state.data_labels,
        "approval_status": state.approval_status,
    }
    session.execute(
        update(AgentRun)
        .where(AgentRun.id == run.id)
        .values(
            mode=state.mode,
            status=status,
            provider=state.provider,
            model=state.model,
            iterations=state.iterations,
            tool_call_count=state.tool_call_count,
            prompt_tokens=state.prompt_tokens,
            completion_tokens=state.completion_tokens,
            latency_ms=latency_ms,
            error_code=error_code or state.error_code,
            execution_summary=summary,
            completed_at=None if status == "running" else datetime.now(UTC),
        )
    )
    return session.execute(select(AgentRun).where(AgentRun.id == run.id)).scalar_one()


def _durable_state(state: AgentState) -> dict[str, object]:
    payload = state.model_dump(mode="json")
    # Persist structured evidence and workflow decisions, not the raw provider
    # transcript. This keeps durable state small and avoids retaining prompts.
    payload["llm_messages"] = []
    return payload


def _upsert_workflow_state(
    session: Session,
    *,
    hotel: Hotel,
    conversation_id: uuid.UUID,
    run_id: uuid.UUID,
    stage: str,
    state: AgentState,
) -> None:
    existing = session.execute(
        select(AgentWorkflowState.id).where(AgentWorkflowState.run_id == run_id)
    ).scalar_one_or_none()
    payload = _durable_state(state)
    if existing is None:
        session.execute(
            insert(AgentWorkflowState).values(
                id=uuid.uuid4(),
                organization_id=hotel.organization_id,
                hotel_id=hotel.id,
                conversation_id=conversation_id,
                run_id=run_id,
                stage=stage,
                state=payload,
            )
        )
    else:
        session.execute(
            update(AgentWorkflowState)
            .where(AgentWorkflowState.run_id == run_id)
            .values(stage=stage, state=payload)
        )


def _insert_approval(
    session: Session,
    *,
    hotel: Hotel,
    conversation_id: uuid.UUID,
    run_id: uuid.UUID,
    profile_id: uuid.UUID,
    action: AgentProposedAction,
    ttl_minutes: int,
) -> AgentApproval:
    approval_id = uuid.uuid4()
    session.execute(
        insert(AgentApproval).values(
            id=approval_id,
            organization_id=hotel.organization_id,
            hotel_id=hotel.id,
            conversation_id=conversation_id,
            run_id=run_id,
            action_kind=action.kind,
            action_title=action.title[:160],
            action_description=action.description,
            action_params=action.parameters,
            parameter_hash=action.parameter_hash,
            status="pending",
            requested_by=profile_id,
            expires_at=datetime.now(UTC) + timedelta(minutes=ttl_minutes),
        )
    )
    return session.execute(
        select(AgentApproval).where(AgentApproval.id == approval_id)
    ).scalar_one()


def _touch_conversation(session: Session, conversation_id: uuid.UUID) -> None:
    # The BEFORE UPDATE trigger bumps updated_at; the title value is unchanged.
    session.execute(
        update(AgentConversation)
        .where(AgentConversation.id == conversation_id)
        .values(title=AgentConversation.title)
    )


def _conversation_title(message: str) -> str:
    compact = " ".join(message.split())
    if not compact:
        return "New conversation"
    return compact[:80]


def _message_order_asc():
    # PostgreSQL now() is the transaction timestamp, so a user message and its
    # assistant reply inserted in one transaction share created_at. Order by
    # role for that tie so the transcript is deterministic and user-first.
    return (
        AgentMessage.created_at.asc(),
        case((AgentMessage.role == "user", 0), else_=1).asc(),
        AgentMessage.id.asc(),
    )


def _message_order_desc():
    return (
        AgentMessage.created_at.desc(),
        case((AgentMessage.role == "user", 0), else_=1).desc(),
        AgentMessage.id.desc(),
    )


def _history(session: Session, conversation_id: uuid.UUID, limit: int) -> list[dict[str, str]]:
    if limit <= 0:
        return []
    rows = list(
        session.execute(
            select(AgentMessage)
            .where(
                AgentMessage.conversation_id == conversation_id,
                AgentMessage.role.in_(("user", "assistant")),
            )
            .order_by(*_message_order_desc())
            .limit(limit)
        ).scalars()
    )
    rows.reverse()
    return [
        {"role": row.role, "content": str(row.content)[:1200]}
        for row in rows
        if row.role in ("user", "assistant")
    ]


def _make_action_executor(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
) -> Callable[[AgentProposedAction], dict[str, object]]:
    def execute(action: AgentProposedAction) -> dict[str, object]:
        parameters = action.parameters
        try:
            constraints = PricingConstraints.model_validate(parameters.get("constraints"))
            saved_parameters = parameters.get("saved_constraints")
            saved_constraints = PricingConstraints.model_validate(
                saved_parameters if saved_parameters is not None else parameters.get("constraints")
            )
            horizon = int(parameters.get("horizon_days"))
        except (TypeError, ValueError) as exc:
            raise AppError(
                "The approved pricing parameters are invalid.",
                code="approval_invalid_parameters",
                status_code=422,
            ) from exc

        as_of = hotel_today(hotel.timezone)
        pricing_service.assert_generate_ready(
            session, hotel, profile_id, as_of, horizon, constraints
        )
        snapshot = pricing_service.config_snapshot(session, hotel, profile_id)
        current = PricingConstraints.model_validate(snapshot["constraints"])
        stale = current != saved_constraints
        if stale and saved_parameters is None:
            # Proposals created before saved snapshots were recorded stored a
            # strategy override in ``constraints``. Keep those executable while
            # still detecting changes to every other saved setting.
            stale = current.model_dump(exclude={"strategy"}) != saved_constraints.model_dump(
                exclude={"strategy"}
            )
        if stale:
            raise AppError(
                "Saved pricing constraints changed after approval. Regenerate the proposal "
                "before approving it.",
                code="approval_stale_constraints",
                status_code=409,
            )

        try:
            with session.begin_nested():
                response = pricing_service.generate(
                    session,
                    hotel,
                    profile_id,
                    as_of,
                    PricingGenerateRequest(horizon_days=horizon, constraints=constraints),
                    # Approved proposals execute the immutable requested
                    # parameters without silently rewriting saved settings.
                    persist_config=False,
                )
        except AppError:
            raise

        run = response.run
        summary = response.summary
        if run is None or summary is None:
            raise AppError(
                "The pricing recommendation run could not be created.",
                code="pricing_run_missing",
                status_code=500,
            )
        return {
            "status": "completed",
            "pricing_run_id": str(run.id),
            "execution_result": {
                "pricing_run_id": str(run.id),
                "version": run.version,
                "strategy": summary.strategy,
                "horizon_days": run.horizon_days,
                "days_priced": summary.days_priced,
                "baseline_revenue": summary.baseline_revenue,
                "recommended_revenue": summary.recommended_revenue,
                "revenue_change_pct": summary.revenue_change_pct,
            },
            "answer": (
                f"Created pricing recommendation run v{run.version} for the "
                f"{run.horizon_days}-day {summary.strategy} strategy. The run is advisory: "
                "no rates were pushed to a channel manager and no existing reservation was "
                "repriced."
            ),
        }

    return execute


def list_conversations(
    session: Session, hotel: Hotel, profile_id: uuid.UUID
) -> list[AgentConversationSummary]:
    hotel_service.require_member(session, hotel.organization_id, profile_id)
    rows = session.execute(
        select(AgentConversation)
        .where(
            AgentConversation.organization_id == hotel.organization_id,
            AgentConversation.hotel_id == hotel.id,
            AgentConversation.created_by == profile_id,
        )
        .order_by(AgentConversation.updated_at.desc())
        .limit(50)
    ).scalars()
    return [_conversation_summary(row) for row in rows]


def get_conversation(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
    conversation_id: uuid.UUID,
) -> AgentConversationDetail:
    hotel_service.require_member(session, hotel.organization_id, profile_id)
    conversation = _get_conversation_row(session, hotel, conversation_id, profile_id)
    messages = session.execute(
        select(AgentMessage)
        .where(AgentMessage.conversation_id == conversation.id)
        .order_by(*_message_order_asc())
        .limit(200)
    ).scalars()
    approvals = list(
        session.execute(
            select(AgentApproval)
            .where(AgentApproval.conversation_id == conversation.id)
            .order_by(AgentApproval.created_at.desc())
            .limit(20)
        ).scalars()
    )
    summaries = [_approval_summary(row) for row in approvals]
    pending = next((item for item in summaries if item.status == "pending"), None)
    return AgentConversationDetail(
        conversation=_conversation_summary(conversation),
        messages=[_message_summary(row) for row in messages],
        approvals=summaries,
        pending_approval=pending,
    )


def list_approvals(
    session: Session, hotel: Hotel, profile_id: uuid.UUID, limit: int = 20
) -> list[AgentApprovalSummary]:
    role = hotel_service.require_member(session, hotel.organization_id, profile_id)
    statement = select(AgentApproval).where(
        AgentApproval.organization_id == hotel.organization_id,
        AgentApproval.hotel_id == hotel.id,
    )
    # RLS already limits non-management roles to their own conversations.
    # Avoid joining conversations here: creators are the only users allowed to
    # read another user's conversation, which would hide approvals that an
    # owner or admin is allowed to manage.
    if role not in hotel_service.MANAGEMENT_ROLES:
        statement = statement.where(
            AgentApproval.conversation_id.in_(
                select(AgentConversation.id).where(AgentConversation.created_by == profile_id)
            )
        )
    rows = session.execute(
        statement.order_by(AgentApproval.created_at.desc()).limit(max(1, min(limit, 100)))
    ).scalars()
    return [_approval_summary(row) for row in rows]


def query(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
    settings: Settings,
    payload: AgentQueryRequest,
) -> AgentQueryResponse:
    role = hotel_service.require_member(session, hotel.organization_id, profile_id)
    if len(payload.message) > settings.agent_max_input_chars:
        raise AppError(
            f"Messages are limited to {settings.agent_max_input_chars} characters.",
            code="message_too_long",
            status_code=422,
        )

    started = time.perf_counter()
    if payload.conversation_id is not None:
        conversation = _get_conversation_row(session, hotel, payload.conversation_id, profile_id)
    else:
        conversation_id = uuid.uuid4()
        session.execute(
            insert(AgentConversation).values(
                id=conversation_id,
                organization_id=hotel.organization_id,
                hotel_id=hotel.id,
                created_by=profile_id,
                title=_conversation_title(payload.message),
            )
        )
        conversation = session.execute(
            select(AgentConversation).where(AgentConversation.id == conversation_id)
        ).scalar_one()

    history = _history(session, conversation.id, settings.agent_max_history_messages)
    user_message = _insert_message(
        session,
        hotel=hotel,
        conversation_id=conversation.id,
        profile_id=profile_id,
        role="user",
        content=payload.message,
    )
    run = _insert_run(
        session,
        hotel=hotel,
        conversation_id=conversation.id,
        profile_id=profile_id,
        input_chars=len(payload.message),
        prompt_version=PROMPT_VERSION,
    )

    as_of = hotel_today(hotel.timezone)
    state = AgentState(
        organization_id=str(hotel.organization_id),
        hotel_id=str(hotel.id),
        user_id=str(profile_id),
        role=role,
        hotel_name=hotel.name,
        currency=hotel.currency,
        timezone=hotel.timezone,
        as_of=as_of.isoformat(),
        message=payload.message,
        history=history,
        mode="guided",
        provider="deterministic",
    )

    ctx = ToolContext(
        session=session,
        hotel=hotel,
        profile_id=profile_id,
        settings=settings,
        as_of=as_of,
        deadline=time.monotonic() + settings.agent_max_runtime_seconds,
    )
    runtime = AgentRuntime(
        ctx=ctx,
        client=llm.OpenAICompatibleClient(settings),
        interactive=True,
        action_executor=_make_action_executor(session, hotel, profile_id),
    )
    graph = build_graph(runtime)
    config = {"configurable": {"thread_id": str(run.id)}}
    final = state
    try:
        output = graph.invoke(state.model_dump(mode="json"), config)
        snapshot = graph.get_state(config)
        values = snapshot.values if snapshot is not None else output
        allowed = set(AgentState.model_fields)
        final = AgentState.model_validate(
            {key: value for key, value in dict(values).items() if key in allowed}
        )
    except Exception as exc:  # noqa: BLE001 - return a safe failure to the user
        logger.error("agent_graph_failed error_type=%s", type(exc).__name__)
        final = state.model_copy(
            update={
                "mode": "guided_fallback",
                "error_code": "agent_failed",
                "approval_status": "failed",
                "warnings": [
                    *state.warnings,
                    "The analysis workflow could not complete. No pricing run was created.",
                ],
                "answer": (
                    "The analysis could not be completed. No prices were changed and no "
                    "existing reservation was repriced. Try a narrower question or retry."
                ),
            }
        )

    approval: AgentApproval | None = None
    if (
        final.proposed_action is not None
        and final.approval_status == "pending"
        and not final.answer
    ):
        # Interactive graphs pause at the approval interrupt before synthesis.
        final = final.model_copy(update={"answer": proposal_pending_answer(final)})
    if final.proposed_action is not None and final.approval_status == "pending":
        approval = _insert_approval(
            session,
            hotel=hotel,
            conversation_id=conversation.id,
            run_id=run.id,
            profile_id=profile_id,
            action=final.proposed_action,
            ttl_minutes=settings.agent_approval_ttl_minutes,
        )
        final = final.model_copy(update={"approval_id": str(approval.id)})
        run_status = "awaiting_approval"
        stage = "awaiting_approval"
    elif final.approval_status in ("failed", "rejected"):
        run_status = "failed"
        stage = "failed"
    else:
        run_status = "completed"
        stage = "completed"

    latency_ms = int((time.perf_counter() - started) * 1000)
    run = _finalize_run(
        session,
        run,
        final,
        status=run_status,
        latency_ms=latency_ms,
        error_code=final.error_code,
    )
    assistant_message = _insert_message(
        session,
        hotel=hotel,
        conversation_id=conversation.id,
        profile_id=profile_id,
        role="assistant",
        content=final.answer or "The analysis did not produce an answer.",
        run_id=run.id,
        mode=final.mode,
        evidence=final.evidence,
        tool_runs=final.tool_runs,
        proposed_action=final.proposed_action,
    )
    _upsert_workflow_state(
        session,
        hotel=hotel,
        conversation_id=conversation.id,
        run_id=run.id,
        stage=stage,
        state=final,
    )
    _touch_conversation(session, conversation.id)
    conversation = session.execute(
        select(AgentConversation).where(AgentConversation.id == conversation.id)
    ).scalar_one()

    return AgentQueryResponse(
        conversation=_conversation_summary(conversation),
        user_message=_message_summary(user_message),
        assistant_message=_message_summary(assistant_message),
        run=_run_summary(run),
        approval=_approval_summary(approval) if approval is not None else None,
    )


def _fail_pending_approval(
    session: Session,
    *,
    hotel: Hotel,
    approval: AgentApproval,
    profile_id: uuid.UUID,
    now: datetime,
    status: str,
    error_code: str,
    answer: str,
    state: AgentState | None = None,
) -> AgentApprovalSummary:
    """Record a terminal failure and keep the approval, run and workflow aligned."""

    approval.status = status
    approval.decided_by = profile_id
    approval.decided_at = now
    approval.error_code = error_code
    run_row = session.execute(
        select(AgentRun).where(AgentRun.id == approval.run_id)
    ).scalar_one_or_none()
    if run_row is not None:
        session.execute(
            update(AgentRun)
            .where(AgentRun.id == run_row.id)
            .values(status="failed", error_code=error_code, completed_at=now)
        )
    workflow = session.execute(
        select(AgentWorkflowState).where(AgentWorkflowState.run_id == approval.run_id)
    ).scalar_one_or_none()
    if workflow is not None:
        if state is not None:
            _upsert_workflow_state(
                session,
                hotel=hotel,
                conversation_id=approval.conversation_id,
                run_id=approval.run_id,
                stage="failed",
                state=state,
            )
        else:
            session.execute(
                update(AgentWorkflowState)
                .where(AgentWorkflowState.run_id == approval.run_id)
                .values(stage="failed")
            )
    _insert_message(
        session,
        hotel=hotel,
        conversation_id=approval.conversation_id,
        profile_id=profile_id,
        role="assistant",
        content=answer,
        run_id=approval.run_id,
        mode=state.mode if state is not None else "guided",
    )
    session.flush()
    return _approval_summary(approval)


def decide_approval(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
    settings: Settings,
    approval_id: uuid.UUID,
    decision: str,
) -> AgentApprovalSummary:
    role = hotel_service.require_management(session, hotel.organization_id, profile_id)
    approval = session.execute(
        select(AgentApproval)
        .where(
            AgentApproval.id == approval_id,
            AgentApproval.organization_id == hotel.organization_id,
            AgentApproval.hotel_id == hotel.id,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if approval is None:
        raise AppError("Approval not found.", code="approval_not_found", status_code=404)
    if approval.status != "pending":
        raise AppError(
            "This approval has already been decided.",
            code="approval_already_decided",
            status_code=409,
        )
    now = datetime.now(UTC)
    if approval.expires_at <= now:
        expired_state: AgentState | None = None
        workflow = session.execute(
            select(AgentWorkflowState).where(AgentWorkflowState.run_id == approval.run_id)
        ).scalar_one_or_none()
        if workflow is not None:
            try:
                expired_state = AgentState.model_validate(workflow.state).model_copy(
                    update={
                        "approval_status": "failed",
                        "error_code": "approval_expired",
                        "answer": (
                            "This approval expired before it was decided. No pricing run "
                            "was created; ask again to prepare a new proposal."
                        ),
                    }
                )
            except Exception:  # noqa: BLE001
                expired_state = None
        return _fail_pending_approval(
            session,
            hotel=hotel,
            approval=approval,
            profile_id=profile_id,
            now=now,
            status="expired",
            error_code="approval_expired",
            answer=(
                "This approval expired before it was decided. No pricing run was created; "
                "ask again to prepare a new proposal."
            ),
            state=expired_state,
        )

    canonical = json.dumps(
        approval.action_params, sort_keys=True, separators=(",", ":"), default=str
    )
    expected_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(expected_hash, approval.parameter_hash):
        return _fail_pending_approval(
            session,
            hotel=hotel,
            approval=approval,
            profile_id=profile_id,
            now=now,
            status="failed",
            error_code="approval_tampered",
            answer=(
                "The proposal parameters did not match the recorded approval, so no pricing "
                "run was created."
            ),
        )

    workflow = session.execute(
        select(AgentWorkflowState).where(AgentWorkflowState.run_id == approval.run_id)
    ).scalar_one_or_none()
    if workflow is None:
        return _fail_pending_approval(
            session,
            hotel=hotel,
            approval=approval,
            profile_id=profile_id,
            now=now,
            status="failed",
            error_code="workflow_state_missing",
            answer=(
                "The durable workflow state for this approval is missing, so no pricing run "
                "was created."
            ),
        )

    try:
        state = AgentState.model_validate(workflow.state)
    except Exception:  # noqa: BLE001
        return _fail_pending_approval(
            session,
            hotel=hotel,
            approval=approval,
            profile_id=profile_id,
            now=now,
            status="failed",
            error_code="workflow_state_invalid",
            answer=(
                "The durable workflow state for this approval is invalid, so no pricing run "
                "was created."
            ),
        )

    approved_action = _action_from_approval(approval)
    state = state.model_copy(
        update={
            "user_id": str(profile_id),
            "role": role,
            "approval_decision": decision,
            "resume_stage": "action" if decision == "approved" else "rejected",
            "as_of": hotel_today(hotel.timezone).isoformat(),
            # Execute exactly the immutable parameters that were approved, not a
            # possibly different action object rehydrated from workflow state.
            "proposed_action": approved_action if decision == "approved" else None,
        }
    )

    runtime = AgentRuntime(
        ctx=ToolContext(
            session=session,
            hotel=hotel,
            profile_id=profile_id,
            settings=settings,
            as_of=date.fromisoformat(state.as_of),
            deadline=time.monotonic() + settings.agent_max_runtime_seconds,
        ),
        client=llm.OpenAICompatibleClient(settings),
        interactive=False,
        action_executor=(
            _make_action_executor(session, hotel, profile_id) if decision == "approved" else None
        ),
    )
    graph = build_graph(runtime)
    final = state
    # Graph execution may write a pricing run before a later step fails. Keep
    # those writes in a savepoint so a failed workflow cannot commit a plan.
    savepoint = session.begin_nested()
    try:
        output = graph.invoke(state.model_dump(mode="json"))
        allowed = set(AgentState.model_fields)
        final = AgentState.model_validate(
            {key: value for key, value in dict(output).items() if key in allowed}
        )
    except Exception as exc:  # noqa: BLE001
        savepoint.rollback()
        logger.error("agent_resume_failed error_type=%s", type(exc).__name__)
        final = state.model_copy(
            update={
                "approval_status": "failed",
                "error_code": "resume_failed",
                "answer": (
                    "The approved pricing recommendation could not be executed. No prices "
                    "were changed and no existing reservation was repriced."
                ),
            }
        )
    else:
        if final.approval_status == "completed":
            savepoint.commit()
        else:
            # Roll back a partial pricing write when the workflow reports failure.
            savepoint.rollback()

    approval.decided_by = profile_id
    approval.decided_at = now
    if final.approval_status == "completed":
        approval.status = "completed"
        approval.execution_result = final.execution_result
        if final.action_run_id:
            try:
                approval.executed_run_id = uuid.UUID(final.action_run_id)
            except ValueError:
                approval.executed_run_id = None
        run_status = "completed"
        stage = "completed"
    elif final.approval_status == "rejected":
        approval.status = "rejected"
        run_status = "completed"
        stage = "rejected"
    else:
        approval.status = "failed"
        approval.error_code = final.error_code or "action_failed"
        approval.execution_result = final.execution_result
        run_status = "failed"
        stage = "failed"

    run_row = session.execute(select(AgentRun).where(AgentRun.id == approval.run_id)).scalar_one()
    _finalize_run(
        session,
        run_row,
        final,
        status=run_status,
        latency_ms=run_row.latency_ms,
        error_code=final.error_code,
    )
    _insert_message(
        session,
        hotel=hotel,
        conversation_id=approval.conversation_id,
        profile_id=profile_id,
        role="assistant",
        content=final.answer or "The approval decision was recorded.",
        run_id=approval.run_id,
        mode=final.mode,
        evidence=final.evidence,
        tool_runs=final.tool_runs,
        proposed_action=None,
    )
    _upsert_workflow_state(
        session,
        hotel=hotel,
        conversation_id=approval.conversation_id,
        run_id=approval.run_id,
        stage=stage,
        state=final,
    )
    _touch_conversation(session, approval.conversation_id)
    session.flush()
    return _approval_summary(approval)
