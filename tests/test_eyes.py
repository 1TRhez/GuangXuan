"""Isolated eye decisions; optional public portrait + Edge integration test."""
import sys, tempfile, time, threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import library as lib
import vision, insights
import numpy as np


def decisions():
    gray=np.zeros((200,200),dtype='uint8')
    box=(20,20,180,180)
    assert vision.distinct_faces([(9,box),(8,(23,21,181,182)),(7,(200,20,300,120))])==[box,(200,20,300,120)]
    def classify(left,right,gap):
        eyes=[np.array([[x,80],[x+24,80],[x+7,80-gap],[x+7,80+gap],[x+17,80-gap],[x+17,80+gap]]) for x in (50,110)]
        return insights.eye_report(gray,box,eyes,dict(eyeBlinkLeft=left,eyeBlinkRight=right))['state']
    assert classify(.9,.9,1)=='疑似闭眼'
    assert classify(.1,.1,4)=='睁眼'
    for case in ((.9,.1,1),(.9,.9,4),(.1,.1,1),(.5,.5,2),(None,.9,1)):
        assert classify(*case)=='看不清'
    detector=Mock()
    for states,expected in [(['睁眼']*2,['检测到的脸均睁眼']),(['睁眼','疑似闭眼','看不清'],['疑似闭眼','眼睛待确认']),(['睁眼']*9,['眼睛待确认'])]:
        detector.detect.side_effect=[dict(state=s) for s in states]
        flags=[];report=insights.portrait(None,gray,[box]*len(states),detector,flags)
        assert flags==expected and len(report['people'])==min(8,len(states))
    print('PASS deduplication, blink, geometry, incomplete eyes, mixed group, overflow')


def gallery(tmp,portrait,playwright):
    from PIL import Image,ImageFilter
    from playwright.sync_api import sync_playwright
    lib.HOME=tmp/'profile';source=tmp/'photos';source.mkdir();lib.configure(lib.prepare(source))
    import indexer,server
    insights.HOME=lib.HOME
    face=Image.open(portrait).convert('RGB').crop((117,15,337,235)).resize((448,448))
    group=Image.new('RGB',(896,448));group.paste(face);group.paste(face.filter(ImageFilter.GaussianBlur(4)),(448,0))
    group.save(source/'group.png');Image.new('RGB',(600,450),'blue').save(source/'plain.png')
    indexer.START=time.monotonic();indexer.run(SimpleNamespace(sample=0,workers=2,retry=False,cpu=True,extract_only=False))
    with server.Gallery(('127.0.0.1',0),server.Handler) as http:
        rows=server.catalog(http.catalog_cache)['items'];info=next(r for r in rows if r['name']=='group.png')['insights']
        assert info['detected']==2 and '检测到的脸均睁眼' in info['flags'],info
        people=sorted(info['people'],key=lambda p:p['box'][0]);assert [p['focus'] for p in people]==['可见眼部细节','眼部细节偏弱'],info
        server.HOST=f'127.0.0.1:{http.server_port}';server.URL='http://'+server.HOST
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(channel='msedge',headless=True)
                page=browser.new_page(viewport={'width':1366,'height':768});errors=[]
                page.on('pageerror',lambda e:errors.append(str(e)));page.set_default_timeout(10000);page.goto(server.URL)
                loc=page.locator;loc('.photo-open').first.wait_for();loc('#eyes').select_option(value='眼部细节偏弱')
                assert loc('.photo-open').count()==1
                loc('.photo-open').click();loc('#panes img').evaluate('img=>img.decode()')
                if not loc('#inspector').is_visible():loc('#details-button').click()
                buttons=loc('.face-review button');assert buttons.count()==2
                buttons.first.click();a=loc('#panes img').evaluate('img=>img.style.transform');buttons.last.click()
                assert a!=loc('#panes img').evaluate('img=>img.style.transform')
                page.keyboard.press('Escape');loc('[data-action=eyes-clear]').click();assert loc('.photo-open').count()==2
                assert not errors,errors
                browser.close();print('PASS model, group, blur, filter, face zoom and reset')
        finally:
            http.shutdown();thread.join()


if __name__=='__main__':
    decisions()
    if len(sys.argv)==3:
        sys.path.insert(0,sys.argv[2])
        with tempfile.TemporaryDirectory() as tmp:gallery(Path(tmp),*sys.argv[1:])
