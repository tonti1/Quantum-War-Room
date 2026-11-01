"""Dashboard Streamlit para Quantum War Room (sin MT5, sin modelos locales)."""
from __future__ import annotations
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import (BASE, REPORTS, ROLES, DEFAULTS, get_events, get_job,
                  get_jobs, get_trials, get_stage_history, initialize, new_job, update_job,
                  save_uploaded_csv, save_uploaded_many, yahoo_auto_source, COMMUNITY_SOURCE)

initialize()
st.set_page_config(page_title='Quantum War Room | Research Lab',layout='wide',page_icon='◈')
st.markdown('''<style>
.stApp { background: radial-gradient(ellipse at 10% 0%, #281846 0%, #100b20 53%, #0c0818 100%);color:#f4efff;}
[data-testid="stSidebar"] {background:#161028;border-right:1px solid #392b54;}
[data-testid="stHeader"] {background:rgba(16,11,32,.4);}
div[data-testid="stMetric"] {background: #201534; border:1px solid #47345f; border-radius:12px;padding:16px;}
[data-testid="stMetricLabel"] {color:#a9a0c8;}
[data-testid="stMetricValue"] {color:#f6f2ff;}
.stButton button[kind="primary"] {background:linear-gradient(90deg,#f22b92,#8c52df);border:0;color:#fff;}
div[data-testid="stVerticalBlockBorderWrapper"] {border-color:#423257 !important;border-radius:12px;}
.stTabs [data-baseweb="tab"] {color:#bdb4d8;}
.small-muted {color:#a79bc7;font-size:12px;}
.title-label{letter-spacing:2.5px;color:#ff4aaf;font-weight:700;font-size:11px;}
.hero-title{font-weight:800;font-size:30px;letter-spacing:-.8px;color:#f5eeff;margin:5px 0 0;}
.hero-sub{color:#a99cbf;margin:0 0 18px;}
</style>''',unsafe_allow_html=True)


def launch(job_id):
    logdir=BASE/'logs'
    logdir.mkdir(exist_ok=True)
    f=open(logdir/f'{job_id}.log','ab',buffering=0)
    try:
        flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
        p=subprocess.Popen([sys.executable,str(BASE/'worker.py'),job_id],
                           cwd=str(BASE),stdout=f,stderr=subprocess.STDOUT,
                           creationflags=flags)
    finally:
        f.close()
    update_job(job_id,pid=p.pid,status='EN_COLA',stop_requested=0,error='')


def fmt_duration(seconds):
    s=max(0,int(seconds))
    return f'{s//3600:02d}:{(s%3600)//60:02d}:{s%60:02d}'


def read_report(job_id):
    path=REPORTS/f'{job_id}_resultado.json'
    try:
        return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else None
    except (OSError,ValueError):
        return None

with st.sidebar:
    st.markdown('### ◈ QUANTUM CONTROL')
    st.caption('Laboratorio local / IA exclusivamente por API')
    model=st.selectbox('Modelo Gemini', ['gemini-3.5-flash-lite','gemini-3.8-flash','gemini-3.6-flash'],index=0,
                       help='La disponibilidad real depende del proyecto y de la cuota gratuita.')
    st.markdown('#### Datos históricos')
    data_mode=st.radio('Origen', ['Yahoo NQ=F — automático','Histórico NQ comunitario 2024–2026','Subir CSV OHLC'],
                       label_visibility='collapsed', index=0)
    selected_data_path = None
    if data_mode=='Subir CSV OHLC':
        st.caption('CSV: datetime,Open,High,Low,Close (fechas UTC, 5–30 min).')
        files=st.file_uploader('Selecciona uno o varios CSV',type=['csv'],accept_multiple_files=True)
        if files:
            try:
                if len(files)==1:
                    path,preview=save_uploaded_csv(files[0].getvalue())
                else:
                    path,preview=save_uploaded_many([(f.name,f.getvalue()) for f in files])
                selected_data_path=str(path)
                st.success(f'CSV listo: {len(preview):,} velas')
            except Exception as exc:
                st.error(str(exc))
    elif data_mode=='Histórico NQ comunitario 2024–2026':
        selected_data_path=COMMUNITY_SOURCE
        st.warning('Archivo público no auditado y fuentes mixtas, precios de futuros sin ajustar por rollovers. NO representa NDX100 de FundingPips. Descarga inicial potencialmente grande.')
        st.caption('Al iniciar, el trabajador lo descarga y agrega 1min → 15min, sin MT5 ni servicios de pago. Puede fallar si el repositorio cambia.')
    else:
        st.caption('Al iniciar una misión, el worker descarga o reutiliza datos recientes de Yahoo. No necesitas MT5.')
        interval=st.selectbox('Velas Yahoo',('5m','15m','30m'),index=1)
        period=st.selectbox('Histórico reciente',('5d','30d','60d'),index=2)
        selected_data_path=yahoo_auto_source(interval,period)
        st.warning('NQ=F NO equivale a FundingPips NDX100. Datos exploratorios: máximo 60 días intradiarios en Yahoo.')
    st.caption('Históricos extensos: carga varios CSV no conflictivos. Si vienen en 1 minuto, agrúpalos a 5/15 minutos antes de importar.')
    st.link_button('Explorar NQ comunitario 2024–2026 (fuente no auditada)',
                   'https://github.com/kfccolonel1/BARS',use_container_width=True)
    st.caption('Datos comunitarios: revisar licencias, zonas horarias, contratos y rollovers; NO son cotizaciones de FundingPips.')
    st.divider()
    st.markdown('#### Perfil de fondeo')
    funding_profile=st.selectbox('Modelo FundingPips', ['Zero — Master directo','1 Step Flex — evaluación'],index=0)
    is_zero=funding_profile.startswith('Zero')
    balance=st.number_input('Capital simulado (USD)',min_value=1000.,value=100000.,step=10000.)
    if is_zero:
        goal=12.0 # no se usa: no hay fase de evaluación
        daily=3.0
        max_loss=5.0
        st.caption('Zero: sin evaluación; 3% diario, 5% trailing, 1% pérdida flotante abierta (referencia).')
        st.warning('El simulador de Zero es aproximado. Aún faltan noticias, máximos intrabar, calendario de retiros y regla de ideas de trading.')
    else:
        goal=st.number_input('Objetivo evaluación (%)',min_value=1.,max_value=100.,value=12.,step=1.)
        daily=st.selectbox('Límite diario contratado (%)',[3.,2.],index=0)
        max_loss=st.number_input('Límite total estático (%)',min_value=1.,max_value=50.,value=12.,step=1.)
        st.caption('La fase Master y las reglas de noticias aún no se reproducen completamente.')
    st.markdown('#### Presupuesto de investigación')
    attempts=st.slider('Máximo de intentos',1,100,6)
    max_requests=st.slider('Máx. solicitudes a Gemini',1,100,12)
    mc_runs=st.select_slider('Monte Carlo por intento',options=[100,300,600,1000,2000],value=600)
    with st.expander('Riesgo y ejecución (SUPUESTOS)'):
        risk_trade=st.number_input('Riesgo USD por operación',min_value=10.,max_value=2000.,value=125.,step=25.)
        shared_risk=st.number_input('Máx. riesgo simultáneo USD',min_value=20.,max_value=5000.,value=400.,step=50.)
        spread=st.number_input('Spread total en puntos',min_value=0.,value=2.,step=.5)
        slip=st.number_input('Slippage por lado (puntos)',min_value=0.,value=.5,step=.25)
        point_value=st.number_input('USD/punto por lote (verificar)',min_value=.01,value=1.0,step=.5)
        st.caption('La configuración no es una especificación verificada del CFD; NO usar para fondeo real.')

st.markdown('<div class="title-label">QUANTUM WAR ROOM // 2026</div>', unsafe_allow_html=True)
st.markdown('<div class="hero-title">Centro de investigación cuantitativa</div>',unsafe_allow_html=True)
st.markdown('<div class="hero-sub">Gemini API · 3 estrategias · 1 cuenta compartida · 13 roles especializados</div>',unsafe_allow_html=True)
st.info('MODO INVESTIGACIÓN · No ejecuta órdenes ni usa MT5. Las probabilidades y backtests son exploratorios.')

controls, selection = st.columns([1.1,1],gap='large')
with controls:
    cfg={**DEFAULTS,'funding_profile':'zero' if is_zero else 'flex',
         'initial_balance':balance,'target_pct':goal,
         'daily_loss_pct':daily,'max_loss_pct':max_loss,'max_attempts':attempts,
         'max_requests':max_requests,'mc_runs':mc_runs,'risk_per_trade_usd':risk_trade,
         'max_open_risk_usd':shared_risk,'spread_points':spread,
         'slippage_points':slip,'point_value_per_lot':point_value}
    if st.button('▶ INICIAR NUEVA MISIÓN',type='primary',use_container_width=True):
        path=selected_data_path
        if not path or (data_mode=='Subir CSV OHLC' and not Path(path).is_file()):
            st.error('Para usar CSV debes seleccionar un archivo válido; o cambia a Yahoo automático.')
        elif not (BASE/'.env').exists():
            st.error('Primero crea tu archivo .env desde .env.example con una clave nueva.')
        else:
            job_id=new_job(path,cfg,model)
            try:
                launch(job_id)
                st.session_state['selected_job']=job_id
                st.rerun()
            except Exception as exc:
                update_job(job_id,status='ERROR',error=str(exc))
                st.error(f'No se pudo lanzar worker: {exc}')
with selection:
    jobs=get_jobs()
    if jobs:
        identifiers=[x['id'] for x in jobs]
        default=st.session_state.get('selected_job',identifiers[0])
        if default not in identifiers:default=identifiers[0]
        chosen=st.selectbox('Misión para monitorear',identifiers,index=identifiers.index(default),
                           format_func=lambda v: f'{v} · '+next(j['status'] for j in jobs if j['id']==v))
        st.session_state['selected_job']=chosen
    else:
        chosen=None
        st.caption('No hay misiones. Carga un dataset y comienza.')

STAGES={
    'Hipótesis Gemini':{'Investigador','Estratega Tendencial','Estratega Reversión','Estratega Rupturas'},
    'Auditoría y backtest':{'Auditor lógico','Backtester'},
    'Validación de cartera':{'Backtester','Validador robustez','Monte Carlo','Gestor de cartera','Auditor FundingPips'},
    'Guardando aprendizaje':{'Director'},
    'Informe final':{'Relator','Monte Carlo','Validador robustez'},
    'Validando datos':{'Curador de datos'},
    'Descargando Yahoo':{'Curador de datos'},
}

def render_monte_carlo(mc, cfg):
    if not mc or not mc.get('available'):
        st.info('Monte Carlo no disponible: hacen falta suficientes días de operaciones.')
        return
    zero=mc.get('profile')=='zero' or cfg.get('funding_profile','flex')=='zero'
    if zero:
        a,b,c=st.columns(3)
        a.metric('Supervivencia proxy / horizonte',f"{mc.get('survival_pct',0):.1f}%")
        b.metric('Brecha estimada / horizonte',f"{mc.get('breach_pct',0):.1f}%")
        c.metric('Filtros parciales de retiro',f"{mc.get('partial_eligibility_pct',0):.1f}%")
        st.caption('Zero NO tiene evaluación. El tercer valor NO es probabilidad de cobrar un retiro.')
    else:
        m=mc.get('master_proxy',{})
        a,b,c,d=st.columns(4)
        a.metric('Pase evaluación (proxy)',f"{mc.get('pass_pct',0):.1f}%")
        b.metric('Incumplimiento',f"{mc.get('breach_pct',0):.1f}%")
        conditional=m.get('conditional_master_1pct_after_10_sessions_pct')
        c.metric('Master parcial',f'{conditional:.1f}%' if conditional is not None else 'Sin muestra')
        d.metric('Evaluación + proxy Master',f"{m.get('joint_evaluation_and_master_proxy_pct',0):.1f}%")
    st.caption(f"{mc.get('runs',0):,} remuestreos · {mc.get('horizon_days',0)} sesiones simuladas · "
               f"bloques de {mc.get('block_days',0)} · IC muestreo 95% {mc.get('mc_sampling_interval_95_pct','N/D')}")
    left,right=st.columns([1.25,1],gap='small')
    paths=mc.get('sample_paths') or []
    with left:
        if paths:
            fig=go.Figure()
            for path in paths[:40]:
                vals=path.get('capital',[])
                fig.add_trace(go.Scatter(x=list(range(len(vals))),y=vals,mode='lines',
                    line=dict(color='rgba(142,111,224,.25)',width=1),showlegend=False,
                    hovertemplate='Sesión %{x}<br>Capital $%{y:,.0f}<extra></extra>'))
            initial=float(cfg['initial_balance'])
            if zero:
                fig.add_hline(y=initial*.95,line_dash='dot',line_color='#f05e87',
                    annotation_text='Suelo inicial (se mueve)')
                fig.add_hline(y=initial*1.05,line_dash='dot',line_color='#41d4a2',
                    annotation_text='Bloqueo del trailing')
            else:
                fig.add_hline(y=initial*(1+float(cfg['target_pct'])/100),line_dash='dot',
                    line_color='#41d4a2',annotation_text='Objetivo')
                fig.add_hline(y=initial*(1-float(cfg['max_loss_pct'])/100),line_dash='dot',
                    line_color='#f05e87',annotation_text='Límite')
            fig.update_layout(title=dict(text='Trayectorias simuladas',font=dict(size=14)),
                template='plotly_dark',height=275,xaxis_title='Sesiones',yaxis_title='USD',
                paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
                margin=dict(l=8,r=8,b=24,t=38),font=dict(size=10),
                showlegend=False)
            st.plotly_chart(fig,use_container_width=True,config={'displayModeBar':False})
    with right:
        final=mc.get('final_capital_sample') or []
        if final:
            hist=go.Figure(go.Histogram(x=final,nbinsx=28,marker_color='#ac68ee'))
            hist.update_layout(title=dict(text='Distribución de capital final',font=dict(size=14)),
                template='plotly_dark',height=275,xaxis_title='USD',yaxis_title='Simulaciones',
                paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
                margin=dict(l=8,r=8,b=24,t=38),font=dict(size=10))
            st.plotly_chart(hist,use_container_width=True,config={'displayModeBar':False})
    if zero:
        st.warning('Zero: riesgo de supervivencia aproximado con PnL diario. NO modela el límite flotante en Monte Carlo, picos intrabar, noticias, 10 minutos por idea, consistencia exacta ni elegibilidad real para retiro. El suelo trailing se representa sólo por su valor inicial en la gráfica.')
    else:
        st.warning('Flex: simulación exploratoria OHLC. El proxy Master no representa condiciones completas de retiro.')


@st.fragment(run_every='3s')
def live(job_id):
    j=get_job(job_id)
    if not j:
        st.warning('La misión ya no existe.')
        return
    st.markdown('### TELEMETRÍA DE LA MISIÓN')
    cols=st.columns(6)
    cols[0].metric('Estado',j['status'])
    cols[1].metric('Intentos',f"{j['attempts']} / {j['max_attempts']}")
    end=j.get('finished_at') or (j['updated'] if j['status'] in ('COMPLETADO','ERROR') else time.time())
    cols[2].metric('Tiempo',fmt_duration(end-j['created']))
    cols[3].metric('Peticiones Gemini',j['requests'])
    cols[4].metric('Fase',j['stage'][:25])
    cols[5].metric('Tiempo de etapa', fmt_duration(time.time()-j['stage_started']) if j['status'] in ('EN_COLA','EJECUTANDO') else '—')
    st.progress(int(j['progress'])/100,text=f"Progreso de intentos configurados: {j['progress']}% — no mide cercanía a rentabilidad")
    if j['error']:
        st.error(j['error'])
    a,b,c=st.columns([1,1,4])
    with a:
        if st.button('⏸ Pausar',key='pause_'+job_id,disabled=j['status'] not in ('EN_COLA','EJECUTANDO')):
            update_job(job_id,stop_requested=1)
            st.toast('Pausa solicitada: se aplica entre etapas.')
    with b:
        if st.button('▶ Reanudar',key='resume_'+job_id,disabled=j['status'] not in ('PAUSADO','ERROR')):
            try:
                launch(job_id)
                st.toast('Trabajador reiniciado.')
            except Exception as exc:
                st.error(str(exc))
    tabs=st.tabs(['Agentes','Resultados','Historial','Informe'])
    with tabs[0]:
        active=STAGES.get(j['stage'],set()) if j['status']=='EJECUTANDO' else set()
        ev=get_events(job_id,limit=250)
        last_by_agent={}
        for item in ev:
            if item['agent'] not in last_by_agent:
                last_by_agent[item['agent']]=item
        agent_cols=st.columns(4)
        for idx,(name,mode) in enumerate(ROLES):
            with agent_cols[idx%4]:
                with st.container(border=True):
                    st.markdown(f'**{name}**')
                    st.caption(mode)
                    if name in active: st.markdown('🟣 **Procesando**')
                    else: st.caption('En espera / completado')
                    latest=last_by_agent.get(name)
                    if latest:
                        st.caption('Último evento: '+datetime.fromtimestamp(latest['at']).strftime('%H:%M:%S'))
                        st.caption(latest['message'][:105])
        st.caption('Cada estado usa la etapa persistida; tareas de pocos segundos pueden no aparecer activas entre refrescos. Se conserva el historial de acciones.')
        history=get_stage_history(job_id)
        if history:
            st.markdown('**Cronología de etapas ya ejecutadas**')
            st.dataframe(pd.DataFrame([{'Etapa':h['stage'], 'Segundos':round(h['duration_seconds'],2)}
                                       for h in reversed(history)]),use_container_width=True,hide_index=True)
    with tabs[1]:
        trials=get_trials(job_id)
        if trials:
            rows=[]
            stored_cfg=json.loads(j['config'])
            zero_job=stored_cfg.get('funding_profile','flex')=='zero'
            for t in trials:
                m=json.loads(t['metrics'])
                b=m['base']
                rows.append({'Intento':t['attempt'],'Resultado dev USD':b['total_pnl_usd'],
                             'Trades':b['trades'],'Max DD %':b['max_drawdown_pct'],
                             ('Monte Carlo supervivencia proxy %' if zero_job else 'Monte Carlo pase %'): (m['mc'].get('survival_pct') if zero_job else m['mc'].get('pass_pct')), 
                             'Costos x2 USD':m['stress_costs_x2']['total_pnl_usd'],
                             'Score exploratorio':t['score']})
            st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
            best=max(trials,key=lambda t:t['score'])
            data=json.loads(best['metrics'])
            st.markdown(f"**Mejor intento de desarrollo: #{best['attempt']}**")
            curve=data.get('equity_curve',[])
            if curve:
                fig=go.Figure()
                fig.add_trace(go.Scatter(x=[x['time'] for x in curve],y=[x['equity'] for x in curve],
                                         name='Equity simulada',line=dict(color='#13d4b4',width=2)))
                fig.update_layout(template='plotly_dark',height=225,
                   paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',
                   margin=dict(t=12,l=12,r=12,b=22),font=dict(size=11),
                   yaxis_title='USD',xaxis_title='Tiempo')
                st.plotly_chart(fig,use_container_width=True,config={'displayModeBar':False})
            st.json(json.loads(best['specs']))
            st.warning('El score ordena experimentos; no demuestra ventaja. Este gráfico usa solo datos de desarrollo.')
            st.divider()
            st.markdown('### Tres estrategias: estadísticas del mismo portafolio')
            individual=data.get('base',{}).get('by_strategy',{})
            if individual:
                table=[]
                labels={'trend':'Tendencial (EMA)','reversion':'Reversión (RSI)','breakout':'Rupturas'}
                for family,item in individual.items():
                    table.append({'Estrategia':labels.get(family,family), 'Trades':item.get('trades'),
                                  'PnL USD':item.get('pnl_usd'),'Win rate %':item.get('win_rate_pct'),
                                  'Profit factor':item.get('profit_factor'),
                                  'Expectativa USD/trade':item.get('expectancy_usd'),
                                  'Máx. pérdidas seguidas':item.get('max_consecutive_losses')})
                st.dataframe(pd.DataFrame(table),hide_index=True,use_container_width=True)
                st.caption('Las estrategias se prueban juntas con capital/riesgo compartidos; el PnL se atribuye a cada una, no es desempeño aislado.')
            st.divider()
            st.markdown('### Monte Carlo del intento seleccionado — desarrollo')
            render_monte_carlo(data.get('mc'), cfg=json.loads(j['config']))

        else: st.caption('Sin backtests todavía.')
    with tabs[2]:
        e=get_events(job_id,limit=120)
        if e:
            for entry in e:
                hour=datetime.fromtimestamp(entry['at']).strftime('%H:%M:%S')
                icon='🔴' if entry['kind']=='error' else '🟡' if entry['kind']=='warning' else '·'
                st.markdown(f"`{hour}` {icon} **{entry['agent']}** — {entry['message']}")
        else: st.caption('Esperando eventos.')
        timing=get_stage_history(job_id)
        if timing:
            st.markdown('**Duración de etapas completadas**')
            st.dataframe(pd.DataFrame([{'Etapa':x['stage'],
                'Duración (segundos)':round(x['duration_seconds'],2)} for x in timing]),
                use_container_width=True,hide_index=True)
    with tabs[3]:
        r=read_report(job_id)
        if r:
            st.success('Informe de investigación generado. No constituye validación para dinero real.')
            st.markdown(f"**Candidato de desarrollo seleccionado:** intento #{r.get('selected_attempt','—')}")
            if r.get('meets_preliminary_filters'):
                st.warning('Supera filtros preliminares; falta validación independiente y normativa completa.')
            else:
                st.error('No se confirmaron tres estrategias con evidencia suficiente. La misión concluyó sin candidato validado.')
            st.markdown('#### Simulación de riesgo exploratoria — cartera conjunta')
            render_monte_carlo(r.get('monte_carlo'), cfg=json.loads(j['config']))
            if r.get('hypotheses'):
                st.markdown('#### Reporte individual de cada hipótesis')
                for family,record in r['hypotheses'].items():
                    with st.expander(record['name']+' — '+record['verdict']):
                        st.markdown('**Mecanismo propuesto:** '+record['mechanism_hypothesis'])
                        st.markdown('**Criterio de rechazo:** '+record['rejection_criteria'])
                        st.markdown('**Parámetros utilizados**')
                        st.json(record['parameters'])
                        c1,c2=st.columns(2)
                        with c1:
                            st.markdown('**Desarrollo**')
                            st.json(record['development_stats'])
                        with c2:
                            st.markdown('**Fuera de muestra**')
                            st.json(record['holdout_stats'])
                        hypothesis_file=REPORTS/f'{job_id}_hipotesis_{family}.md'
                        if hypothesis_file.is_file():
                            st.download_button('Descargar hipótesis para Obsidian',
                                hypothesis_file.read_bytes(),file_name=hypothesis_file.name,
                                mime='text/markdown',key=f'{job_id}_{family}')
            st.caption('Probabilidades condicionales al remuestreo. No equivalen a una aprobación real ni a un retiro garantizado.')
            report_path=REPORTS/f'{job_id}_reporte.md'
            if report_path.exists():
                st.download_button('Descargar informe Markdown',report_path.read_bytes(),
                                   file_name=report_path.name,mime='text/markdown')
            result_path=REPORTS/f'{job_id}_resultado.json'
            st.download_button('Descargar resultados JSON',result_path.read_bytes(),
                               file_name=result_path.name,mime='application/json')
        else:st.caption('El reporte estará disponible al cerrar la misión.')

if chosen:
    live(chosen)
else:
    st.markdown('### FLUJO DE INVESTIGACIÓN')
    c1,c2,c3=st.columns(3)
    for col,title,info in ((c1,'01 / Datos','Yahoo automático o CSV del broker; validación OHLC'),
                           (c2,'02 / Agentes','Crear 3 estrategias y auditar parámetros'),
                           (c3,'03 / Validación','Backtests, estrés, Monte Carlo y reporte')):
        with col:
            with st.container(border=True):
                st.markdown('**'+title+'**')
                st.caption(info)
st.caption('QUANTUM WAR ROOM V2.2 · Investigación exclusiva · Todo capital y probabilidad es simulado.')
