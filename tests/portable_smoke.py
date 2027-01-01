"""Run via the EXTRACTED runtime; no access to existing libraries, no external HTTP."""
from pathlib import Path
import os,sys,json,hashlib,tempfile,http.client,threading,time,contextlib
from unittest.mock import patch
from urllib.parse import urlsplit
from tempfile import TemporaryDirectory
root=Path(sys.executable).resolve().parent.parent
assert (root/'光选.exe').is_file()
sys.path.insert(0,str(root/'app'))
def go(temp):
    os.environ['LOCALAPPDATA']=str(temp/'profile')
    import desktop as d, library as l,rawpy,vision,numpy as np
    from PIL import Image
    import pi_heif,photoio,insights
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from fixture_heif import SAMPLE
    img=Image.new('RGB',(216,160),'navy')
    heic=temp/'检查.heic';heic.write_bytes(SAMPLE)
    assert photoio.load_photo(heic)[0].size==(160,216)
    detector=insights.Expressions();detector.detect(np.asarray(img),(30,30,150,150))
    assert detector.model is not None;detector.model.close()
    assert all(Path(m.__file__).is_relative_to(root) for m in (d,rawpy,vision,l,Image,np))
    src=temp/'照片 原片';dst=temp/'备份';other=temp/'另一备份';ref=src/'参考';second=temp/'另一图库'
    for p in (src,dst,other,ref,second):p.mkdir()
    rng=np.random.default_rng(224)
    for i in range(8):
        img=Image.fromarray(rng.integers(0,255,(320,512,3),dtype=np.uint8))
        img.save((src if i else ref)/f'{i}.jpg')
    (src/'1.xmp').write_bytes(b'sidecar')
    (src/'2.jpg').write_bytes((src/'1.jpg').read_bytes())
    (src/'9.jpg').write_bytes(b'bad jpg')
    before={p:p.read_bytes() for p in src.rglob('*') if p.is_file()}
    def refuses(*args):
        try:l.prepare(*args)
        except (OSError,ValueError):return
        raise AssertionError('unsafe roots')
    cfg=l.prepare(src,dst,ref)
    refuses(src,src);refuses(src,ref);refuses(src,dst,other);refuses(src,dst,ref,dict(cfg,source_id=-1))
    assert not l.prepare(src)['target']
    with d.single_instance():
        try:d.single_instance()
        except OSError:pass
        else:raise AssertionError('second instance')
        w=d.tk.Tk();w.withdraw()
        app=d.Desktop(w)
        for key in app.vars:app.vars[key].set(cfg[key])
        app.cpu.set(True)
        def fail(*a,**kw):raise AssertionError(a)
        with patch.object(d.messagebox,'askokcancel',return_value=True),patch.object(d.messagebox,'showerror',fail),patch.object(d.Desktop,'browse'):
            app.launch()
        s=app.session
        try:
            def call(path,body=None,token=None,status=200):
                with contextlib.closing(http.client.HTTPConnection('127.0.0.1',s.http.server_port,timeout=40)) as c:
                    h={'Content-Type':'application/json','X-Token':token or ''}
                    c.request('POST' if body is not None else 'GET',path,None if body is None else json.dumps(body),h)
                    res=c.getresponse();data=res.read()
                    assert res.status==status,(res.status,data[:300]);return json.loads(data) if 'json' in res.getheader('Content-Type') else data
            def finish():
                s.scanner.thread.join(timeout=90)
                assert not s.scanner.busy()
                p=call('/api/progress');assert p['stage']=='本地扫描完成',p
            finish();cat=call('/api/catalog');token=cat['token']
            assert cat['strictness']=='normal'
            call('/api/strictness',{'level':'strict'},token)
            assert call('/api/catalog')['strictness']=='strict'
            call('/api/strictness',{'level':'normal'},token)
            assert all('target' in r['insights'] for r in cat['items'] if r['ok'])
            assert cat['refs']==1 and len(cat['items'])==9 and sum(r['ok'] for r in cat['items'])==8
            assert cat['destination']==str(dst)
            assert all(r['insights'].get('topic') for r in cat['items'] if r['ok'])
            call('/api/duplicates',{'action':'start'},status=403)
            key=next(r['id'] for r in cat['items'] if r['name']=='1.jpg')
            for mode in ('preview','thumb'):assert call('/'+mode+'/'+key).startswith(b'\xff\xd8')
            pair=[r['id'] for r in cat['items'] if r['name'] in ('1.jpg','2.jpg')]
            call('/api/native-review',{'ids':pair},status=403)
            call('/crop/'+key,status=404)
            report=call('/api/native-review',{'ids':pair},token)
            assert len(report['results'])==2 and all(r['review']['native'] for r in report['results']),report
            assert call('/crop/'+key).startswith(b'\xff\xd8')
            call('/api/scan',{},status=403)
            call('/api/scan',{},token);finish()
            reviewed=[r for r in call('/api/catalog')['items'] if r['id'] in pair]
            assert sorted(r['rank'] for r in reviewed)==[1,2] and all(r['moment']['closeCall'] and r['insights']['nativeReview']['width']==512 for r in reviewed)
            for m in (-1,0,1):call('/api/mark',{'ids':[key],'mark':m},token)
            assert not list(dst.iterdir())
            assert call('/api/backup',{'ids':[key]},token)['copied']==1
            assert call('/api/backup',{'ids':[key]},token)['skipped']==1
            assert (dst/'1.xmp').read_bytes()==b'sidecar'
            assert call('/api/verify',{},token)['valid']==1
            assert all(p.read_bytes()==b for p,b in before.items())
            print('PASS scan+API+photos+sidecars',flush=True)
            if len(sys.argv)>1:
                sys.path.insert(0,sys.argv[1]);from playwright.sync_api import sync_playwright
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(channel='msedge',headless=True)
                    page=browser.new_page(viewport={'width':1366,'height':768});errors=[]
                    page.on('pageerror',lambda err:errors.append(str(err)))
                    page.set_default_timeout(10000);page.goto(s.url)
                    page.wait_for_selector('.photo-open img');page.locator('.photo-open:has(img)').first.click()
                    page.wait_for_selector('#lightbox[open]');page.keyboard.press('Escape')
                    assert page.locator('#topic option').count()>1
                    page.locator('#duplicates-open').click();page.locator('#du-start').click()
                    page.locator('.du-item summary').first.click()
                    page.locator('.du-bar button:enabled').click()
                    page.wait_for_selector('#lightbox[open] #compare[aria-pressed=true]')
                    page.keyboard.press('Escape');page.locator('#rescan').click()
                    page.locator('#rescan:enabled').wait_for()
                    assert not errors,errors
                    assert page.locator('#free').inner_text() not in ('未设置','未连接')
                    browser.close(); print('PASS Edge UI',flush=True)
        finally:
            s.close();w.destroy()
    db=l.DB
    l.configure(l.prepare(src,dst,ref,cfg))
    def flags():
        with l.connect() as cx:return tuple(cx.execute('select mark,backed from photos where id=?',(key,)).fetchone())
    assert flags()==(1,1)
    l.configure(l.prepare(src,other));assert flags()==(1,0)
    l.configure(l.prepare(second));assert l.DB!=db
    with l.connect() as cx:assert not cx.execute('select count(*) from photos').fetchone()[0]
    print('PASS persistence+library isolation+destination switch',flush=True)
with TemporaryDirectory(prefix='光选test_') as tmp:go(Path(tmp))
