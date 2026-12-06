"""Allow explicit organization UUID.

Revision ID: 670f4036467f
Revises: 0001_initial_tenancy
Create Date: 2026-12-06 18:27:22.345846
"""

from collections.abc import Sequence

from alembic import op

revision: str = "670f4036467f"
down_revision: str | None = "0001_initial_tenancy"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("GRANT INSERT (id) ON TABLE public.organizations TO revora_app")


def downgrade() -> None:
    op.execute("REVOKE INSERT (id) ON TABLE public.organizations FROM revora_app")