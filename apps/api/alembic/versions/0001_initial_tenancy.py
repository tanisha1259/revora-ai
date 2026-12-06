"""Initial tenancy schema with row-level security.

Revision ID: 0001_initial_tenancy
Revises:
Create Date: 2026-12-05

This migration creates the M1.1 tenancy tables, the least-privilege runtime
roles, and the RLS policies used by the API. It is intended for the Supabase
PostgreSQL database where the `auth.users` table already exists.

Downgrade removes application objects and grants. Cluster-level roles are left
in place because they may be referenced by connection configuration outside
the database; use the documented role cleanup only when intentionally
decommissioning the project.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_tenancy"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "revora_app"
RUNTIME_ROLE = "revora_runtime"


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS app")

    # Create the least-privilege roles without touching superuser-class
    # attributes. Supabase's `postgres` role has CREATEROLE but is not a true
    # superuser, so `ALTER ROLE ... NOSUPERUSER|NOCREATEDB|NOCREATEROLE|
    # NOBYPASSRLS` fails with "permission denied to alter role" even when the
    # resulting state is already safe. `CREATE ROLE` applies those safe
    # defaults (NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOREPLICATION,
    # NOBYPASSRLS) automatically, so only the ordinary NOLOGIN/LOGIN and
    # NOINHERIT attributes are set explicitly. Pre-existing roles are then
    # validated from `pg_roles`; privileged attributes fail closed instead of
    # being altered.
    op.execute(
        """
        DO $$
        DECLARE
            expected record;
            role_state record;
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'revora_app') THEN
                CREATE ROLE revora_app NOLOGIN NOINHERIT;
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'revora_runtime') THEN
                CREATE ROLE revora_runtime LOGIN NOINHERIT;
            END IF;

            FOR expected IN
                SELECT * FROM (VALUES
                    ('revora_app', false),
                    ('revora_runtime', true)
                ) AS roles(rolname, rolcanlogin)
            LOOP
                SELECT * INTO role_state
                FROM pg_roles
                WHERE rolname::text = expected.rolname;

                -- Never issue ALTER ROLE against a role that already has a
                -- privileged attribute. Non-superusers cannot remove
                -- SUPERUSER, CREATEDB, CREATEROLE, BYPASSRLS, or REPLICATION;
                -- a PostgreSQL superuser must remediate it out-of-band.
                IF role_state.rolsuper
                   OR role_state.rolcreatedb
                   OR role_state.rolcreaterole
                   OR role_state.rolbypassrls
                   OR role_state.rolreplication THEN
                    RAISE EXCEPTION
                        'role % has privileged attributes '
                        '(superuser=%, createdb=%, createrole=%, bypassrls=%, replication=%); '
                        'refusing to continue. Remediate the role out-of-band with '
                        'a PostgreSQL superuser, then rerun the migration.',
                        expected.rolname,
                        role_state.rolsuper,
                        role_state.rolcreatedb,
                        role_state.rolcreaterole,
                        role_state.rolbypassrls,
                        role_state.rolreplication
                        USING ERRCODE = 'insufficient_privilege';
                END IF;

                -- Normalize only ordinary attributes. A CREATEROLE role has
                -- ADMIN OPTION on roles it created, which is sufficient for
                -- LOGIN/NOLOGIN and INHERIT/NOINHERIT.
                IF role_state.rolcanlogin <> expected.rolcanlogin THEN
                    EXECUTE format(
                        'ALTER ROLE %I %s',
                        expected.rolname,
                        CASE WHEN expected.rolcanlogin THEN 'LOGIN' ELSE 'NOLOGIN' END
                    );
                END IF;
                IF role_state.rolinherit THEN
                    EXECUTE format('ALTER ROLE %I NOINHERIT', expected.rolname);
                END IF;

                -- Confirm the ordinary attributes took effect so a silent
                -- partial change cannot pass unnoticed.
                SELECT * INTO role_state
                FROM pg_roles
                WHERE rolname::text = expected.rolname;

                IF role_state.rolcanlogin <> expected.rolcanlogin
                   OR role_state.rolinherit THEN
                    RAISE EXCEPTION
                        'role % could not be normalized (canlogin=%, inherit=%); '
                        'the migration role needs ADMIN OPTION on the role or a '
                        'PostgreSQL superuser must fix it.',
                        expected.rolname,
                        role_state.rolcanlogin,
                        role_state.rolinherit
                        USING ERRCODE = 'insufficient_privilege';
                END IF;
            END LOOP;
        END
        $$;
        """
    )
    # PostgreSQL 16+ allows per-membership INHERIT/SET options. Keep the
    # runtime membership SET-only so revora_runtime cannot use revora_app
    # privileges until it explicitly switches roles. On older PostgreSQL the
    # NOINHERIT role attribute set above provides the same protection.
    op.execute(
        """
        DO $$
        BEGIN
            IF current_setting('server_version_num')::int >= 160000 THEN
                EXECUTE 'GRANT revora_app TO revora_runtime WITH INHERIT FALSE, SET TRUE';
            ELSE
                EXECUTE 'GRANT revora_app TO revora_runtime';
            END IF;
        END
        $$;
        """
    )

    # The SECURITY DEFINER helpers are owned by the migration role. A table
    # owner is still subject to FORCE ROW LEVEL SECURITY, so an owner without
    # BYPASSRLS would re-enter the memberships policy from
    # `app.is_org_member()` and recurse. Supabase's `postgres` role has
    # BYPASSRLS; validate that instead of granting or transferring ownership,
    # which a non-superuser cannot do safely.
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
                    'migration role % lacks SUPERUSER and BYPASSRLS; '
                    'SECURITY DEFINER helpers would recurse under '
                    'FORCE ROW LEVEL SECURITY. Run the migration as a role '
                    'with BYPASSRLS, such as the Supabase postgres role.',
                    current_user
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
        END
        $$;
        """
    )

    op.create_table(
        "profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=True),
        sa.Column("avatar_url", sa.Text(), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["id"],
            ["auth.users.id"],
            name="fk_profiles_id_auth_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_profiles"),
    )

    op.create_table(
        "organizations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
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
            "char_length(name) BETWEEN 1 AND 120",
            name="name_length",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["profiles.id"],
            name="fk_organizations_created_by_profiles",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_organizations"),
    )
    op.create_index(
        "ix_organizations_created_by",
        "organizations",
        ["created_by"],
        unique=False,
    )

    op.create_table(
        "organization_memberships",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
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
            "role IN ('owner', 'admin', 'analyst', 'viewer')",
            name="role_allowed",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_organization_memberships_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["profiles.id"],
            name="fk_organization_memberships_profile_id_profiles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_organization_memberships"),
        sa.UniqueConstraint(
            "organization_id",
            "profile_id",
            name="uq_organization_memberships_organization_id_profile_id",
        ),
    )
    op.create_index(
        "ix_organization_memberships_organization_id_role",
        "organization_memberships",
        ["organization_id", "role"],
        unique=False,
    )
    op.create_index(
        "ix_organization_memberships_profile_id",
        "organization_memberships",
        ["profile_id"],
        unique=False,
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION app.set_updated_at()
        RETURNS trigger
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$;
        """
    )
    for table_name in ("profiles", "organizations", "organization_memberships"):
        op.execute(
            f"""
            CREATE TRIGGER set_updated_at
            BEFORE UPDATE ON public.{table_name}
            FOR EACH ROW
            EXECUTE FUNCTION app.set_updated_at();
            """
        )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION app.enforce_organization_owner()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = public, pg_temp
        AS $$
        DECLARE
            target_organization_id uuid;
            remaining_owners integer;
        BEGIN
            -- Privileged maintenance and Supabase Auth cascades are allowed
            -- to proceed. The application role must never remove the last
            -- owner through a normal tenancy operation.
            IF current_user <> 'revora_app' THEN
                IF TG_OP = 'DELETE' THEN
                    RETURN OLD;
                END IF;
                RETURN NEW;
            END IF;

            IF TG_OP = 'DELETE' THEN
                IF OLD.role <> 'owner' THEN
                    RETURN OLD;
                END IF;
                target_organization_id := OLD.organization_id;
            ELSE
                IF OLD.role <> 'owner' THEN
                    RETURN NEW;
                END IF;
                IF NEW.role = 'owner'
                   AND NEW.organization_id = OLD.organization_id THEN
                    RETURN NEW;
                END IF;
                target_organization_id := OLD.organization_id;
            END IF;

            -- Serialize owner removal for this organization. A concurrent
            -- removal waits here and then sees the committed result because
            -- this volatile trigger obtains a fresh snapshot for each query.
            --
            -- The count below runs under the caller's RLS, which can only
            -- hide rows, never add them. That means it may undercount and
            -- fail closed (raise), but it can never overcount and wrongly
            -- allow an ownerless organization.
            PERFORM pg_catalog.pg_advisory_xact_lock(
                pg_catalog.hashtextextended(target_organization_id::text, 0)
            );

            SELECT count(*) INTO remaining_owners
            FROM public.organization_memberships
            WHERE organization_id = target_organization_id
              AND role = 'owner'
              AND id <> OLD.id;

            IF remaining_owners = 0 THEN
                RAISE EXCEPTION
                    'organization % must retain at least one owner',
                    target_organization_id
                    USING ERRCODE = 'check_violation';
            END IF;

            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END;
        $$;

        CREATE TRIGGER enforce_organization_owner
        BEFORE DELETE OR UPDATE OF role, organization_id
        ON public.organization_memberships
        FOR EACH ROW
        EXECUTE FUNCTION app.enforce_organization_owner();
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION app.current_user_id()
        RETURNS uuid
        LANGUAGE sql
        STABLE
        AS $$
            SELECT NULLIF(current_setting('app.current_user_id', true), '')::uuid;
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app.is_org_member(target_organization_id uuid)
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT EXISTS (
                SELECT 1
                FROM public.organization_memberships AS membership
                WHERE membership.organization_id = target_organization_id
                  AND membership.profile_id = app.current_user_id()
            );
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app.has_org_role(
            target_organization_id uuid,
            allowed_roles text[]
        )
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT EXISTS (
                SELECT 1
                FROM public.organization_memberships AS membership
                WHERE membership.organization_id = target_organization_id
                  AND membership.profile_id = app.current_user_id()
                  AND membership.role = ANY(allowed_roles)
            );
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app.shares_organization_with(target_profile_id uuid)
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT target_profile_id = app.current_user_id()
            OR EXISTS (
                SELECT 1
                FROM public.organization_memberships AS mine
                JOIN public.organization_memberships AS theirs
                  ON theirs.organization_id = mine.organization_id
                WHERE mine.profile_id = app.current_user_id()
                  AND theirs.profile_id = target_profile_id
            );
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app.is_org_creator(target_organization_id uuid)
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT EXISTS (
                SELECT 1
                FROM public.organizations AS organization
                WHERE organization.id = target_organization_id
                  AND organization.created_by = app.current_user_id()
            );
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION app.org_has_no_members(target_organization_id uuid)
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT NOT EXISTS (
                SELECT 1
                FROM public.organization_memberships AS membership
                WHERE membership.organization_id = target_organization_id
            );
        $$;
        """
    )

    op.execute("REVOKE ALL ON SCHEMA app FROM PUBLIC;")
    op.execute(f"GRANT USAGE ON SCHEMA app TO {APP_ROLE};")
    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE};")

    op.execute(
        f"""
        REVOKE ALL ON FUNCTION app.current_user_id() FROM PUBLIC;
        REVOKE ALL ON FUNCTION app.is_org_member(uuid) FROM PUBLIC;
        REVOKE ALL ON FUNCTION app.has_org_role(uuid, text[]) FROM PUBLIC;
        REVOKE ALL ON FUNCTION app.shares_organization_with(uuid) FROM PUBLIC;
        REVOKE ALL ON FUNCTION app.is_org_creator(uuid) FROM PUBLIC;
        REVOKE ALL ON FUNCTION app.org_has_no_members(uuid) FROM PUBLIC;
        REVOKE ALL ON FUNCTION app.set_updated_at() FROM PUBLIC;
        REVOKE ALL ON FUNCTION app.enforce_organization_owner() FROM PUBLIC;

        GRANT EXECUTE ON FUNCTION app.current_user_id() TO {APP_ROLE};
        GRANT EXECUTE ON FUNCTION app.is_org_member(uuid) TO {APP_ROLE};
        GRANT EXECUTE ON FUNCTION app.has_org_role(uuid, text[]) TO {APP_ROLE};
        GRANT EXECUTE ON FUNCTION app.shares_organization_with(uuid) TO {APP_ROLE};
        GRANT EXECUTE ON FUNCTION app.is_org_creator(uuid) TO {APP_ROLE};
        GRANT EXECUTE ON FUNCTION app.org_has_no_members(uuid) TO {APP_ROLE};

        -- app.set_updated_at() is invoked by triggers, not by the application
        -- role directly. EXECUTE is checked when the trigger is created, so
        -- revoking it from the runtime role is safe and least-privilege.
        """
    )

    op.execute(
        """
        REVOKE ALL ON TABLE public.profiles FROM PUBLIC;
        REVOKE ALL ON TABLE public.organizations FROM PUBLIC;
        REVOKE ALL ON TABLE public.organization_memberships FROM PUBLIC;

        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.profiles, '
                    'public.organizations, public.organization_memberships FROM anon';
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.profiles, '
                    'public.organizations, public.organization_memberships FROM authenticated';
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
                EXECUTE 'REVOKE ALL ON TABLE public.profiles, '
                    'public.organizations, public.organization_memberships FROM service_role';
            END IF;
        END
        $$;
        """
    )
    op.execute(
        f"""
        GRANT SELECT ON TABLE public.profiles TO {APP_ROLE};
        GRANT INSERT (id, full_name, avatar_url) ON TABLE public.profiles TO {APP_ROLE};
        GRANT UPDATE (full_name, avatar_url) ON TABLE public.profiles TO {APP_ROLE};

        GRANT SELECT ON TABLE public.organizations TO {APP_ROLE};
        GRANT INSERT (name, created_by) ON TABLE public.organizations TO {APP_ROLE};
        GRANT UPDATE (name) ON TABLE public.organizations TO {APP_ROLE};

        GRANT SELECT ON TABLE public.organization_memberships TO {APP_ROLE};
        GRANT INSERT (organization_id, profile_id, role)
            ON TABLE public.organization_memberships TO {APP_ROLE};
        GRANT UPDATE (role) ON TABLE public.organization_memberships TO {APP_ROLE};
        GRANT DELETE ON TABLE public.organization_memberships TO {APP_ROLE};
        """
    )

    op.execute(
        """
        ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.profiles FORCE ROW LEVEL SECURITY;
        ALTER TABLE public.organizations ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.organizations FORCE ROW LEVEL SECURITY;
        ALTER TABLE public.organization_memberships ENABLE ROW LEVEL SECURITY;
        ALTER TABLE public.organization_memberships FORCE ROW LEVEL SECURITY;
        """
    )

    op.execute(
        f"""
        CREATE POLICY profiles_select ON public.profiles
        FOR SELECT TO {APP_ROLE}
        USING (
            id = app.current_user_id()
            OR app.shares_organization_with(id)
        );

        CREATE POLICY profiles_insert ON public.profiles
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (id = app.current_user_id());

        CREATE POLICY profiles_update ON public.profiles
        FOR UPDATE TO {APP_ROLE}
        USING (id = app.current_user_id())
        WITH CHECK (id = app.current_user_id());
        """
    )

    op.execute(
        f"""
        CREATE POLICY organizations_select ON public.organizations
        FOR SELECT TO {APP_ROLE}
        USING (app.is_org_member(id));

        CREATE POLICY organizations_insert ON public.organizations
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (created_by = app.current_user_id());

        CREATE POLICY organizations_update ON public.organizations
        FOR UPDATE TO {APP_ROLE}
        USING (app.has_org_role(id, ARRAY['owner', 'admin']::text[]))
        WITH CHECK (app.has_org_role(id, ARRAY['owner', 'admin']::text[]));
        """
    )

    op.execute(
        f"""
        CREATE POLICY memberships_select ON public.organization_memberships
        FOR SELECT TO {APP_ROLE}
        USING (app.is_org_member(organization_id));

        CREATE POLICY memberships_insert ON public.organization_memberships
        FOR INSERT TO {APP_ROLE}
        WITH CHECK (
            (
                profile_id = app.current_user_id()
                AND role = 'owner'
                AND app.is_org_creator(organization_id)
                AND app.org_has_no_members(organization_id)
            )
            OR app.has_org_role(organization_id, ARRAY['owner']::text[])
            OR (
                app.has_org_role(organization_id, ARRAY['admin']::text[])
                AND role IN ('analyst', 'viewer')
            )
        );

        CREATE POLICY memberships_update ON public.organization_memberships
        FOR UPDATE TO {APP_ROLE}
        USING (
            app.has_org_role(organization_id, ARRAY['owner']::text[])
            OR (
                app.has_org_role(organization_id, ARRAY['admin']::text[])
                AND role IN ('analyst', 'viewer')
            )
        )
        WITH CHECK (
            profile_id <> app.current_user_id()
            AND (
                app.has_org_role(organization_id, ARRAY['owner']::text[])
                OR (
                    app.has_org_role(organization_id, ARRAY['admin']::text[])
                    AND role IN ('analyst', 'viewer')
                )
            )
        );

        CREATE POLICY memberships_delete ON public.organization_memberships
        FOR DELETE TO {APP_ROLE}
        USING (
            profile_id <> app.current_user_id()
            AND (
                app.has_org_role(organization_id, ARRAY['owner']::text[])
                OR (
                    app.has_org_role(organization_id, ARRAY['admin']::text[])
                    AND role IN ('analyst', 'viewer')
                )
            )
        );
        """
    )


def downgrade() -> None:
    op.drop_table("organization_memberships")
    op.drop_table("organizations")
    op.drop_table("profiles")

    op.execute("DROP FUNCTION IF EXISTS app.org_has_no_members(uuid);")
    op.execute("DROP FUNCTION IF EXISTS app.is_org_creator(uuid);")
    op.execute("DROP FUNCTION IF EXISTS app.shares_organization_with(uuid);")
    op.execute("DROP FUNCTION IF EXISTS app.has_org_role(uuid, text[]);")
    op.execute("DROP FUNCTION IF EXISTS app.is_org_member(uuid);")
    op.execute("DROP FUNCTION IF EXISTS app.current_user_id();")
    op.execute("DROP FUNCTION IF EXISTS app.set_updated_at();")
    op.execute("DROP FUNCTION IF EXISTS app.enforce_organization_owner();")
    op.execute("DROP SCHEMA IF EXISTS app;")

    op.execute(f"REVOKE ALL ON SCHEMA public FROM {APP_ROLE};")
    op.execute(f"REVOKE {APP_ROLE} FROM {RUNTIME_ROLE};")
