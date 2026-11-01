"""Offline archive CLI. Never starts a worker or requests Gemini."""
import argparse
import json
from experiment_archive import export_bundle,replay

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='command',required=True)
    export=sub.add_parser('export')
    export.add_argument('database');export.add_argument('experiment_id');export.add_argument('destination')
    run=sub.add_parser('run');run.add_argument('manifest');run.add_argument('--report')
    args=parser.parse_args()
    if args.command=='export':print(export_bundle(args.database,args.experiment_id,args.destination))
    else:
        result=replay(args.manifest,args.report)
        print(json.dumps(result))
        raise SystemExit(0 if result['passed'] else 1)
