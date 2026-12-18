#!/usr/bin/env python3
"""Discoveryflow: local, exact-accession matching of literature to experiments.

Matches are candidate associations, not verified evidence of data ownership.
Version 2: also matches BioSample IDs explicitly mapped in detailed SRA metadata.
No network calls, input modification or metadata correction.
"""
import argparse
import csv
import re
from collections import defaultdict, Counter
from pathlib import Path

GROUPS = {
    'bioproject': ('PRJNA', 'PRJEB', 'PRJDB'),
    'study_accession': ('SRP', 'ERP', 'DRP'),
    'experiment_accession': ('SRX', 'ERX', 'DRX'),
    'run_accession': ('SRR', 'ERR', 'DRR'),
    'sample_accession': ('SRS', 'ERS', 'DRS'),
    'biosample_accession': ('SAMN', 'SAMEA', 'SAMD'),
}
PUB_FIELDS = ['pmid', 'doi', 'year', 'epub_year', 'query_ids', 'journal', 'authors', 'title', 'abstract']
ACC_FIELDS = ['pmid', *[p for prefixes in GROUPS.values() for p in prefixes], 'epmc_datasets', 'epmc_status', 'curator_decision']
BIO_FIELDS = ['download_decision', 'sample_class', 'geo_loc_name', 'ph', 'temp', 'bioproject', 'study_accession', 'experiment_accession', 'run_accession', 'sample_accession', 'biosample_accession', 'experiment_title']
SUMMARY_FIELDS = ['literature_match_status', 'candidate_publication_count', 'candidate_pmids', 'matched_accessions', 'match_types', 'candidate_references']
LINK_FIELDS = ['experiment_accession', 'bioproject', 'study_accession', 'run_accession', 'sample_accession', 'biosample_accession', 'match_types', 'matched_accessions', 'epmc_matching_annotations', 'epmc_status', 'literature_curator_decision', 'link_verification', 'link_notes', *PUB_FIELDS]


def read_tsv(path, required):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f, delimiter='\t')
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)):
            raise ValueError(f'{path}: duplicate headers')
        missing = set(required) - set(fields)
        if missing:
            raise ValueError(f'{path}: missing headers: {", ".join(sorted(missing))}')
        rows = []
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f'{path}: malformed record near line {reader.line_num}')
            rows.append(row)
    if not rows:
        raise ValueError(f'{path}: no records')
    return fields, rows


def unique_index(rows, key):
    index = {}
    for row in rows:
        value = row[key].strip()
        if not value or value in index:
            raise ValueError(f'Blank or duplicate {key}: {value!r}')
        index[value] = row
    return index


def accessions(value, prefixes):
    # Exact accession tokens only. Never match substrings or arbitrary prose.
    pattern = re.compile(r'(?:' + '|'.join(prefixes) + r')[0-9]+')
    return {token.upper() for token in re.split(r'[\s;,|]+', value.strip()) if pattern.fullmatch(token.upper())}


RAW_FIELDS = ['experiment_accession', 'sample_accession', 'sample_external_id_1',
              'sample_external_id_1_namespace', 'study_external_id_1',
              'study_external_id_1_namespace']


def enrich_biosamples(raw_rows, exp_rows, exp_fields):
    """Require explicit, consistent mappings; do not infer aliases from prefixes."""
    if 'biosample_accession' in exp_fields:
        raise ValueError('Input already contains biosample_accession; use original review TSV.')
    mapping = {}
    sample_mapping = {}
    for row in raw_rows:
        exp = row['experiment_accession'].strip()
        sample = row['sample_accession'].strip()
        external = row['sample_external_id_1'].strip()
        namespace = row['sample_external_id_1_namespace'].strip()
        project = row['study_external_id_1'].strip()
        project_ns = row['study_external_id_1_namespace'].strip()
        if not exp:
            raise ValueError('Blank experiment accession in detailed TSV')
        if external and (namespace.casefold() != 'biosample' or not re.fullmatch(r'(?:SAMN|SAMEA|SAMD)[0-9]+', external)):
            raise ValueError(f'{exp}: invalid BioSample mapping: {external!r}, {namespace!r}')
        if project and project_ns.casefold() != 'bioproject':
            raise ValueError(f'{exp}: unexpected project namespace {project_ns!r}')
        value = (sample, external, project)
        if exp in mapping and mapping[exp] != value:
            raise ValueError(f'{exp}: conflicting duplicate accession mappings')
        mapping[exp] = value
        if sample and external:
            if sample in sample_mapping and sample_mapping[sample] != external:
                raise ValueError(f'{sample}: conflicting BioSample mappings')
            sample_mapping[sample] = external
    review_index = unique_index(exp_rows, 'experiment_accession')
    if set(mapping) != set(review_index):
        raise ValueError('Detailed and review experiment accession sets differ.')
    enriched = []
    for exp, row in review_index.items():
        sample, biosample, project = mapping[exp]
        if sample != row['sample_accession'].strip() or project != row['bioproject'].strip():
            raise ValueError(f'{exp}: sample or project differs between detailed and review TSV')
        enriched.append(dict(row, biosample_accession=biosample))
    return exp_fields + ['biosample_accession'], enriched, len(raw_rows)-len(mapping)


def build(pub_rows, acc_rows, exp_rows, exp_fields):
    pubs = unique_index(pub_rows, 'pmid')
    accs = unique_index(acc_rows, 'pmid')
    unique_index(exp_rows, 'experiment_accession')
    if pubs.keys() != accs.keys():
        raise ValueError('PubMed and accession review PMID sets differ; use corresponding files.')
    if set(exp_fields) & set(SUMMARY_FIELDS):
        raise ValueError('Input experiment table already contains literature summary columns.')
    index = defaultdict(set)
    for pmid, row in accs.items():
        for field, prefixes in GROUPS.items():
            for prefix in prefixes:
                for token in accessions(row[prefix], (prefix,)):
                    index[(field, token)].add(pmid)
    summary_rows, links = [], []
    matched_by = Counter()
    for exp in exp_rows:
        evidence = defaultdict(set)
        for field, prefixes in GROUPS.items():
            for token in accessions(exp[field], prefixes):
                for pmid in index.get((field, token), ()):
                    evidence[pmid].add((field, token))
        pmids = sorted(evidence, key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else x))
        types = set()
        tokens = set()
        refs = []
        for pmid in pmids:
            pub, acc = pubs[pmid], accs[pmid]
            matches = sorted(evidence[pmid])
            match_types = sorted({f for f, _ in matches})
            match_tokens = sorted({t for _, t in matches})
            types.update(match_types)
            tokens.update(match_tokens)
            matched_by.update(match_types)
            # Preserve only annotations containing exact matched accession tokens.
            annotations = []
            for annotation in acc['epmc_datasets'].split(';'):
                if any(re.search(r'(?<![A-Za-z0-9])'+re.escape(t)+r'(?![A-Za-z0-9])', annotation, re.I) for t in match_tokens):
                    annotations.append(annotation.strip())
            link = {f: exp[f] for f in GROUPS}
            link.update(match_types=';'.join(match_types), matched_accessions=';'.join(match_tokens),
                        epmc_matching_annotations='; '.join(annotations), epmc_status=acc['epmc_status'],
                        literature_curator_decision=acc['curator_decision'], link_verification='', link_notes='')
            link.update({f: pub[f] for f in PUB_FIELDS})
            links.append(link)
            refs.append(f'PMID {pmid}: {pub["authors"]} ({pub["year"]}) {pub["title"]}')
        row = dict(exp)
        row.update(literature_match_status='CANDIDATE_MATCH' if pmids else 'NO_EXACT_MATCH',
                   candidate_publication_count=str(len(pmids)), candidate_pmids=';'.join(pmids),
                   matched_accessions=';'.join(sorted(tokens)), match_types=';'.join(sorted(types)),
                   candidate_references=' | '.join(refs))
        summary_rows.append(row)
    # Place useful filtering and literature columns first; retain every original field.
    front = BIO_FIELDS + SUMMARY_FIELDS
    review_fields = front + [f for f in exp_fields if f not in front]
    return review_fields, summary_rows, links, matched_by


def write_new(path, fields, rows):
    with path.open('x', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter='\t', lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pubmed-tsv', required=True, type=Path)
    p.add_argument('--accession-tsv', required=True, type=Path)
    p.add_argument('--experiment-tsv', required=True, type=Path)
    p.add_argument('--detailed-sra-tsv', required=True, type=Path)
    p.add_argument('--output-dir', required=True, type=Path, help='Destination for two new TSVs; existing outputs will not be overwritten')
    a = p.parse_args()
    try:
        _, pubs = read_tsv(a.pubmed_tsv, PUB_FIELDS)
        _, accs = read_tsv(a.accession_tsv, ACC_FIELDS)
        fields, exps = read_tsv(a.experiment_tsv, [f for f in BIO_FIELDS if f != 'biosample_accession'])
        _, raw = read_tsv(a.detailed_sra_tsv, RAW_FIELDS)
        fields, exps, duplicate_count = enrich_biosamples(raw, exps, fields)
        review_fields, review, links, by_type = build(pubs, accs, exps, fields)
        dest = a.output_dir
        paths = [dest/'biological_review.tsv', dest/'literature_molecular_links.tsv']
        if any(p.exists() or p.is_symlink() for p in paths):
            raise FileExistsError('Output already exists; select a different output directory.')
        dest.mkdir(parents=True, exist_ok=True)
        write_new(paths[0], review_fields, review)
        write_new(paths[1], LINK_FIELDS, links)
    except (OSError, ValueError, csv.Error) as exc:
        p.exit(1, f'ERROR: {exc}\n')
    matched = sum(r['literature_match_status']=='CANDIDATE_MATCH' for r in review)
    multi = sum(int(r['candidate_publication_count'])>1 for r in review)
    print('LOCAL LITERATURE–MOLECULAR ACCESSION MATCHING COMPLETE')
    print(f'Detailed SRA records: {len(raw)}')
    print(f'Consistent repeated experiment mappings: {duplicate_count}')
    print(f'Experiments with BioSample: {sum(bool(r["biosample_accession"]) for r in review)}')
    print(f'Publications examined: {len(pubs)}')
    print(f'Experiments retained: {len(review)}')
    print(f'Experiments with candidate links: {matched}')
    print(f'Experiments with no exact match: {len(review)-matched}')
    print(f'Experiments with multiple candidate publications: {multi}')
    print(f'Unique linked publications: {len({r["pmid"] for r in links})}')
    print(f'Candidate experiment–publication pairs: {len(links)}')
    for field in GROUPS:
        print(f'  Pairs matching {field}: {by_type[field]} (categories can overlap)')
    print('Matches are candidates only. Missing links do not prove absence of literature.')
    print('BioSample matches use explicit mappings from detailed SRA records. Review decisions remain in the original acquisition input.')
    for path in paths:
        print(f'Output: {path}')


if __name__ == '__main__':
    main()
