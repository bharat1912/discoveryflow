"""Offline regression suite: python3 -B -m unittest discover -s tests/sra_summary_v2 -v."""
import csv
import importlib.util
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


candidate = load('candidate', 'scripts/summarise_sra_results_v2.py')
linker = load('linker', 'scripts/literature/link_literature_to_molecular_data_v2.py')
acquire = load('acquire', 'scripts/acquire_data.py')


def run(n=1, acc='SRR1', spots='10', bases='100'):
    return {f'run_{n}_accession': acc, f'run_{n}_total_spots': spots,
            f'run_{n}_total_bases': bases}


def write(path, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w', newline='') as f:
        w = csv.DictWriter(f, fields, delimiter='\t')
        w.writeheader()
        w.writerows(rows)


def read(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f, delimiter='\t'))


def cli(src, out, script='summarise_sra_results_v2.py', places=()):
    args = [sys.executable, '-B', str(ROOT / 'scripts' / script), '--results', str(src), '--outdir', str(out)]
    if places:
        args += ['--places', *places]
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


class RunTests(unittest.TestCase):
    def test_one(self):
        self.assertEqual(candidate.summarise_runs([run()]), dict(run_accession='SRR1', spots='10', bases='100', n_runs=1, run_stats_status='COMPLETE', run_stats_notes=''))

    def test_two(self):
        r = candidate.summarise_runs([run() | run(2, 'SRR2', '20', '200')])
        self.assertEqual((r['run_accession'], r['n_runs'], r['spots'], r['bases']), ('SRR1; SRR2', 2, '30', '300'))

    def test_many_nonconsecutive_numeric_order(self):
        r = candidate.summarise_runs([run(12, 'DRR3') | run(2, 'ERR2') | run()])
        self.assertEqual((r['run_accession'], r['spots'], r['bases']), ('SRR1; ERR2; DRR3', '30', '300'))

    def test_duplicate_rows_and_columns(self):
        r = candidate.summarise_runs([run(), run(), run(5), run(2)])
        self.assertEqual((r['n_runs'], r['spots'], r['bases']), (1, '10', '100'))

    def test_different_rows(self):
        r = candidate.summarise_runs([run(), run(1, 'ERR2'), run(9, 'DRR3')])
        self.assertEqual((r['n_runs'], r['spots']), (3, '30'))

    def test_missing_no_partial_total(self):
        r = candidate.summarise_runs([run() | run(2, 'SRR2', '', '200')])
        self.assertEqual((r['spots'], r['bases'], r['run_stats_status']), ('', '300', 'MISSING'))

    def test_recovered_duplicate(self):
        r = candidate.summarise_runs([run(spots='', bases='NA'), run(3)])
        self.assertEqual((r['spots'], r['bases'], r['run_stats_status']), ('10', '100', 'COMPLETE'))
        self.assertIn('recovered', r['run_stats_notes'])

    def test_conflict(self):
        r = candidate.summarise_runs([run(), run(4, spots='11')])
        self.assertEqual((r['spots'], r['bases'], r['run_stats_status']), ('', '100', 'CONFLICTING'))
        self.assertIn('10, 11', r['run_stats_notes'])

    def test_invalid_including_duplicate(self):
        for value in ('bad', '-1', '1.5', 'Infinity', '1_000', '1,000'):
            with self.subTest(value=value):
                r = candidate.summarise_runs([run(), run(3, spots=value)])
                self.assertEqual((r['spots'], r['bases'], r['run_stats_status']), ('', '100', 'INVALID'))

    def test_exact_decimal_large_and_zero(self):
        r = candidate.summarise_runs([run(spots='12345.0', bases='900719925474099312345678901234567890.0'), run(2, 'SRR2', '0', '1e2')])
        self.assertEqual(r['spots'], '12345')
        self.assertEqual(r['bases'], '900719925474099312345678901234567990')
        self.assertEqual(r['run_stats_status'], 'COMPLETE')

    def test_single_run_decimal_representation_preserved(self):
        r = candidate.summarise_runs([run(spots='12345.0', bases='9007199254740993.0'), run(3, spots='12345', bases='9007199254740993')])
        self.assertEqual((r['spots'], r['bases'], r['run_stats_status']), ('12345.0', '9007199254740993.0', 'COMPLETE'))

    def test_absent_accessions(self):
        for rows in ([{}], [run(acc='')], [run(acc='NaN')]):
            r = candidate.summarise_runs(rows)
            self.assertEqual((r['n_runs'], r['spots'], r['bases'], r['run_stats_status']), (0, '', '', 'NO_RUNS'))

    def test_bad_accession_and_normalization(self):
        r = candidate.summarise_runs([run(acc=' srr1 '), run(2, 'SRR1')])
        self.assertEqual((r['n_runs'], r['run_accession']), (1, 'SRR1'))
        for acc in ('SRX1', 'SRR1; SRR2', 'SRR1junk'):
            r = candidate.summarise_runs([run(), run(2, acc)])
            self.assertEqual((r['spots'], r['bases'], r['run_stats_status']), ('', '', 'INVALID'))

    def test_combined_status(self):
        r = candidate.summarise_runs([run(spots='', bases='bad'), run(2, 'SRR2'), run(3, 'SRR2', '11')])
        self.assertEqual(r['run_stats_status'], 'MISSING; CONFLICTING; INVALID')


class IntegrationTests(unittest.TestCase):
    def test_preservation_and_optional_geography(self):
        rows = []
        for i, title, org, source, loc in [(1, 'normal', 'Fervidobacterium', 'GENOMIC', 'Iceland'), (2, 'MAG', 'metagenome', 'METAGENOMIC', 'USA'), (3, 'recovered from SRX99 metagenome', 'unknown', 'GENOMIC', '')]:
            rows.append(dict(experiment_accession=f'SRX{i}', study_accession=f'SRP{i}', query_id='q1', query_text='query', sample_title=title, sample_scientific_name=org, experiment_library_source=source, sample_attributes_1_tag='geo_loc_name', sample_attributes_1_value=loc, **run(acc=f'SRR{i}')))
        rows.append(dict(rows[0], query_id='q2', query_text='second query'))
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            src = base / 'input.tsv'
            write(src, rows)
            for places in ((), ('Iceland',)):
                old, new = base / ('old' + str(len(places))), base / ('new' + str(len(places)))
                old.mkdir(); new.mkdir()
                cli(src, old, 'summarise_sra_results.py', places)
                for suffix, key in [('experiments', 'experiment_accession'), ('studies', 'study_accession')]:
                    name = f'input_review_{suffix}.tsv'
                    seed = read(old / name)
                    for i, row in enumerate(seed):
                        row['download_decision'] = ['approved', 'reject', ''][i]
                        if suffix == 'experiments':
                            row['sample_class'] = ['metagenome', 'pure_culture', 'unclear'][i]
                    write(old / name, seed); write(new / name, seed)
                cli(src, old, 'summarise_sra_results.py', places)
                cli(src, new, places=places)
                before, after = read(old / 'input_review_experiments.tsv'), read(new / 'input_review_experiments.tsv')
                self.assertEqual(list(after[0]), list(before[0]) + ['n_runs', 'run_stats_status', 'run_stats_notes'])
                self.assertEqual(before, [{k: row[k] for k in before[0]} for row in after])
                self.assertEqual((old / 'input_review_studies.tsv').read_bytes(), (new / 'input_review_studies.tsv').read_bytes())
                if places:
                    self.assertEqual({r['place_match'] for r in after}, {'IN_PLACE', 'OTHER_PLACE', 'UNKNOWN_LOCATION'})
                cli(src, new, places=places)
                self.assertEqual(after, read(new / 'input_review_experiments.tsv'))

    def test_second_run_literature_match(self):
        pub = dict.fromkeys(linker.PUB_FIELDS, '') | {'pmid': '123'}
        acc = dict.fromkeys(linker.ACC_FIELDS, '') | {'pmid': '123', 'SRR': 'SRR4298645'}
        exp = dict.fromkeys(linker.GROUPS, '') | {'experiment_accession': 'SRX2193255'}
        exp.update(candidate.summarise_runs([run(acc='SRR4298644') | run(2, 'SRR4298645')]))
        _, summaries, links, counts = linker.build([pub], [acc], [exp], list(exp))
        self.assertEqual(summaries[0]['literature_match_status'], 'CANDIDATE_MATCH')
        self.assertEqual(len(links), 1)
        self.assertEqual((links[0]['matched_accessions'], links[0]['match_types']), ('SRR4298645', 'run_accession'))
        exp['run_accession'] = 'SRR4298644'
        self.assertEqual(linker.build([pub], [acc], [exp], list(exp))[1][0]['literature_match_status'], 'NO_EXACT_MATCH')

    def test_acquisition_offline(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td)
            d = project / '01_discovery'
            comb = d / 'sra' / 'combined'
            comb.mkdir(parents=True)
            exp = dict(experiment_accession='SRX2193255', study_accession='SRP090507', download_decision='approved', strategy='RNA-Seq', source='TRANSCRIPTOMIC', flag='')
            exp.update(candidate.summarise_runs([run(acc='SRR4298644') | run(2, 'SRR4298645')]))
            write(comb / 'test_review_experiments.tsv', [exp, dict(exp, experiment_accession='SRX999', download_decision='reject')])
            write(comb / 'test_review_studies.tsv', [dict(study_accession='SRP090507', download_decision='approved')])
            response = 'run_accession\texperiment_accession\tlibrary_layout\tfastq_bytes\tfastq_md5\tfastq_ftp\n'
            for acc, size in [('SRR4298644', 1414324087), ('SRR4298645', 1383397445)]:
                response += f'{acc}\tSRX2193255\tSINGLE\t{size}\t\tftp.example/{acc}.fastq.gz\n'
            with patch.object(acquire, 'http_get', return_value=SimpleNamespace(text=response)) as http, patch.object(acquire.time, 'sleep'), patch.object(acquire, 'fetch', side_effect=AssertionError('download forbidden')), patch('sys.stdout', new_callable=io.StringIO):
                plan, notes = acquire.plan_sra(d, project, False)
            http.assert_called_once()
            self.assertEqual(http.call_args.kwargs['params']['accession'], 'SRX2193255')
            self.assertEqual([r['run'] for r in plan], ['SRR4298644', 'SRR4298645'])
            self.assertEqual(sum(int(r['bytes']) for r in plan), 2797721532)
            self.assertTrue(all(r['status'] == 'OK' and r['note'] == 'SINGLE' for r in plan))
            self.assertFalse((project / '02_raw_data').exists())


if __name__ == '__main__':
    unittest.main()
