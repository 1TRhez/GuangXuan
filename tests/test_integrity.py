"""Synthetic fixtures only; no real DATA, gallery or backup writes. No model downloads."""
import contextlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

BASE=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(BASE/'app'))
import library as lib
import vault
import indexer


class FakeVector:
    def astype(self,kind):
        return self
    def tobytes(self):
        return b'\0'*1536


class FakeModel:
    def __init__(self, cpu=False):
        self.dino=types.SimpleNamespace(get_providers=lambda:['test'])
    def analyse(self, image):
        return {},object(),b'preview'+image.tobytes()
    def embed(self,items):
        return [FakeVector() for _ in items]


class IntegrityTest(unittest.TestCase):
    def setUp(self):
        guard=contextlib.ExitStack()
        self.addCleanup(guard.close)
        tests=BASE/'tests'
        self.assertEqual(tests.resolve(strict=True),tests)
        tmp=guard.enter_context(tempfile.TemporaryDirectory(prefix='_test_integrity_',dir=tests))
        t=Path(tmp)
        self.assertEqual(t.resolve(strict=True).parent,tests)
        self.assertTrue(t.name.startswith('_test_integrity_'))
        self.src=t/'source';self.dst=t/'vault';self.data=t/'data'
        for d in (self.src,self.dst,self.data):
            d.mkdir()
        guard.enter_context(mock.patch.object(lib,'VOLUMES',{p:lib.serial(p) for p in (self.src,self.dst)}))
        for module in (lib,vault,indexer):
            for key,value in [('ROOT',self.src),('DEST',self.dst),('DATA',self.data),('DB',self.data/'test.db')]:
                if hasattr(module,key):
                    guard.enter_context(mock.patch.object(module,key,value))
        # Exercise schema migration and ensure pre-upgrade decisions survive.
        with lib.connect() as cx:
            cx.execute('''CREATE TABLE photos(
                id TEXT PRIMARY KEY,path TEXT NOT NULL,pack TEXT NOT NULL,bytes INTEGER NOT NULL,
                ref INTEGER NOT NULL,meta TEXT NOT NULL,metrics TEXT NOT NULL,error TEXT NOT NULL,
                vec BLOB,active INTEGER DEFAULT 1,score INTEGER DEFAULT 0,sharp INTEGER DEFAULT 0,
                exposure INTEGER DEFAULT 0,style INTEGER,reason TEXT DEFAULT '等待评分',
                grp TEXT,rk INTEGER DEFAULT 1,kind TEXT DEFAULT 'review',mark INTEGER DEFAULT 0,
                backed INTEGER DEFAULT 0)''')
            cx.execute("INSERT INTO photos(id,path,pack,bytes,ref,meta,metrics,error,mark,active) VALUES('old','old','[]',0,0,'{}','{}','',-1,0)")
        lib.init()
        lib.init()
        self.main=self.src/'A.NEF'
        self.main.write_bytes(b'raw')

    def job(self):
        ids={}
        jobs=lib.list_files(ids)
        job=next(j for j in jobs if j[2][0][0]==self.main.name)
        return job,ids

    def scan(self):
        (_,key,pack),ids=self.job()
        # Use deterministic dummy pixels to test real batch persistence without loading models.
        thumb=b'preview'+self.main.read_bytes()
        row=(key,self.main.name,json.dumps(pack),sum(s for _,s,_ in pack),0,'{}','{}','')
        indexer.write_batch([(row,object(),thumb)],FakeModel(),ids)
        return key

    def current(self):
        with lib.connect() as cx:
            rows=cx.execute('SELECT * FROM photos WHERE path=? AND active=1',(self.main.name,)).fetchall()
            self.assertEqual(len(rows),1)
            return dict(rows[0])

    def test_migrate_pack_recheck_and_mid_copy_change(self):
        with lib.connect() as cx:
            legacy=cx.execute("SELECT * FROM photos WHERE id='old'").fetchone()
            self.assertEqual((legacy['origin'],legacy['mark'],legacy['mark_rev']),('legacy',-1,0))
            self.assertIn('feedback_idx',{r[1] for r in cx.execute('PRAGMA index_list(photos)')})
        key=self.scan()
        vault.mark([key],1)
        extras=['a.jpg','A.XmP','a.NEF.XMP','A.JPG.xmp','a.jpg.dop','A.AAE']
        for name in extras:
            (self.src/name).write_bytes(name.encode())
        self.assertTrue(vault.backup([key])['errors'])
        self.assertEqual(list(self.dst.iterdir()),[])
        self.assertFalse(self.current()['backed'])
        key=self.scan()
        members=json.loads(self.current()['pack'])
        self.assertEqual({p for p,_,_ in members},{self.main.name,*extras})
        self.assertEqual(members,lib.current_group(self.main,self.src))
        save=vault.save_one
        def change(entry):
            result=save(entry)
            if entry==members[-1]:
                (self.src/'A.NEF.dop').write_bytes(b'mid-copy change')
            return result
        with mock.patch.object(vault,'save_one',change):
            self.assertTrue(vault.backup([key])['errors'])
        self.assertFalse(self.current()['backed'])
        key=self.scan()
        self.assertEqual(vault.backup([key])['copied'],1)
        self.assertTrue(self.current()['backed'])
        self.assertEqual({p.name for p in self.dst.iterdir()},{self.main.name,*extras,'A.NEF.dop'})

    def test_p_x_clear_and_reusing_older_version(self):
        first=self.scan();vault.mark([first],1)
        old=self.current()
        self.assertEqual(vault.backup([first])['copied'],1)
        xmp=self.src/'A.xmp';xmp.write_bytes(b'one')
        second=self.scan()
        self.assertNotEqual(first,second)
        row=self.current()
        self.assertEqual((row['mark'],row['origin'],row['mark_rev'],row['backed']),(1,old['origin'],old['mark_rev'],0))
        vault.mark([second],-1);new=self.current()
        xmp.rename(self.src/'unused.txt')
        self.assertEqual(self.scan(),first)
        row=self.current()
        self.assertEqual((row['mark'],row['origin'],row['mark_rev'],row['backed']),(-1,new['origin'],new['mark_rev'],0))
        with lib.connect() as cx:
            self.assertEqual(tuple(cx.execute('SELECT mark,backed FROM photo_history WHERE id=?',(first,)).fetchone()),(1,1))
            self.assertEqual(lib.get_state(cx,'scan_rev'),3)
        vault.mark([first],0)
        (self.src/'unused.txt').rename(xmp)
        self.assertEqual(self.scan(),second)
        self.assertEqual(self.current()['mark'],0)

    def test_different_primary_never_inherits(self):
        first=self.scan();vault.mark([first],1)
        self.assertEqual(vault.backup([first])['copied'],1)
        tick=self.main.stat().st_mtime_ns
        replacement=self.src/'new.bin';replacement.write_bytes(b'new')
        os.utime(replacement,ns=(tick,tick))
        self.main.rename(self.src/'old.bin');replacement.rename(self.main)
        self.assertTrue(vault.backup([first])['errors'])
        # Same size, same mtime, same pack hash; different NTFS identity.
        self.assertEqual(self.scan(),first)
        self.assertEqual((self.current()['mark'],self.current()['backed']),(0,0))
        vault.mark([first],-1)
        self.main.write_bytes(b'another source')
        (self.src/'A.xmp').write_bytes(b'added')
        self.scan();self.assertEqual(self.current()['mark'],0)

    def test_incremental_scan_migration_and_reappearance(self):
        # Run the real scanner and photo decoder against a tiny, isolated JPEG.
        from PIL import Image
        self.main.rename(self.src/'ignore.bin')
        self.main=self.src/'A.JPG'
        Image.new('RGB',(64,40),'navy').save(self.main)
        args=types.SimpleNamespace(sample=0,workers=1,retry=False,cpu=True,extract_only=True)
        now=time.monotonic()
        with mock.patch.object(indexer,'START',now,create=True),mock.patch.dict(sys.modules,{
            'vision': types.SimpleNamespace(Vision=FakeModel)}):
            indexer.run(args)
            with lib.connect() as cx:
                cx.execute('UPDATE photos SET mark=1,source_id=NULL,backed=1 WHERE active=1')
            first=self.current()
            (self.src/'A.JPG.XMP').write_bytes(b'new edit')
            indexer.run(args)
            row=self.current()
            self.assertNotEqual(first['id'],row['id'])
            self.assertEqual((row['mark'],row['origin'],row['backed']),(1,'legacy',0))
            with lib.connect() as cx:
                self.assertEqual(lib.get_state(cx,'scan_rev'),4)
            indexer.run(args)
            self.assertEqual(row,self.current())
            with lib.connect() as cx:
                self.assertEqual(lib.get_state(cx,'scan_rev'),5)
            self.main.rename(self.src/'B.JPG'); indexer.run(args)
            (self.src/'B.JPG').rename(self.main); indexer.run(args)
            row2=self.current()
            self.assertEqual((row2['id'],row2['mark'],row2['backed']),(row['id'],0,0))

    def test_verify_missing_and_changed_and_unavailable(self):
        (self.src/'A.xmp').write_bytes(b'abc');key=self.scan();vault.mark([key],1)
        vault.backup([key]);self.assertEqual(vault.verify_backups()['valid'],1)
        side=self.dst/'A.xmp';side.rename(self.dst/'moved.bin')
        before=self.current()
        with mock.patch.object(vault,'volume',side_effect=OSError('unplugged')):
            self.assertEqual(vault.verify_backups()['unknown'],1)
        self.assertEqual(before,self.current())
        with mock.patch.object(vault,'volume',side_effect=[None,None,None,OSError('unplugged after verification')]):
            self.assertEqual(vault.verify_backups()['unknown'],1)
        self.assertEqual(before,self.current())
        self.assertEqual(vault.verify_backups()['missing'],1)
        self.assertEqual((self.current()['backed'],self.current()['check_state']),(0,'missing'))
        self.assertEqual(vault.backup([key])['copied'],1)
        side.write_bytes(b'xyz')
        self.assertEqual(vault.verify_backups()['changed'],1)
        self.assertFalse(self.current()['backed'])
        self.assertTrue(vault.backup([key])['errors']);self.assertEqual(side.read_bytes(),b'xyz')
        side.write_bytes(b'abc')
        self.assertEqual(vault.verify_backups()['valid'],1);self.assertTrue(self.current()['backed'])
        with lib.connect() as cx:
            cx.execute('DELETE FROM backup_manifest')  # simulate a migrated legacy row
        self.assertEqual(vault.verify_backups()['valid'],1)
        with lib.connect() as cx:
            self.assertEqual(cx.execute('SELECT count(*) FROM backup_manifest').fetchone()[0],1)


if __name__=='__main__':
    unittest.main(verbosity=2)
