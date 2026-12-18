#!/usr/bin/env python3
"""Offline regression suite; retain fixtures with --evidence-dir PATH."""
import argparse
import contextlib
import csv
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/literature/export_literature_zotero_v2.py'
spec = importlib.util.spec_from_file_location('exporter', SCRIPT)
exporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exporter)
ROOT = None

class Regression(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix=self._testMethodName + '-', dir=ROOT))
        self.input = self.directory / 'inventory.tsv'
        self.output = self.directory / 'references.ris'
        self.review = self.directory / 'references_excluded.tsv'
        self.fields = sorted(exporter.REQUIRED) + ['pubmed_query_ids', 'openalex_query_ids', 'match_basis', 'review_flag']

    def row(self, rid='B1', title='Café β study'):
        row = dict.fromkeys(self.fields, '')
        row.update(record_id=rid, title=title, sources='PubMed+OpenAlex', pmid='123',
                   doi='10.123/example', openalex_id='https://openalex.org/W123',
                   pubmed_query_ids='P01', openalex_query_ids='O02', match_basis='doi',
                   review_flag='check', abstract='First line\nSecond line', authors='García J')
        return row

    def write(self, rows, fields=None):
        with self.input.open('w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=fields or self.fields, delimiter='\t')
            w.writeheader(); w.writerows(rows)

    def run_export(self, success=True):
        before = {p: p.read_bytes() for p in (self.input, self.output, self.review) if p.exists()}
        result = subprocess.run([sys.executable, str(SCRIPT), '--input', str(self.input), '--ris-output', str(self.output)], capture_output=True, text=True)
        (self.directory/'stdout.txt').write_text(result.stdout)
        (self.directory/'stderr.txt').write_text(result.stderr)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        self.assertEqual(self.input.read_bytes(), before[self.input])
        if not success:
            self.assertNotIn('SUCCESS', result.stdout)
            for p in (self.output, self.review):
                if p in before: self.assertEqual(p.read_bytes(), before[p])
                else: self.assertFalse(p.exists())
            return
        report, _ = json.JSONDecoder().raw_decode(result.stdout)
        self.assertEqual(report['records_input'], report['records_exported'] + report['records_excluded'])
        self.assertEqual(report['records_unaccounted'], 0)
        lines = self.output.read_text().splitlines()
        for tag in ('TY  - ', 'ER  - '):
            self.assertEqual(sum(line.startswith(tag) for line in lines), report['records_exported'])
        for key, path in [('input_sha256', self.input), ('ris_sha256', self.output), ('excluded_records_sha256', self.review)]:
            self.assertEqual(report[key], hashlib.sha256(path.read_bytes()).hexdigest())
        return report

    def test_missing_and_whitespace_titles(self):
        rows = [self.row(), self.row('B2', ''), self.row('B3', ' \t\n ')]
        self.write(rows); report = self.run_export()
        self.assertEqual(report['status'], 'SUCCESS_WITH_WARNINGS')
        self.assertEqual(report['exclusion_reason_counts'], {'MISSING_TITLE': 2})
        with self.review.open(newline='') as f: excluded = list(csv.DictReader(f, delimiter='\t'))
        self.assertEqual(excluded, [dict(r, exclusion_reason='MISSING_TITLE') for r in rows[1:]])

    def test_encoding_multiline_unicode_provenance(self):
        row = self.row(); self.write([row]); report = self.run_export()
        self.assertEqual(report['status'], 'SUCCESS')
        self.assertEqual(report['records_excluded'], 0)
        ris = self.output.read_text()
        for value in ['Café β study', 'García', 'PMID: 123', 'OpenAlex ID: https://openalex.org/W123', 'PubMed query IDs: P01', 'OpenAlex query IDs: O02', 'Match basis: doi', 'Review flag: check', 'First line Second line', 'DO  - 10.123/example']:
            self.assertIn(value, ris)
        original_spec = importlib.util.spec_from_file_location('original', SCRIPT.with_name('export_literature_zotero.py'))
        original = importlib.util.module_from_spec(original_spec); original_spec.loader.exec_module(original)
        self.assertEqual(self.output.read_bytes(), original.encode_record(row).encode())

    def test_missing_id(self):
        self.write([self.row(), self.row('', '')]); self.run_export(False)

    def test_duplicate_ids(self):
        self.write([self.row(), self.row()]); self.run_export(False)

    def test_duplicate_untitled_id(self):
        self.write([self.row('B1', ''), self.row()]); self.run_export(False)

    def test_short_row(self):
        self.write([self.row()]); self.input.write_text(self.input.read_text()+'B2\tbad\n'); self.run_export(False)

    def test_extra_field(self):
        self.write([self.row()]); self.input.write_text(self.input.read_text()+'\t'.join(['x']*(len(self.fields)+1))+'\n'); self.run_export(False)

    def test_broken_quotation(self):
        self.write([]); self.input.write_text(self.input.read_text()+'"unterminated'); self.run_export(False)

    def test_missing_header(self):
        row = self.row(); del row['title']; self.write([row], [f for f in self.fields if f != 'title']); self.run_export(False)

    def test_duplicate_header(self):
        self.write([], self.fields+['title']); self.run_export(False)

    def test_reserved_header(self):
        self.write([self.row()], self.fields+['exclusion_reason']); self.run_export(False)

    def test_unexpected_source_on_untitled(self):
        row = self.row('B2', ''); row['sources']='Other'; self.write([self.row(), row]); self.run_export(False)

    def test_existing_ris(self):
        self.write([self.row()]); self.output.write_bytes(b'original'); self.run_export(False)

    def test_existing_review_without_exclusions(self):
        self.write([self.row()]); self.review.write_bytes(b'original'); self.run_export(False)

    def test_dangling_symlink(self):
        self.write([self.row()]); self.review.symlink_to(self.directory/'absent'); self.run_export(False); self.assertTrue(self.review.is_symlink())

    def test_empty_inventory(self):
        self.write([]); self.run_export(False)

    def test_only_untitled(self):
        self.write([self.row(title='')]); self.run_export(False)

    def test_staging_failure(self):
        self.write([self.row()])
        with patch.object(sys, 'argv', [str(SCRIPT), '--input', str(self.input), '--ris-output', str(self.output)]), patch.object(exporter.os, 'fsync', side_effect=OSError('injected staging failure')), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error: exporter.main()
        self.assertEqual(error.exception.code, 1)
        self.assertFalse(self.output.exists()); self.assertFalse(self.review.exists())
        self.assertFalse(list(self.directory.glob('.ris-*')))

    def test_publication_collision(self):
        self.write([self.row()])
        real_link = exporter.os.link
        def concurrent_output(src, dst):
            if dst == self.review: dst.write_bytes(b'concurrent output')
            real_link(src, dst)
        with patch.object(sys, 'argv', [str(SCRIPT), '--input', str(self.input), '--ris-output', str(self.output)]), patch.object(exporter.os, 'link', side_effect=concurrent_output), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error: exporter.main()
        self.assertEqual(error.exception.code, 1)
        self.assertFalse(self.output.exists())
        self.assertEqual(self.review.read_bytes(), b'concurrent output')

    def test_publication_failure_rollback(self):
        self.write([self.row(), self.row('B2', '')])
        real_link = exporter.os.link
        def fail_second(src, dst):
            if dst == self.review: raise OSError('injected publication failure')
            real_link(src, dst)
        stdout = io.StringIO()
        with patch.object(sys, 'argv', [str(SCRIPT), '--input', str(self.input), '--ris-output', str(self.output)]), patch.object(exporter.os, 'link', side_effect=fail_second), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error: exporter.main()
        self.assertEqual(error.exception.code, 1)
        self.assertEqual(stdout.getvalue(), '')
        self.assertFalse(self.output.exists()); self.assertFalse(self.review.exists())
        self.assertFalse(list(self.directory.glob('.ris-*')))

if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--evidence-dir', type=Path)
    args, remaining = parser.parse_known_args()
    if args.evidence_dir:
        args.evidence_dir.mkdir(parents=True, exist_ok=True); ROOT = args.evidence_dir
    unittest.main(argv=[sys.argv[0]]+remaining, verbosity=2)
