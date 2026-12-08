"""Allow confirmed replacement of synthetic sample bookings only.

Revision ID: 0004_synthetic_reset
Revises: 0003_hotels_bookings
Create Date: 2026-12-07
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_synthetic_reset"
down_revision: str | None = "0003_hotels_bookings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "revora_app"


def upgrade() -> None:
    op.execute(
        f"""
        GRANT DELETE ON TABLE public.bookings TO {APP_ROLE};
        GRANT DELETE ON TABLE public.booking_imports TO {APP_ROLE};

        CREATE POLICY bookings_delete_synthetic ON public.bookings
        FOR DELETE TO {APP_ROLE}
        USING (
            app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
            AND EXISTS (
                SELECT 1
                FROM public.booking_imports AS source_import
                WHERE source_import.id = bookings.import_id
                  AND source_import.hotel_id = bookings.hotel_id
                  AND source_import.organization_id = bookings.organization_id
                  AND source_import.data_label = 'synthetic'
                  AND source_import.source = 'synthetic_sample'
            )
        );

        CREATE POLICY booking_imports_delete_synthetic ON public.booking_imports
        FOR DELETE TO {APP_ROLE}
        USING (
            app.has_org_role(organization_id, ARRAY['owner', 'admin']::text[])
            AND data_label = 'synthetic'
            AND source = 'synthetic_sample'
        );
        """
    )


def downgrade() -> None:
    op.execute(
        f"""
        DROP POLICY IF EXISTS bookings_delete_synthetic ON public.bookings;
        DROP POLICY IF EXISTS booking_imports_delete_synthetic ON public.booking_imports;
        REVOKE DELETE ON TABLE public.bookings FROM {APP_ROLE};
        REVOKE DELETE ON TABLE public.booking_imports FROM {APP_ROLE};
        """
    )
