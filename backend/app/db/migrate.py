"""Apply the SQL migrations of the private stack: `python -m app.db.migrate`.

Each file runs once, in name order, in its own transaction together with its record in
`schema_migrations`. Nothing calls this automatically, and it refuses a Supabase database: the
cloud schema is managed by hand and must never receive 000 or 009.

MIGRATION_DATABASE_URL  connection of the database owner (required)
MIGRATIONS_DIR          directories or files to read, separated by ":" (optional)
"""
import asyncio
import hashlib
import os
import sys
from collections.abc import Iterable
from pathlib import Path

import asyncpg

BACKEND = Path(__file__).resolve().parents[2]
DEFAULT_SOURCES = (BACKEND / "migrations", BACKEND.parent / "scripts" / "001_init_schema.sql")
_LOCK = 0x646F63756D10


class MigrationError(RuntimeError):
    """The database or the files are not in a state that can be migrated safely."""


def migration_files(sources: Iterable[Path] = DEFAULT_SOURCES) -> list[Path]:
    files = [file for source in sources for file in (source.glob("*.sql") if source.is_dir() else [source])]
    files.sort(key=lambda file: file.name)
    names = [file.name for file in files]
    if len(set(names)) != len(names):
        raise MigrationError("Two migrations have the same name")
    if not any(name.startswith("001_") for name in names):
        raise MigrationError("001_init_schema.sql was not found; add it to MIGRATIONS_DIR")
    return files


async def migrate(url: str, files: list[Path]) -> list[str]:
    """Apply the files that are not recorded yet and return their names."""
    connection = await asyncpg.connect(url.replace("postgresql+asyncpg://", "postgresql://", 1))
    try:
        if await connection.fetchval("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'supabase_admin')"):
            raise MigrationError("This is a Supabase database; the private migrations must not be applied to it")
        # Held until the connection closes, so a second runner waits and then finds nothing to do.
        await connection.execute("SELECT pg_advisory_lock($1)", _LOCK)
        await connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(name text PRIMARY KEY, checksum text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        recorded = dict(await connection.fetch("SELECT name, checksum FROM schema_migrations"))
        contents = {file.name: file.read_bytes() for file in files}
        checksums = {name: hashlib.sha256(content).hexdigest() for name, content in contents.items()}
        # Check everything before changing anything.
        for name, checksum in recorded.items():
            if name not in checksums:
                raise MigrationError(f"{name} was applied but its file is missing")
            if checksums[name] != checksum:
                raise MigrationError(f"{name} changed after it was applied; add a new migration instead")
        pending = [name for name in contents if name not in recorded]
        if recorded and pending and pending[0] < max(recorded):
            raise MigrationError(f"{pending[0]} sorts before a migration that was already applied")
        for name in pending:
            async with connection.transaction():
                await connection.execute(contents[name].decode())
                await connection.execute(
                    "INSERT INTO schema_migrations (name, checksum) VALUES ($1, $2)", name, checksums[name],
                )
        return pending
    finally:
        await connection.close()


def main() -> int:
    url = os.environ.get("MIGRATION_DATABASE_URL", "")
    if not url:
        print("MIGRATION_DATABASE_URL is not set", file=sys.stderr)
        return 2
    configured = os.environ.get("MIGRATIONS_DIR", "")
    try:
        files = migration_files([Path(p) for p in configured.split(":")] if configured else DEFAULT_SOURCES)
        applied = asyncio.run(migrate(url, files))
    except (MigrationError, asyncpg.PostgresError, OSError) as exc:
        # The connection string holds a password, so only known messages are shown.
        print(f"Migration failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(f"Applied {len(applied)} migrations: {', '.join(applied)}" if applied else "Database is up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
