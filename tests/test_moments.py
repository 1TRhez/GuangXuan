"""Offline burst tests. The ranking fixture patches connect() to :memory:."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ranking as fixture
import moments


def face(state='睁眼', eyes=None, size=.25, smile=False):
    return dict(state=state, eyeScores=eyes, box=[.2,.2,.2+size,.2+size], smile=smile)


def frame(name, *people, **extra):
    hints = dict(people=people, **extra)
    return dict(path=name, quality=56., sharp=80, exp=80, issue='', m={'insights':hints})


def native(sharp, **kw):
    return dict(dict(native=True, width=6000, height=4000, label='主脸', source='JPEG', sharp=sharp, eye=None), **kw)


class MomentTests(unittest.TestCase):
    def test_burst_versus_multiple_people(self):
        frames = [frame('a',face('疑似闭眼'),face()), frame('b',face(),face('疑似闭眼')),
                  frame('c',face()), frame('d',face(),face('看不清'),detected=9),
                  frame('e',face(),face())]
        moments.order(frames)
        self.assertEqual(frames[0]['path'],'e')
        reports = {f['path']:f['moment'] for f in frames}
        self.assertLess(reports['a']['score'],reports['b']['score'])
        self.assertEqual(reports['d']['unknown'],8)
        self.assertEqual(reports['c']['score'],reports['d']['score'])
        self.assertFalse(reports['c']['groupPhoto'])
        moments.order([frames[0]])
        self.assertTrue(frames[0]['moment']['groupPhoto'])
        self.assertFalse(frames[0]['moment']['closeCall'])

    def test_bystander_eye_and_expression(self):
        frames = [frame('a',face()),frame('b',face(),face('疑似闭眼',size=.03)),
                  frame('c',face(eyes=[95,55])),frame('d',face(eyes=[None,0])),
                  frame('e',face(eyes=[95,55],smile=True)),frame('f',face(eyes=[25,30]))]
        moments.order(frames)
        reports = {f['path']:f['moment'] for f in frames}
        self.assertLessEqual(reports['a']['score']-reports['b']['score'],1)
        self.assertEqual(reports['a']['score'],reports['d']['score'])
        self.assertEqual(reports['b']['closed'],1)
        self.assertEqual(frames[0]['path'],'e')
        self.assertTrue(reports['e']['closeCall'] and reports['c']['closeCall'])
        self.assertFalse(reports['f']['closeCall'])

    def test_comparable_native_only(self):
        a = frame('a',nativeReview=native(20,eye=99))
        b = frame('b')
        for entry in (None, native(90,native=False),native(90,width=3000),native(90,label='动物'),
                      native(90,source='TIFF'),native(None),native(float('nan'))):
            b['m']['insights']['nativeReview'] = entry
            frames = [a,b]
            moments.order(frames)
            self.assertFalse(any(f['moment']['usesNative'] for f in frames))
            self.assertEqual(frames[0]['path'],'a')
        b['m']['insights']['nativeReview'] = native(90)
        moments.order(frames)
        self.assertTrue(all(f['moment']['usesNative'] for f in frames))
        self.assertEqual(frames[0]['path'],'b')
        moments.order([a]); self.assertFalse(a['moment']['usesNative'])

    def test_defects_are_advisory(self):
        frames = [frame('a',issues=['严重模糊']),frame('b',issues=['疑似拖影']),frame('c')]
        moments.order(frames)
        self.assertEqual([r['path'] for r in frames],['b','c','a'])
        self.assertEqual(frames[0]['moment']['score'],frames[1]['moment']['score'])
        self.assertIn('严重模糊',frames[-1]['moment']['reasons'])
        for issue in moments.FLAT:
            row = frame('a',issues=[issue],target={'sharp':90})
            row['exp'] = 95
            moments.order([row]); reasons = row['moment']['reasons']
            self.assertNotIn('预览曝光较稳',reasons)
            self.assertNotIn('主体细节清晰',reasons)

    def test_database_and_rank_mapping(self):
        db = fixture.TestRanking()
        db.setUp(); self.addCleanup(db.doCleanups)
        db.cx.execute('ALTER TABLE photos ADD COLUMN moment TEXT')
        for name,sharp,exp in [('a',40,0),('b',80,0),('c',80,85)]:
            db.add(name,mark=-1 if name=='b' else 0)
            m = json.loads(db.item(name)['metrics'])
            m['insights'] = dict(target=dict(sharp=sharp,dark=0,bright=exp,label='主脸'), people=[face(),face()])
            db.cx.execute('UPDATE photos SET metrics=? WHERE id=?',(json.dumps(m),name))
        db.add('bad',unreadable=True)
        db.rank()
        b = db.item('b')
        self.assertEqual(b['rk'],1)
        self.assertEqual(b['mark'],-1)
        self.assertIn('同组 1/3',b['reason'])
        self.assertTrue(json.loads(b['moment'])['groupPhoto'])
        self.assertEqual(json.loads(db.item('bad')['moment']),{})
        count = db.cx.total_changes
        db.rank(); self.assertEqual(db.cx.total_changes-count,4)
        # A change to the report alone must still be persisted.
        db.cx.execute("UPDATE photos SET moment='{}' WHERE id='b'"); db.cx.commit()
        db.rank(); self.assertEqual(db.item('b')['moment'],b['moment'])


if __name__=='__main__':
    unittest.main()
