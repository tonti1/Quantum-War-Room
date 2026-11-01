import sqlite3
import pytest
from schema_migrations import migrate


def test_existing_database_and_idempotence(tmp_path):
    with sqlite3.connect(tmp_path/'legacy.db') as db:
        db.execute('CREATE TABLE history(value TEXT)')
        db.execute("INSERT INTO history VALUES('keep')")
    for _ in range(2):
        with sqlite3.connect(tmp_path/'legacy.db') as db:migrate(db)
    with sqlite3.connect(tmp_path/'legacy.db') as db:
        assert db.execute('SELECT value FROM history').fetchone()[0]=='keep'
        assert db.execute('SELECT count(*) FROM schema_migrations').fetchone()[0]==1


def test_migration_failure_rolls_back(tmp_path,monkeypatch):
    import schema_migrations as migrations
    monkeypatch.setattr(migrations,'MIGRATIONS',[(1,('CREATE TABLE partial(x)','INVALID SQL'))])
    with pytest.raises(sqlite3.OperationalError):
        with sqlite3.connect(tmp_path/'failure.db') as db:migrations.migrate(db)
    with sqlite3.connect(tmp_path/'failure.db') as db:
        assert not db.execute("SELECT name FROM sqlite_master WHERE name='partial'").fetchone()


def test_manifest_sql_immutability():
    import core
    with core.connect() as db:
        db.execute("INSERT INTO experiment_manifests VALUES('e','{}','hash',0)")
    for statement in ("DELETE FROM experiment_manifests", "UPDATE experiment_manifests SET sha256='changed'"):
        with pytest.raises(sqlite3.IntegrityError):
            with core.connect() as db:db.execute(statement)
