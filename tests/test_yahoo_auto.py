"""Prueba offline de descarga automática y reanudabilidad: no accede a Yahoo ni Gemini."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import core
import worker
from engine import BASE_SPECS


def fake_bars(n=1500):
    idx = pd.date_range('2026-01-05', periods=n, freq='15min', tz='UTC')
    rng = np.random.default_rng(11)
    c = 22000 + rng.normal(0, 10, n).cumsum()
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({
        'Open': o, 'High': np.maximum(o, c) + 4,
        'Low': np.minimum(o, c) - 4, 'Close': c}, index=idx)


def test_worker_automatically_downloads_yahoo_and_persists_csv(monkeypatch, tmp_path):
    monkeypatch.setattr(core, 'DB', tmp_path / 'state.db')
    report_dir = tmp_path / 'reports'
    report_dir.mkdir()
    monkeypatch.setattr(worker, 'REPORTS', report_dir)
    data_path = tmp_path / 'from_yahoo.csv'
    calls = []

    def fake_download(ticker, interval, period):
        calls.append((ticker, interval, period))
        frame = fake_bars()
        frame.to_csv(data_path, index_label='datetime')
        return data_path, frame

    monkeypatch.setattr(worker, 'yahoo_snapshot', fake_download)
    monkeypatch.setattr(worker, 'gemini_propose', lambda *args, **kwargs: BASE_SPECS)
    cfg = {**core.DEFAULTS, 'max_attempts': 1, 'mc_runs': 100}
    job_id = core.new_job(core.yahoo_auto_source('15m', '30d'), cfg,
                          'gemini-3.5-flash-lite')
    worker.run(job_id)
    job = core.get_job(job_id)
    assert calls == [('NQ=F', '15m', '30d')]
    assert job['status'] == 'COMPLETADO'
    assert job['data_path'] == str(data_path)
    assert job['requests'] == 0  # mocked transport
    assert (report_dir / f'{job_id}_resultado.json').is_file()
    data = json.loads((report_dir / f'{job_id}_resultado.json').read_text())
    assert data['data']['rows'] == 1500
