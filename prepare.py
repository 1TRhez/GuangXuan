"""Prepare a clean checkout from a local Windows release or its models directory."""
import argparse, hashlib, os, subprocess, sys, tempfile, zipfile, urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parent
TOOLS=ROOT/'.tools'
SDK='Microsoft.Web.WebView2.1.0.3405.78.nupkg'
SDK_HASH='d035807b2aaba871e8c014759626f566e96934e6ce6f0587056ee81d5228c373'
MODELS={
    'nanodet.onnx':'4b82da9944b88577175ee23a459dce2e26e6e4be573def65b1055dc2d9720186',
    'dino.onnx':'83141175ec78b4ff9a2bb58a4c7c264ba0054d1c2e122e5a8114b79a8d4179ea',
    'yunet.onnx':'8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4',
    'face_landmarker.task':'64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff',
}

def verified(data, expected, target):
    if hashlib.sha256(data).hexdigest()!=expected:
        raise ValueError('校验失败：'+target.name)
    target.parent.mkdir(parents=True,exist_ok=True)
    if not target.exists() or target.read_bytes()!=data:target.write_bytes(data)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('models',type=Path,help='光选 Windows 完整版 zip 或解压后的 app/models 目录')
    args=parser.parse_args()
    if sys.version_info[:2]!=(3,12) or os.name!='nt' or sys.maxsize<2**32:
        parser.error('需 Windows x64 和 CPython 3.12 x64')
    out=ROOT/'app/models'
    if args.models.is_dir():
        for name,digest in MODELS.items():verified((args.models/name).read_bytes(),digest,out/name)
    else:
        with zipfile.ZipFile(args.models) as z:
            for name,digest in MODELS.items():
                candidates=[n for n in z.namelist() if n.endswith('/app/models/'+name)]
                if len(candidates)!=1:raise ValueError('安装包缺少唯一模型：'+name)
                verified(z.read(candidates[0]),digest,out/name)
    TOOLS.mkdir(exist_ok=True)
    local=TOOLS/SDK
    if local.exists():data=local.read_bytes()
    else:
        with urllib.request.urlopen('https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.3405.78/'+SDK.lower(),timeout=120) as resp:data=resp.read()
    verified(data,SDK_HASH,local)
    with zipfile.ZipFile(local) as z:
        for name in ['LICENSE.txt','NOTICE.txt','lib/net462/Microsoft.Web.WebView2.Core.dll',
                     'lib/net462/Microsoft.Web.WebView2.WinForms.dll','runtimes/win-x64/native/WebView2Loader.dll']:
            z.extract(name,TOOLS/'webview2')
    deps=ROOT/'app/deps'
    if deps.exists():
        print('已保留现有 app/deps；更新时请先移走该目录。');return
    with tempfile.TemporaryDirectory(dir=TOOLS) as tmp:
        target=Path(tmp)/'deps'
        subprocess.run([sys.executable,'-m','pip','install','--target',str(target),'--no-deps',
                        '--only-binary=:all:','--no-compile','-r',str(ROOT/'requirements.txt')],check=True)
        target.rename(deps)

if __name__=='__main__':main()
