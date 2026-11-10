"""Límite compartido y duradero de Gemini: 14 solicitudes/60 segundos/proyecto.

No afirma conocer cuotas del proveedor. Suma todas las llamadas que pasan por este
módulo en la misma máquina/SQLite; otros clientes del mismo proyecto no se incluyen.
"""
from __future__ import annotations
import re
import os
import sqlite3
import time
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

WINDOW = 60.0
HALF_WINDOW = 30.0
DEFAULT_RPM = 14
DEFAULT_HALF_WINDOW_LIMIT = 7


def _db():
    if os.environ.get('QWR_QUOTA_DB'):
        # Optional shared project ledger for isolated research workspaces.
        db=sqlite3.connect(os.environ['QWR_QUOTA_DB'],timeout=30)
        db.execute('PRAGMA busy_timeout=30000')
        return db
    from core import connect
    return connect()


def initialize():
    with _db() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS gemini_request_slots (
            id INTEGER PRIMARY KEY AUTOINCREMENT, reserved_at REAL NOT NULL,
            job_id TEXT NOT NULL, model TEXT NOT NULL)''')
        db.execute('''CREATE TABLE IF NOT EXISTS gemini_quota_control (
            id INTEGER PRIMARY KEY CHECK (id=1), not_before REAL NOT NULL DEFAULT 0)''')
        db.execute('INSERT OR IGNORE INTO gemini_quota_control(id,not_before) VALUES(1,0)')
        db.execute('''CREATE TABLE IF NOT EXISTS gemini_token_reservations (
            reserved_at REAL NOT NULL, model TEXT NOT NULL, tokens INTEGER NOT NULL)''')


def note_rate_limit(error: Exception | str):
    """En 429 RPM, esperar Retry-After si se proporcionó, si no 65s.
    Daily-quota y otros errores pueden requerir pausa externa.
    """
    msg=str(error)
    match=re.search(r'retry in\s*([0-9]+(?:\.[0-9]+)?)s',msg,re.I)
    delay=max(65.,float(match.group(1))+3.) if match else 65.
    if any(x in msg.lower() for x in ('per day','perday','requestsperday','daily quota')):
        la=datetime.now(ZoneInfo('America/Los_Angeles'))
        midnight=(la+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
        delay=max(delay,midnight.timestamp()-time.time()+120.)
    initialize()
    with _db() as db:
        db.execute('UPDATE gemini_quota_control SET not_before=max(not_before,?) WHERE id=1',
                   (time.time()+delay,))
    return delay


def reserve(job_id,model,*,rpm=DEFAULT_RPM,daily_limit=450,tpm=None,tokens=0,cancelled=None,on_wait=None,sleep=time.sleep,clock=time.time):
    """Reserva ANTES de enviar la llamada, transacción IMMEDIATE entre workers.
    Mantiene un margen por debajo del límite anunciado de 15 RPM.
    """
    if not 1 <= int(rpm) <= DEFAULT_RPM:
        raise ValueError('Por seguridad se permite como máximo 14 RPM.')
    if not 1 <= int(daily_limit) <= 450:
        raise ValueError('La cuota local diaria no puede superar 450 en esta configuración.')
    if tpm is not None and not 0<int(tokens)<=int(tpm):
        raise ValueError('Request token reservation exceeds configured TPM')
    initialize()
    while True:
        if cancelled and cancelled():
            raise InterruptedError('Solicitud Gemini cancelada o pausada por el usuario.')
        now=float(clock())
        with _db() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DELETE FROM gemini_request_slots WHERE reserved_at<?',(now-86400*3,))
            db.execute('DELETE FROM gemini_token_reservations WHERE reserved_at<?',(now-WINDOW,))
            token_rows=db.execute('SELECT reserved_at,tokens FROM gemini_token_reservations WHERE model=? AND reserved_at>? ORDER BY reserved_at',
                                  (str(model),now-WINDOW)).fetchall()
            tokens_used=sum(r[1] for r in token_rows)
            token_ok=tpm is None or tokens_used+int(tokens)<=int(tpm)
            blocked=float(db.execute('SELECT not_before FROM gemini_quota_control WHERE id=1').fetchone()[0])
            earliest=db.execute('''SELECT reserved_at FROM gemini_request_slots
                WHERE reserved_at>? ORDER BY reserved_at ASC LIMIT 1''',(now-WINDOW,)).fetchone()
            last_minute=int(db.execute('SELECT count(*) FROM gemini_request_slots WHERE reserved_at>?',
                (now-WINDOW,)).fetchone()[0])
            last_half=int(db.execute('SELECT count(*) FROM gemini_request_slots WHERE reserved_at>?',
                (now-HALF_WINDOW,)).fetchone()[0])
            oldest_half=db.execute('''SELECT reserved_at FROM gemini_request_slots
                WHERE reserved_at>? ORDER BY reserved_at ASC LIMIT 1''',(now-HALF_WINDOW,)).fetchone()
            la=datetime.fromtimestamp(now,ZoneInfo('America/Los_Angeles'))
            midnight=la.replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
            day_count=int(db.execute('SELECT count(*) FROM gemini_request_slots WHERE reserved_at>=?',
                (midnight,)).fetchone()[0])
            if now>=blocked and last_minute<int(rpm) and last_half<min(DEFAULT_HALF_WINDOW_LIMIT,int(rpm)) and day_count<int(daily_limit) and token_ok:
                db.execute('INSERT INTO gemini_request_slots(reserved_at,job_id,model) VALUES(?,?,?)',
                           (now,str(job_id),str(model)))
                if tpm is not None:
                    db.execute('INSERT INTO gemini_token_reservations VALUES(?,?,?)',(now,str(model),int(tokens)))
                return {'reserved_at':now,'rpm_used':last_minute+1,'daily_used':day_count+1}
            midnight_next=(la+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
            wait=max(0.,blocked-now)
            if not token_ok:wait=max(wait,float(token_rows[0][0])+WINDOW+1-now)
            if last_minute>=int(rpm) and earliest:
                wait=max(wait,float(earliest[0])+WINDOW+1.-now)
            if last_half>=min(DEFAULT_HALF_WINDOW_LIMIT,int(rpm)) and oldest_half:
                wait=max(wait,float(oldest_half[0])+HALF_WINDOW+1.-now)
            if day_count>=int(daily_limit):
                wait=max(wait,midnight_next+2.-now)
        if on_wait:
            on_wait(max(1.,wait))
        # Short interruptible sleeps even if waiting until la medianoche del Pacífico.
        remaining=max(1.,wait)
        while remaining>0:
            if cancelled and cancelled():
                raise InterruptedError('Espera de cuota cancelada.')
            part=min(1.,remaining)
            sleep(part)
            remaining-=part
