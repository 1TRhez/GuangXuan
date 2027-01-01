"""Use only isolated temporary files. Pass Edge test dependencies for real recycle test."""
import sys,json,tempfile,threading
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import library as l

def test(tmp):
    l.HOME=tmp/'profile';root=tmp/'photos';root.mkdir();l.configure(l.prepare(root))
    import server,recycle as r
    for name in ['选片.nef','选片.jpg','选片.xmp','other.jpg','keep.png','keep.tif','keep.xmp']:
        (root/name).write_bytes(b'gx only')
    ids={};ident={}
    with l.connect() as cx:
        for _,key,pack in l.list_files(ident):
            name=pack[0][0];ids[name]=key
            cx.execute("INSERT INTO photos(id,path,pack,source_id,bytes,ref,meta,metrics,error,mark) VALUES(?,?,?,?,8,0,'{}','{}','',?)",(key,name,json.dumps(pack),ident[key],1 if name=='keep.png' else -1))
    def plan(name):return r.request([ids[name]],False,None,None)
    def blocked(fn):
        try:fn()
        except ValueError:return
        raise AssertionError('not blocked')
    blocked(lambda:plan('keep.png'))
    assert plan('keep.tif')['kept']==['keep.xmp']
    key=[ids['选片.nef']];ticket=plan('选片.nef')['ticket']
    blocked(lambda:r.request(key,True,None,None))
    blocked(lambda:r.request([ids['other.jpg']],True,ticket,None))
    with l.connect() as cx:cx.execute('UPDATE photos SET mark=0 WHERE id=?',key)
    blocked(lambda:r.request(key,True,ticket,None))
    with l.connect() as cx:cx.execute('UPDATE photos SET mark=-1 WHERE id=?',key)
    (root/'选片.dop').touch();blocked(lambda:r.request(key,True,ticket,None));(root/'选片.dop').unlink()
    p=root/'other.jpg'
    with patch.object(r,'_shell',lambda f:not f.unlink()):
        assert r.request([ids[p.name]],True,plan(p.name)['ticket'],None)['problem']
        assert p.read_bytes()==b'gx only' and not list(root.glob('.gx-safe-*'))
    print('PASS changed marks, shared sidecars, stale plans and failed recycle recovery')
    if len(sys.argv)<2:return
    sys.path.insert(0,sys.argv[1]);from playwright.sync_api import sync_playwright
    with server.Gallery(('127.0.0.1',0),server.Handler) as http:
        server.HOST=f'127.0.0.1:{http.server_port}';server.URL='http://'+server.HOST
        t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(channel='msedge',headless=True);page=browser.new_page(viewport={'width':1400,'height':850});page.set_default_timeout(5000)
                errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto(server.URL);loc=page.locator
                loc('[data-filter=all]').click();assert loc('#recycle').is_hidden()
                assert loc('.score').first.evaluate('e=>getComputedStyle(e).fontSize')=='18px'
                loc('[data-filter=excluded]').click();loc('#search').fill('选片');loc('#recycle').click()
                confirm=loc('[data-action=confirm-recycle]');confirm.wait_for();assert len(loc('.file-list').inner_text().splitlines())==3
                loc('#pop-actions [data-action=close-pop]').click();assert (root/'选片.nef').exists()
                loc('#recycle').click();confirm.click();loc('#pop-actions [data-action=close-pop]').wait_for()
                assert '共移入 3' in loc('#pop-content').inner_text(),loc('#pop-content').inner_text()
                assert not list(root.glob('选片*')) and p.exists() and (root/'keep.png').exists()
                assert len(server.catalog()['items'])==3 and not errors,errors
                browser.close();print('PASS Edge score, filter, cancel, recycle 3 files, refresh')
        finally:http.shutdown();t.join()

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:test(Path(d))
