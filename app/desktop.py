"""光选 Windows 便携版：目录选择、后台扫描和本地服务的生命周期。"""
import sys,os,time,json,threading,traceback,webbrowser,msvcrt,ctypes,subprocess,uuid,queue
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parent))
import library as L
import collections_gx as libraries
import tkinter as tk
from tkinter import filedialog,messagebox,ttk
import updater
from version import VERSION

class Scanner:
    def __init__(self,cpu=False):
        self.cpu=cpu
        self.gate=threading.Lock()
        self.thread=None
        self.closing=False
        self.reviewing=False
        self.stop=threading.Event()
    def busy(self):
        return self.thread is not None and self.thread.is_alive()
    def start(self,retry=False):
        with self.gate:
            if self.closing or self.busy(): raise ValueError('扫描正在运行或光选正在退出')
            if self.reviewing: raise ValueError('原片复查中，请完成后再扫描')
            L.volume(L.ROOT)
            self.stop.clear()
            self.thread=threading.Thread(target=self.run,args=(retry,),name='scan')
            self.thread.start()
        return {'ok':True}
    def run(self,retry):
        import indexer,feedback
        indexer.START=time.monotonic()
        try:
            indexer.run(SimpleNamespace(sample=0,cpu=self.cpu,retry=retry,workers=3,extract_only=False,stop=self.stop))
        except InterruptedError:
            indexer.progress('扫描已停止，已完成的批次保留',running=False)
        except ImportError as e:
            traceback.print_exc()
            indexer.progress('组件加载失败，请检查完整解压及 Visual C++ x64 运行库：'+str(e)[:90],running=False)
        except Exception as e:
            traceback.print_exc()
            indexer.progress('扫描未完成：'+(str(e)[:110] or type(e).__name__),running=False)
        finally:
            feedback.worker.wake.set()
    def close(self):
        with self.gate:
            self.closing=True
            self.stop.set()
        if self.thread:self.thread.join()

class Session:
    def __init__(self,cfg,cpu=False):
        # One library per process; modules bind ROOT and DEST on first import.
        if 'server' in sys.modules: raise RuntimeError('切换目录请退出光选后再打开')
        libraries.before_open(cfg)
        L.configure(cfg)
        libraries.remember(cfg)
        import server as s
        self.http=s.Gallery(('127.0.0.1',0),s.Handler)
        s.PORT=self.http.server_port
        s.HOST=f'127.0.0.1:{s.PORT}'
        self.url=s.URL='http://'+s.HOST
        self.scanner=self.http.scanner=Scanner(cpu)
        self.manage=self.http.manage=threading.Event()
        self.worker=s.worker
        self.worker.start()
        self.thread=threading.Thread(target=self.http.serve_forever,daemon=True)
        self.thread.start()
    def close(self):
        self.http.shutdown()
        self.scanner.close()
        self.http.server_close()
        self.worker.close()
        self.thread.join()

def single_instance():
    L.HOME.mkdir(parents=True,exist_ok=True)
    lock=(L.HOME/'desktop.lock').open('a+b')
    lock.seek(0)
    try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:
        lock.close()
        raise OSError('光选已在运行，请从任务栏打开光选启动器。') from None
    return lock

class NativeWindow:
    def __init__(self,url):
        self.kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        self.kernel.CreateEventW.restype=ctypes.c_void_p
        name='Local\\GuangXuan_Close_'+uuid.uuid4().hex
        self.signal=ctypes.c_void_p(self.kernel.CreateEventW(None,True,False,name))
        if not self.signal: raise ctypes.WinError(ctypes.get_last_error())
        try:
            self.proc=subprocess.Popen([L.BASE/'window.exe',url,str(os.getpid()),name])
        except Exception:
            self.kernel.CloseHandle(self.signal)
            raise
    def close(self):
        self.kernel.SetEvent(self.signal)
        self.kernel.CloseHandle(self.signal)

class Desktop:
    bg='#191c20'; fg='#f6f6f3'; muted='#b0b6bf'; accent='#f8ce68'; panel='#2c3036'
    def __init__(self,root):
        self.root=root
        self.session=None
        self.closing=False
        self.native=None
        self.restart=False
        self.update_events=queue.Queue()
        self.update_busy=False
        self.update_release=None
        self.update_ready=None
        self.pending_update=None
        self.update_text='可手动检查新版本'
        self.update_settings=L.HOME/'update-settings.json'
        self.auto_update=tk.BooleanVar(value=True)
        try:
            data=json.loads(self.update_settings.read_text('utf8'))
            if isinstance(data,dict):self.auto_update.set(data.get('auto_check',True) is not False)
        except (OSError,ValueError,TypeError):pass
        root.title('光选 '+VERSION+'  ·  本地选片    R4 瞬间复核')
        root.configure(bg=self.bg)
        root.resizable(True,False)
        if (L.BASE/'gx.ico').exists(): root.iconbitmap(str(L.BASE/'gx.ico'))
        root.option_add('*Font',('Microsoft YaHei UI',10))
        root.protocol('WM_DELETE_WINDOW',self.quit)
        self.box=tk.Frame(root,bg=self.bg,padx=30,pady=24)
        self.box.pack(fill='both',expand=True)
        self.box.columnconfigure(0,weight=1)
        self.settings=L.HOME/'settings.json'
        self.cfg={}
        if self.settings.exists():
            self.cfg=json.loads(self.settings.read_text('utf8'))
        self.title('光选    /    选片工作台')
        self.button('图库管理',self.manage,0,1)
        self.label('照片只在本机处理。扫描不会改动原片，备份需要另外确认。',1)
        self.vars={}
        for row,key,label in [(2,'source','原片图库  ·  必选'),(4,'target','备份目录  ·  可稍后设置，建议使用另一块硬盘'),(6,'reference','风格参考  ·  可选，选图库中的子文件夹，该相册不进入推荐')]:
            self.label(label,row,pad=(15,5),color=self.fg)
            v=self.vars[key]=tk.StringVar(value=self.cfg.get(key,''))
            field=tk.Entry(self.box,textvariable=v,width=50,bg=self.panel,fg=self.fg,relief='flat',insertbackground=self.accent,highlightthickness=1,highlightbackground='#40454c',highlightcolor=self.accent)
            field.grid(row=row+1,column=0,sticky='ew',ipady=7,padx=(0,10))
            self.button('选择…',lambda k=key:self.choose(k),row+1,1)
        self.cpu=tk.BooleanVar(value=self.cfg.get('cpu',False))
        tk.Checkbutton(self.box,text='只用 CPU（显卡不兼容时选择）',variable=self.cpu,bg=self.bg,fg=self.muted,activebackground=self.bg,activeforeground=self.fg,selectcolor=self.panel,bd=0,highlightthickness=0).grid(row=8,column=0,columnspan=2,sticky='w',pady=(16,10))
        self.button('打开图库并扫描   →',self.launch,9,0,True,2)
        self.label('从「图库管理」找回最近图库、迁移标记，或管理快照和缓存。',10,pad=(12,0))
        self.update_panel(11)
        root.update_idletasks()
        root.minsize(root.winfo_reqwidth(),1)
        root.after(150,self.poll_updates)
        if self.auto_update.get():root.after(800,self.check_update)
    def update_panel(self,row):
        panel=tk.Frame(self.box,bg=self.bg)
        panel.grid(row=row,column=0,columnspan=2,sticky='ew',pady=(16,0))
        panel.columnconfigure(0,weight=1)
        self.update_label=tk.Label(panel,text=self.update_text,bg=self.bg,fg=self.muted,anchor='w',justify='left',wraplength=450)
        self.update_label.grid(row=0,column=0,sticky='ew',padx=(0,10))
        self.update_button=tk.Button(panel,command=self.update_action,relief='flat',bg=self.panel,fg=self.fg,padx=12,pady=6)
        self.update_button.grid(row=0,column=1,sticky='e')
        tk.Checkbutton(panel,text='启动时自动检查更新（仅检查，不自动下载）',variable=self.auto_update,command=self.save_update_settings,bg=self.bg,fg=self.muted,activebackground=self.bg,activeforeground=self.fg,selectcolor=self.panel,bd=0,highlightthickness=0).grid(row=1,column=0,columnspan=2,sticky='w',pady=(6,0))
        self.render_update()
    def render_update(self):
        self.update_label.configure(text='当前 '+VERSION+'  ·  '+self.update_text)
        text='更新处理中…' if self.update_busy else ('安装并重启' if self.update_ready else ('下载安装 '+self.update_release['latest'] if self.update_release else '检查更新'))
        self.update_button.configure(text=text,state='disabled' if self.update_busy or self.closing else 'normal')
    def save_update_settings(self):
        try:
            self.update_settings.parent.mkdir(parents=True,exist_ok=True)
            temp=self.update_settings.with_suffix('.tmp')
            temp.write_text(json.dumps({'auto_check':self.auto_update.get()},ensure_ascii=False),'utf8')
            temp.replace(self.update_settings)
        except OSError:
            self.update_text='自动检查偏好未保存；可重试'
            self.render_update()
    def check_update(self):
        if self.closing or self.update_busy:return
        self.update_busy=True
        self.update_text='正在检查 GitHub 新版本…'
        self.render_update()
        def work():
            try:self.update_events.put(('checked',updater.check(current_version=VERSION)))
            except Exception as exc:self.update_events.put(('error','检查失败，可点击重试：'+str(exc)[:120]))
        threading.Thread(target=work,name='update-check',daemon=True).start()
    def update_action(self):
        if self.closing or self.update_busy:return
        if self.update_ready:
            self.install_update()
            return
        if not self.update_release:
            self.check_update()
            return
        release=self.update_release
        if not messagebox.askokcancel('下载并更新光选','将从 GitHub 下载光选 '+release['latest']+'，校验后并排安装，不覆盖当前版本，也不改动照片、标记和图库数据。\n\n准备完成后，经你确认将安全关闭当前图库，再启动新版本。是否开始下载？',parent=self.root):return
        self.update_busy=True
        self.update_text='正在下载并校验更新，请稍候…'
        self.render_update()
        def work():
            last=[0.0]
            def progress(done,total):
                now=time.monotonic()
                if now-last[0]>=0.2:
                    last[0]=now
                    self.update_events.put(('progress',(done,total)))
            try:self.update_events.put(('prepared',updater.prepare(release,L.BASE.parent,progress=progress)))
            except Exception as exc:self.update_events.put(('error','更新准备失败，可重试：'+str(exc)[:120]))
        threading.Thread(target=work,name='update-prepare',daemon=True).start()
    def poll_updates(self):
        if self.closing:return
        while True:
            try:kind,value=self.update_events.get_nowait()
            except queue.Empty:break
            if kind=='progress':
                done,total=value
                self.update_text='正在下载更新：'+(f'{done/total:.0%}' if total else f'{done//1024} KB')
            elif kind=='checked':
                self.update_busy=False
                self.update_release=value if value.get('available') else None
                self.update_text=('发现新版本 '+value['latest']+'，可下载安装' if self.update_release else ('尚无正式版本发布；可稍后重试' if value.get('status')=='no_release' else '已是最新版本；可再次检查'))
            elif kind=='prepared':
                self.update_busy=False
                self.update_ready=Path(value)
                self.update_text='新版已准备好，点击「安装并重启」；也可稍后更新'
            elif kind=='error':
                self.update_busy=False
                self.update_text=value
            self.render_update()
        self.root.after(150,self.poll_updates)
    def install_update(self):
        if self.closing or self.update_busy or not self.update_ready:return
        if not messagebox.askokcancel('安全退出并启动新版本','新版已从 GitHub 下载并校验。现在将关闭当前图库，等待扫描、复制和核验安全结束，保留照片及全部图库数据，再从并排目录启动新版本。\n\n选择取消可继续使用当前版本，不会退出。',parent=self.root):return
        self.pending_update=self.update_ready
        self.quit(confirmed=True)
    def title(self,text):
        t=self.label(text,0,pad=(0,6),color=self.accent)
        t.grid_configure(columnspan=1)
        t.configure(font=('Microsoft YaHei UI',18,'bold'))
    def label(self,text,row,pad=(2,2),color=None):
        t=tk.Label(self.box,text=text,bg=self.bg,fg=color or self.muted,anchor='w',justify='left')
        t.grid(row=row,column=0,columnspan=2,pady=pad,sticky='ew')
        return t
    def button(self,text,cmd,row,col,primary=False,span=1):
        b=tk.Button(self.box,text=text,command=cmd,relief='flat',bd=0,bg=self.accent if primary else self.panel,fg=self.bg if primary else self.fg,activebackground='#ffe0a0',activeforeground=self.bg,cursor='hand2',padx=16,pady=9 if primary else 7)
        b.grid(row=row,column=col,columnspan=span,sticky='ew')
        return b
    def choose(self,key):
        name=self.vars[key].get() or (self.vars['source'].get() if key=='reference' else '')
        chosen=filedialog.askdirectory(parent=self.root,mustexist=True,initialdir=name or None,title={'source':'选择原片图库','target':'选择备份目录','reference':'选择风格参考相册'}[key])
        if chosen:self.vars[key].set(str(Path(chosen)))
    def manage(self):
        def use(cfg):
            self.cfg=cfg
            for k,v in self.vars.items():v.set(cfg.get(k,''))
            self.cpu.set(cfg.get('cpu',False))
        libraries.manage(self.root,use)
    def launch(self):
        try:
            values={k:v.get().strip().strip('"') for k,v in self.vars.items()}
            cfg=L.prepare(**values,previous=self.cfg)
            cfg['cpu']=self.cpu.get()
            if cfg['target'] and cfg['target_id']==cfg['source_id']:
                if not messagebox.askokcancel('同一磁盘','原片与备份位于同一卷。磁盘损坏时可能一起丢失，仍要继续吗？',parent=self.root):return
            if cfg['target'] and self.cfg.get('source')==cfg['source'] and self.cfg.get('target') and cfg['target']!=self.cfg['target']:
                if not messagebox.askokcancel('更换备份目录','将按新目标重新确认备份状态。手动标记和旧副本均保留。',parent=self.root):return
            temp=self.settings.with_suffix('.tmp')
            temp.write_text(json.dumps(cfg,ensure_ascii=False,indent=2),'utf8')
            temp.replace(self.settings)
            self.session=Session(cfg,cfg['cpu'])
        except Exception as exc:
            traceback.print_exc()
            messagebox.showerror('请检查目录或运行环境',str(exc)+'\n\n请确认目录存在、可访问，且不是快捷方式、云盘占位符或链接。',parent=self.root)
            if 'server' in sys.modules:self.root.destroy()
            return
        for item in self.box.winfo_children():item.destroy()
        self.title('光选    /    图库已打开')
        width=self.root.winfo_width()-75
        self.label('原片：'+str(L.ROOT)+'\n备份：'+str(L.DEST or '未设置'),1).configure(wraplength=width)
        self.status=self.label('正在启动扫描…',2,(20,8),self.fg)
        self.status.configure(wraplength=width)
        self.bar=ttk.Progressbar(self.box,maximum=100)
        self.bar.grid(row=3,column=0,columnspan=2,sticky='ew',pady=(0,16))
        self.button('打开选片窗口',self.browse,4,0,True,2)
        self.label('仅本机可用  ·  '+self.session.url,5,(8,15))
        self.action=self.button('停止扫描',self.toggle,6,0)
        self.button('退出光选',self.quit,6,1)
        self.button('返回图库管理',lambda:self.quit(manage=True),7,0).grid_configure(pady=(10,0))
        self.button('浏览器打开',self.browser,7,1).grid_configure(pady=(10,0))
        self.update_panel(8)
        self.root.geometry('')
        try:self.session.scanner.start()
        except OSError as e:messagebox.showerror('扫描失败',str(e))
        self.refresh()
        self.browse()
    def browse(self):
        if self.native:return
        try:
            self.native=NativeWindow(self.session.url)
            # Keep a taskbar entry so update controls remain accessible with the gallery open.
            self.root.iconify()
        except OSError:
            traceback.print_exc()
            self.browser()
    def browser(self):
        if not webbrowser.open(self.session.url):messagebox.showinfo('请手动打开',self.session.url)
    def toggle(self):
        scan=self.session.scanner
        if scan.busy():scan.stop.set()
        else:
            try:scan.start(retry=True)
            except Exception as e:messagebox.showerror('扫描失败',str(e))
    def refresh(self):
        if self.closing:return
        if self.session.manage.is_set():
            self.quit(manage=True,confirmed=True)
            return
        if self.native and (code:=self.native.proc.poll()) is not None:
            self.native.close();self.native=None
            self.root.deiconify()
            if code:
                self.status.configure(text='独立窗口不可用，正在切换到浏览器。')
                self.browser()
        scan=self.session.scanner
        busy=scan.busy()
        self.action.configure(text=('正在停止…' if scan.stop.is_set() else '停止扫描') if busy else '重新扫描并重试失败项',state='disabled' if busy and scan.stop.is_set() else 'normal')
        try:
            with L.connect() as cx:p=L.get_state(cx,'progress',{})
            n,total=p.get('done',0),p.get('total',0)
            self.bar['value']=n/total*100 if total else 0
            self.status.configure(text=p.get('stage','准备扫描')+(f'   {n} / {total}' if total else ''))
        except Exception:traceback.print_exc()
        self.root.after(650,self.refresh)
    def quit(self,manage=False,confirmed=False):
        if self.root.grab_current() is not None:return
        if self.closing:return
        if self.update_busy:
            messagebox.showinfo('更新处理中','请等待本次更新检查或下载准备完成后再退出。不会自动关闭图库。',parent=self.root)
            return
        if not self.session:
            self.closing=True
            self.root.destroy()
            return
        if not confirmed and not messagebox.askokcancel('返回图库管理' if manage else '退出光选','请先确认标记已保存。将停止扫描，等待进行中的复制和核验完成后关闭当前图库。',parent=self.root):return
        self.restart=manage
        self.closing=True
        if self.native:self.native.close();self.native=None
        self.root.deiconify()
        for b in self.box.winfo_children():
            if isinstance(b,tk.Button):b.configure(state='disabled')
        self.status.configure(text='正在安全退出，请不要拔出硬盘…')
        errors=[]
        def close():
            try:self.session.close()
            except Exception as exc:errors.append(exc)
        thread=threading.Thread(target=close)
        thread.start()
        def check():
            if thread.is_alive():self.root.after(200,check)
            elif errors:
                self.pending_update=None
                self.restart=False
                self.status.configure(text='安全退出失败，请保留当前窗口并重试退出。')
                self.closing=False
                for b in self.box.winfo_children():
                    if isinstance(b,tk.Button):b.configure(state='normal')
                self.render_update()
                self.root.after(150,self.poll_updates)
                messagebox.showerror('安全退出未完成',str(errors[0]),parent=self.root)
            else:self.root.destroy()
        check()

def main():
    ct=ctypes.windll.user32
    ct.SetProcessDPIAware()
    try:
        with single_instance():
            log=L.HOME/'desktop.log'
            if log.exists() and log.stat().st_size>2**20:log.replace(log.with_suffix('.old'))
            with log.open('a',encoding='utf8',buffering=1) as output:
                sys.stdout=sys.stderr=output
                root=tk.Tk()
                desktop=Desktop(root)
                if '--libraries' in sys.argv:root.after(100,desktop.manage)
                try:root.mainloop()
                finally:
                    if desktop.session and not desktop.closing:desktop.session.close()
        # Start a fresh interpreter: modules bind the original library when imported.
        if desktop.pending_update:
            exe=desktop.pending_update.resolve()
            pointer=L.HOME/'current-install.json'
            previous=pointer.read_bytes() if pointer.exists() else None
            temp=pointer.with_suffix('.tmp')
            temp.write_text(json.dumps({'exe':str(exe),'version':desktop.update_release['latest']},ensure_ascii=False,indent=2),'utf8')
            temp.replace(pointer)
            try:subprocess.Popen([str(exe)],cwd=str(exe.parent))
            except Exception:
                if previous is None:pointer.unlink(missing_ok=True)
                else:
                    temp.write_bytes(previous)
                    temp.replace(pointer)
                subprocess.Popen([sys.executable,'-I','-B','-X','utf8',str(L.BASE/'desktop.py')])
                raise
        elif desktop.restart:
            subprocess.Popen([sys.executable,'-I','-B','-X','utf8',str(L.BASE/'desktop.py'),'--libraries'])
    except Exception as exc:ct.MessageBoxW(None,str(exc),'光选 · 启动提示',0x30)

if __name__=='__main__':main()
