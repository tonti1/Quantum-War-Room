"""Modelo OHLC de Bid/Ask sintético. Nunca equivale a ticks reales.

Una serie OHLC se trata como MID o LAST proxy. Para LAST se asigna
una horquilla conservadora [last, last + spread]; no afirma reconstruir
cotizaciones verdaderas. La apertura/cierre usan lados ejecutables
sin doble descontar el spread.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

VALID_MODELS=('legacy_cost','synthetic_bid_ask')
VALID_REFERENCES=('mid','last_proxy')


def spreads_for(df:pd.DataFrame,cfg:dict)->np.ndarray:
    if cfg.get('execution_mode','legacy_cost')!='synthetic_bid_ask':
        return np.zeros(len(df),dtype=float)
    base=float(cfg['spread_points']); vol=max(0.,float(cfg.get('spread_volatility_sensitivity',0.)))
    cash=max(1.,float(cfg.get('spread_open_multiplier',1.)))
    if base<0 or vol>5 or cash>8:raise ValueError('Parámetros de spread inválidos')
    high=df['High'].astype(float)
    low=df['Low'].astype(float)
    ranges=(high-low).clip(lower=0)
    baseline=ranges.rolling(30,min_periods=5).median().shift(1)
    ratio=ranges.shift(1).div(baseline.replace(0,np.nan)).replace([np.inf,-np.inf],np.nan).fillna(1.)
    multiplier=1+vol*(ratio-1).clip(lower=0,upper=3)
    ny=df.index.tz_convert('America/New_York')
    minutes=ny.hour*60+ny.minute
    # Apertura cash 09:30-10:00 NY, sólo proxy para condiciones volátiles.
    opening=(minutes>=570)&(minutes<600)
    values=(base*multiplier.to_numpy(dtype=float)*np.where(opening,cash,1.))
    return np.maximum(values,0.)


def quote(mid_or_last:float,spread:float,side:str,reference:str='mid')->float:
    if reference not in VALID_REFERENCES:raise ValueError('Referencia de precios inválida')
    if side not in ('buy','sell'):raise ValueError('Lado inválido')
    if reference=='mid':return float(mid_or_last)+(spread/2 if side=='buy' else -spread/2)
    return float(mid_or_last)+(spread if side=='buy' else 0.)


def execution_price(reference_price:float,spread:float,side:str,slippage:float,reference:str='mid')->float:
    return quote(reference_price,spread,side,reference)+(float(slippage) if side=='buy' else -float(slippage))
