"""Informes reproducibles estilo artículo académico para Obsidian.
NO afirma publicación, revisión por pares ni validación comercial.
"""
from __future__ import annotations
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

HYPOTHESES = {
    'trend': {
        'name': 'Seguimiento de tendencia mediante cruce de EMA',
        'idea': 'Una transición de tendencia capturada por el cruce EMA puede anticipar continuidad direccional a corto plazo. Los stops y objetivos ATR escalan con volatilidad.',
        'test': 'Beneficio neto positivo con costos realistas, suficientes operaciones y persistencia fuera de muestra, sin concentración en unos pocos eventos.',
        'invalidate': 'Resultado neto no positivo en validación, dependencia fuerte de parámetros o deterioro severo ante costos mayores.'
    },
    'reversion': {
        'name': 'Reversión a la media mediante RSI',
        'idea': 'La sobreventa detectada por RSI puede preceder un rebote de corta duración. La plantilla implementada busca entradas largas, no ambas direcciones.',
        'test': 'Ganancia neta fuera de muestra, estabilidad entre regímenes y riesgo controlado ante tendencias bajistas persistentes.',
        'invalidate': 'Pérdidas netas por rebotes fallidos, resultados dominados por muy pocas operaciones o pérdida de ventaja al duplicar costos.'
    },
    'breakout': {
        'name': 'Ruptura de rango de apertura — hipótesis inspirada en SSRN',
        'idea': 'Adaptación experimental de Opening Range Breakout (ORB) del Nasdaq: superar el rango de los primeros 15/30/60 minutos tras la apertura cash de NY. Inspiración general en la literatura ORB sobre acciones; NO replicación de resultados de acciones en futuros. El artículo crítico de Fetna (2026) no encontró ORB simple robusto a costos en futuros.',
        'test': 'Beneficio neto a través de distintos periodos, estabilidad frente a cambios moderados de lookback y resistencia a rupturas falsas.',
        'invalidate': 'Alta incidencia de rupturas falsas, beneficio concentrado en eventos aislados o sensibilidad excesiva a ejecución.',
        'source_url':'https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4729284',
        'counter_evidence_url':'https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7428398'
    },
}


def hypothesis_record(family, spec, dev, holdout, stress, minimum=8):
    theory=dict(HYPOTHESES[family])
    if family=='trend' and spec.get('signal_kind')=='intraday_momentum':
        theory.update(name='Momentum intradiario en horario cash NY',
             idea='Adaptación de una hipótesis académica: movimiento inicial de la sesión como señal de continuidad antes del cierre. No replica exactamente el retorno del paper Gao et al.')
        theory['source_url']='https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2440866'
    if family=='reversion' and spec.get('signal_kind')=='zscore':
        theory.update(name='Reversión de desviación Z respecto de media móvil',
             idea='Una desviación estadística negativa frente a media y volatilidad históricas podría preceder una reversión. Hipótesis de agentes, sin fuente específica validada.')
    if family=='breakout' and spec.get('mode')=='momentum_close':
        theory.update(name='Momentum intradiario de cierre — adaptación SSRN',
            idea='El retorno de la primera media hora de la sesión cash podría anticipar la última hora. Adapta Gao et al.; no replica todos los filtros o instrumentos.')
    if family=='breakout' and spec.get('mode')=='orb_retest':
        theory.update(name='Ruptura + retest del rango de apertura (adaptación experimental)',
             idea='Una ruptura que vuelve a probar el límite del rango y cierra del lado de la ruptura puede tener mejor continuación que una ruptura sin confirmación; requiere pruebas independientes.')
    elif family=='breakout' and spec.get('mode')=='rolling':
        theory.update(name='Ruptura de extremos móviles históricos',
             idea='Una rotura del máximo/mínimo reciente puede iniciar continuidad, pero es sensible a falsas rupturas y costos.')
    if family=='breakout' and spec.get('source_url'):
        theory['source_url']=spec['source_url']
    d=(dev or {}).get('by_strategy',{}).get(family,{})
    h=(holdout or {}).get('by_strategy',{}).get(family,{})
    s=(stress or {}).get('by_strategy',{}).get(family,{})
    viable=(d.get('trades',0)>=minimum and h.get('trades',0)>=minimum
            and d.get('pnl_usd',0)>0 and h.get('pnl_usd',0)>0
            and s.get('pnl_usd',0)>0)
    return {'name':theory['name'],'mechanism_hypothesis':theory['idea'],
            'supporting_evidence_required':theory['test'],
            'rejection_criteria':theory['invalidate'],
            'parameters':spec,'development_stats':d,'holdout_stats':h,
            'stress_stats':s, 'preliminary_filter_passed':bool(viable),
            'verdict':'PROMETEDORA, NO VALIDADA' if viable else 'HIPÓTESIS NO CONFIRMADA',
            'source_url': theory.get('source_url'),
            'counter_evidence_url': theory.get('counter_evidence_url'),
            'context':'Las estadísticas individuales son atribución del PnL del portafolio compartido; no son backtests independientes.'}


def _cell(value, usd=False):
    if value is None:return 'N/D'
    if isinstance(value,float):
        return f'${value:,.2f}' if usd else f'{value:,.2f}'
    if isinstance(value,int):
        return f'${value:,.0f}' if usd else str(value)
    return str(value)


def _metrics_table(record):
    d=record.get('development_stats') or {}
    h=record.get('holdout_stats') or {}
    s=record.get('stress_stats') or {}
    fields=[('Operaciones','trades',False),('PnL neto (USD)','pnl_usd',True),
            ('Porcentaje de aciertos','win_rate_pct',False),('Profit factor','profit_factor',False),
            ('Esperanza por operación (USD)','expectancy_usd',True),
            ('Máxima racha de pérdidas','max_consecutive_losses',False)]
    result=['| Indicador | Desarrollo | Costos ×2 | Holdout |',
            '|:--|--:|--:|--:|']
    for label,key,usd in fields:
        result.append(f'| {label} | {_cell(d.get(key),usd)} | {_cell(s.get(key),usd)} | {_cell(h.get(key),usd)} |')
    return '\n'.join(result)


def strategy_markdown(job_id, family, record, *, cfg=None, data_info=None, attempt=None):
    """Nota Markdown legible en Obsidian, inspirada en el formato de paper técnico."""
    cfg=cfg or {}
    data_info=data_info or {}
    utc=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    status=record['verdict']
    dev=record.get('development_stats') or {}
    hold=record.get('holdout_stats') or {}
    verified=bool(record.get('preliminary_filter_passed'))
    conclusion=('Las pruebas preliminares respaldan continuar investigando, pero no demuestran que exista una ventaja estable.'
                if verified else 'La evidencia disponible no respalda esta hipótesis como candidata para una cuenta de fondeo.')
    content=f'''---
title: "{record['name']} — estudio cuantitativo"
aliases:
  - "QWR {family.upper()} {job_id}"
date: {datetime.now(timezone.utc).date().isoformat()}
tags:
  - quantum-war-room
  - investigacion-cuantitativa
  - backtest
  - paper-borrador
status: "{status}"
mission_id: "{job_id}"
strategy_family: "{family}"
peer_reviewed: false
---

# {record['name']}

**Quantum War Room — Serie de investigación cuantitativa**  
**Informe técnico de investigación — No publicado en SSRN ni revisado por pares**  
**Fecha:** {utc}  
**Misión:** `{job_id}` · **Experimento seleccionado:** {attempt if attempt is not None else 'N/D'}  
**Estado de evidencia:** **{status}**

> [!abstract] Resumen
> Se examina una hipótesis de trading intradiario relacionada con {record['name'].lower()}. Se utiliza un backtest OHLC de tres estrategias ejecutadas dentro de una cartera común, con costos de ejecución supuestos y una prueba final separada. El análisis distingue el resultado de desarrollo, la sensibilidad a costos y el desempeño fuera de muestra. El veredicto es **{status}**. La evidencia no implica rentabilidad futura, no identifica un producto validado ni confirma elegibilidad bajo todas las reglas de FundingPips (perfil configurado).

**Palabras clave:** trading algorítmico; Nasdaq-100; backtesting; estabilidad fuera de muestra; Monte Carlo; prop trading.  
**Clasificación:** borrador de investigación interna, no publicación académica.

## 1. Planteamiento e hipótesis

**Pregunta de investigación.** ¿Las reglas definidas por esta hipótesis presentan una ventaja neta repetible frente a los costos de negociación en el histórico observado?

**Hipótesis económica (plantilla):** {record['mechanism_hypothesis']}

**Hipótesis formulada por Gemini (si está disponible):** {record.get('agent_hypothesis','No hubo justificación individual estructurada de Gemini')}

**Falsación propuesta por Gemini:** {record.get('agent_rejection','No especificada')}

**Origen académico:** {record.get('source_url') or 'Hipótesis formulada por agentes; sin paper específico'}

**Evidencia contraria o controles:** {record.get('counter_evidence_url') or 'Pendiente de búsqueda estructurada'}

**Predicción comprobable:** {record['supporting_evidence_required']}

**Criterio explícito de falsación:** {record['rejection_criteria']}

## 2. Datos y alcance experimental

| Característica | Valor registrado |
|:--|:--|
| Instrumento / fuente | {data_info.get('source','No especificada')} |
| Inicio histórico (UTC) | {data_info.get('start_utc','N/D')} |
| Fin histórico (UTC) | {data_info.get('end_utc','N/D')} |
| Velas totales | {data_info.get('rows','N/D')} |
| Velas en desarrollo | {data_info.get('development_rows','N/D')} |
| Velas fuera de muestra | {data_info.get('holdout_rows','N/D')} |
| Capital simulado | {_cell(cfg.get('initial_balance'),True)} |
| Riesgo previsto por operación | {_cell(cfg.get('risk_per_trade_usd'),True)} |
| Riesgo compartido máximo previsto | {_cell(cfg.get('max_open_risk_usd'),True)} |
| Spread supuesto (puntos) | {_cell(cfg.get('spread_points'))} |
| Slippage por lado (puntos) | {_cell(cfg.get('slippage_points'))} |
| Modelo de fondeo configurado | {cfg.get('funding_profile','flex')} |

**Precaución de fuente:** NQ de futuros no equivale a `NDX100` CFD. Si el dataset es comunitario, su procedencia, continuidad de contratos y horarios necesitan auditoría independiente.

## 3. Especificación y metodología

La estrategia utiliza una plantilla determinista. Gemini ajustó parámetros, pero no generó ni ejecutó código arbitrario. Las señales se calculan con información de barras cerradas; se simulan entradas posteriores, stops, objetivos basados en ATR y costos de spread/slippage. Cuando stop y objetivo coinciden en una vela, se prioriza una salida adversa.

**Parámetros exactos del experimento:**

| Parámetro | Valor |
|:--|--:|
'''+''.join(f'| `{k}` | {_cell(v)} |\n' for k,v in record['parameters'].items())+f'''

Se seleccionó la variante usando datos de desarrollo; el holdout se utilizó una vez al cerrar esta misión. **Si el mismo dataset se reusa en misiones posteriores, deja de ser un holdout realmente independiente.**

## 4. Resultados cuantitativos

{_metrics_table(record)}

**Interpretación:** el PnL atribuido a esta estrategia se generó en una cartera de tres estrategias con límites compartidos. No permite inferir automáticamente cómo funcionaría la estrategia en aislamiento ni con ejecución real.

## 5. Robustez y validez

- **Costos duplicados:** el escenario adverso permite comprobar sensibilidad de los resultados.
- **Holdout separado:** resultado de un segmento de datos no expuesto a la optimización dentro de esta misión.
- **Monte Carlo:** la simulación de la cartera está en el informe general; no demuestra la rentabilidad individual de esta hipótesis.
- **Pruebas aún pendientes:** walk-forward por regímenes, ajustes de datos CFD, especificaciones de contrato, control de múltiples pruebas, riesgo de noticias y comprobación en paper trading.

## 6. Discusión y límites

Los resultados históricos no equivalen a evidencia causal ni a rendimientos futuros. Los datos OHLC no reconstruyen con precisión máximos intrabar, colas de órdenes, spreads variables ni todos los eventos de noticias. Tampoco se implementa completamente el reglamento del perfil configurado ni la elegibilidad de retiro. El número de intentos de búsqueda puede generar selección por azar.

## 7. Conclusión

**Veredicto: {status}.** {conclusion}

No se justifica una cuenta de fondeo pagada únicamente con esta evidencia. Las siguientes pruebas deberán fijar criterios antes de consultar datos nuevos y documentar resultados negativos.

## 8. Reproducibilidad

- Identificador de misión: `{job_id}`
- Familia: `{family}`
- Motor: backtester determinista OHLC de Quantum War Room
- Configuración del experimento: registrada en SQLite y en el JSON de resultados
- Consulta asociada: [[{job_id}_reporte|Informe general]]

### Anexo A. Especificación de máquina

```json
{json.dumps(record['parameters'],indent=2,ensure_ascii=False)}
```

### Anexo B. Resultados por conjunto

```json
{json.dumps({'development':dev,'holdout':hold,'stress_costs_x2':record.get('stress_stats') or {}},indent=2,ensure_ascii=False)}
```

## Referencias documentales

1. Quantum War Room. Registro interno de la misión `{job_id}`, especificaciones y JSON de resultados.
2. FundingPips, *FundingPips Zero*, documentación oficial (revisar versión antes de operar): https://help.fundingpips.com/hc/en-us/articles/34502157694865-FundingPips-Zero

---
*Borrador de investigación interna. La estructura recuerda a un working paper; no existe asociación, publicación ni revisión de SSRN.*
'''
    return content


def export_obsidian(report_files, job_id):
    """Copia reportes a Obsidian si OBSIDIAN_VAULT_PATH está configurado."""
    raw=os.environ.get('OBSIDIAN_VAULT_PATH','').strip().strip('"')
    if not raw:return None
    target=Path(raw).expanduser()/'Quantum War Room'/job_id
    target.mkdir(parents=True,exist_ok=True)
    for source in report_files:
        shutil.copy2(source,target/Path(source).name)
    return str(target)
