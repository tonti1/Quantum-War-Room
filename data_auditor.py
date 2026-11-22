"""Non-mutating OHLC audit. Calendar and provenance are explicit, never inferred."""
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd

VERSION = 2


def digest(frame):
    h = hashlib.sha256(pd.util.hash_pandas_object(frame, index=True).values.tobytes())
    h.update(json.dumps([(str(k), str(v)) for k, v in frame.dtypes.items()]).encode())
    return h.hexdigest()


def load_raw(path, timezone=None):
    """CSV/MT5 TSV adapter, preserving order, duplicates, nulls and original file."""
    frame = pd.read_csv(path, sep=None, engine='python')
    aliases = {'OPEN':'Open','HIGH':'High','LOW':'Low','CLOSE':'Close','VOL':'RealVolume',
               'TICKVOL':'TickVolume','VOLUME':'Volume','SPREAD':'Spread','BID':'Bid','ASK':'Ask'}
    frame.columns = [aliases.get(str(c).strip('<>').upper(), str(c)) for c in frame.columns]
    lookup = {str(c).strip('<>').lower(): c for c in frame}
    if 'date' in lookup and 'time' in lookup:
        values = frame.pop(lookup['date']).astype(str)+' '+frame.pop(lookup['time']).astype(str)
    else:
        column = next((lookup[k] for k in ('datetime','timestamp','date') if k in lookup), None)
        if column is None: raise ValueError('Timestamp column required')
        values = frame.pop(column)
    offsets=values.astype(str).str.contains(r'(?:Z|[+-]\d{2}:?\d{2})$',case=False,regex=True,na=False)
    if offsets.any() and not offsets.all():raise ValueError('Mixed aware/naive timestamps; source metadata required')
    index = pd.DatetimeIndex(pd.to_datetime(values, errors='coerce',format='mixed',utc=bool(offsets.all())))
    if index.tz is None and timezone:
        # DST ambiguity/nonexistent times remain invalid, never silently guessed.
        index = index.tz_localize(timezone, ambiguous='NaT', nonexistent='NaT')
    frame.index = index
    return frame


def expected_grid(index, frequency, calendar):
    grid = pd.date_range(index.min(), index.max(), freq=frequency, tz='UTC')
    if len(grid)>10_000_000: raise ValueError('Calendar audit exceeds 10 million bars')
    local = grid.tz_convert(calendar['timezone'])
    dates = local.strftime('%Y-%m-%d')
    minute = local.hour*60+local.minute
    expected = np.zeros(len(grid), dtype=bool)
    def mask(start, end):
        a,b = [int(v[:2])*60+int(v[3:]) for v in (start,end)]
        if not (0<=a<1440 and 0<b<=1440): raise ValueError('Invalid calendar hours')
        return (minute>=a)&(minute<b) if b>a else (minute>=a)|(minute<b)
    for day,start,end in calendar.get('weekly',[]):
        if day not in range(7): raise ValueError('Invalid calendar weekday')
        hours=mask(start,end)
        if end<=start:
            a=int(start[:2])*60+int(start[3:]);b=int(end[:2])*60+int(end[3:])
            expected |= ((local.dayofweek==day)&(minute>=a))|((local.dayofweek==(day+1)%7)&(minute<b))
        else:expected |= (local.dayofweek==day)&hours
    for date in calendar.get('holidays',[]): expected[dates==date]=False
    for date, windows in calendar.get('overrides',{}).items():
        expected[dates==date]=False
        for start,end in windows: expected |= (dates==date)&mask(start,end)
    return grid[expected]


def audit(frame, config=None, requirements=None):
    config = dict(config or {}); requirements = dict(requirements or {})
    report = {'schema':VERSION,'dataset_sha256':digest(frame),'rows':len(frame),
              'configuration':config,'requirements':requirements,'anomalies':[], 'coverage':{}}
    def issue(code, mask=None, severity='warning', count=None, detail=''):
        positions = np.flatnonzero(np.asarray(mask)) if mask is not None else []
        report['anomalies'].append({'code':code,'severity':severity,
            'count':int(len(positions) if count is None else count),
            'timestamps':[str(frame.index[i]) for i in positions[:100]],'detail':detail})
    if frame.empty: issue('EMPTY',severity='error',count=1)
    missing = set(('Open','High','Low','Close'))-set(frame)
    if missing: issue('MISSING_OHLC',severity='error',count=len(missing),detail=','.join(sorted(missing)))
    if not isinstance(frame.index,pd.DatetimeIndex):
        issue('INVALID_TIME_INDEX',severity='error',count=1)
    else:
        ix=frame.index
        if ix.tz is None: issue('TIMEZONE_UNKNOWN',severity='error',count=1,detail='Supply verified source timezone; no conversion inferred')
        issue('INVALID_TIMESTAMP',ix.isna(),'error') if ix.hasnans else None
        if ix.has_duplicates: issue('DUPLICATE_TIMESTAMP',ix.duplicated(keep=False),'error')
        if not ix.is_monotonic_increasing: issue('UNSORTED_TIMESTAMPS',severity='error',count=1)
        if len(ix) and ix.tz is not None and not ix.hasnans:
            utc=ix.tz_convert('UTC'); report['period']=[str(utc.min()),str(utc.max())]
            report['timezone']={'source':str(ix.tz),'utc':True,'new_york':'America/New_York'}
            frequency=pd.Timedelta(config.get('frequency','1min'))
            if frequency<=pd.Timedelta(0): raise ValueError('Frequency must be positive')
            ordered=utc.unique().sort_values(); differences=ordered[1:]-ordered[:-1]
            gaps=np.flatnonzero(differences>frequency)
            report['gaps']=[{'after':str(ordered[i]),'before':str(ordered[i+1]),
                            'missing_slots':int(differences[i]/frequency)-1} for i in gaps[:1000]]
            if len(differences) and np.any(differences.asi8 % frequency.value):
                issue('OFF_GRID_TIMESTAMPS',severity='error',count=int(np.sum(differences.asi8%frequency.value!=0)))
            calendar=config.get('calendar')
            if calendar:
                expected=expected_grid(ordered,frequency,calendar); absent=expected.difference(ordered)
                unexpected=ordered.difference(expected)
                fraction=len(absent)/max(1,len(expected))
                if len(absent): issue('MISSING_TRADING_BARS',count=len(absent),
                    severity='error' if fraction>float(config.get('max_missing_fraction',.01)) else 'warning',detail=f'fraction={fraction:.6g}')
                if len(unexpected): issue('OUTSIDE_CALENDAR',count=len(unexpected))
                expected_daily=pd.Series(1,index=expected.tz_convert(calendar['timezone'])).resample('D').sum()
                actual_daily=pd.Series(1,index=ordered.intersection(expected).tz_convert(calendar['timezone'])).resample('D').sum()
                report['coverage']['sessions']=[{'date':str(d.date()),'expected':int(n),'observed':int(actual_daily.get(d,0))}
                    for d,n in expected_daily.items() if n]
                report['missing_timestamps']=[str(t) for t in absent[:1000]]
                report['calendar_closed_slots']=max(0,int((ordered[-1]-ordered[0])/frequency)+1-len(expected))
            else:
                issue('CALENDAR_UNKNOWN',count=1,detail='Gaps are unclassified; closures/holidays cannot be distinguished')
            for name,fmt in [('day','%Y-%m-%d'),('month','%Y-%m'),('year','%Y')]:
                report['coverage'][name]=pd.Series(utc.strftime(fmt)).value_counts().sort_index().astype(int).to_dict()
            for name,session in config.get('sessions',{}).items():
                loc=utc.tz_convert(session['timezone']); times=loc.strftime('%H:%M')
                report['coverage'][name]=int(((times>=session['start'])&(times<session['end'])).sum())
    if not missing:
        prices=frame[['Open','High','Low','Close']].apply(pd.to_numeric,errors='coerce')
        invalid=~np.isfinite(prices).all(axis=1)|(prices<=0).any(axis=1)
        if invalid.any(): issue('INVALID_PRICE',invalid,'error')
        bad=(prices.High<prices[['Open','Close','Low']].max(axis=1))|(prices.Low>prices[['Open','Close','High']].min(axis=1))
        if bad.any(): issue('INVALID_OHLC',bad,'error')
        returns=prices.Close.pct_change(fill_method=None).replace([np.inf,-np.inf],np.nan)
        median=returns.median(); mad=(returns-median).abs().median()
        extreme=(returns-median).abs()>max(float(config.get('min_jump_return',.01)),float(config.get('mad_multiplier',12))*1.4826*(mad if np.isfinite(mad) else 0))
        if extreme.any(): issue('EXTREME_RETURN_REVIEW',extreme,detail='May be news, rollover or error; not automatically invalid')
        vol=returns.rolling(30,min_periods=30).std(); abnormal=vol>vol.quantile(.999)
        if abnormal.any(): issue('VOLATILITY_REVIEW',abnormal)
        frozen=prices.Close.diff().eq(0).rolling(int(config.get('frozen_bars',30))).sum().ge(int(config.get('frozen_bars',30)))
        if frozen.any(): issue('FROZEN_PRICE_REVIEW',frozen)
    for column in ('Volume','TickVolume','RealVolume','Spread'):
        if column in frame:
            values=pd.to_numeric(frame[column],errors='coerce'); bad=~np.isfinite(values)|(values<0)
            required=column=='Spread' or requirements.get('volume') or requirements.get('real_volume') or requirements.get('order_flow')
            if bad.any(): issue('INVALID_'+column.upper(),bad,'error' if required else 'warning',detail='Unused optional volume does not invalidate an OHLC-only hypothesis')
            if 'Volume' in column:
                zeros=values.eq(0).rolling(30,min_periods=30).sum().eq(30)
                if zeros.any(): issue('ZERO_VOLUME_REVIEW',zeros)
    metadata=config.get('instrument',{}); report['instrument']=metadata
    for field in ('symbol','type','tick_size','tick_value','volume_kind','rollover_policy','bid_ask_provenance'):
        if not metadata.get(field): issue('UNKNOWN_'+field.upper(),count=1)
    for field in ('tick_size','tick_value'):
        if field in metadata and (not np.isfinite(float(metadata[field])) or float(metadata[field])<=0):
            issue('INVALID_'+field.upper(),severity='error',count=1)
    for column in ('Contract','source'):
        if column in frame:
            switches=frame[column].ne(frame[column].shift())&frame[column].shift().notna()
            if switches.any(): issue('CONTRACT_SWITCH_REVIEW',switches,detail='No rollover adjustment applied')
    if {'Bid','Ask'}<=set(frame):
        bad=~np.isfinite(frame[['Bid','Ask']]).all(axis=1)|(frame.Ask<frame.Bid)|(frame.Bid<=0)
        if bad.any(): issue('INVALID_BID_ASK',bad,'error')
    if requirements.get('volume') and not {'Volume','TickVolume','RealVolume'}.intersection(frame):
        issue('VOLUME_REQUIRED',severity='error',count=1)
    if requirements.get('real_volume') and (metadata.get('volume_kind')!='real' or not {'Volume','RealVolume'}.intersection(frame)):
        issue('REAL_VOLUME_REQUIRED',severity='error',count=1)
    if requirements.get('order_flow'): issue('ORDER_FLOW_UNAVAILABLE',severity='error',count=1,detail='M1 OHLCV does not contain signed trades or order book')
    if requirements.get('bid_ask') and not ({'Bid','Ask'}<=set(frame) and metadata.get('bid_ask_provenance')):
        issue('BID_ASK_REQUIRED',severity='error',count=1)
    for field in ('commission_roundtrip','spread_points','slippage_points','point_value'):
        value=config.get('costs',{}).get(field)
        if value is None: issue('UNKNOWN_COST_'+field.upper(),count=1)
        elif not np.isfinite(float(value)) or float(value)<0 or (field=='point_value' and float(value)==0):
            issue('INVALID_COST_'+field.upper(),severity='error',count=1)
    report['status']='FAIL' if any(a['severity']=='error' for a in report['anomalies']) else ('PASS_WITH_WARNINGS' if report['anomalies'] else 'PASS')
    report['limitations']=['M1 does not establish executable fills, queue position or liquidity.',
        'Calendar supplied by configuration, not independently certified. Boundary sessions may be partial.',
        'Anomaly details capped at 100 rows / 1000 gaps; counts cover the complete supplied frame.']
    report['recommendations']=['Resolve critical errors at source; retain originals and record any transformation.',
        'Verify timezone, contract/rollover and volume provenance before interpreting anomalies.']
    report['audit_id']=hashlib.sha256(json.dumps([VERSION,report['dataset_sha256'],config,requirements],sort_keys=True).encode()).hexdigest()
    return report


def markdown(report):
    return '# Data Auditor\n\n'+report['status']+'\n\n```json\n'+json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+'\n```\n'
