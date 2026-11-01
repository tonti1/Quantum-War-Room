"""Diagnóstico sin IA y sin modificar investigaciones; inicializa las tablas si faltan."""
from pathlib import Path
from datetime import datetime, timezone
from core import BASE,get_job
from autonomous_campaign import all_campaigns,events


def iso(t):
    return datetime.fromtimestamp(t,timezone.utc).isoformat() if t else '—'

for c in all_campaigns(10):
    print('\nCAMPAÑA:',c['id'],'ESTADO:',c['status'],'PID:',c['pid'])
    print('Creada:',iso(c['created']),'Inicio:',iso(c.get('started_at')),'Última actualización:',iso(c['updated']))
    print('Ciclos:',c['cycles'],'Gemini:',c['api_requests'],'Fase:',c.get('phase'),'Error:',c['error'])
    if c['current_job_id']:
        j=get_job(c['current_job_id'])
        if j:print('Misión:',j['id'],'Estado:',j['status'],'Etapa:',j['stage'],'Gemini:',j['requests'])
    try:
        import psutil
        print('PID existe:',psutil.pid_exists(int(c['pid'])) if c['pid'] else 'SIN PID')
    except ImportError:print('Instala psutil para detectar PID')
    log=Path(BASE)/'logs'/f"{c['id']}.log"
    print('LOG:',str(log))
    if log.is_file():print(log.read_text(encoding='utf-8',errors='replace')[-1600:])
    for e in events(c['id'],limit=3):print(e['kind'],e['detail'][:250])
