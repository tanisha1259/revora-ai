"""Hotels, booking ingestion, and revenue analytics.

Revision ID: 0003_hotels_bookings
Revises: 670f4036467f
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_hotels_bookings"
down_revision: str | None = "670f4036467f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "revora_app"


def upgrade() -> None:
    op.create_table(
        "hotels",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("location", sa.String(length=160), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("room_capacity", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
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
            "char_length(currency) = 3 AND currency = upper(currency)",
            name="currency_iso4217",
        ),
        sa.CheckConstraint("room_capacity BETWEEN 1 AND 10000", name="room_capacity_range"),
        sa.CheckConstraint("char_length(name) BETWEEN 1 AND 120", name="name_length"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["public.organizations.id"],
            name="fk_hotels_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["public.profiles.id"],
            name="fk_hotels_created_by_profiles",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_hotels"),
    )
    op.create_index("ix_hotels_organization_id", "hotels", ["organization_id"])
    op.create_index("ix_hotels_organization_id_active", "hotels", ["organization_id", "is_active"])

    op.create_table(
        "booking_imports",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("hotel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("data_label", sa.String(length=32), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("imported_count", sa.Integer(), nullable=False),
        sa.Column("duplicate_count", sa.Integer(), nullable=False),
        sa.Column("imported_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("source IN ('csv_upload', 'synthetic_sample')", name="source_allowed"),
        sa.CheckConstraint("data_label IN ('uploaded', 'synthetic')", name="data_label_allowed"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["public.organizations.id"],
            name="fk_booking_imports_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hotel_id"],
            ["public.hotels.id"],
            name="fk_booking_imports_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["imported_by"],
            ["public.profiles.id"],
            name="fk_booking_imports_imported_by_profiles",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_booking_imports"),
        sa.UniqueConstraint(
            "hotel_id", "file_sha256", name="uq_booking_imports_hotel_id_file_sha256"
        ),
    )
    op.create_index(
        "ix_booking_imports_hotel_id_created_at",
        "booking_imports",
        ["hotel_id", "created_at"],
    )
    op.create_index("ix_booking_imports_organization_id", "booking_imports", ["organization_id"])

    op.create_table(
        "bookings",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("hotel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("import_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("external_booking_id", sa.String(length=128), nullable=False),
        sa.Column("booking_date", sa.Date(), nullable=False),
        sa.Column("arrival_date", sa.Date(), nullable=False),
        sa.Column("departure_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("room_quantity", sa.Integer(), nullable=False),
        sa.Column("adr", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("market_segment", sa.String(length=80), nullable=False),
        sa.Column("room_type", sa.String(length=80), nullable=False),
        sa.Column("channel", sa.String(length=80), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('confirmed', 'checked_in', 'checked_out', 'cancelled', 'no_show')",
            name="status_allowed",
        ),
        sa.CheckConstraint("departure_date > arrival_date", name="stay_dates"),
        sa.CheckConstraint("booking_date <= arrival_date", name="booking_date"),
        sa.CheckConstraint("room_quantity BETWEEN 1 AND 1000", name="room_quantity_range"),
        sa.CheckConstraint("adr >= 0", name="adr_non_negative"),
        sa.CheckConstraint("char_length(currency) = 3", name="currency_length"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["public.organizations.id"],
            name="fk_bookings_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hotel_id"],
            ["public.hotels.id"],
            name="fk_bookings_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["import_id"],
            ["public.booking_imports.id"],
            name="fk_bookings_import_id_booking_imports",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_bookings"),
        sa.UniqueConstraint(
            "hotel_id",
            "external_booking_id",
            name="uq_bookings_hotel_id_external_booking_id",
        ),
    )
    op.create_index("ix_bookings_hotel_id_arrival_date", "bookings", ["hotel_id", "arrival_date"])
    op.create_index(
        "ix_bookings_hotel_id_departure_date", "bookings", ["hotel_id", "departure_date"]
    )
    op.create_index("ix_bookings_hotel_id_status", "bookings", ["hotel_id", "status"])
    op.create_index("ix_bookings_organization_id", "bookings", ["organization_id"])

    op.execute(
        """
        CREATE TRIGGER hotels_set_updated_at
        BEFORE UPDATE ON public.hotels
        FOR EACH ROW
        EXECUTE FUNCTION app.set_updated_at();
        """
    )

    op.execute(
        f"""
        REVOKE ALL ON TABLE public.hotels FROM PUBLIC;
        REVOKE ALL ON TABLE public.booking_imports FROM PUBLIC;
        REVOKE ALL ON TABLE public.bookings FROM PUBLIC;

        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.hotels, '
                    'public.booking_imports, public.bookings FROM anon';
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.hotels, '
                    'public.booking_imports, public.bookings FROM authenticated';
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.hotels, '
                    'public.booking_imports, public.bookings FROM service_role';
            END IF;
        END
        $$;

        GRANT SELECT ON TABLE public.hotels TO {APP_ROLE};
        GRANT INSERT (id, organization_id, name, location, timezone, currency,
            room_capacity, is_active, created_by)
            ON TABLE public.hotels TO {APP_ROLE};
        GRANT UPDATE (name, location, timezone, currency, room_capacity, is_active, updated_at)
            ON TABLE public.hotels TO {APP_ROLE};

        GRANT SELECT ON TABLE public.booking_imports TO {APP_ROLE};
        GRANT INSERT (id, organization_id, hotel_id, filename, source, data_label,
            file_sha256, row_count, imported_count, duplicate_count, imported_by)
            ON TABLE public.booking_imports TO {APP_ROLE};

        GRANT SELECT ON TABLE public.bookings TO {APP_ROLE};
        GRANT INSERT (organization_id, hotel_id, import_id, external_booking_id,
            booking_date, arrival_date, departure_date, status, room_quantity, adr,
            currency, market_segment, room_type, channel)
            ON TABLE public.bookings TO {APP_ROLE};
        """
    )

    op.execute(
        """
        ALTER TABLE public.hotels ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.hotels FORCE ROW LEVEL SECURITY;
        ALTER TABLE public.booking_imports ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.booking_imports FORCE ROW LEVEL SECURITY;
        ALTER TABLE public.bookings ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.bookings FORCE ROW LEVEL SECURITY;
        """
    )

    op.execute(
        f"""
        CREATE POLICY hotels_select ON public.hotels
        FOR SELECT TO {APP_ROLE}
        USING (app.is_org_member(organization_id));

        CREATE POLICY hotels_insert ON public.hotels
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            created_by = app.current_user_id()
            AND app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
        );

        CREATE POLICY hotels_update ON public.hotels
        FOR UPDATE TO {APP_ROLE}
        USING (app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[]))
        WITH CHECK (app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[]));

        CREATE POLICY booking_imports_select ON public.booking_imports
        FOR SELECT TO {APP_ROLE}
        USING (app.is_org_member(organization_id));

        CREATE POLICY booking_imports_insert ON public.booking_imports
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            imported_by = app.current_user_id()
            AND app.has_org_role(
                organization_id, ARRAY['owner', 'admin', 'analyst']::text[]
            )
            AND EXISTS (
                SELECT 1 FROM public.hotels AS hotel
                WHERE hotel.id = hotel_id
                  AND hotel.organization_id = organization_id
            )
        );

        CREATE POLICY bookings_select ON public.bookings
        FOR SELECT TO {APP_ROLE}
        USING (app.is_org_member(organization_id));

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
        """
    )


def downgrade() -> None:
    op.drop_table("bookings")
    op.drop_table("booking_imports")
    op.drop_table("hotels")
