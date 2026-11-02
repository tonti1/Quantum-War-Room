"""Durable operation boundaries. Unknown external outcomes fail closed."""
import json
import time
from core import connect


class InvalidProposal(ValueError):
    """A response was received, but failed the audited proposal schema."""


class ProposalNotSent(InterruptedError):
    """Cancellation inside the local quota wait, before provider dispatch."""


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
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation=?',(job_id,operation)).fetchone()
        if row:
            previous=json.loads(row[0])
            if previous['state']=='completed':return previous['specs']
            if previous['state']=='rejected':raise InvalidProposal(previous['reason'])
            if previous['state']!='retryable':
                raise RuntimeError('Gemini outcome unknown: refusing automatic resend; manual reconciliation required')
        db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?) ON CONFLICT(scope,operation) DO UPDATE SET result_json=excluded.result_json',
                   (job_id,operation,json.dumps({'state':'started'}),time.time()))
    try:
        specs=callback()
    except Exception as exc:
        if isinstance(exc,InvalidProposal):
            with connect() as db:
                db.execute('UPDATE durable_checkpoints SET result_json=? WHERE scope=? AND operation=?',
                           (json.dumps({'state':'rejected','reason':str(exc)[:1200]}),job_id,operation))
        # Only an explicit provider rejection is safe to retry automatically.
        elif isinstance(exc,ProposalNotSent) or '429' in str(exc):
            with connect() as db:
                db.execute('UPDATE durable_checkpoints SET result_json=? WHERE scope=? AND operation=?',
                           (json.dumps({'state':'retryable'}),job_id,operation))
        raise
    with connect() as db:
        db.execute('UPDATE durable_checkpoints SET result_json=? WHERE scope=? AND operation=?',
                   (json.dumps({'state':'completed','specs':specs}),job_id,operation))
    return specs
