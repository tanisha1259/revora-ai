"""Pricing configuration and versioned recommendation runs.

Revision ID: 0006_pricing_recommendations
Revises: 0005_forecasting_cancellations
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006_pricing_recommendations"
down_revision: str | None = "0005_forecasting_cancellations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "revora_app"


def upgrade() -> None:
    op.create_table(
        "pricing_configs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("hotel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("min_rate", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("max_rate", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("max_change_pct", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("elasticity", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("rounding", sa.String(length=8), nullable=False),
        sa.Column("strategy", sa.String(length=16), nullable=False),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=False),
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
        sa.CheckConstraint("min_rate > 0", name="pricing_config_min_rate_positive"),
        sa.CheckConstraint("max_rate > min_rate", name="pricing_config_max_above_min"),
        sa.CheckConstraint(
            "max_change_pct BETWEEN 0 AND 100", name="pricing_config_change_range"
        ),
        sa.CheckConstraint("elasticity BETWEEN 0 AND 10", name="pricing_config_elasticity_range"),
        sa.CheckConstraint(
            "rounding IN ('none', '0.5', '1', '5', '10')", name="pricing_config_rounding_allowed"
        ),
        sa.CheckConstraint(
            "strategy IN ('conservative', 'balanced', 'aggressive')",
            name="pricing_config_strategy_allowed",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["public.organizations.id"],
            name="fk_pricing_configs_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hotel_id"],
            ["public.hotels.id"],
            name="fk_pricing_configs_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["public.profiles.id"],
            name="fk_pricing_configs_updated_by_profiles",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_pricing_configs"),
        sa.UniqueConstraint("hotel_id", name="uq_pricing_configs_hotel_id"),
    )
    op.create_index("ix_pricing_configs_organization_id", "pricing_configs", ["organization_id"])

    op.create_table(
        "pricing_recommendation_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("hotel_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("horizon_days", sa.Integer(), nullable=False),
        sa.Column("strategy", sa.String(length=16), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("reference_rate", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("config", postgresql.JSONB(), nullable=False),
        sa.Column("provenance", postgresql.JSONB(), nullable=False),
        sa.Column("summary", postgresql.JSONB(), nullable=False),
        sa.Column("recommendations", postgresql.JSONB(), nullable=False),
        sa.Column("sensitivity", postgresql.JSONB(), nullable=False),
        sa.Column("assumptions", postgresql.JSONB(), nullable=False),
        sa.Column("warnings", postgresql.JSONB(), nullable=False),
        sa.Column("data_labels", postgresql.ARRAY(sa.String(length=32)), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("version > 0", name="pricing_run_version_positive"),
        sa.CheckConstraint(
            "horizon_days IN (7, 14, 30, 90)", name="pricing_run_horizon_allowed"
        ),
        sa.CheckConstraint(
            "strategy IN ('conservative', 'balanced', 'aggressive')",
            name="pricing_run_strategy_allowed",
        ),
        sa.CheckConstraint("reference_rate >= 0", name="pricing_run_reference_non_negative"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["public.organizations.id"],
            name="fk_pricing_runs_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hotel_id"],
            ["public.hotels.id"],
            name="fk_pricing_runs_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["public.profiles.id"],
            name="fk_pricing_runs_created_by_profiles",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_pricing_recommendation_runs"),
        sa.UniqueConstraint("hotel_id", "version", name="uq_pricing_runs_hotel_version"),
    )
    op.create_index(
        "ix_pricing_runs_hotel_version", "pricing_recommendation_runs", ["hotel_id", "version"]
    )
    op.create_index(
        "ix_pricing_runs_hotel_horizon_created",
        "pricing_recommendation_runs",
        ["hotel_id", "horizon_days", "created_at"],
    )
    op.create_index(
        "ix_pricing_runs_organization_id", "pricing_recommendation_runs", ["organization_id"]
    )

    op.execute(
        """
        CREATE TRIGGER pricing_configs_set_updated_at
        BEFORE UPDATE ON public.pricing_configs
        FOR EACH ROW
        EXECUTE FUNCTION app.set_updated_at();
        """
    )

    op.execute(
        f"""
        REVOKE ALL ON TABLE public.pricing_configs FROM PUBLIC;
        REVOKE ALL ON TABLE public.pricing_recommendation_runs FROM PUBLIC;

        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.pricing_configs, '
                    'public.pricing_recommendation_runs FROM anon';
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.pricing_configs, '
                    'public.pricing_recommendation_runs FROM authenticated';
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.pricing_configs, '
                    'public.pricing_recommendation_runs FROM service_role';
            END IF;
        END
        $$;

        GRANT SELECT, INSERT, UPDATE ON TABLE public.pricing_configs TO {APP_ROLE};
        GRANT SELECT, INSERT ON TABLE public.pricing_recommendation_runs TO {APP_ROLE};

        ALTER TABLE public.pricing_configs ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.pricing_configs FORCE ROW LEVEL SECURITY;
        ALTER TABLE public.pricing_recommendation_runs ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.pricing_recommendation_runs FORCE ROW LEVEL SECURITY;

        CREATE POLICY pricing_configs_select ON public.pricing_configs
        FOR SELECT TO {APP_ROLE}
        USING (app.is_org_member(organization_id));

        CREATE POLICY pricing_configs_insert ON public.pricing_configs
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            updated_by = app.current_user_id()
            AND app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
            AND EXISTS (
                SELECT 1 FROM public.hotels AS hotel
                WHERE hotel.id = pricing_configs.hotel_id
                  AND hotel.organization_id = pricing_configs.organization_id
            )
        );

        CREATE POLICY pricing_configs_update ON public.pricing_configs
        FOR UPDATE TO {APP_ROLE}
        USING (app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[]))
        WITH CHECK (
            updated_by = app.current_user_id()
            AND app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
            AND EXISTS (
                SELECT 1 FROM public.hotels AS hotel
                WHERE hotel.id = pricing_configs.hotel_id
                  AND hotel.organization_id = pricing_configs.organization_id
            )
        );

        CREATE POLICY pricing_runs_select ON public.pricing_recommendation_runs
        FOR SELECT TO {APP_ROLE}
        USING (app.is_org_member(organization_id));

        CREATE POLICY pricing_runs_insert ON public.pricing_recommendation_runs
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            created_by = app.current_user_id()
            AND app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
            AND EXISTS (
                SELECT 1 FROM public.hotels AS hotel
                WHERE hotel.id = pricing_recommendation_runs.hotel_id
                  AND hotel.organization_id = pricing_recommendation_runs.organization_id
            )
        );
        """
    )


def downgrade() -> None:
    op.drop_table("pricing_recommendation_runs")
    op.drop_table("pricing_configs")
