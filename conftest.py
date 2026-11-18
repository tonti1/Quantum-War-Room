"""Evita que una actualización copiada dentro de tests/tests duplique las pruebas."""
from pathlib import Path
import os
import pytest

# Collection imports worker before autouse fixtures run. Prevent dotenv reads at
# that boundary too; individual test fixtures still replace the SDK/credentials.
os.environ['QWR_OFFLINE']='1'


@pytest.fixture(autouse=True)
def isolated_lab(tmp_path, monkeypatch):
    """Tests must never mutate production history or use live credentials."""
    import dotenv
    monkeypatch.setattr(dotenv,'load_dotenv',lambda *a,**kw:False)
    import core, worker, autonomous_campaign, research_memory, research_reports
    tmp_path = tmp_path / '_lab'
    tmp_path.mkdir()
    for module in (core, worker, autonomous_campaign, research_memory, research_reports):
        if hasattr(module, 'BASE'):
            monkeypatch.setattr(module, 'BASE', tmp_path)
        if hasattr(module, 'REPORTS'):
            monkeypatch.setattr(module, 'REPORTS', tmp_path / 'reports')
    (tmp_path / 'reports').mkdir(exist_ok=True)
    (tmp_path / 'data').mkdir(exist_ok=True)
    monkeypatch.setattr(core, 'DB', tmp_path / 'isolated.db')
    monkeypatch.setattr(core, 'DATA', tmp_path / 'data')
    monkeypatch.setenv('OBSIDIAN_VAULT_PATH', str(tmp_path / 'obsidian'))
    monkeypatch.setenv('GEMINI_API_KEY', '')
    for key in ('QWR_ACTIVE_JOB_ID', 'QWR_CURRENT_ATTEMPT', 'QWR_GEMINI_DAILY_LIMIT'):
        monkeypatch.delenv(key, raising=False)
    core.initialize()
    yield
    for key in ('QWR_ACTIVE_JOB_ID', 'QWR_CURRENT_ATTEMPT', 'QWR_GEMINI_DAILY_LIMIT'):
        os.environ.pop(key, None)


def pytest_ignore_collect(collection_path, config):
    parts = Path(str(collection_path)).parts
    return any(a.casefold() == b.casefold() == 'tests'
               for a, b in zip(parts, parts[1:]))
