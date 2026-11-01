"""CLI de importación local de MT5/CSV (Windows). No ejecuta MetaTrader ni Gemini.

Ejemplos:
  .venv\\Scripts\\python.exe importar_historicos.py "D:\\Historicos\\NQ_2021_M1.csv" --timezone UTC
  .venv\\Scripts\\python.exe importar_historicos.py "D:\\Historicos\\2021.csv" "D:\\Historicos\\2022.csv" --timezone Europe/Athens --merge
"""
from __future__ import annotations
import argparse
from pathlib import Path
from core import normalize_data, read_ohlc_csv, register_dataset, DATA, _consolidate
import hashlib


def import_one(path:Path, timezone:str):
    df=normalize_data(read_ohlc_csv(path),source_timezone=timezone)
    # Se guarda una representación UTC normalizada. No se modifica el original.
    outfile=DATA/('historico_'+hashlib.sha256((str(path.resolve())+'|'+timezone+'|'+str(path.stat().st_size)).encode()).hexdigest()[:20]+'.csv')
    if not outfile.exists():
        df.to_csv(outfile,index_label='datetime')
    register_dataset(outfile,df,label=path.name,source_timezone=timezone)
    print(f'Importado: {path.name} | {len(df):,} velas | {df.index.min()} → {df.index.max()} | {outfile.name}')
    return df


def main():
    parser=argparse.ArgumentParser(description='Importador de históricos MT5/CSV en biblioteca Quantum War Room')
    parser.add_argument('archivos',nargs='+',type=Path)
    parser.add_argument('--timezone',required=True,help='IANA de timestamps originales: UTC, Europe/Athens, America/New_York, etc.')
    parser.add_argument('--merge',action='store_true',help='Unifica periodos no conflictivos en un dataset seleccionable')
    args=parser.parse_args()
    for p in args.archivos:
        if not p.is_file():parser.error(f'No existe el archivo: {p}')
    frames=[]
    for p in args.archivos:
        frames.append(import_one(p,args.timezone))
    if args.merge and len(frames)>1:
        merged,df=_consolidate(frames,label='Combinado: '+', '.join(p.name for p in args.archivos),
                               source_timezone=args.timezone)
        print(f'Combinado: {df.index.min()} → {df.index.max()}, {len(df):,} velas | {merged.name}')


if __name__=='__main__':main()
