"""One preregistered NQ M1 experiment. No Gemini, optimization or live trading."""
import os
os.environ['QWR_OFFLINE']='1'
import argparse
import copy
import json
from pathlib import Path
import numpy as np
import pandas as pd
import core
from temporal_split import futures_session_dates,split_by_sessions
from research_registry import file_sha256,write_data_snapshot,upsert_candidate,record_v4_forward
from discovery_v4 import scientific_demo_specs,memory,remember,gates
from scientific_research import preregister,uncertainty,finish
from lab_runtime import job_context,exclusive_run
from engine import backtest
from experiment_archive import versions,export_bundle,replay,clean
from walkforward import chronological_folds


def prepare(source,destination):
    """Inspect timestamps only globally; price audit restricted to original TRAIN."""
    source=Path(source).resolve();destination=Path(destination).resolve()
    destination.mkdir(parents=True,exist_ok=False)
    original_hash=file_sha256(source)
    raw_dates=pd.read_csv(source,usecols=['datetime'])['datetime']
    if not raw_dates.astype(str).str.contains(r'(?:Z|[+-]\d{2}:?\d{2})$',regex=True).all():raise ValueError('Explicit timezone required')
    index=pd.DatetimeIndex(pd.to_datetime(raw_dates,format='mixed',utc=True))
    if not index.is_unique or not index.is_monotonic_increasing or index.hasnans:raise ValueError('Invalid timestamps')
    dates=futures_session_dates(index);days=np.unique(dates)
    original_holdout=int(len(days)*.8);original_train=int(original_holdout*.6)
    if original_train<10:raise ValueError('Insufficient original training sessions')
    rows=int(np.searchsorted(dates,days[original_train]))
    raw=pd.read_csv(source,nrows=rows)
    prices=raw[['open','high','low','close']].apply(pd.to_numeric,errors='raise')
    if not np.isfinite(prices.to_numpy()).all():raise ValueError('Nonfinite OHLC')
    frame=core.normalize_data(raw)
    if len(frame)!=rows:raise ValueError('Normalization removed rows; review quality before research')
    delta=frame.index.to_series().diff().dt.total_seconds().dropna()
    if not (delta>0).all() or float(delta.quantile(.1))!=60:raise ValueError('Expected ordered M1 data')
    path=destination/'training_prefix.csv';frame.to_csv(path,index_label='datetime')
    audit={'source_name':source.name,'source_sha256':original_hash,'timestamp_rows':len(index),
           'first_timestamp':str(index[0]),'last_timestamp':str(index[-1]),'original_sessions':len(days),
           'original_holdout_start_session':str(days[original_holdout]),'original_train_sessions':original_train,
           'price_rows_audited':rows,'price_start':str(frame.index[0]),'price_end':str(frame.index[-1]),
           'duplicate_timestamps':0,'nonfinite_ohlc':0,'invalid_ohlc':0,'gaps_over_one_minute':int((delta>60).sum()),
           'largest_gap_minutes':float(delta.max()/60),'prefix_sha256':file_sha256(path),
           'scope':'ONLY_ORIGINAL_TRAIN_PRICES; remaining timestamps only; no imputation',
           'limitations':['continuous-contract rolls and vendor provenance not independently verified',
                          'gaps include closures; missing exchange sessions not classified',
                          'prior research exposure unknown; no independent OOS claim']}
    if file_sha256(source)!=original_hash:raise ValueError('Original changed during preparation')
    (destination/'quality.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
    return audit


def run(destination):
    destination=Path(destination).resolve();quality=json.loads((destination/'quality.json').read_text())
    source=destination/'training_prefix.csv'
    if file_sha256(source)!=quality['prefix_sha256']:raise ValueError('Archived prefix altered')
    core.DB=destination/'experiment.db';core.REPORTS=destination;core.DATA=destination
    core.initialize()
    with exclusive_run('experiment','nq-m1-fixed'):
        cfg={**core.DEFAULTS,'scientific_v41':True,'scientific_v42':True,'v4_pipeline':True,
             'scientific_max_hypotheses':1,'max_drawdown_strategy_pct':4.,'min_profit_factor':1.20,
             'min_trades_per_strategy':30,'max_requests':0,'max_attempts':1,'seed':42,
             'point_value_per_lot':20.,'lot_step':1.,'max_lots':1.,'risk_per_trade_usd':125.,
             'spread_points':.25,'slippage_points':.25,'commission_roundtrip_usd_per_lot':5.,
             'tick_size_points':.25,'max_loss_pct':4.,'respect_risk_headroom':True,
             'execution_mode':'legacy_cost','hold_bars':8,'research_laboratory':'A',
             'experiment_protocol':{'hypotheses':1,'backtests_max':10,'optimization':False,
                 'folds':2,'train_sessions':80,'test_sessions':60,'embargo_sessions':1,
                 'sensitivity_thresholds':[.24,.36],'original_source_sha256':quality['source_sha256']}}
        specs=scientific_demo_specs(1,'trend',[])
        hypothesis=specs['_scientific_hypotheses']['trend']
        hypothesis['frequency']='M1; coefficients from causal rolling data, fills at next open.'
        protocol={'config':cfg,'specs':specs,'code':versions()}
        previous=memory('fixed-nq','protocol')
        if previous and previous!=protocol:raise ValueError('Protocol or code changed; do not resume or reset this experiment')
        remember('fixed-nq','protocol',protocol)
        record=memory('fixed-nq','job')
        job=record['id'] if record else core.new_job(source,cfg,'NO_API_FIXED_HYPOTHESIS')
        remember('fixed-nq','job',{'id':job})
        frame=core.load_data(source);pivot,meta=split_by_sessions(frame)
        meta.update(original_source_quality=quality,experiment_scope='EXPLORATORY_FIXED_PARAMETERS')
        write_data_snapshot(job,source,frame,pivot,meta,1.)
        development=frame.iloc[:pivot]
        folds=chronological_folds(development,min_train_sessions=80,test_sessions=60,embargo_sessions=1,max_folds=2)
        if len(folds)!=2:raise ValueError('Two complete predefined folds required')
        contract=preregister(job,1,hypothesis,specs['trend']['formula'],cfg,quality['prefix_sha256'],specs['trend'])
        evidence=[];train_reasons=[];forward_reasons=[]
        with job_context(job):
            os.environ['QWR_CURRENT_ATTEMPT']='1'
            for number,(train,test,info) in enumerate(folds,1):
                for phase,indices in (('TRAIN',train),('WALK_FORWARD',test)):
                    for cost in (1,2):
                        label=f'{number}_{phase}_cost{cost}'
                        os.environ['QWR_BACKTEST_STAGE']='Fixed NQ '+label
                        effective={**cfg,'scientific_contract':contract,**{key:cfg[key]*cost for key in
                            ('spread_points','slippage_points','commission_roundtrip_usd_per_lot')}}
                        evaluated=clean(backtest(development.iloc[indices],specs,effective,active_families=('trend',)))
                        rejected=gates(evaluated['summary'],cfg)
                        inference=uncertainty([d['pnl'] for d in evaluated['daily']],contract['criteria'],42)
                        if not inference['passed']:rejected.append(inference.get('reason','uncertainty_or_multiplicity_not_passed'))
                        (train_reasons if phase=='TRAIN' else forward_reasons).extend(rejected)
                        for field in ('trades','daily'):pd.DataFrame(evaluated[field]).to_csv(destination/(label+'_'+field+'.csv'),index=False)
                        explicit_cost=sum(float(t['lots'])*20*cost for t in evaluated['trades'])
                        evidence.append({'fold':number,'phase':phase,'cost':cost,'window':info,'summary':evaluated['summary'],
                                         'explicit_cost_usd':explicit_cost,'uncertainty':inference,'reasons':rejected})
            sensitivity=[]
            for threshold in (.24,.36):
                variant=copy.deepcopy(specs);variant['trend']['formula']['threshold']=threshold
                os.environ['QWR_BACKTEST_STAGE']='Fixed NQ TRAIN sensitivity '+str(threshold)
                evaluated=clean(backtest(development.iloc[folds[0][0]],variant,{**cfg,'scientific_contract':contract},active_families=('trend',)))
                rejected=gates(evaluated['summary'],cfg)
                sensitivity.append({'threshold':threshold,'summary':evaluated['summary'],'reasons':rejected})
                if rejected:train_reasons.append('parameter_instability')
        assessment={'approved_train':not train_reasons,'reasons':sorted(set(train_reasons)),
                    'base':evidence[0]['summary'],'stress':evidence[1]['summary'],'hypothesis':hypothesis,'windows':evidence,
                    'sensitivity':sensitivity,'scientific_contract':contract}
        candidate=upsert_candidate(job,1,'trend',specs['trend'],assessment,cfg,'Laboratory A: fixed NQ M1; no parameter selection')
        reasons=sorted(set(train_reasons+forward_reasons))
        verdict={'state':'OOS_RECHAZADA' if reasons else 'OOS_FAVORABLE_NO_CERTIFICADA',
                 'reasons':reasons,'windows':evidence,'scope':'EXPLORATORY_FORWARD_INSIDE_ORIGINAL_TRAIN_NOT_INDEPENDENT_OOS'}
        record_v4_forward(candidate,job,1,verdict)
        if memory('fixed-nq','finished') is None:
            finish(job,1,contract,assessment);remember('fixed-nq','finished',{'candidate':candidate})
        core.update_job(job,status='COMPLETADO',attempts=1,progress=100)
        with core.connect() as db:ids=[r[0] for r in db.execute('SELECT experiment_id FROM experiment_manifests ORDER BY created')]
        bundle=destination/'replay_bundle'
        manifest=bundle/'manifest.json' if bundle.exists() else export_bundle(core.DB,ids[0],bundle)
        reproduced=replay(manifest)
        result={'job':job,'candidate':candidate,'quality':quality,'config':cfg,'hypothesis':hypothesis,'formula':specs['trend']['formula'],
                'evidence':evidence,'sensitivity':sensitivity,'verdict':verdict,'experiments':ids,
                'replay':reproduced,'api_calls':0,'original_holdout_evaluated':False}
        (destination/'results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        lines=['# NQ M1: experimento matemático fijo','',
               'Una hipótesis prerregistrada; cero optimización y cero llamadas Gemini. Holdout original sellado.',
               'Forward exploratorio dentro del antiguo TRAIN; exposición histórica previa desconocida.',
               'Costos asumidos, no calibrados con ejecuciones: spread 0.25 puntos, slippage 0.25 por lado, comisión $5 RT; $20 por contrato RT base, $40 estrés.',
               'NQ supuesto: $20/punto, contratos enteros, máximo uno; riesgo objetivo $125, cuenta $100000. Modelo de barras, no ticks.',
               '', '| Fold | Fase | Costos | Operaciones | PF neto | PnL neto USD | DD % | Costo explícito USD |',
               '|---|---|---|---|---|---|---|---|']
        for row in evidence:
            s=row['summary'];lines.append(f"| {row['fold']} | {row['phase']} | x{row['cost']} | {s['trades']} | {s['profit_factor']} | {s['total_pnl_usd']} | {s['max_drawdown_pct']} | {row['explicit_cost_usd']} |")
        lines+=['','## Veredicto',verdict['state'],', '.join(reasons),
                '', 'Sensibilidad, incertidumbre, auditoría, fórmula y configuración exacta: results.json.',
                'Operaciones y resultados diarios: CSV por fold/costo. Manifiestos íntegros: experiment.db; primer replay: replay_bundle/.',
                'No sumar PnL de ventanas TRAIN solapadas; cada backtest reinicia capital. No certifica rentabilidad ni FundingPips.']
        (destination/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
        return result


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path);parser.add_argument('--workspace',type=Path,required=True)
    parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    if not args.resume:
        if args.source is None:parser.error('--source required for a new experiment')
        prepare(args.source,args.workspace)
    result=run(args.workspace)
    print(json.dumps({'job':result['job'],'verdict':result['verdict']['state'],'backtests':len(result['experiments']),'replay':result['replay'],'api_calls':0}))
