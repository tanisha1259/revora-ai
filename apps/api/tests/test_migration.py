import io
from pathlib import Path

from alembic.config import Config

from alembic import command

API_ROOT = Path(__file__).resolve().parents[1]


def test_initial_migration_renders_offline_sql():
    config = Config(str(API_ROOT / "alembic.ini"))
    config.attributes["database_url"] = "postgresql+psycopg://user:password@localhost:5432/postgres"
    config.output_buffer = io.StringIO()

    command.upgrade(config, "head", sql=True)

    rendered = config.output_buffer.getvalue()
    assert "CREATE TABLE profiles" in rendered
    assert "CREATE TABLE organizations" in rendered
    assert "CREATE TABLE organization_memberships" in rendered
    assert "ENABLE ROW LEVEL SECURITY" in rendered
    assert "CREATE POLICY memberships_update" in rendered
    assert "CREATE ROLE revora_app NOLOGIN NOINHERIT" in rendered
    assert "CREATE ROLE revora_runtime LOGIN NOINHERIT" in rendered
    # Superuser-class clauses fail on Supabase's non-superuser `postgres`
    # role. The migration must rely on CREATE ROLE defaults and fail-closed
    # pg_roles validation instead.
    assert "NOSUPERUSER" not in rendered
    assert "NOCREATEDB" not in rendered
    assert "NOCREATEROLE" not in rendered
    assert "NOBYPASSRLS" not in rendered
    assert "ALTER ROLE revora_app" not in rendered
    assert "ALTER ROLE revora_runtime" not in rendered
    assert "rolbypassrls" in rendered
    assert "refusing to continue" in rendered
    assert "lacks SUPERUSER and BYPASSRLS" in rendered
    assert "GRANT revora_app TO revora_runtime WITH INHERIT FALSE, SET TRUE" in rendered
    # The bootstrap flow supplies the organization UUID from Python and cannot
    # use INSERT ... RETURNING because the runtime role has column-level grants.
    assert "GRANT INSERT (id) ON TABLE public.organizations TO revora_app" in rendered
    assert "REVOKE ALL ON TABLE public.profiles" in rendered
    assert "FROM service_role" in rendered
    assert "CREATE OR REPLACE FUNCTION app.set_updated_at()" in rendered
    assert "SECURITY DEFINER" in rendered
    assert "SET search_path = public, pg_temp" in rendered
    assert "GRANT EXECUTE ON FUNCTION app.set_updated_at() TO revora_app" not in rendered
    assert "CREATE OR REPLACE FUNCTION app.enforce_organization_owner()" in rendered
    assert "CREATE TRIGGER enforce_organization_owner" in rendered
    assert "pg_catalog.pg_advisory_xact_lock" in rendered
    assert "must retain at least one owner" in rendered
    assert (
        "GRANT EXECUTE ON FUNCTION app.enforce_organization_owner() TO revora_app" not in rendered
    )


def test_ml_migration_renders_model_tables_and_tenant_policies():
    config = Config(str(API_ROOT / "alembic.ini"))
    config.attributes["database_url"] = "postgresql+psycopg://user:password@localhost:5432/postgres"
    config.output_buffer = io.StringIO()

    command.upgrade(config, "head", sql=True)

    rendered = config.output_buffer.getvalue()
    assert "CREATE TABLE demand_model_runs" in rendered
    assert "CREATE TABLE cancellation_model_runs" in rendered
    assert "CREATE POLICY demand_model_runs_select" in rendered
    assert "CREATE POLICY cancellation_model_runs_insert" in rendered
    assert "GRANT SELECT, INSERT ON TABLE public.demand_model_runs TO revora_app" in rendered
    assert "horizon_days BETWEEN 1 AND 90" in rendered
    assert "model_name IN ('lightgbm', 'seasonal_naive')" in rendered
    assert "model_name IN ('lightgbm', 'logistic_regression')" in rendered
    assert "ENABLE ROW LEVEL SECURITY" in rendered


def test_pricing_migration_renders_tables_policies_and_constraints():
    config = Config(str(API_ROOT / "alembic.ini"))
    config.attributes["database_url"] = "postgresql+psycopg://user:password@localhost:5432/postgres"
    config.output_buffer = io.StringIO()

    command.upgrade(config, "head", sql=True)

    rendered = config.output_buffer.getvalue()
    assert "CREATE TABLE pricing_configs" in rendered
    assert "CREATE TABLE pricing_recommendation_runs" in rendered
    assert "CREATE POLICY pricing_configs_select" in rendered
    assert "CREATE POLICY pricing_configs_update" in rendered
    assert "CREATE POLICY pricing_runs_insert" in rendered
    assert "GRANT SELECT, INSERT, UPDATE ON TABLE public.pricing_configs TO revora_app" in rendered
    assert (
        "GRANT SELECT, INSERT ON TABLE public.pricing_recommendation_runs TO revora_app" in rendered
    )
    assert "horizon_days IN (7, 14, 30, 90)" in rendered
    assert "strategy IN ('conservative', 'balanced', 'aggressive')" in rendered
    assert "CREATE TRIGGER pricing_configs_set_updated_at" in rendered
    assert "FORCE ROW LEVEL SECURITY" in rendered
