"""Protect integration credential rows from API-key mutation.

Revision ID: 0011_credential_protection
Revises: 0010_reservation_integration
Create Date: 2026-12-11

Both owners and API-key identities use the shared ``revora_app`` role, so
column grants alone cannot distinguish them. Migration 0010 restricted which
rows an API key can select, but PostgreSQL also applies SELECT policies to rows
read by an UPDATE. A credential's own ``last_used_at`` update therefore matched
zero rows, and a self-revocation attempt silently changed nothing while looking
successful. This revision restores a narrow own-row SELECT policy for active
credentials, keeps owner/admin visibility, and adds a row trigger that blocks
credential identities from changing revocation state, hashes, scope, or other
protected fields. Owners and admins can still revoke credentials.

Downgrade restores the 0010 policies and removes the trigger.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0011_credential_protection"
down_revision: str | None = "0010_reservation_integration"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "revora_app"


def upgrade() -> None:
    op.execute(
        f"""
        DROP POLICY IF EXISTS integration_credentials_select
            ON public.integration_credentials;
        CREATE POLICY integration_credentials_select ON public.integration_credentials
        FOR SELECT TO {APP_ROLE}
        USING (
            (
                id = app.integration_credential_id()
                AND app.integration_credential_matches(hotel_id, organization_id)
            )
            OR app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
        );

        DROP POLICY IF EXISTS integration_credentials_update
            ON public.integration_credentials;
        CREATE POLICY integration_credentials_update ON public.integration_credentials
        FOR UPDATE TO {APP_ROLE}
        USING (
            (
                id = app.integration_credential_id()
                AND app.integration_credential_matches(hotel_id, organization_id)
            )
            OR app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
        )
        WITH CHECK (
            (
                id = app.integration_credential_id()
                AND app.integration_credential_matches(hotel_id, organization_id)
                AND revoked_at IS NULL
                AND revoked_by IS NULL
            )
            OR app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
        );

        CREATE OR REPLACE FUNCTION app.protect_integration_credential()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, public
        AS $$
        DECLARE
            acting_credential uuid := app.integration_credential_id();
        BEGIN
            IF acting_credential IS NULL THEN
                RETURN NEW;
            END IF;

            IF OLD.id IS DISTINCT FROM acting_credential THEN
                RAISE EXCEPTION
                    'Integration credentials can only update their own row.'
                    USING ERRCODE = '42501';
            END IF;

            IF NEW.id IS DISTINCT FROM OLD.id
                OR NEW.organization_id IS DISTINCT FROM OLD.organization_id
                OR NEW.hotel_id IS DISTINCT FROM OLD.hotel_id
                OR NEW.name IS DISTINCT FROM OLD.name
                OR NEW.key_prefix IS DISTINCT FROM OLD.key_prefix
                OR NEW.key_hash IS DISTINCT FROM OLD.key_hash
                OR NEW.created_by IS DISTINCT FROM OLD.created_by
                OR NEW.created_at IS DISTINCT FROM OLD.created_at
                OR NEW.revoked_at IS DISTINCT FROM OLD.revoked_at
                OR NEW.revoked_by IS DISTINCT FROM OLD.revoked_by
            THEN
                RAISE EXCEPTION
                    'Integration credentials cannot modify protected fields.'
                    USING ERRCODE = '42501';
            END IF;

            RETURN NEW;
        END;
        $$;

        REVOKE ALL ON FUNCTION app.protect_integration_credential() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION app.protect_integration_credential() TO {APP_ROLE};

        DROP TRIGGER IF EXISTS integration_credentials_protect
            ON public.integration_credentials;
        CREATE TRIGGER integration_credentials_protect
        BEFORE UPDATE ON public.integration_credentials
        FOR EACH ROW
        EXECUTE FUNCTION app.protect_integration_credential();
        """
    )


def downgrade() -> None:
    op.execute(
        f"""
        DROP TRIGGER IF EXISTS integration_credentials_protect
            ON public.integration_credentials;
        DROP FUNCTION IF EXISTS app.protect_integration_credential();

        DROP POLICY IF EXISTS integration_credentials_update
            ON public.integration_credentials;
        CREATE POLICY integration_credentials_update ON public.integration_credentials
        FOR UPDATE TO {APP_ROLE}
        USING (
            (
                id = app.integration_credential_id()
                AND app.integration_credential_matches(hotel_id, organization_id)
            )
            OR app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
        )
        WITH CHECK (
            (
                id = app.integration_credential_id()
                AND app.integration_credential_matches(hotel_id, organization_id)
                AND revoked_at IS NULL
                AND revoked_by IS NULL
            )
            OR app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
        );

        DROP POLICY IF EXISTS integration_credentials_select
            ON public.integration_credentials;
        CREATE POLICY integration_credentials_select ON public.integration_credentials
        FOR SELECT TO {APP_ROLE}
        USING (
            app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
        );
        """
    )
