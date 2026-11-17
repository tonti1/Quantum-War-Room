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
    searches=cfg.get('academic_searches',[])
    if not isinstance(searches,list) or len(searches)>3:raise ValueError('Academic search budget is at most three preregistered queries')
    for query in searches:
        if (not isinstance(query,dict) or set(query)!={'provider','query','full_text'} or
            query['provider'] not in ('ssrn','arxiv','doi','openalex') or
            not isinstance(query['query'],str) or not 3<=len(query['query'].strip())<=160 or
            type(query['full_text']) is not bool or query['full_text'] and query['provider']!='arxiv'):
            raise ValueError('Invalid bounded academic query; automatic full text is restricted to arXiv')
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
    candidates=cfg.get('scientific_candidate_source_ids',[])
    if not isinstance(candidates,list) or len(candidates)>3:raise ValueError('Select at most three candidate texts')
    if candidates:
        from paper_evidence import get
        for identifier in candidates:
            get(identifier)
            source_scores.setdefault(identifier,0)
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
            'source_ids':source_ids,'candidate_source_ids':candidates,'source_scores':source_scores,
            'academic_searches':searches,'tasks':tasks}


def claim(cfg,dataset_hash,job,attempt):
    """Atomic, immutable dataset plan and idempotent assignment per job/attempt."""
    specification=plan(cfg);encoded=json.dumps(specification,sort_keys=True)
    scope='v5-research-plan:'+dataset_hash;operation='claim:'+job+':'+str(attempt)
    with core.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        previous=db.execute('SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation=?',(scope,'plan')).fetchone()
        if previous and previous[0]!=encoded:
            try:old=json.loads(previous[0])
            except (ValueError,TypeError):raise RuntimeError('Research plan integrity failure') from None
            required={'version','policy','weights','counts','source_ids','tasks'}
            if not isinstance(old,dict) or not required.issubset(old) or type(old['version']) is not int:
                raise RuntimeError('Research plan integrity failure')
            def includes(new,prior):
                if isinstance(prior,dict):return isinstance(new,dict) and all(k in new and includes(new[k],v) for k,v in prior.items())
                if isinstance(prior,list):return isinstance(new,list) and len(new)==len(prior) and all(includes(a,b) for a,b in zip(new,prior))
                return new==prior
            # Earlier V5 plans lacked descriptive source fields. Preserve their
            # exact ordering and hash; never silently enable a new search policy.
            if (not includes(specification,old) or
                any(specification.get(k) and k not in old for k in ('academic_searches','candidate_source_ids'))):
                raise RuntimeError('Research plan changed for this dataset; intervention required')
            specification=old;encoded=previous[0]
        def resolved(task):
            return {**task,'source_ids':task.get('source_ids',specification.get('source_ids',[]) if task['kind']!='original' else []),
                    'academic_priority':task.get('academic_priority',0)}
        if not previous:db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?)',(scope,'plan',encoded,time.time()))
        existing=db.execute('SELECT result_json FROM durable_checkpoints WHERE scope=? AND operation=?',(scope,operation)).fetchone()
        if existing:
            try:return resolved(json.loads(existing[0]))
            except (ValueError,KeyError,TypeError):raise RuntimeError('Research assignment integrity failure') from None
        count=db.execute("SELECT count(*) FROM durable_checkpoints WHERE scope=? AND operation LIKE 'claim:%'",(scope,)).fetchone()[0]
        if count>=len(specification['tasks']):raise ValueError('Preregistered research allocation exhausted')
        task={**specification['tasks'][count],'plan_sha256':hashlib.sha256(encoded.encode()).hexdigest()}
        db.execute('INSERT INTO durable_checkpoints VALUES(?,?,?,?)',(scope,operation,json.dumps(task),time.time()))
    return resolved(task)
