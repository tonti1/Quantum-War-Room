"""Preregistered research allocation. Never reads validation outcomes or holdout."""
import hashlib
import json
import math
import time
import core

KINDS=('documented','adaptation','original')
FACTORS=('scientific_quality','falsifiability','data_availability','mechanism',
         'execution_feasibility','compute_feasibility','train_evidence','novelty','overfit_control')


def plan(cfg):
    total=cfg.get('scientific_max_hypotheses',20)
    weights=cfg.get('research_allocation',[60,25,15])
    if type(total) is not int or not 1<=total<=100:raise ValueError('Invalid research budget')
    if (not isinstance(weights,list) or len(weights)!=3 or
        any(type(x) not in (int,float) or not math.isfinite(x) or x<0 for x in weights) or
        not math.isfinite(sum(weights)) or sum(weights)<=0):
        raise ValueError('Invalid research allocation')
    raw=[total*x/sum(weights) for x in weights]
    counts=[int(x) for x in raw]
    for i in sorted(range(3),key=lambda i:(-(raw[i]-counts[i]),i))[:total-sum(counts)]:counts[i]+=1
    questions=cfg.get('research_questions',[])
    if not isinstance(questions,list) or len(questions)>100:raise ValueError('Invalid research questions')
    queues={k:[] for k in KINDS};seen=set()
    for item in questions:
        if not isinstance(item,dict) or set(item)!={'kind','question','ratings'}:raise ValueError('Invalid queue entry')
        kind=item['kind'];question=item['question'];ratings=item['ratings']
        if kind not in KINDS or not isinstance(question,str) or not 10<=len(question)<=1000:raise ValueError('Invalid research question')
        canonical=' '.join(question.lower().split())
        if canonical in seen:raise ValueError('Duplicate research question')
        seen.add(canonical)
        if not isinstance(ratings,dict) or set(ratings)-set(FACTORS):raise ValueError('Unknown priority factor')
        score=0
        for value in ratings.values():
            if (not isinstance(value,dict) or set(value)!={'score','evidence'} or
                type(value['score']) is not int or not 0<=value['score']<=5 or
                not isinstance(value['evidence'],str) or not 1<=len(value['evidence'])<=1000):
                raise ValueError('Priority scores require explicit TRAIN/pre-experiment evidence')
            score+=value['score']
        queues[kind].append({**item,'priority_score':score})
    for queue in queues.values():queue.sort(key=lambda item:(-item['priority_score'],item['question']))
    source_ids=cfg.get('scientific_source_ids',[])
    if not isinstance(source_ids,list) or len(source_ids)>3:raise ValueError('Select at most three reviewed sources')
    source_scores={}
    if source_ids:
        from paper_evidence import evidence
        source_scores={r['source_id']:r.get('scientific_assessment',{}).get('score',0) for r in evidence(source_ids)}
    ranked_sources=sorted(source_scores,key=lambda s:(-source_scores[s],s))
    used=[0,0,0];tasks=[];original=0
    for n in range(total):
        i=max((i for i in range(3) if used[i]<counts[i]),key=lambda i:((n+1)*counts[i]/total-used[i],-i))
        kind=KINDS[i];number=used[i];used[i]+=1
        task=queues[kind][number] if number<len(queues[kind]) else {
            'kind':kind,'question':{'documented':'Examine a documented mechanism in selected reviewed passages; do not claim replication.',
                'adaptation':'State a falsifiable NQ adaptation and all differences from selected reviewed passages.',
                'original':'Propose a distinct falsifiable mechanism using permitted TRAIN memory.'}[kind],
            'ratings':{},'priority_score':0}
        lab=('A' if original%2==0 else 'B') if kind=='original' else 'C'
        if kind=='original':original+=1
        sources=[ranked_sources[number%len(ranked_sources)]] if ranked_sources and kind!='original' else []
        tasks.append({**task,'laboratory':lab,'index':n,'source_ids':sources,
                      'academic_priority':source_scores[sources[0]] if sources else 0,
                      'evidence_scope':'TRAIN_OR_PREREGISTERED_ONLY'})
    return {'version':1,'policy':'ROBUST_EDGE_FIRST','weights':weights,'counts':dict(zip(KINDS,counts)),
            'source_ids':source_ids,'source_scores':source_scores,'tasks':tasks}


def claim(cfg,dataset_hash,job,attempt):
    """Atomic, immutable dataset plan and idempotent assignment per job/attempt."""
    specification=plan(cfg);encoded=json.dumps(specification,sort_keys=True)
    scope='v5-research-plan:'+dataset_hash;operation='claim:'+job+':'+str(attempt)
    with core.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        previous=db.execute('SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation=?',(scope,'plan')).fetchone()
        if previous and previous[0]!=encoded:raise RuntimeError('Research plan changed for this dataset; intervention required')
        if not previous:db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?)',(scope,'plan',encoded,time.time()))
        existing=db.execute('SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation=?',(scope,operation)).fetchone()
        if existing:return json.loads(existing[0])
        count=db.execute("SELECT count(*) FROM durable_checkpoints WHERE scope=? AND operation LIKE 'claim:%'",(scope,)).fetchone()[0]
        if count>=len(specification['tasks']):raise ValueError('Preregistered research allocation exhausted')
        task={**specification['tasks'][count],'plan_sha256':hashlib.sha256(encoded.encode()).hexdigest()}
        db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?)',(scope,operation,json.dumps(task),time.time()))
    return task
