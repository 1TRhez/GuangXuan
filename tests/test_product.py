"""Run in a fresh interpreter; only private temporary files are used."""
import sys, tempfile, time, json, shutil, os
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import library as L
import collections_gx as libs
from PIL import Image
import pi_heif, photoio, insights
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixture_heif import SAMPLE


def main(root):
    L.HOME=root/'profile'
    source=root/'相机'; dest=root/'副本'; other=root/'换电脑'
    for folder in (source,dest,other):folder.mkdir()
    cfg=L.prepare(source,dest);L.configure(cfg)
    import indexer, vault, duplicates
    indexer.START=time.monotonic()
    scan=lambda:indexer.run(SimpleNamespace(sample=0,workers=2,retry=False,cpu=True,extract_only=False))
    def row(path):
        with L.connect() as cx:return cx.execute('SELECT * FROM photos WHERE path=? AND active=1',(path,)).fetchone()
    def fails(fn):
        try:fn()
        except (OSError,ValueError):return
        raise AssertionError('unexpected success')
    img=Image.effect_noise((768,512),52).convert('RGB')
    img.save(source/'佳能.jpg')
    img.save(source/'索尼.jpg')
    for ext in ('heic','heif','hif'):
        path=source/f'苹果.{ext}'
        path.write_bytes(SAMPLE)
        picture,meta=photoio.load_photo(path,384)
        assert picture.size==(160,216) and meta['camera']=='iPhone',(picture.size,meta)
    (source/'苹果.AAE').write_bytes(b'edit')
    for ext in ('cr2','cr3','arw','raf','rw2','orf'):
        path=root/f'bad.{ext}';path.write_bytes(b'bad raw')
        fails(lambda:photoio.load_photo(path))
    assert insights.expression({'eyeBlinkLeft':.9,'eyeBlinkRight':.9})=='疑似闭眼'
    assert not insights.expression({'eyeBlinkLeft':.9})
    scan()
    for name in ('佳能.jpg','索尼.jpg'):
        ident=row(name)['id'];vault.mark([ident],1);assert vault.backup([ident])['copied']==1
    libs.before_open(cfg);libs.remember(cfg);assert len(libs.snapshots(cfg))==1
    (source/'佳能.CR3').write_bytes(b'companion A');(source/'索尼.ARW').write_bytes(b'companion B')
    (source/'佳能.CR3.xmp').write_bytes(b'edit')
    scan()
    for name in ('佳能.jpg','索尼.jpg'):
        r=row(name);assert (r['mark'],r['backed'],r['origin'])==(1,0,'manual')
        assert not vault.backup([r['id']])['errors']
    assert (dest/'佳能.CR3.xmp').read_bytes()==b'edit' and (dest/'索尼.ARW').read_bytes()==b'companion B'
    vault.mark([row('苹果.heic')['id']],-1)
    manager=duplicates.Manager();req=manager.request
    req({'action':'start'});manager.thread.join(30)
    s=req({'action':'status'});assert s['finished'] and s['counts']['exact']>=1,s
    assert req({'action':'list','kind':'exact','filter':'different'})['total']>=1
    fails(lambda:req({'action':'members','kind':'exact','index':-1}))
    with L.connect() as cx:indexer.bump_scan(cx)
    assert not req({'action':'status'})['finished'];manager.close()
    marks=root/'marks.gxmarks';libs.export_marks(cfg,marks);fails(lambda:libs.export_marks(cfg,marks))
    snap=libs.snapshot(cfg);libs.reset(cfg);assert row('佳能.jpg')['origin']=='legacy'
    libs.restore(cfg,snap);assert row('佳能.jpg')['origin']=='manual' and not row('佳能.jpg')['backed']
    libs.clean(cfg)
    for p in source.iterdir():shutil.copyfile(p,other/p.name)
    Image.new('RGB',(768,512),'red').save(other/'索尼.jpg')
    new=L.prepare(other);L.configure(new)
    # The scanner binds its source at import time, as in a fresh desktop session.
    import importlib
    importlib.reload(indexer);indexer.START=time.monotonic();scan()
    plan,counts=libs.preview_import(new,marks)
    assert len(plan)==2 and counts['内容或身份变化']==1,(plan,counts)
    libs.apply_import(new,plan)
    assert row('索尼.jpg')['mark']==0 and row('佳能.jpg')['mark']==1 and row('苹果.heic')['mark']==-1
    assert not libs.preview_import(new,marks)[0]
    print('PASS formats, paired backup, duplicates, upgrade, reset, restore, cross-library migration')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as temp:main(Path(temp))
