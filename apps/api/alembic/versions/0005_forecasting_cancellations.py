"""Demand and cancellation model runs with tenant-isolated predictions.

Revision ID: 0005_forecasting_cancellations
Revises: 0004_synthetic_reset
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_forecasting_cancellations"
down_revision: str | None = "0004_synthetic_reset"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "revora_app"


def _common_columns() -> list[sa.Column]:
    return [
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("hotel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("trained_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("model_name", sa.String(length=32), nullable=False),
        sa.Column("training_cutoff", sa.Date(), nullable=False),
        sa.Column("feature_schema", postgresql.JSONB(), nullable=False),
        sa.Column("metrics", postgresql.JSONB(), nullable=False),
        sa.Column("predictions", postgresql.JSONB(), nullable=False),
        sa.Column("data_labels", postgresql.ARRAY(sa.String(length=32)), nullable=False),
        sa.Column("artifact_path", sa.String(length=512), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "demand_model_runs",
        *_common_columns(),
        sa.Column("horizon_days", sa.Integer(), nullable=False),
        sa.CheckConstraint("version > 0", name="demand_version_positive"),
        sa.CheckConstraint("horizon_days BETWEEN 1 AND 90", name="demand_horizon_range"),
        sa.CheckConstraint(
            "model_name IN ('lightgbm', 'seasonal_naive')", name="demand_model_allowed"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["public.organizations.id"],
            name="fk_demand_model_runs_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hotel_id"],
            ["public.hotels.id"],
            name="fk_demand_model_runs_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["trained_by"],
            ["public.profiles.id"],
            name="fk_demand_model_runs_trained_by_profiles",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_demand_model_runs"),
        sa.UniqueConstraint("hotel_id", "version", name="uq_demand_model_runs_hotel_version"),
    )
    op.create_index(
        "ix_demand_model_runs_hotel_version", "demand_model_runs", ["hotel_id", "version"]
    )
    op.create_index(
        "ix_demand_model_runs_organization_id", "demand_model_runs", ["organization_id"]
    )

    op.create_table(
        "cancellation_model_runs",
        *_common_columns(),
        sa.CheckConstraint("version > 0", name="cancellation_version_positive"),
        sa.CheckConstraint(
            "model_name IN ('lightgbm', 'logistic_regression')",
            name="cancellation_model_allowed",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["public.organizations.id"],
            name="fk_cancellation_model_runs_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hotel_id"],
            ["public.hotels.id"],
            name="fk_cancellation_model_runs_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["trained_by"],
            ["public.profiles.id"],
            name="fk_cancellation_model_runs_trained_by_profiles",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_cancellation_model_runs"),
        sa.UniqueConstraint("hotel_id", "version", name="uq_cancellation_model_runs_hotel_version"),
    )
    op.create_index(
        "ix_cancellation_model_runs_hotel_version",
        "cancellation_model_runs",
        ["hotel_id", "version"],
    )
    op.create_index(
        "ix_cancellation_model_runs_organization_id",
        "cancellation_model_runs",
        ["organization_id"],
    )

    op.execute(
        f"""
        REVOKE ALL ON TABLE public.demand_model_runs FROM PUBLIC;
        REVOKE ALL ON TABLE public.cancellation_model_runs FROM PUBLIC;

        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.demand_model_runs, '
                    'public.cancellation_model_runs FROM anon';
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.demand_model_runs, '
                    'public.cancellation_model_runs FROM authenticated';
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.demand_model_runs, '
                    'public.cancellation_model_runs FROM service_role';
            END IF;
        END
        $$;

        GRANT SELECT, INSERT ON TABLE public.demand_model_runs TO {APP_ROLE};
        GRANT SELECT, INSERT ON TABLE public.cancellation_model_runs TO {APP_ROLE};

        ALTER TABLE public.demand_model_runs ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.demand_model_runs FORCE ROW LEVEL SECURITY;
        ALTER TABLE public.cancellation_model_runs ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.cancellation_model_runs FORCE ROW LEVEL SECURITY;

        CREATE POLICY demand_model_runs_select ON public.demand_model_runs
        FOR SELECT TO {APP_ROLE}
        USING (app.is_org_member(organization_id));

        CREATE POLICY demand_model_runs_insert ON public.demand_model_runs
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            trained_by = app.current_user_id()
            AND app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
            AND EXISTS (
                SELECT 1 FROM public.hotels AS hotel
                WHERE hotel.id = demand_model_runs.hotel_id
                  AND hotel.organization_id = demand_model_runs.organization_id
            )
        );

        CREATE POLICY cancellation_model_runs_select ON public.cancellation_model_runs
        FOR SELECT TO {APP_ROLE}
        USING (app.is_org_member(organization_id));

        CREATE POLICY cancellation_model_runs_insert ON public.cancellation_model_runs
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            trained_by = app.current_user_id()
            AND app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
            AND EXISTS (
                SELECT 1 FROM public.hotels AS hotel
                WHERE hotel.id = cancellation_model_runs.hotel_id
                  AND hotel.organization_id = cancellation_model_runs.organization_id
            )
        );
        """
    )


def downgrade() -> None:
    op.drop_table("cancellation_model_runs")
    op.drop_table("demand_model_runs")
