"""V4 bounded, typed, causal expression trees. No generated code execution."""
import hashlib
import json
import math
import numpy as np
import pandas as pd

OPS={'add':2,'sub':2,'mul':2,'div':2,'gt':2,'lt':2,'and':2,'or':2,
     'abs':1,'neg':1,'log':1,'sqrt':1,'lag':1,'diff':1,'return':1,
     'mean':1,'std':1,'ema':1,'min':1,'max':1,'zscore':1,'cov':2,'corr':2}
WINDOWS={'lag','diff','return','mean','std','ema','min','max','zscore','cov','corr'}


class DSLValidationError(ValueError):
    """Safe location-aware diagnostics; never includes the submitted expression."""
    def __init__(self, message, path='$', operator=None):
        import re
        self.path=path
        self.operator=operator if isinstance(operator,str) and re.fullmatch(r'[A-Za-z_]{1,40}',operator) else None
        self.schema_version=4
        self.reason=message
        super().__init__(f'{path}: {message}')


def validate(formula):
    if not isinstance(formula,dict) or set(formula)!={'version','expression','threshold'} or formula['version']!=4:
        raise DSLValidationError('Invalid V4 formula schema')
    threshold=formula['threshold']
    if type(threshold) not in (int,float) or not math.isfinite(threshold) or not .01<=threshold<=10:
        raise DSLValidationError('Invalid threshold','$.threshold')
    count=[0]
    def walk(node,depth=0,path="$.expression"):
        count[0]+=1
        if count[0]>64 or depth>10 or not isinstance(node,dict):raise DSLValidationError('Expression budget exceeded',path)
        op=node.get('op')
        if op=='field':
            if set(node)!={'op','name'} or node['name'] not in ('Open','High','Low','Close'):raise DSLValidationError('Invalid field',path+'.name','field')
            return dict(node),'number'
        if op=='const':
            if set(node)!={'op','value'} or type(node['value']) not in (int,float) or not math.isfinite(node['value']) or abs(node['value'])>1e6:raise DSLValidationError('Invalid constant',path+'.value','const')
            return {'op':op,'value':float(node['value'])},'number'
        if not isinstance(op,str) or op not in OPS:raise DSLValidationError('Unauthorized operator',path+'.op',op)
        if set(node)!=({'op','args','window'} if op in WINDOWS else {'op','args'}):raise DSLValidationError('Unauthorized fields',path,op)
        if not isinstance(node['args'],list) or len(node['args'])!=OPS[op]:raise DSLValidationError('Invalid arity',path+'.args',op)
        children=[walk(n,depth+1,path+f".args[{i}]") for i,n in enumerate(node['args'])]
        required='bool' if op in ('and','or') else 'number'
        if any(t!=required for _,t in children):raise DSLValidationError('Type mismatch',path,op)
        if op=='div' and children[1][0].get('op')=='const' and abs(children[1][0]['value'])<=1e-12:
            raise DSLValidationError('Division by zero constant',path,op)
        result={'op':op,'args':[n for n,_ in children]}
        if op in WINDOWS:
            w=node['window']
            if type(w) is not int or not 1<=w<=256:raise DSLValidationError('Noncausal or excessive window',path+'.window',op)
            if op in ('cov','corr') and w<2:raise DSLValidationError('Covariance needs at least two observations',path+'.window',op)
            result['window']=w
        if op in ('add','mul','and','or'):result['args'].sort(key=lambda n:json.dumps(n,sort_keys=True))
        return result,'bool' if op in ('gt','lt','and','or') else 'number'
    expression,_=walk(formula['expression'])
    return {'version':4,'expression':expression,'threshold':float(threshold)}


def identity(formula):
    return hashlib.sha256(json.dumps(validate(formula),sort_keys=True,separators=(',',':')).encode()).hexdigest()


def evaluate(frame,formula):
    f=validate(formula)
    if len(frame)>2_000_000:raise ValueError('Frame budget exceeded')
    if not frame.index.is_monotonic_increasing or not frame.index.is_unique:raise ValueError('Invalid chronology')
    if not np.isfinite(frame[['Open','High','Low','Close']].to_numpy(dtype=float)).all():raise ValueError('Nonfinite OHLC')
    def run(node):
        op=node['op']
        if op=='field':return frame[node['name']].astype(float)
        if op=='const':return pd.Series(node['value'],index=frame.index)
        args=[run(a) for a in node['args']];a=args[0]
        b=args[1] if len(args)>1 else None
        valid=a.notna() if b is None else a.notna() & b.notna()
        with np.errstate(all='ignore'):
            if op=='add':out=a+b
            elif op=='sub':out=a-b
            elif op=='mul':out=a*b
            elif op=='div':out=a/b.where(b.abs()>1e-12)
            elif op=='abs':out=a.abs()
            elif op=='neg':out=-a
            elif op=='log':out=np.log(a.where(a>0))
            elif op=='sqrt':out=np.sqrt(a.where(a>=0))
            elif op=='gt':out=(a>b).astype(float).where(valid)
            elif op=='lt':out=(a<b).astype(float).where(valid)
            elif op=='and':out=((a==1)&(b==1)).astype(float).where(valid)
            elif op=='or':out=((a==1)|(b==1)).astype(float).where(valid)
            elif op=='lag':out=a.shift(node['window'])
            elif op=='diff':out=a.diff(node['window'])
            elif op=='return':
                previous=a.shift(node['window'])
                out=a/previous.where(previous.abs()>1e-12)-1
            elif op=='cov':out=a.rolling(node['window'],min_periods=node['window']).cov(b)
            elif op=='corr':out=a.rolling(node['window'],min_periods=node['window']).corr(b).replace([np.inf,-np.inf],np.nan).clip(-1,1)
            elif op=='ema':out=a.ewm(span=node['window'],adjust=False,min_periods=node['window']).mean()
            else:
                rolling=a.rolling(node['window'],min_periods=node['window'])
                if op=='zscore':out=(a-rolling.mean())/rolling.std().where(rolling.std()>1e-12)
                else:out=getattr(rolling,op)()
        return out.replace([np.inf,-np.inf],np.nan)
    return run(f['expression'])


def signal(frame,formula):
    f=validate(formula);score=evaluate(frame,f)
    out=np.zeros(len(frame),dtype=np.int8)
    out[((score>=f['threshold'])&(score.shift(1)<f['threshold'])).fillna(False)]=1
    out[((score<=-f['threshold'])&(score.shift(1)>-f['threshold'])).fillna(False)]=-1
    return out


def generation_contract():
    """Generated from the same allowlist used by validate; no executable code."""
    return {'version':4,'formula_fields':['version','expression','threshold'],
            'threshold':{'minimum':.01,'maximum':10},
            'leaves':{'field':{'fields':['op','name'],'names':['Open','High','Low','Close']},
                      'const':{'fields':['op','value'],'finite_abs_max':1000000}},
            'operators':{op:{'fields':['op','args','window'] if op in WINDOWS else ['op','args'],
                             'arity':arity,**({'window':[2 if op in ('cov','corr') else 1,256]} if op in WINDOWS else {})}
                         for op,arity in sorted(OPS.items())},
            'max_nodes':64,'max_depth':10}


def syntax_examples():
    # Grammar only. C is not an academic claim or a reviewed source.
    r={'op':'return','args':[{'op':'field','name':'Close'}],'window':1}
    expressions={'A':{'op':'neg','args':[{'op':'zscore','args':[r],'window':30}]},
                 'B':{'op':'div','args':[r,{'op':'std','args':[r],'window':20}]},
                 'C':{'op':'corr','args':[r,{'op':'lag','args':[r],'window':1}],'window':40}}
    return {lab:validate({'version':4,'expression':expr,'threshold':.3}) for lab,expr in expressions.items()}


PROMPT=('V4 exact audited AST contract (no additional fields): '+json.dumps(generation_contract(),sort_keys=True)+
        f' Maximum {generation_contract()["max_nodes"]} nodes and depth {generation_contract()["max_depth"]}. '+
        '\nEvery operator node uses op and args (a list of AST nodes); temporal nodes additionally use window, '
        'never period, periods, lag, left, right or children. Leaves have ONLY the declared fields. '
        'No future offsets, centered windows, code, or automatic operator aliases. '
        'and/or accept boolean comparisons; other operators accept numeric expressions. '
        'Use signal_kind="formula" for trend/reversion, mode="formula" for breakout. '
        'Keep required numeric risk fields. The requested execution family is distinct from laboratory A/B/C. '
        'Syntax examples, not evidence or prescribed hypotheses: '+json.dumps(syntax_examples(),sort_keys=True)+
        '\nC still requires reviewed source IDs and a falsifiable adaptation; never invent provenance. '
        'Use only TRAIN feedback. Python performs numerical optimization. Return valid JSON, not Markdown.')
