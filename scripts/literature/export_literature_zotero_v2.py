#!/usr/bin/env python3
"""Discoveryflow candidate 0.2: offline combined PubMed/OpenAlex RIS export.
Export titled records and preserve untitled records in a companion review TSV.
Keep original inventories intact; refuse to overwrite an existing RIS or review file.
"""
import argparse
import csv
import hashlib
import json
import io
import os
import re
import tempfile
from collections import Counter
from pathlib import Path

VERSION = '0.2'
TYPE_MAP = {
    'article': 'JOUR', 'review': 'JOUR', 'dataset': 'DATA',
    'dissertation': 'THES', 'book': 'BOOK', 'book-chapter': 'CHAP',
    'reference-entry': 'ENCYC', 'conference-paper': 'CPAPER',
    'conference-abstract': 'CPAPER', 'preprint': 'UNPB',
    'report': 'RPRT', 'editorial': 'JOUR', 'letter': 'JOUR',
    'other': 'GEN',
}
REQUIRED = {'record_id', 'sources', 'pmid', 'doi', 'openalex_id', 'year',
            'journal', 'authors', 'title', 'abstract', 'work_type', 'volume',
            'issue', 'first_page', 'last_page', 'url'}


def clean(value):
    # One logical value per line; embedded newlines must not create RIS tags.
    return ' '.join((value or '').split())


def read_inventory(path):
    # Parse and hash the same input snapshot, even if the source later changes.
    data = path.read_bytes()
    with io.StringIO(data.decode('utf-8-sig'), newline='') as handle:
        reader = csv.DictReader(handle, delimiter='\t', strict=True)
        fields = reader.fieldnames or []
        if (len(fields) != len(set(fields)) or not REQUIRED.issubset(fields)
                or any(not field.strip() for field in fields)
                or 'exclusion_reason' in fields):
            raise ValueError(f'Invalid reconciled TSV header; missing fields: {sorted(REQUIRED-set(fields))}')
        records, seen = [], set()
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f'Malformed TSV at line {reader.line_num}')
            rid = clean(row['record_id'])
            if not rid or rid in seen:
                raise ValueError(f'Missing/duplicate record ID at line {reader.line_num}')
            if row['sources'] not in {'PubMed', 'OpenAlex', 'PubMed+OpenAlex'}:
                raise ValueError(f'Unexpected source label at line {reader.line_num}')
            seen.add(rid)
            records.append(row)
    if not records:
        raise ValueError('Inventory has no records; no RIS file created')
    return records, fields, hashlib.sha256(data).hexdigest()


def ris_type(row):
    kind = clean(row['work_type']).lower()
    # PubMed-only records lack a work_type column in the original inventory.
    return TYPE_MAP.get(kind, 'JOUR' if not kind and row['sources']=='PubMed' and row['journal'] else 'GEN')


def author_value(name, pubmed):
    name = clean(name)
    # PubMed inventory uses "family name initials". Preserve compound surnames.
    # Do not infer surname order from OpenAlex display names.
    if pubmed and ',' not in name:
        m = re.fullmatch(r'(.+?) ([A-Z]{1,6})(?: (Jr|Sr|II|III|IV))?', name)
        if m:
            return m[1]+', '+m[2]+((' '+m[3]) if m[3] else '')
    return name


def encode_record(row):
    lines = []
    def add(tag, value):
        value = clean(value)
        if value:
            lines.append(f'{tag}  - {value}')
    kind = ris_type(row)
    add('TY', kind)
    add('ID', row['record_id'])
    add('TI', row['title'])
    for name in row['authors'].split(';'):
        add('AU', author_value(name, row['sources'].startswith('PubMed')))
    # Prefer the reconciled publication year; do not silently replace it with an
    # OpenAlex online-publication date, which may differ from PubMed's print year.
    add('PY', row['year'])
    add('JO' if kind=='JOUR' else 'T2', row['journal'])
    for tag, field in [('VL','volume'), ('IS','issue'), ('SP','first_page'),
                       ('EP','last_page'), ('DO','doi'), ('AB','abstract')]:
        add(tag, row[field])
    url = clean(row['url'])
    if not url:
        if row['doi']:
            url = 'https://doi.org/'+clean(row['doi'])
        elif row['pmid']:
            url = 'https://pubmed.ncbi.nlm.nih.gov/'+clean(row['pmid'])+'/'
        else:
            url = row['openalex_id']
    add('UR', url)
    # AN/DB describe one accession database; both source identifiers are also
    # preserved in notes, because reference-manager mappings differ.
    if row['pmid']:
        add('AN', row['pmid']); add('DB', 'PubMed')
    elif row['openalex_id']:
        add('AN', row['openalex_id']); add('DB', 'OpenAlex')
    for source in row['sources'].split('+'):
        add('KW', 'Discoveryflow source: '+source)
    add('KW', 'Discoveryflow type: '+(row['work_type'] or 'unspecified'))
    notes = ['Discoveryflow record: '+row['record_id'], 'Sources: '+row['sources'],
             'Original work type: '+(row['work_type'] or 'unspecified')]
    for label, field in [('PMID','pmid'), ('OpenAlex ID','openalex_id'),
                         ('Publication date','publication_date'), ('Epub year','epub_year'),
                         ('PubMed query IDs','pubmed_query_ids'),
                         ('OpenAlex query IDs','openalex_query_ids'),
                         ('Match basis','match_basis'), ('Review flag','review_flag')]:
        if clean(row.get(field,'')):
            notes.append(label+': '+clean(row[field]))
    add('N1', '; '.join(notes))
    lines.append('ER  - ')
    return '\n'.join(lines)+'\n\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True, type=Path, help='Reconciled literature_unique.tsv')
    parser.add_argument('--ris-output', required=True, type=Path, help='New combined RIS file')
    parser.add_argument('--version', action='version', version=VERSION)
    args = parser.parse_args()
    temps, published = [], []
    try:
        if args.ris_output.suffix.lower() != '.ris':
            raise ValueError('Output filename must end in .ris')
        excluded_output = args.ris_output.with_name(args.ris_output.stem + '_excluded.tsv')
        for output in (args.ris_output, excluded_output):
            if output.exists() or output.is_symlink():
                raise ValueError(f'Output already exists: {output}; choose a new filename')
        records, fields, input_sha256 = read_inventory(args.input)
        exported = [r for r in records if clean(r['title'])]
        excluded = [r for r in records if not clean(r['title'])]
        if not exported:
            raise ValueError('Inventory has no exportable titles; no outputs created')
        args.ris_output.parent.mkdir(parents=True, exist_ok=True)
        # Always generate the review TSV (header-only when there are no exclusions).
        # Stage and hash both files before publishing either; link never overwrites.
        for output in (args.ris_output, excluded_output):
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='',
                    dir=output.parent, prefix='.ris-', delete=False) as handle:
                temp = Path(handle.name)
                temps.append(temp)
                if output == args.ris_output:
                    for row in exported:
                        handle.write(encode_record(row))
                else:
                    writer = csv.DictWriter(handle, fieldnames=fields + ['exclusion_reason'],
                                            delimiter='\t', lineterminator='\n')
                    writer.writeheader()
                    for row in excluded:
                        writer.writerow(dict(row, exclusion_reason='MISSING_TITLE'))
                handle.flush()
                os.fsync(handle.fileno())
        summary = {'version': VERSION, 'records_input': len(records),
                   'records_exported': len(exported), 'records_excluded': len(excluded),
                   'exclusion_reason_counts': {'MISSING_TITLE': len(excluded)} if excluded else {},
                   'excluded_records_output': str(excluded_output),
                   'records_unaccounted': len(records) - len(exported) - len(excluded),
                   'status': 'SUCCESS_WITH_WARNINGS' if excluded else 'SUCCESS',
                   'source_counts': dict(Counter(r['sources'] for r in exported)),
                   'ris_type_counts': dict(Counter(ris_type(r) for r in exported)),
                   'records_without_pmid': sum(not clean(r['pmid']) for r in exported),
                   'input_sha256': input_sha256,
                   'ris_sha256': hashlib.sha256(temps[0].read_bytes()).hexdigest(),
                   'excluded_records_sha256': hashlib.sha256(temps[1].read_bytes()).hexdigest(),
                   'output': str(args.ris_output), 'network_requests': 0}
        report = json.dumps(summary, indent=2)
        for temp, output in zip(temps, (args.ris_output, excluded_output)):
            os.link(temp, output)
            published.append((temp, output))
        for temp in temps:
            temp.unlink()
        temps.clear()
        print(report)
        print(f"RIS EXPORT COMPLETE — {len(exported)} exported; {len(excluded)} excluded for review.")
    except (OSError, ValueError, csv.Error) as exc:
        # Roll back only files created by this invocation, never existing outputs.
        rollback_errors = []
        for temp, output in reversed(published):
            try:
                output.unlink(missing_ok=True)
            except OSError as error:
                rollback_errors.append(f'{output}: {error}')
        detail = ('; rollback failed: ' + '; '.join(rollback_errors)) if rollback_errors else ''
        parser.exit(1, f'ERROR: {exc}{detail}\n')
    finally:
        for temp in temps:
            temp.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
