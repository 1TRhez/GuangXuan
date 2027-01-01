"""Library maintenance is only available before opening the server, under desktop.lock."""
from pathlib import Path
from contextlib import closing
from datetime import datetime
import os, sqlite3, json, hashlib, threading, queue, uuid, re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import library as L

SCHEMA = 2

def key(cfg):
    return L.uid([str(Path(cfg['source'])).casefold(), cfg['source_id']])

def database(cfg):
    return L.HOME / 'libraries' / key(cfg) / 'gallery.db'

def records():
    file = L.HOME / 'libraries.json'
    return json.loads(file.read_text('utf8')) if file.exists() else []

def save(rows):
    tmp = L.HOME / 'libraries.tmp'
    tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=2), 'utf8')
    tmp.replace(L.HOME / 'libraries.json')

def remember(cfg):
    rows = records()
    name = next((c['name'] for c in rows if key(c)==key(cfg)), Path(cfg['source']).name)
    save([dict(cfg,name=name,schema=SCHEMA)] + [r for r in rows if key(r)!=key(cfg)])

def snapshots(cfg):
    return sorted(database(cfg).parent.glob('snapshot-*.sqlite'),reverse=True)

def copy_db(src, dst):
    if not src.is_file() or dst.exists(): raise ValueError('数据库不存在或目标已存在')
    tmp = dst.with_suffix('.'+uuid.uuid4().hex+'.tmp')
    try:
        with closing(sqlite3.connect(src.as_uri()+'?mode=ro',uri=True)) as a, closing(sqlite3.connect(tmp)) as b:
            a.backup(b)
            b.execute('PRAGMA journal_mode=DELETE')
            if b.execute('PRAGMA quick_check').fetchone()[0] != 'ok': raise ValueError('数据库完整性检查失败')
            b.execute('SELECT id,pack,mark,origin FROM photos LIMIT 1')
        tmp.rename(dst)
    finally:
        tmp.unlink(missing_ok=True)

def snapshot(cfg, label='manual'):
    db = database(cfg)
    target=db.with_name('snapshot-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'-'+label+'.sqlite')
    copy_db(db,target)
    return target

def before_open(cfg):
    if database(cfg).exists() and not any(key(c)==key(cfg) and c.get('schema')==SCHEMA for c in records()):
        snapshot(cfg,'upgrade')

def restore(cfg, src):
    if src not in snapshots(cfg): raise ValueError('只能恢复本图库的快照')
    db=database(cfg)
    with closing(sqlite3.connect(src.as_uri()+'?mode=ro',uri=True)) as a:
        if a.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('快照损坏')
        a.execute('SELECT id,pack,mark,origin FROM photos LIMIT 1')
        if db.exists(): snapshot(cfg,'before-restore')
        # SQLite backup is transactional, including on a database with a WAL.
        with closing(sqlite3.connect(db)) as b:
            a.backup(b)
            with b:b.execute("UPDATE photos SET backed=0,check_state='',checked_at=NULL")
    return '已恢复快照，请重新扫描并核验备份。'

def checked_hash(cfg,row,root=None):
    root=root or Path(cfg['source'])
    pack=json.loads(row['pack'])
    path=root/row['path']
    if not pack or L.uid(pack)!=row['id'] or pack[0][0]!=row['path'] or ':' in row['path']:
        raise ValueError('照片索引无效')
    def check():
        st=L.check(path,root)
        if [st.st_size,st.st_mtime_ns]!=pack[0][1:] or L.source_id(st)!=row['source_id']:
            raise ValueError('原片发生变化，请重新扫描')
    check()
    with path.open('rb') as stream:
        if L.source_id(os.fstat(stream.fileno()))!=row['source_id']:raise ValueError('原片已更换')
        sha=hashlib.file_digest(stream,'sha256').hexdigest()
    check()
    return sha

def check_volume(cfg):
    if L.serial(Path(cfg['source']))!=cfg['source_id']:raise ValueError('原片盘未连接或卷标识已变化')
    if not database(cfg).is_file():raise ValueError('请先打开图库并扫描')

def export_marks(cfg,target):
    check_volume(cfg)
    if target.suffix.lower()!='.gxmarks' or target.exists():raise ValueError('请使用新的 .gxmarks 文件名，已有文件不会覆盖')
    result=[]
    with L.connect(database(cfg)) as cx:
        for row in cx.execute('SELECT * FROM photos WHERE active=1 AND mark<>0 ORDER BY mark_rev'):
            result.append(dict(path=row['path'],sha256=checked_hash(cfg,row),mark=row['mark'],origin=row['origin'],rev=row['mark_rev']))
    check_volume(cfg)
    with target.open('x',encoding='utf8') as stream:json.dump({'version':1,'marks':result},stream,ensure_ascii=False)
    return f'已导出 {len(result)} 条标记与学习来源。请将清单保存在私人位置。'

def preview_import(cfg,src):
    check_volume(cfg)
    if src.stat().st_size>128*1024**2:raise ValueError('标记文件过大')
    data=json.loads(src.read_text('utf8'))
    if not isinstance(data,dict) or data.get('version')!=1 or not isinstance(data.get('marks'),list):raise ValueError('不支持的清单版本')
    counts={'缺失':0,'内容或身份变化':0,'已有标记':0}
    seen=set();plan=[]
    with L.connect(database(cfg)) as cx:
        for rec in data['marks']:
            if not isinstance(rec,dict) or not isinstance(rec.get('path'),str) or rec['path'] in seen or not re.fullmatch('[0-9a-f]{64}',str(rec.get('sha256'))) or type(rec.get('mark'))!=int or rec['mark'] not in (-1,1) or rec.get('origin') not in ('manual','legacy','batch') or type(rec.get('rev'))!=int or rec['rev']<0:
                raise ValueError('无效或重复的标记')
            seen.add(rec['path'])
            rows=cx.execute('SELECT * FROM photos WHERE active=1 AND path=?',(rec['path'],)).fetchall()
            if len(rows)!=1:counts['缺失']+=1;continue
            row=rows[0]
            if row['mark']:counts['已有标记']+=1;continue
            try:matches=checked_hash(cfg,row)==rec['sha256']
            except (OSError,ValueError):matches=False
            if not matches:counts['内容或身份变化']+=1;continue
            plan.append((row['id'],rec))
    return plan,counts

def apply_import(cfg,plan):
    if not plan:return '没有可导入的记录。'
    check_volume(cfg);snapshot(cfg,'before-import')
    with L.connect(database(cfg)) as cx:
        cx.execute('BEGIN IMMEDIATE');rev=L.get_state(cx,'feedback_rev',0);last=None
        for ident,rec in sorted(plan,key=lambda x:x[1]['rev']):
            row=cx.execute('SELECT * FROM photos WHERE active=1 AND id=? AND mark=0',(ident,)).fetchone()
            if row is None or checked_hash(cfg,row)!=rec['sha256']:raise ValueError('预览后数据发生变化，本次未导入')
            if last!=rec['rev']:rev+=1;last=rec['rev']
            cx.execute('UPDATE photos SET mark=?,origin=?,mark_rev=? WHERE id=?',(rec['mark'],rec['origin'],rev if rec['origin']=='manual' else 0,ident))
        check_volume(cfg);L.state(cx,'feedback_rev',rev)
    return f'已导入 {len(plan)} 条标记。下次打开将重新计算推荐。'

def reset(cfg):
    snapshot(cfg,'before-reset')
    with L.connect(database(cfg)) as cx:
        cx.execute("UPDATE photos SET origin='legacy',mark_rev=0 WHERE origin='manual' AND mark<>0")
        L.state(cx,'feedback_rev',L.get_state(cx,'feedback_rev',0)+1)
    return '标记已保留。下次打开将重新计算推荐，风格参考不变。'

def clean(cfg):
    db=database(cfg);before=db.stat().st_size
    with L.connect(db) as cx:
        n=cx.execute('DELETE FROM thumbs WHERE id NOT IN (SELECT id FROM photos WHERE active=1)').rowcount
        if cx.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='review_crops'").fetchone():
            n+=cx.execute('DELETE FROM review_crops WHERE id NOT IN (SELECT id FROM photos WHERE active=1)').rowcount
        cx.commit();cx.execute('VACUUM')
    return f'已清理 {n} 个失效缩略图，数据库缩小 {max(0,before-db.stat().st_size)/2**20:.1f} MiB。'

def relink(cfg,new):
    old=Path(cfg['source']);source=L.folder(new)
    if old==source or old.parts[1:]!=source.parts[1:] or L.serial(source)!=cfg['source_id']:
        raise ValueError('只允许同一磁盘、同一路径更换盘符。跨电脑请用标记迁移。')
    ref=source/Path(cfg['reference']).relative_to(old) if cfg.get('reference') else ''
    newcfg=L.prepare(source,'',ref);newcfg['cpu']=cfg.get('cpu',False)
    db=database(cfg);target=database(newcfg)
    if not db.is_file() or target.exists():raise ValueError('旧库不存在或目标已有关联图库')
    with L.connect(db) as cx:
        for row in cx.execute('SELECT * FROM photos WHERE active=1'):
            checked_hash(cfg,row,source)
    target.parent.mkdir(parents=True,exist_ok=True)
    copy_db(db,target)
    with L.connect(target) as cx:
        cx.execute("UPDATE photos SET backed=0,check_state='',checked_at=NULL")
        L.state(cx,'destination',None)
    remember(newcfg)
    return '已创建新盘符关联，原图库仍保留。请重新指定备份目录。'

def manage(root,on_choose):
    bg='#191c20';fg='#f1f2f3';accent='#f8ce68';panel='#2a2f36'
    w=tk.Toplevel(root,bg=bg,padx=24,pady=22);w.title('光选 · 图库管理');w.transient(root);w.grab_set()
    w.columnconfigure(0,weight=1);w.rowconfigure(1,weight=1)
    tk.Label(w,text='最近图库',anchor='w',font=('Microsoft YaHei UI',16,'bold'),fg=accent,bg=bg).grid(row=0,column=0,sticky='ew',pady=(0,12))
    box=tk.Listbox(w,width=66,height=7,relief='flat',bd=0,bg=panel,fg=fg,selectbackground='#58452e',selectforeground=accent,exportselection=False,activestyle='none')
    box.grid(row=1,column=0,sticky='nsew');scroll=ttk.Scrollbar(w,command=box.yview);scroll.grid(row=1,column=1,sticky='ns');box.config(yscrollcommand=scroll.set)
    status=tk.StringVar();tk.Label(w,textvariable=status,wraplength=555,justify='left',anchor='w',bg=bg,fg='#bbc2c9').grid(row=2,column=0,sticky='ew',pady=12)
    actions=tk.Frame(w,bg=bg);actions.grid(row=3,column=0,sticky='ew',columnspan=2)
    rows=[];busy=False
    def selected():return rows[box.curselection()[0]]
    def detail(*_):
        if busy or not box.curselection():return
        c=selected();db=database(c);sz=db.stat().st_size/2**20 if db.exists() else 0
        status.set(f"{c['source']}\n索引 {sz:.1f} MiB    /    {len(snapshots(c))} 份快照    /    选中后点「使用图库」回填目录")
    def refresh():
        rows[:]=records();box.delete(0,'end')
        for c in rows:box.insert('end',f"   {c['name']}     ·     {c['source']}")
        if rows:box.selection_set(0);detail()
        else:status.set('还没有使用记录。关闭此窗口，选择照片目录，打开图库并完成首次扫描。')
    def close():
        if not busy:w.destroy()
    w.protocol('WM_DELETE_WINDOW',close)
    def run(fn,after=None):
        nonlocal busy
        busy=True;status.set('正在处理，请不要拔出硬盘或关闭程序…');q=queue.Queue()
        def work():
            try:q.put((True,fn()))
            except Exception as exc:q.put((False,str(exc)))
        def poll():
            nonlocal busy
            if q.empty():w.after(100,poll);return
            ok,res=q.get();busy=False;refresh()
            if not ok:messagebox.showerror('操作未完成',res,parent=w)
            elif after:after(res)
            else:messagebox.showinfo('图库管理',str(res),parent=w)
        threading.Thread(target=work).start();poll()
    def confirm(text):return messagebox.askokcancel('确认操作',text,parent=w)
    def action(i):
        if busy or not box.curselection():return
        c=selected()
        if i==0:on_choose(c);close()
        elif i==1:
            name=simpledialog.askstring('显示名称','仅修改图库名称，不移动原片',initialvalue=c['name'],parent=w)
            if name and name.strip():c['name']=name.strip()[:60];save(rows);refresh()
        elif i==2:
            new=filedialog.askdirectory(parent=w,title='选择同一硬盘上盘符改变后的原目录')
            if new and confirm('将核对所有原片并复制索引，旧库保留。继续吗？'):run(lambda:relink(c,new))
        elif i==3:
            file=filedialog.asksaveasfilename(parent=w,title='导出标记与偏好 · 请使用新文件名',defaultextension='.gxmarks',filetypes=[('光选清单','*.gxmarks')])
            if file:run(lambda:export_marks(c,Path(file)))
        elif i==4:
            file=filedialog.askopenfilename(parent=w,title='导入前请先扫描新图库',filetypes=[('光选清单','*.gxmarks')])
            def preview(result):
                plan,counts=result;msg='  ·  '.join(f'{k} {v}' for k,v in counts.items())
                if not plan:messagebox.showinfo('没有匹配的未标记照片',msg,parent=w)
                elif confirm(f'可导入 {len(plan)} 条，跳过：{msg}。\n仅补录未标记项，不导入备份状态。导入前将保存快照。'):run(lambda:apply_import(c,plan))
            if file:run(lambda:preview_import(c,Path(file)),preview)
        elif i==5 and confirm('保留 P/X，停止使用之前的逐张标记学习，风格参考不变。将先保存快照。'):run(lambda:reset(c))
        elif i==6:run(lambda:snapshot(c))
        elif i==7:
            files=snapshots(c)
            if not files:messagebox.showinfo('恢复快照','没有可用快照',parent=w);return
            file=filedialog.askopenfilename(parent=w,title='恢复本图库快照',initialdir=str(database(c).parent),filetypes=[('光选快照','snapshot-*.sqlite')])
            if file and confirm('恢复将替换当前标记和偏好。替换前会保留当前快照，不修改原片。'):run(lambda:restore(c,Path(file)))
        elif i==8 and confirm('仅清理失效缩略图，不动原片及当前有效照片。压缩时需额外磁盘空间。'):run(lambda:clean(c))
    for i,text in enumerate(['使用图库','重命名','重新关联盘符','导出标记与偏好','导入标记与偏好','重置偏好','创建快照','恢复快照','清理缓存']):
        actions.columnconfigure(i%3,weight=1)
        tk.Button(actions,text=text,command=lambda n=i:action(n),bg=panel if i else accent,fg=fg if i else bg,relief='flat',bd=0,pady=9,cursor='hand2').grid(row=i//3,column=i%3,sticky='ew',padx=3,pady=3)
    box.bind('<<ListboxSelect>>',detail);box.bind('<Double-1>',lambda e:action(0));refresh()
