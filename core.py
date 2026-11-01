"""Persistencia, configuraciones y datos. No abre ni requiere MetaTrader 5."""
from __future__ import annotations
import hashlib
import io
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
    ('Investigador SSRN', 'Lectura de fuentes SSRN y PDFs'),
    ('Optimizador Python', 'Búsqueda de parámetros local'),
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
    'execution_mode': 'legacy_cost',
    'synthetic_reference': 'mid',
    'spread_volatility_sensitivity': 0.25,
    'spread_open_multiplier': 1.5,
    'commission_roundtrip_usd_per_lot': 0.0,
    'spread_points': 2.0,      # SUPUESTO, no especificación del broker
    'slippage_points': 0.5,    # SUPUESTO, por lado
    'point_value_per_lot': 1.0, # SUPUESTO: verificar símbolo real
    'lot_step': 0.01,
    'max_lots': 10.0,
    'hold_bars': 8,
    'python_candidates_per_idea': 6,
    'multiregime_enabled': True,
    'regime_windows': 4,
    'regime_sessions': 18,
    'regime_min_sessions': 72,
    'risk_opt_enabled': True,
    'full_train_risk_recovery': True,
    'risk_opt_pf_gate': 0.9,
    'diversify_after_rejections': 2,  # Solo errores TRAIN; nunca mira holdout
    'gemini_min_interval_seconds': 7.0,
    'max_attempts': 60,
    'max_runtime_minutes': 120,
    'research_mode': 'until_preliminary',
    'mc_runs': 600,
    'mc_horizon_days': 60,
    'max_requests': 12,
    'min_trades_dev': 30,
    'min_trades_per_strategy': 8,
    'min_profit_factor': 1.20,
    'wfa_scheme': 'sessions',
    'wfa_train_start_year': 2021,
    'wfa_train_end_year': 2022,
    'wfa_test_start_year': 2023,
    'wfa_year_window': 'expanding',
    'wfa_min_sessions_per_year': 150,
    'seed': 42,
    'paper_id': 'orb_stocks',
    'paper_pdf_path': '',
}


class ClosingConnection(sqlite3.Connection):
    """Commit/rollback AND close; sqlite3's default context does not close."""
    def __exit__(self, *args):
        try:
            return super().__exit__(*args)
        finally:
            self.close()


def connect():
    con = sqlite3.connect(str(DB), timeout=30, check_same_thread=False, factory=ClosingConnection)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA busy_timeout=30000')
    # Migraciones simultáneas en Windows pueden bloquear temporalmente el PRAGMA.
    for attempt in range(12):
        try:
            con.execute('PRAGMA journal_mode=WAL')
            break
        except sqlite3.OperationalError as exc:
            if 'locked' not in str(exc).lower() or attempt==11:
                con.close()
                raise
            time.sleep(.05*(attempt+1))
    return con


def initialize():
    from schema_migrations import migrate
    with connect() as migration_connection:
        migrate(migration_connection)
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
        CREATE TABLE IF NOT EXISTS run_counters (
            key TEXT PRIMARY KEY, value INTEGER NOT NULL DEFAULT 0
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
    from research_registry import init_registry
    init_registry()


def new_job(data_path, config, model, *, campaign_id=None):
    initialize()
    ident = uuid.uuid4().hex[:12]
    now = time.time()
    with connect() as c:
        if campaign_id:
            c.execute('BEGIN IMMEDIATE')
            campaign=c.execute('SELECT current_job_id,stop_requested FROM autonomous_campaigns WHERE id=?',(campaign_id,)).fetchone()
            if not campaign or campaign['stop_requested']:
                raise ValueError('Campaign unavailable or stopping')
            if campaign['current_job_id']:
                return campaign['current_job_id']
        c.execute('''INSERT INTO jobs
            (id,status,created,updated,stage,stage_started,progress,attempts,max_attempts,model,data_path,config)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
            (ident,'EN_COLA',now,now,'Preparación',now,0,0,int(config['max_attempts']),
             model,str(data_path),json.dumps(config)))
        if campaign_id:
            c.execute('UPDATE autonomous_campaigns SET current_job_id=?,updated=? WHERE id=?',(ident,now,campaign_id))
            c.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?)',
                      (campaign_id,'created:'+ident,json.dumps({'job_id':ident}),now))
    event(ident, 'Director', 'Misión creada; aguardando al trabajador.')
    return ident


def update_job(job_id, **fields):
    if not fields:
        return
    now = time.time()
    fields['updated'] = now
    if fields.get('status') in ('COMPLETADO','ERROR','CANCELADO'):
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
        c.execute('BEGIN IMMEDIATE')
        previous=c.execute('SELECT specs,metrics,score FROM trials WHERE job_id=? AND attempt=?',(job_id,attempt)).fetchone()
        if previous:
            if json.loads(previous['specs'])!=specs or json.loads(previous['metrics'])!=metrics or previous['score']!=float(score):
                raise ValueError('Attempt already committed with different results')
            return
        c.execute('INSERT INTO trials (job_id,attempt,created,specs,metrics,score) VALUES (?,?,?,?,?,?)',
                  (job_id, attempt, time.time(), json.dumps(specs), json.dumps(metrics), float(score)))


def increment_backtests(job_id, count=1):
    """Contabiliza ejecuciones REALES de engine.backtest desde V2.8."""
    if not job_id or int(count)<=0:return
    with connect() as c:
        c.execute('CREATE TABLE IF NOT EXISTS run_counters(key TEXT PRIMARY KEY, value INTEGER NOT NULL DEFAULT 0)')
        c.execute("INSERT INTO run_counters(key,value) VALUES('backtests_total',?) "
                  "ON CONFLICT(key) DO UPDATE SET value=value+excluded.value",(int(count),))
        c.execute("INSERT INTO run_counters(key,value) VALUES(?,?) "
                  "ON CONFLICT(key) DO UPDATE SET value=value+excluded.value",
                  ('job:'+job_id,int(count)))


def get_backtest_counters(job_id=None):
    with connect() as c:
        c.execute('CREATE TABLE IF NOT EXISTS run_counters(key TEXT PRIMARY KEY, value INTEGER NOT NULL DEFAULT 0)')
        keys=['backtests_total']+(['job:'+job_id] if job_id else [])
        result={row['key']:row['value'] for row in c.execute(
            'SELECT key,value FROM run_counters WHERE key IN ('+','.join('?' for _ in keys)+')',keys)}
        return {'total':int(result.get('backtests_total',0)),
                'job':int(result.get('job:'+job_id,0)) if job_id else None}


def read_ohlc_csv(source):
    """CSV y exportación MT5 TSV: detecta el separador sin usar OCR."""
    if isinstance(source, (bytes, bytearray)):
        source = io.BytesIO(source)
    if hasattr(source, 'read'):
        head = source.read(8192)
        source.seek(0)
    else:
        with open(source, 'rb') as f:
            head = f.read(8192)
    head = head.decode('utf-8-sig', errors='replace').splitlines()[0]
    sep = max(('\t', ';', ',', '|'), key=lambda x: head.count(x))
    if head.count(sep) == 0:
        raise ValueError('No se reconoce el separador CSV/TSV; se esperan columnas OHLC.')
    return pd.read_csv(source, sep=sep, encoding='utf-8-sig', low_memory=False)


def normalize_data(raw: pd.DataFrame, source_timezone='UTC', min_rows=350):
    """Normalizar OHLC a UTC. Fechas naive se interpretan según zona DECLARADA."""
    if raw.empty:
        raise ValueError('Archivo sin filas.')
    original_cols=list(raw.columns)
    df=raw.copy()
    # MT5 escribe <DATE> <TIME> <OPEN>... en TSV.
    df.columns=[str(x).strip().strip('<>').strip().lower() for x in df.columns]
    if 'date' in df.columns and 'time' in df.columns:
        date_values=df.pop('date').astype(str).str.strip()
        time_values=df.pop('time').astype(str).str.strip()
        raw_dates=date_values+' '+time_values
    elif 'datetime' in df.columns:
        raw_dates=df.pop('datetime')
    elif 'timestamp' in df.columns:
        raw_dates=df.pop('timestamp')
    elif 'date' in df.columns:
        raw_dates=df.pop('date')
    elif 'time' in df.columns:
        raw_dates=df.pop('time')
    else:
        raw_dates=df.index
    # Las exportaciones que incluyen offset explícito pueden alternar -0400/-0500
    # por horario de verano. pandas requiere utc=True para esos offsets mixtos.
    # Las fechas NAIVE de MT5, en cambio, deben localizarse en la zona DECLARADA.
    values=pd.Series(raw_dates).astype(str)
    offsets=values.str.contains(r'(?:Z|[+-]\d{2}:?\d{2})$',case=False,regex=True,na=False)
    if offsets.any() and not offsets.all():
        raise ValueError('El CSV mezcla fechas con offset y fechas sin zona horaria; normalízalas antes de importarlo.')
    if offsets.all():
        idx=pd.DatetimeIndex(pd.to_datetime(raw_dates,errors='coerce',format='mixed',utc=True))
    else:
        parsed=pd.to_datetime(raw_dates,errors='coerce',format='mixed')
        idx=pd.DatetimeIndex(parsed)
        try:
            idx=idx.tz_localize(source_timezone,ambiguous='raise',nonexistent='raise')
        except Exception as exc:
            raise ValueError(f'Zona horaria inválida o marcas DST ambiguas para {source_timezone}: {exc}') from exc
    df.index=idx.tz_convert('UTC')
    mapping={'open':'Open','high':'High','low':'Low','close':'Close',
             'volume':'Volume','tickvol':'Volume','tick_volume':'Volume','vol':'Volume',
             'spread':'Spread'}
    missing=[v for k,v in mapping.items() if k in ('open','high','low','close') and k not in df.columns]
    if missing:
        raise ValueError(f'Faltan columnas OHLC: {missing}; encontradas: {original_cols}')
    df=df.rename(columns=mapping)
    df=df.loc[:, ~df.columns.duplicated()]
    keep=[c for c in ('Open','High','Low','Close','Volume','Spread') if c in df]
    df=df[keep].copy()
    for col in keep:
        df[col]=pd.to_numeric(df[col],errors='coerce')
    import numpy as np
    if np.isinf(df[['Open','High','Low','Close']].to_numpy(dtype=float)).any():
        raise ValueError('OHLC contiene valores infinitos.')
    df=df[~df.index.isna()].dropna(subset=['Open','High','Low','Close'])
    # Conflictos en el mismo fichero son un error, no se deben descartar en silencio.
    dup=df.index.duplicated(keep=False)
    if dup.any():
        for _, group in df.loc[dup].groupby(level=0):
            if len(group.drop_duplicates()) > 1:
                raise ValueError('El archivo contiene timestamps duplicados con velas distintas.')
    df=df[~df.index.duplicated(keep='first')].sort_index()
    valid=(df['High']>=df[['Open','Close','Low']].max(axis=1)) & (df['Low']<=df[['Open','Close','High']].min(axis=1)) & (df['Low']>0)
    bad=int((~valid).sum())
    if bad:
        raise ValueError(f'{bad} velas con OHLC inconsistente.')
    if len(df)<int(min_rows):
        raise ValueError(f'Se necesitan al menos {min_rows} velas intradiarias para iniciar.')
    return df


def _catalogue_path():
    return DATA/'datasets.json'


def _read_json(path, default):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def _write_json(path, payload):
    # os.replace es atómico para una configuración pequeña en disco local.
    temp=path.with_name(path.name+f'.{uuid.uuid4().hex[:8]}.tmp')
    temp.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    os.replace(temp,path)


def get_preferences():
    return _read_json(BASE/'ui_preferences.json',{})


def save_preferences(data):
    safe={k:v for k,v in data.items() if k not in ('GEMINI_API_KEY','api_key','password')}
    _write_json(BASE/'ui_preferences.json',safe)


def get_datasets():
    catalog=_read_json(_catalogue_path(),{})
    # Omitir entradas eliminadas; evitar filtrar archivos arbitrarios fuera de data/.
    return {name:entry for name,entry in catalog.items()
            if (DATA/name).is_file() and Path(name).name==name}


def register_dataset(path, frame, label=None, source_timezone='UTC'):
    path=Path(path)
    if path.parent.resolve()!=DATA.resolve():
        raise ValueError('Solo pueden registrarse archivos dentro de data/.')
    delta=frame.index.to_series().diff().dt.total_seconds().div(60)
    median=float(delta[delta>0].median()) if delta.gt(0).any() else 0
    registry=get_datasets()
    registry[path.name]={'name':path.name,'label':label or path.name,
        'rows':len(frame),'first_utc':str(frame.index.min()),'last_utc':str(frame.index.max()),
        'median_minutes':round(median,3),'source_timezone':source_timezone}
    _write_json(_catalogue_path(),registry)
    return path


def save_uploaded_csv(blob: bytes, source_timezone='UTC', name='Histórico importado'):
    df=normalize_data(read_ohlc_csv(blob),source_timezone=source_timezone)
    packed=df.to_csv(index_label='datetime').encode('utf-8')
    digest=hashlib.sha256(packed).hexdigest()[:20]
    path=DATA/f'upload_{digest}.csv'
    if not path.is_file():path.write_bytes(packed)
    register_dataset(path,df,label=name,source_timezone=source_timezone)
    return path,df


def load_data(path):
    return normalize_data(read_ohlc_csv(path))


def save_uploaded_many(uploads, source_timezone='UTC'):
    frames=[]
    for name,blob in uploads:
        frame=normalize_data(read_ohlc_csv(blob),source_timezone=source_timezone)
        frames.append(frame)
    return _consolidate(frames,'Históricos combinados',source_timezone)


def _consolidate(frames,label='Históricos combinados',source_timezone='UTC'):
    if not frames:raise ValueError('No se seleccionaron archivos.')
    stacked=pd.concat(frames).sort_index()
    duplicates=stacked.index.duplicated(keep=False)
    if duplicates.any():
        for _,g in stacked.loc[duplicates].groupby(level=0):
            if len(g.drop_duplicates())>1:
                raise ValueError('Conflicto de precios en fechas solapadas; revisar contratos, fuente y zona horaria.')
        stacked=stacked[~stacked.index.duplicated(keep='first')]
    packed=stacked.to_csv(index_label='datetime').encode('utf-8')
    digest=hashlib.sha256(packed).hexdigest()[:20]
    path=DATA/f'merged_{digest}.csv'
    if not path.is_file():path.write_bytes(packed)
    register_dataset(path,stacked,label=label,source_timezone=source_timezone)
    return path,normalize_data(stacked)


def merge_saved_datasets(names):
    registered=get_datasets()
    unique=list(dict.fromkeys(names))
    if len(unique)<2:raise ValueError('Selecciona al menos dos datasets registrados.')
    if any(name not in registered for name in unique):
        raise ValueError('Dataset no registrado.')
    return _consolidate([load_data(DATA/name) for name in unique],
                        'Combinación: '+', '.join(unique[:4]))


def resample_ohlc(frame, minutes):
    minutes=int(minutes)
    if minutes not in (1,5,15,30):raise ValueError('Temporalidad inválida.')
    current=frame.index.to_series().diff().dt.total_seconds().div(60).dropna()
    current=current[current>0]
    if current.empty:raise ValueError('No se reconoce la temporalidad de origen.')
    # No confundir pausas nocturnas o fines de semana con tamaño real de vela.
    base=float(current.quantile(0.10))
    if base > minutes+0.01:
        raise ValueError(f'No se puede crear M{minutes} a partir de barras de ~{base:g} minutos. Se requiere histórico más fino.')
    if abs(base-minutes)<0.01:return frame
    agg={'Open':'first','High':'max','Low':'min','Close':'last'}
    if 'Volume' in frame:agg['Volume']='sum'
    if 'Spread' in frame:agg['Spread']='max'
    # Alinear 09:30 NY y evitar barras con huecos; no rellenar tiempos sin negociación.
    result=frame.resample(f'{minutes}min').agg(agg).dropna(subset=['Open','High','Low','Close'])
    return normalize_data(result,min_rows=1)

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
