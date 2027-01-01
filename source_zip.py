"""Emit a text-only source distribution. Never recurse into user or dependency trees."""
import hashlib, zipfile, sys
from pathlib import Path

root=Path(__file__).resolve().parent
out=root.parent/'光选发布'
out.mkdir(exist_ok=True)
archive=out/'GuangXuan-2.3.0-source.zip'
paths=[root/name for name in ('.gitignore','README.md','CHANGELOG.md','LICENSE','build.py','source_zip.py','prepare.py',
       'requirements.txt','launcher.cs','window.cs','使用说明.txt','第三方声明.txt','licenses/dinov2.txt','licenses/yunet.txt')]
paths.append(root/'licenses/nanodet.txt')
paths.extend(sorted((root/'app').glob('*.py')))
paths.extend(sorted((root/'tests').glob('*.py')))
paths.extend(sorted(p for p in (root/'app/web').iterdir() if p.suffix in ('.html','.css','.js')))
private=[str(p).lower().replace('\\','/') for p in [root.parent,Path.home(),Path(sys.base_prefix)] if len(str(p))>5]
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for path in paths:
        if path.is_symlink() or not path.resolve().is_relative_to(root):raise ValueError(path)
        data=path.read_bytes()
        text=data.decode('utf8').lower().replace('\\','/')
        if '\0' in text or any(s in text for s in private):raise ValueError(path)
        z.writestr('GuangXuan/'+path.relative_to(root).as_posix(),data)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    for name in z.namelist():print(name)
digest=hashlib.sha256(archive.read_bytes()).hexdigest()
archive.with_suffix('.sha256').write_text(digest+'  '+archive.name+'\n',encoding='ascii')
print(len(paths),'source files',archive.stat().st_size,'bytes',digest)
