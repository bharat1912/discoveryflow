#!/usr/bin/env python3
"""Targeted Europe PMC literature searches; no automatic dataset association."""
import argparse
import csv
import datetime
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

URL = 'https://www.ebi.ac.uk/europepmc/webservices/rest/search'
FIELDS = ['search_query', 'search_date_utc', 'hit_count', 'retrieved_count',
          'search_status', 'pmid', 'pmcid', 'doi', 'authors', 'year', 'title',
          'journal', 'source', 'record_id', 'in_pubmed_unique', 'error']


def request_page(query, cursor):
    params = dict(query=query, format='json', resultType='lite',
                  pageSize=100, cursorMark=cursor)
    for attempt in range(3):
        try:
            with urlopen(URL + '?' + urlencode(params), timeout=60) as response:
                return json.load(response)
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def search(query, fetch=request_page):
    cursor = '*'
    seen = set()
    records = []
    while True:
        page = fetch(query, cursor)
        count = int(page['hitCount'])
        batch = page['resultList']['result']
        for record in batch:
            key = (record.get('source'), record.get('id'))
            if not all(key):
                raise ValueError('Response contains a record without source or ID')
            if key not in seen:
                seen.add(key)
                records.append(record)
        if len(records) >= count:
            if len(records) != count:
                raise ValueError('Retrieved count differs from hitCount')
            return count, records
        next_cursor = page.get('nextCursorMark')
        if not batch or not next_cursor or next_cursor == cursor:
            raise ValueError('Incomplete search: pagination ended before hitCount')
        cursor = next_cursor


def read_pmids(path):
    if path is None:
        return None
    with path.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle, delimiter='\t')
        column = next((x for x in (reader.fieldnames or []) if x.lower() == 'pmid'), None)
        if column is None:
            raise ValueError('PubMed TSV has no pmid column')
        return {row[column].strip() for row in reader if row.get(column)}


def rows_for(query, pmids=None, fetch=request_page):
    base = dict(search_query=query, search_date_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    try:
        count, records = search(query, fetch)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [dict(base, search_status='ERROR', error=str(exc))]
    base.update(hit_count=count, retrieved_count=len(records))
    if not records:
        return [dict(base, search_status='NO_RESULTS')]
    rows = []
    for r in records:
        pmid = str(r.get('pmid') or '')
        membership = ('NOT_CHECKED' if pmids is None else
                      'NO_PMID' if not pmid else 'YES' if pmid in pmids else 'NO')
        rows.append(dict(base, search_status='OK', pmid=pmid,
                         pmcid=r.get('pmcid', ''), doi=r.get('doi', ''),
                         authors=r.get('authorString', ''), year=r.get('pubYear', ''),
                         title=r.get('title', ''), journal=r.get('journalTitle', ''),
                         source=r.get('source', ''), record_id=r.get('id', ''),
                         in_pubmed_unique=membership))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--query', action='append', required=True,
                        help='Europe PMC expression; repeat for separate searches')
    parser.add_argument('--output', required=True, type=Path, help='New output TSV (must not exist)')
    parser.add_argument('--pubmed-tsv', type=Path, help='Optional existing PubMed TSV for PMID comparison')
    args = parser.parse_args()
    if any(not q.strip() for q in args.query):
        parser.error('Queries must not be empty')
    try:
        pmids = read_pmids(args.pubmed_tsv)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('x', encoding='utf-8', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter='\t', lineterminator='\n')
            writer.writeheader()
            failed = False
            for query in args.query:
                rows = rows_for(query, pmids)
                writer.writerows(rows)
                handle.flush()
                status = rows[0]['search_status']
                print(f'{query}: {status}; hits={rows[0].get("hit_count", "unknown")}', file=sys.stderr)
                failed |= status == 'ERROR'
    except (OSError, ValueError) as exc:
        parser.exit(2, f'Error: {exc}\n')
    print(f'Output: {args.output}', file=sys.stderr)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
