"""Reservation management, integration credentials, audit, and freshness.

Revision ID: 0010_reservation_integration
Revises: 0009_agent_message_insert_scope
Create Date: 2026-12-10

Adds:
* Manual/integration reservations by making ``bookings.import_id`` nullable and
  carrying provenance on the booking row itself.
* Append-only reservation audit history.
* Hotel-scoped hashed integration credentials and inbound booking events.
* RLS policies and a narrow SECURITY DEFINER helper used only by the API-key
  ingestion path, which is limited to the credential's hotel.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0010_reservation_integration"
down_revision: str | None = "0009_agent_message_insert_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "revora_app"


def upgrade() -> None:
    # ------------------------------------------------------------------ bookings
    op.add_column(
        "bookings",
        sa.Column(
            "source", sa.String(length=32), server_default=sa.text("'csv_upload'"), nullable=False
        ),
    )
    op.add_column(
        "bookings",
        sa.Column(
            "data_label", sa.String(length=32), server_default=sa.text("'uploaded'"), nullable=False
        ),
    )
    op.add_column(
        "bookings",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "bookings", sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False)
    )
    op.add_column(
        "bookings", sa.Column("last_event_timestamp", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("bookings", sa.Column("last_event_source", sa.String(length=120), nullable=True))
    op.alter_column(
        "bookings", "import_id", existing_type=postgresql.UUID(as_uuid=True), nullable=True
    )

    op.execute(
        """
        UPDATE public.bookings AS booking
        SET source = source_import.source,
            data_label = source_import.data_label,
            updated_at = source_import.created_at
        FROM public.booking_imports AS source_import
        WHERE source_import.id = booking.import_id;
        """
    )
    op.execute(
        """
        ALTER TABLE public.bookings
            ADD CONSTRAINT bookings_source_allowed
                CHECK (source IN ('csv_upload', 'synthetic_sample', 'manual', 'integration')),
            ADD CONSTRAINT bookings_data_label_allowed
                CHECK (data_label IN ('uploaded', 'synthetic'));

        CREATE TRIGGER bookings_set_updated_at
        BEFORE UPDATE ON public.bookings
        FOR EACH ROW
        EXECUTE FUNCTION app.set_updated_at();

        CREATE INDEX ix_bookings_hotel_id_updated_at
            ON public.bookings (hotel_id, updated_at);
        """
    )

    # ------------------------------------------------------------------ new tables
    op.create_table(
        "booking_audit_log",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("hotel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("booking_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("actor_type", sa.String(length=16), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_label", sa.String(length=120), nullable=True),
        sa.Column("summary", sa.String(length=255), nullable=False),
        sa.Column(
            "changes", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "actor_type IN ('user', 'api_key', 'system')", name="actor_type_allowed"
        ),
        sa.CheckConstraint(
            "event_type IN ('created', 'updated', 'status_changed', 'cancelled')",
            name="event_type_allowed",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["public.organizations.id"],
            name="fk_booking_audit_org",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hotel_id"],
            ["public.hotels.id"],
            name="fk_booking_audit_hotel",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["booking_id"],
            ["public.bookings.id"],
            name="fk_booking_audit_booking",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["public.profiles.id"],
            name="fk_booking_audit_actor",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_booking_audit_log"),
    )
    op.create_index(
        "ix_booking_audit_hotel_created", "booking_audit_log", ["hotel_id", "created_at"]
    )
    op.create_index(
        "ix_booking_audit_booking_created", "booking_audit_log", ["booking_id", "created_at"]
    )

    op.create_table(
        "integration_credentials",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("hotel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("key_prefix", sa.String(length=16), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 80", name="name_length"),
        sa.CheckConstraint("char_length(key_prefix) BETWEEN 4 AND 16", name="prefix_length"),
        sa.CheckConstraint("char_length(key_hash) = 64", name="key_hash_length"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["public.organizations.id"],
            name="fk_integration_credentials_org",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hotel_id"],
            ["public.hotels.id"],
            name="fk_integration_credentials_hotel",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["public.profiles.id"],
            name="fk_integration_credentials_creator",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by"],
            ["public.profiles.id"],
            name="fk_integration_credentials_revoker",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_integration_credentials"),
        sa.UniqueConstraint("key_hash", name="uq_integration_credentials_key_hash"),
    )
    op.create_index(
        "ix_integration_credentials_hotel", "integration_credentials", ["hotel_id", "created_at"]
    )

    op.create_table(
        "integration_events",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("hotel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("credential_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("event_id", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("event_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=120), nullable=False),
        sa.Column("external_booking_id", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("message", sa.String(length=255), nullable=True),
        sa.Column(
            "payload", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column("booking_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("char_length(event_id) BETWEEN 1 AND 128", name="event_id_length"),
        sa.CheckConstraint(
            "event_type IN ('booking.created', 'booking.updated', 'booking.cancelled')",
            name="event_type_allowed",
        ),
        sa.CheckConstraint(
            "status IN ('processed', 'duplicate', 'stale', 'rejected')",
            name="status_allowed",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["public.organizations.id"],
            name="fk_integration_events_org",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hotel_id"],
            ["public.hotels.id"],
            name="fk_integration_events_hotel",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["credential_id"],
            ["public.integration_credentials.id"],
            name="fk_integration_events_credential",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["booking_id"],
            ["public.bookings.id"],
            name="fk_integration_events_booking",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_integration_events"),
        sa.UniqueConstraint("hotel_id", "event_id", name="uq_integration_events_hotel_event"),
    )
    op.create_index(
        "ix_integration_events_hotel_created", "integration_events", ["hotel_id", "created_at"]
    )
    op.create_index(
        "ix_integration_events_hotel_booking",
        "integration_events",
        ["hotel_id", "external_booking_id"],
    )

    # ------------------------------------------------------------------ helpers
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app.integration_credential_id()
        RETURNS uuid
        LANGUAGE sql
        STABLE
        AS $$
            SELECT NULLIF(current_setting('app.integration_credential_id', true), '')::uuid;
        $$;

        CREATE OR REPLACE FUNCTION app.integration_credential_matches(
            target_hotel_id uuid,
            target_organization_id uuid
        )
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT EXISTS (
                SELECT 1
                FROM public.integration_credentials AS credential
                WHERE credential.id = app.integration_credential_id()
                  AND credential.hotel_id = target_hotel_id
                  AND credential.organization_id = target_organization_id
                  AND credential.revoked_at IS NULL
            );
        $$;

        CREATE OR REPLACE FUNCTION app.resolve_integration_credential(target_key_hash text)
        RETURNS TABLE (
            credential_id uuid,
            hotel_id uuid,
            organization_id uuid,
            credential_name text
        )
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT credential.id,
                   credential.hotel_id,
                   credential.organization_id,
                   credential.name
            FROM public.integration_credentials AS credential
            WHERE credential.key_hash = target_key_hash
              AND credential.revoked_at IS NULL;
        $$;
        """
    )
    op.execute(
        f"""
        REVOKE ALL ON FUNCTION app.integration_credential_id() FROM PUBLIC;
        REVOKE ALL ON FUNCTION app.integration_credential_matches(uuid, uuid) FROM PUBLIC;
        REVOKE ALL ON FUNCTION app.resolve_integration_credential(text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION app.integration_credential_id() TO {APP_ROLE};
        GRANT EXECUTE ON FUNCTION app.integration_credential_matches(uuid, uuid) TO {APP_ROLE};
        GRANT EXECUTE ON FUNCTION app.resolve_integration_credential(text) TO {APP_ROLE};
        """
    )

    # ------------------------------------------------------------------ RLS
    op.execute(
        f"""
        ALTER TABLE public.booking_audit_log ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.booking_audit_log FORCE ROW LEVEL SECURITY;
        ALTER TABLE public.integration_credentials ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.integration_credentials FORCE ROW LEVEL SECURITY;
        ALTER TABLE public.integration_events ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.integration_events FORCE ROW LEVEL SECURITY;

        DROP POLICY IF EXISTS hotels_select ON public.hotels;
        CREATE POLICY hotels_select ON public.hotels
        FOR SELECT TO {APP_ROLE}
        USING (
            app.is_org_member(organization_id)
            OR app.integration_credential_matches(id, organization_id)
        );

        DROP POLICY IF EXISTS bookings_select ON public.bookings;
        CREATE POLICY bookings_select ON public.bookings
        FOR SELECT TO {APP_ROLE}
        USING (
            app.is_org_member(organization_id)
            OR app.integration_credential_matches(hotel_id, organization_id)
        );

        DROP POLICY IF EXISTS bookings_insert ON public.bookings;
        CREATE POLICY bookings_insert ON public.bookings
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            (
                app.integration_credential_matches(hotel_id, organization_id)
                AND import_id IS NULL
                AND source = 'integration'
                AND data_label = 'uploaded'
            )
            OR (
                import_id IS NOT NULL
                AND source IN ('csv_upload', 'synthetic_sample')
                AND app.has_org_role(
                    organization_id, ARRAY['owner', 'admin', 'analyst']::text[]
                )
                AND EXISTS (
                    SELECT 1 FROM public.hotels AS hotel
                    WHERE hotel.id = hotel_id
                      AND hotel.organization_id = organization_id
                )
                AND EXISTS (
                    SELECT 1 FROM public.booking_imports AS source_import
                    WHERE source_import.id = import_id
                      AND source_import.hotel_id = hotel_id
                      AND source_import.organization_id = organization_id
                )
            )
            OR (
                import_id IS NULL
                AND source = 'manual'
                AND data_label = 'uploaded'
                AND app.has_org_role(
                    organization_id, ARRAY['owner', 'admin']::text[]
                )
                AND EXISTS (
                    SELECT 1 FROM public.hotels AS hotel
                    WHERE hotel.id = hotel_id
                      AND hotel.organization_id = organization_id
                )
            )
        );

        DROP POLICY IF EXISTS bookings_update ON public.bookings;
        CREATE POLICY bookings_update ON public.bookings
        FOR UPDATE TO {APP_ROLE}
        USING (
            app.is_org_member(organization_id)
            OR app.integration_credential_matches(hotel_id, organization_id)
        )
        WITH CHECK (
            (
                app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
                AND source IN ('csv_upload', 'synthetic_sample', 'manual', 'integration')
            )
            OR app.integration_credential_matches(hotel_id, organization_id)
        );

        CREATE POLICY booking_audit_select ON public.booking_audit_log
        FOR SELECT TO {APP_ROLE}
        USING (app.is_org_member(organization_id));

        CREATE POLICY booking_audit_insert ON public.booking_audit_log
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            (
                actor_type = 'user'
                AND actor_id = app.current_user_id()
                AND app.has_org_role(
                    organization_id, ARRAY['owner', 'admin']::text[]
                )
            )
            OR (
                actor_type = 'api_key'
                AND app.integration_credential_matches(hotel_id, organization_id)
            )
        );

        CREATE POLICY integration_credentials_select ON public.integration_credentials
        FOR SELECT TO {APP_ROLE}
        USING (
            app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
        );

        CREATE POLICY integration_credentials_insert ON public.integration_credentials
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            created_by = app.current_user_id()
            AND app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
            AND EXISTS (
                SELECT 1 FROM public.hotels AS hotel
                WHERE hotel.id = hotel_id
                  AND hotel.organization_id = organization_id
            )
        );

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

        CREATE POLICY integration_events_select ON public.integration_events
        FOR SELECT TO {APP_ROLE}
        USING (
            app.integration_credential_matches(hotel_id, organization_id)
            OR app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
        );

        CREATE POLICY integration_events_insert ON public.integration_events
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            app.integration_credential_matches(hotel_id, organization_id)
            AND credential_id = app.integration_credential_id()
        );
        """
    )

    # ------------------------------------------------------------------ grants
    op.execute(
        f"""
        REVOKE ALL ON TABLE public.booking_audit_log FROM PUBLIC;
        REVOKE ALL ON TABLE public.integration_credentials FROM PUBLIC;
        REVOKE ALL ON TABLE public.integration_events FROM PUBLIC;

        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.booking_audit_log, '
                    'public.integration_credentials, public.integration_events FROM anon';
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.booking_audit_log, '
                    'public.integration_credentials, public.integration_events FROM authenticated';
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.booking_audit_log, '
                    'public.integration_credentials, public.integration_events FROM service_role';
            END IF;
        END
        $$;

        GRANT SELECT ON TABLE public.booking_audit_log TO {APP_ROLE};
        GRANT INSERT (id, organization_id, hotel_id, booking_id, event_type,
            actor_type, actor_id, actor_label, summary, changes)
            ON TABLE public.booking_audit_log TO {APP_ROLE};

        GRANT SELECT ON TABLE public.integration_credentials TO {APP_ROLE};
        GRANT INSERT (id, organization_id, hotel_id, name, key_prefix, key_hash, created_by)
            ON TABLE public.integration_credentials TO {APP_ROLE};
        GRANT UPDATE (last_used_at, revoked_at, revoked_by)
            ON TABLE public.integration_credentials TO {APP_ROLE};

        GRANT SELECT ON TABLE public.integration_events TO {APP_ROLE};
        GRANT INSERT (id, organization_id, hotel_id, credential_id, event_id,
            event_type, event_timestamp, source, external_booking_id, status, message,
            payload, booking_id, processed_at)
            ON TABLE public.integration_events TO {APP_ROLE};

        GRANT INSERT (id, source, data_label, updated_at, version,
            last_event_timestamp, last_event_source)
            ON TABLE public.bookings TO {APP_ROLE};

        GRANT UPDATE (booking_date, arrival_date, departure_date, status,
            room_quantity, adr, currency, market_segment, room_type, channel,
            updated_at, version, last_event_timestamp, last_event_source)
            ON TABLE public.bookings TO {APP_ROLE};
        """
    )


def downgrade() -> None:
    op.execute(
        f"""
        DROP POLICY IF EXISTS integration_events_insert ON public.integration_events;
        DROP POLICY IF EXISTS integration_events_select ON public.integration_events;
        DROP POLICY IF EXISTS integration_credentials_update ON public.integration_credentials;
        DROP POLICY IF EXISTS integration_credentials_insert ON public.integration_credentials;
        DROP POLICY IF EXISTS integration_credentials_select ON public.integration_credentials;
        DROP POLICY IF EXISTS booking_audit_insert ON public.booking_audit_log;
        DROP POLICY IF EXISTS booking_audit_select ON public.booking_audit_log;
        DROP POLICY IF EXISTS bookings_update ON public.bookings;

        DROP POLICY IF EXISTS bookings_insert ON public.bookings;
        CREATE POLICY bookings_insert ON public.bookings
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            app.has_org_role(
                organization_id, ARRAY['owner', 'admin', 'analyst']::text[]
            )
            AND EXISTS (
                SELECT 1 FROM public.hotels AS hotel
                WHERE hotel.id = hotel_id
                  AND hotel.organization_id = organization_id
            )
            AND EXISTS (
                SELECT 1 FROM public.booking_imports AS booking_import
                WHERE booking_import.id = import_id
                  AND booking_import.hotel_id = hotel_id
                  AND booking_import.organization_id = organization_id
            )
        );

        DROP POLICY IF EXISTS bookings_select ON public.bookings;
        CREATE POLICY bookings_select ON public.bookings
        FOR SELECT TO {APP_ROLE}
        USING (app.is_org_member(organization_id));

        DROP POLICY IF EXISTS hotels_select ON public.hotels;
        CREATE POLICY hotels_select ON public.hotels
        FOR SELECT TO {APP_ROLE}
        USING (app.is_org_member(organization_id));

        REVOKE INSERT (id, source, data_label, updated_at, version,
            last_event_timestamp, last_event_source) ON TABLE public.bookings FROM {APP_ROLE};
        REVOKE UPDATE (booking_date, arrival_date, departure_date, status,
            room_quantity, adr, currency, market_segment, room_type, channel,
            updated_at, version, last_event_timestamp, last_event_source)
            ON TABLE public.bookings FROM {APP_ROLE};
        """
    )
    op.drop_table("integration_events")
    op.drop_table("integration_credentials")
    op.drop_table("booking_audit_log")
    op.execute(
        """
        DROP TRIGGER IF EXISTS bookings_set_updated_at ON public.bookings;
        DROP INDEX IF EXISTS public.ix_bookings_hotel_id_updated_at;
        ALTER TABLE public.bookings
            DROP CONSTRAINT IF EXISTS bookings_source_allowed,
            DROP CONSTRAINT IF EXISTS bookings_data_label_allowed;
        ALTER TABLE public.bookings
            DROP COLUMN IF EXISTS last_event_source,
            DROP COLUMN IF EXISTS last_event_timestamp,
            DROP COLUMN IF EXISTS version,
            DROP COLUMN IF EXISTS updated_at,
            DROP COLUMN IF EXISTS data_label,
            DROP COLUMN IF EXISTS source;
        ALTER TABLE public.bookings
            ALTER COLUMN import_id SET NOT NULL;
        DROP FUNCTION IF EXISTS app.resolve_integration_credential(text);
        DROP FUNCTION IF EXISTS app.integration_credential_matches(uuid, uuid);
        DROP FUNCTION IF EXISTS app.integration_credential_id();
        """
    )
