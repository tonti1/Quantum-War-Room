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
