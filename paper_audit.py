"""Read-only source audit to a new Markdown file; no network or dotenv."""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path


def audit(database,output):
    database=Path(database).resolve()
    if not database.is_file():raise ValueError('Source database does not exist')
    with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True) as db:
        rows=db.execute("SELECT operation,result_json FROM durable_checkpoints WHERE scope='papers-v42' ORDER BY created").fetchall()
    records=[]
    for identifier,payload in rows:
        if hashlib.sha256(payload.encode()).hexdigest()!=identifier:raise ValueError('Altered source record')
        source=json.loads(payload)
        if hashlib.sha256(source['text'].encode()).hexdigest()!=source['text_sha256']:raise ValueError('Altered archived text')
        if source.get('review') and source['review']['passage'] not in source['text']:raise ValueError('Review passage missing')
        records.append({'source_id':identifier,**{k:v for k,v in source.items() if k!='text'}})
    with Path(output).open('x',encoding='utf-8') as handle:
        handle.write('# V4.2 — Auditoría de fuentes\n\nIntegridad de registros y pasajes; no valida automáticamente la interpretación científica.\n'
                     'Texto completo disponible no significa texto completo examinado.\n\n```json\n'+json.dumps(records,ensure_ascii=False,indent=2)+'\n```\n')
    return {'records':len(records),'reviewed':sum(bool(r.get('review')) for r in records),'integrity':'passed'}


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--db',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    print(json.dumps(audit(args.db,args.output)))
