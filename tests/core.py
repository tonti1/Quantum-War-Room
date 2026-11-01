"""Persistencia, configuraciones y datos. No abre ni requiere MetaTrader 5."""
from __future__ import annotations
import hashlib
import json
import os
import sqlite3
import time
import uuid
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent
DATA = BASE / 'data'
REPORTS = BASE / 'reports'
DB = BASE / 'state.db'
for folder in (DATA, REPORTS):
    folder.mkdir(exist_ok=True)

ROLES = [
    ('Director', 'Gemini / orquestación'),
    ('Curador de datos', 'Motor Python'),
    ('Investigador', 'Gemini / hipótesis'),
    ('Estratega Tendencial', 'Gemini / parámetros'),
    ('Estratega Reversión', 'Gemini / parámetros'),
    ('Estratega Rupturas', 'Gemini / parámetros'),
    ('Auditor lógico', 'Motor Python'),
    ('Backtester', 'Motor Python'),
    ('Validador robustez', 'Motor Python'),
    ('Monte Carlo', 'Motor Python'),
    ('Gestor de cartera', 'Motor Python'),
    ('Auditor FundingPips', 'Motor Python'),
    ('Relator', 'Motor Python'),
]

DEFAULTS = {
    'initial_balance': 100000.0,
    'funding_profile': 'flex',  # Compatibilidad con misiones anteriores; UI nueva usa Zero por defecto
    'target_pct': 12.0,  # sólo 1 Step Flex
    'daily_loss_pct': 3.0,     # 1 Step Flex: 2% o 3% según compra
    'max_loss_pct': 12.0,  # Flex estático; UI Zero utiliza 5% trailing
    'risk_per_trade_usd': 125.0,
    'max_open_risk_usd': 400.0,
    'spread_points': 2.0,      # SUPUESTO, no especificación del broker
    'slippage_points': 0.5,    # SUPUESTO, por lado
    'point_value_per_lot': 1.0, # SUPUESTO: verificar símbolo real
    'lot_step': 0.01,
    'max_lots': 10.0,
    'hold_bars': 8,
    'max_attempts': 6,
    'mc_runs': 600,
    'mc_horizon_days': 60,
    'max_requests': 12,
    'min_trades_dev': 30,
    'min_trades_per_strategy': 8,
    'seed': 42,
}


def connect():
    con = sqlite3.connect(str(DB), timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA journal_mode=WAL')
    con.execute('PRAGMA busy_timeout=30000')
    return con


def initialize():
    with connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY, status TEXT NOT NULL, created REAL NOT NULL,
            updated REAL NOT NULL, stage TEXT NOT NULL, stage_started REAL NOT NULL,
            progress INTEGER NOT NULL,
            attempts INTEGER NOT NULL, max_attempts INTEGER NOT NULL,
            model TEXT NOT NULL, data_path TEXT NOT NULL, config TEXT NOT NULL,
            requests INTEGER NOT NULL DEFAULT 0, stop_requested INTEGER NOT NULL DEFAULT 0,
            pid INTEGER, error TEXT NOT NULL DEFAULT '', finished_at REAL
        );
        CREATE TABLE IF NOT EXISTS stage_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL,
            stage TEXT NOT NULL, duration_seconds REAL NOT NULL, ended_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL, at REAL NOT NULL,
            agent TEXT NOT NULL, message TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'info'
        );
        CREATE TABLE IF NOT EXISTS trials (
            id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL, attempt INTEGER NOT NULL,
            created REAL NOT NULL, specs TEXT NOT NULL, metrics TEXT NOT NULL,
            score REAL NOT NULL
        );
        ''')
        # Migración idempotente: puede correr en Streamlit y en worker.py
        # simultáneamente; SQLite compara nombres de columnas sin distinguir mayúsculas.
        cols = {x['name'].casefold() for x in c.execute('PRAGMA table_info(jobs)')}
        if 'finished_at' not in cols:
            try:
                c.execute('ALTER TABLE jobs ADD COLUMN finished_at REAL')
            except sqlite3.OperationalError as exc:
                # Otro proceso puede haber añadido la columna tras nuestro PRAGMA.
                if 'duplicate column name' not in str(exc).casefold():
                    raise
                current = {x['name'].casefold() for x in c.execute('PRAGMA table_info(jobs)')}
                if 'finished_at' not in current:
                    raise


def new_job(data_path, config, model):
    initialize()
    ident = uuid.uuid4().hex[:12]
    now = time.time()
    with connect() as c:
        c.execute('''INSERT INTO jobs
            (id,status,created,updated,stage,stage_started,progress,attempts,max_attempts,model,data_path,config)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
            (ident,'EN_COLA',now,now,'Preparación',now,0,0,int(config['max_attempts']),
             model,str(data_path),json.dumps(config)))
    event(ident, 'Director', 'Misión creada; aguardando al trabajador.')
    return ident


def update_job(job_id, **fields):
    if not fields:
        return
    now = time.time()
    fields['updated'] = now
    if fields.get('status') in ('COMPLETADO','ERROR'):
        fields['finished_at'] = now
    elif fields.get('status') == 'EJECUTANDO':
        fields['finished_at'] = None
    keys = list(fields)
    with connect() as c:
        if 'stage' in fields:
            previous = c.execute('SELECT stage,stage_started FROM jobs WHERE id=?',(job_id,)).fetchone()
            if previous and previous['stage'] != fields['stage']:
                c.execute('INSERT INTO stage_history (job_id,stage,duration_seconds,ended_at) VALUES (?,?,?,?)',
                          (job_id,previous['stage'],max(0,now-previous['stage_started']),now))
                fields['stage_started'] = now
                keys = list(fields)
        c.execute(f"UPDATE jobs SET {', '.join(k+'=?' for k in keys)} WHERE id=?",
                  [fields[k] for k in keys]+[job_id])


def event(job_id, agent, msg, kind='info'):
    with connect() as c:
        c.execute('INSERT INTO events (job_id,at,agent,message,kind) VALUES (?,?,?,?,?)',
                  (job_id,time.time(),agent,str(msg)[:4000],kind))


def get_jobs(limit=12):
    initialize()
    with connect() as c:
        return [dict(x) for x in c.execute('SELECT * FROM jobs ORDER BY created DESC LIMIT ?', (limit,))]


def get_job(job_id):
    with connect() as c:
        x = c.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
        return dict(x) if x else None


def get_events(job_id, limit=100):
    with connect() as c:
        return [dict(x) for x in c.execute('SELECT * FROM events WHERE job_id=? ORDER BY id DESC LIMIT ?', (job_id,limit))]


def get_trials(job_id):
    with connect() as c:
        return [dict(x) for x in c.execute('SELECT * FROM trials WHERE job_id=? ORDER BY id', (job_id,))]


def add_trial(job_id, attempt, specs, metrics, score):
    with connect() as c:
        c.execute('INSERT INTO trials (job_id,attempt,created,specs,metrics,score) VALUES (?,?,?,?,?,?)',
                  (job_id, attempt, time.time(), json.dumps(specs), json.dumps(metrics), float(score)))


def normalize_data(raw: pd.DataFrame):
    """OHLC (UTC); si fechas sin zona, exige que sean UTC mediante la interfaz."""
    if raw.empty:
        raise ValueError('Archivo sin filas.')
    original_cols = list(raw.columns)
    df = raw.copy()
    df.columns = [str(x).strip().lower() for x in df.columns]
    for possible in ('datetime','date','timestamp','time'):
        if possible in df.columns:
            dates = pd.to_datetime(df.pop(possible), utc=True, errors='coerce')
            df.index = pd.DatetimeIndex(dates)
            break
    else:
        df.index = pd.DatetimeIndex(pd.to_datetime(df.index, utc=True, errors='coerce'))
    mapping = {'open':'Open','high':'High','low':'Low','close':'Close','volume':'Volume'}
    missing = [v for k,v in mapping.items() if k != 'volume' and k not in df.columns]
    if missing:
        raise ValueError(f'Faltan columnas OHLC: {missing}; encontradas: {original_cols}')
    df = df.rename(columns=mapping)
    keep = [c for c in ('Open','High','Low','Close','Volume') if c in df]
    df = df[keep].copy()
    for col in keep:
        df[col] = pd.to_numeric(df[col], errors='coerce')
    df = df[~df.index.isna()].dropna(subset=['Open','High','Low','Close'])
    df = df[~df.index.duplicated(keep='first')].sort_index()
    valid = (df['High'] >= df[['Open','Close','Low']].max(axis=1)) & (df['Low'] <= df[['Open','Close','High']].min(axis=1)) & (df['Low'] > 0)
    bad = int((~valid).sum())
    if bad:
        raise ValueError(f'{bad} velas con OHLC inconsistente; corrige el origen.')
    if len(df) < 350:
        raise ValueError('Se necesitan al menos 350 velas intradiarias para iniciar; más historial es preferible.')
    return df


def save_uploaded_csv(blob: bytes):
    digest = hashlib.sha256(blob).hexdigest()[:20]
    path = DATA / f'upload_{digest}.csv'
    path.write_bytes(blob)
    df = normalize_data(pd.read_csv(path))
    return path, df


def load_data(path):
    return normalize_data(pd.read_csv(path))




def save_uploaded_many(uploads):
    """Consolidar archivos de diferentes periodos (OHLC UTC) y detectar conflictos.
    uploads: secuencia de pares (nombre, bytes). No sobreescribir archivos históricos.
    """
    frames=[]
    for name, blob in uploads:
        frame=normalize_data(pd.read_csv(__import__('io').BytesIO(blob)))
        frames.append(frame)
    if not frames:
        raise ValueError('No se seleccionaron archivos.')
    stacked=pd.concat(frames).sort_index()
    duplicates=stacked.index.duplicated(keep=False)
    if duplicates.any():
        candidates=stacked.loc[duplicates]
        for _, g in candidates.groupby(level=0):
            if len(g.drop_duplicates())>1:
                raise ValueError('Archivos solapados con precios diferentes: verifica fuente y vencimientos.')
        stacked=stacked[~stacked.index.duplicated(keep='first')]
    packed=stacked.to_csv(index_label='datetime').encode('utf-8')
    digest=hashlib.sha256(packed).hexdigest()[:20]
    destination=DATA/f'merged_{digest}.csv'
    destination.write_bytes(packed)
    return destination, normalize_data(stacked)

YAHOO_SOURCE_PREFIX = 'YAHOO_AUTO|'


def yahoo_auto_source(interval='15m', period='30d'):
    """Descriptor de descarga; el worker la realiza sin bloquear Streamlit."""
    if interval not in ('5m', '15m', '30m') or period not in ('5d', '30d','60d'):
        raise ValueError('Combinación de Yahoo no permitida.')
    return f'{YAHOO_SOURCE_PREFIX}NQ=F|{interval}|{period}'


def parse_yahoo_auto_source(source):
    if not str(source).startswith(YAHOO_SOURCE_PREFIX):
        return None
    parts = str(source).split('|')
    if len(parts) != 4 or parts[1] != 'NQ=F':
        raise ValueError('Fuente Yahoo inválida.')
    yahoo_auto_source(parts[2], parts[3])  # validar intervalo y periodo
    return parts[1], parts[2], parts[3]


def yahoo_snapshot(ticker='NQ=F', interval='15m', period='30d', cache_hours=3):
    """Descarga OHLC para investigación o reutiliza una descarga reciente.

    Nunca convierte NQ=F en NDX100; la serie resultante es solo exploratoria.
    """
    if ticker != 'NQ=F' or interval not in ('5m','15m','30m') or period not in ('5d','30d','60d'):
        raise ValueError('Fuente/intervalo/período de Yahoo no autorizado.')
    stem = f'yahoo_NQ_F_{interval}_{period}_'
    cache = sorted(DATA.glob(stem + '*.csv'), reverse=True)
    for existing in cache:
        if time.time() - existing.stat().st_mtime <= cache_hours * 3600:
            try:
                return existing, load_data(existing)
            except (OSError, ValueError, pd.errors.ParserError):
                continue
    import yfinance as yf
    try:
        df = yf.download(ticker, interval=interval, period=period, progress=False,
                         auto_adjust=False, multi_level_index=False, threads=False,
                         timeout=20)
    except Exception as exc:
        raise RuntimeError(f'Error descargando {ticker} en Yahoo Finance: {exc}') from exc
    if df is None or df.empty:
        raise ValueError(f'Yahoo no devolvió velas para {ticker} {interval}/{period}. '
                         'Puede haber limitación de tasa o de disponibilidad; prueba más tarde o usa un CSV.')
    df = normalize_data(df)
    target = DATA / (stem + time.strftime('%Y%m%d_%H%M%S',time.gmtime()) + '.csv')
    df.to_csv(target, index_label='datetime')
    return target, df


def get_stage_history(job_id):
    with connect() as c:
        return [dict(x) for x in c.execute(
            'SELECT stage, duration_seconds, ended_at FROM stage_history WHERE job_id=? ORDER BY id DESC',(job_id,))]


COMMUNITY_SOURCE = 'COMMUNITY_NQ|15m'
COMMUNITY_URL = ('https://raw.githubusercontent.com/kfccolonel1/BARS/main/'
                 'NQ/1min/NQ_1min_continuous.csv.gz')


def community_snapshot(cache_days=14):
    """Descarga voluntaria de CSV comunitario 1min y lo agrega a 15min.

    Dataset NO auditado, sin ajustes de vencimiento, procedencia heterogénea;
    NO usar como proxy de condiciones CFD FundingPips.
    """
    import urllib.request
    import gzip
    archive=DATA/'community_NQ_1min_continuous.csv.gz'
    target=DATA/'community_NQ_15min.csv'
    if target.is_file() and time.time()-target.stat().st_mtime < cache_days*86400:
        return target, load_data(target)
    temp=archive.with_suffix('.part')
    try:
        req=urllib.request.Request(COMMUNITY_URL,headers={'User-Agent':'QuantumWarRoom-Research/2.1'})
        with urllib.request.urlopen(req,timeout=50) as resp, open(temp,'wb') as out:
            read_bytes=0
            while True:
                chunk=resp.read(1024*1024)
                if not chunk:break
                read_bytes+=len(chunk)
                if read_bytes>90*1024*1024:
                    raise ValueError('El archivo comunitario excede 90 MB comprimido; usa descarga manual.')
                out.write(chunk)
        temp.replace(archive)
        with gzip.open(archive,'rt',encoding='utf-8') as fd:
            raw=pd.read_csv(fd,low_memory=False)
        data=normalize_data(raw)
        volume={'Open':'first','High':'max','Low':'min','Close':'last'}
        if 'Volume' in data.columns:volume['Volume']='sum'
        data=data.resample('15min').agg(volume).dropna(subset=['Open','High','Low','Close'])
        data=normalize_data(data)
        data.to_csv(target,index_label='datetime')
        return target,data
    except Exception:
        temp.unlink(missing_ok=True)
        raise
