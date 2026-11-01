"""Auditoría de solo lectura para Quantum War Room V2.8.

Uso en Windows (dentro de D:\\tradingBot):
  .\\.venv\\Scripts\\python.exe diagnosticar_quantum_v28.py
  .\\.venv\\Scripts\\python.exe diagnosticar_quantum_v28.py --job 3fbcd0bc0481
  .\\.venv\\Scripts\\python.exe diagnosticar_quantum_v28.py --csv "D:\\datos\\ENQ_M1.csv"

No usa Gemini, no genera operaciones, no cambia state.db ni el histórico.
"""
from __future__ import annotations
import argparse
import csv
import json
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path


def coverage(path: Path):
    if not path.is_file():
        print(f"  Histórico no encontrado: {path}")
        return
    per_day = Counter()
    start = end = None
    invalid = duplicates = 0
    seen = set()
    with path.open('r', encoding='utf-8-sig', errors='replace', newline='') as f:
        head = f.readline()
        sep = max(('\t', ',', ';', '|'), key=lambda c: head.count(c))
        f.seek(0)
        reader = csv.DictReader(f, delimiter=sep)
        fields = reader.fieldnames or []
        date_field = next((x for x in fields if x.lower().strip('<>') in ('datetime', 'timestamp', 'date')), None)
        time_field = next((x for x in fields if x.lower().strip('<>') == 'time'), None)
        if not date_field:
            print('  No se reconoce columna de fecha:', fields)
            return
        for row in reader:
            original = str(row[date_field]).strip()
            if time_field:
                original += ' ' + str(row[time_field]).strip()
            date_string = original.split(' ', 1)[0].replace('.', '-').replace('/', '-')
            try:
                date = datetime.fromisoformat(date_string).date()
            except ValueError:
                invalid += 1
                continue
            per_day[date] += 1
            start = original if start is None else start
            end = original
            if len(seen) < 250000:
                if original in seen:
                    duplicates += 1
                seen.add(original)
    total = sum(per_day.values())
    weekdays = sum(d.weekday() < 5 and n >= 500 for d, n in per_day.items())
    print('\nDATOS HISTÓRICOS (fechas tal como vienen; zona horaria por verificar)')
    print('  Archivo:', path.name)
    print('  Filas:', format(total, ','), '| fechas con registros:', len(per_day))
    print('  Desde:', start, '| Hasta:', end)
    print('  Días de lunes a viernes con >= 500 velas:', weekdays)
    print('  Fechas con >= 1000 velas:', sum(n >= 1000 for n in per_day.values()))
    print('  Duplicados exactos de timestamp:', duplicates, '| fechas inválidas:', invalid)
    print('  Registros por mes:', dict(sorted(Counter(d.strftime('%Y-%m') for d, n in per_day.items() for _ in range(n)).items())))
    if total in (100000, 100001):
        print('  AVISO: el número de filas coincide con un posible límite de exportación de 100,000 velas; comprueba el exportador.')
    if len(per_day) < 365:
        print('  AVISO: esta cobertura no permite una validación anual 2021-2022 / 2023.')


def mission(db_path: Path, job_id: str | None):
    if not db_path.is_file():
        print('\nNo se encontró state.db:', db_path)
        return None
    conn = sqlite3.connect('file:' + db_path.resolve().as_posix() + '?mode=ro', uri=True, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        if job_id:
            job = conn.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
        else:
            job = conn.execute('SELECT * FROM jobs ORDER BY created DESC LIMIT 1').fetchone()
        if not job:
            print('No existe la misión seleccionada.'); return None
        job = dict(job)
        cfg = json.loads(job['config'])
        trials = conn.execute('SELECT attempt,score,metrics FROM trials WHERE job_id=? ORDER BY attempt', (job['id'],)).fetchall()
        batch = max(1, int(cfg.get('python_candidates_per_idea', 6)))
        actual = int(job.get('requests') or 0)
        print('\nMISIÓN', job['id'])
        print('  Estado:', job['status'], '| Intentos:', job['attempts'], '/', job['max_attempts'])
        print('  Gemini: llamadas contabilizadas:', actual,
              '| Python variantes por propuesta:', batch)
        print('  Intentos programados para nueva hipótesis Gemini:',
              list(range(1, int(job['max_attempts']) + 1, batch)))
        print('  NOTA: los roles en la interfaz no son llamadas independientes a Gemini.')
        print('  Perfil:', cfg.get('funding_profile'), '| riesgo USD/operación:',cfg.get('risk_per_trade_usd'),
              '| riesgo simultáneo:', cfg.get('max_open_risk_usd'))
        print('  Costos asumidos: spread', cfg.get('spread_points'),
              'pt; slippage', cfg.get('slippage_points'), 'pt/lado; valor punto/lote',cfg.get('point_value_per_lot'))
        print('  Fuente normalizada:', job.get('data_path'))
        print('  Intento | Estado motor | Días operados | Trades | PF | PnL USD | MC')
        for t in trials:
            m = json.loads(t['metrics'])
            summ = m.get('base', {})
            daily = m.get('daily') or []
            mc = m.get('mc') or {}
            explanation = 'OK' if mc.get('available') else str(mc.get('reason', 'no disponible'))
            print(' ',f"{t['attempt']:>3} | {str(summ.get('status', 'N/D')):21} | {len(daily):>3} |"
                      f" {int(summ.get('trades',0)):>4} | {str(summ.get('profit_factor')):>5} |"
                      f" {float(summ.get('total_pnl_usd',0)):>10,.2f} | {explanation[:85]}")
        if trials:
            mc_unavailable = sum(not (json.loads(t['metrics']).get('mc') or {}).get('available') for t in trials)
            print('  Intentos sin Monte Carlo:',mc_unavailable, 'de',len(trials))
        try:
            rows = conn.execute('SELECT key, value FROM run_counters WHERE key IN (?,?)',
                                ('backtests_total', 'job:'+job['id'])).fetchall()
            print('  Contadores persistidos:',{r['key']:r['value'] for r in rows})
        except sqlite3.OperationalError:
            pass
        return Path(job['data_path'])
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description='Diagnóstico de solo lectura de Quantum War Room V2.8')
    parser.add_argument('--db', default='state.db', help='Ruta a state.db')
    parser.add_argument('--job', help='ID exacto de una misión; predeterminado: más reciente')
    parser.add_argument('--csv', help='Ruta del CSV/TSV histórico que se usó')
    opts = parser.parse_args()
    path = mission(Path(opts.db), opts.job)
    source = Path(opts.csv) if opts.csv else path
    if source:
        coverage(source)
    print('\nDiagnóstico completado. No se ha modificado ningún archivo.')


if __name__ == '__main__':
    main()
