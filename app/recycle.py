"""Recycle only confirmed, unchanged exclusions. Keep a safety link until verified."""
import ctypes as c
import hashlib, hmac, json, os, secrets, time
from contextlib import nullcontext
from pathlib import Path
import library as lib
from vault import verify_pack, _live

_secret=secrets.token_bytes(32)

class _Operation(c.Structure):
    _fields_=[('hwnd',c.c_void_p),('op',c.c_uint),('src',c.c_wchar_p),('dest',c.c_wchar_p),
              ('flags',c.c_ushort),('aborted',c.c_int),('mapping',c.c_void_p),('title',c.c_wchar_p)]

def _shell(path):
    # FO_DELETE, FOF_ALLOWUNDO | NO_UI | NOCONNECTEDELEMENTS
    source=c.create_unicode_buffer(str(path)+'\0')
    op=_Operation(None,3,c.cast(source,c.c_wchar_p),None,0x04|0x10|0x40|0x400|0x2000)
    return c.windll.shell32.SHFileOperationW(c.byref(op))==0 and not op.aborted

def _in_bin(link):
    k=c.windll.kernel32
    first=k.FindFirstFileNameW
    first.restype=c.c_void_p
    buf=c.create_unicode_buffer(32768)
    n=c.c_ulong(len(buf))
    handle=first(str(link),0,c.byref(n),buf)
    if handle==c.c_void_p(-1).value:return False
    try:
        while True:
            if buf.value.lower().startswith('\\$recycle.bin\\') and Path(buf.value).name.upper().startswith('$R'):
                return True
            n.value=len(buf)
            if not k.FindNextFileNameW(c.c_void_p(handle),c.byref(n),buf):return False
    finally:
        k.FindClose(c.c_void_p(handle))

def _identity(path):
    st=lib.check(path,lib.ROOT)
    if any(x in str(path) for x in '*?') or ':' in str(path)[2:]:
        raise ValueError('不支持该文件路径')
    if st.st_nlink!=1 or st.st_file_attributes & 1 or len(str(path))>=259:
        raise ValueError(f'不处理多重硬链接、只读或路径过长的文件：{path.name}')
    return [lib.source_id(st),st.st_size,st.st_mtime_ns]

def _move(path,expected):
    if _identity(path)!=expected:raise ValueError('文件已变化，请重新扫描')
    guard=path.with_name('.gx-safe-'+secrets.token_hex(10))
    os.link(path,guard)
    try:
        st=lib.check(guard,lib.ROOT)
        if not guard.samefile(path) or [lib.source_id(st),st.st_size,st.st_mtime_ns]!=expected:
            raise ValueError('文件已被替换')
        if not _shell(path) or os.path.lexists(path) or not _in_bin(guard):
            raise OSError('无法确认移入回收站，请检查磁盘回收站设置')
    except Exception:
        try:
            if os.path.lexists(path) and guard.samefile(path):guard.unlink()
            else:guard.rename(path)  # Windows rename never overwrites
        except OSError as exc:
            raise OSError(f'请保留并检查安全副本：{guard}') from exc
        raise
    guard.unlink()

def _plan(cx,ids):
    lib.volume(lib.ROOT)
    if lib.get_state(cx,'progress',{}).get('running'):raise ValueError('请等待扫描完成')
    rows=[]; files={}; kept=[]
    for key in ids:
        row=cx.execute('SELECT id,path,pack,source_id,mark_rev FROM photos WHERE id=? AND active=1 AND mark=-1',(key,)).fetchone()
        if not row or not row['source_id']:raise ValueError('排除状态已变化或缺少文件标识，请扫描更新后重试')
        pack=verify_pack(row)
        _live(row,pack)
        paths=[]
        members={lib.ROOT/x[0] for x in pack}
        for name,size,mtime in pack:
            p=lib.ROOT/name
            # A stem sidecar may also belong to a separate render, even a new unindexed one.
            if p.suffix.lower() in lib.SIDE:
                possible=[p.with_suffix(''),*(p.with_suffix(ext) for ext in lib.EXT)]
                if any(other not in members and os.path.lexists(other) for other in possible):
                    kept.append(name);continue
            identity=_identity(p)
            if identity[1:]!=[size,mtime] or name in files:raise ValueError('关联文件变化或重复，请重新扫描')
            files[name]=identity;paths.append(name)
        rows.append((key,row['mark_rev'],paths))
    return rows,files,kept

def request(ids,execute,ticket,scanner):
    if len(ids)>1000:raise ValueError('每次最多处理 1000 张，请缩小相册或搜索范围')
    with (scanner.gate if scanner else nullcontext()),lib.connect() as cx:
        if scanner and (scanner.busy() or scanner.closing):raise ValueError('正在扫描或退出，请稍后重试')
        if getattr(scanner,'reviewing',False):raise ValueError('原片复查中，请稍后重新确认清单')
        cx.execute('BEGIN IMMEDIATE' if execute else 'BEGIN')
        rows,files,kept=_plan(cx,ids)
        now=int(time.time())
        stamp=ticket.get('at') if execute and isinstance(ticket,dict) else now
        if type(stamp)!=int or not 0<=now-stamp<=600:raise ValueError('请重新确认删除范围')
        data=json.dumps([stamp,lib.get_state(cx,'scan_rev'),rows,files,kept]).encode()
        expected=dict(at=stamp,signature=hmac.new(_secret,data,hashlib.sha256).hexdigest())
        if not execute:return dict(ticket=expected,files=list(files),kept=kept,bytes=sum(x[1] for x in files.values()))
        if ticket!=expected:raise ValueError('清单已变化，请重新确认')
        moved=done=0;problem='';folders=lib.get_state(cx,'folders',{})
        for key,_,paths in rows:
            try:
                lib.volume(lib.ROOT)
                for name in reversed(paths): # main last
                    _move(lib.ROOT/name,files[name]);moved+=1
            except (ValueError,OSError) as exc:
                problem=f'{paths[0]}：{exc}';break
            cx.execute('UPDATE photos SET active=0 WHERE id=?',(key,))
            folder=paths[0].rpartition('/')[0]
            if folder in folders:folders[folder]=max(0,folders[folder]-1)
            done+=1
        if moved:
            lib.state(cx,'folders',folders);lib.state(cx,'folder_rev',str(time.time_ns()))
            lib.state(cx,'scan_rev',lib.get_state(cx,'scan_rev',0)+1)
        return dict(done=done,moved=moved,problem=problem)
