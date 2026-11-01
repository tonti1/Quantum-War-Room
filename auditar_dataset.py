"""Diagnóstico de NQ continuous y CSV compatibles. No ejecuta IA ni órdenes."""
import argparse
import json
from pathlib import Path
import pandas as pd

def audit(path):
    p=Path(path)
    use=['datetime','open','high','low','close','source','trading_date','session']
    # Lectura compacta de columnas relevantes, la exportación exacta del usuario.
    head=pd.read_csv(p,nrows=0).columns.tolist()
    cols=[x for x in use if x in head]
    if 'datetime' not in cols:raise ValueError('Se requiere columna datetime en CSV normalizado.')
    raw=pd.read_csv(p,usecols=cols)
    dt=pd.to_datetime(raw['datetime'],utc=True,errors='coerce')
    dates=dt.dt.tz_convert('America/New_York').dt.date
    results={'name':p.name,'bars':len(raw),'from_utc':str(dt.min()),'to_utc':str(dt.max()),
         'days_ny':int(dates.nunique()),'invalid_timestamps':int(dt.isna().sum()),
         'duplicate_timestamps':int(dt.duplicated().sum()),
         'years':dt.dt.year.value_counts().sort_index().to_dict()}
    if 'source' in raw:
        results['source_counts']=raw['source'].fillna('missing').value_counts().to_dict()
        switches=raw['source'].ne(raw['source'].shift())
        results['source_switches']=int(switches.sum())-1
    if {'open','high','low','close'}<=set(raw):
        valid=(raw.high>=raw[['open','close','low']].max(axis=1)) & (raw.low<=raw[['open','close','high']].min(axis=1))
        results['bad_ohlc_rows']=int((~valid).sum())
    return results

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('csv');a=parser.parse_args()
    print(json.dumps(audit(a.csv),indent=2,ensure_ascii=False,default=str))
