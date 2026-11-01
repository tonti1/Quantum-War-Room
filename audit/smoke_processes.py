"""Real subprocess smoke checks in an isolated copy, no credentials/network API."""
from pathlib import Path
import json
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

root=Path(__file__).resolve().parents[1]
lab=root/'audit'/('smoke_lab_'+str(time.time_ns()))
lab.mkdir()
for src in root.glob('*.py'):
    shutil.copy2(src,lab/src.name)
bootstrap='''
import json
import numpy as np
import pandas as pd
import core, worker, autonomous_campaign as campaign
core.initialize()
idx=pd.date_range('2025-01-01',periods=1500,freq='15min',tz='UTC')
x=20000+np.cumsum(np.random.default_rng(12).normal(0,2,len(idx)))
src=core.DATA/'synthetic.csv'
pd.DataFrame({'Open':x,'High':x+3,'Low':x-3,'Close':x},index=idx).to_csv(src,index_label='datetime')
worker.gemini_propose=lambda *a,**k: worker.BASE_SPECS
cid=campaign.new_campaign(src,{**core.DEFAULTS,'mc_runs':10},'mock',max_cycles=1,batch_attempts=1)
campaign.run(cid)
s=campaign.get(cid)
assert s['cycles']==1 and s['status']=='PAUSADA',s
assert core.get_jobs()[0]['status']=='COMPLETADO'
print(json.dumps({'cycles':s['cycles'],'status':s['status'],'backtests':core.get_backtest_counters()['total'],'api_requests':s['api_requests']}))
'''
flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
result=subprocess.run([sys.executable,'-c',bootstrap],cwd=lab,capture_output=True,text=True,timeout=120,creationflags=flags)
if result.returncode:
    raise RuntimeError(result.stderr)
supervisor=json.loads(result.stdout.strip().splitlines()[-1])
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    port=sock.getsockname()[1]
with (lab/'streamlit.log').open('w',encoding='utf-8') as log:
    server=subprocess.Popen([sys.executable,'-m','streamlit','run','app.py','--server.headless=true',
        '--server.address=127.0.0.1',f'--server.port={port}','--browser.gatherUsageStats=false'],
        cwd=lab,stdout=log,stderr=subprocess.STDOUT,creationflags=flags)
    try:
        deadline=time.monotonic()+30
        health=None
        while time.monotonic()<deadline:
            if server.poll() is not None:raise RuntimeError('Streamlit exited before health check')
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/_stcore/health',timeout=1) as response:
                    health=response.read().decode()
                if health=='ok':break
            except (OSError,TimeoutError):
                time.sleep(.25)
        assert health=='ok',health
    finally:
        server.terminate()
        server.wait(timeout=15)
report={'supervisor_subprocess':supervisor,'streamlit_http_health':health,'isolation':str(lab)}
(root/'audit/process-smoke.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report))
