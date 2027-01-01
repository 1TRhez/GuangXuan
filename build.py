"""Run on Windows with Python 3.12 x64, Pillow and NumPy. No user data in distribution."""
from pathlib import Path
import shutil, sys, os, zipfile, hashlib, tempfile, subprocess, json
from PIL import Image, ImageDraw
import numpy, PIL
P=Path(__file__).resolve().parent
SRC=P/'app'
PY=Path(sys.base_prefix)
NAME='GuangXuan-2.3.0-win64'
OUT=P.parent/'光选发布'
OUT.mkdir(exist_ok=True)
def copy(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src,dst)
def tree(src,dst):
    def ignore(folder,names):
        return {n for n in names if n in {'__pycache__','tests','test','idlelib','turtledemo','ensurepip','venv','site-packages','bin','demos','config-3.12','lib2to3','_testcapi.pyd','_tkinter_test.pyd','sample_data','direct_url.json','share'} or n.endswith(('.pyc','.pyo','.log','.db','.jsonl','.exe','.pth','.lib','.sh','.png')) or n.startswith(('opencv_videoio_ffmpeg','_test'))}
    shutil.copytree(src,dst,ignore=ignore)
def digest(p):
    with p.open('rb') as fp: return hashlib.file_digest(fp,'sha256').hexdigest()
def stage(d):
    assert sys.version_info[:2]==(3,12) and sys.maxsize>2**32
    rt=d/'runtime'; app=d/'app'
    for name in ('python.exe','pythonw.exe','python3.dll','python312.dll','vcruntime140.dll','vcruntime140_1.dll','LICENSE.txt'):
        copy(PY/name,rt/name)
    for name in ('Lib','DLLs','tcl'):
        tree(PY/name,rt/name)
    site=Path('Lib/site-packages')
    for lib,names in [(numpy,('numpy','numpy.libs','numpy-2.3.5.dist-info')),
                      (PIL,('PIL','pillow-12.3.0.dist-info'))]:
        for name in names:tree(Path(lib.__file__).resolve().parents[1]/name,rt/site/name)
    tree(SRC/'deps',app/'deps')
    copy(SRC/'models/face_landmarker.task',app/'models/face_landmarker.task')
    assert digest(app/'models/face_landmarker.task')=='64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff'
    for name,want in [('dino.onnx','83141175ec78b4ff9a2bb58a4c7c264ba0054d1c2e122e5a8114b79a8d4179ea'),('yunet.onnx','8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4')]:
        dest=app/'models'/name
        copy(SRC/'models'/name,dest)
        assert digest(dest)==want
    for name in ('dinov2.txt','yunet.txt'): copy(P/'licenses'/name,d/'licenses'/name)
    im=Image.new('RGBA',(256,256));dr=ImageDraw.Draw(im)
    dr.rounded_rectangle((0,0,255,255),radius=70,fill='#191c20')
    for poly in (((46,148),(148,46),(212,46),(46,212)),((88,212),(212,88),(212,150),(150,212))):dr.polygon(poly,fill='#f8ce68')
    im.save(app/'gx.ico',sizes=[(i,i) for i in (16,24,32,48,64,128,256)])
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    sdk=P/'.tools/webview2'
    for name in ('NOTICE.txt','LICENSE.txt'):copy(sdk/name,d/'licenses/webview2'/name)
    refs=[]
    for name in ('Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll'):
        copy(sdk/'lib/net462'/name,app/name)
        refs.append('/r:'+str(app/name))
    copy(sdk/'runtimes/win-x64/native/WebView2Loader.dll',app/'WebView2Loader.dll')
    subprocess.run([str(csc),'/nologo','/codepage:65001','/target:winexe','/platform:x64','/optimize+','/win32icon:'+str(app/'gx.ico'),*refs,'/out:'+str(app/'window.exe'),str(P/'window.cs')],check=True)
    subprocess.run([str(csc),'/nologo','/codepage:65001','/target:winexe','/platform:x64','/optimize+','/r:System.Web.Extensions.dll','/win32icon:'+str(app/'gx.ico'),'/out:'+str(d/'光选.exe'),str(P/'launcher.cs')],check=True)
def update(d):
    for name in ('defects.py','moments.py','native_review.py','review_service.py','updater.py','version.py'):
        copy(SRC/name,d/'app'/name)
    for name in ('app/focus.py','app/subjects.py','app/models/nanodet.onnx','licenses/nanodet.txt'):
        copy(P/name,d/name)
    assert digest(d/'app/models/nanodet.onnx')=='4b82da9944b88577175ee23a459dce2e26e6e4be573def65b1055dc2d9720186'
    copy(P/'app/recycle.py',d/'app/recycle.py')
    for name in ('desktop.py','library.py','feedback.py','indexer.py','photoio.py','ranking.py','server.py','vault.py','vision.py','collections_gx.py','duplicates.py','insights.py','web/app.js','web/style.css','web/index.html','web/duplicates.js','web/duplicates.css'):
        copy(P/'app'/name,d/'app'/name)
    for name in ('LICENSE','CHANGELOG.md','使用说明.txt','第三方声明.txt'): copy(P/name,d/name)
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([str(csc),'/nologo','/codepage:65001','/target:winexe','/platform:x64','/optimize+','/r:System.Web.Extensions.dll','/win32icon:'+str(d/'app/gx.ico'),'/out:'+str(d/'光选.exe'),str(P/'launcher.cs')],check=True)
def package(d):
    z=OUT/(NAME+'.zip')
    paths=sorted(p for p in d.rglob('*') if p.is_file())
    with zipfile.ZipFile(z,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as f:
        for p in paths:
            rp=p.relative_to(d)
            assert not set(rp.parts)&{'__pycache__','qa','gallery.db','settings.json'} and p.suffix.lower() not in ('.jsonl','.db','.jpg','.log','.pyc','.nef','.xmp'),rp
            f.write(p,Path(NAME)/rp)
    print('ZIP',len(paths),z.stat().st_size,digest(z),flush=True)
    (OUT/(NAME+'.sha256')).write_text(digest(z)+'  '+z.name+'\n',encoding='ascii')
    (OUT/(NAME+'.zip.sha256')).write_text(digest(z)+'  '+z.name+'\n',encoding='ascii')
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='stage':
        d=Path(tempfile.mkdtemp(prefix='gx_build_'))/NAME
        print(d,flush=True);stage(d)
    else:
        with tempfile.TemporaryDirectory(prefix='gx_release_') as tmp:
            d=Path(tmp)/NAME;stage(d);update(d);package(d)
