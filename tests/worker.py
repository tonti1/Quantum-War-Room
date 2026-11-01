"""Ejecutar como proceso independiente: python worker.py JOB_ID.
Usa exclusivamente la API Gemini; nunca levanta MT5 ni un modelo local.
"""
import argparse
import json
import os
import traceback
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from core import (BASE, REPORTS, add_trial, event, get_job, get_trials,
                  load_data, parse_yahoo_auto_source, update_job, yahoo_snapshot,
                  COMMUNITY_SOURCE, community_snapshot)
from engine import FAMILIES, BASE_SPECS, backtest, monte_carlo, robustness, validate_specs
from research_reports import hypothesis_record, strategy_markdown, export_obsidian
from academic_charts import save_figures

load_dotenv(BASE / '.env')

PROMPT = '''Actúas como equipo cuantitativo con investigador de mercados y 3 estrategas.
Objetivo: proponer PARAMETROS de 3 familias fijas de trading de Nasdaq intradía.
No prometas rentabilidad ni inventes backtests. No crees Python ni ejecutes herramientas.
Estategias: trend=cruces de EMA largo/corto; reversion=RSI largo; breakout=ruptura de máximos/mínimos.
ENTREGA SOLO UN OBJETO JSON con estas tres claves:
{
 "trend":{"fast":12,"slow":38,"sl_atr":1.7,"tp_atr":2.5},
 "reversion":{"rsi_window":14,"buy_under":30,"exit_over":55,"sl_atr":1.8,"tp_atr":2.1},
 "breakout":{"lookback":24,"sl_atr":1.5,"tp_atr":2.6}
}
Límites: trend.fast 4-30, slow 18-100 (fast<slow); reversion.rsi_window 5-35,
buy_under 15-45, exit_over 45-80 (buy_under<exit_over); breakout.lookback 8-80;
sl_atr 0.6-4, tp_atr 0.8-6. Haz cambios razonables entre iteraciones.
Los resultados previos son EXPLORATORIOS y no prueban una ventaja real.
'''


def gemini_propose(model, past, request_budget, market_context=None):
    key = os.environ.get('GEMINI_API_KEY','').strip()
    if not key or key=='PEGA_AQUI_TU_CLAVE_NUEVA':
        raise RuntimeError('Falta GEMINI_API_KEY en .env. Genera una clave NUEVA en Google AI Studio.')
    if request_budget <= 0:
        raise RuntimeError('Presupuesto máximo de peticiones a Gemini alcanzado.')
    from google import genai
    client = genai.Client(api_key=key)
    past_brief=[{'attempt':t['attempt'], 'score':t['score'],
                 'results':json.loads(t['metrics']).get('base',{})} for t in past[-4:]]
    # Solo resúmenes numéricos, no tablas grandes de precios enviados a Gemini.
    msg = (PROMPT+'\nDatos del mercado (solo segmento de DESARROLLO): '+
           json.dumps(market_context or {},ensure_ascii=False)[:2500] +
           '\nÚltimos experimentos: '+json.dumps(past_brief,ensure_ascii=False)[:7000])
    resp = client.models.generate_content(model=model, contents=msg,
          config={'response_mime_type':'application/json','temperature':0.4,'max_output_tokens':1200})
    response_text = (resp.text or '').strip()
    if not response_text:
        raise ValueError('Gemini devolvió una respuesta vacía.')
    return validate_specs(json.loads(response_text))


def interrupted(job_id):
    j=get_job(job_id)
    if j['stop_requested']:
        update_job(job_id,status='PAUSADO',stage='Pausado por el usuario')
        event(job_id,'Director','Misión pausada. Los intentos y resultados están guardados.','warning')
        return True
    return False


def progress(job_id, attempt, total, fraction, stage, agent, message):
    percent=min(99,int(((attempt-1)+fraction)/total*100))
    update_job(job_id,stage=stage,progress=percent)
    event(job_id,agent,message)


def safe_final(job_id, best, cfg, df, start_row, trials):
    if not best:
        return
    specs=json.loads(best['specs'])
    dev_metrics=json.loads(best['metrics'])
    holdout=df.iloc[start_row:].copy()
    event(job_id,'Validador robustez', 'Ejecutando holdout final UNA SOLA VEZ sobre el candidato seleccionado. No se usa para optimizar.')
    holdout_result=backtest(holdout,specs,cfg) if len(holdout)>=200 else None
    mc=monte_carlo(dev_metrics.get('daily',[]),cfg,
                   repetitions=int(cfg['mc_runs']),seed=int(cfg['seed']))
    hypotheses={family:hypothesis_record(family,specs[family],dev_metrics.get('base'),
        holdout_result['summary'] if holdout_result else None,dev_metrics.get('stress_costs_x2'),
        minimum=int(cfg.get('min_trades_per_strategy',8))) for family in FAMILIES}
    metrics={
        'version':'V2.2 research UI + academic reports', 'job_id':job_id,
        'selected_attempt':best['attempt'],
        'funding_profile':cfg.get('funding_profile','flex'),
        'specs':specs,
        'hypotheses':hypotheses,
        'development':dev_metrics.get('base'),
        'stress_costs_x2':dev_metrics.get('stress_costs_x2'),
        'selected_development_score':best['score'],
        'holdout':holdout_result['summary'] if holdout_result else None,
        'monte_carlo':mc,
        'trials_count':len(trials),
        'validated_candidate':False, # Requiere datos largos + validaciones walk-forward y fuente CFD
        'meets_preliminary_filters': all(v['preliminary_filter_passed'] for v in hypotheses.values()),
        'data':{'source':Path(get_job(job_id)['data_path']).name,
                'rows':len(df),'development_rows':start_row,'holdout_rows':len(holdout),
                'start_utc':str(df.index.min()),'end_utc':str(df.index.max())},
        'limitations':[
            'No se utiliza MetaTrader 5 ni se ejecutan operaciones.',
            'Precio de NQ=F no equivale a CFD NDX100 de FundingPips.',
            'El backtester usa velas OHLC, no ticks; deslizamientos/spreads y fills son supuestos.',
            'Reglas de noticias, inactividad, payouts, trade ideas y otras reglas de Zero/Master NO implementadas completamente.',
            'El trailing de Zero se aproxima con equity al cierre de vela; intrabar no es reproducible con precisión.',
            'El holdout se consulta una vez por misión, pero repetir misiones con el mismo archivo lo contamina.',
            'Monte Carlo remuestrea días del histórico: intervalos no capturan incertidumbre del modelo.',
            'Para validar lotaje y dólares por punto, verificar especificaciones del broker.',
            'El rendimiento histórico no garantiza aprobar una evaluación ni obtener resultados futuros.'
        ]
    }
    path=REPORTS / f'{job_id}_resultado.json'
    path.write_text(json.dumps(metrics,indent=2,ensure_ascii=False),encoding='utf-8')
    profile='FundingPips Zero — Master directo (proxy)' if cfg.get('funding_profile','flex')=='zero' else 'FundingPips 1 Step Flex — evaluación (proxy)'
    mlabel='supervivencia aproximada' if cfg.get('funding_profile','flex')=='zero' else 'pase de evaluación aproximado'
    mvalue=mc.get('survival_pct') if cfg.get('funding_profile','flex')=='zero' else mc.get('pass_pct')
    dev=metrics['development'] or {}
    hold=metrics['holdout'] or {}
    status='TRES HIPÓTESIS SUPERAN EL FILTRO PRELIMINAR (NO VALIDADAS)' if metrics['meets_preliminary_filters'] else 'SIN TRES ESTRATEGIAS VALIDADAS'
    source_name=metrics['data'].get('source','No identificada')
    report=f'''---
title: "Quantum War Room — Informe de investigación {job_id}"
date: {datetime.now(timezone.utc).date().isoformat()}
tags: [quantum-war-room, investigacion-cuantitativa, working-paper, no-validado]
mission_id: "{job_id}"
profile: "{cfg.get('funding_profile','flex')}"
peer_reviewed: false
---

# Tres hipótesis intradiarias sobre Nasdaq-100: evaluación cuantitativa exploratoria

**Quantum War Room · Informe técnico interno / estilo working paper**  
**Generado en UTC:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}  
**Identificador reproducible:** `{job_id}`  
**Estado del trabajo:** **{status}**  
**No publicado ni revisado por SSRN.**

> [!abstract] Resumen
> Se evaluaron tres familias de reglas sistemáticas —tendencia, reversión y rupturas— dentro de una única cuenta simulada con restricciones de riesgo compartido. Gemini propuso parámetros, un motor determinista realizó backtests y se seleccionó el mejor intento usando exclusivamente desarrollo. La prueba de holdout se reservó al cierre de la misión y Monte Carlo remuestreó resultados diarios. El resultado es **{status}**. No es una estimación validada de rentabilidad futura ni asegura retiro en una cuenta de fondeo.

**Palabras clave:** Nasdaq-100 · gestión de riesgo compartido · trading algorítmico · Monte Carlo · bootstrap · cuentas de fondeo.

## 1. Objetivo y preguntas

¿Se pueden encontrar tres familias con rendimiento neto positivo fuera de muestra y compatibilidad mutua en una sola cuenta de $100,000? ¿Qué tan sensible es la combinación a costos y a secuencias desfavorables de pérdidas?

## 2. Diseño del experimento

| Parámetro | Registro |
|:--|:--|
| Perfil simulado | {profile} |
| Fuente histórica | {source_name} |
| Periodo UTC | {metrics['data']['start_utc']} — {metrics['data']['end_utc']} |
| Número de velas | {len(df):,} |
| Datos de desarrollo | {start_row:,} velas |
| Datos reservados | {len(holdout):,} velas |
| Capital supuesto | ${cfg['initial_balance']:,.0f} |
| Spread supuesto | {cfg['spread_points']} puntos |
| Slippage por lado supuesto | {cfg['slippage_points']} puntos |
| Número de intentos | {len(trials)} |
| Mejor intento (según desarrollo) | #{best['attempt']} |

**Método:** señales calculadas con barras cerradas, ejecución posterior simulada, stops/objetivos ATR, controles compartidos y prueba de estrés duplicando costos. El histórico NQ no es el CFD NDX100. Los parámetros de ejecución no están certificados por el broker.

## 3. Resultados principales

| Indicador | Desarrollo (cartera) | Holdout (cartera) |
|:--|--:|--:|
| Beneficio neto | ${dev.get('total_pnl_usd',0):,.2f} | ${hold.get('total_pnl_usd',0):,.2f} |
| Operaciones | {dev.get('trades','N/D')} | {hold.get('trades','N/D')} |
| Aciertos (%) | {dev.get('win_rate_pct','N/D')} | {hold.get('win_rate_pct','N/D')} |
| Drawdown máximo (%) | {dev.get('max_drawdown_pct','N/D')} | {hold.get('max_drawdown_pct','N/D')} |

**Monte Carlo:** {mlabel} = {mvalue if mvalue is not None else 'N/D'}% en condiciones hipotéticas, no extrapolables directamente a operaciones reales. Se realizaron {mc.get('runs','N/D')} simulaciones del PnL diario.

## 4. Informes individuales

- [[{job_id}_hipotesis_trend|Hipótesis A — Seguimiento de tendencia]]: {hypotheses['trend']['verdict']}.
- [[{job_id}_hipotesis_reversion|Hipótesis B — Reversión a la media]]: {hypotheses['reversion']['verdict']}.
- [[{job_id}_hipotesis_breakout|Hipótesis C — Ruptura de rango]]: {hypotheses['breakout']['verdict']}.

## 5. Evaluación de robustez

Se investigó un escenario de costos duplicados y se separó el segmento final fuera de muestra. **No hay validación walk-forward suficiente** ni un segundo histórico externo independiente. El filtro del mejor intento refleja selección por desarrollo, no validación científica.

## 6. Limitaciones y amenazas a validez

'''+''.join(f'- {x}\n' for x in metrics['limitations'])+f'''

Además, el bootstrap no incluye variabilidad estructural completa del mercado; la cifra Monte Carlo no es una garantía de supervivencia. Los días simulados no replican necesariamente la secuencia de calendario de FundingPips. Los límites Zero de riesgo flotante y operaciones relacionadas requieren datos intrabar y eventos individuales para su reproducción exacta.

## 7. Veredicto y próximos experimentos

**{status}.** No se recomienda adquirir una cuenta pagada por estos resultados únicamente. Repetir la investigación con una nueva muestra, instrumentación CFD exacta y escenarios walk-forward fijados previamente; registrar resultados de todos los experimentos para controlar sesgo de búsqueda.

## 8. Apéndice reproducible

- `[[{job_id}_resultado|Resultados JSON]]` contiene métricas estructuradas.
- `state.db` contiene historial de misiones y parámetros (no se exporta a la bóveda por seguridad).
- El código de las familias está en `engine.py`; Gemini propuso parámetros, **no** programas ejecutables autónomos.

## Fuente de condiciones de fondeo

FundingPips, documentación oficial Zero: https://help.fundingpips.com/hc/en-us/articles/34502157694865-FundingPips-Zero

---
*Informe de investigación interna en Markdown para Obsidian. No existe afiliación con SSRN ni revisión académica.*
'''
    figures=save_figures(REPORTS,job_id,dev_metrics.get('equity_curve',[]),mc)
    if figures:
        embedded='\n'.join(f'![[{p.name}]]' for p in figures)
        report=report.replace('## 4. Informes individuales',
             '### Figuras reproducibles (simulaciones)\n\n'+embedded+'\n\n## 4. Informes individuales')
    main_report=REPORTS / f'{job_id}_reporte.md'
    main_report.write_text(report,encoding='utf-8')
    report_files=[path,main_report]+figures
    for family,record in hypotheses.items():
        file=REPORTS / f'{job_id}_hipotesis_{family}.md'
        file.write_text(strategy_markdown(job_id,family,record,cfg=cfg,data_info=metrics['data'],attempt=best['attempt']),encoding='utf-8')
        report_files.append(file)
    try:
        vault=export_obsidian(report_files,job_id)
        if vault:
            event(job_id,'Relator',f'Obsidian: reportes copiados a {vault}')
    except Exception as exc:
        event(job_id,'Relator',f'No se pudo copiar a Obsidian: {exc}','warning')
    event(job_id,'Relator',f'Informe general y 3 hipótesis guardados en reports/ para {job_id}.')


def run(job_id):
    j=get_job(job_id)
    if not j:
        raise ValueError('ID de misión inexistente.')
    cfg=json.loads(j['config'])
    model=j['model']
    update_job(job_id,status='EJECUTANDO',stage='Validando datos',pid=os.getpid(),stop_requested=0)
    source=j['data_path']
    auto = parse_yahoo_auto_source(source)
    if source==COMMUNITY_SOURCE:
        update_job(job_id,stage='Descargando histórico comunitario')
        event(job_id,'Curador de datos','Descarga voluntaria NQ 1min comunidad y agregación a 15min; fuente experimental no auditada.')
        downloaded_path, df = community_snapshot()
        update_job(job_id,data_path=str(downloaded_path),stage='Validando datos')
        event(job_id,'Curador de datos',f'{len(df):,} velas 15min en {downloaded_path.name}; revisar rollovers y proveedor.')
    elif auto:
        ticker, interval, period = auto
        update_job(job_id,stage='Descargando Yahoo')
        event(job_id,'Curador de datos',f'Descarga automática de Yahoo: {ticker}, {interval}, últimos {period}.')
        downloaded_path, df = yahoo_snapshot(ticker=ticker,interval=interval,period=period)
        # Guardar la ruta inmediatamente. Si se reanuda, NO es necesario descargar de nuevo.
        update_job(job_id,data_path=str(downloaded_path),stage='Validando datos')
        event(job_id,'Curador de datos',f'Yahoo completado: {len(df):,} velas guardadas en {downloaded_path.name}. Fuente exploratoria.')
    else:
        event(job_id,'Curador de datos','Abriendo archivo CSV y verificando integridad temporal.')
        df=load_data(j['data_path'])
    median_minutes=float(df.index.to_series().diff().dropna().dt.total_seconds().median()/60)
    if median_minutes>30:
        raise ValueError(f'Datos con mediana de {median_minutes:.1f} minutos: se requieren velas <=30m.')
    pivot=int(len(df)*0.8)
    dev=df.iloc[:pivot]
    if len(dev)<250 or len(df)-pivot<200:
        raise ValueError('Insuficientes velas para desarrollo y holdout (mínimo ~1000 velas).')
    event(job_id,'Curador de datos',f'{len(df)} velas, {median_minutes:g}min mediana. Desarrollo {len(dev)} / Holdout sellado {len(df)-pivot}.')
    # Contexto numérico resumido del desarrollo; no enviamos precios completos ni el holdout.
    returns=dev['Close'].pct_change().dropna()
    range_pct=((dev['High']-dev['Low'])/dev['Close']).dropna()
    market_context={
        'source':Path(get_job(job_id)['data_path']).name,
        'funding_profile':cfg.get('funding_profile','flex'),
        'funding_objective':'Supervivencia y criterios parciales de Zero, sin evaluación' if cfg.get('funding_profile','flex')=='zero' else 'Evaluación de 1 Step Flex',
        'bars_development':len(dev),
        'start_utc':str(dev.index.min()),
        'end_utc':str(dev.index.max()),
        'bar_median_minutes':round(median_minutes,2),
        'median_range_pct':round(float(range_pct.median()*100),4),
        'return_std_pct':round(float(returns.std()*100),4),
        'positive_bars_pct':round(float((returns>0).mean()*100),2),
        'net_change_pct':round(float((dev['Close'].iloc[-1]/dev['Close'].iloc[0]-1)*100),2),
    }
    event(job_id,'Investigador', 'Contexto agregado del mercado disponible para los tres estrategas; holdout no compartido.')
    attempts=int(j['max_attempts'])
    existing=get_trials(job_id)
    used_requests=int(j['requests'])
    for attempt in range(len(existing)+1,attempts+1):
        if interrupted(job_id):
            return
        progress(job_id,attempt,attempts,.06,'Hipótesis Gemini','Investigador',
                 f'Intento {attempt}/{attempts}: equipo Gemini investiga un conjunto de 3 estrategias.')
        if used_requests>=int(cfg['max_requests']):
            update_job(job_id,status='PAUSADO',stage='Cuota configurada de solicitudes alcanzada')
            event(job_id,'Director','Límite local de solicitudes alcanzado; cambia el presupuesto y reanuda en otra misión.','warning')
            return
        # Contabilizar ANTES de llamar: incluso un 429 consume el presupuesto local por seguridad.
        used_requests+=1
        update_job(job_id,requests=used_requests)
        try:
            specs=gemini_propose(model,existing,int(cfg['max_requests'])-used_requests+1,market_context)
        except Exception as exc:
            msg=str(exc)
            quota=any(x in msg.lower() for x in ('429','resource_exhausted','quota','rate limit'))
            update_job(job_id,status='PAUSADO' if quota else 'ERROR',
                       stage='Gemini: cuota/espera' if quota else 'Gemini: error',error=msg[:1200])
            event(job_id,'Director',f'Gemini detenido: {msg[:900]}','warning')
            return
        for name in ('Estratega Tendencial','Estratega Reversión','Estratega Rupturas'):
            event(job_id,name,f'Parámetros del intento {attempt} compartidos en la memoria de misión.')
        progress(job_id,attempt,attempts,.30,'Auditoría y backtest','Auditor lógico',
                 'Parámetros dentro de rangos; motor de estrategias de plantilla (sin ejecutar código generado).')
        result=robustness(dev,specs,cfg)
        if interrupted(job_id):return
        progress(job_id,attempt,attempts,.70,'Validación de cartera','Backtester',
                 f"3 estrategias, {result['base']['summary']['trades']} operaciones combinadas, resultado desarrollo ${result['base']['summary']['total_pnl_usd']:,.0f}.")
        event(job_id,'Gestor de cartera','Se han compartido riesgo máximo simultáneo y capital para las tres estrategias.')
        event(job_id,'Validador robustez',
              f"Escenario con costos x2: resultado ${result['adverse_summary']['total_pnl_usd']:,.0f}.")
        dev_mc=monte_carlo(result['base']['daily'],cfg,
                            repetitions=int(cfg['mc_runs']),seed=int(cfg['seed'])+attempt)
        event(job_id,'Monte Carlo',f"Estimación exploratoria: {dev_mc.get('survival_pct','N/D')}% supervivencia proxy Zero; no es garantía." if cfg.get('funding_profile','flex')=='zero' else f"Estimación exploratoria: {dev_mc.get('pass_pct','N/D')}% pase Flex; no es garantía.")
        event(job_id,'Auditor FundingPips','Simulación aproximada: riesgo diario/trailing para Zero; sin noticias ni reglas completas de retiro.' if cfg.get('funding_profile','flex')=='zero' else 'Simulación preliminar Flex: pérdida diaria y total en velas OHLC; Master incompleto.')
        result_metrics={
            'base':result['base']['summary'],
            'stress_costs_x2':result['adverse_summary'],
            'passes_screen':result['passes_screen'],
            'daily':result['base']['daily'],
            'mc':dev_mc,
            'equity_curve':result['base']['curve'],
        }
        add_trial(job_id,attempt,specs,result_metrics,result['score'])
        existing=get_trials(job_id)
        update_job(job_id,attempts=attempt)
        progress(job_id,attempt,attempts,.95,'Guardando aprendizaje','Director',
                 f"Intento {attempt} guardado. {'Supera filtro exploratorio' if result['passes_screen'] else 'No supera filtro exploratorio'}. Score {result['score']:.0f}.")
        if result['passes_screen']:
            event(job_id,'Director','Se encontró candidato exploratorio; no se afirma rentabilidad; se finaliza y abre holdout.')
            break
    if interrupted(job_id):return
    trials=get_trials(job_id)
    best=max(trials,key=lambda t:t['score']) if trials else None
    progress(job_id,min(len(trials),attempts),attempts,.99,'Informe final','Relator',
             'Seleccionando mejor intento SOLO con datos de desarrollo y abriendo holdout.')
    safe_final(job_id,best,cfg,df,pivot,trials)
    update_job(job_id,status='COMPLETADO',stage='Informe disponible',progress=100)
    event(job_id,'Director','Misión finalizada. Revisa validación y evidencia; no se ha demostrado una ventaja comercializable.')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('job_id')
    args=parser.parse_args()
    try:
        run(args.job_id)
    except Exception as exc:
        update_job(args.job_id,status='ERROR',stage='Error del trabajador',error=str(exc)[:1200])
        event(args.job_id,'Director',f'ERROR: {exc}\n{traceback.format_exc()[-1500:]}','error')
        raise
