"""Backtester conservador de barras para 3 estrategias compartiendo UNA cuenta.
NO reproduce ticks intrabar ni todas las reglas de FundingPips. Solo investigación.
"""
from __future__ import annotations
from dataclasses import dataclass
import os
import math
import time
import numpy as np
import pandas as pd

FAMILIES = ('trend', 'reversion', 'breakout')

# Esquemas acotados: Gemini no puede ejecutar código arbitrario.
BASE_SPECS = {
    'trend': {'fast': 12, 'slow': 38, 'sl_atr': 1.7, 'tp_atr': 2.5, 'signal_kind': 'ema_cross'},
    'reversion': {'rsi_window': 14, 'buy_under': 30, 'exit_over': 55, 'sl_atr': 1.8, 'tp_atr': 2.1, 'signal_kind': 'rsi'},
    'breakout': {'lookback': 24, 'sl_atr': 1.5, 'tp_atr': 2.6, 'mode': 'orb', 'opening_minutes': 30},
}
RANGES = {
    'trend': {'fast': (4, 30), 'slow': (18, 100), 'sl_atr': (0.6, 4.), 'tp_atr': (0.8, 6.)},
    'reversion': {'rsi_window': (5, 35), 'buy_under': (15, 45), 'exit_over': (45, 80), 'sl_atr': (0.6, 4.), 'tp_atr': (0.8, 6.)},
    'breakout': {'lookback': (8, 80), 'sl_atr': (0.6, 4.), 'tp_atr': (0.8, 6.)},
}
INT_KEYS = {'fast','slow','rsi_window','buy_under','exit_over','lookback'}


def validate_specs(raw):
    if not isinstance(raw, dict):
        raise ValueError('La propuesta debe ser un objeto JSON.')
    if any(not isinstance(k,str) for k in raw):raise ValueError('Specification keys must be strings')
    if any(isinstance(k,str) and k.startswith('STR-') for k in raw):
        import re
        from math_dsl import validate
        ids=[k for k in raw if not k.startswith('_')]
        metadata={'_strategy_id','_scientific_hypotheses','_proposal_contract'}
        if not 1<=len(ids)<=16 or set(raw)-set(ids)-metadata:
            raise ValueError('Invalid generic strategy collection')
        result={}
        for identifier in sorted(ids):
            if not re.fullmatch(r'STR-[a-f0-9]{64}',identifier):raise ValueError('Invalid strategy identifier')
            spec=raw[identifier]
            if not isinstance(spec,dict) or set(spec)!={'formula','sl_atr','tp_atr','risk_multiplier'}:
                raise ValueError('Invalid generic execution specification')
            clean={'formula':validate(spec['formula'])}
            for key,(minimum,maximum) in {'sl_atr':(.6,4.),'tp_atr':(.8,6.),'risk_multiplier':(.25,1.)}.items():
                value=spec[key]
                if type(value) not in (int,float) or not math.isfinite(value) or not minimum<=value<=maximum:
                    raise ValueError('Invalid generic execution parameter: '+key)
                clean[key]=float(value)
            result[identifier]=clean
        return result
    result = {}
    for family in FAMILIES:
        spec = raw.get(family)
        if not isinstance(spec, dict):
            raise ValueError(f'Falta {family}')
        clean = {}
        for k,(a,b) in RANGES[family].items():
            v = spec.get(k)
            if isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v):
                raise ValueError(f'{family}.{k}: número faltante o inválido')
            if not a <= v <= b:
                raise ValueError(f'{family}.{k} fuera de rango {a}..{b}')
            clean[k] = int(v) if k in INT_KEYS else float(v)
        if family=='trend':
            kind=spec.get('signal_kind','ema_cross')
            if kind not in ('ema_cross','intraday_momentum','ema_pullback','volatility_expansion','formula'):
                raise ValueError('trend.signal_kind no admitido')
            clean['signal_kind']=kind
        if family=='reversion':
            kind=spec.get('signal_kind','rsi')
            if kind not in ('rsi','zscore','bollinger','session_mean','formula'):
                raise ValueError('reversion.signal_kind no admitido')
            clean['signal_kind']=kind
        if family=='breakout':
            mode=spec.get('mode','rolling')
            if mode not in ('rolling','orb','orb_retest','momentum_close','volatility_breakout','formula'):
                raise ValueError('breakout.mode debe ser rolling, orb, orb_retest o momentum_close')
            opening=spec.get('opening_minutes',30)
            if type(opening) is not int or opening not in (15,30,60):
                raise ValueError('breakout.opening_minutes debe ser 15, 30 o 60')
            clean['mode']=mode
            clean['opening_minutes']=opening
        # Escala por estrategia evaluada SOLAMENTE sobre TRAIN y validada por WFA.
        multiplier=spec.get('risk_multiplier',1.0)
        if isinstance(multiplier,bool) or not isinstance(multiplier,(int,float)) or not math.isfinite(multiplier) or not 0.25<=multiplier<=1.0:
            raise ValueError(f'{family}.risk_multiplier inválido (0.25-1.0)')
        clean['risk_multiplier']=float(multiplier)
        if (family=='breakout' and clean.get('mode')=='formula') or (family!='breakout' and clean.get('signal_kind')=='formula'):
            from symbolic_formulas import validate_formula
            from math_dsl import DSLValidationError
            try:
                clean['formula']=validate_formula(spec.get('formula'))
            except DSLValidationError as exc:
                raise DSLValidationError(exc.reason,'$.'+family+'.formula'+exc.path[1:],exc.operator) from None
        result[family] = clean
    if result['trend']['fast'] >= result['trend']['slow']:
        raise ValueError('EMA rápida debe ser menor que EMA lenta.')
    if result['reversion']['buy_under'] >= result['reversion']['exit_over']:
        raise ValueError('Umbrales RSI incorrectos.')
    return result


def orb_signal(df, opening_minutes=30):
    """ORB simplificado de apertura cash (09:30 New York); NO reproduce filtro Stocks in Play.

    No tradear antes de que termine el rango, una señal direccional por sesión.
    Usa solo barras cerradas y maneja horario de verano America/New_York.
    Requiere datos intradía alineados al horario; es una adaptación, no una réplica de paper.
    """
    idx=df.index
    if idx.tz is None:
        raise ValueError('ORB necesita índice con zona horaria')
    dt=idx.tz_convert('America/New_York')
    days=dt.date
    minutes=dt.hour*60+dt.minute
    start=9*60+30
    end=start+int(opening_minutes)
    signal=np.zeros(len(df),dtype=int)
    hi=df['High'].to_numpy(dtype=float)
    lo=df['Low'].to_numpy(dtype=float)
    close=df['Close'].to_numpy(dtype=float)
    for day in dict.fromkeys(days):
        loc=np.flatnonzero(days==day)
        opens=loc[(minutes[loc]>=start)&(minutes[loc]<end)]
        if len(opens)<1: continue
        expected=float(np.median(np.diff(dt[loc].asi8))/60e9) if len(loc)>1 else 100000
        if not (0 < expected <= opening_minutes):continue
        if len(opens)*expected < opening_minutes-0.01: continue  # rango incompleto
        upper=float(np.max(hi[opens]));lower=float(np.min(lo[opens]))
        later=loc[(minutes[loc]>=end)&(minutes[loc]<=15*60+30)]
        for i in later:
            if close[i]>upper:
                signal[i]=1;break
            if close[i]<lower:
                signal[i]=-1;break
    return signal


def intraday_momentum_signal(df):
    """Adaptación: signo del retorno durante 09:30-10:00 NY -> entrada en 15:00 NY.
    Solo utiliza el pasado; un cierre del bar de las 15:00 ejecuta al open siguiente.
    No replica los retornos desde cierre anterior del paper Gao et al.
    """
    dt=df.index.tz_convert('America/New_York')
    minute=dt.hour*60+dt.minute
    days=dt.date
    o=df['Open'].to_numpy(dtype=float)
    c=df['Close'].to_numpy(dtype=float)
    signals=np.zeros(len(df),dtype=int)
    for day in dict.fromkeys(days):
        loc=np.flatnonzero(days==day)
        opening=loc[(minute[loc]>=570)&(minute[loc]<600)]
        late=loc[(minute[loc]>=900)&(minute[loc]<930)]
        if len(opening)<2 or len(late)<1:continue
        if float(c[opening[-1]]) > float(o[opening[0]]): direction=1
        elif float(c[opening[-1]]) < float(o[opening[0]]): direction=-1
        else:continue
        signals[late[0]]=direction
    return signals


def orb_retest_signal(df, opening_minutes=30):
    """Adaptación exploratoria: ruptura + primer retest de la frontera ORB.
    No constituye réplica del paper ni implementa microestructura intrabar.
    """
    dt=df.index.tz_convert('America/New_York')
    mins=dt.hour*60+dt.minute
    days=dt.date
    highs=df['High'].to_numpy(dtype=float)
    lows=df['Low'].to_numpy(dtype=float)
    closes=df['Close'].to_numpy(dtype=float)
    signals=np.zeros(len(df),dtype=int)
    start=570; end=start+int(opening_minutes)
    for day in dict.fromkeys(days):
        loc=np.flatnonzero(days==day)
        opening=loc[(mins[loc]>=start)&(mins[loc]<end)]
        if not len(opening):continue
        interval=np.median(np.diff(dt[loc].asi8))/60e9 if len(loc)>1 else 1000
        if interval<=0 or len(opening)*interval<opening_minutes-0.01:continue
        upper=max(highs[opening]); lower=min(lows[opening])
        later=loc[(mins[loc]>=end)&(mins[loc]<=910)]
        broken=0
        for i in later:
            if not broken:
                if closes[i]>upper:broken=1
                elif closes[i]<lower:broken=-1
            elif broken==1 and lows[i]<=upper and closes[i]>upper:
                signals[i]=1;break
            elif broken==-1 and highs[i]>=lower and closes[i]<lower:
                signals[i]=-1;break
    return signals

def indicators(df, specs):
    close = df['Close']
    high, low = df['High'], df['Low']
    tr = pd.concat([high-low, (high-close.shift()).abs(), (low-close.shift()).abs()], axis=1).max(axis=1)
    atr = tr.rolling(14, min_periods=14).mean().shift(1) # vela previa, sin futuro
    if all(k.startswith('STR-') for k in specs):
        from math_dsl import signal
        return {identifier:signal(df,spec['formula']) for identifier,spec in specs.items()},atr.to_numpy()
    f, s = specs['trend']['fast'], specs['trend']['slow']
    em_f = close.ewm(span=f, adjust=False).mean()
    em_s = close.ewm(span=s, adjust=False).mean()
    trend = pd.Series(0, index=df.index, dtype=int)
    trend.loc[(em_f>em_s) & (em_f.shift(1)<=em_s.shift(1))] = 1
    trend.loc[(em_f<em_s) & (em_f.shift(1)>=em_s.shift(1))] = -1
    if specs['trend'].get('signal_kind')=='formula':
        from symbolic_formulas import signal as symbolic_signal
        trend[:]=symbolic_signal(df,specs['trend']['formula'])
    elif specs['trend'].get('signal_kind')=='intraday_momentum':
        trend[:]=intraday_momentum_signal(df)
    elif specs['trend'].get('signal_kind')=='ema_pullback':
        # Precio recupera EMA rápida en dirección de tendencia lenta dominante.
        trend[:]=0
        trend.loc[(em_f>em_s)&(close>em_f)&(close.shift(1)<=em_f.shift(1))]=1
        trend.loc[(em_f<em_s)&(close<em_f)&(close.shift(1)>=em_f.shift(1))]=-1
    elif specs['trend'].get('signal_kind')=='volatility_expansion':
        # Extremos de velas previas: sin usar el máximo de la propia barra.
        lookback=int(specs['trend']['slow'])
        upper=high.rolling(lookback,min_periods=lookback).max().shift(1)
        lower=low.rolling(lookback,min_periods=lookback).min().shift(1)
        expanding=tr.rolling(5,min_periods=5).mean().shift(1)>tr.rolling(lookback,min_periods=lookback).mean().shift(1)*1.12
        trend[:]=0
        trend.loc[(close>upper)&expanding]=1
        trend.loc[(close<lower)&expanding]=-1
    p = specs['reversion']
    delta = close.diff()
    up = delta.clip(lower=0).ewm(alpha=1/p['rsi_window'],adjust=False,min_periods=p['rsi_window']).mean()
    dn = (-delta.clip(upper=0)).ewm(alpha=1/p['rsi_window'],adjust=False,min_periods=p['rsi_window']).mean()
    rsi = 100 - (100/(1+up/dn.replace(0,np.nan)))
    rev = pd.Series(0,index=df.index,dtype=int)
    if p.get('signal_kind')=='formula':
        from symbolic_formulas import signal as symbolic_signal
        rev[:]=symbolic_signal(df,p['formula'])
    elif p.get('signal_kind','rsi') in ('zscore','bollinger','session_mean'):
        window=p['rsi_window']
        mean=close.rolling(window,min_periods=window).mean().shift(1)
        std=close.rolling(window,min_periods=window).std().shift(1)
        mode=p.get('signal_kind','rsi')
        threshold=max(.5,min(2.8,(50-p['buy_under'])/10.))
        if mode=='session_mean':
            # Media intrasesión previa; no usa VWAP sin volumen del broker.
            dates=df.index.tz_convert('America/New_York').date
            mean=close.groupby(dates).transform(lambda x:x.expanding().mean().shift(1))
            std=close.groupby(dates).transform(lambda x:x.expanding().std().shift(1))
        z=(close-mean)/std.replace(0,np.nan)
        if mode=='bollinger': threshold=max(1.0,threshold)
        rev.loc[(z < -threshold) & (z.shift(1)>=-threshold)]=1
    else:
        rev.loc[(rsi<p['buy_under']) & (rsi.shift(1)>=p['buy_under'])] = 1
    n = specs['breakout']['lookback']
    upper = high.rolling(n,min_periods=n).max().shift(1)
    lower = low.rolling(n,min_periods=n).min().shift(1)
    breakout = pd.Series(0,index=df.index,dtype=int)
    if specs['breakout'].get('mode')=='formula':
        from symbolic_formulas import signal as symbolic_signal
        breakout[:]=symbolic_signal(df,specs['breakout']['formula'])
    elif specs['breakout'].get('mode')=='orb':
        breakout[:]=orb_signal(df,specs['breakout']['opening_minutes'])
    elif specs['breakout'].get('mode')=='orb_retest':
        breakout[:]=orb_retest_signal(df,specs['breakout']['opening_minutes'])
    elif specs['breakout'].get('mode')=='momentum_close':
        breakout[:]=intraday_momentum_signal(df)
    elif specs['breakout'].get('mode')=='volatility_breakout':
        # Señales al cierre de barra (ejecución a apertura siguiente).
        baseline=tr.rolling(n,min_periods=n).mean().shift(1)
        compressed=tr.rolling(5,min_periods=5).mean().shift(1)<baseline*.85
        breakout.loc[(close>upper)&compressed]=1
        breakout.loc[(close<lower)&compressed]=-1
    else:
        breakout.loc[close>upper] = 1
        breakout.loc[close<lower] = -1
    return {'trend':trend.to_numpy(), 'reversion':rev.to_numpy(), 'breakout':breakout.to_numpy()}, atr.to_numpy()


def _backtest_impl(df, specs, cfg, active_families=None):
    specs = validate_specs(specs)
    strategy_ids=tuple(specs)
    active_families=tuple(strategy_ids if active_families is None else active_families)
    if not active_families or len(set(active_families))!=len(active_families) or any(f not in strategy_ids for f in active_families):
        raise ValueError('Familias activas inválidas')
    if len(df) < 200:
        raise ValueError('No hay suficientes barras para los indicadores.')
    signals, atr = indicators(df,specs)
    o,h,l,c = [df[x].to_numpy(dtype=float) for x in ('Open','High','Low','Close')]
    # +03:00 fijo, tal como la regla publicada para el reinicio diario; verificar plataforma.
    platform_day = (df.index.tz_convert('Etc/GMT-3')).date
    balance = float(cfg['initial_balance'])
    initial = balance
    zero = cfg.get('funding_profile', 'flex') == 'zero'
    target = math.inf if zero else initial*(1+float(cfg['target_pct'])/100)
    floor = initial*(1-float(cfg['max_loss_pct'])/100)
    peak_equity = initial
    from synthetic_execution import spreads_for, quote, execution_price, VALID_MODELS, VALID_REFERENCES
    execution_mode=cfg.get('execution_mode','legacy_cost')
    if execution_mode not in VALID_MODELS:raise ValueError('Modelo de ejecución inválido')
    synthetic=execution_mode=='synthetic_bid_ask'
    reference=cfg.get('synthetic_reference','mid')
    if reference not in VALID_REFERENCES:raise ValueError('Referencia sintética inválida')
    spreads=spreads_for(df,cfg) if synthetic else None
    slip=float(cfg['slippage_points'])
    if slip<0:raise ValueError('Slippage no puede ser negativo')
    commission=float(cfg.get('commission_roundtrip_usd_per_lot',0.))
    if commission<0:raise ValueError('Comisión no puede ser negativa')
    fee_pts = float(cfg['spread_points'])+2*slip
    tick=float(cfg.get('tick_size_points',0.))
    if not math.isfinite(tick) or tick<0:raise ValueError('Invalid tick size')
    pv = float(cfg['point_value_per_lot'])
    risk = float(cfg['risk_per_trade_usd'])
    max_risk = float(cfg['max_open_risk_usd'])
    lot_step = float(cfg['lot_step'])
    max_lots = float(cfg['max_lots'])
    if min(pv,risk,max_risk,lot_step,max_lots) <= 0:
        raise ValueError('Parámetros de tamaño/riesgo deben ser positivos')
    active = {}
    trades = []
    curve = []
    adverse_curve = []
    dates = []
    per_day = {}
    status = 'SIN_OBJETIVO'
    breach_evidence = None
    day_base = balance
    day_start_balance = balance
    previous_day = None

    def exit_side(direction):return 'sell' if direction>0 else 'buy'

    def q(i,raw,side):
        return quote(raw,spreads[i],side,reference) if synthetic else float(raw)

    def executable(i,raw,side):
        price=execution_price(raw,spreads[i],side,slip,reference) if synthetic else float(raw)
        return tick_round(price,side)

    def tick_round(price,side):
        if not tick:return float(price)
        return (math.ceil(price/tick-1e-9) if side=='buy' else math.floor(price/tick+1e-9))*tick

    def exit_from_quote(price, direction):
        price=float(price) + (-slip if direction>0 else slip) if synthetic else float(price)
        return tick_round(price,exit_side(direction))

    def pnl(pos,px):
        cost=(commission*pos['lots'] if synthetic else (fee_pts*pv+commission)*pos['lots'])
        return (float(px)-pos['entry'])*pos['direction']*pos['lots']*pv-cost

    def mark_pnl(pos,i,raw):
        side=exit_side(pos['direction'])
        return pnl(pos,executable(i,raw,side) if synthetic else raw)

    def adverse_pnl(pos,i):
        # Under the same stop-first fill model used below, a stopped position
        # cannot remain exposed to the remainder of the bar. Preserve opening
        # gaps beyond its stop and exit slippage; never clamp to an account floor.
        direction=pos['direction']
        adverse=q(i,l[i] if direction>0 else h[i],exit_side(direction))
        hit=adverse<=pos['stop'] if direction>0 else adverse>=pos['stop']
        if hit:
            opening=q(i,o[i],exit_side(direction))
            price=min(opening,pos['stop']) if direction>0 else max(opening,pos['stop'])
            return pnl(pos,exit_from_quote(price,direction))
        return mark_pnl(pos,i,l[i] if direction>0 else h[i])

    warmup=max(105,int(specs['breakout']['lookback'])+3) if 'breakout' in specs else 105
    for i in range(warmup, len(df)):
        current_day = str(platform_day[i])
        if current_day != previous_day:
            previous_day = current_day
            day_base = max(balance, balance+sum(mark_pnl(p,i,o[i]) for p in active.values()))
            day_start_balance = balance
            per_day[current_day] = {'start':balance,'min_equity':balance,'end':balance,
                                    'pnl_by_strategy':{k:0.0 for k in strategy_ids}}
        dayrec = per_day[current_day]
        last_bar_today = i+1 >= len(df) or platform_day[i+1] != platform_day[i]
        # Entradas se deciden con la vela ANTERIOR, ejecución al open actual.
        if i>0 and platform_day[i-1] == platform_day[i] and not last_bar_today:
            for family in active_families:
                if family in active or not np.isfinite(atr[i-1]) or atr[i-1] <= 0:
                    continue
                direction = int(signals[family][i-1])
                if direction == 0:
                    continue
                stop_pts = atr[i-1]*float(specs[family]['sl_atr'])
                take_pts = atr[i-1]*float(specs[family]['tp_atr'])
                if tick:
                    stop_pts=math.ceil(stop_pts/tick-1e-9)*tick
                    take_pts=math.ceil(take_pts/tick-1e-9)*tick
                if stop_pts <= fee_pts*1.5:
                    continue
                # Include exit costs in planned stop risk. Entry spread/slippage
                # are already embedded in synthetic entry; reserve exit slippage.
                stop_cost=(slip+(tick if tick else 0))*pv+commission if synthetic else fee_pts*pv+commission
                risk_per_lot=stop_pts*pv+stop_cost
                lots = math.floor(min((risk*float(specs[family].get('risk_multiplier',1.0)))/risk_per_lot, max_lots)/lot_step)*lot_step
                if lots < lot_step:
                    continue
                committed = sum(p['risk'] for p in active.values())
                this_risk = lots*risk_per_lot
                if committed + this_risk > max_risk+1e-8:
                    continue
                if cfg.get('respect_risk_headroom',False):
                    remaining=balance-max(floor,day_base*(1-float(cfg['daily_loss_pct'])/100))
                    if committed+this_risk>=remaining:continue
                entry = executable(i,o[i],'buy' if direction>0 else 'sell')
                active[family] = {'direction':direction,'entry':entry,
                                  'stop':entry-direction*stop_pts,
                                  'take':entry+direction*take_pts,
                                  'lots':lots,'risk':this_risk,
                                  'start_i':i,'start_time':str(df.index[i])}

        # Estimación conservadora del peor equity intrabar (combinando extremos).
        worst_equity = balance+sum(adverse_pnl(pos,i) for pos in active.values())
        dayrec['min_equity'] = min(dayrec['min_equity'], worst_equity)
        daily_floor = day_base*(1-float(cfg['daily_loss_pct'])/100)
        open_floating_losses = sum(min(0.0,adverse_pnl(pos,i))
                                  for pos in active.values())
        open_limit_breach = zero and open_floating_losses <= -0.01*initial
        if worst_equity <= daily_floor or worst_equity <= floor or open_limit_breach:
            status = ('BRECHA_RIESGO_ABIERTO' if open_limit_breach else
                      'BRECHA_DIARIA' if worst_equity <= daily_floor else 'BRECHA_TRAILING' if zero else 'BRECHA_TOTAL')
            limit_value = (-.01*initial if open_limit_breach else daily_floor if worst_equity<=daily_floor else floor)
            breach_evidence = {
                'status':status,'timestamp_utc':str(df.index[i]),
                'bar_index':int(i),'platform_day':current_day,
                'worst_equity_usd':round(float(worst_equity),2),
                'daily_floor_usd':round(float(daily_floor),2),
                'total_or_trailing_floor_usd':round(float(floor),2),
                'limit_triggered_usd':round(float(limit_value),2),
                'floating_losses_usd':round(float(open_floating_losses),2),
                'balance_before_breach_usd':round(float(balance),2),
                'last_closed_trade':trades[-1] if trades else None,
                'open_positions':[{ 'strategy':name,'direction':int(pos['direction']),
                    'entry_time':pos['start_time'],'entry_price':round(float(pos['entry']),4),
                    'lots':float(pos['lots']),'assumed_stop':round(float(pos['stop']),4),
                    'worst_pnl_this_bar_usd':round(float(adverse_pnl(pos,i)),2)}
                    for name,pos in active.items()],
                'note':'Estimación OHLC conservadora; no representa secuencia de ticks ni fills reales.'}
            curve.append(worst_equity)
            adverse_curve.append(worst_equity)
            dates.append(df.index[i])
            dayrec['end'] = worst_equity
            break

        for family,pos in list(active.items()):
            direction = pos['direction']
            # Stop/target observan el lado de cierre de la cotización, no OHLC mid.
            adverse=q(i,l[i] if direction>0 else h[i],exit_side(direction))
            favorable=q(i,h[i] if direction>0 else l[i],exit_side(direction))
            stop_hit=(adverse<=pos['stop']) if direction>0 else (adverse>=pos['stop'])
            take_hit=(favorable>=pos['take']) if direction>0 else (favorable<=pos['take'])
            # Stop adverso primero si stop y target están dentro de la misma vela.
            if stop_hit:
                opx=q(i,o[i],exit_side(direction))
                stop_fill=min(opx,pos['stop']) if direction>0 else max(opx,pos['stop'])
                price=exit_from_quote(stop_fill,direction)
                reason='stop'
            elif take_hit:
                price = exit_from_quote(pos['take'],direction)
                reason='target'
            elif last_bar_today or i-pos['start_i']>=int(cfg['hold_bars']):
                price = executable(i,c[i],exit_side(direction))
                reason='session_end' if last_bar_today else 'max_bars'
            else:
                continue
            gain = float(pnl(pos,price))
            balance += gain
            dayrec['pnl_by_strategy'][family] += gain
            trades.append({'strategy':family,'entry_time':pos['start_time'],
                           'exit_time':str(df.index[i]),'direction':direction,
                           'entry':pos['entry'],'exit':float(price),
                           'lots':pos['lots'],'pnl':gain,'reason':reason})
            del active[family]
        equity = balance+sum(mark_pnl(pos,i,c[i]) for pos in active.values())
        dayrec['min_equity'] = min(dayrec['min_equity'], equity)
        dayrec['end'] = balance if last_bar_today else equity
        curve.append(equity)
        adverse_curve.append(min(worst_equity,equity))
        dates.append(df.index[i])
        if equity <= day_base*(1-float(cfg['daily_loss_pct'])/100) or equity <= floor:
            status='BRECHA_DIARIA' if equity <= day_base*(1-float(cfg['daily_loss_pct'])/100) else 'BRECHA_TRAILING' if zero else 'BRECHA_TOTAL'
            breach_evidence = {
                'status':status,'timestamp_utc':str(df.index[i]),'bar_index':int(i),
                'platform_day':current_day,'worst_equity_usd':round(float(equity),2),
                'daily_floor_usd':round(float(day_base*(1-float(cfg['daily_loss_pct'])/100)),2),
                'total_or_trailing_floor_usd':round(float(floor),2),
                'balance_before_breach_usd':round(float(balance),2),
                'last_closed_trade':trades[-1] if trades else None,
                'open_positions':[{'strategy':name,'entry_time':p['start_time'],'lots':p['lots']} for name,p in active.items()],
                'note':'Incumplimiento detectado al cierre de barra; secuencia intrabar no disponible.'}
            break
        if zero:
            # Proxy conservador con equity al cierre de vela; NO captura picos intrabar.
            peak_equity=max(peak_equity,equity)
            floor=min(initial,peak_equity-initial*float(cfg['max_loss_pct'])/100)
        if balance >= target and not active:
            status='OBJETIVO_ALCANZADO'
            break

    if zero and status=='SIN_OBJETIVO':
        status='PERIODO_FINALIZADO'
    if not curve:
        raise ValueError('No se pudo ejecutar backtest; dataset demasiado corto.')
    # Todos los puestos quedan cerrados al final de la sesión siempre, salvo ante breach.
    curve_s = pd.Series(curve,index=pd.DatetimeIndex(dates),dtype=float)
    peaks = curve_s.cummax().clip(lower=initial)
    maxdd = float(((curve_s-peaks)/peaks).min()*100)
    # Include stop-aware adverse excursion against the previously observed peak.
    # Do not presume the current bar's close occurred before its adverse move.
    prior_peaks=peaks.shift(1,fill_value=initial)
    adverse_s=pd.Series(adverse_curve,index=curve_s.index,dtype=float)
    maxdd=min(maxdd,float(((adverse_s-prior_peaks)/prior_peaks).min()*100))
    pnls = [t['pnl'] for t in trades]
    summary = {
        'status':status, 'breach_evidence':breach_evidence, 'funding_profile':cfg.get('funding_profile','flex'),
        'execution_model':execution_mode,'synthetic_reference':reference if synthetic else None,
        'spread_points_assumed':float(cfg['spread_points']),
        'spread_points_mean':round(float(spreads.mean()),4) if synthetic else None,
        'commission_roundtrip_usd_per_lot':commission,
        'trailing_floor_proxy_usd':round(floor,2) if zero else None,
        'total_pnl_usd':round(float(curve_s.iloc[-1]-initial),2),
        'realized_pnl_usd':round(float(balance-initial),2),
        'unrealized_liquidation_pnl_usd':round(float(curve_s.iloc[-1]-balance),2),
        'return_pct':round(float((curve_s.iloc[-1]/initial-1)*100),3),
        'max_drawdown_pct':round(maxdd,3), 'trades':len(trades),
        'win_rate_pct':round(100*sum(x>0 for x in pnls)/len(pnls),2) if pnls else 0.,
        'gross_profit_usd':round(sum(x for x in pnls if x>0),2),
        'gross_loss_usd':round(sum(x for x in pnls if x<0),2),
        'profit_factor':round(sum(x for x in pnls if x>0)/abs(sum(x for x in pnls if x<0)),3) if any(x<0 for x in pnls) else None,
        'by_strategy':{},
        'bars_tested':len(curve_s),
    }
    for family in strategy_ids:
        family_trades=[t for t in trades if t['strategy']==family]
        values=[float(t['pnl']) for t in family_trades]
        wins=[v for v in values if v>0]
        losses=[v for v in values if v<0]
        streak=max_streak=0
        for v in values:
            streak=streak+1 if v<0 else 0
            max_streak=max(max_streak,streak)
        summary['by_strategy'][family]={
            'trades':len(values),'pnl_usd':round(sum(values),2),
            'win_rate_pct':round(100*len(wins)/len(values),2) if values else None,
            'expectancy_usd':round(float(np.mean(values)),2) if values else None,
            'avg_win_usd':round(float(np.mean(wins)),2) if wins else None,
            'avg_loss_usd':round(float(np.mean(losses)),2) if losses else None,
            'profit_factor':round(sum(wins)/abs(sum(losses)),3) if losses else None,
            'max_consecutive_losses':max_streak,
            'gross_profit_usd':round(sum(wins),2),
            'gross_loss_usd':round(sum(losses),2),
        }
    daily=[]
    for day,d in per_day.items():
        daily.append({'day':day,'pnl':round(d['end']-d['start'],2),
                      'adverse':round(d['min_equity']-d['start'],2),
                      **d['pnl_by_strategy']})
    ddf=pd.DataFrame(daily)
    if not ddf.empty and len(ddf)>3:
        summary['daily_strategy_correlation'] = ddf[list(strategy_ids)].corr().round(3).where(lambda x: x.notna(), None).to_dict()
    else:
        summary['daily_strategy_correlation']={}
    return {'summary':summary,'trades':trades,'daily':daily,
            'curve':[{'time':str(t),'equity':round(float(v),2)} for t,v in curve_s.items()]}


def monte_carlo_zero(daily, cfg, repetitions=600, seed=42):
    """Proxy de supervivencia Zero con remuestreo por bloques de PnL diario.

    No estima la probabilidad real de primer retiro: faltan ticks, calendario
    oficial de noticias, reglas por idea, fin de semana y calendario de payouts.
    """
    if len(daily)<12:
        return {'available':False,'reason':f'Solo {len(daily)} días con resultados; Monte Carlo requiere al menos 12. Revisa si hubo brecha temprana, fuente incompleta o pocas sesiones.','profile':'zero'}
    rng=np.random.default_rng(seed)
    pairs=np.asarray([[float(x['pnl']),float(x['adverse'])] for x in daily],dtype=float)
    if not np.isfinite(pairs).all():
        return {'available':False,'reason':'Serie diaria inválida.','profile':'zero'}
    initial=float(cfg['initial_balance'])
    trailing_pct=float(cfg.get('max_loss_pct',5.))/100
    daily_pct=float(cfg['daily_loss_pct'])/100
    horizon=int(cfg['mc_horizon_days'])
    paths=[]; final=[]; breach_count=0; survival_count=0; partial_count=0
    runs=int(repetitions)
    for _ in range(runs):
        cap=initial; peak=initial; vals=[initial]; pnls=[]; state='SUPERVIVE'
        for d in range(horizon):
            if d%3==0: start=int(rng.integers(0,len(pairs)))
            pnl, adverse=pairs[(start+d%3)%len(pairs)]
            # Aproximación de equity al cierre/peor momento diario,
            # no flotantes de posiciones individuales ni máximos intradía.
            floor=min(initial,peak-initial*trailing_pct)
            if cap+adverse <= cap*(1-daily_pct) or cap+adverse <= floor:
                cap=cap+adverse
                state='BRECHA';vals.append(cap);break
            cap+=pnl;pnls.append(pnl);vals.append(cap)
            if cap<=floor:
                state='BRECHA';break
            peak=max(peak,cap)
        if state=='BRECHA': breach_count+=1
        else: survival_count+=1
        # Filtro PARCIAL de elegibilidad: no es posibilidad real de retiro.
        if state!='BRECHA' and len(pnls)>=30:
            last=pnls[-30:]
            profitable=sum(x>=initial*.0025 for x in last)>=7
            profit=cap-initial
            cushion=profit>=initial*.04 # colchón 3% + petición mínima 1%
            consistency=profit>0 and max(pnls,default=0)<=.15*profit
            if profitable and cushion and consistency:partial_count+=1
        final.append(round(cap,2))
        if len(paths)<40:paths.append({'capital':[round(v,2) for v in vals],'result':state})
    p=survival_count/max(1,runs)
    se=math.sqrt(p*(1-p)/max(1,runs))
    return {'available':True,'profile':'zero','runs':runs,
            'survival_pct':round(100*p,2),'breach_pct':round(100*breach_count/max(1,runs),2),
            'partial_eligibility_pct':round(100*partial_count/max(1,runs),2),
            'first_payout_probability_pct':None,  # NO se puede calcular con datos disponibles
            'scope':'Supervivencia/brecha en horizonte; probabilidad de retiro no estimable',
            'mc_sampling_interval_95_pct':[round(max(0,p-1.96*se)*100,2),round(min(1,p+1.96*se)*100,2)],
            'horizon_days':horizon,'block_days':3,'sample_paths':paths,
            'final_capital_sample':final[:2000],
            'note':'Proxy estadístico de supervivencia a partir de cierres y excursión adversa diaria. '
                   'El filtro parcial no es probabilidad de retiro: sin ticks, riesgo por idea, '
                   'noticias, ventana temporal y mayor pérdida vs ganancia. '
                   'Los días de simulación son sesiones remuestreadas, no días calendario.'}


def monte_carlo(daily, cfg, repetitions=600, seed=42):
    if cfg.get('funding_profile','flex') == 'zero':
        return monte_carlo_zero(daily,cfg,repetitions=repetitions,seed=seed)
    """Bootstrap por bloques de 3 días. Estimación exploratoria; NO prueba de aprobación real.
    Se remuestrean P&L y peor excursión diaria juntos para conservar co-dependencia.
    """
    if len(daily)<12:
        return {'available':False,'reason':f'Solo {len(daily)} días con resultados; se requieren al menos 12 días para el remuestreo. Revisa brecha temprana o muestras cortas.'}
    rng=np.random.default_rng(seed)
    pairs=np.asarray([[float(x['pnl']),float(x['adverse'])] for x in daily],dtype=float)
    if not np.isfinite(pairs).all():
        return {'available':False,'reason':'Serie diaria inválida.'}
    attempts=0; pass_count=0; breach_count=0; final=[]; days_to_pass=[]
    samples=[]; master_passes=0; joint_passes=0; master_experiments=0; master_breaches=0
    initial=float(cfg['initial_balance'])
    goal=initial*(1+float(cfg['target_pct'])/100)
    floor=initial*(1-float(cfg['max_loss_pct'])/100)
    n_days=int(cfg['mc_horizon_days'])
    # Una simulación = un portafolio con 3 estrategias (sus PnL diarios ya combinados).
    for _ in range(int(repetitions)):
        capital=initial
        state='INCOMPLETO'
        path=[initial]
        for d in range(n_days):
            # Indices consecutivos en bloques de tres para preservar algo de dependencia.
            if d%3==0:
                start=int(rng.integers(0,len(pairs)))
            pnl,adverse=pairs[(start+d%3)%len(pairs)]
            if capital+adverse <= capital*(1-float(cfg['daily_loss_pct'])/100) or capital+adverse <= floor:
                state='BRECHA';path.append(float(capital+adverse));break
            capital += pnl
            path.append(float(capital))
            if capital <= floor:
                state='BRECHA';break
            if capital >= goal:
                state='OBJETIVO'; days_to_pass.append(d+1);break
        attempts += 1
        if state=='OBJETIVO': pass_count+=1
        if state=='BRECHA': breach_count+=1
        final.append(capital)
        if len(samples)<40:
            samples.append({'capital':[round(v,2) for v in path], 'result':state})
        # Segundo escenario REINICIA la cuenta; estimación de alcanzar 3% en Master
        # NO simula payouts, noticias, consistencia, retiros ni todo el reglamento.
        if state=='OBJETIVO':
            master_experiments+=1
            mcap=initial; mstate='INCOMPLETO'
            mstart=int(rng.integers(0,len(pairs)))
            for md in range(n_days):
                if md%3==0:
                    mstart=int(rng.integers(0,len(pairs)))
                mpnl,madverse=pairs[(mstart+md%3)%len(pairs)]
                if mcap+madverse <= mcap*(1-float(cfg['daily_loss_pct'])/100) or mcap+madverse <= floor:
                    mstate='BRECHA'; break
                mcap+=mpnl
                # Flex Master: hito de 1% en profit y 10 sesiones (aprox., NO payout).
                if md+1 >= 10 and mcap >= initial*1.01:
                    mstate='UMBRAL'; break
            if mstate=='UMBRAL':
                master_passes+=1;joint_passes+=1
            if mstate=='BRECHA':
                master_breaches+=1
    p=pass_count/max(attempts,1)
    # Error Monte Carlo solo estima incertidumbre de remuestreo, NO incertidumbre del modelo.
    se=math.sqrt(max(p*(1-p),0)/attempts)
    return {'available':True,'profile':cfg.get('funding_profile','flex'),'runs':attempts,'pass_pct':round(p*100,2),
            'mc_sampling_interval_95_pct':[round(max(0,p-1.96*se)*100,2),round(min(1,p+1.96*se)*100,2)],
            'breach_pct':round(breach_count/attempts*100,2),
            'median_final_capital':round(float(np.median(final)),2),
            'median_days_to_pass':int(np.median(days_to_pass)) if days_to_pass else None,
            'horizon_days':n_days,'block_days':3,
            'sample_paths':samples,
            'final_capital_sample': [round(float(x),2) for x in final[:2000]],
            'master_proxy':{
                'evaluation_passes':master_experiments,
                'conditional_master_1pct_after_10_sessions_pct':round(100*master_passes/master_experiments,2) if master_experiments else None,
                'joint_evaluation_and_master_proxy_pct':round(100*joint_passes/attempts,2),
                'master_breach_pct_conditional':round(100*master_breaches/master_experiments,2) if master_experiments else None,
                'note':'Proxy Flex Master: tras la evaluación, reinicia capital y estima sobrevivir >=10 sesiones con +1%; NO reproduce elegibilidad quincenal, noticias, pagos, consistencia ni retiros; NO aplica a Starter Edition.'},
            'note':'Estimación exploratoria de EVALUACIÓN con OHLC, no Master ni ticks; alta incertidumbre del modelo.'}


def robustness(df, specs, cfg, active_families=None, all_families_required=False):
    """Dos escenarios explícitos: escenario base y costos duplicados."""
    base=backtest(df,specs,cfg,active_families=active_families)
    adverse_cfg={**cfg,'spread_points':float(cfg['spread_points'])*2,
                 'slippage_points':float(cfg['slippage_points'])*2}
    adverse=backtest(df,specs,adverse_cfg,active_families=active_families)
    b=base['summary']; a=adverse['summary']
    count=b['trades']
    # Ranking de eficiencia: beneficio neto con costos x2 por % de drawdown.
    # No equivale a una prueba de ventaja ni a un Sharpe. Requiere evidencia posterior.
    dd=max(0.5,abs(float(b['max_drawdown_pct'])),abs(float(a['max_drawdown_pct'])))
    score=(.4*float(b['total_pnl_usd'])+.6*float(a['total_pnl_usd']))/dd
    if count<int(cfg['min_trades_dev']):
        score -= (int(cfg['min_trades_dev'])-count)*150
    pf_min=float(cfg.get('min_profit_factor',1.20))
    dd_cap=float(cfg.get('max_drawdown_strategy_pct',5.0))
    every_family_viable=True
    for family in (active_families if active_families is not None else validate_specs(specs)):
        sb=b['by_strategy'][family];sa=a['by_strategy'][family]
        n=int(sb['trades'])
        pf=sb.get('profit_factor');pf_stress=sa.get('profit_factor')
        admissible=(n>=int(cfg.get('min_trades_per_strategy',8))
                    and sb['pnl_usd']>0 and sa['pnl_usd']>0
                    and pf is not None and float(pf)>=pf_min
                    and pf_stress is not None and float(pf_stress)>=pf_min)
        if not admissible:
            every_family_viable=False
            score-=3500+max(0,int(cfg.get('min_trades_per_strategy',8))-n)*150
    if dd>dd_cap:
        score-=500*(dd-dd_cap)
    if b['status'].startswith('BRECHA') or a['status'].startswith('BRECHA'):
        score-=10000
    return {'base':base,'adverse_summary':a,'score':round(score,2),
            'passes_screen':bool(b['total_pnl_usd']>0 and a['total_pnl_usd']>0 and
                                  every_family_viable and (not all_families_required or active_families is not None and set(active_families)==set(validate_specs(specs)))
                                  and dd<=dd_cap and count>=int(cfg['min_trades_dev'])
                                  and not b['status'].startswith('BRECHA')
                                  and not a['status'].startswith('BRECHA'))}


def backtest(df, specs, cfg, active_families=None):
    """Backtest auditado: registra comienzo y fin reales y el rango histórico.

    Archivo, checkpoint y contadores se confirman en una sola transacción.
    """
    started=time.time()
    active=tuple(FAMILIES if active_families is None else active_families)
    job=os.environ.get('QWR_ACTIVE_JOB_ID')
    try:
        if active_families is None:active=tuple(validate_specs(specs))
        # Every entry point (worker, supervisor and Vault) uses the same duration.
        if cfg.get('hold_minutes'):
            minutes=float(df.index.to_series().diff().dropna().dt.total_seconds().quantile(.10)/60)
            if not math.isfinite(minutes) or minutes<=0:
                raise ValueError('Temporalidad inválida para hold_minutes.')
            cfg={**cfg,'hold_bars':max(1,round(float(cfg['hold_minutes'])/minutes))}
        archive=None
        if job:
            from experiment_archive import prepare,lookup,commit
            archive=prepare(df,specs,cfg,active,job)
            saved=lookup(archive[0])
            if saved:return saved['result']
        result=_backtest_impl(df,specs,cfg,active_families=active_families)
        if archive:
            commit(*archive,result)
    except BaseException as exc:
        if job:
            from research_registry import record_test_backtest
            record_test_backtest(job,df,active,started,time.time(),error=str(exc))
        raise
    if job:
        from research_registry import record_test_backtest
        record_test_backtest(job,df,active,started,time.time(),summary=result['summary'])
    return result
