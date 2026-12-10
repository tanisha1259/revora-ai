"""Remove recursive agent RLS policies.

Revision ID: 0008_agent_rls_recursion
Revises: 0007_agentic_intelligence
Create Date: 2026-12-10

Migration 0007 created a cycle: ``agent_runs_select`` checked
``agent_approvals``, whose select policy checked ``agent_runs`` again. The
workflow-state policy re-entered the same loop through approvals. PostgreSQL
reports this as SQLSTATE 42P17 when any of those tables is queried.

This migration replaces the cross-table policy checks with narrowly scoped
``SECURITY DEFINER`` helpers owned by the migration role, which retains its
RLS bypass. The helpers carry the tenant, ownership, and role checks that the
policies used to express, while the table policies stay nonrecursive. Forced
RLS, column grants, creator-scoped privacy, and owner/admin approval access
are unchanged.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008_agent_rls_recursion"
down_revision: str | None = "0007_agentic_intelligence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "revora_app"

HELPERS = """
CREATE OR REPLACE FUNCTION app.agent_conversation_owned(
    target_conversation_id uuid,
    target_organization_id uuid,
    target_hotel_id uuid
)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT app.is_org_member(target_organization_id)
       AND EXISTS (
           SELECT 1
           FROM public.agent_conversations AS conversation
           WHERE conversation.id = target_conversation_id
             AND conversation.organization_id = target_organization_id
             AND conversation.hotel_id = target_hotel_id
             AND conversation.created_by = app.current_user_id()
       );
$$;

CREATE OR REPLACE FUNCTION app.agent_conversation_matches(
    target_conversation_id uuid,
    target_organization_id uuid,
    target_hotel_id uuid
)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT app.is_org_member(target_organization_id)
       AND EXISTS (
           SELECT 1
           FROM public.agent_conversations AS conversation
           WHERE conversation.id = target_conversation_id
             AND conversation.organization_id = target_organization_id
             AND conversation.hotel_id = target_hotel_id
       );
$$;

CREATE OR REPLACE FUNCTION app.agent_run_matches(
    target_run_id uuid,
    target_organization_id uuid,
    target_hotel_id uuid,
    target_conversation_id uuid
)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT app.is_org_member(target_organization_id)
       AND EXISTS (
           SELECT 1
           FROM public.agent_runs AS run
           WHERE run.id = target_run_id
             AND run.organization_id = target_organization_id
             AND run.hotel_id = target_hotel_id
             AND run.conversation_id = target_conversation_id
       );
$$;

CREATE OR REPLACE FUNCTION app.agent_run_visible(target_run_id uuid)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.agent_runs AS run
        JOIN public.agent_conversations AS conversation
          ON conversation.id = run.conversation_id
        WHERE run.id = target_run_id
          AND conversation.organization_id = run.organization_id
          AND conversation.hotel_id = run.hotel_id
          AND app.is_org_member(run.organization_id)
          AND (
              run.run_by = app.current_user_id()
              OR (
                  app.has_org_role(
                      run.organization_id, ARRAY['owner', 'admin']::text[]
                  )
                  AND EXISTS (
                      SELECT 1
                      FROM public.agent_approvals AS approval
                      WHERE approval.run_id = run.id
                  )
              )
          )
    );
$$;
"""

HELPER_SIGNATURES = (
    "app.agent_conversation_owned(uuid, uuid, uuid)",
    "app.agent_conversation_matches(uuid, uuid, uuid)",
    "app.agent_run_matches(uuid, uuid, uuid, uuid)",
    "app.agent_run_visible(uuid)",
)


def upgrade() -> None:
    # The helpers rely on the owning role bypassing RLS, exactly like the
    # tenancy helpers created in 0001. Fail closed if that is not true.
    op.execute(
        """
        DO $$
        DECLARE
            owner_bypasses_rls boolean;
        BEGIN
            SELECT rolsuper OR rolbypassrls INTO owner_bypasses_rls
            FROM pg_roles
            WHERE rolname = current_user;

            IF owner_bypasses_rls IS DISTINCT FROM true THEN
                RAISE EXCEPTION
                    'migration role % cannot own SECURITY DEFINER agent helpers '
                    'without SUPERUSER or BYPASSRLS',
                    current_user;
            END IF;
        END
        $$;
        """
    )

    op.execute(HELPERS)

    revokes = " ".join(
        f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC;" for signature in HELPER_SIGNATURES
    )
    grants = " ".join(
        f"GRANT EXECUTE ON FUNCTION {signature} TO {APP_ROLE};" for signature in HELPER_SIGNATURES
    )
    op.execute(revokes + "\n" + grants)

    # Supabase grants EXECUTE on new public/app functions to these roles by
    # default. Revoke them where they exist without assuming a plain
    # PostgreSQL test database has Supabase roles.
    op.execute(
        """
        DO $$
        DECLARE
            role_name text;
            signature text;
        BEGIN
            FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated', 'service_role']
            LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
                    FOREACH signature IN ARRAY ARRAY[
                        'app.agent_conversation_owned(uuid, uuid, uuid)',
                        'app.agent_conversation_matches(uuid, uuid, uuid)',
                        'app.agent_run_matches(uuid, uuid, uuid, uuid)',
                        'app.agent_run_visible(uuid)'
                    ]
                    LOOP
                        EXECUTE format(
                            'REVOKE ALL ON FUNCTION %s FROM %I', signature, role_name
                        );
                    END LOOP;
                END IF;
            END LOOP;
        END
        $$;
        """
    )

    op.execute(
        f"""
        DROP POLICY IF EXISTS agent_runs_select ON public.agent_runs;
        CREATE POLICY agent_runs_select ON public.agent_runs
        FOR SELECT TO {APP_ROLE}
        USING (
            app.is_org_member(organization_id)
            AND app.agent_run_visible(id)
        );

        DROP POLICY IF EXISTS agent_messages_select ON public.agent_messages;
        CREATE POLICY agent_messages_select ON public.agent_messages
        FOR SELECT TO {APP_ROLE}
        USING (
            app.is_org_member(organization_id)
            AND app.agent_conversation_owned(
                conversation_id, organization_id, hotel_id
            )
        );

        DROP POLICY IF EXISTS agent_messages_insert ON public.agent_messages;
        CREATE POLICY agent_messages_insert ON public.agent_messages
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            created_by = app.current_user_id()
            AND app.is_org_member(organization_id)
            AND app.agent_conversation_matches(
                conversation_id, organization_id, hotel_id
            )
            AND (
                run_id IS NULL
                OR app.agent_run_matches(
                    run_id, organization_id, hotel_id, conversation_id
                )
            )
        );

        DROP POLICY IF EXISTS agent_workflow_states_select ON public.agent_workflow_states;
        CREATE POLICY agent_workflow_states_select ON public.agent_workflow_states
        FOR SELECT TO {APP_ROLE}
        USING (
            app.is_org_member(organization_id)
            AND app.agent_run_matches(
                run_id, organization_id, hotel_id, conversation_id
            )
            AND app.agent_run_visible(run_id)
        );

        DROP POLICY IF EXISTS agent_approvals_select ON public.agent_approvals;
        CREATE POLICY agent_approvals_select ON public.agent_approvals
        FOR SELECT TO {APP_ROLE}
        USING (
            app.is_org_member(organization_id)
            AND app.agent_run_matches(
                run_id, organization_id, hotel_id, conversation_id
            )
            AND (
                app.has_org_role(
                    organization_id, ARRAY['owner', 'admin']::text[]
                )
                OR app.agent_conversation_owned(
                    conversation_id, organization_id, hotel_id
                )
            )
        );
        """
    )


def downgrade() -> None:
    op.execute(
        f"""
        DROP POLICY IF EXISTS agent_runs_select ON public.agent_runs;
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

        DROP POLICY IF EXISTS agent_messages_select ON public.agent_messages;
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

        DROP POLICY IF EXISTS agent_messages_insert ON public.agent_messages;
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

        DROP POLICY IF EXISTS agent_workflow_states_select ON public.agent_workflow_states;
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

        DROP POLICY IF EXISTS agent_approvals_select ON public.agent_approvals;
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
        """
    )

    op.execute(
        " ".join(
            f"REVOKE ALL ON FUNCTION {signature} FROM {APP_ROLE};"
            for signature in HELPER_SIGNATURES
        )
        + " "
        + " ".join(f"DROP FUNCTION IF EXISTS {signature};" for signature in HELPER_SIGNATURES)
    )
