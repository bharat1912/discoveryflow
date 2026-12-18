#!/usr/bin/env python3
"""Offline, conservative experiment decision transfer; preview unless --apply.

Publication uses a durable backup and PREPARED JSON audit before atomic replacement.
The audit then becomes APPLIED. Abrupt termination can leave a PREPARED audit with
 either old or new destination: compare its recorded checksums before recovery.
Two files cannot be published atomically together. Input hash checks detect edits
up to the final check, but cannot exclude a concurrent writer in the final race
window; investigators must stop spreadsheet editors/writers during --apply.
"""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import uuid4

VERSION = '0.1'
REQUIRED = {'download_decision', 'experiment_accession', 'study_accession',
            'run_accession', 'strategy', 'source', 'flag'}
CRITICAL = REQUIRED - {'download_decision'}
APPROVE = {'approved', 'approve', 'accept', 'accepted', 'yes', 'y'}
REJECT = {'rejected', 'reject', 'no', 'n'}
csv.field_size_limit(sys.maxsize)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def decision(value):
    value = value.strip().lower()
    if value in APPROVE:
        return 'approved'
    if value in REJECT:
        return 'rejected'
    if value in {'', 'defer'}:
        return ''
    raise ValueError('legacy rejection-prefix value requires manual clarification'
                     if value.startswith(('reject', 'no', 'n')) else 'unrecognised decision')


def inventory(data, label):
    errors, rows, index = [], [], {}
    try:
        reader = csv.reader(io.StringIO(data.decode('utf-8-sig'), newline=''), delimiter='\t', strict=True)
        headings = next(reader)
        if (not headings or any(not h or h != h.strip() or any(ord(c) < 32 for c in h) for h in headings)
                or len(headings) != len(set(headings))):
            errors.append(f'{label}: invalid or duplicate headings')
        if REQUIRED - set(headings):
            errors.append(f'{label}: missing columns {sorted(REQUIRED - set(headings))}')
        for number, values in enumerate(reader, 2):
            if len(values) != len(headings) or any('\x00' in v for v in values):
                errors.append(f'{label}: malformed record {number}')
                continue
            row = dict(zip(headings, values))
            rows.append(row)
            acc = row.get('experiment_accession', '')
            if not acc.strip() or acc != acc.strip():
                errors.append(f'{label}: empty or whitespace-padded experiment accession at record {number}')
            elif acc in index:
                errors.append(f'{label}: duplicate experiment {acc}')
            else:
                index[acc] = row
    except (UnicodeError, csv.Error, StopIteration) as exc:
        errors.append(f'{label}: unreadable TSV: {exc}')
        headings = []
    return headings, rows, index, errors


def runs(value):
    # Preserve multiplicity: duplicated run identities are not an ordering change.
    return sorted(re.split(r'[;,\s]+', value.strip())) if value.strip() else []


def formatting(a, b):
    if ' '.join(a.split()) == ' '.join(b.split()):
        return True
    try:
        return Decimal(a).is_finite() and Decimal(a) == Decimal(b)
    except InvalidOperation:
        return False


def review(source, destination):
    sh, sr, si, se = inventory(source, 'biological')
    dh, dr, di, de = inventory(destination, 'experiment')
    report = dict(version=VERSION, errors=se + de, changes=[], retained=[], conflicts=[],
                  invalid_decisions=[], metadata_discrepancies=[])
    errors = report['errors']
    if set(dh) - set(sh):
        errors.append(f'Biological inventory missing original columns: {sorted(set(dh)-set(sh))}')
    if set(si) != set(di):
        errors.append(f'Experiment sets differ; missing in biological: {sorted(set(di)-set(si))}; extra: {sorted(set(si)-set(di))}')
    decisions = {}
    for label, rows in [('biological', sr), ('experiment', dr)]:
        for row in rows:
            acc = row.get('experiment_accession', '')
            try:
                decisions[label, acc] = decision(row.get('download_decision', ''))
            except ValueError as exc:
                report['invalid_decisions'].append(dict(inventory=label, experiment=acc,
                    value=row.get('download_decision'), reason=str(exc)))
    derived = 0
    for acc in sorted(si.keys() & di.keys()):
        s, d = si[acc], di[acc]
        for field in sorted((set(sh) & set(dh)) - {'download_decision'}):
            a, b = s[field], d[field]
            if a == b:
                continue
            harmless = runs(a) == runs(b) if field == 'run_accession' else field not in CRITICAL and formatting(a, b)
            category = 'formatting' if harmless else 'acquisition_relevant' if field in CRITICAL else 'substantive_metadata'
            report['metadata_discrepancies'].append(dict(experiment=acc, field=field,
                biological=a, experiment_value=b, category=category, blocking=not harmless))
        sd, dd = decisions.get(('biological', acc)), decisions.get(('experiment', acc))
        if sd is None or dd is None:
            continue
        if sd and dd and sd != dd:
            report['conflicts'].append(dict(experiment=acc, biological=sd, existing=dd))
        elif sd and not dd:
            report['changes'].append(dict(experiment=acc, previous=d['download_decision'], new=sd))
            derived += int(sd == 'approved' and d.get('flag') == 'DERIVED_MAG')
        elif not sd and dd:
            report['retained'].append(dict(experiment=acc, existing=d['download_decision'], biological=s['download_decision']))
    report['counts'] = dict(biological_records=len(sr), experiment_records=len(dr), matching_experiments=len(si.keys() & di.keys()),
        existing_approvals=sum(v == 'approved' for (label, _), v in decisions.items() if label == 'experiment'),
        existing_rejections=sum(v == 'rejected' for (label, _), v in decisions.items() if label == 'experiment'),
        proposed_approvals=sum(c['new'] == 'approved' for c in report['changes']),
        proposed_rejections=sum(c['new'] == 'rejected' for c in report['changes']),
        unchanged_decisions=len(dr)-len(report['changes']), retained_decisions=len(report['retained']),
        conflicts=len(report['conflicts']), invalid_decisions=len(report['invalid_decisions']),
        metadata_discrepancies=len(report['metadata_discrepancies']), derived_mag_explicit_approvals=derived)
    report['warnings'] = ['Blank and deferred decisions do not override parent-study approval.',
        'Direct approval of a derived-MAG experiment permits its acquisition under the existing planner.']
    report['blocking'] = bool(errors or report['conflicts'] or report['invalid_decisions'] or
                              any(m['blocking'] for m in report['metadata_discrepancies']))
    return report, dh, dr


def durable_write(path, data):
    with open(path, 'xb') as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def execute(source, destination, apply=False):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if source == destination or os.path.samefile(source, destination):
        raise ValueError('Source and destination must be different files')
    sb, db = source.read_bytes(), destination.read_bytes()
    report, headings, rows = review(sb, db)
    report.update(source_path=str(source), destination_path=str(destination),
                  timestamp=datetime.now(timezone.utc).isoformat(), source_sha256=sha(sb), destination_sha256=sha(db))
    report['status'] = 'BLOCKED' if report['blocking'] else 'PREVIEW' if report['changes'] else 'NO_CHANGES'
    if not apply or report['blocking'] or not report['changes']:
        return report
    # Revalidate the complete snapshots before constructing the replacement.
    check, _, _ = review(source.read_bytes(), destination.read_bytes())
    if check['blocking'] or source.read_bytes() != sb or destination.read_bytes() != db:
        raise ValueError('Inputs changed during validation')
    changes = {c['experiment']: c['new'] for c in report['changes']}
    expected = [dict(r, download_decision=changes.get(r['experiment_accession'], r['download_decision'])) for r in rows]
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=headings, delimiter='\t')
    writer.writeheader()
    writer.writerows(expected)
    revised = stream.getvalue().encode('utf-8')
    token = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ') + '-' + uuid4().hex
    backup = destination.with_name(destination.name + '.' + token + '.bak')
    audit = destination.with_name(destination.name + '.' + token + '.audit.json')
    temp = None
    try:
        fd, name = tempfile.mkstemp(prefix='.decision-transfer-', dir=destination.parent)
        temp = Path(name)
        with os.fdopen(fd, 'wb') as handle:
            handle.write(revised)
            handle.flush()
            os.fchmod(handle.fileno(), stat.S_IMODE(destination.stat().st_mode))
            os.fsync(handle.fileno())
        th, tr, _, errors = inventory(temp.read_bytes(), 'temporary')
        if errors or th != headings or tr != expected:
            raise ValueError('Temporary output validation failed')
        durable_write(backup, db)
        if sha(backup.read_bytes()) != sha(db):
            raise ValueError('Backup checksum mismatch')
        report.update(status='PREPARED', backup_path=str(backup), backup_sha256=sha(db),
                      final_destination_sha256=sha(revised), audit_path=str(audit))
        durable_write(audit, (json.dumps(report, indent=2, ensure_ascii=False)+'\n').encode())
        sync_dir(destination.parent)
        if source.read_bytes() != sb or destination.read_bytes() != db:
            raise ValueError('Inputs changed before publication; destination not replaced')
        os.replace(temp, destination)
        sync_dir(destination.parent)
        if destination.read_bytes() != revised:
            raise ValueError('Published destination checksum mismatch')
        report['status'] = 'APPLIED'
        final_audit = audit.with_suffix('.finalizing')
        try:
            durable_write(final_audit, (json.dumps(report, indent=2, ensure_ascii=False)+'\n').encode())
            os.replace(final_audit, audit)
            sync_dir(destination.parent)
        finally:
            final_audit.unlink(missing_ok=True)
    except Exception as exc:
        report.update(status='PUBLICATION_FAILED', publication_error=str(exc),
                      recovery='Inspect destination checksum, backup and PREPARED audit; replacement may already have occurred.')
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--version', action='version', version=f'%(prog)s {VERSION}')
    parser.add_argument('--biological-review', required=True, type=Path, help='Enriched source TSV')
    parser.add_argument('--experiment-review', required=True, type=Path, help='Original acquisition experiment TSV')
    parser.add_argument('--apply', action='store_true', help='Apply validated decisions with backup and JSON audit (default: read-only preview)')
    args = parser.parse_args(argv)
    try:
        report = execute(args.biological_review, args.experiment_review, args.apply)
    except (OSError, ValueError) as exc:
        report = dict(status='ERROR', error=str(exc))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 1 if report['status'] in {'BLOCKED', 'ERROR', 'PUBLICATION_FAILED'} else 0


if __name__ == '__main__':
    sys.exit(main())
