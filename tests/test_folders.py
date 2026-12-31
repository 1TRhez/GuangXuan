"""Directory inventory + live Edge test. Pass the Playwright module directory as argv[1]."""
import sys, time, threading, tempfile, json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import library as lib

def run(temp):
    lib.HOME=temp/'profile'
    root=temp/'原片'
    expected={'':1,'旅行':1,'旅行/春天':0,'旅行/春天/修图':2,'旅行2':0,'旅行2/修图':1,
              '空目录':0,'主目录':1,'还没处理':1,'视频':0}
    for path,n in expected.items():
        d=root/path
        d.mkdir(exist_ok=True,parents=True)
        for i in range(n): (d/f'{i}.jpg').write_bytes(b'fixture')
    (root/'视频/clip.mp4').write_bytes(b'fixture')
    lib.configure(lib.prepare(root))
    import indexer,server
    indexer.START=time.monotonic()
    original=indexer.progress
    def stop_before_decode(stage,*args):
        original(stage,*args)
        if stage=='正在比对已有图库': raise InterruptedError
    with patch.object(indexer,'progress',stop_before_decode):
        try: indexer.run(SimpleNamespace(sample=0))
        except InterruptedError: pass
    with server.Gallery(('127.0.0.1',0),server.Handler) as http:
        cat=server.catalog(http.catalog_cache)
        assert cat['folders']==expected and cat['progress']['folderRev'] and not cat['items'],cat['folders']
        def add(remaining):
            with lib.connect() as cx:
                for _,key,pack in lib.list_files():
                    path=pack[0][0]
                    if path.startswith('还没处理/')!=remaining: continue
                    cx.execute('INSERT INTO photos(id,path,pack,bytes,ref,meta,metrics,error) VALUES(?,?,?,?,0,?,?,?)',
                               (key,path,json.dumps(pack),7,'{}','{}','test'))
        add(False)
        assert len(server.catalog(http.catalog_cache)['items'])==6
        print('PASS inventory before decoding, cache invalidation')
        if len(sys.argv)<2:return
        sys.path.insert(0,sys.argv[1])
        from playwright.sync_api import sync_playwright
        server.HOST=f'127.0.0.1:{http.server_port}'
        server.URL='http://'+server.HOST
        t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(channel='msedge',headless=True)
                page=browser.new_page(viewport={'width':1366,'height':768});errors=[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.set_default_timeout(12000);page.goto(server.URL)
                loc=page.locator
                loc('.folder-row').first.wait_for()
                loc('[data-action=folders-jump]').click()
                def paths():return loc('.album input').evaluate_all('els=>els.map(e=>e.value)')
                assert set(paths())==set(expected)
                def click(path):loc(f'.album input[value="{path}"]').click()
                def count(n):assert loc('#result-count strong').inner_text()==str(n),loc('#result-count').inner_text()
                click('旅行');count(3);click('旅行/春天/修图');count(3)
                click('旅行/春天/修图');loc('#recursive').click();count(1)
                loc('#album-clear').click();click('旅行/春天');count(0)
                loc('[data-action=include-children]').click();count(2)
                loc('#album-clear').click();loc('#folders-toggle').click()
                assert '旅行/春天' not in paths()
                loc('#album-search').fill('旅行2\\修图');assert paths()==['旅行2','旅行2/修图']
                click('旅行2/修图');count(1);loc('#album-clear').click()
                click('');count(1);click('主目录');count(2);loc('#album-clear').click()
                click('空目录');assert '没有支持' in loc('#empty').inner_text();loc('#album-clear').click()
                click('还没处理');count(0);assert '尚未入库' in loc('#empty').inner_text()
                add(True);loc('#reload').click();page.wait_for_function("document.querySelector('#result-count strong').textContent==='1'")
                assert not errors,errors
                browser.close();print('PASS Edge: folders, exact/subtree, overlap, names, root, search, empty, pending, reload')
        finally:
            http.shutdown();t.join()

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as temp:run(Path(temp))
