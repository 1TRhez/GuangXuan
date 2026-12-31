"""Explicit selections only. Never replace files in the vault or remove originals."""
from library import ROOT, DEST, DATA, uid, volume, check, connect, current_group, source_id, get_state
from pathlib import Path
import time
import os
import json
import hashlib
import shutil
import threading
import uuid

WRITE = threading.Lock()
BLOCK = 2**20

def digest(path):
    with path.open('rb') as fp:
        return hashlib.file_digest(fp,'sha256').hexdigest()

def fingerprint(p, root):
    s = check(p,root)
    return s.st_size,s.st_mtime_ns,s.st_ino,s.st_dev

def plain_dir(folder, root):
    d = root
    check(d,root,True)
    for part in folder.relative_to(root).parts:
        if part in ('','.','..') or ':' in part:
            raise ValueError('不安全的子路径')
        d=d/part
        d.mkdir(exist_ok=True)
        check(d,root,True)

def save_one(entry, root=None, dest=None):
    root=ROOT if root is None else root
    dest=DEST if dest is None else dest
    name,size,tick=entry
    rel=Path(name)
    if rel.drive or rel.root or '..' in rel.parts or ':' in name or not rel.name:
        raise ValueError('非法路径')
    src=root/rel
    dst=dest/rel
    original=fingerprint(src,root)
    if original[:2]!=(size,tick):
        raise ValueError('原片已变化，请重新扫描后确认')
    plain_dir(dst.parent,dest)
    if os.path.lexists(dst):
        before=fingerprint(dst,dest)
        if before[0]!=size or (sha:=digest(src))!=digest(dst):
            raise ValueError('目标已有不同内容，未覆盖')
        if fingerprint(src,root)!=original or fingerprint(dst,dest)!=before:
            raise ValueError('校验期间文件发生变化')
        return False,sha
    if shutil.disk_usage(dest).free < size+256*2**20:
        raise ValueError('剩余空间不足，预留 256 MiB')
    tmp=dst.with_name('.gx-'+uuid.uuid4().hex+'.part')
    sha=hashlib.sha256()
    created=False
    try:
        with src.open('rb') as f,tmp.open('xb') as g:
            created=True
            while block:=f.read(BLOCK):
                sha.update(block)
                g.write(block)
            g.flush()
            os.fsync(g.fileno())
        if check(tmp,dest).st_size!=size or digest(tmp)!=sha.hexdigest():
            raise ValueError('副本校验没有通过')
        if fingerprint(src,root)!=original:
            raise ValueError('复制期间原片发生变化')
        os.utime(tmp,ns=(time.time_ns(),tick))
        check(tmp,dest)
        check(dst.parent,dest,True)
        if dst.resolve(strict=False)!=dst or not dst.is_relative_to(dest) or os.path.lexists(dst):
            raise ValueError('路径或文件已变化')
        # Windows rename fails when the destination exists; never replace user data.
        if os.name!='nt':
            raise OSError('仅支持 Windows 文件系统')
        tmp.rename(dst)
        created=False
        return True,sha.hexdigest()
    finally:
        if created and tmp.exists():
            check(tmp,dest)
            if tmp.is_relative_to(dest) and tmp.parent==dst.parent and tmp.suffix=='.part':
                tmp.unlink()

def verify_pack(row):
    items=json.loads(row['pack'])
    if not items or items[0][0]!=row['path'] or uid(items)!=row['id']:
        raise ValueError('索引有误，请重新扫描')
    return items

def mark(ids,flag):
    from feedback import mark as save_mark
    return save_mark(ids,flag)


def _live(row, items):
    """Reject stale bundles before copying and again before recording success."""
    photo=ROOT/row['path']
    st=check(photo,ROOT)
    if row['source_id'] and row['source_id']!=source_id(st):
        raise ValueError('原片已变化，请重新扫描后确认')
    current=current_group(photo,ROOT)
    # Legacy rows can have a different order for their companions.
    if not current or current[0]!=items[0] or sorted(current[1:])!=sorted(items[1:]):
        raise ValueError('原片已变化或关联文件已增减、更新，请重新扫描后确认')
    return source_id(st)


def _record(cx, key, hashes, timestamp):
    cx.execute('INSERT INTO backup_manifest(id,recorded_at,hashes) VALUES(?,?,?)',
               (key,timestamp,json.dumps(hashes,ensure_ascii=False)))


def _hashed(path, root):
    before=fingerprint(path,root)
    result=digest(path)
    if fingerprint(path,root)!=before:
        raise ValueError('文件在核验期间发生变化')
    return result


def _verify_row(row):
    items=verify_pack(row)
    _live(row,items)
    expected=json.loads(row['hashes']) if row['hashes'] else None
    if expected is not None and (not isinstance(expected,dict) or set(expected)!={x[0] for x in items}):
        raise ValueError('历史备份清单与文件组不符')
    hashes={}
    missing=False
    for name,size,_ in items:
        dst=DEST/name
        try:
            st=check(dst,DEST)
        except FileNotFoundError:
            missing=True
            continue
        if st.st_size!=size:
            return 'changed',None
        got=_hashed(dst,DEST)
        # Backups from before the manifest migration can only be checked
        # against a still-present source, never by size or mtime alone.
        if got!=(expected[name] if expected is not None else _hashed(ROOT/name,ROOT)):
            return 'changed',None
        hashes[name]=got
    _live(row,items)
    if missing:
        return 'missing',None
    return 'valid',hashes if expected is None else None


def verify_backups():
    """Audit whole photo bundles. An unavailable drive must not erase good flags."""
    if not WRITE.acquire(blocking=False):
        raise ValueError('已有写入操作，请稍候')
    try:
        with connect() as cx:
            cx.execute('BEGIN')
            rev=get_state(cx,'scan_rev',0)
            rows=cx.execute('''SELECT p.id,path,pack,source_id,
                (SELECT hashes FROM backup_manifest WHERE id=p.id ORDER BY rowid DESC LIMIT 1) hashes
                FROM photos p WHERE active=1 AND (backed=1 OR check_state IN ('missing','changed'))
                ORDER BY path''').fetchall()
        count=len(rows)
        report=dict(checked=count,valid=0,missing=0,changed=0,unknown=0,errors=[])
        def unavailable(exc):
            return dict(checked=count,valid=0,missing=0,changed=0,unknown=count,
                        errors=[f'本轮未更新备份状态：{exc}'])
        updates=[]
        try:
            volume(ROOT);volume(DEST)
            for row in rows:
                try:
                    status,hashes=_verify_row(row)
                    if status=='missing':
                        report['errors'].append(f"{row['path']}：缺少副本，可重新备份")
                    elif status=='changed':
                        report['errors'].append(f"{row['path']}：副本与核验清单不符，未覆盖")
                except ValueError as exc:
                    status,hashes='changed',None
                    report['errors'].append(f"{row['path']}：{exc}")
                except OSError as exc:
                    volume(ROOT);volume(DEST)
                    report['unknown']+=1
                    report['errors'].append(f"{row['path']}：无法核验，保留原状态。{exc}")
                    continue
                report[status]+=1
                updates.append((row['id'],status,hashes))
            # Recheck both serial numbers after lengthy reads. Group updates
            # in one short transaction; no intermediate 'missing' on unplug.
            volume(ROOT);volume(DEST)
        except OSError as exc:
            return unavailable(exc)
        with connect() as cx:
            cx.execute('BEGIN IMMEDIATE')
            if rev!=get_state(cx,'scan_rev',0):
                return unavailable('扫描已更新图库，请在扫描完成后重新核验')
            now=int(time.time())
            for key,status,hashes in updates:
                cx.execute('''UPDATE photos SET backed=?,check_state=?,checked_at=?
                              WHERE id=? AND active=1''',(int(status=='valid'),status,now,key))
                if hashes:
                    _record(cx,key,hashes,now)
        return report
    finally:
        WRITE.release()

def backup(ids):
    volume(ROOT)
    volume(DEST)
    copied=skipped=0
    errors=[]
    if not WRITE.acquire(blocking=False):
        raise ValueError('已有写入操作，请稍候')
    try:
        with connect() as cx:
            rows={row['id']:row for row in cx.execute('SELECT id,path,pack,source_id FROM photos WHERE mark=1 AND active=1')}
        if any(key not in rows for key in ids):
            raise ValueError('只允许复制手动精选的照片，请刷新')
        with (DATA/'备份记录.jsonl').open('a',encoding='utf8') as log:
            for key in ids:
                row=rows[key]
                try:
                    changes=False;hashes={};targets={}
                    volume(ROOT);volume(DEST)
                    items=verify_pack(row)
                    identity=_live(row,items)
                    for entry in items:
                        added,sha=save_one(entry)
                        changes |= added
                        hashes[entry[0]]=sha
                        targets[entry[0]]=fingerprint(DEST/entry[0],DEST)
                        log.write(json.dumps([time.strftime('%Y-%m-%d %H:%M:%S'),key,entry[0],sha,'已复制' if added else '相同'],ensure_ascii=False)+'\n')
                    log.flush()
                    volume(ROOT);volume(DEST)
                    if identity!=_live(row,items) or any(fingerprint(DEST/name,DEST)!=fp for name,fp in targets.items()):
                        raise ValueError('复制期间文件组发生变化，请重新核对')
                    with connect() as cx:
                        now=int(time.time())
                        changed=cx.execute('''UPDATE photos SET backed=1,check_state='valid',checked_at=?,source_id=?
                                WHERE id=? AND active=1 AND mark=1 AND (source_id IS NULL OR source_id=?)''',
                                (now,identity,key,identity))
                        if changed.rowcount!=1:
                            raise ValueError('图库或标记在复制时变化，请刷新后核对')
                        _record(cx,key,hashes,now)
                    if changes:
                        copied+=1
                    else:
                        skipped+=1
                except (OSError,ValueError) as e:
                    errors.append(row['path']+'：'+str(e))
                    if isinstance(e,OSError) or '空间不足' in str(e):
                        errors.append('未继续处理剩余条目，请检查磁盘后重试。')
                        break
    finally:
        WRITE.release()
    return {'ok':True,'copied':copied,'skipped':skipped,'errors':errors}
