"""Local audit/event-study CLI. No model client, dotenv or trading transport."""
import os
os.environ['QWR_OFFLINE']='1'
import argparse
import json
from pathlib import Path
import core
from data_auditor import load_raw
from science_service import audit_cached, register, resume, get, control, history


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['audit','study','resume','pause','cancel','status'])
    parser.add_argument('--workspace',required=True,type=Path)
    parser.add_argument('--dataset',type=Path,help='Explicit TRAIN-only CSV or TSV')
    parser.add_argument('--contract',type=Path)
    parser.add_argument('--audit-config',type=Path)
    parser.add_argument('--source-timezone')
    parser.add_argument('--experiment')
    args=parser.parse_args(argv)
    workspace=args.workspace.resolve();workspace.mkdir(parents=True,exist_ok=True)
    core.DB=workspace/'science.db';core.REPORTS=workspace/'reports';core.REPORTS.mkdir(exist_ok=True);core.initialize()
    def read(path):return json.loads(path.read_text(encoding='utf-8-sig')) if path else {}
    if args.command in ('audit','study'):
        if not args.dataset:parser.error('--dataset required')
        frame=load_raw(args.dataset,args.source_timezone)
        config=read(args.audit_config)
        if args.command=='audit':result=audit_cached(frame,config)
        else:
            if not args.contract:parser.error('--contract required')
            result=resume(register(frame,read(args.contract),config))
        print(json.dumps({k:v for k,v in (result or {}).items() if k not in ('events','regimes')},allow_nan=False))
    elif args.command=='status':print(json.dumps(history('statistical-state')))
    else:
        if not args.experiment:parser.error('--experiment required')
        if args.command=='resume':print(json.dumps({'status':(resume(args.experiment) or {}).get('status')}))
        else:control(args.experiment,'PAUSED' if args.command=='pause' else 'CANCELLED')


if __name__=='__main__':main()
