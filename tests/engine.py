"""Backtester conservador de barras para 3 estrategias compartiendo UNA cuenta.
NO reproduce ticks intrabar ni todas las reglas de FundingPips. Solo investigación.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np
import pandas as pd

FAMILIES = ('trend', 'reversion', 'breakout')

# Esquemas acotados: Gemini no puede ejecutar código arbitrario.
BASE_SPECS = {
    'trend': {'fast': 12, 'slow': 38, 'sl_atr': 1.7, 'tp_atr': 2.5},
    'reversion': {'rsi_window': 14, 'buy_under': 30, 'exit_over': 55, 'sl_atr': 1.8, 'tp_atr': 2.1},
    'breakout': {'lookback': 24, 'sl_atr': 1.5, 'tp_atr': 2.6},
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
        result[family] = clean
    if result['trend']['fast'] >= result['trend']['slow']:
        raise ValueError('EMA rápida debe ser menor que EMA lenta.')
    if result['reversion']['buy_under'] >= result['reversion']['exit_over']:
        raise ValueError('Umbrales RSI incorrectos.')
    return result


def indicators(df, specs):
    close = df['Close']
    high, low = df['High'], df['Low']
    tr = pd.concat([high-low, (high-close.shift()).abs(), (low-close.shift()).abs()], axis=1).max(axis=1)
    atr = tr.rolling(14, min_periods=14).mean().shift(1) # vela previa, sin futuro
    f, s = specs['trend']['fast'], specs['trend']['slow']
    em_f = close.ewm(span=f, adjust=False).mean()
    em_s = close.ewm(span=s, adjust=False).mean()
    trend = pd.Series(0, index=df.index, dtype=int)
    trend.loc[(em_f>em_s) & (em_f.shift(1)<=em_s.shift(1))] = 1
    trend.loc[(em_f<em_s) & (em_f.shift(1)>=em_s.shift(1))] = -1
    p = specs['reversion']
    delta = close.diff()
    up = delta.clip(lower=0).ewm(alpha=1/p['rsi_window'],adjust=False,min_periods=p['rsi_window']).mean()
    dn = (-delta.clip(upper=0)).ewm(alpha=1/p['rsi_window'],adjust=False,min_periods=p['rsi_window']).mean()
    rsi = 100 - (100/(1+up/dn.replace(0,np.nan)))
    rev = pd.Series(0,index=df.index,dtype=int)
    rev.loc[(rsi<p['buy_under']) & (rsi.shift(1)>=p['buy_under'])] = 1
    n = specs['breakout']['lookback']
    upper = high.rolling(n,min_periods=n).max().shift(1)
    lower = low.rolling(n,min_periods=n).min().shift(1)
    breakout = pd.Series(0,index=df.index,dtype=int)
    breakout.loc[close>upper] = 1
    breakout.loc[close<lower] = -1
    return {'trend':trend.to_numpy(), 'reversion':rev.to_numpy(), 'breakout':breakout.to_numpy()}, atr.to_numpy()


def backtest(df, specs, cfg):
    specs = validate_specs(specs)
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
    fee_pts = float(cfg['spread_points'])+2*float(cfg['slippage_points'])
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
    dates = []
    per_day = {}
    status = 'SIN_OBJETIVO'
    day_base = balance
    day_start_balance = balance
    previous_day = None

    def pnl(pos,px):
        return ((px-pos['entry'])*pos['direction']-fee_pts)*pos['lots']*pv

    for i in range(max(105, max(int(specs['breakout']['lookback'])+3,50)), len(df)):
        current_day = str(platform_day[i])
        if current_day != previous_day:
            previous_day = current_day
            day_base = max(balance, balance+sum(pnl(p,o[i]) for p in active.values()))
            day_start_balance = balance
            per_day[current_day] = {'start':balance,'min_equity':balance,'end':balance,
                                    'pnl_by_strategy':{k:0.0 for k in FAMILIES}}
        dayrec = per_day[current_day]
        last_bar_today = i+1 >= len(df) or platform_day[i+1] != platform_day[i]
        # Entradas se deciden con la vela ANTERIOR, ejecución al open actual.
        if i>0 and platform_day[i-1] == platform_day[i] and not last_bar_today:
            for family in FAMILIES:
                if family in active or not np.isfinite(atr[i-1]) or atr[i-1] <= 0:
                    continue
                direction = int(signals[family][i-1])
                if direction == 0:
                    continue
                stop_pts = atr[i-1]*float(specs[family]['sl_atr'])
                take_pts = atr[i-1]*float(specs[family]['tp_atr'])
                if stop_pts <= fee_pts*1.5:
                    continue
                lots = math.floor(min(risk/(stop_pts*pv), max_lots)/lot_step)*lot_step
                if lots < lot_step:
                    continue
                committed = sum(p['risk'] for p in active.values())
                this_risk = lots*stop_pts*pv
                if committed + this_risk > max_risk+1e-8:
                    continue
                entry = float(o[i])
                active[family] = {'direction':direction,'entry':entry,
                                  'stop':entry-direction*stop_pts,
                                  'take':entry+direction*take_pts,
                                  'lots':lots,'risk':this_risk,
                                  'start_i':i,'start_time':str(df.index[i])}

        # Estimación conservadora del peor equity intrabar (combinando extremos).
        worst_equity = balance+sum(pnl(pos,l[i] if pos['direction']>0 else h[i])
                                  for pos in active.values())
        dayrec['min_equity'] = min(dayrec['min_equity'], worst_equity)
        daily_floor = day_base*(1-float(cfg['daily_loss_pct'])/100)
        open_floating_losses = sum(min(0.0,pnl(pos,l[i] if pos['direction']>0 else h[i]))
                                  for pos in active.values())
        open_limit_breach = zero and open_floating_losses <= -0.01*initial
        if worst_equity <= daily_floor or worst_equity <= floor or open_limit_breach:
            status = ('BRECHA_RIESGO_ABIERTO' if open_limit_breach else
                      'BRECHA_DIARIA' if worst_equity <= daily_floor else 'BRECHA_TRAILING' if zero else 'BRECHA_TOTAL')
            curve.append(worst_equity)
            dates.append(df.index[i])
            dayrec['end'] = worst_equity
            break

        for family,pos in list(active.items()):
            direction = pos['direction']
            stop_hit = (l[i]<=pos['stop']) if direction>0 else (h[i]>=pos['stop'])
            take_hit = (h[i]>=pos['take']) if direction>0 else (l[i]<=pos['take'])
            # Stop adverso primero si stop y target están dentro de la misma vela.
            if stop_hit:
                price = min(o[i],pos['stop']) if direction>0 else max(o[i],pos['stop'])
                reason='stop'
            elif take_hit:
                price = pos['take']
                reason='target'
            elif last_bar_today or i-pos['start_i']>=int(cfg['hold_bars']):
                price = c[i]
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
        equity = balance+sum(pnl(pos,c[i]) for pos in active.values())
        dayrec['min_equity'] = min(dayrec['min_equity'], equity)
        dayrec['end'] = balance if last_bar_today else equity
        curve.append(equity)
        dates.append(df.index[i])
        if equity <= day_base*(1-float(cfg['daily_loss_pct'])/100) or equity <= floor:
            status='BRECHA_DIARIA' if equity <= day_base*(1-float(cfg['daily_loss_pct'])/100) else 'BRECHA_TRAILING' if zero else 'BRECHA_TOTAL'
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
    pnls = [t['pnl'] for t in trades]
    summary = {
        'status':status, 'funding_profile':'zero' if zero else 'flex',
        'trailing_floor_proxy_usd':round(floor,2) if zero else None,
        'total_pnl_usd':round(float(curve_s.iloc[-1]-initial),2),
        'return_pct':round(float((curve_s.iloc[-1]/initial-1)*100),3),
        'max_drawdown_pct':round(maxdd,3), 'trades':len(trades),
        'win_rate_pct':round(100*sum(x>0 for x in pnls)/len(pnls),2) if pnls else 0.,
        'profit_factor':round(sum(x for x in pnls if x>0)/abs(sum(x for x in pnls if x<0)),3) if any(x<0 for x in pnls) else None,
        'by_strategy':{},
        'bars_tested':len(curve_s),
    }
    for family in FAMILIES:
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
        summary['daily_strategy_correlation'] = ddf[list(FAMILIES)].corr().round(3).where(lambda x: x.notna(), None).to_dict()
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
        return {'available':False,'reason':'Menos de 12 días observados.','profile':'zero'}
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
        return {'available':False,'reason':'Menos de 12 días observados.'}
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
    return {'available':True,'runs':attempts,'pass_pct':round(p*100,2),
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


def robustness(df, specs, cfg):
    """Dos escenarios explícitos: escenario base y costos duplicados."""
    base=backtest(df,specs,cfg)
    adverse_cfg={**cfg,'spread_points':float(cfg['spread_points'])*2,
                 'slippage_points':float(cfg['slippage_points'])*2}
    adverse=backtest(df,specs,adverse_cfg)
    b=base['summary']; a=adverse['summary']
    count=b['trades']
    # Score SOLO PARA ORDENAR experimentos, nunca como evidencia de rentabilidad.
    score = float(b['total_pnl_usd'])*0.65 + float(a['total_pnl_usd'])*0.35 + float(b['max_drawdown_pct'])*180
    if count<int(cfg['min_trades_dev']):
        score -= (int(cfg['min_trades_dev'])-count)*120
    for family in FAMILIES:
        family_stats=b['by_strategy'][family]
        if family_stats['trades'] < int(cfg.get('min_trades_per_strategy',8)):
            score -= (int(cfg.get('min_trades_per_strategy',8))-family_stats['trades'])*150
        if family_stats['pnl_usd'] <= 0:
            score -= 600
    if b['status'].startswith('BRECHA'):
        score-=10000
    every_family_viable=all(
        b['by_strategy'][family]['trades']>=int(cfg.get('min_trades_per_strategy',8))
        and b['by_strategy'][family]['pnl_usd']>0
        and a['by_strategy'][family]['pnl_usd']>0 for family in FAMILIES)
    return {'base':base,'adverse_summary':a,'score':round(score,2),
            'passes_screen':bool(b['total_pnl_usd']>0 and a['total_pnl_usd']>0 and
                                  every_family_viable and count>=int(cfg['min_trades_dev'])
                                  and not b['status'].startswith('BRECHA'))}
