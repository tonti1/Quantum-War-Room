"""Durable operation boundaries. Unknown external outcomes fail closed."""
import json
import time
import random
from core import connect


class InvalidProposal(ValueError):
    """A response was received, but failed the audited proposal schema."""
    def __init__(self,message,diagnostic=None):
        self.diagnostic=diagnostic or {}
        super().__init__(message)


class ProposalNotSent(InterruptedError):
    """Cancellation inside the local quota wait, before provider dispatch."""


class ProviderResponseError(RuntimeError):
    """An explicit HTTP error response, without private provider error text."""
    def __init__(self,code,*,minute_quota=False):
        self.code=int(code)
        self.minute_quota=bool(minute_quota)
        super().__init__(f'Gemini HTTP {self.code}')


def claim_recovery(cid,job_id,limit=2):
    """Persistent retry budget, never reset by process restarts."""
    operation='recovery:'+job_id
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation=?',(cid,operation)).fetchone()
        used=json.loads(row[0])['used'] if row else 0
        if used>=limit:return False
        db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?) ON CONFLICT(scope,operation) DO UPDATE SET result_json=excluded.result_json',
                   (cid,operation,json.dumps({'used':used+1}),time.time()))
    return True


def finish_cycle(cid, job_id):
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        operation='cycle:'+job_id
        if db.execute('SELECT 1 FROM durable_checkpoints WHERE scope=? AND operation=?',(cid,operation)).fetchone():
            return False
        job=db.execute('SELECT status,requests FROM jobs WHERE id=?',(job_id,)).fetchone()
        campaign=db.execute('SELECT current_job_id FROM autonomous_campaigns WHERE id=?',(cid,)).fetchone()
        if not job or job['status']!='COMPLETADO' or not campaign or campaign[0]!=job_id:
            raise ValueError('Invalid cycle checkpoint')
        db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?)',
                   (cid,operation,json.dumps({'job_id':job_id,'requests':job['requests']}),time.time()))
        db.execute("UPDATE autonomous_campaigns SET cycles=cycles+1,api_requests=api_requests+?,current_job_id='',updated=? WHERE id=?",
                   (job['requests'],time.time(),cid))
    return True


def proposal_state(job_id, attempt):
    with connect() as db:
        row=db.execute('SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation=?',
                       (job_id,'proposal:'+str(attempt))).fetchone()
    return json.loads(row[0]) if row else None


def durable_proposal(job_id, attempt, callback):
    operation='proposal:'+str(attempt)
    from core import get_job
    job=get_job(job_id) or {}
    cfg=json.loads(job.get('config','{}'))
    maximum=max(1,min(3,int(cfg.get('gemini_max_attempts',3))))
    previous=proposal_state(job_id,attempt) or {}
    while previous.get('state')=='retryable' and time.time()<previous.get('not_before',0):
        import os
        if (get_job(job_id) or {}).get('stop_requested') or time.monotonic()>=float(os.environ.get('QWR_JOB_DEADLINE','inf')):
            raise ProposalNotSent('Retry wait interrupted before dispatch')
        time.sleep(min(1.,max(.01,previous['not_before']-time.time())))
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation=?',(job_id,operation)).fetchone()
        if row:
            previous=json.loads(row[0])
            if previous['state']=='completed':return previous['specs']
            if previous['state']=='rejected':raise InvalidProposal(previous['reason'],previous.get('diagnostic'))
            if previous['state']=='failed':raise RuntimeError('Gemini explicit failure; retry budget exhausted or non-retryable response')
            if previous['state']!='retryable':
                raise RuntimeError('Gemini outcome unknown: refusing automatic resend; manual reconciliation required')
        sends=int(previous.get('sends',0))
        if sends>=maximum:raise RuntimeError('Gemini retry budget exhausted')
        db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?) ON CONFLICT(scope,operation) DO UPDATE SET result_json=excluded.result_json',
                   (job_id,operation,json.dumps({'state':'started','sends':sends+1}),time.time()))
    try:
        specs=callback()
    except Exception as exc:
        if isinstance(exc,InvalidProposal):
            with connect() as db:
                db.execute('UPDATE durable_checkpoints SET result_json=? WHERE scope=? AND operation=?',
                           (json.dumps({'state':'rejected','sends':sends+1,'reason':str(exc)[:1200],
                                        'diagnostic':exc.diagnostic}),job_id,operation))
        # Only an explicit provider rejection is safe to retry automatically.
        elif isinstance(exc,(ProposalNotSent,ProviderResponseError)):
            sent=not isinstance(exc,ProposalNotSent)
            used=sends+int(sent)
            code=getattr(exc,'code',None)
            retryable=not sent or (code in (429,503) and used<maximum)
            delay=min(60.,2.**max(1,used))+random.uniform(0,1) if sent and retryable else 0.
            with connect() as db:
                db.execute('UPDATE durable_checkpoints SET result_json=? WHERE scope=? AND operation=?',
                           (json.dumps({'state':'retryable' if retryable else 'failed','sends':used,
                                        'http_status':code,'not_before':time.time()+delay}),job_id,operation))
        raise
    with connect() as db:
        db.execute('UPDATE durable_checkpoints SET result_json=? WHERE scope=? AND operation=?',
                   (json.dumps({'state':'completed','sends':sends+1,'specs':specs}),job_id,operation))
    return specs
