"""Restrict agent message insertion to creators and management.

Revision ID: 0009_agent_message_insert_scope
Revises: 0008_agent_rls_recursion
Create Date: 2026-12-10

Migration 0008 let any organization member insert a message into a conversation
they did not create. That preserved approval-decision messages for owners and
admins but was broader than the creator-scoped read policy. This forward
migration keeps owner/admin approval replies working while denying other
members. All other agent policies and grants are unchanged.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009_agent_message_insert_scope"
down_revision: str | None = "0008_agent_rls_recursion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "revora_app"


def upgrade() -> None:
    op.execute(
        f"""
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
                app.agent_conversation_owned(
                    conversation_id, organization_id, hotel_id
                )
                OR app.has_org_role(
                    organization_id, ARRAY['owner', 'admin']::text[]
                )
            )
            AND (
                run_id IS NULL
                OR app.agent_run_matches(
                    run_id, organization_id, hotel_id, conversation_id
                )
            )
        );
        """
    )


def downgrade() -> None:
    op.execute(
        f"""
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
        """
    )
