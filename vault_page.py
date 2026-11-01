"""Strategy Vault: inventario auditable; simulaciones de cartera SOLO en desarrollo."""
from __future__ import annotations
import json
import pandas as pd
import streamlit as st
from research_registry import (get_candidates,get_comparisons,get_candidate,
                               check_compatible_candidates,compare_portfolio)

FAMILY_LABELS={'trend':'A · Tendencia','reversion':'B · Reversión','breakout':'C · Académica'}
STATUS_LABELS={'PROMETEDORA_TRAIN':'Prometedora (solo entrenamiento)',
               'RECHAZADA_TRAIN':'Rechazada (entrenamiento)',
               'OOS_FAVORABLE_NO_CERTIFICADA':'OOS favorable (NO certificada)',
               'OOS_RECHAZADA':'No confirmada fuera de muestra'}


def render_vault():
    st.markdown('## ◈ Strategy Vault')
    st.caption('Biblioteca persistente. Un PF alto de entrenamiento NO implica estrategia validada. '
               'Las pruebas OOS se registran aparte. No contiene órdenes reales.')
    candidates=get_candidates()
    count_all=len(candidates)
    count_train=sum(c['status']=='PROMETEDORA_TRAIN' for c in candidates)
    count_oos=sum(c['status']=='OOS_FAVORABLE_NO_CERTIFICADA' for c in candidates)
    a,b,c=st.columns(3)
    a.metric('Versiones investigadas',count_all)
    b.metric('Prometedoras (solo train)',count_train)
    c.metric('OOS favorable (no certificada)',count_oos)
    t1,t2=st.tabs(['Biblioteca','Comparador de carteras'])
    with t1:
        if not candidates:
            st.info('Aún no hay candidatas registradas. Las misiones nuevas guardarán las tres familias automáticamente; no se inventan históricos anteriores.')
        else:
            status=st.selectbox('Filtrar', ['Todos']+list(STATUS_LABELS.values()),key='vault_filter')
            rows=[]
            for candidate in candidates:
                training=json.loads(candidate['training_json'])
                base=training.get('base',{})
                stress=training.get('stress',{})
                row={'ID':candidate['candidate_id'],'Familia':FAMILY_LABELS.get(candidate['family'],candidate['family']),
                     'Estado':STATUS_LABELS.get(candidate['status'],candidate['status']),
                     'Diagnóstico TRAIN':training.get('failure_class','—'),
                     'PF train':base.get('profit_factor'),'PF costos ×2':stress.get('profit_factor'),
                     'PnL train USD':base.get('total_pnl_usd'),'Max DD train %':base.get('max_drawdown_pct'),
                     'Dataset':candidate['data_name'],'Última investigación UTC':candidate['last_seen_utc']}
                if status=='Todos' or status==row['Estado']:
                    rows.append(row)
            if rows:
                st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
            options={f"{c['candidate_id']} | {FAMILY_LABELS.get(c['family'],c['family'])} | {c['data_name']}":c for c in candidates}
            selected=st.selectbox('Inspeccionar ficha',list(options),key='vault_inspect')
            if selected:
                info=options[selected]
                training=json.loads(info['training_json'])
                st.markdown('#### Ficha de investigación')
                st.write('**Origen:**',training.get('source','No especificado'))
                st.write('**Clasificación de rechazo TRAIN:**',training.get('failure_class','No disponible'))
                st.write('**Misión:**',info['initial_job_id'],'· **Último intento:**',info['last_attempt'])
                st.write('**Dataset SHA256:**',info['data_sha256'])
                st.write('**Creación UTC:**',info['first_seen_utc'],'· **Última evaluación UTC:**',info['last_seen_utc'])
                hypo=training.get('hypothesis') or {}
                if hypo:
                    st.markdown('#### Hipótesis auditable')
                    st.write('**ID / nombre:**',hypo.get('hypothesis_id'),hypo.get('title'))
                    st.write('**Mecanismo propuesto:**',hypo.get('mechanism'))
                    st.write('**Qué la refutaría:**',hypo.get('falsification'))
                if training.get('regime_windows'):
                    st.markdown('#### Desempeño por ventanas de TRAIN')
                    st.dataframe(pd.DataFrame(training['regime_windows']),hide_index=True,use_container_width=True)
                if training.get('risk_candidates'):
                    st.markdown('#### Optimización de riesgo (solo entrenamiento)')
                    st.dataframe(pd.DataFrame(training['risk_candidates']),hide_index=True,use_container_width=True)
                    st.caption('El riesgo seleccionado solo se confirmó en TRAIN, no en WFA ni en la cuenta real.')
                with st.expander('Parámetros exactos'):
                    st.json(json.loads(info['specs_json']))
                with st.expander('Evidencia solo entrenamiento'):
                    st.json(training)
                if info['holdout_json'] and info['holdout_json']!='{}':
                    with st.expander('Holdout aislado (no certifica rentabilidad)'):
                        st.json(json.loads(info['holdout_json']))
                if info['wfa_json'] and info['wfa_json']!='{}':
                    with st.expander('Walk-forward de la familia'):
                        st.json(json.loads(info['wfa_json']))
    with t2:
        st.markdown('### Comparar dos o tres candidatas')
        st.caption('Se exige mismo archivo (hash SHA256), temporalidad y supuestos de ejecución. '
                   'Solo se simula el 80% de DESARROLLO por sesiones; el holdout queda intacto. '
                   'No optimiza pesos ni garantiza rentabilidad.')
        if len(candidates)<2:
            st.info('Primero necesitamos al menos dos candidatas registradas.')
        else:
            valid=[x for x in candidates if x['status'] in ('PROMETEDORA_TRAIN','OOS_FAVORABLE_NO_CERTIFICADA')]
            if len(valid)<2:
                st.warning('Todavía no hay dos candidatas que superen el filtro de entrenamiento. Puedes inspeccionar las rechazadas en Biblioteca; no construiremos una cartera falsa.')
            else:
                label_by_id={x['candidate_id']:f"{x['candidate_id']} · {FAMILY_LABELS.get(x['family'],x['family'])} · {x['data_name']}" for x in valid}
                ids=st.multiselect('Candidatas (2 o 3, familias distintas)',list(label_by_id),
                                   max_selections=3,format_func=lambda cid:label_by_id[cid],key='portfolio_select')
                if ids:
                    st.write('Seleccionadas:',', '.join(ids))
                if st.button('Comparar en desarrollo',disabled=len(ids) not in (2,3),type='primary'):
                    try:
                        checked=[get_candidate(cid) for cid in ids]
                        check_compatible_candidates(checked)
                        with st.spinner('Ejecutando cartera con capital/riesgo compartidos en desarrollo...'):
                            result=compare_portfolio(ids)
                        st.success('Comparación guardada en SQLite. No es una validación OOS.')
                        st.json(json.loads(result['metrics_json']))
                    except Exception as exc:
                        st.error(f'No se puede comparar esta selección: {exc}')
        comparisons=get_comparisons(100)
        if comparisons:
            st.markdown('### Ranking preliminar de combinaciones — solo TRAIN')
            signatures=sorted({x['data_sha256'] for x in comparisons})
            selected_hash=st.selectbox('Comparar solo sobre el mismo dataset',signatures,
                                       format_func=lambda v:v[:18]+'…',key='comparison_hash')
            comparisons=[x for x in comparisons if x['data_sha256']==selected_hash]
            st.caption('Orden: PnL neto dividido entre drawdown porcentual (mínimo 0.5 puntos). '
                       'Es un indicador exploratorio, no una probabilidad de aprobación o retiro.')
            rows=[]
            for x in comparisons:
                m=json.loads(x['metrics_json'])
                rows.append({'ID':x['comparison_id'],'Candidatas':', '.join(json.loads(x['candidate_ids_json'])),
                             'Inicio ejecución UTC':x['created_utc'],'Fin ejecución UTC':x['finished_utc'],
                             'Duración s':round(x['duration_seconds'],2),
                             'Periodo histórico inicio UTC':x['start_history_utc'],
                             'Periodo histórico fin UTC':x['end_history_utc'],
                             'PnL desarrollo USD':m.get('total_pnl_usd'),
                             'Máx DD %':m.get('max_drawdown_pct'),
                             'USD / punto DD':round(float(m.get('total_pnl_usd') or 0)/
                                                   max(.5,abs(float(m.get('max_drawdown_pct') or 0))),2),
                             'PF':m.get('profit_factor'),
                             'Estado':x['status']})
            st.dataframe(pd.DataFrame(rows).sort_values('USD / punto DD',ascending=False),hide_index=True,use_container_width=True)
        else:
            st.caption('Todavía no hay combinaciones guardadas.')
