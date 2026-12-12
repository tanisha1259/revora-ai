import io
import re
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


def test_agent_migration_renders_tables_policies_and_least_privilege_grants():
    config = Config(str(API_ROOT / "alembic.ini"))
    config.attributes["database_url"] = "postgresql+psycopg://user:password@localhost:5432/postgres"
    config.output_buffer = io.StringIO()

    command.upgrade(config, "head", sql=True)

    rendered = config.output_buffer.getvalue()
    for table in (
        "agent_conversations",
        "agent_runs",
        "agent_messages",
        "agent_workflow_states",
        "agent_approvals",
    ):
        assert f"CREATE TABLE {table}" in rendered
        assert f"CREATE POLICY {table}_select" in rendered
        assert f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY" in rendered

    assert "CREATE POLICY agent_approvals_update" in rendered
    assert "GRANT SELECT, INSERT ON TABLE public.agent_approvals TO revora_app" in rendered
    assert (
        "GRANT UPDATE (stage, state) ON TABLE public.agent_workflow_states TO revora_app"
        in rendered
    )
    # Committed approval parameters are immutable: only decision/execution
    # columns may be updated by the runtime role.
    assert (
        "status, decided_by, decided_at, executed_run_id, execution_result, error_code" in rendered
    )
    # M6 correction shipped with 0007: pricing config updates are column-scoped
    # so identity and ownership cannot be rewritten.
    assert "REVOKE UPDATE ON TABLE public.pricing_configs FROM revora_app" in rendered
    assert (
        "min_rate, max_rate, max_change_pct, elasticity, rounding, strategy, updated_by" in rendered
    )
    assert "ADD COLUMN scenarios JSONB" in rendered
    assert "CREATE TRIGGER agent_conversations_set_updated_at" in rendered
    assert "CREATE TRIGGER agent_workflow_states_set_updated_at" in rendered
    # Conversation, message, run and workflow visibility is creator-scoped, with
    # owner/admin access limited to runs that carry an approval.
    assert "CREATE POLICY agent_conversations_select" in rendered
    assert "conversation.created_by = app.current_user_id()" in rendered
    # Approvals start pending and can only move through explicit transitions;
    # decided rows and their parameters are immutable at the database level.
    assert "CREATE TRIGGER agent_approvals_guard" in rendered
    assert "agent approvals must start pending" in rendered
    assert "agent approval is terminal" in rendered
    assert "agent approval parameters are immutable" in rendered
    assert "executed pricing run must match approval tenant" in rendered


AGENT_TABLES = {
    "agent_conversations",
    "agent_messages",
    "agent_runs",
    "agent_workflow_states",
    "agent_approvals",
}


def _final_agent_policies(sql: str) -> dict[str, tuple[str, str]]:
    """Return the last definition of each agent table policy in rendered SQL."""

    pattern = re.compile(r"CREATE POLICY\s+(\w+)\s+ON\s+public\.(agent_\w+)(.*?);", re.DOTALL)
    policies: dict[str, tuple[str, str]] = {}
    for name, table, body in pattern.findall(sql):
        policies[name] = (table, body)
    return policies


def _policy_cycles(policies: dict[str, tuple[str, str]]) -> list[str]:
    graph: dict[str, set[str]] = {table: set() for table in AGENT_TABLES}
    for table, body in policies.values():
        graph.setdefault(table, set()).update(re.findall(r"public\.(agent_\w+)", body))

    state: dict[str, int] = {}
    cycles: list[str] = []

    def visit(table: str, path: list[str]) -> None:
        state[table] = 1
        for target in graph.get(table, set()):
            if state.get(target) == 1:
                cycles.append(" -> ".join([*path, table, target]))
            elif state.get(target, 0) == 0:
                visit(target, [*path, table])
        state[table] = 2

    for table in sorted(graph):
        if state.get(table, 0) == 0:
            visit(table, [])
    return cycles


def test_agent_policies_are_nonrecursive_and_use_guarded_helpers():
    config = Config(str(API_ROOT / "alembic.ini"))
    config.attributes["database_url"] = "postgresql+psycopg://user:password@localhost:5432/postgres"
    config.output_buffer = io.StringIO()

    command.upgrade(config, "head", sql=True)

    rendered = config.output_buffer.getvalue()
    policies = _final_agent_policies(rendered)
    assert set(policies) >= {
        "agent_conversations_select",
        "agent_messages_select",
        "agent_runs_select",
        "agent_workflow_states_select",
        "agent_approvals_select",
    }
    assert _policy_cycles(policies) == []

    # The select policies that previously formed the runs/approvals cycle must
    # delegate to helpers instead of querying another agent table.
    for policy_name in (
        "agent_runs_select",
        "agent_workflow_states_select",
        "agent_approvals_select",
    ):
        table, body = policies[policy_name]
        assert table in AGENT_TABLES
        assert re.findall(r"public\.(agent_\w+)", body) == []

    for signature in (
        "app.agent_conversation_owned(uuid, uuid, uuid)",
        "app.agent_conversation_matches(uuid, uuid, uuid)",
        "app.agent_run_matches(uuid, uuid, uuid, uuid)",
        "app.agent_run_visible(uuid)",
    ):
        assert f"CREATE OR REPLACE FUNCTION {signature.split('(')[0]}(" in rendered
        assert f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC" in rendered
        assert f"GRANT EXECUTE ON FUNCTION {signature} TO revora_app" in rendered
    assert rendered.count("SECURITY DEFINER") >= 5
    assert "SET search_path = public, pg_temp" in rendered
    assert "CREATE POLICY agent_runs_select ON public.agent_runs" in rendered
    assert "app.agent_run_visible(id)" in rendered
    assert "app.agent_conversation_owned(" in rendered
    assert "app.agent_run_matches(" in rendered
    messages_table, messages_body = policies["agent_messages_insert"]
    assert messages_table == "agent_messages"
    assert "app.agent_conversation_owned(" in messages_body
    assert "app.has_org_role(" in messages_body


def _last_policy(sql: str, name: str) -> str:
    pattern = re.compile(
        rf"CREATE POLICY\s+{name}\s+ON\s+public\.integration_credentials(.*?);",
        re.DOTALL,
    )
    matches = pattern.findall(sql)
    assert matches, f"policy {name} was not rendered"
    return matches[-1]


def test_integration_credential_protection_migration_renders_guard():
    config = Config(str(API_ROOT / "alembic.ini"))
    config.attributes["database_url"] = "postgresql+psycopg://user:password@localhost:5432/postgres"
    config.output_buffer = io.StringIO()

    command.upgrade(config, "head", sql=True)

    rendered = config.output_buffer.getvalue()

    # 0011 restores own-row visibility so last_used_at tracking and UPDATE
    # targeting work, while owner/admin visibility remains.
    select_body = _last_policy(rendered, "integration_credentials_select")
    assert "id = app.integration_credential_id()" in select_body
    assert "app.integration_credential_matches(hotel_id, organization_id)" in select_body
    assert "app.has_org_role(" in select_body

    update_body = _last_policy(rendered, "integration_credentials_update")
    assert "revoked_at IS NULL" in update_body
    assert "revoked_by IS NULL" in update_body

    guard_start = rendered.index("CREATE OR REPLACE FUNCTION app.protect_integration_credential()")
    guard = rendered[guard_start:]
    for field in (
        "id",
        "organization_id",
        "hotel_id",
        "name",
        "key_prefix",
        "key_hash",
        "created_by",
        "created_at",
        "revoked_at",
        "revoked_by",
    ):
        assert f"NEW.{field} IS DISTINCT FROM OLD.{field}" in guard
    assert "Integration credentials can only update their own row." in guard
    assert "Integration credentials cannot modify protected fields." in guard
    assert "CREATE TRIGGER integration_credentials_protect" in guard
    # The guard only reads transaction-local identity, so it must not run with
    # the migration role's privileges.
    assert "SECURITY DEFINER" not in guard.split("CREATE TRIGGER")[0]

    # last_used_at remains writable for credentials; protected revocation
    # columns stay writable for owner/admin revocation and are guarded per row.
    assert "GRANT UPDATE (last_used_at, revoked_at, revoked_by)" in rendered
