#!/usr/bin/env python3
"""Discoveryflow Stage B: independently execute or inspect literature searches."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
import yaml

VERSION = '0.1'
SOURCES = ('pubmed', 'openalex')


def read_table(path, fields):
    with path.open(encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle, delimiter='\t')
        if not set(fields).issubset(reader.fieldnames or []):
            raise ValueError(f'Missing required columns in {path.name}')
        rows = list(reader)
        if any(None in row or any(v is None for v in row.values()) for row in rows):
            raise ValueError(f'Malformed TSV: {path.name}')
        return rows


def inspect(source, directory, queries):
    ident = 'pmid' if source == 'pubmed' else 'openalex_id'
    raw_name = 'pubmed_all_query_results.tsv' if source == 'pubmed' else 'openalex_raw.tsv'
    unique = read_table(directory / f'{source}_unique.tsv', [ident, 'title', 'query_ids'])
    raw = read_table(directory / raw_name, [ident, 'query_id'])
    status = read_table(directory / f'{source}_query_status.tsv', ['query_id','query_text','records_fetched','status',f'{source}_total'])
    expected = {str(q['id']): str(q['text']).strip() for q in queries}
    if len(status) != len(expected) or {r['query_id']:r['query_text'].strip() for r in status} != expected:
        raise ValueError('Query status does not match the current plan')
    ids = [r[ident] for r in unique]
    if '' in ids or len(set(ids)) != len(ids) or set(ids) != {r[ident] for r in raw}:
        raise ValueError('Unique inventory and raw identifiers disagree')
    counts = Counter(r['query_id'] for r in raw)
    if set(counts) - set(expected):
        raise ValueError('Unexpected query identifier in raw results')
    warnings = []
    for r in status:
        q = r['query_id']; n = int(r['records_fetched']); total = int(r[f'{source}_total'])
        if counts[q] != n or n < 0 or total < 0:
            raise ValueError(f'{q}: retrieved row count differs from query status')
        if r['status'] not in ('FOUND','ZERO_RESULTS','CAPPED','COUNT_CHANGED'):
            raise ValueError(f'{q}: unexpected query status')
        if (r['status'] == 'ZERO_RESULTS') != (n == 0):
            raise ValueError(f'{q}: inconsistent zero-result status')
        if total > n or r['status'] == 'CAPPED':
            warnings.append(f'{q}: capped or fewer records than reported ({n}/{total})')
        if r['status'] == 'COUNT_CHANGED':
            warnings.append(f'{q}: database count changed during retrieval')
    return {'unique_records':len(unique), 'query_result_rows':len(raw), 'warnings':warnings,
            'inventory_sha256':hashlib.sha256((directory/f'{source}_unique.tsv').read_bytes()).hexdigest()}


def occupied(path):
    return path.is_symlink() or (path.exists() and (not path.is_dir() or any(path.iterdir())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('discovery_dir', type=Path, help='Project 01_discovery directory')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--check-existing', action='store_true', help='Inspect existing TSVs, no network or writes')
    modes.add_argument('--dry-run', action='store_true', help='Show planned actions without network or writes')
    parser.add_argument('--only', choices=SOURCES, help='Explicitly execute or inspect just one source')
    args = parser.parse_args()
    root = args.discovery_dir.expanduser().resolve() / 'literature'
    config = root/'config/pubmed_search.yaml'
    config_bytes = config.read_bytes()
    plan = yaml.safe_load(config_bytes)
    p = plan['pubmed']; queries = p['queries']
    if not queries or len({str(q['id']) for q in queries}) != len(queries) or any(not str(q['text']).strip() for q in queries):
        raise ValueError('Missing/duplicate query identifiers or empty expressions')
    for key, name in [('raw_tsv','pubmed_all_query_results.tsv'),('unique_tsv','pubmed_unique.tsv')]:
        if Path(p['output'][key]).resolve() != root/'pubmed'/name:
            raise ValueError('YAML output path differs from project layout; check config before proceeding')
    selected = [args.only] if args.only else list(SOURCES)
    scripts = {'pubmed':Path(__file__).resolve().parent/'search_pubmed.py', 'openalex':Path(__file__).resolve().parent/'search_openalex_v02.py'}
    report = {'version':VERSION,'timestamp_utc':datetime.now(timezone.utc).isoformat(), 'config':str(config),
              'config_sha256':hashlib.sha256(config_bytes).hexdigest(), 'mode':'check-existing' if args.check_existing else 'search', 'sources':{}}
    if args.dry_run:
        for s in selected:
            print(f'{s}: {scripts[s].name} -> {root/s}; '+('existing directory: protected' if occupied(root/s) else 'new output'))
        print('Dry run: no network or writes.'); return 0
    # Never implicitly mix old and new searches. Explicit --only permits targeted recovery.
    if not args.check_existing and not args.only and any(occupied(root/s) for s in selected):
        print('Existing source results detected. No searches started. Use --check-existing or explicit --only for a missing source.',file=sys.stderr)
        return 2
    for s in selected:
        target = root/s
        result = {'output':str(target)}; report['sources'][s] = result
        print(f'\n=== {s.upper()} ===',flush=True)
        try:
            if args.check_existing:
                result.update(inspect(s,target,queries)); result['status']='EXISTING_CHECKED'
                continue
            if occupied(target):
                raise ValueError('Existing source results protected; no overwrite')
            if not scripts[s].is_file():
                raise ValueError(f'Missing script: {scripts[s].name}')
            result['script_sha256']=hashlib.sha256(scripts[s].read_bytes()).hexdigest()
            with tempfile.TemporaryDirectory(prefix='.literature-',dir=root) as tmp:
                stage = Path(tmp)/s
                if s == 'pubmed':
                    staged_plan = yaml.safe_load(config_bytes)
                    staged_plan['pubmed']['output']={'raw_tsv':str(stage/'pubmed_all_query_results.tsv'),'unique_tsv':str(stage/'pubmed_unique.tsv')}
                    staged_config = Path(tmp)/'pubmed_search.yaml'
                    staged_config.write_text(yaml.safe_dump(staged_plan,sort_keys=False),encoding='utf-8')
                    cmd=[sys.executable,str(scripts[s]),'--config',str(staged_config)]
                else:
                    cmd=[sys.executable,str(scripts[s]),'--config',str(config),'--output-dir',str(stage)]
                # Do not persist or display arbitrary child tracebacks, which can contain credentials.
                with tempfile.TemporaryFile(mode='w+b') as log:
                    proc=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=False,env={**os.environ,'PYTHONUNBUFFERED':'1'})
                    result['exit_code']=proc.returncode
                if proc.returncode:
                    raise ValueError(f'Search script exited {proc.returncode}; check credentials, connectivity, query syntax and API quota')
                result.update(inspect(s,stage,queries))
                if config.read_bytes()!=config_bytes:
                    raise ValueError('Plan changed during search; refusing to publish outputs')
                if occupied(target):
                    raise ValueError('Output results appeared during search; refusing overwrite')
                stage.rename(target)
                result['status']='SUCCESS'
        except (OSError,ValueError,KeyError,TypeError,csv.Error) as exc:
            result['status']='FAILED'; result['error']=str(exc)
    ok=all(r['status'] in ('SUCCESS','EXISTING_CHECKED') for r in report['sources'].values())
    report['status']='CHECKED' if args.check_existing and ok else ('SUCCESS' if ok else 'INCOMPLETE')
    if args.only: report['scope']='single source only; does not certify a combined search'
    if args.check_existing: report['limitation']='Structural check and query text comparison only; historical search parameters and freshness are not certified.'
    print(json.dumps(report,indent=2,ensure_ascii=False))
    if not args.check_existing:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',prefix='literature_search_',suffix='.json',dir=root,delete=False) as handle:
            json.dump(report,handle,indent=2,ensure_ascii=False); handle.write('\n'); print('Report:',handle.name)
    return 0 if ok else 1


if __name__=='__main__':
    try: sys.exit(main())
    except (OSError,ValueError,KeyError,TypeError,yaml.YAMLError) as exc:
        sys.exit(f'ERROR: {exc}')
