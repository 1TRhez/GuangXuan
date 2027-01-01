"""Run from a clean interpreter with optional portrait PNG and Playwright path."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import os, sys
from PIL import Image, ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))


def main(tmp):
    os.environ['LOCALAPPDATA']=str(tmp/'profile')
    import library as lib, desktop
    photos=tmp/'测试原片';photos.mkdir()
    if len(sys.argv)>1:
        face=Image.open(sys.argv[1]).convert('RGB').crop((117,15,337,235)).resize((1220,1220))
        picture=Image.new('RGB',(2440,1220));picture.paste(face);picture.paste(face,(1220,0))
    else:
        # Pure random noise deliberately has no reliable edge score.
        picture=Image.new('RGB',(1820,1220),'ivory')
        draw=ImageDraw.Draw(picture)
        for y in range(0,1220,43):
            for x in range(0,1820,47):
                draw.ellipse((x,y,x+23,y+31),fill='navy')
    for name in ('a','b'):
        picture.save(photos/(name+'.jpg'),quality=94)
    Image.new('RGB',(640,480)).save(photos/'black.png')
    cfg=lib.prepare(photos)
    session=desktop.Session(cfg,cpu=True)
    try:
        import server, review_service as rs, native_review
        def scan():
            session.scanner.start();session.scanner.thread.join(60)
            assert not session.scanner.busy()
        def rows():
            return server.catalog(session.http.catalog_cache)['items']
        def review(*keys):return rs.request(keys,session.scanner,server.PREVIEWS)
        def refused(fn):
            try:fn()
            except ValueError:return
            raise AssertionError('unwanted concurrent or cross-group operation')
        scan()
        a,b,c=rows();assert a['group']==b['group']!=c['group']
        assert c['insights']['issues']==['近全黑']
        first,second=a['id'],b['id']
        if len(sys.argv)>1:assert a['moment']['open']==2,a
        refused(lambda:review(first,c['id']))
        server.mark([first],-1,'manual',None)
        original=native_review.measure
        def during(*args):
            refused(session.scanner.start);refused(lambda:review(first))
            return original(*args)
        with patch.object(native_review,'measure',side_effect=during):
            result=review(first)['results'][0]['review']
        assert result['width']==picture.width and result['native']
        if len(sys.argv)>1:assert result['eye'] is not None,result
        assert not any(x['moment']['usesNative'] for x in rows())
        assert rows()[0]['mark']==-1
        if len(sys.argv)>2:
            sys.path.insert(0,sys.argv[2]);from playwright.sync_api import sync_playwright, expect
            with sync_playwright() as pw:
                browser=pw.chromium.launch(channel='msedge',headless=True)
                page=browser.new_page(viewport={'width':1366,'height':768});errors=[]
                page.on('pageerror',lambda e:errors.append(str(e)));page.set_default_timeout(12000)
                page.goto(session.url);loc=page.locator
                loc('.photo-open').first.wait_for();loc('#moment').select_option('burst')
                loc('.photo-open').first.click()
                if not loc('#inspector').is_visible():loc('#details-button').click()
                loc('[data-action=review-group]').click()
                expect(loc('.moment-review')).to_contain_text('已采用原片复查结果',timeout=20000)
                loc('[data-action=crop]').click()
                assert loc('.crop-scroll img').evaluate('async img=>{await img.decode();return img.naturalWidth}')==480
                assert not errors,errors
                browser.close()
        else:review(first,second)
        scan()
        a,b,c=rows();assert a['mark']==-1 and b['mark']==0
        assert all(x['moment']['usesNative'] for x in (a,b)),a
        with lib.connect() as cx:
            jpg=cx.execute('SELECT jpg FROM review_crops WHERE id=?',(first,)).fetchone()[0]
            with Image.open(BytesIO(jpg)) as crop:assert crop.size==(480,256) and not crop.getexif()
        # A partial failure may not wipe published data or overwrite decisions.
        (photos/'a.jpg').write_bytes(b'changed')
        report=review(first,second)['results']
        assert report[0]['error'] and report[1]['review']['native'] and rows()[0]['mark']==-1
        print('PASS real scan, single, group, concurrency, stale file, mark, crop and rescan')
    finally:session.close()


if __name__=='__main__':
    with TemporaryDirectory() as t:main(Path(t))
