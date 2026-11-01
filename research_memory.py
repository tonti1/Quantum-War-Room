"""Memoria compartida acotada para el contexto de Gemini y auditoría.

No entrena el modelo; tampoco reutiliza métricas OOS/holdout anteriores
para escoger parámetros (previene fuga de la evaluación final).
"""
from __future__ import annotations
import json
from pathlib import Path
from core import get_jobs, get_trials, get_events, REPORTS


def memory_brief(current_job_id, max_jobs=8):
    lines=[]
    for j in get_jobs(limit=60):
        if j['id']==current_job_id: continue
        trials=get_trials(j['id'])
        if not trials: continue
        best=max(trials,key=lambda x:x['score'])
        try:
            m=json.loads(best['metrics'])
            summary=m.get('base',{})
            strat=summary.get('by_strategy',{})
        except (ValueError,TypeError):continue
        screen=m.get('independent_screen') or {}
        reasons={family:record.get('reasons',[]) for family,record in screen.get('families',{}).items()}
        lines.append({'mission':j['id'],'attempts':len(trials),
            'train_only_rejection_reasons':reasons,
            'train_only_approved_families':screen.get('approved',[]),
            'development_only_best_attempt':best['attempt'],
            'development_only_score':round(best['score'],2),
            'development_only_profit_factors':{k:x.get('profit_factor') for k,x in strat.items()},
            'development_only_pnl_usd':summary.get('total_pnl_usd'),
            'warning':'Solo resultados de entrenamiento exploratorio, no evidencia OOS ni holdout.'})
        if len(lines)>=max_jobs:break
    # Errores previos de Strategy Vault, sólo métricas TRAIN, NUNCA OOS ni holdout.
    try:
        from research_registry import get_candidates
        seen=set();studies=[]
        for row in get_candidates(limit=45):
            t=json.loads(row['training_json']);hyp=t.get('hypothesis') or {}
            hid=hyp.get('hypothesis_id')
            if not hid or hid in seen:continue
            seen.add(hid)
            studies.append({'hypothesis_id':hid,'name':hyp.get('title'),
                'train_reasons':t.get('reasons',[])[:4],
                'train_failure_class':t.get('failure_class','NO_CLASIFICADA'),
                'train_pf':(t.get('base') or {}).get('profit_factor'),
                'risk_multiplier_train':t.get('risk_multiplier',1.0),
                'scope':'solo TRAIN; NO certifica rentabilidad'})
            if len(studies)>=8:break
        if studies:lines.append({'strategy_vault_training_lessons':studies})
    except (OSError,ValueError,KeyError,TypeError):pass
    return lines


def record_gemini_exchange(job_id, model, request, response, attempt=None):
    """Transcripción REAL del único generador Gemini, sin clave, almacenada localmente."""
    import time
    path=REPORTS/f'{job_id}_gemini_exchanges.jsonl'
    record={'at':time.time(),'attempt':attempt,'model':model,
            'request':str(request)[:26000], 'response':str(response)[:18000],
            'disclosure':'Una llamada Gemini por lote; no son conversaciones entre 14 modelos.'}
    with path.open('a',encoding='utf-8') as out:
        out.write(json.dumps(record,ensure_ascii=False)+'\n')
    return path


def export_agent_log(job_id, notes_path=None):
    """Escribe un log legible para Obsidian sin fingir diálogos Gemini no almacenados."""
    items=list(reversed(get_events(job_id,limit=5000)))
    def safe(s):
        # Eventos ya vienen de mensajes de estado; evitar saltos/tablas que rompan Markdown.
        return str(s).replace('\\n',' ').replace('|','/').replace('`','\'')[:1200]
    rows=['---',f'title: "Quantum War Room · Registro de agentes {job_id}"',
          'tags: [quantum-war-room, agent-log, auditoria]',f'mission_id: "{job_id}"',
          '---','# Bitácora de agentes',
          '\n> [!important] Este archivo contiene **eventos del orquestador**, no transcripciones textuales de llamadas a Gemini. '
          'Las llamadas reales capturadas se incluyen debajo, si existen. Consultar `state.db` y resultados JSON para reproducibilidad.\n',
          '| Hora UNIX | Agente | Tipo | Evento |','|---:|---|---|---|']
    for x in items:
        rows.append(f"| {x['at']:.3f} | {safe(x['agent'])} | {safe(x['kind'])} | {safe(x['message'])} |")
    transcript=REPORTS/f'{job_id}_gemini_exchanges.jsonl'
    if transcript.exists():
        rows.extend(['','## Llamadas reales a Gemini','',
           'Estas son llamadas reales al modelo, no diálogos entre agentes independientes.'])
        for line in transcript.read_text(encoding='utf-8').splitlines():
            try:
                item=json.loads(line)
            except ValueError: continue
            rows.extend(['',f"### Propuesta Gemini · intento {item.get('attempt')} · {item.get('model')}",'','**Prompt enviado**',
                         '```text',str(item['request']).replace('```',"'''"),'```','',
                         '**Respuesta recibida**','```json',str(item['response']).replace('```',"'''"),'```'])
    dest=Path(notes_path) if notes_path else REPORTS/f'{job_id}_bitacora_agentes.md'
    dest.write_text('\n'.join(rows)+'\n',encoding='utf-8')
    return dest
