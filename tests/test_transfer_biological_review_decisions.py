#!/usr/bin/env python3
"""Offline regressions. All test artifacts live beneath validation/."""
import csv
import importlib.util
import io
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
u = module('transfer', ROOT/'scripts/transfer_biological_review_decisions.py')
a = module('acquisition', ROOT/'scripts/acquire_data.py')
BASE = ROOT/'validation/approval_transfer_v0_1/regression_cases'
BASE.mkdir(parents=True, exist_ok=True)
HEAD = ['download_decision','experiment_accession','study_accession','run_accession','strategy','source','flag','sample_class','title','spots']

def row(acc='SRX1', decision='', **kw):
    return dict(zip(HEAD, [decision,acc,'SRP1','SRR1','WGS','GENOMIC','','','α\nquoted "title"\tβ','12']), **kw)

def tsv(rows, headings=HEAD):
    s = io.StringIO(newline='')
    w = csv.DictWriter(s, fieldnames=headings, delimiter='\t')
    w.writeheader(); w.writerows(rows)
    return s.getvalue().encode()

class TransferTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp(prefix=self._testMethodName+'-', dir=BASE))
        self.s, self.d = self.path/'biological.tsv', self.path/'x_review_experiments.tsv'
        self.s.write_bytes(tsv([row(decision='approved')]))
        self.d.write_bytes(tsv([row()]))
    def run_case(self, source, dest, **kw):
        self.s.write_bytes(tsv(source)); self.d.write_bytes(tsv(dest))
        return u.execute(self.s,self.d,**kw)
    def test_policy_matrix_and_normalisation(self):
        for new in ['', 'defer',' approved ', 'YES','accept','accepted','approve','Y','rejected',' REJECT ','No','n']:
            for old in ['', ' DeFer ', ' yes ', 'NO']:
                with self.subTest(new=new,old=old):
                    r=self.run_case([row(decision=new)],[row(decision=old)],apply=True)
                    nd, od=u.decision(new),u.decision(old)
                    if nd and od and nd!=od:
                        self.assertEqual(r['status'],'BLOCKED')
                    else:
                        self.assertEqual(r['status'],'APPLIED' if nd and not od else 'NO_CHANGES')
                        _,out,_,_=u.inventory(self.d.read_bytes(),'out')
                        self.assertEqual(out[0]['download_decision'],nd if nd and not od else old)
                        self.assertEqual(r['counts']['retained_decisions'],int(not nd and bool(od)))
    def test_invalid_both_inventories(self):
        for value in ['not sure','reject maybe','never','no thanks','maybe','approved!']:
            for side in [0,1]:
                rows=[[row()],[row()]]; rows[side][0]['download_decision']=value
                r=self.run_case(*rows,apply=True)
                self.assertEqual(r['status'],'BLOCKED'); self.assertEqual(len(r['invalid_decisions']),1)
                if value.startswith(('n','reject')):
                    self.assertIn('legacy',r['invalid_decisions'][0]['reason'])
    def test_reordering_multiline_unicode_and_preservation(self):
        original=[row('SRX1'),row('SRX2')]
        self.d.write_bytes(tsv(original))
        changed=[dict(original[1],download_decision='YES', spots='12.0'),dict(original[0],download_decision='reject',title='α quoted "title" β')]
        self.s.write_bytes(tsv(changed,list(reversed(HEAD))))
        r=u.execute(self.s,self.d,True)
        self.assertEqual(r['status'],'APPLIED')
        h,out,_,errors=u.inventory(self.d.read_bytes(),'output')
        self.assertEqual(h,HEAD); self.assertFalse(errors)
        for before,after in zip(original,out):
            self.assertEqual({k:v for k,v in before.items() if k!='download_decision'}, {k:v for k,v in after.items() if k!='download_decision'})
        self.assertEqual([x['download_decision'] for x in out],['rejected','approved'])
    def test_inventory_errors(self):
        cases=[[row(),row()], [row('')], [], [row('SRX2')], [row(),row('SRX2')]]
        for rows in cases:
            for side in [0,1]:
                pair=[[row()],[row()]]; pair[side]=rows
                self.assertEqual(self.run_case(*pair)['status'],'BLOCKED')
    def test_metadata_and_stale_review(self):
        for field in ['study_accession','run_accession','strategy','source','flag','title']:
            s=row(decision='approved'); s[field]='changed'
            r=self.run_case([s],[row()],apply=True)
            self.assertEqual(r['status'],'BLOCKED')
            self.assertTrue(r['metadata_discrepancies'][0]['blocking'])
        for field in ['strategy','source','flag','study_accession']:
            s=row(decision='approved'); s[field]+=' '
            self.assertEqual(self.run_case([s],[row()])['status'],'BLOCKED')
    def test_multirun_order(self):
        s,d=row(decision='approved'),row()
        s['run_accession']='SRR2 ; SRR1'; d['run_accession']='SRR1;SRR2'
        self.assertEqual(self.run_case([s],[d],apply=True)['status'],'APPLIED')
        s['run_accession']='SRR1;SRR1;SRR2'
        self.assertEqual(self.run_case([s],[d])['status'],'BLOCKED')
    def test_malformed_headers_and_rows(self):
        bad=[b'', tsv([row()])+b'extra\trow\n', tsv([row()]).replace(b'spots',b'title',1),
             tsv([row()]).replace(b'spots',b' ',1), tsv([row()]).replace(b'strategy',b'other',1),
             tsv([])+b'"unterminated', tsv([row()])+b'\n', tsv([row()]).replace(b'12',b'\x00',1)]
        for data in bad:
            for path in [self.s,self.d]:
                self.s.write_bytes(tsv([row()])); self.d.write_bytes(tsv([row()]))
                path.write_bytes(data)
                self.assertEqual(u.execute(self.s,self.d,True)['status'],'BLOCKED')
    def test_preview_backup_audit_atomic_repeat(self):
        before=(self.s.read_bytes(),self.d.read_bytes())
        self.assertEqual(u.execute(self.s,self.d)['status'],'PREVIEW')
        self.assertEqual(before,(self.s.read_bytes(),self.d.read_bytes()))
        self.assertEqual(len(list(self.path.iterdir())),2)
        replace=u.os.replace
        with patch.object(u.os,'replace',wraps=replace) as spy:
            r=u.execute(self.s,self.d,True)
        self.assertEqual(r['status'],'APPLIED'); self.assertEqual(spy.call_count,2)
        self.assertEqual(Path(r['backup_path']).read_bytes(),before[1])
        self.assertEqual(list(self.path.glob('*_review_experiments.tsv')),[self.d])
        self.assertEqual(json.loads(Path(r['audit_path']).read_text()),r)
        self.assertEqual(r['final_destination_sha256'],u.sha(self.d.read_bytes()))
        files=set(self.path.iterdir()); data=self.d.read_bytes(); mtime=self.d.stat().st_mtime_ns
        self.assertEqual(u.execute(self.s,self.d,True)['status'],'NO_CHANGES')
        self.assertEqual(files,set(self.path.iterdir())); self.assertEqual(data,self.d.read_bytes())
        self.assertEqual(mtime,self.d.stat().st_mtime_ns)
        self.s.write_bytes(tsv([row('SRX2',decision='approved')])); self.d.write_bytes(tsv([row('SRX2')]))
        r2=u.execute(self.s,self.d,True)
        self.assertNotEqual(r['backup_path'],r2['backup_path'])
    def test_publication_failures(self):
        for stage in ['backup','audit','replace','final_audit']:
            self.s.write_bytes(tsv([row(decision='approved')])); self.d.write_bytes(tsv([row()]))
            before=self.d.read_bytes(); write=u.durable_write; replace=u.os.replace
            def fail_write(path,data):
                if (stage=='backup' and path.suffix=='.bak' or stage=='audit' and path.suffix=='.json' or stage=='final_audit' and path.suffix=='.finalizing'):
                    raise OSError('injected '+stage)
                return write(path,data)
            def fail_replace(src,dst):
                if stage=='replace': raise OSError('injected replace')
                return replace(src,dst)
            with patch.object(u,'durable_write',side_effect=fail_write),patch.object(u.os,'replace',side_effect=fail_replace):
                r=u.execute(self.s,self.d,True)
            self.assertEqual(r['status'],'PUBLICATION_FAILED')
            if stage!='final_audit': self.assertEqual(before,self.d.read_bytes())
            else:
                self.assertNotEqual(before,self.d.read_bytes())
                self.assertEqual(json.loads(Path(r['audit_path']).read_text())['status'],'PREPARED')
    def test_concurrent_changes(self):
        for target in [self.s,self.d]:
            self.s.write_bytes(tsv([row(decision='approved')])); self.d.write_bytes(tsv([row()]))
            original=self.d.read_bytes(); write=u.durable_write
            def mutate(path,data):
                write(path,data)
                if path.suffix=='.json': target.write_bytes(target.read_bytes()+b'\n')
            with patch.object(u,'durable_write',side_effect=mutate): r=u.execute(self.s,self.d,True)
            self.assertEqual(r['status'],'PUBLICATION_FAILED')
            self.assertEqual(self.d.read_bytes(),original+(b'\n' if target==self.d else b''))
    def test_temporary_validation_failure(self):
        original=self.d.read_bytes(); read=u.inventory
        def corrupted(data,label):
            h,r,i,e=read(data,label)
            if label=='temporary': e.append('injected corrupt output')
            return h,r,i,e
        with patch.object(u,'inventory',side_effect=corrupted):
            result=u.execute(self.s,self.d,True)
        self.assertEqual(result['status'],'PUBLICATION_FAILED')
        self.assertEqual(self.d.read_bytes(),original)
        self.assertFalse(list(self.path.glob('*.bak')))
    def test_abrupt_termination_after_replace(self):
        replace=u.os.replace
        def interrupted(src,dst):
            replace(src,dst)
            if dst==self.d: raise KeyboardInterrupt('simulated abrupt stop')
        with patch.object(u.os,'replace',side_effect=interrupted):
            with self.assertRaises(KeyboardInterrupt): u.execute(self.s,self.d,True)
        audit=json.loads(next(self.path.glob('*.audit.json')).read_text())
        self.assertEqual(audit['status'],'PREPARED')
        self.assertEqual(audit['final_destination_sha256'],u.sha(self.d.read_bytes()))
        self.assertEqual(audit['backup_sha256'],u.sha(Path(audit['backup_path']).read_bytes()))
    def test_same_file_and_cli_failure(self):
        with self.assertRaises(ValueError): u.execute(self.d,self.d,True)
        self.s.write_bytes(tsv([row(decision='not sure')]))
        with patch('sys.stdout',io.StringIO()):
            self.assertEqual(u.main(['--biological-review',str(self.s),'--experiment-review',str(self.d)]),1)
    def test_acquisition_compatibility(self):
        comb=self.path/'sra/combined'; comb.mkdir(parents=True)
        dest=comb/'x_review_experiments.tsv'
        specs=[('explicit','approved','',False),('rejected','rejected','',False),
               ('inherited','','approved',False),('override_reject','rejected','approved',False),
               ('override_approve','approved','rejected',False),('derived_inherited','','approved',True),
               ('derived_explicit','approved','rejected',True),('multi','approved','',False),
               ('deferred','defer','approved',False)]
        original=[]; bio=[]; studies=[]
        for i,(name,decision,study,derived) in enumerate(specs):
            r=row(name); r.update(study_accession='S'+str(i),flag='DERIVED_MAG' if derived else '',sample_class='irrelevant')
            if name=='multi': r['run_accession']='SRR1;SRR2'
            if name=='explicit': r['strategy']='RNA-Seq'
            if name=='override_approve': r['source']='TRANSCRIPTOMIC'
            original.append(r); bio.append(dict(r,download_decision=decision))
            studies.append(dict(study_accession=r['study_accession'],download_decision=study))
        dest.write_bytes(tsv(original)); self.s.write_bytes(tsv(bio))
        (comb/'x_review_studies.tsv').write_bytes(tsv(studies,['study_accession','download_decision']))
        with patch.object(socket,'socket',side_effect=AssertionError('Network forbidden')):
            before,_=a.sra_selection(self.path,False)
            report=u.execute(self.s,dest,True)
            after,notes=a.sra_selection(self.path,False)
            included,_=a.sra_selection(self.path,True)
        self.assertEqual(report['status'],'APPLIED')
        self.assertEqual(set(before),{'inherited','override_reject','deferred'})
        self.assertEqual(set(after),{'explicit','inherited','override_approve','derived_explicit','multi','deferred'})
        self.assertEqual(set(included),set(after)|{'derived_inherited'})
        self.assertEqual(after['explicit'][1],'transcriptome'); self.assertEqual(after['override_approve'][1],'transcriptome')
        self.assertEqual(after['multi'][1],'dna'); self.assertEqual(report['counts']['derived_mag_explicit_approvals'],1)
        (ROOT/'validation/approval_transfer_v0_1/acquisition_compatibility.json').write_text(json.dumps(dict(specifications=specs,before=before,after=after,include_derived=included,notes=notes,network='socket creation forbidden'),indent=2))

if __name__=='__main__': unittest.main(verbosity=2)
