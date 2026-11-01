"""Regression tests for safe migration from the original 2.0 database."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
import core


def test_migration_from_old_jobs_preserves_data(tmp_path, monkeypatch):
    monkeypatch.setattr(core, 'DB', tmp_path / 'old.db')
    with sqlite3.connect(core.DB) as db:
        db.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, status TEXT, created REAL, updated REAL, stage TEXT, stage_started REAL, progress INTEGER, attempts INTEGER, max_attempts INTEGER, model TEXT, data_path TEXT, config TEXT, requests INTEGER DEFAULT 0, stop_requested INTEGER DEFAULT 0, pid INTEGER, error TEXT DEFAULT '')")
        db.execute("INSERT INTO jobs(id, status, created, updated, stage, stage_started, progress, attempts, max_attempts, model, data_path, config) VALUES('original', 'COMPLETADO', 1, 2, 'Informe', 1, 100, 6, 6, 'demo', 'demo.csv', '{}')")
    core.initialize()
    core.initialize()
    with sqlite3.connect(core.DB) as db:
        cols = [row[1] for row in db.execute('PRAGMA table_info(jobs)')]
        assert sum(c.casefold() == 'finished_at' for c in cols) == 1
        assert db.execute("SELECT status FROM jobs WHERE id='original'").fetchone()[0] == 'COMPLETADO'


def test_legacy_uppercase_column(tmp_path, monkeypatch):
    monkeypatch.setattr(core, 'DB', tmp_path / 'uppercase.db')
    with sqlite3.connect(core.DB) as db:
        db.execute('CREATE TABLE jobs (id TEXT PRIMARY KEY, FINISHED_AT REAL)')
    core.initialize()
    core.initialize()
    with sqlite3.connect(core.DB) as db:
        cols = [row[1] for row in db.execute('PRAGMA table_info(jobs)')]
        assert sum(c.casefold() == 'finished_at' for c in cols) == 1


def test_initialize_concurrently(tmp_path, monkeypatch):
    monkeypatch.setattr(core, 'DB', tmp_path / 'concurrent.db')
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: core.initialize(), range(8)))
    with sqlite3.connect(core.DB) as db:
        cols = [row[1] for row in db.execute('PRAGMA table_info(jobs)')]
        assert sum(c.casefold() == 'finished_at' for c in cols) == 1
