# Alembic migrations

Run all commands from `apps/api` with the backend virtual environment.

```bash
./.venv/Scripts/python.exe -m alembic upgrade head
```

The migration connection is configured separately with
`REVORA_MIGRATION_DATABASE_URL`. The application runtime connection uses
`REVORA_DATABASE_URL` and must use the least-privilege `revora_runtime` login.

To render the SQL without connecting to any database:

```bash
./.venv/Scripts/python.exe -m alembic upgrade head --sql
```
