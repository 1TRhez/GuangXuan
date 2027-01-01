"""Isolated subject filters and viewer with Edge. Never confirm a recycle operation."""
import json, sys, tempfile, threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import library as lib
from PIL import Image


def test(tmp):
    from playwright.sync_api import sync_playwright, expect
    lib.HOME=tmp/'profile';root=tmp/'photos';root.mkdir();lib.configure(lib.prepare(root))
    import server
    rect=[.1,.25,.4,.75]
    target=dict(label='主脸',box=rect,confidence=.92,sharp=50,eye=35,dark=15,bright=5)
    data={'person.jpg':dict(target=target,detected=1,people=[dict(box=rect,state='睁眼',eyeScores=[35,None])]),
          'bird.jpg':dict(target=dict(target,label='动物',sharp=30,eye=None,dark=31,bright=16)),
          'none.jpg':dict(target=None),'legacy.jpg':{}}
    for name in data:Image.new('RGB',(1200,800),'navy').save(root/name)
    ids={}
    with lib.connect() as cx:
        for _,key,pack in lib.list_files(ids):
            name=pack[0][0]
            cx.execute('''INSERT INTO photos(id,path,pack,source_id,bytes,ref,meta,metrics,error,mark,score)
                          VALUES(?,?,?,?,?,0,?,'{}','',-1,80)''',
                       (key,name,json.dumps(pack),ids[key],pack[0][1],json.dumps(dict(insights=data[name]))))
            cx.execute('INSERT INTO thumbs VALUES(?,?)',(key,(root/name).read_bytes()))
    with server.Gallery(('127.0.0.1',0),server.Handler) as http:
        server.HOST=f'127.0.0.1:{http.server_port}';server.URL='http://'+server.HOST
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(channel='msedge',headless=True)
                page=browser.new_page(viewport={'width':1366,'height':768});errors=[]
                page.on('pageerror',lambda e:errors.append(str(e)));page.set_default_timeout(6000);page.goto(server.URL)
                loc=page.locator
                def names(*items):
                    assert sorted(loc('.filename').all_text_contents())==sorted(x+'.jpg' for x in items),loc('.filename').all_text_contents()
                def check(mode,*items):
                    loc('#subject').select_option(value=mode);names(*items)
                def strict(level):
                    loc('#strictness').select_option(value=level);expect(loc('#strictness')).to_be_enabled()
                    assert server.catalog()['strictness']==level
                loc('[data-filter=excluded]').click();names('legacy','none','bird','person')
                check('soft','bird');check('sharp','person');check('dark','bird');check('bright','bird')
                check('none','none');check('legacy','legacy');check('unknown','legacy','none')
                check('eye-unknown','legacy','none','bird');check('eye-soft','person')
                strict('loose');names();check('eye-sharp','person');strict('strict');names()
                check('dark','bird','person');check('bright','bird');check('soft','bird','person')
                loc('#subject-type').select_option(value='主脸');names('person')
                page.reload();loc('.filename').first.wait_for();names('person');expect(loc('#strictness')).to_have_value('strict')
                assert loc('.score').first.inner_text().startswith('80')
                loc('#recycle').click();expect(loc('.file-list')).to_have_text('person.jpg');loc('#pop-actions [data-action=close-pop]').click()
                def locate():
                    loc('.photo-open').click();loc('.pane img').evaluate('img=>img.decode()')
                    if loc('#inspector').is_hidden():loc('#details-button').click()
                    expect(loc('.subject-review')).to_contain_text('92%');expect(loc('.face-review')).to_contain_text('画面右眼：未知')
                    loc('[data-action=subject-zoom]').click();frame=loc('.subject-frame');expect(frame).to_be_visible()
                    def aligned():
                        a=loc('.pane img').bounding_box();b=frame.bounding_box()
                        assert abs(a['x']+a['width']*.1-b['x'])<2 and abs(a['height']*.5-b['height'])<2,(a,b)
                    aligned();loc('[data-action=zoom-in]').click();aligned();loc('#zoom-size').click();expect(frame).to_have_count(0)
                    page.keyboard.press('Escape')
                locate();page.set_viewport_size({'width':390,'height':844});locate()
                loc('#reset').click();names('person','bird','none','legacy');expect(loc('#recycle')).to_be_hidden()
                expect(loc('#subject')).to_have_value('');expect(loc('#subject-type')).to_have_value('');expect(loc('#strictness')).to_have_value('strict')
                assert not errors,errors
                browser.close();print('PASS subject UI: threshold boundaries, unknown, legacy, persistence, recycle scope, details, frame alignment, mobile, reset')
        finally:http.shutdown();thread.join()

if __name__=='__main__':
    sys.path.insert(0,sys.argv[1])
    with tempfile.TemporaryDirectory() as d:test(Path(d))
