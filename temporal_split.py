"""Separación temporal por sesiones completas sin considerar rendimientos.
Nunca usa datos futuros para seleccionar el punto de corte.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

def futures_session_dates(index):
    """Fecha de la sesión CME Nasdaq: nueva sesión a las 18:00 America/New_York.

    Aproximación para un futuro continuo, no calendario oficial de festivos.
    """
    return np.asarray((index.tz_convert('America/New_York')+pd.Timedelta(hours=6)).date)

def split_by_sessions(frame, development_fraction=.80, timezone='America/New_York',
                      min_development_sessions=2, min_holdout_sessions=1):
    if frame.index.tz is None:
        raise ValueError('La serie de datos requiere un índice con zona horaria.')
    if frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
        raise ValueError('Las fechas deben estar ordenadas y sin duplicados.')
    # Separar en sesiones del mercado, no por fila ni por PnL.
    dates=futures_session_dates(frame.index)
    sessions=np.unique(dates)
    if len(sessions)<min_development_sessions+min_holdout_sessions:
        raise ValueError('No existen suficientes sesiones completas para separar desarrollo y holdout.')
    cut=int(len(sessions)*development_fraction)
    cut=max(min_development_sessions,min(len(sessions)-min_holdout_sessions,cut))
    pivot=int(np.searchsorted(dates,sessions[cut],side='left'))
    if not (0<pivot<len(frame)):
        raise ValueError('La separación del holdout produjo un bloque vacío.')
    return pivot,{
        'algorithm':'cme_nq_1800_ny_session_boundary_v2','timezone':'America/New_York (sesión inicia 18:00)',
        'dev_sessions':cut,'holdout_sessions':len(sessions)-cut,
        'dev_end':str(frame.index[pivot-1]),'holdout_start':str(frame.index[pivot]),
        'boundary_session':str(sessions[cut]),'total_sessions':len(sessions)}
