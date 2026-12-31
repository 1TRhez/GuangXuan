"""Small, isolated choice and batch-conflict regression tests."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE/'app'))
import library as L
import feedback as F


class ChoiceTests(unittest.TestCase):
    def setUp(self):
        data = Path(self.enterContext(tempfile.TemporaryDirectory(dir=BASE/'tests')))
        self.enterContext(patch.multiple(L, DB=data/'test.db', DATA=data))
        L.init()
        with L.connect() as cx:
            for i in range(1, 10):
                cx.execute('''INSERT INTO photos(id,path,pack,bytes,ref,meta,metrics,error,vec,kind,
                              taste_pick,gem_pick,backed,mark,active)
                              VALUES(?,?,'[]',0,?,'{}','{}',?,? ,?,?,?,?,?,?)''',
                           (str(i),str(i),int(i==4),'bad' if i==5 else '',b'x' if i!=5 else None,
                            'pick' if i<7 else 'alt',int(i==7),int(i==8),int(i==6),int(i in (3,4,5,9)),int(i!=9)))
            L.state(cx, 'summary', {'algorithm':2})

    def rows(self):
        with L.connect() as cx:
            return {row[0]:tuple(row)[1:] for row in cx.execute('SELECT id,mark,origin,mark_rev FROM photos')}

    def test_adopt_and_cancel(self):
        self.assertEqual(F.adopt()['adopted'], 1)
        self.assertEqual(F.adopt()['adopted'], 0)
        self.assertEqual(self.rows()['3'], (1,'manual',1))
        for i in ('4','5','9'):
            self.assertEqual(self.rows()[i], (1,'legacy',0))
        rev = F.mark(['3'],1)['learning']['rev']
        self.assertEqual(rev,1)
        self.assertEqual(F.mark(['3'],-1)['learning']['negative'], 1)
        out = F.mark(['3'],0)['learning']
        self.assertEqual((out['rev'],out['positive'],out['negative']), (3,0,0))
        self.assertEqual(F.mark(['4'], -1)['learning']['rev'], 3)
        self.assertEqual(F.mark(['5'], 0)['learning']['rev'], 3)
        self.assertEqual(F.Learner().pending(),'rank')

    def test_confirm_batch_atomic(self):
        # The other tab just rejected the last entry on this tab's pending list.
        F.mark(['2'],-1)
        before = self.rows()
        for conflict in ('2','3','4','5','6','7','8','9','missing','1'):
            with self.subTest(key=conflict), self.assertRaises(ValueError):
                F.mark(['1',conflict],1,'batch','tech')
            self.assertEqual(self.rows(), before)
        for lane,key in [('tech','1'),('taste','7'),('gem','8')]:
            out=F.mark([key],1,'batch',lane)['learning']
            self.assertEqual((out['positive'],out['negative'],out['rev']), (0,1,1))
        self.assertEqual(out['batch'],3)
        out=F.mark(['1'],1)['learning']
        self.assertEqual((out['positive'],out['batch'],out['rev']), (1,2,2))
        self.assertEqual(F.mark(['7'],0)['learning']['rev'],2)
        self.assertEqual(F.adopt()['learning']['batch'],1)
        self.assertEqual(self.rows()['8'],(1,'batch',0))

    def test_retrain_only_on_manual_and_recover(self):
        self.assertIsNone(F.Learner().pending())
        with L.connect() as cx:
            L.state(cx,'scan_rev',1)
        self.assertEqual(F.Learner().pending(),'rank')
        with L.connect() as cx:
            L.state(cx,'ranked_scan_rev',1)
        F.mark(['1','2'],1,'batch','tech')
        self.assertIsNone(F.Learner().pending())
        F.mark(['1'],1)
        self.assertEqual(F.Learner().pending(),'rank')
        with L.connect() as cx:
            L.state(cx,'trained_rev',1)
        self.assertIsNone(F.Learner().pending())
        F.mark(['1'],0)
        self.assertEqual(F.Learner().pending(),'rank')

    def test_invalid_manual_or_batch(self):
        for args in [(['1','2'],1),(['1'],True),(['1'],2),(['1'],1,'bad'),(['1'],1,'batch'),
                     (['1'],0,'batch','tech'),(['9'],0),(['1'],1,'manual','tech')]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                F.mark(*args)
        self.assertEqual(self.rows()['1'],(0,'legacy',0))

    def test_catalog_shared_and_invalidated(self):
        import server
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import closing
        with L.connect() as cx:
            plan = ' '.join(r[3] for r in cx.execute('EXPLAIN QUERY PLAN '+L.SHEET_QUERY))
            self.assertIn('COVERING INDEX grid_v1',plan)
        with closing(server.CatalogCache()) as cache, patch.object(server,'read_sheet',wraps=server.read_sheet) as read:
            with ThreadPoolExecutor(4) as pool:
                pages=list(pool.map(lambda _: cache.snapshot(),range(4)))
            self.assertEqual(read.call_count,1)
            self.assertTrue(all(page[0] is pages[0][0] for page in pages))
            self.assertFalse(cache.cx.in_transaction)
            F.mark(['1'],1)
            items,_,status=cache.snapshot()
            self.assertEqual(read.call_count,2)
            self.assertEqual(items[0]['mark'],1)
            self.assertEqual(status['learning']['positive'],1)
            self.assertEqual(pages[0][0][0]['mark'],0)
            with L.connect() as cx:
                cx.execute("UPDATE photos SET backed=1 WHERE id='1'")
            self.assertTrue(cache.snapshot()[0][0]['backed'])
            F.mark(['1'],0)
            self.assertEqual(cache.snapshot()[0][0]['mark'],0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
