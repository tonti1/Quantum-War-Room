"""Transactional, append-only migrations following the legacy bootstrap."""
import hashlib
import time

MIGRATIONS = [(1, (
    'CREATE TABLE experiment_manifests (experiment_id TEXT PRIMARY KEY, manifest_json TEXT NOT NULL, sha256 TEXT NOT NULL, created REAL NOT NULL)',
    "CREATE TRIGGER manifests_no_update BEFORE UPDATE ON experiment_manifests BEGIN SELECT RAISE(ABORT, 'immutable manifest'); END",
    "CREATE TRIGGER manifests_no_delete BEFORE DELETE ON experiment_manifests BEGIN SELECT RAISE(ABORT, 'immutable manifest'); END",
    'CREATE TABLE durable_checkpoints (scope TEXT NOT NULL, operation TEXT NOT NULL, result_json TEXT NOT NULL, created REAL NOT NULL, PRIMARY KEY(scope,operation))',
    'CREATE TABLE counter_ledger (event_id TEXT PRIMARY KEY, counter TEXT NOT NULL, delta INTEGER NOT NULL CHECK(delta>=0), created REAL NOT NULL)',
))]


def migrate(connection):
    connection.execute('BEGIN IMMEDIATE')
    connection.execute('CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, checksum TEXT NOT NULL, applied REAL NOT NULL)')
    applied=dict(connection.execute('SELECT version,checksum FROM schema_migrations'))
    known={v for v,_ in MIGRATIONS}
    if set(applied)-known:
        raise RuntimeError('Database schema is newer than this code')
    for version,statements in MIGRATIONS:
        checksum=hashlib.sha256('\n'.join(statements).encode()).hexdigest()
        if version in applied:
            if applied[version]!=checksum:raise RuntimeError('Migration checksum mismatch')
            continue
        for statement in statements:connection.execute(statement)
        connection.execute('INSERT INTO schema_migrations VALUES(?,?,?)',(version,checksum,time.time()))
