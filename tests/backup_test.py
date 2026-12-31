"""Isolated vault tests. Every file is a synthetic fixture in a unique tests temp folder."""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE/'app'))
import library
import vault

TESTS = BASE / 'tests'


class VaultIsolation(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='_vault_test_', dir=TESTS))
        self.assertEqual(self.tmp.parent, TESTS)
        self.root = self.tmp / 'source'
        self.dest = self.tmp / 'vault'
        self.data = self.tmp / 'data'
        self.root.mkdir(); self.dest.mkdir(); self.data.mkdir()
        library.VOLUMES={p:library.serial(p) for p in (self.root,self.dest)}
        self.saved = {m: getattr(library, m) for m in ('ROOT', 'DEST', 'DATA', 'DB')}
        self.saved_vault = {m: getattr(vault, m) for m in ('ROOT', 'DEST', 'DATA', 'save_one')}
        self.orig_save = vault.save_one
        library.ROOT = vault.ROOT = self.root
        library.DEST = vault.DEST = self.dest
        library.DATA = vault.DATA = self.data
        library.DB = self.data / 'gallery.db'
        vault.save_one = lambda entry: self.orig_save(entry, root=self.root, dest=self.dest)
        library.init()
        self.add_photo('相册A/主片.NEF', mark=1, extra=[('相册A/主片.JPG', b'jpg-sidecar'), ('相册A/主片.xmp', b'xmp-sidecar')])
        self.add_photo('相册A/未选.JPG', mark=0)
        self.add_photo('相册A/冲突.NEF', mark=1, content=b'conflict-original')
        self.add_photo('相册A/已存在相同.JPG', mark=1, content=b'already-identical')
        self.add_photo('相册A/变化.JPG', mark=1, content=b'v1-data')
        self.add_photo('相册A/中断.JPG', mark=1, content=b'interrupted')

    def tearDown(self):
        vault.save_one = self.orig_save
        for mod, vals in ((library, self.saved), (vault, self.saved_vault)):
            for k, v in vals.items():
                setattr(mod, k, v)
        shutil.rmtree(self.tmp)

    def add_photo(self, rel, mark=0, extra=(), content=None):
        main = self.root / rel
        main.parent.mkdir(parents=True, exist_ok=True)
        if content is None:
            content = (rel + '-raw').encode()
        main.write_bytes(content)
        pack = []
        for p, b in [(main, content), *((self.root / x, b) for x, b in extra)]:
            p.parent.mkdir(parents=True, exist_ok=True)
            if not p.exists():
                p.write_bytes(b)
            tick = p.stat().st_mtime_ns
            pack.append([p.relative_to(self.root).as_posix(), len(b), tick])
        key = library.uid(pack)
        with library.connect() as cx:
            cx.execute('INSERT INTO photos(id,path,pack,bytes,ref,meta,metrics,error,mark) VALUES(?,?,?,?,?,?,?,?,?)',
                       (key, rel, json.dumps(pack, ensure_ascii=False), sum(x[1] for x in pack), 0, '{}', '{}', '', mark))
        return key

    def test_mark_transaction_and_validation(self):
        with library.connect() as cx:
            rows = {r['path']: r['id'] for r in cx.execute('SELECT path,id FROM photos')}
        un = rows['相册A/未选.JPG']
        with self.assertRaises(ValueError):
            vault.mark([un, '0' * 24], 1)
        with library.connect() as cx:
            self.assertEqual(cx.execute('SELECT mark FROM photos WHERE id=?', (un,)).fetchone()[0], 0)
        for bad in (2, True, '1', None):
            with self.assertRaises(ValueError):
                vault.mark([un], bad)
        vault.mark([un], 1)
        with library.connect() as cx:
            self.assertEqual(cx.execute('SELECT mark FROM photos WHERE id=?', (un,)).fetchone()[0], 1)

    def test_copy_sidecars_fsync_skip_and_permissions(self):
        with library.connect() as cx:
            row = cx.execute("SELECT * FROM photos WHERE path='相册A/主片.NEF'").fetchone()
            other = cx.execute("SELECT id FROM photos WHERE path='相册A/未选.JPG'").fetchone()[0]
        before = {p.relative_to(self.root): (p.read_bytes(), p.stat().st_mtime_ns) for p in self.root.rglob('*') if p.is_file()}
        with self.assertRaises(ValueError):
            vault.backup([other])  # not explicitly marked
        result = vault.backup([row['id']])
        self.assertEqual(result, {'ok': True, 'copied': 1, 'skipped': 0, 'errors': []})
        for rel, size, tick in json.loads(row['pack']):
            p = self.root / rel
            q = self.dest / rel
            self.assertEqual(q.read_bytes(), p.read_bytes(), str(p))
            self.assertEqual(q.stat().st_mtime_ns, p.stat().st_mtime_ns, str(p))
        self.assertEqual({p.relative_to(self.root): (p.read_bytes(), p.stat().st_mtime_ns) for p in self.root.rglob('*') if p.is_file()}, before)
        # Original and copy have different identities on disk; retry never overwrites destination.
        first = (self.dest / '相册A/主片.NEF').stat()
        vault.mark([row['id']], 0)
        with self.assertRaises(ValueError):
            vault.backup([row['id']])
        vault.mark([row['id']], 1)
        retry = vault.backup([row['id']])
        self.assertEqual(retry, {'ok': True, 'copied': 0, 'skipped': 1, 'errors': []})
        again = (self.dest / '相册A/主片.NEF').stat()
        self.assertEqual((first.st_ino, first.st_mtime_ns), (again.st_ino, again.st_mtime_ns))
        with library.connect() as cx:
            self.assertEqual(cx.execute('SELECT backed FROM photos WHERE id=?', (row['id'],)).fetchone()[0], 1)
        log = (self.data / '备份记录.jsonl').read_text(encoding='utf8')
        self.assertIn('已复制', log); self.assertIn('相同', log)
        self.assertEqual(list(self.dest.rglob('*.part')), [])

    def test_conflicts_are_never_overwritten(self):
        with library.connect() as cx:
            row = cx.execute("SELECT * FROM photos WHERE path='相册A/冲突.NEF'").fetchone()
        dst = self.dest / '相册A/冲突.NEF'
        dst.parent.mkdir(parents=True, exist_ok=True); dst.write_bytes(b'other-version')
        result = vault.backup([row['id']])
        self.assertEqual(result['copied'], 0); self.assertEqual(len(result['errors']), 1)
        self.assertIn('目标已有不同内容', result['errors'][0])
        self.assertEqual(dst.read_bytes(), b'other-version')
        self.assertEqual((self.root / row['path']).read_bytes(), b'conflict-original')
        with library.connect() as cx:
            self.assertEqual(cx.execute('SELECT backed FROM photos WHERE id=?', (row['id'],)).fetchone()[0], 0)
        self.assertEqual(list(self.dest.rglob('*.part')), [])
        # Removing our fixture conflict by hand, a retry succeeds.
        dst.unlink()
        retry = vault.backup([row['id']])
        self.assertEqual((retry['copied'], retry['skipped'], retry['errors']), (1, 0, []))
        self.assertEqual(dst.read_bytes(), b'conflict-original')

    def test_existing_identical_file_is_verified_not_rewritten(self):
        with library.connect() as cx:
            row = cx.execute("SELECT * FROM photos WHERE path='相册A/已存在相同.JPG'").fetchone()
        dst = self.dest / row['path']; dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes((self.root / row['path']).read_bytes()); ino = dst.stat().st_ino
        result = vault.backup([row['id']])
        self.assertEqual((result['copied'], result['skipped'], result['errors']), (0, 1, []))
        self.assertEqual(dst.stat().st_ino, ino)
        with library.connect() as cx:
            self.assertEqual(cx.execute('SELECT backed FROM photos WHERE id=?', (row['id'],)).fetchone()[0], 1)

    def test_changed_source_is_refused_even_if_bytes_are_readable(self):
        with library.connect() as cx:
            row = cx.execute("SELECT * FROM photos WHERE path='相册A/变化.JPG'").fetchone()
        src = self.root / row['path']; src.write_bytes(b'v2-data')
        result = vault.backup([row['id']])
        self.assertEqual(result['copied'], 0); self.assertEqual(len(result['errors']), 1)
        self.assertIn('原片已变化', result['errors'][0])
        self.assertFalse((self.dest / row['path']).exists())
        self.assertEqual(src.read_bytes(), b'v2-data')

    def test_interrupted_write_leaves_no_final_or_part_file(self):
        with library.connect() as cx:
            row = cx.execute("SELECT * FROM photos WHERE path='相册A/中断.JPG'").fetchone()
        entry = json.loads(row['pack'])[0]
        real_digest = vault.digest
        vault.digest = lambda p: '0' * 64
        try:
            with self.assertRaises(ValueError):
                self.orig_save(entry, root=self.root, dest=self.dest)
        finally:
            vault.digest = real_digest
        self.assertFalse((self.dest / row['path']).exists())
        self.assertEqual(list(self.dest.rglob('*.part')), [])
        self.assertTrue((self.root / row['path']).exists())

    def test_invalid_paths_are_refused(self):
        for bad in ('../逃逸.JPG', 'C:/绝对.JPG', '目录/../../逃逸.JPG'):
            with self.assertRaises(ValueError):
                self.orig_save([bad, 1, 1], root=self.root, dest=self.dest)


if __name__ == '__main__':
    unittest.main(verbosity=2)
