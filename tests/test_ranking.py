"""Offline ranking checks. Each test uses a brand new in-memory database."""
import contextlib
import io
import json
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'app'))
import library
import ranking as R
import numpy as np


class TestRanking(unittest.TestCase):
    def setUp(self):
        self.cx = sqlite3.connect(':memory:')
        self.addCleanup(self.cx.close)
        self.cx.row_factory = sqlite3.Row
        self.cx.executescript('''
            CREATE TABLE photos(id TEXT PRIMARY KEY, path TEXT, pack TEXT, bytes INTEGER,
              ref INTEGER, meta TEXT, metrics TEXT, error TEXT, vec BLOB, active INTEGER DEFAULT 1,
              score INTEGER DEFAULT 0, sharp INTEGER DEFAULT 0, exposure INTEGER DEFAULT 0,
              style INTEGER, reason TEXT, grp TEXT, rk INTEGER, kind TEXT, mark INTEGER DEFAULT 0,
              backed INTEGER DEFAULT 0, origin TEXT DEFAULT 'legacy', mark_rev INTEGER DEFAULT 0,
              tech INTEGER DEFAULT 0, taste INTEGER DEFAULT 0, gem INTEGER DEFAULT 0,
              taste_pick INTEGER DEFAULT 0, gem_pick INTEGER DEFAULT 0, pref INTEGER);
            CREATE TABLE state(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        ''')
        patch = mock.patch.object(R, 'connect', self.connection)
        patch.start()
        self.addCleanup(patch.stop)
        library.state(self.cx, 'feedback_rev', 0)
        library.state(self.cx, 'scan_rev', 11)
        self.cx.commit()

    @contextlib.contextmanager
    def connection(self):
        with self.cx:
            yield self.cx

    def add(self, name, vec=(1, 0, 0), *, ref=0, day=3, sec=0, idx=None, bad=False,
            mark=0, origin='legacy', rev=0, face=False, soft=False, unreadable=False):
        n = self.cx.execute('SELECT count(*) FROM photos').fetchone()[0] if idx is None else idx
        metrics = dict(q=[0, 0, 0, 2, 4] if bad else [12, 40, 113, 175, 231],
                       low=.99 if bad else 0., high=.0, side=896,
                       face=[115, 20, 330, 204] if face else None, local=1.85 if face else None,
                       best=1.77 if soft else 2.48, edge=1.25, tint=[n%256]*108, hash=73+n)
        meta = dict(camera='X', date=f'2026-01-{day:02d} 02:04:{sec:02d}.000')
        pack = [[name, 5000+n, 42]]
        self.cx.execute('''INSERT INTO photos(id,path,pack,bytes,ref,meta,metrics,error,vec,mark,origin,mark_rev)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
            (name,name,json.dumps(pack),5000+n,ref,json.dumps(meta),json.dumps(metrics),
             '无法预览' if unreadable else '', np.array(vec,dtype='<f4').tobytes(),mark,origin,rev))
        self.cx.commit()

    def feedback(self, name, mark, origin='manual', rev=None):
        seq = library.get_state(self.cx, 'feedback_rev')+1
        version = seq if rev is None else rev
        self.cx.execute('UPDATE photos SET mark=?,origin=?,mark_rev=? WHERE id=?',
                        (mark,origin,version if mark else 0,name))
        library.state(self.cx,'feedback_rev',seq)
        self.cx.commit()

    def rank(self, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            return R.rank(**kwargs)

    def item(self, name):
        return dict(self.cx.execute('SELECT * FROM photos WHERE id=?',(name,)).fetchone())

    def result(self, fields=R.COLUMNS):
        return [tuple(x) for x in self.cx.execute('SELECT id,'+','.join(fields)+' FROM photos ORDER BY id')]

    def test_group_blinks_and_uncertainty(self):
        for name,states,flag in [('a',['看不清'],'眼睛待确认'),('b',['睁眼','疑似闭眼'],'疑似闭眼'),
                                 ('c',['疑似闭眼','睁眼'],'疑似闭眼'),('d',['睁眼','睁眼'],'检测到的脸均睁眼')]:
            self.add(name,face=True)
            metrics=json.loads(self.item(name)['metrics'])
            metrics['insights']=dict(flags=[flag],people=[dict(state=s) for s in states])
            self.cx.execute('UPDATE photos SET metrics=? WHERE id=?',(json.dumps(metrics),name))
        self.cx.commit()
        self.rank()
        a,b,c,d=map(self.item,'abcd')
        self.assertEqual(a['tech'],d['tech'])
        self.assertEqual(b['tech'],d['tech'])
        self.assertLess(c['tech'],d['tech'])
        self.assertEqual(d['rk'],1)
        self.assertTrue(all(not r['mark'] for r in (a,b,c,d)))

    def test_manual_positive_and_negative_isolated_undo(self):
        self.add('a/positive.nef')
        self.add('b/like.nef',(.99,.01,0))
        self.add('c/negative.nef',(0,1,0))
        self.add('d/dislike.nef',(.01,.99,0))
        self.add('e/other.nef',(0,0,1))
        self.rank()
        before = self.result()
        tech = ('tech','sharp','exposure','kind','grp','rk')
        fixed = self.result(tech)
        self.feedback('a/positive.nef',1)
        self.feedback('c/negative.nef',-1)
        rep=self.rank()
        self.assertEqual((rep['choices'], rep['negatives']), (1,1))
        self.assertGreater(self.item('b/like.nef')['pref'], 50)
        self.assertLess(self.item('d/dislike.nef')['pref'], 50)
        self.assertGreater(self.item('b/like.nef')['pref']-50,50-self.item('d/dislike.nef')['pref'])
        self.assertIsNone(self.item('a/positive.nef')['pref'])
        self.assertIsNone(self.item('e/other.nef')['pref'])
        self.assertEqual(self.item('c/negative.nef')['taste_pick'],0)
        self.assertEqual(self.item('c/negative.nef')['gem_pick'],0)
        self.assertEqual(self.result(tech),fixed)
        self.feedback('a/positive.nef',0)
        self.feedback('c/negative.nef',0)
        self.rank()
        self.assertEqual(self.result(),before)
        self.assertEqual(library.get_state(self.cx,'trained_rev'),4)
        self.assertEqual(library.get_state(self.cx,'ranked_scan_rev'),11)
        self.assertEqual(library.get_state(self.cx,'ranking_epoch'),3)

    def test_batch_legacy_unmarked_and_reference_never_train(self):
        self.add('exemplar/a.nef',ref=1,day=2)
        self.add('unselected/b.nef')
        self.add('old/c.nef')
        self.add('batch/d.nef')
        self.add('manual/e.nef')
        self.rank(); before=self.result()
        self.feedback('exemplar/a.nef',1)
        self.feedback('old/c.nef',1,origin='legacy')
        self.feedback('batch/d.nef',1,origin='batch')
        self.feedback('manual/e.nef',0)
        rep=self.rank()
        self.assertEqual((rep['choices'],rep['negatives']),(0,0))
        self.assertEqual(before,self.result())
        self.feedback('batch/d.nef',-1,origin='batch')
        self.feedback('old/c.nef',-1,origin='legacy')
        self.rank();self.assertEqual(before,self.result())
        for name in ['unselected/b.nef','old/c.nef','batch/d.nef']:
            self.assertIsNone(self.item(name)['pref'])

    def test_manual_imbalance_recent_events_and_repeat(self):
        self.add('target/a.nef')
        self.add('positive/b.nef',mark=1,origin='manual',rev=1)
        for i in range(125):
            self.add(f'neg-{i}/n.nef',(0,1,0),mark=-1,origin='manual',rev=i+2)
        self.rank(); old=self.item('target/a.nef')['pref']
        self.feedback('positive/b.nef',1,rev=127)
        self.rank(); fresh=self.item('target/a.nef')['pref']
        self.assertTrue(50 < old < fresh < 80)
        before=self.result()
        changes=self.cx.total_changes
        self.rank();self.assertEqual(self.cx.total_changes-changes,4)
        self.assertEqual(self.result(),before)

    def test_technical_taste_gem_and_review(self):
        rng=np.random.default_rng(48)
        self.add('ref/r.jpg',ref=1)
        for i in range(32):
            self.add(f'session/{i}.nef',rng.normal(size=3),sec=i,face=i%3==1,soft=i%2==1)
        self.add('bad/blank.nef',bad=True)
        self.add('bad/unreadable.nef',unreadable=True)
        rep=self.rank()
        self.assertEqual(rep['algorithm'],2)
        self.assertTrue(rep['gem_picks']>0 and rep['taste_picks']>0 and rep['kinds']['pick']>0)
        self.assertEqual(self.item('bad/unreadable.nef')['score'],0)
        for r in self.cx.execute('SELECT * FROM photos'):
            if r['ref'] or r['kind']=='review':
                self.assertFalse(r['taste_pick'] or r['gem_pick'] or r['kind']=='pick')
            if r['gem_pick']:
                self.assertFalse(r['taste_pick'] or r['kind']=='pick')
            if r['kind']=='pick':
                self.assertEqual(r['rk'],1)
            if not r['error']:
                sharp,exposure,contrast,_=R.base_scores(json.loads(r['metrics']))
                pref=r['style'] if r['style'] is not None else 50
                self.assertEqual(r['score'],round(.36*sharp+.22*exposure+.12*contrast+.30*pref))
                self.assertAlmostEqual(r['taste'],.4*r['tech']+.6*pref,delta=.71)
        self.rank(exclude_same_day=True)
        self.assertIsNone(self.item('session/1.nef')['style'])

    def test_no_duplicate_recommendations_or_copy_feedback(self):
        self.add('one/a.nef',idx=1)
        self.add('two/copy.nef',idx=1)
        self.add('three/alternative.nef',idx=2)
        self.feedback('one/a.nef',1)
        self.rank()
        duplicate=[self.item(n) for n in ['one/a.nef','two/copy.nef']]
        self.assertEqual(sum(bool(r['kind']=='pick' or r['taste_pick'] or r['gem_pick']) for r in duplicate),1)
        self.assertNotEqual(duplicate[0]['grp'],duplicate[1]['grp'])
        self.assertIsNone(duplicate[1]['pref'])
        self.assertGreater(self.item('three/alternative.nef')['pref'],50)

    def test_no_writes_after_feedback_or_scan_changes(self):
        self.add('test/a.nef')
        old=R._calculate
        for key in ['feedback_rev','scan_rev']:
            def change(*args):
                self.assertFalse(self.cx.in_transaction)
                library.state(self.cx,key,library.get_state(self.cx,key)+1)
                self.cx.commit()
                return old(*args)
            before=self.result()
            with mock.patch.object(R,'_calculate',change):
                self.assertIsNone(self.rank())
            self.assertEqual(self.result(),before)
            self.assertIsNone(library.get_state(self.cx,'ranking_epoch'))
            self.assertIsNone(library.get_state(self.cx,'summary'))

    def test_no_vector_or_eligible_labels(self):
        self.add('bad/a.jpg',unreadable=True,mark=1,origin='manual')
        self.add('bad/b.jpg',vec=(0,0,0),mark=-1,origin='manual')
        rep=self.rank()
        self.assertEqual((rep['valid'],rep['unreadable'],rep['choices'],rep['negatives']),(0,2,0,0))
        self.assertEqual(rep['kinds'],{'review':2})


if __name__=='__main__':
    unittest.main(verbosity=2)
