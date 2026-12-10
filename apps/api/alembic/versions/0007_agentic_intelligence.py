"""Agent conversations, runs, durable workflow state, and human approvals.

Revision ID: 0007_agentic_intelligence
Revises: 0006_pricing_recommendations
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007_agentic_intelligence"
down_revision: str | None = "0006_pricing_recommendations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "revora_app"


def upgrade() -> None:
    # M6 correction: the scenario comparison is stored with each run so older
    # runs remain readable after the comparison was added.
    op.add_column(
        "pricing_recommendation_runs",
        sa.Column(
            "scenarios",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )

    op.create_table(
        "agent_conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("hotel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(title) BETWEEN 1 AND 160", name="agent_conversation_title_length"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["public.organizations.id"],
            name="fk_agent_conversations_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hotel_id"],
            ["public.hotels.id"],
            name="fk_agent_conversations_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["public.profiles.id"],
            name="fk_agent_conversations_created_by_profiles",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_agent_conversations"),
    )
    op.create_index(
        "ix_agent_conversations_organization_id", "agent_conversations", ["organization_id"]
    )
    op.create_index(
        "ix_agent_conversations_hotel_updated", "agent_conversations", ["hotel_id", "updated_at"]
    )

    op.create_table(
        "agent_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("hotel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("mode", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=True),
        sa.Column("model", sa.String(length=120), nullable=True),
        sa.Column("prompt_version", sa.String(length=40), nullable=False),
        sa.Column("iterations", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("tool_call_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("input_chars", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column(
            "execution_summary",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "mode IN ('llm', 'guided', 'guided_fallback')", name="agent_run_mode_allowed"
        ),
        sa.CheckConstraint(
            "status IN ('running', 'completed', 'awaiting_approval', 'failed')",
            name="agent_run_status_allowed",
        ),
        sa.CheckConstraint("iterations >= 0", name="agent_run_iterations_non_negative"),
        sa.CheckConstraint("tool_call_count >= 0", name="agent_run_tool_calls_non_negative"),
        sa.CheckConstraint("input_chars >= 0", name="agent_run_input_chars_non_negative"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["public.organizations.id"],
            name="fk_agent_runs_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hotel_id"],
            ["public.hotels.id"],
            name="fk_agent_runs_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["public.agent_conversations.id"],
            name="fk_agent_runs_conversation_id_agent_conversations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_by"],
            ["public.profiles.id"],
            name="fk_agent_runs_run_by_profiles",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_agent_runs"),
    )
    op.create_index(
        "ix_agent_runs_conversation_created", "agent_runs", ["conversation_id", "created_at"]
    )
    op.create_index(
        "ix_agent_runs_organization_created", "agent_runs", ["organization_id", "created_at"]
    )

    op.create_table(
        "agent_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("hotel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("mode", sa.String(length=24), nullable=True),
        sa.Column(
            "evidence",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "tool_runs",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("proposed_action", postgresql.JSONB(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "role IN ('user', 'assistant', 'system')", name="agent_message_role_allowed"
        ),
        sa.CheckConstraint(
            "char_length(content) BETWEEN 1 AND 12000", name="agent_message_content_length"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["public.organizations.id"],
            name="fk_agent_messages_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hotel_id"],
            ["public.hotels.id"],
            name="fk_agent_messages_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["public.agent_conversations.id"],
            name="fk_agent_messages_conversation_id_agent_conversations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["public.agent_runs.id"],
            name="fk_agent_messages_run_id_agent_runs",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["public.profiles.id"],
            name="fk_agent_messages_created_by_profiles",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_agent_messages"),
    )
    op.create_index(
        "ix_agent_messages_conversation_created",
        "agent_messages",
        ["conversation_id", "created_at"],
    )

    op.create_table(
        "agent_workflow_states",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("hotel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("stage", sa.String(length=32), nullable=False),
        sa.Column("state", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "stage IN ('awaiting_approval', 'approved', 'rejected', 'completed', 'failed')",
            name="agent_workflow_stage_allowed",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["public.organizations.id"],
            name="fk_agent_workflow_states_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hotel_id"],
            ["public.hotels.id"],
            name="fk_agent_workflow_states_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["public.agent_conversations.id"],
            name="fk_agent_workflow_states_conversation_id_agent_conversations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["public.agent_runs.id"],
            name="fk_agent_workflow_states_run_id_agent_runs",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_agent_workflow_states"),
        sa.UniqueConstraint("run_id", name="uq_agent_workflow_states_run_id"),
    )
    op.create_index(
        "ix_agent_workflow_states_conversation_id",
        "agent_workflow_states",
        ["conversation_id"],
    )

    op.create_table(
        "agent_approvals",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("hotel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action_kind", sa.String(length=64), nullable=False),
        sa.Column("action_title", sa.String(length=160), nullable=False),
        sa.Column("action_description", sa.Text(), nullable=False),
        sa.Column("action_params", postgresql.JSONB(), nullable=False),
        sa.Column("parameter_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("requested_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("decided_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("executed_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "execution_result",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action_kind = 'pricing_recommendation_generation'",
            name="agent_approval_action_kind_allowed",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired', 'completed', 'failed')",
            name="agent_approval_status_allowed",
        ),
        sa.CheckConstraint(
            "char_length(parameter_hash) = 64", name="agent_approval_parameter_hash_length"
        ),
        sa.CheckConstraint(
            "(status = 'pending' AND decided_by IS NULL AND decided_at IS NULL) "
            "OR (status <> 'pending' AND decided_by IS NOT NULL AND decided_at IS NOT NULL)",
            name="agent_approval_decision_consistency",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["public.organizations.id"],
            name="fk_agent_approvals_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hotel_id"],
            ["public.hotels.id"],
            name="fk_agent_approvals_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["public.agent_conversations.id"],
            name="fk_agent_approvals_conversation_id_agent_conversations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["public.agent_runs.id"],
            name="fk_agent_approvals_run_id_agent_runs",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by"],
            ["public.profiles.id"],
            name="fk_agent_approvals_requested_by_profiles",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"],
            ["public.profiles.id"],
            name="fk_agent_approvals_decided_by_profiles",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["executed_run_id"],
            ["public.pricing_recommendation_runs.id"],
            name="fk_agent_approvals_executed_run_id_pricing_runs",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_agent_approvals"),
        sa.UniqueConstraint("run_id", name="uq_agent_approvals_run_id"),
    )
    op.create_index(
        "ix_agent_approvals_conversation_created",
        "agent_approvals",
        ["conversation_id", "created_at"],
    )
    op.create_index(
        "ix_agent_approvals_organization_status",
        "agent_approvals",
        ["organization_id", "status"],
    )

    op.execute(
        """
        CREATE TRIGGER agent_conversations_set_updated_at
        BEFORE UPDATE ON public.agent_conversations
        FOR EACH ROW
        EXECUTE FUNCTION app.set_updated_at();

        CREATE TRIGGER agent_workflow_states_set_updated_at
        BEFORE UPDATE ON public.agent_workflow_states
        FOR EACH ROW
        EXECUTE FUNCTION app.set_updated_at();

        CREATE OR REPLACE FUNCTION app.guard_agent_approval()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, public
        AS $$
        BEGIN
            IF TG_OP = 'INSERT' THEN
                IF NEW.status <> 'pending'
                   OR NEW.decided_by IS NOT NULL
                   OR NEW.decided_at IS NOT NULL
                   OR NEW.executed_run_id IS NOT NULL
                   OR NEW.error_code IS NOT NULL THEN
                    RAISE EXCEPTION 'agent approvals must start pending'
                        USING ERRCODE = '23514';
                END IF;
            ELSIF TG_OP = 'UPDATE' THEN
                -- Decided approvals are terminal and cannot be replayed or rewritten.
                IF OLD.status IN ('rejected', 'expired', 'completed', 'failed') THEN
                    RAISE EXCEPTION 'agent approval is terminal'
                        USING ERRCODE = '23514';
                END IF;
                IF NEW.status IS DISTINCT FROM OLD.status THEN
                    IF OLD.status = 'pending'
                       AND NEW.status NOT IN (
                           'approved', 'rejected', 'expired', 'failed', 'completed'
                       ) THEN
                        RAISE EXCEPTION 'invalid agent approval transition'
                            USING ERRCODE = '23514';
                    END IF;
                    IF OLD.status = 'approved'
                       AND NEW.status NOT IN ('completed', 'failed') THEN
                        RAISE EXCEPTION 'invalid agent approval transition'
                            USING ERRCODE = '23514';
                    END IF;
                END IF;
                -- The proposed action and its identity are immutable once persisted.
                IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
                   OR NEW.hotel_id IS DISTINCT FROM OLD.hotel_id
                   OR NEW.conversation_id IS DISTINCT FROM OLD.conversation_id
                   OR NEW.run_id IS DISTINCT FROM OLD.run_id
                   OR NEW.action_kind IS DISTINCT FROM OLD.action_kind
                   OR NEW.action_title IS DISTINCT FROM OLD.action_title
                   OR NEW.action_description IS DISTINCT FROM OLD.action_description
                   OR NEW.action_params IS DISTINCT FROM OLD.action_params
                   OR NEW.parameter_hash IS DISTINCT FROM OLD.parameter_hash
                   OR NEW.requested_by IS DISTINCT FROM OLD.requested_by
                   OR NEW.expires_at IS DISTINCT FROM OLD.expires_at THEN
                    RAISE EXCEPTION 'agent approval parameters are immutable'
                        USING ERRCODE = '23514';
                END IF;
            END IF;

            IF NEW.executed_run_id IS NOT NULL THEN
                IF NOT EXISTS (
                    SELECT 1 FROM public.pricing_recommendation_runs AS run
                    WHERE run.id = NEW.executed_run_id
                      AND run.organization_id = NEW.organization_id
                      AND run.hotel_id = NEW.hotel_id
                ) THEN
                    RAISE EXCEPTION 'executed pricing run must match approval tenant'
                        USING ERRCODE = '23514';
                END IF;
            END IF;

            RETURN NEW;
        END;
        $$;

        CREATE TRIGGER agent_approvals_guard
        BEFORE INSERT OR UPDATE ON public.agent_approvals
        FOR EACH ROW
        EXECUTE FUNCTION app.guard_agent_approval();
        """
    )

    op.execute(
        f"""
        REVOKE ALL ON TABLE public.agent_conversations FROM PUBLIC;
        REVOKE ALL ON TABLE public.agent_runs FROM PUBLIC;
        REVOKE ALL ON TABLE public.agent_messages FROM PUBLIC;
        REVOKE ALL ON TABLE public.agent_workflow_states FROM PUBLIC;
        REVOKE ALL ON TABLE public.agent_approvals FROM PUBLIC;

        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.agent_conversations, '
                    'public.agent_runs, public.agent_messages, '
                    'public.agent_workflow_states, public.agent_approvals FROM anon';
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.agent_conversations, '
                    'public.agent_runs, public.agent_messages, '
                    'public.agent_workflow_states, public.agent_approvals FROM authenticated';
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.agent_conversations, '
                    'public.agent_runs, public.agent_messages, '
                    'public.agent_workflow_states, public.agent_approvals FROM service_role';
            END IF;
        END
        $$;

        GRANT SELECT, INSERT ON TABLE public.agent_conversations TO {APP_ROLE};
        GRANT UPDATE (title) ON TABLE public.agent_conversations TO {APP_ROLE};

        GRANT SELECT, INSERT ON TABLE public.agent_runs TO {APP_ROLE};
        GRANT UPDATE (
            mode, status, provider, model, completed_at, iterations, tool_call_count,
            prompt_tokens, completion_tokens, latency_ms, error_code, execution_summary
        ) ON TABLE public.agent_runs TO {APP_ROLE};

        GRANT SELECT, INSERT ON TABLE public.agent_messages TO {APP_ROLE};

        GRANT SELECT, INSERT ON TABLE public.agent_workflow_states TO {APP_ROLE};
        GRANT UPDATE (stage, state) ON TABLE public.agent_workflow_states TO {APP_ROLE};

        GRANT SELECT, INSERT ON TABLE public.agent_approvals TO {APP_ROLE};
        GRANT UPDATE (
            status, decided_by, decided_at, executed_run_id, execution_result, error_code
        ) ON TABLE public.agent_approvals TO {APP_ROLE};

        -- M6 correction: runtime updates may touch only pricing constraint
        -- values. Identity, ownership, and timestamps remain immutable.
        REVOKE UPDATE ON TABLE public.pricing_configs FROM {APP_ROLE};
        GRANT UPDATE (
            min_rate, max_rate, max_change_pct, elasticity, rounding, strategy, updated_by
        ) ON TABLE public.pricing_configs TO {APP_ROLE};

        ALTER TABLE public.agent_conversations ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.agent_conversations FORCE ROW LEVEL SECURITY;
        ALTER TABLE public.agent_runs ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.agent_runs FORCE ROW LEVEL SECURITY;
        ALTER TABLE public.agent_messages ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.agent_messages FORCE ROW LEVEL SECURITY;
        ALTER TABLE public.agent_workflow_states ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.agent_workflow_states FORCE ROW LEVEL SECURITY;
        ALTER TABLE public.agent_approvals ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.agent_approvals FORCE ROW LEVEL SECURITY;

        CREATE POLICY agent_conversations_select ON public.agent_conversations
        FOR SELECT TO {APP_ROLE}
        USING (
            created_by = app.current_user_id()
            AND app.is_org_member(organization_id)
        );

        CREATE POLICY agent_conversations_insert ON public.agent_conversations
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            created_by = app.current_user_id()
            AND app.is_org_member(organization_id)
            AND EXISTS (
                SELECT 1 FROM public.hotels AS hotel
                WHERE hotel.id = agent_conversations.hotel_id
                  AND hotel.organization_id = agent_conversations.organization_id
            )
        );

        CREATE POLICY agent_conversations_update ON public.agent_conversations
        FOR UPDATE TO {APP_ROLE}
        USING (
            created_by = app.current_user_id()
            AND app.is_org_member(organization_id)
        )
        WITH CHECK (
            created_by = app.current_user_id()
            AND app.is_org_member(organization_id)
        );

        CREATE POLICY agent_runs_select ON public.agent_runs
        FOR SELECT TO {APP_ROLE}
        USING (
            app.is_org_member(organization_id)
            AND EXISTS (
                SELECT 1 FROM public.agent_conversations AS conversation
                WHERE conversation.id = agent_runs.conversation_id
                  AND conversation.organization_id = agent_runs.organization_id
                  AND conversation.hotel_id = agent_runs.hotel_id
                  AND (
                      conversation.created_by = app.current_user_id()
                      OR (
                          app.has_org_role(
                              agent_runs.organization_id, ARRAY['owner', 'admin']::text[]
                          )
                          AND EXISTS (
                              SELECT 1 FROM public.agent_approvals AS approval
                              WHERE approval.run_id = agent_runs.id
                          )
                      )
                  )
            )
        );

        CREATE POLICY agent_runs_insert ON public.agent_runs
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            run_by = app.current_user_id()
            AND app.is_org_member(organization_id)
            AND EXISTS (
                SELECT 1 FROM public.agent_conversations AS conversation
                WHERE conversation.id = agent_runs.conversation_id
                  AND conversation.organization_id = agent_runs.organization_id
                  AND conversation.hotel_id = agent_runs.hotel_id
            )
        );

        CREATE POLICY agent_runs_update ON public.agent_runs
        FOR UPDATE TO {APP_ROLE}
        USING (
            app.is_org_member(organization_id)
            AND (
                run_by = app.current_user_id()
                OR app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
            )
            AND EXISTS (
                SELECT 1 FROM public.agent_conversations AS conversation
                WHERE conversation.id = agent_runs.conversation_id
                  AND conversation.organization_id = agent_runs.organization_id
                  AND conversation.hotel_id = agent_runs.hotel_id
            )
        )
        WITH CHECK (
            app.is_org_member(organization_id)
            AND (
                run_by = app.current_user_id()
                OR app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
            )
            AND EXISTS (
                SELECT 1 FROM public.agent_conversations AS conversation
                WHERE conversation.id = agent_runs.conversation_id
                  AND conversation.organization_id = agent_runs.organization_id
                  AND conversation.hotel_id = agent_runs.hotel_id
            )
        );

        CREATE POLICY agent_messages_select ON public.agent_messages
        FOR SELECT TO {APP_ROLE}
        USING (
            app.is_org_member(organization_id)
            AND EXISTS (
                SELECT 1 FROM public.agent_conversations AS conversation
                WHERE conversation.id = agent_messages.conversation_id
                  AND conversation.organization_id = agent_messages.organization_id
                  AND conversation.hotel_id = agent_messages.hotel_id
                  AND conversation.created_by = app.current_user_id()
            )
        );

        CREATE POLICY agent_messages_insert ON public.agent_messages
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            created_by = app.current_user_id()
            AND app.is_org_member(organization_id)
            AND EXISTS (
                SELECT 1 FROM public.agent_conversations AS conversation
                WHERE conversation.id = agent_messages.conversation_id
                  AND conversation.organization_id = agent_messages.organization_id
                  AND conversation.hotel_id = agent_messages.hotel_id
            )
            AND (
                run_id IS NULL
                OR EXISTS (
                    SELECT 1 FROM public.agent_runs AS run
                    WHERE run.id = agent_messages.run_id
                      AND run.organization_id = agent_messages.organization_id
                      AND run.hotel_id = agent_messages.hotel_id
                      AND run.conversation_id = agent_messages.conversation_id
                )
            )
        );

        CREATE POLICY agent_workflow_states_select ON public.agent_workflow_states
        FOR SELECT TO {APP_ROLE}
        USING (
            app.is_org_member(organization_id)
            AND EXISTS (
                SELECT 1 FROM public.agent_runs AS run
                WHERE run.id = agent_workflow_states.run_id
                  AND run.organization_id = agent_workflow_states.organization_id
                  AND run.hotel_id = agent_workflow_states.hotel_id
                  AND run.conversation_id = agent_workflow_states.conversation_id
                  AND (
                      run.run_by = app.current_user_id()
                      OR (
                          app.has_org_role(
                              agent_workflow_states.organization_id,
                              ARRAY['owner', 'admin']::text[]
                          )
                          AND EXISTS (
                              SELECT 1 FROM public.agent_approvals AS approval
                              WHERE approval.run_id = agent_workflow_states.run_id
                          )
                      )
                  )
            )
        );

        CREATE POLICY agent_workflow_states_insert ON public.agent_workflow_states
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            app.is_org_member(organization_id)
            AND EXISTS (
                SELECT 1 FROM public.agent_runs AS run
                WHERE run.id = agent_workflow_states.run_id
                  AND run.organization_id = agent_workflow_states.organization_id
                  AND run.hotel_id = agent_workflow_states.hotel_id
                  AND run.conversation_id = agent_workflow_states.conversation_id
                  AND (
                      run.run_by = app.current_user_id()
                      OR app.has_org_role(
                          agent_workflow_states.organization_id,
                          ARRAY['owner', 'admin']::text[]
                      )
                  )
            )
        );

        CREATE POLICY agent_workflow_states_update ON public.agent_workflow_states
        FOR UPDATE TO {APP_ROLE}
        USING (
            app.is_org_member(organization_id)
            AND EXISTS (
                SELECT 1 FROM public.agent_runs AS run
                WHERE run.id = agent_workflow_states.run_id
                  AND run.organization_id = agent_workflow_states.organization_id
                  AND run.hotel_id = agent_workflow_states.hotel_id
                  AND run.conversation_id = agent_workflow_states.conversation_id
                  AND (
                      run.run_by = app.current_user_id()
                      OR app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
                  )
            )
        )
        WITH CHECK (
            app.is_org_member(organization_id)
            AND EXISTS (
                SELECT 1 FROM public.agent_runs AS run
                WHERE run.id = agent_workflow_states.run_id
                  AND run.organization_id = agent_workflow_states.organization_id
                  AND run.hotel_id = agent_workflow_states.hotel_id
                  AND run.conversation_id = agent_workflow_states.conversation_id
                  AND (
                      run.run_by = app.current_user_id()
                      OR app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
                  )
            )
        );

        CREATE POLICY agent_approvals_select ON public.agent_approvals
        FOR SELECT TO {APP_ROLE}
        USING (
            app.is_org_member(organization_id)
            AND EXISTS (
                SELECT 1 FROM public.agent_runs AS run
                WHERE run.id = agent_approvals.run_id
                  AND run.organization_id = agent_approvals.organization_id
                  AND run.hotel_id = agent_approvals.hotel_id
                  AND run.conversation_id = agent_approvals.conversation_id
            )
            AND (
                app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
                OR EXISTS (
                    SELECT 1 FROM public.agent_conversations AS conversation
                    WHERE conversation.id = agent_approvals.conversation_id
                      AND conversation.created_by = app.current_user_id()
                )
            )
        );

        CREATE POLICY agent_approvals_insert ON public.agent_approvals
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            requested_by = app.current_user_id()
            AND status = 'pending'
            AND decided_by IS NULL
            AND decided_at IS NULL
            AND executed_run_id IS NULL
            AND error_code IS NULL
            AND app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
            AND EXISTS (
                SELECT 1 FROM public.agent_runs AS run
                WHERE run.id = agent_approvals.run_id
                  AND run.organization_id = agent_approvals.organization_id
                  AND run.hotel_id = agent_approvals.hotel_id
                  AND run.conversation_id = agent_approvals.conversation_id
                  AND run.run_by = app.current_user_id()
            )
        );

        CREATE POLICY agent_approvals_update ON public.agent_approvals
        FOR UPDATE TO {APP_ROLE}
        USING (
            app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
            AND EXISTS (
                SELECT 1 FROM public.agent_runs AS run
                WHERE run.id = agent_approvals.run_id
                  AND run.organization_id = agent_approvals.organization_id
                  AND run.hotel_id = agent_approvals.hotel_id
                  AND run.conversation_id = agent_approvals.conversation_id
            )
        )
        WITH CHECK (
            decided_by = app.current_user_id()
            AND status <> 'pending'
            AND app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
            AND EXISTS (
                SELECT 1 FROM public.agent_runs AS run
                WHERE run.id = agent_approvals.run_id
                  AND run.organization_id = agent_approvals.organization_id
                  AND run.hotel_id = agent_approvals.hotel_id
                  AND run.conversation_id = agent_approvals.conversation_id
            )
        );
        """
    )


def downgrade() -> None:
    op.drop_table("agent_approvals")
    op.drop_table("agent_workflow_states")
    op.drop_table("agent_messages")
    op.drop_table("agent_runs")
    op.drop_table("agent_conversations")
    op.execute("DROP FUNCTION IF EXISTS app.guard_agent_approval();")

    # Restore the coarse 0006 grant before removing the scenarios column.
    op.execute(f"GRANT UPDATE ON TABLE public.pricing_configs TO {APP_ROLE};")
    op.drop_column("pricing_recommendation_runs", "scenarios")
