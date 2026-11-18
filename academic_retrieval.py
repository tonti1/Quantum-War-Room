"""Bounded public arXiv content retrieval for local research, never redistribution."""
import hashlib
import re
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.parse import urlparse
import core
import paper_evidence as papers


class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if urlparse(newurl).scheme!='https' or urlparse(newurl).hostname!='arxiv.org':raise ValueError('Untrusted full-text redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def download(url):
    if not re.fullmatch(r'https://arxiv\.org/pdf/(?:\d{4}\.\d{4,5}|[a-z.-]+/\d{7})v\d+',url):raise ValueError('Only pinned public arXiv PDFs are supported')
    from lab_runtime import exclusive_run
    with exclusive_run('paper-network','global'):
        papers.reserve_request()
        with build_opener(Redirect()).open(Request(url,headers={'User-Agent':'QuantumWarRoom-research/4.3'}),timeout=30) as response:
            body=response.read(15*1024*1024+1)
    if len(body)>15*1024*1024 or not body.startswith(b'%PDF-'):raise ValueError('Invalid or excessive PDF')
    return body


def full_text(identifier,loader=None):
    from discovery_v4 import memory,remember
    from research_sources import save_pdf,read_pdf
    source=papers.get(identifier)
    if source['provider']!='arxiv' or not re.fullmatch(r'(?:\d{4}\.\d{4,5}|[a-z.-]+/\d{7})v\d+',source['identifier']):
        raise ValueError('Full text requires a verified versioned arXiv source; other publishers require a supplied authorized PDF')
    previous=memory('paper-fulltext',identifier)
    if previous:
        papers.get(previous['source_id'])
        return previous['source_id']
    url='https://arxiv.org/pdf/'+source['identifier']
    blob=(loader or download)(url)
    path=save_pdf(blob,core.DATA)
    extracted=read_pdf(path,max_pages=200,max_chars=300000)
    record={**source,**extracted,'parent':identifier,'review':None,'download_url':url,
            'pdf_sha256':hashlib.sha256(blob).hexdigest(),'pdf_identity':'official_versioned_arxiv_endpoint',
            'use_scope':'LOCAL_RESEARCH_NO_REDISTRIBUTION','text_sha256':hashlib.sha256(extracted['text'].encode()).hexdigest(),
            'evidence_scope':'partial_text' if extracted['truncated'] else 'full_text_available'}
    result=papers._store(record);remember('paper-fulltext',identifier,{'source_id':result})
    return result


def discover(kind,query,limit=2,with_full_text=False,loader=None,pdf_loader=None):
    """One bounded resumable pass. Cached operations survive rate-limit pauses.

    Retrieved text is NOT an examined methodology or an approved source.
    """
    if type(limit) is not int or not 1<=limit<=3:raise ValueError('Source budget must be 1..3')
    results=[]
    for candidate in papers.search(kind,query,loader)[:limit]:
        identifier=papers.import_identifier('doi' if kind=='ssrn' else kind,candidate['identifier'],loader)
        if with_full_text and kind=='arxiv':identifier=full_text(identifier,pdf_loader)
        results.append(identifier)
    return results


def paper_request(request):
    """Explicit bounded actions in the existing isolated research workspace."""
    if not isinstance(request,dict):raise ValueError('Paper request must be an object')
    action=request.get('action')
    fields={'search':{'action','provider','query','limit','full_text'},
            'import':{'action','provider','identifier'},
            'review':{'action','source_id','passage','methodology','limitations','reviewer'},
            'attach':{'action','source_id','pdf','identity_attested'},
            'assess':{'action','source_id','assessment'},
            'overlap':{'action','source_id','start','end'}}
    if action not in fields or set(request)!=fields[action]:raise ValueError('Unknown or incomplete scholarly action')
    if action=='search':
        if type(request['full_text']) is not bool:raise ValueError('full_text must be boolean')
        return discover(request['provider'],request['query'],request['limit'],request['full_text'])
    if action=='import':return papers.import_identifier(request['provider'],request['identifier'])
    if action=='review':return papers.examine(request['source_id'],request['passage'],request['methodology'],request['limitations'],request['reviewer'])
    if action=='attach':
        if request['identity_attested'] is not True:raise ValueError('Explicit PDF identity attestation required')
        return papers.attach_pdf(request['source_id'],request['pdf'],True)
    from paper_assessment import assess,overlap
    if action=='assess':return assess(request['source_id'],request['assessment'])
    return overlap(request['source_id'],request['start'],request['end'])


def campaign_source(searches,index):
    """One bounded scientific lookup; no paid API, bypass, bulk fetch or retry loop.

    SSRN is prioritized, but metadata alone cannot authorize model methodology
    extraction. Cached partial progress can be resumed by a later bounded cycle.
    """
    from urllib.error import HTTPError,URLError
    ordered=sorted(searches,key=lambda q:(('ssrn','arxiv','doi','openalex').index(q['provider']),q['query']))
    if not ordered:raise ValueError('SOURCE_UNAVAILABLE: no preregistered query')
    query=ordered[index%len(ordered)]
    try:
        # Retry only a local reservation refusal BEFORE transmission. Successful
        # metadata steps are cached; unknown transport outcomes are not resent.
        for attempt in range(3):
            try:
                ids=discover(query['provider'],query['query'],limit=1,with_full_text=query['full_text']);break
            except RuntimeError as exc:
                if not str(exc).startswith('Wait at least 3 seconds') or attempt==2:raise
                import time
                time.sleep(3.05)
    except HTTPError as exc:
        raise ValueError('SOURCE_UNAVAILABLE: scholarly HTTP '+str(exc.code)) from None
    except (URLError,TimeoutError):
        raise ValueError('SOURCE_UNAVAILABLE: scholarly transport unavailable; no automatic resend') from None
    except RuntimeError as exc:
        if str(exc).startswith(('Paper daily budget','Wait at least 3 seconds')):
            raise ValueError('SOURCE_UNAVAILABLE: bounded scholarly quota; cached progress preserved') from None
        raise
    except ValueError as exc:
        if 'altered' in str(exc).lower():raise RuntimeError('Scholarly archive integrity failure') from None
        raise
    for identifier in ids:
        if papers.get(identifier)['evidence_scope'] in ('partial_text','full_text_available'):return identifier
    raise ValueError('SOURCE_UNAVAILABLE: retrieved metadata/abstract is not examined methodology')
