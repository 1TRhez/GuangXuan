"""End-to-end mark -> backup through the real HTTP handler, isolated from the live gallery."""
import http.client
import json
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE/'app'))
import library
import vault
import server

TESTS = BASE / 'tests'


class BackupEndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='_e2e_test_', dir=TESTS))
        self.assertEqual(self.tmp.parent, TESTS)
        self.root = self.tmp / 'source'; self.dest = self.tmp / 'vault'; self.data = self.tmp / 'data'
        for d in (self.root, self.dest, self.data): d.mkdir()
        library.VOLUMES={p:library.serial(p) for p in (self.root,self.dest)}
        self.saved_lib = {m: getattr(library, m) for m in ('ROOT', 'DEST', 'DATA', 'DB')}
        self.saved_vault = {m: getattr(vault, m) for m in ('ROOT', 'DEST', 'DATA', 'save_one')}
        self.saved_server = {m: getattr(server, m) for m in ('ROOT', 'DEST', 'DATA', 'TOKEN', 'HOST', 'URL', 'PORT')}
        self.orig_save = vault.save_one
        library.ROOT = vault.ROOT = server.ROOT = self.root
        library.DEST = vault.DEST = server.DEST = self.dest
        library.DATA = vault.DATA = server.DATA = self.data
        library.DB = self.data / 'gallery.db'
        vault.save_one = lambda entry: self.orig_save(entry, root=self.root, dest=self.dest)
        library.init()
        self.a = self.add('e2e/A.NEF', b'alpha-raw', [('e2e/A.JPG', b'alpha-jpg'), ('e2e/A.xmp', b'alpha-xmp')])
        self.b = self.add('e2e/B.JPG', b'beta-jpg')
        self.httpd = None; self.thread = None

    def tearDown(self):
        if self.httpd is not None:
            self.httpd.shutdown(); self.httpd.server_close()
        if self.thread is not None:
            self.thread.join(timeout=10)
        vault.save_one = self.orig_save
        for mod, vals in ((library, self.saved_lib), (vault, self.saved_vault), (server, self.saved_server)):
            for k, v in vals.items(): setattr(mod, k, v)
        shutil.rmtree(self.tmp)

    def add(self, rel, content, extra=()):
        main = self.root / rel; main.parent.mkdir(parents=True, exist_ok=True); main.write_bytes(content)
        pack = []
        for p, data in [(main, content), *((self.root / n, b) for n, b in extra)]:
            p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
            pack.append([p.relative_to(self.root).as_posix(), len(data), p.stat().st_mtime_ns])
        key = library.uid(pack)
        with library.connect() as cx:
            cx.execute('INSERT INTO photos(id,path,pack,bytes,ref,meta,metrics,error) VALUES(?,?,?,?,?,?,?,?)',
                       (key, rel, json.dumps(pack, ensure_ascii=False), sum(x[1] for x in pack), 0, '{}', '{}', ''))
        return key

    def rows(self):
        with library.connect() as cx:
            return {r['id']: dict(r) for r in cx.execute('SELECT * FROM photos')}

    def start(self):
        self.httpd = server.Gallery(('127.0.0.1', 0), server.Handler)
        port = self.httpd.server_address[1]
        server.PORT = port; server.HOST = f'127.0.0.1:{port}'; server.URL = 'http://' + server.HOST
        server.TOKEN = 'isolated-e2e-token'
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True); self.thread.start()

    def request(self, method, path, body=None, token=True):
        c = http.client.HTTPConnection('127.0.0.1', server.PORT, timeout=90)
        h = {'Host': server.HOST}
        if body is not None:
            h.update({'Content-Type': 'application/json', 'X-Token': server.TOKEN, 'Origin': server.URL, 'Sec-Fetch-Site': 'same-origin'})
            if not token: h.pop('X-Token')
        c.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=h)
        r = c.getresponse(); raw = r.read(); status = r.status; ct = r.getheader('Content-Type'); c.close()
        return status, json.loads(raw) if ct and 'json' in ct else raw

    def test_http_mark_and_backup(self):
        self.start()
        status, cat = self.request('GET', '/api/catalog')
        self.assertEqual(status, 200); self.assertEqual(len(cat['items']), 2); self.assertFalse(any(x['mark'] for x in cat['items']))
        self.assertEqual(self.request('POST', '/api/mark', {'ids': [self.a], 'mark': 1}, token=False)[0], 403)
        self.assertEqual(self.rows()[self.a]['mark'], 0)
        st, out = self.request('POST', '/api/mark', {'ids': [self.a], 'mark': 1})
        self.assertEqual(st, 200, out); self.assertEqual(self.rows()[self.a]['mark'], 1); self.assertEqual(self.rows()[self.b]['mark'], 0)
        st, out = self.request('POST', '/api/backup', {'ids': [self.a]})
        self.assertEqual(st, 200, out); self.assertEqual((out['copied'], out['skipped'], out['errors']), (1, 0, []))
        for rel in ('e2e/A.NEF', 'e2e/A.JPG', 'e2e/A.xmp'):
            self.assertEqual((self.dest / rel).read_bytes(), (self.root / rel).read_bytes())
            self.assertEqual((self.dest / rel).stat().st_mtime_ns, (self.root / rel).stat().st_mtime_ns)
        self.assertEqual(self.rows()[self.a]['backed'], 1); self.assertEqual(self.rows()[self.b]['backed'], 0)
        self.assertFalse((self.dest / 'e2e/B.JPG').exists())
        # Second click is idempotent: verified identical and not overwritten.
        ino = (self.dest / 'e2e/A.NEF').stat().st_ino
        st, out = self.request('POST', '/api/backup', {'ids': [self.a]})
        self.assertEqual(st, 200, out); self.assertEqual((out['copied'], out['skipped'], out['errors']), (0, 1, []))
        self.assertEqual((self.dest / 'e2e/A.NEF').stat().st_ino, ino)
        # A conflict on B leaves both files intact and reports an error without aborting the response.
        st, out = self.request('POST', '/api/mark', {'ids': [self.b], 'mark': 1}); self.assertEqual(st, 200, out)
        (self.dest / 'e2e/B.JPG').write_bytes(b'vault-existing')
        st, out = self.request('POST', '/api/backup', {'ids': [self.b]})
        self.assertEqual(st, 200, out); self.assertEqual(out['copied'], 0); self.assertEqual(len(out['errors']), 1)
        self.assertIn('目标已有不同内容', out['errors'][0]); self.assertEqual((self.dest / 'e2e/B.JPG').read_bytes(), b'vault-existing')
        self.assertEqual((self.root / 'e2e/B.JPG').read_bytes(), b'beta-jpg'); self.assertEqual(self.rows()[self.b]['backed'], 0)
        st, cat = self.request('GET', '/api/catalog')
        self.assertEqual(st, 200); by = {x['id']: x for x in cat['items']}
        self.assertTrue(by[self.a]['mark'] and by[self.a]['backed']); self.assertTrue(by[self.b]['mark']); self.assertFalse(by[self.b]['backed'])
        print('BACKUP_E2E_OK')


if __name__ == '__main__':
    unittest.main(verbosity=2)
