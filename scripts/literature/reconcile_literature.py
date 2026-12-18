#!/usr/bin/env python3
"""Discoveryflow candidate 0.1: conservative PMID/DOI reconciliation, offline.
Never modifies source inventories. Ambiguous identifier components remain separate.
Exact normalised title matches are review evidence only, never automatic merges.
"""
import argparse, csv, hashlib, html, itertools, json, re, unicodedata, tempfile
from collections import defaultdict, Counter
from pathlib import Path
from datetime import datetime, timezone

VERSION = '0.1'
FIELDS = ['record_id','sources','pmid','doi','openalex_id','year','epub_year','publication_date','journal','authors','title','abstract','work_type','volume','issue','first_page','last_page','url','pubmed_query_ids','openalex_query_ids','match_basis','review_flag']

def plain(s):
    return html.unescape(re.sub(r'<[^>]+>', '', s or '')).strip()

def title_key(s):
    return ''.join(c for c in unicodedata.normalize('NFKC', plain(s)).casefold() if c.isalnum())

def doi_key(s):
    s = re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)', '', (s or '').strip(), flags=re.I).casefold()
    return s if re.fullmatch(r'10\.\d{4,9}/\S+', s) else ''

def pmid_key(s):
    s = re.sub(r'^https?://pubmed\.ncbi\.nlm\.nih\.gov/', '', (s or '').strip()).rstrip('/')
    return s if re.fullmatch(r'[1-9]\d*', s) else ''

def read(path, source):
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f, delimiter='\t')
        required = {'pmid','doi','title','authors','year','query_ids'} | ({'openalex_id'} if source == 'OpenAlex' else set())
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f'{path}: missing required columns {required-set(reader.fieldnames or [])}')
        rows = []
        seen = set()
        for line, row in enumerate(reader, 2):
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f'{path}: malformed row {line}')
            key = pmid_key(row['pmid']) if source == 'PubMed' else row['openalex_id'].strip()
            if not key or key in seen:
                raise ValueError(f'{path}: missing or duplicate primary identifier at row {line}')
            seen.add(key)
            rows.append(dict(row, _source=source, _key=key, _pmid=pmid_key(row['pmid']), _doi=doi_key(row['doi'])))
        return rows

def reconcile(rows):
    # Build connected components across all records sharing exact identifiers.
    parent = list(range(len(rows)))
    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    indexes = defaultdict(list)
    for i,r in enumerate(rows):
        for field in ('_pmid','_doi'):
            if r[field]: indexes[(field,r[field])].append(i)
    for ids in indexes.values():
        for i in ids[1:]: parent[root(i)] = root(ids[0])
    groups = defaultdict(list)
    for i in range(len(rows)): groups[root(i)].append(i)
    final, conflicts = [], []
    for ids in groups.values():
        pmids = {rows[i]['_pmid'] for i in ids if rows[i]['_pmid']}
        dois = {rows[i]['_doi'] for i in ids if rows[i]['_doi']}
        # Same-source repetitions are retained for review, not silently collapsed.
        sources = [rows[i]['_source'] for i in ids]
        if len(pmids)>1 or len(dois)>1 or len(sources)!=len(set(sources)):
            conflicts.append(ids)
            final.extend(([i], 'identifier_conflict') for i in ids)
        else: final.append((ids,''))
    inventory, mapping, by_index = [], [], {}
    for num,(ids,flag) in enumerate(final,1):
        rid = f'B{num:06d}'
        members = sorted((rows[i] for i in ids), key=lambda r: r['_source']!='PubMed')
        pm, oa = (next((r for r in members if r['_source']==s),{}) for s in ('PubMed','OpenAlex'))
        def choose(k): return next((r.get(k,'') for r in members if r.get(k,'')), '')
        basis = '+'.join(k for k in ('PMID','DOI') if len(ids)>1 and pm.get('_'+k.lower()) and pm.get('_'+k.lower())==oa.get('_'+k.lower()))
        out = {k:choose(k) for k in FIELDS}
        out.update(record_id=rid,sources='+'.join(r['_source'] for r in members),pmid=choose('_pmid'),doi=choose('_doi'),pubmed_query_ids=pm.get('query_ids',''),openalex_query_ids=oa.get('query_ids',''),match_basis=basis or 'none',review_flag=flag)
        for k in ('title','abstract','authors','journal'): out[k]=plain(out[k])
        inventory.append(out)
        for i in ids:
            by_index[i]=rid
            r=rows[i]; mapping.append({'record_id':rid,'source':r['_source'],'source_id':r['_key'],'pmid':r['pmid'],'doi':r['doi'],'title':r['title'],'year':r['year'],'query_ids':r['query_ids']})
    review=[]
    def pair(i,j,reason):
        a,b=rows[i],rows[j]
        review.append(dict(record_id_a=by_index[i],record_id_b=by_index[j],source_id_a=a['_key'],source_id_b=b['_key'],reason=reason,title_a=plain(a['title']),title_b=plain(b['title']),year_a=a['year'],year_b=b['year'],authors_a=a['authors'],authors_b=b['authors'],doi_a=a['doi'],doi_b=b['doi'],type_a=a.get('work_type',''),type_b=b.get('work_type','')))
    for ids in conflicts:
        for i,j in itertools.combinations(ids,2): pair(i,j,'identifier_conflict')
    titles=defaultdict(list)
    for i,r in enumerate(rows):
        if title_key(r['title']): titles[title_key(r['title'])].append(i)
    for ids in titles.values():
        for i,j in itertools.combinations(ids,2):
            if by_index[i]!=by_index[j]: pair(i,j,'same_normalised_title_not_merged')
    flagged={r[k] for r in review for k in ('record_id_a','record_id_b')}
    for r in inventory:
        if r['record_id'] in flagged and not r['review_flag']: r['review_flag']='title_review'
    return inventory,mapping,review

def write(path, rows, fields):
    with path.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter='\t',lineterminator='\n'); w.writeheader(); w.writerows(rows)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pubmed-tsv',type=Path,required=True); p.add_argument('--openalex-tsv',type=Path,required=True); p.add_argument('--output-dir',type=Path,required=True)
    a=p.parse_args()
    if a.output_dir.exists(): p.error('Output directory already exists; choose a new directory to preserve previous evidence.')
    try:
        rows=read(a.pubmed_tsv,'PubMed')+read(a.openalex_tsv,'OpenAlex')
        inv, mapping, review=reconcile(rows)
        counts=Counter(r['sources'] for r in inv)
        summary={'version':VERSION,'timestamp_utc':datetime.now(timezone.utc).isoformat(),'input_counts':dict(Counter(r['_source'] for r in rows)),'combined_records':len(inv),'source_counts':dict(counts),'match_basis_counts':dict(Counter(r['match_basis'] for r in inv)),'review_pairs':len(review),'identifier_conflict_records':sum(r['review_flag']=='identifier_conflict' for r in inv),'inputs':{s:{'path':str(path.resolve()),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()} for s,path in [('PubMed',a.pubmed_tsv),('OpenAlex',a.openalex_tsv)]},'policy':'Merge only unambiguous cross-source exact PMID or normalised DOI matches; retain conflicts and title candidates separately.'}
        a.output_dir.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=a.output_dir.parent,prefix='.reconcile-') as tmp:
            dest=Path(tmp)/'result';dest.mkdir()
            write(dest/'literature_unique.tsv',inv,FIELDS)
            write(dest/'literature_provenance.tsv',mapping,['record_id','source','source_id','pmid','doi','title','year','query_ids'])
            write(dest/'literature_match_review.tsv',review,['record_id_a','record_id_b','source_id_a','source_id_b','reason','title_a','title_b','year_a','year_b','authors_a','authors_b','doi_a','doi_b','type_a','type_b'])
            (dest/'reconciliation_summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
            if a.output_dir.exists(): raise ValueError('Output directory appeared during execution; refusing overwrite')
            dest.rename(a.output_dir)
        print(json.dumps(summary,indent=2)); print('Output:',a.output_dir)
    except (OSError,ValueError,csv.Error) as e: p.exit(1,f'ERROR: {e}\n')

if __name__=='__main__': main()
