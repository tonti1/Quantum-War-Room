"""Catálogo cerrado de hipótesis auditadas, reutilizable por Gemini y Strategy Vault.
Las fuentes SSRN son INSUMOS teóricos, no se declara reproducción literal.
"""
from __future__ import annotations
import json

HYPOTHESES={
 'trend':{
  'ema_cross':('Cruce de tendencia','La persistencia del retorno puede continuar tras cambio de tendencia.','Costos o reversión rápida anulan el beneficio.'),
  'intraday_momentum':('Momentum de sesión','Dirección de apertura asociada al cierre de sesión.','No existe dependencia direccional positiva fuera de muestra.'),
  'ema_pullback':('Retroceso en tendencia EMA','Retroceso hacia promedio rápido en tendencia dominante.','Entradas de retroceso no mejoran expectativas netas.'),
  'volatility_expansion':('Expansión y continuidad','Ruptura de máximo/mínimo previo acompañada por volatilidad creciente.','El breakout se revierte y los costos dominan.'),
 },
 'reversion':{
  'rsi':('Sobreventa RSI','Extremos del oscilador pueden tener reversión de corto plazo.','Extremos persisten y stops dominan.'),
  'zscore':('Desviación estadística','Extremos respecto de media local revierten.','Desviaciones reflejan un nuevo régimen persistente.'),
  'bollinger':('Bandas de Bollinger','Extremos frente a media y desviación regresan hacia el centro.','Los movimientos de tendencia superan la regresión.'),
  'session_mean':('Regreso a media intrasesión','Alejamiento de la media causal de la sesión presenta normalización.','La deriva intradía no regresa antes del cierre.'),
 },
 'breakout':{
  'orb':('Ruptura de rango de apertura','Tras establecer rango temprano puede persistir dirección.','Falsas rupturas y spreads suprimen la ventaja.'),
  'orb_retest':('Retest de rango de apertura','Confirmación de frontera tras ruptura puede reducir falsas entradas.','Los retests no preservan momentum.'),
  'rolling':('Canal Donchian','Ruptura de extremos de N velas puede captar continuidad.','Reversión y comisiones superan los ganadores.'),
  'momentum_close':('Momentum de cierre','Información de apertura persiste hacia el cierre.','Relación apertura-cierre no supera costos.'),
  'volatility_breakout':('Ruptura con compresión-expansión','Una ruptura tras baja volatilidad puede iniciar rango mayor.','La expansión no tiene persistencia direccional.'),
 }
}


def kind_of(family,spec):
    return spec.get('mode','rolling') if family=='breakout' else spec.get('signal_kind', 'rsi' if family=='reversion' else 'ema_cross')


def explain(family,spec,notes=None):
    kind=kind_of(family,spec)
    title,mechanism,rejection=HYPOTHESES[family].get(kind,('No catalogada','No validada','Falta criterio'))
    notes=notes if isinstance(notes,dict) else {}
    return {'family':family,'hypothesis_id':f'{family}.{kind}','title':title,
            'mechanism':str(notes.get('mechanism') or mechanism)[:500],
            'falsification':str(notes.get('rejection') or rejection)[:500],
            'implementation':'Componente Python auditado, señalado al cierre y ejecutado al inicio de la siguiente vela.',
            'status':'HIPOTESIS; ninguna ventaja presupuesta'}


def safe_memory_summary(trials,limit=6):
    # Solo evidencia de TRAIN, estrictamente sin campos holdout ni walk-forward.
    rows=[]
    for t in list(trials)[-limit:]:
        try:
            m=json.loads(t['metrics'])
            sp=json.loads(t['specs'])
        except (ValueError,TypeError,KeyError):continue
        screen=m.get('independent_screen') or {}
        for family,record in (screen.get('families') or {}).items():
            rows.append({'attempt':t['attempt'],'hypothesis_id':explain(family,sp.get(family,{}))['hypothesis_id'],
                         'training_reasons':record.get('reasons',[])[:7],
                         'training_pf':(record.get('base') or {}).get('profit_factor'),
                         'training_pnl':(record.get('base') or {}).get('total_pnl_usd')})
    return rows[-limit*3:]
