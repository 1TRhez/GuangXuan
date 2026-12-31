from pathlib import Path
import zipfile,tempfile,subprocess,sys,os,hashlib
p=Path(__file__).resolve().parents[1]
z=p.parent/'光选发布'/'GuangXuan-2.2-beta2-win64.zip'
assert hashlib.file_digest(z.open('rb'),'sha256').hexdigest()==z.with_suffix('.sha256').read_text().split()[0]
with tempfile.TemporaryDirectory(prefix='光选 解压验证 ') as tmp,zipfile.ZipFile(z) as f:
    root=Path(tmp)/z.stem
    denied=[str(v) for v in (p,Path.home(),Path(sys.base_prefix)) if len(str(v))>5]
    denied += [s.replace('\\','/') for s in denied]
    patterns=[s.encode(encoding) for s in denied for encoding in ('utf8','utf-16le')]
    for name in f.namelist():
        assert name.startswith(z.stem+'/') and '..' not in Path(name).parts
        assert not name.lower().endswith(('.sqlite','.gxmarks','.db','.db-wal','.db-shm','.log','.jsonl','.jpg','.jpeg','.png','.webp','.tif','.tiff','.nef','.nrw','.dng','.cr2','.cr3','.heic','.heif','.arw','.xmp','.aae','.dop','.pyc','settings.json','direct_url.json')),name
        b=f.read(name)
        assert not any(pat in b for pat in patterns),name
    print('ZIP CRC, privacy and paths OK:',len(f.namelist()),sum(i.file_size for i in f.infolist()),flush=True)
    f.extractall(tmp)
    assert (root/'光选.exe').read_bytes().startswith(b'MZ')
    assert (root/'app/window.exe').read_bytes().startswith(b'MZ')
    for code in [*(p/'app').glob('*.py'),*(p/'app/web').glob('*')]:
        if code.is_file() and code.suffix in ['.py','.js','.css','.html']:
            assert code.read_bytes()==(root/code.relative_to(p)).read_bytes(),code
    env={k:v for k,v in os.environ.items() if k not in ['PYTHONPATH','PYTHONHOME','TCL_LIBRARY','TK_LIBRARY']}
    env['PATH']=str(root/'runtime')+';C:\\Windows\\System32;C:\\Windows'
    subprocess.run([root/'runtime/python.exe','-I','-B','-X','utf8',p/'tests/portable_smoke.py',*sys.argv[1:]],cwd=root,env=env,check=True,timeout=200)
    print('RELEASE PASS',flush=True)
