#!/usr/bin/env python3
"""Discoveryflow standalone OpenAlex retrieval, candidate v0.2.
Reads the existing pubmed_search.yaml; never writes PubMed files.
"""
import argparse
import csv
import json
import os
import re
import sys
import time
import tempfile
from pathlib import Path
from datetime import datetime, timezone
import requests
import yaml

URL = 'https://api.openalex.org/works'
MODES = {'title-abstract': 'title_and_abstract.search', 'title': 'title.search', 'broad': None}
FIELDS = ['openalex_id','pmid','doi','year','publication_date','journal','authors','title','abstract','work_type','volume','issue','first_page','last_page','url','source']

def clean(value):
    return ' '.join(str(value or '').split())

def read_plan(path):
    p = yaml.safe_load(path.read_text(encoding='utf-8'))['pubmed']
    filters = p.get('common_filters') or {}
    default = int(filters.get('max_results',50))
    lo = int(filters.get('year_from') or 1800)
    hi = int(filters.get('year_to') or 3000)
    if not 1800 <= lo <= hi <= 3000:
        raise ValueError('Invalid publication year range')
    queries = []
    ids = set()
    for item in p['queries']:
        qid, query = str(item['id']), str(item['text']).strip()
        limit = int(item.get('max_results',default))
        if not qid or qid in ids or not query or not 1 <= limit <= 10000:
            raise ValueError('Invalid/duplicate query identifier, empty query or record limit outside 1–10000')
        # PubMed field tags and OpenAlex filter separators are not interchangeable.
        if re.search(r'[\[\],:|]',query):
            raise ValueError(f'{qid}: query contains repository-specific or reserved syntax; review manually before OpenAlex retrieval')
        ids.add(qid)
        queries.append((qid,query,limit))
    if not queries:
        raise ValueError('No literature queries')
    dates = []
    if filters.get('year_from'): dates.append(f'from_publication_date:{lo:04d}-01-01')
    if filters.get('year_to'): dates.append(f'to_publication_date:{hi:04d}-12-31')
    return queries, dates, Path(p['output']['unique_tsv']).parent.parent / 'openalex'

def parameters(query, mode, dates):
    result = {}
    filters = list(dates)
    if MODES[mode]: filters.insert(0, f'{MODES[mode]}:{query}')
    else: result['search'] = query
    if filters: result['filter'] = ','.join(filters)
    return result

def fetch(session, params, key):
    # Do not print URLs or request exceptions, which may contain credentials.
    for attempt in range(4):
        try:
            r = session.get(URL, params={**params, **({'api_key':key} if key else {})}, timeout=(15,90))
            if r.status_code == 200:
                data = r.json()
                if not isinstance(data.get('results'),list) or not isinstance(data.get('meta'),dict):
                    raise ValueError('Invalid OpenAlex response structure')
                return data
            if r.status_code not in (429,500,502,503,504):
                raise ValueError(f'OpenAlex HTTP {r.status_code}; check search syntax, API key and quota')
            delay = r.headers.get('Retry-After','')
            try:
                from email.utils import parsedate_to_datetime
                wait = max(0, float(delay)) if delay.replace('.','',1).isdigit() else max(0, (parsedate_to_datetime(delay)-datetime.now(timezone.utc)).total_seconds())
            except (ValueError,TypeError,OverflowError):
                wait = 2**attempt
            try:
                body = r.json()
                if isinstance(body,dict) and body.get('retryAfter') is not None:
                    wait = max(wait,float(body['retryAfter']))
            except (ValueError,TypeError):
                pass
            if wait > 120:
                raise ValueError(f'OpenAlex HTTP {r.status_code}; requested retry delay exceeds 120 seconds; rerun later')
            print(f'  HTTP {r.status_code}; retry delay {wait:.0f}s (attempt {attempt+1}/4)',flush=True)
        except requests.RequestException:
            wait = 2**attempt
        if attempt < 3: time.sleep(wait)
    raise ValueError('OpenAlex request failed after four attempts; check connection or quota')

def retrieve(session, base, limit, key, qid):
    cursor, page, seen, rows, counts, costs = '*', 1, set(), [], [], []
    page_size = min(100,limit)
    while len(rows) < limit:
        # Basic pagination requires a constant page size to avoid offset errors.
        pagination = {'cursor':cursor} if key else {'page':page}
        data = fetch(session, {**base,**pagination,'per_page':page_size}, key)
        meta = data['meta']; batch = data['results']
        counts.append(int(meta['count']))
        costs.append(meta.get('cost_usd'))
        if not batch:
            if len(rows) < min(counts[0],limit):
                raise ValueError(f'{qid}: pagination ended before expected count')
            break
        for work in batch:
            wid = work.get('id')
            if not wid or wid in seen:
                raise ValueError(f'{qid}: missing or repeated OpenAlex ID; pagination cannot be verified')
            seen.add(wid)
            if len(rows) < limit: rows.append(work)
        print(f'  {len(rows)} retrieved; API reports {counts[-1]} matches',flush=True)
        if len(rows) >= limit or len(rows) >= counts[-1]: break
        if key:
            nxt = meta.get('next_cursor')
            if not nxt or nxt == cursor: raise ValueError(f'{qid}: missing or repeated next cursor')
            cursor = nxt
        else:
            if len(batch) != page_size: raise ValueError(f'{qid}: unexpected short page; no results committed')
            page += 1
        time.sleep(0.2)
    if len(rows) < min(counts[0],limit): raise ValueError(f'{qid}: fewer records than expected; no results committed')
    cost = round(sum(float(c) for c in costs),8) if all(c is not None for c in costs) else None
    return rows, counts, cost

def normalise(w):
    ids = w.get('ids') or {}
    loc = w.get('primary_location') or {}
    source = loc.get('source') or {}
    bib = w.get('biblio') or {}
    pos = []
    for word, offsets in (w.get('abstract_inverted_index') or {}).items():
        pos.extend((int(i),word) for i in offsets)
    return dict(openalex_id=w['id'],pmid=str(ids.get('pmid') or '').rstrip('/').rsplit('/',1)[-1],
        doi=re.sub(r'^https?://(?:dx\.)?doi\.org/','',str(w.get('doi') or ids.get('doi') or ''),flags=re.I),
        year=w.get('publication_year') or '',publication_date=w.get('publication_date') or '',journal=clean(source.get('display_name')),
        authors='; '.join(clean((a.get('author') or {}).get('display_name')) for a in (w.get('authorships') or [])),
        title=clean(w.get('title') or w.get('display_name')),abstract=' '.join(word for _,word in sorted(pos)),
        work_type=w.get('type') or '',volume=bib.get('volume') or '',issue=bib.get('issue') or '',first_page=bib.get('first_page') or '',last_page=bib.get('last_page') or '',url=loc.get('landing_page_url') or w['id'],source='OpenAlex')

def table(path, fields, rows):
    with path.open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,delimiter='\t'); writer.writeheader(); writer.writerows(rows)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--config',required=True,type=Path)
    ap.add_argument('--mode',choices=MODES,default='title-abstract')
    ap.add_argument('--output-dir',type=Path)
    ap.add_argument('--dry-run',action='store_true')
    args=ap.parse_args()
    queries, dates, default_dir=read_plan(args.config)
    out=(args.output_dir or default_dir).resolve()
    print('OpenAlex candidate v0.2 |',args.mode)
    for qid,q,limit in queries: print(qid, json.dumps(parameters(q,args.mode,dates),ensure_ascii=False), 'maximum:',limit)
    print('Output:',out)
    key=os.environ.get('OPENALEX_API_KEY','').strip()
    pagination='cursor' if key else 'basic'
    print('Pagination:',pagination)
    if args.dry_run:
        print('Dry run: no network requests and no files written.'); return
    if out.exists(): raise ValueError('Output directory already exists; choose a new --output-dir to preserve prior results')
    if not key: print('Anonymous basic pagination; shared daily allowance and temporary rate limits may apply')
    out.parent.mkdir(parents=True,exist_ok=True)
    raw=[]; unique={}; statuses=[]; originals=[]
    with requests.Session() as session:
        for qid,q,limit in queries:
            print('Searching',qid,':',q,flush=True)
            base=parameters(q,args.mode,dates)
            works,counts,cost=retrieve(session,base,limit,key,qid)
            for w in works:
                row=normalise(w); wid=row['openalex_id']
                raw.append({'query_id':qid,'query_text':q,**row}); originals.append({'query_id':qid,'work':w})
                if wid not in unique: unique[wid]={**row,'query_ids':[]}
                unique[wid]['query_ids'].append(qid)
            status='COUNT_CHANGED' if len(set(counts))>1 else ('CAPPED' if counts[0]>limit else ('FOUND' if works else 'ZERO_RESULTS'))
            statuses.append(dict(query_id=qid,query_text=q,mode=args.mode,openalex_total=counts[0],last_reported_total=counts[-1],records_fetched=len(works),max_results=limit,status=status,pagination=pagination,successful_request_cost_usd=cost if cost is not None else '',api_parameters=json.dumps(base,ensure_ascii=False)))
    for r in unique.values(): r['query_ids']=';'.join(r['query_ids'])
    # Commit only after every query has completed and all output files are written.
    with tempfile.TemporaryDirectory(prefix='.openalex-',dir=out.parent) as temp:
        stage=Path(temp)/'results'; stage.mkdir()
        table(stage/'openalex_raw.tsv',['query_id','query_text']+FIELDS,raw)
        table(stage/'openalex_unique.tsv',FIELDS+['query_ids'],unique.values())
        table(stage/'openalex_query_status.tsv',list(statuses[0]),statuses)
        with (stage/'openalex_raw.jsonl').open('w',encoding='utf-8') as f:
            for w in originals: f.write(json.dumps(w,ensure_ascii=False)+'\n')
        (stage/'run_metadata.json').write_text(json.dumps({'version':'0.2','config':str(args.config.resolve()),'timestamp_utc':datetime.now(timezone.utc).isoformat(),'mode':args.mode,'query_result_rows':len(raw),'unique_openalex_ids':len(unique),'api_key_used':bool(key),'pagination':pagination,'successful_request_cost_usd':round(sum(r['successful_request_cost_usd'] for r in statuses),8) if all(r['successful_request_cost_usd'] != '' for r in statuses) else None},indent=2)+'\n',encoding='utf-8')
        if out.exists(): raise ValueError('Output directory appeared during search; refusing overwrite')
        stage.rename(out)
    print('OPENALEX SEARCH COMPLETE\nQuery-result rows:',len(raw),'\nUnique OpenAlex IDs:',len(unique),'\nOutput:',out)
    print('Unique OpenAlex IDs are not necessarily distinct publications; cross-database reconciliation is a later step.')

if __name__=='__main__':
    try: main()
    except (ValueError,KeyError,TypeError,OSError,yaml.YAMLError) as exc:
        sys.exit(f'ERROR: {exc}')
