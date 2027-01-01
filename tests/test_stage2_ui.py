"""Edge stage 2 fixtures. All requests are intercepted; no real gallery or files changed."""
from io import BytesIO
from pathlib import Path
import sys
from PIL import Image

WEB=Path(__file__).resolve().parents[1]/'app'/'web'


def run():
    from playwright.sync_api import sync_playwright, expect
    def img(w,h):
        data=BytesIO()
        Image.new('RGB',(w,h),'#262a39').save(data,'JPEG')
        return data.getvalue()
    image,crop=img(1200,800),img(480,256)
    def photo(i,issues,rank=None):
        moment=dict(total=3,open=3,closed=0,unknown=0,groupPhoto=True,usesNative=False,score=90,
                    reasons=['睁眼较多','清晰度较好'],closeCall=True) if rank else None
        if rank==2:moment.update(open=1,closed=1,unknown=1)
        return dict(id=str(i),name=f'{i}.jpg',path=f'{i}.jpg',ok=True,score=90-i,kind='alt',mark=-1,
                    group='burst' if rank else str(i),rank=rank or 1,bytes=100,moment=moment,
                    insights=dict(issues=issues,issueNotes=['测试说明'],target=dict(label='主脸',sharp=65,eye=60)))
    photos=[photo(1,['疑似拖影'],1),photo(2,[],2),photo(3,['近全黑']),photo(4,['近全白']),
            photo(5,['近乎纯色']),photo(6,['严重模糊']),photo(7,[])]
    photos[-1]['insights']={}
    review=dict(native=True,width=5000,height=4000,label='眼睛区域',sharp=44,eye=36,eyeScores=[36,30],
                source='RAW',box=[.1,.25,.4,.75],note='复查完毕',crop=dict(width=480,height=256,split=True))
    photos[2]['insights']['nativeReview']=dict(review,native=False)
    requests=[];errors=[];crops=[];plan=[]
    def route(r):
        req=r.request;path=req.url.split('/',3)[-1]
        if path in ('','app.js','style.css','duplicates.js','duplicates.css'):
            return r.fulfill(path=WEB/(path or 'index.html'))
        if path=='api/catalog':return r.fulfill(json=dict(items=photos,strictness='normal',source='fixture',token='test'))
        if path=='api/progress':return r.fulfill(json={})
        if path=='api/recycle-plan':
            plan.append(req.post_data_json['ids'])
            return r.fulfill(json=dict(files=['3.jpg'],kept=[],ticket='cancel'))
        if path=='api/native-review':
            ids=req.post_data_json['ids'];requests.append(ids)
            assert req.headers['x-token']=='test'
            if len(requests)==3:
                return r.fulfill(json=dict(results=[{'id':ids[0],'error':'测试读取失败'}],ranked=False))
            rows=[]
            for key in ids:
                p=photos[int(key)-1];result=review if key=='1' else dict(review,sharp=81,eye=75)
                p['insights']['nativeReview']=result
                if len(ids)==2:p['rank']=3-p['rank'];p['moment']['usesNative']=True
                rows.append(dict(id=key,review=result))
            return r.fulfill(json=dict(results=rows,ranked=True))
        if path.startswith('crop/'):
            crops.append(path);return r.fulfill(body=crop,content_type='image/jpeg')
        if path.startswith(('thumb/','preview/')):return r.fulfill(body=image,content_type='image/jpeg')
        if path!='favicon.ico':errors.append(path)
        return r.abort()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        page=browser.new_page(viewport=dict(width=1366,height=768));page.set_default_timeout(6000)
        page.on('pageerror',lambda e:errors.append(str(e)));page.route('**/*',route)
        page.goto('http://127.0.0.1:23456/')
        loc=page.locator
        def action(name):return loc(f'[data-action="{name}"]')
        def check(key,value,*ids):
            loc('#'+key).select_option(value=value)
            assert sorted(loc('.filename').all_text_contents())==[str(i)+'.jpg' for i in ids]
        loc('.filename').first.wait_for();loc('[data-filter=excluded]').click()
        expect(loc('.best-label')).to_have_count(1);expect(loc('.card-risk').first).to_contain_text('疑似拖影')
        loc('#grouping').click()
        for value,ids in [('burst',[1,2]),('group',[1,2]),('close',[1,2]),('open',[1]),('unknown',[2]),('closed',[2])]:
            check('moment',value,*ids)
        action('review-clear').click()
        check('issue','any',1,3,4,5,6);check('issue','major',3,4,5,6);check('issue','近全黑',3)
        loc('#recycle').click();expect(loc('.file-list')).to_have_text('3.jpg');loc('#pop-actions [data-action=close-pop]').click()
        assert plan==[['3']]
        action('review-clear').click();check('native','fallback',3);check('native','reviewed');action('review-clear').click()
        check('moment','best',1);check('issue','疑似拖影',1);check('subject','sharp',1)
        page.reload();loc('.filename').first.wait_for();expect(loc('#moment')).to_have_value('best');expect(loc('#issue')).to_have_value('疑似拖影')
        loc('.photo-open').click();expect(loc('.moment-review')).to_contain_text('睁眼 3');expect(loc('.issue-review')).to_contain_text('测试说明')
        loc('.group-grid .thumb').nth(1).click();expect(loc('#view-name')).to_have_text('2.jpg');expect(loc('.moment-review')).to_contain_text('待确认 1')
        action('compare-best').click();expect(loc('.pane')).to_have_count(2);expect(loc('#view-name')).to_have_text('2.jpg')
        loc('.group-grid .thumb').first.click();expect(loc('#view-name')).to_have_text('1.jpg')
        action('review-one').click();expect(loc('.native-review')).to_contain_text('44 分');assert not crops
        action('review-group').click();expect(loc('.moment-review')).to_contain_text('已采用原片复查结果')
        expect(loc('.moment-review h3')).to_have_text('连拍第 2 名');expect(loc('#view-name')).to_have_text('1.jpg')
        expect(loc('.pane.active .tag')).to_contain_text('1.jpg');expect(loc('.pane')).to_have_count(2)
        action('native-zoom').click();expect(loc('.pane.active .subject-frame')).to_be_visible()
        action('review-one').click();expect(loc('#popup')).to_contain_text('测试读取失败');expect(loc('#popup')).not_to_contain_text('后台排序中')
        expect(loc('#popup')).to_contain_text('文件变化请重扫');loc('#pop-actions button').click()
        assert requests==[['1'],['1','2'],['1']]
        page.keyboard.press('Escape');expect(loc('.filename')).to_have_count(0);expect(loc('#recycle')).to_be_disabled()
        page.keyboard.press('x');expect(loc('#subject')).to_have_value('sharp');loc('#reset').click()
        expect(loc('#issue')).to_have_value('');expect(loc('#moment')).to_have_value('');expect(loc('#native')).to_have_value('')
        check('native','reviewed',1,2);check('native','sharp',2);check('native','eye-soft',1);check('native','soft',1)
        page.set_viewport_size({'width':390,'height':844});loc('.photo-open').click()
        if loc('#inspector').is_hidden():loc('#details-button').click()
        assert not crops
        action('crop').click();loc('.crop-scroll img').evaluate('el=>el.decode()')
        expect(loc('#popup')).to_contain_text('左右眼分区并排 · 中间为分隔线')
        assert crops==['crop/1'] and loc('.crop-scroll img').bounding_box()['width']==480
        assert loc('#popup').evaluate('el=>el.scrollWidth<=el.clientWidth')
        loc('#pop-actions button').click();assert loc('#inspector').evaluate('el=>el.scrollWidth<=el.clientWidth')
        action('native-zoom').click();expect(loc('#inspector')).to_be_hidden();expect(loc('.subject-frame')).to_be_visible()
        browser.close();assert not errors,errors
        print('PASS Edge: stacked filters, session, risk, recycle scope, comparison, native requests, re-ranking, errors, 1:1 crop, mobile')

if __name__=='__main__':
    if len(sys.argv)>1:sys.path.insert(0,sys.argv[1])
    run()
