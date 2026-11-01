"""Regresiones V2.7: horarios declarados, M1, persistencia y validación anual."""
import io
import numpy as np
import pandas as pd
import pytest
import core
import walkforward
from engine import BASE_SPECS, FAMILIES
from funding_profiles import apply_profile


def mt5_bytes(days=3, interval='1min'):
    idx=pd.date_range('2022-01-03 09:30',periods=400,freq=interval)
    lines=['<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>']
    for i,d in enumerate(idx):
        o=100+i*.01
        lines.append(f'{d:%Y.%m.%d}\t{d:%H:%M:%S}\t{o:.2f}\t{o+.3:.2f}\t{o-.3:.2f}\t{o+.1:.2f}\t12\t4\t2')
    return '\n'.join(lines).encode()


def test_mt5_tsv_m1_and_explicit_timezone():
    df=core.normalize_data(core.read_ohlc_csv(mt5_bytes()),source_timezone='America/New_York')
    assert len(df)==400
    assert df.index.tz is not None
    assert str(df.index[0])=='2022-01-03 14:30:00+00:00'
    assert 'Spread' in df
    assert abs(df.index.to_series().diff().dt.total_seconds().quantile(.1)/60-1)<1e-6
    assert len(core.resample_ohlc(df,5))==80
    with pytest.raises(ValueError,match='No se puede crear M1'):
        core.resample_ohlc(core.resample_ohlc(df,5),1)


def test_catalogue_saved_across_restart(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DATA',tmp_path/'data')
    monkeypatch.setattr(core,'BASE',tmp_path)
    core.DATA.mkdir()
    first,df=core.save_uploaded_csv(mt5_bytes(),source_timezone='UTC',name='2022_M1_MT5')
    assert first.is_file()
    assert core.get_datasets()[first.name]['rows']==400
    core.save_preferences({'chosen_dataset':first.name,'model':'gemini','GEMINI_API_KEY':'never-persist'})
    assert core.get_preferences()['chosen_dataset']==first.name
    assert 'GEMINI_API_KEY' not in core.get_preferences()
    second,_=core.save_uploaded_csv(mt5_bytes(),source_timezone='UTC',name='mismo historial')
    assert second==first


def test_expanding_and_rolling_annual_windows_do_not_overlap():
    idx=[]
    for d in pd.bdate_range('2021-01-04',periods=260*5):
        idx.extend(pd.date_range(str(d.date())+' 09:30',periods=26,freq='15min',tz='America/New_York'))
    index=pd.DatetimeIndex(idx).tz_convert('UTC')
    close=20000+np.linspace(0,500,len(index))
    df=pd.DataFrame({'Open':close,'High':close+1,'Low':close-1,'Close':close},index=index)
    # Los días business sintéticos cubren 2025-2029.
    years=np.unique(df.index.year)
    a,b,t=int(years[0]),int(years[1]),int(years[2])
    for style in ('expanding','rolling'):
        folds=walkforward.annual_folds(df,a,b,t,max_folds=2,window=style)
        assert len(folds)==2
        assert all(df.index[train].max()<df.index[test].min() for train,test,_ in folds)
        if style=='rolling':
            assert folds[1][2]['train_years']==f'{a+1}-{t}'
        else:
            assert folds[1][2]['train_years']==f'{a}-{t}'


def test_minimum_profit_factor_gate_is_non_negotiable():
    def outcome(pf,pnl=100):
        return {'summary':{'total_pnl_usd':pnl,'trades':100,'profit_factor':pf,
                           'max_drawdown_pct':-1.1,'status':'PERIODO_FINALIZADO'}}
    assert not walkforward._train_score(outcome(1.19),outcome(1.8),30)[1]
    assert not walkforward._train_score(outcome(1.5),outcome(1.19),30)[1]
    assert walkforward._train_score(outcome(1.25),outcome(1.22),30)[1]
    assert not walkforward._train_score(outcome(None),outcome(1.5),30)[1]
    assert not walkforward._train_score(outcome(1.5),outcome(1.5),30,max_dd_pct=1.0)[1]


def test_one_day_of_m1_is_not_a_valid_full_year():
    idx=pd.date_range('2021-06-01 09:30',periods=500,freq='1min',tz='UTC')
    close=np.linspace(120,130,500)
    df=pd.DataFrame({'Open':close,'High':close+1,'Low':close-1,'Close':close},index=idx)
    assert walkforward.annual_folds(df,2021,2021,2022,max_folds=2)==[]
