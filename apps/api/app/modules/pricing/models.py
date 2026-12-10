"""Pricing configuration and versioned recommendation runs."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PricingConfig(Base):
    """One saved constraint set per hotel."""

    __tablename__ = "pricing_configs"
    __table_args__ = (
        UniqueConstraint("hotel_id", name="uq_pricing_configs_hotel_id"),
        CheckConstraint("min_rate > 0", name="pricing_config_min_rate_positive"),
        CheckConstraint("max_rate > min_rate", name="pricing_config_max_above_min"),
        CheckConstraint("max_change_pct BETWEEN 0 AND 100", name="pricing_config_change_range"),
        CheckConstraint("elasticity BETWEEN 0 AND 10", name="pricing_config_elasticity_range"),
        CheckConstraint(
            "rounding IN ('none', '0.5', '1', '5', '10')", name="pricing_config_rounding_allowed"
        ),
        CheckConstraint(
            "strategy IN ('conservative', 'balanced', 'aggressive')",
            name="pricing_config_strategy_allowed",
        ),
        Index("ix_pricing_configs_organization_id", "organization_id"),
        {"implicit_returning": False},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "organizations.id",
            name="fk_pricing_configs_organization_id_organizations",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "hotels.id",
            name="fk_pricing_configs_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    min_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    max_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    max_change_pct: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    elasticity: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    rounding: Mapped[str] = mapped_column(String(8), nullable=False)
    strategy: Mapped[str] = mapped_column(String(16), nullable=False)
    updated_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "profiles.id",
            name="fk_pricing_configs_updated_by_profiles",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PricingRecommendationRun(Base):
    """One immutable pricing recommendation run with full simulation evidence."""

    __tablename__ = "pricing_recommendation_runs"
    __table_args__ = (
        UniqueConstraint("hotel_id", "version", name="uq_pricing_runs_hotel_version"),
        CheckConstraint("version > 0", name="pricing_run_version_positive"),
        CheckConstraint("horizon_days IN (7, 14, 30, 90)", name="pricing_run_horizon_allowed"),
        CheckConstraint(
            "strategy IN ('conservative', 'balanced', 'aggressive')",
            name="pricing_run_strategy_allowed",
        ),
        CheckConstraint("reference_rate >= 0", name="pricing_run_reference_non_negative"),
        Index("ix_pricing_runs_hotel_version", "hotel_id", "version"),
        Index("ix_pricing_runs_hotel_horizon_created", "hotel_id", "horizon_days", "created_at"),
        Index("ix_pricing_runs_organization_id", "organization_id"),
        {"implicit_returning": False},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "organizations.id",
            name="fk_pricing_runs_organization_id_organizations",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "hotels.id",
            name="fk_pricing_runs_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "profiles.id",
            name="fk_pricing_runs_created_by_profiles",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    strategy: Mapped[str] = mapped_column(String(16), nullable=False)
    as_of: Mapped[date] = mapped_column(Date, nullable=False)
    reference_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    config: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    provenance: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    summary: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    recommendations: Mapped[list[dict[str, object]]] = mapped_column(JSONB, nullable=False)
    scenarios: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    sensitivity: Mapped[list[dict[str, object]]] = mapped_column(JSONB, nullable=False)
    assumptions: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    warnings: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    data_labels: Mapped[list[str]] = mapped_column(ARRAY(String(32)), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
