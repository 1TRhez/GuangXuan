"""Incremental, restartable index. Features are committed in small batches."""
import argparse
import concurrent.futures as cf
import json
import os
import time
import sys
import msvcrt
import re
from collections import deque
from pathlib import Path
from library import ROOT, DATA, init, connect, state, list_files, check, source_id, uid, volume

ANALYSIS_VERSION = 6


def progress(stage, done=0, total=0, running=True):
    p = dict(stage=stage, done=done, total=total, running=running, at=int(time.time()))
    with connect() as cx:
        state(cx,'progress',p)
    count = f' {done}/{total}' if total else (f' · 已检查 {done} 个文件' if done else '')
    print(f'{stage}{count} · {time.monotonic()-START:.1f}s',flush=True)


def describe(task, engine, identity=None):
    from photoio import load_photo
    level, id_, bundle = task
    path,size,mtime = bundle[0]
    src = ROOT/path
    info = (id_,path,json.dumps(bundle,ensure_ascii=False),sum(a[1] for a in bundle),int(level==0))
    try:
        if src.suffix.lower() in ('.tif','.tiff') and size>128*2**20:
            raise ValueError('大幅 TIFF，跳过自动解码，请在原软件中查看')
        st = check(src,ROOT)
        if (st.st_size, st.st_mtime_ns)!=(size,mtime) or (identity and source_id(st)!=identity):
            raise ValueError('文件已变更，请重新扫描')
        image,meta = load_photo(src, 896)
        meta['previewSize']=list(image.size)
        metrics, pixels, thumb = engine.analyse(image)
        meta['analysis_version']=ANALYSIS_VERSION
        if hints:=metrics.get('insights'):
            speed=re.search(r'1/(\d+)s',meta.get('exif',''))
            if speed and int(speed[1])>=1000 and hints['topic'] in ('街拍','其他'):
                hints.update(topic='运动',detail='高速快门，可能在捕捉动作 · '+hints['detail'].split(' · ')[-1])
            meta['insights']=hints
        after=check(src,ROOT)
        if (after.st_size,after.st_mtime_ns)!=(size,mtime) or source_id(after)!=source_id(st):
            raise ValueError('文件已变更，请重新扫描')
        return info+(json.dumps(meta,ensure_ascii=False),json.dumps(metrics),''), pixels, thumb
    except Exception as exc:
        err = str(exc) if isinstance(exc,ValueError) else '无法生成预览 · '+type(exc).__name__
        return info+('{}','{}',err[:180]),None,None


def pending(workers, tasks, engine, identities):
    # Bound the queue, so decoded frames never fill system RAM.
    with cf.ThreadPoolExecutor(workers) as pool:
        q=deque()
        for task in tasks:
            q.append(pool.submit(describe,task,engine,identities[task[1]]))
            if len(q)>=workers*3:
                yield q.popleft().result()
        while q:
            yield q.popleft().result()


def bump_scan(cx):
    # The ranking worker sees either the entire batch+revision or neither.
    cx.execute("UPDATE state SET value=CAST(CAST(value AS INTEGER)+1 AS TEXT) WHERE key='scan_rev'")


def inherited(cx, previous, info, identity, thumb):
    """Inherit the latest live decision only when just the companions changed."""
    fresh = (0,'legacy',0)
    if len(previous)!=1 or info[-1]:
        return fresh
    row=previous[0]
    if row['id']==info[0] or row['source_id'] not in (None, identity):
        return fresh
    old,new=json.loads(row['pack']),json.loads(info[2])
    if not old or uid(old)!=row['id'] or old[0]!=new[0] or old[1:]==new[1:]:
        return fresh
    # The old database has no NTFS IDs. Also compare the actual preview
    # when available, so edited pixels with preserved times are not relabelled.
    prior=cx.execute('SELECT jpg FROM thumbs WHERE id=?',(row['id'],)).fetchone()
    if prior and prior['jpg']!=thumb:
        return fresh
    if not prior and not row['source_id']:
        return fresh
    return row['mark'],row['origin'],row['mark_rev']


def write_batch(rows, engine, identities):
    good = [a[1] for a in rows if a[1] is not None]
    vectors = iter(engine.embed(good)) if good else iter(())
    with connect() as cx:
        cx.execute('BEGIN IMMEDIATE')  # fetch the user's latest P/X/U, not the scan-start snapshot
        for info,x,thumb in rows:
            key,path=info[:2]
            identity=identities[key]
            previous=cx.execute('''SELECT id,pack,source_id,mark,origin,mark_rev FROM photos
                                   WHERE active=1 AND path=?''',(path,)).fetchall()
            retry=any(r['id']==key and r['source_id'] in (None,identity) for r in previous)
            cx.execute('UPDATE photos SET active=0 WHERE path=? AND active=1 AND id<>?',(path,key))
            if not retry:
                # A -> B -> A: the previous incarnation of A is history, never the
                # authoritative source of a decision or of a successful backup.
                cx.execute('''INSERT INTO photo_history
                    SELECT id,path,pack,source_id,mark,origin,mark_rev,backed,check_state,checked_at,?
                    FROM photos WHERE id=?''',(time.time_ns(),key))
                decision=inherited(cx,previous,info,identity,thumb)
                cx.execute('''UPDATE photos SET mark=?,origin=?,mark_rev=?,backed=0,
                    check_state='',checked_at=NULL,score=0,sharp=0,exposure=0,style=NULL,
                    tech=0,taste=0,gem=0,taste_pick=0,gem_pick=0,pref=NULL,
                    grp=NULL,rk=1,kind='review',reason='等待评分' WHERE id=?''',(*decision,key))
            else:
                decision=next((r['mark'],r['origin'],r['mark_rev']) for r in previous if r['id']==key)
            vec = next(vectors).astype('<f4').tobytes() if x is not None else None
            cx.execute('''INSERT INTO photos(id,path,pack,bytes,ref,meta,metrics,error,vec,source_id,mark,origin,mark_rev)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET meta=excluded.meta, metrics=excluded.metrics,
                error=excluded.error,vec=excluded.vec,source_id=excluded.source_id,active=1,moment=NULL''',info+(vec,identity,*decision))
            cx.execute('DELETE FROM review_crops WHERE id=?',(key,))
            if thumb:
                cx.execute('INSERT OR REPLACE INTO thumbs VALUES(?,?)',(info[0],thumb))
            else:
                cx.execute('DELETE FROM thumbs WHERE id=?',(key,))
        bump_scan(cx)


def run(args):
    from itertools import islice
    def checkpoint():
        if getattr(args,'stop',None) and args.stop.is_set():
            raise InterruptedError('扫描已停止，可继续扫描')
    progress('正在清点照片和关联文件，已有图库可直接打开')
    last_tick=time.monotonic()
    def counting(n):
        nonlocal last_tick
        checkpoint()
        if time.monotonic()-last_tick>=4:
            progress('正在清点照片和关联文件',n)
            last_tick=time.monotonic()
    identities={}
    folders={}
    jobs=list_files(identities,on_count=counting,folders=folders)
    full=not args.sample
    if full:
        # Publish the complete directory inventory before any image decoding.
        checkpoint()
        with connect() as cx:
            cx.execute('BEGIN IMMEDIATE')
            state(cx,'folders',folders)
            state(cx,'folder_rev',str(time.time_ns()))
    if not full:
        jobs=[j for j in jobs if j[0]==0]+[j for j in jobs if j[0]!=0][:args.sample]
    if not jobs:
        raise RuntimeError('扫描为空，不更改原有索引')
    progress('正在比对已有图库',0,len(jobs))
    with connect() as cx:
        existing={r['id'] for r in cx.execute('SELECT id,source_id,error,meta FROM photos WHERE active=1')
                  if r['source_id'] in (None,identities.get(r['id'])) and not (args.retry and r['error'])
                  and (r['error'] or json.loads(r['meta']).get('analysis_version')==ANALYSIS_VERSION)}
    todo=[j for j in jobs if j[1] not in existing]
    done=len(jobs)-len(todo)
    total=len(jobs)
    progress('提取预览和视觉特征',done,total)
    if todo:
        from vision import Vision
        engine=Vision(cpu=args.cpu)
        print('backend',engine.dino.get_providers(),flush=True)
        stream=pending(args.workers,todo,engine,identities)
        last=ranked=time.monotonic()
        while rows:=list(islice(stream,12)):
            checkpoint()
            volume(ROOT)
            write_batch(rows,engine,identities)
            done+=len(rows)
            if time.monotonic()-last>6 or done==total:
                last=time.monotonic()
                progress('提取预览和视觉特征',done,total)
            # Keep recommendations usable before a long first scan finishes.
            if not args.extract_only and done<total and time.monotonic()-ranked>150:
                from ranking import rank
                rank()
                ranked=time.monotonic()
    if full:
        checkpoint()
        volume(ROOT)
        with connect() as cx:
            cx.execute('BEGIN IMMEDIATE')
            cx.execute('CREATE TEMP TABLE live(id TEXT PRIMARY KEY, source_id TEXT)')
            cx.executemany('INSERT INTO live VALUES(?,?)',identities.items())
            cx.execute('UPDATE photos SET active=0 WHERE active=1 AND id NOT IN (SELECT id FROM live)')
            cx.execute('''UPDATE photos SET source_id=(SELECT source_id FROM live WHERE id=photos.id)
                          WHERE active=1 AND source_id IS NULL''')
            bump_scan(cx)
    if not args.extract_only:
        progress('按相册整理连拍与推荐',done,total)
        from ranking import rank
        rank()
    progress('样本已入库' if args.sample else '本地扫描完成',done,total,False)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--sample',type=int,default=0)
    parser.add_argument('--extract-only',action='store_true')
    parser.add_argument('--cpu',action='store_true')
    parser.add_argument('--retry',action='store_true')
    parser.add_argument('--workers',type=int,default=3,choices=range(1,7))
    args=parser.parse_args()
    START=time.monotonic()
    init()
    with (DATA/'scan.lock').open('a+b') as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            print('已有扫描任务在运行。');sys.exit(2)
        try:
            run(args)
        except BaseException:
            progress('扫描中断，可重新扫描续跑',running=False)
            raise
