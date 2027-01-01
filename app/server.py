"""A local-only gallery. No external services, no arbitrary file paths or SQL in requests."""
from library import BASE, DATA, DEST, ROOT, SHEET_QUERY, check, connect, get_state, init, volume
import library, sqlite3, duplicates, recycle
from vault import backup, verify_pack, verify_backups
from feedback import mark, adopt, learning, worker
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit
from functools import lru_cache
from io import BytesIO
import os, sys, re, secrets, time, traceback, json, threading, shutil, webbrowser, socket

PORT=0
HOST=f'127.0.0.1:{PORT}'
URL='http://'+HOST
TOKEN=secrets.token_urlsafe(32)
WEB=BASE/'web'
STATIC={'/':('index.html','text/html; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8')}
PREVIEWS=threading.BoundedSemaphore(2)
for asset in ('duplicates.js','duplicates.css'):
    STATIC['/'+asset]=(asset,('text/javascript' if asset.endswith('.js') else 'text/css')+'; charset=utf-8')
IDS=re.compile('[0-9a-f]{24}')

def progress(cx):
    p=get_state(cx,'progress',dict(stage='请先运行扫描',running=False,done=0,total=0))
    if p['running'] and p.get('at',0)<time.time()-300:
        p['stage']='扫描长时间未更新，请检查光选启动器'
    p['learning']=learning(cx)
    p['folderRev']=get_state(cx,'folder_rev','')
    return p

def read_sheet(cx):
    items=[]
    from contextlib import closing
    with closing(cx.execute(SHEET_QUERY)) as rows:
        nref=0
        for row in rows:
            key=row['id']
            name=row['path']
            meta=json.loads(row['meta'])
            album,_,fname=name.rpartition('/')
            exif=meta.get('exif','')
            if meta.get('width'):
                exif=' · '.join(filter(None,(exif,f"{meta['width']}×{meta['height']}",meta.get('source',''))))
            ok=not row['error']
            nref+=int(row['ref'] and ok)
            items.append(dict(id=key,path=name,album=album or '主目录',name=fname,camera=meta.get('camera') or '未记录',
                 date=meta.get('date',''),exif=exif,insights=meta.get('insights') or {},bytes=row['bytes'],score=row['score'],sharp=row['sharp'],
                 exposure=row['exposure'],style=row['style'],reason=row['error'] or row['reason'],group=row['grp'] or key,
                 origin=row['origin'],tech=row['tech'],taste=row['taste'],gem=row['gem'],pref=row['pref'],
                 tastePick=bool(row['taste_pick']),gemPick=bool(row['gem_pick']),ref=bool(row['ref']),
                 checkState=row['check_state'],checkedAt=row['checked_at'],
                 moment=json.loads(row['moment']) if row['moment'] else None,
                 rank=row['rk'],kind=row['kind'],mark=row['mark'],backed=bool(row['backed']),ok=ok))
    return items,nref

class CatalogCache:
    """Share one read per SQLite version. Never hold a read transaction between requests."""
    def __init__(self):
        self.lock=threading.Lock()
        self.cx=self.version=self.sheet=None

    def snapshot(self, *, include_folders=False):
        with self.lock:
            if self.cx is None:
                self.cx=sqlite3.connect(library.DB.as_uri()+'?mode=ro',uri=True,timeout=8,check_same_thread=False)
                self.cx.row_factory=sqlite3.Row
                self.cx.execute('PRAGMA cache_size=-16384')
            # data_version is only comparable on the same connection. The server,
            # indexer and worker write on separate connections, so all invalidate it.
            with self.cx as cx:
                cx.execute('BEGIN')
                status=progress(cx)
                version=cx.execute('PRAGMA data_version').fetchone()[0]
                if self.version!=version:
                    self.sheet=read_sheet(cx)
                    self.version=version
                result=(*self.sheet,status)
                return (*result,get_state(cx,'folders',{})) if include_folders else result

    def close(self):
        with self.lock:
            if self.cx is not None:
                self.cx.close()
            self.cx=self.version=self.sheet=None

def catalog(cache=None):
    if cache is None:
        with connect() as cx:
            cx.execute('BEGIN')
            status=progress(cx)
            items,nref=read_sheet(cx)
            folders=get_state(cx,'folders',{})
    else:
        items,nref,status,folders=cache.snapshot(include_folders=True)
    try:
        volume(DEST)
        free=shutil.disk_usage(DEST).free
    except OSError:
        free=None
    with connect() as cx:
        strictness=get_state(cx,'strictness','normal')
    return dict(items=items,folders=folders,free=free,source=str(ROOT),destination=str(DEST or ''),progress=status,token=TOKEN,refs=nref,learning=status['learning'],strictness=strictness)

@lru_cache(maxsize=6)
def preview(key):
    from photoio import load_photo
    with connect() as cx:
        row=cx.execute('SELECT id,path,pack,error FROM photos WHERE active AND id=?',(key,)).fetchone()
    if not row or row['error']:
        raise ValueError('预览不可用')
    path,size,mtime=verify_pack(row)[0]
    src=ROOT/path
    volume(ROOT)
    st=check(src,ROOT)
    if (size,mtime)!=(st.st_size,st.st_mtime_ns):
        raise ValueError('原片已变更，请重扫')
    with PREVIEWS:
        image,meta=load_photo(src,0)
        out=BytesIO()
        image.save(out,'JPEG',quality=93,subsampling=0)
        return out.getvalue()

class Handler(BaseHTTPRequestHandler):
    server_version='LightSelection/2'
    def log_message(self,*args):
        pass
    def send_data(self,data,ctype='application/json; charset=utf-8',code=200):
        self.send_response(code)
        self.send_header('Content-Type',ctype)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def reply(self,obj,code=200):
        self.send_data(json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode(),code=code)
    def allowed(self):
        return (self.headers.get('Host')==HOST and self.headers.get('Origin',URL)==URL
                and self.headers.get('Sec-Fetch-Site','none') in ('none','same-origin'))
    def do_GET(self):
        try:
            if not self.allowed():
                return self.reply({'error':'仅供本机使用'},403)
            path=urlsplit(self.path).path
            if path in STATIC:
                name,ctype=STATIC[path]
                return self.send_data((WEB/name).read_bytes(),ctype)
            if path=='/api/progress':
                with connect() as cx:
                    cx.execute('BEGIN')
                    status=progress(cx)
                return self.reply(status)
            if path=='/api/catalog':
                return self.reply(catalog(self.server.catalog_cache))
            if path=='/favicon.ico':
                return self.send_data(b'','image/x-icon',204)
            m=re.fullmatch(r'/(thumb|preview|crop)/([a-f0-9]{24})',path)
            if m:
                mode,key=m.groups()
                if mode=='preview':
                    return self.send_data(preview(key),'image/jpeg')
                with connect() as cx:
                    table='review_crops' if mode=='crop' else 'thumbs'
                    row=cx.execute(f'SELECT jpg FROM {table} JOIN photos USING(id) WHERE id=? AND active=1 AND error=?',(key,'')).fetchone()
                if row:
                    return self.send_data(row[0],'image/jpeg')
            self.reply({'error':'内容不存在'},404)
        except (ConnectionError,TimeoutError):
            pass
        except (ValueError,OSError) as e:
            self.reply({'error':str(e)},400)
        except Exception:
            traceback.print_exc()
            self.reply({'error':'读取失败，请检查光选窗口'},500)
    def do_POST(self):
        try:
            if not self.allowed() or not secrets.compare_digest(self.headers.get('X-Token',''),TOKEN):
                return self.reply({'error':'请刷新页面后重试'},403)
            n=int(self.headers.get('Content-Length',0))
            if self.headers.get_content_type()!='application/json' or not 1<=n<=1024**2:
                raise ValueError('请求格式有误')
            body=json.loads(self.rfile.read(n))
            if self.path=='/api/strictness':
                level=body.get('level') if isinstance(body,dict) else None
                if level not in ('loose','normal','strict'):raise ValueError('无效的筛选严格程度')
                with connect() as cx:
                    if get_state(cx,'strictness','normal')!=level:
                        library.state(cx,'strictness',level)
                return self.reply({'ok':True,'level':level})
            if self.path=='/api/duplicates':
                return self.reply(self.server.duplicates.request(body))
            if self.path=='/api/manage' and hasattr(self.server,'manage'):
                if body!={}: raise ValueError('图库管理参数无效')
                self.server.manage.set()
                return self.reply({'ok':True})
            if self.path=='/api/stop' and hasattr(self.server,'scanner'):
                if body!={}: raise ValueError('停止参数无效')
                self.server.scanner.stop.set()
                return self.reply({'ok':True})
            if self.path=='/api/scan' and hasattr(self.server,'scanner'):
                if body!={}: raise ValueError('扫描参数无效')
                return self.reply(self.server.scanner.start())
            if self.path in ('/api/adopt','/api/verify'):
                if body!={}:
                    raise ValueError('请重新确认操作')
                if self.path=='/api/verify':
                    return self.reply(verify_backups())
                result=adopt()
                worker.wake.set()
                return self.reply(result)
            ids=body.get('ids') if isinstance(body,dict) else None
            if not isinstance(ids,list) or not 1<=len(ids)<=25000 or not all(isinstance(x,str) and IDS.fullmatch(x) for x in ids) or len(ids)!=len(set(ids)):
                raise ValueError('选择列表无效')
            if self.path=='/api/native-review' and hasattr(self.server,'scanner'):
                from review_service import request
                return self.reply(request(ids,self.server.scanner,PREVIEWS))
            if self.path in ('/api/recycle-plan','/api/recycle'):
                result=recycle.request(ids, self.path=='/api/recycle', body.get('ticket'), getattr(self.server,'scanner',None))
                if result.get('moved'):
                    preview.cache_clear()
                    worker.wake.set()
                return self.reply(result)
            if self.path=='/api/mark':
                result=mark(ids,body.get('mark'),body.get('source','manual'),body.get('lane'))
                status=result['learning']
                if status['rev']!=status['trained'] or status['error']:
                    worker.wake.set()
                return self.reply(result)
            if self.path=='/api/backup':
                return self.reply(backup(ids))
            self.reply({'error':'操作不存在'},404)
        except (ConnectionError,TimeoutError):
            pass
        except (ValueError,OSError) as e:
            self.reply({'error':str(e)},400)
        except Exception:
            traceback.print_exc()
            self.reply({'error':'操作失败，请检查光选窗口'},500)

class Gallery(ThreadingHTTPServer):
    daemon_threads=False
    allow_reuse_address=False
    request_queue_size=48
    def __init__(self,*args,**kwargs):
        self.catalog_cache=CatalogCache()
        self.duplicates=duplicates.Manager()
        super().__init__(*args,**kwargs)
    def server_close(self):
        super().server_close()
        self.duplicates.close()
        self.catalog_cache.close()
    def server_bind(self):
        self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

    def get_request(self):
        sock,addr=super().get_request()
        sock.settimeout(10)
        return sock,addr

if __name__=='__main__':
    sys.exit('请从光选启动器选择图库后启动。')
