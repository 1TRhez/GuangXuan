"""光选 · 本机图库。必须在加载服务和索引模块之前绑定目录。"""
import ctypes as ct
import hashlib
import json
import os
import sqlite3
import stat
import sys
from contextlib import contextmanager
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / 'deps'))
for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[key] = '1'
ROOT = REF = DEST = DATA = DB = None
VOLUMES = {}
HOME = Path(os.environ['LOCALAPPDATA']) / 'GuangXuan' / 'Portable'
MODEL = BASE / 'models'
LEGACY_RAW = {'.nef', '.dng', '.nrw'}
RAW = LEGACY_RAW | {'.cr2', '.cr3', '.arw', '.raf', '.rw2', '.orf'}
JPG = {'.jpg', '.jpeg'}
HEIF = {'.heic', '.heif', '.hif'}
EXT = RAW | JPG | HEIF | {'.png', '.webp', '.tif', '.tiff'}
SIDE = {'.xmp', '.dop', '.aae'}
BAD = 0x400 | 0x1000 | 0x40000 | 0x400000

def serial(root):
    if not root or len(root.drive)!=2 or ct.windll.kernel32.GetDriveTypeW(root.anchor) not in (2,3):
        raise OSError('请选择本机或移动硬盘上的普通文件夹')
    vol = ct.c_uint()
    if not ct.windll.kernel32.GetVolumeInformationW(root.anchor, None, 0, ct.byref(vol), None, None, None, 0):
        raise OSError(f'{root.drive} 无法读取磁盘标识')
    check(root, root, True)
    return vol.value

def volume(root):
    if not root:
        raise OSError('请在启动器中选择备份目录')
    if root not in VOLUMES or serial(root)!=VOLUMES[root]:
        raise OSError(f'{root.drive} 磁盘标识不符或未接入，操作已停止')

def folder(name):
    p=Path(name)
    if not p.is_absolute() or not p.name or len(p.drive)!=2 or '..' in p.parts:
        raise ValueError('请选择已有的本地文件夹，不要选择整个磁盘')
    check(p,p,True)
    return p.resolve(strict=True)

def prepare(source, target='', reference='', previous=None):
    src=folder(source)
    dst=folder(target) if target else None
    ref=folder(reference) if reference else None
    def overlap(a,b):
        return a.is_relative_to(b) or b.is_relative_to(a)
    if dst and overlap(src,dst):
        raise ValueError('图库与备份目录不能相同或互相包含')
    for p in (src,dst):
        if p and (overlap(p,HOME) or overlap(p,BASE.parent)):
            raise ValueError('请将软件和数据目录与图库、备份目录分开')
    if ref and (ref==src or not ref.is_relative_to(src)):
        raise ValueError('参考相册必须是原片图库里的一个子文件夹')
    cfg={'source':str(src),'target':str(dst or ''),'reference':str(ref or '')}
    for key,p in [('source',src),('target',dst)]:
        if not p: continue
        ident=serial(p)
        if previous and previous.get(key) and Path(previous[key])==p and previous.get(key+'_id')!=ident:
            raise ValueError(f'{p.drive} 与上次的磁盘标识不同，请接回原磁盘或另选文件夹')
        cfg[key+'_id']=ident
    return cfg

def configure(cfg):
    global ROOT,DEST,REF,DATA,DB,VOLUMES
    ROOT=Path(cfg['source'])
    DEST=Path(cfg['target']) if cfg['target'] else None
    REF=Path(cfg['reference']).relative_to(ROOT) if cfg['reference'] else None
    VOLUMES={ROOT:cfg['source_id']}
    if DEST: VOLUMES[DEST]=cfg['target_id']
    DATA=HOME/'libraries'/uid([str(ROOT).casefold(),cfg['source_id']])
    DB=DATA/'gallery.db'
    DATA.mkdir(parents=True,exist_ok=True)
    init()
    with connect() as cx:
        cx.execute('BEGIN IMMEDIATE')
        if DEST:
            destination=[str(DEST).casefold(),cfg['target_id']]
            if get_state(cx,'destination')!=destination:
                cx.execute("UPDATE photos SET backed=0,check_state='',checked_at=NULL")
                state(cx,'destination',destination)
        name=str(REF or '')
        if get_state(cx,'reference')!=name:
            flags=[(int(bool(REF and Path(r['path']).is_relative_to(REF))),r['id']) for r in cx.execute('SELECT id,path FROM photos')]
            cx.executemany('UPDATE photos SET ref=? WHERE id=?',flags)
            state(cx,'reference',name)
            state(cx,'scan_rev',get_state(cx,'scan_rev',0)+1)
        if get_state(cx,'progress',{}).get('running'):
            state(cx,'progress',dict(stage='上次扫描未完成，可继续扫描',running=False,done=0,total=0))

def check(path, base, directory=False):
    if not path.is_absolute() or '..' in path.parts or not path.is_relative_to(base) or path.resolve(strict=True) != path:
        raise OSError('路径超出图库')
    st = path.lstat()
    if st.st_file_attributes & BAD or any(p.lstat().st_file_attributes & BAD for p in path.parents):
        raise OSError('不处理链接或脱机文件')
    if not (stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)):
        raise OSError('文件类型异常')
    return st

def uid(bundle):
    return hashlib.blake2b(json.dumps(bundle, ensure_ascii=False).encode(), digest_size=12).hexdigest()

def source_id(st):
    """NTFS file identity in addition to the path, size and mtime in pack[0]."""
    return f'{st.st_dev}:{st.st_ino}:{st.st_birthtime_ns}'

def _group(photo, members):
    """Group only in one directory. Lookup is shared by scan and live verification.

    members maps a lower-case filename to [relative path, bytes, mtime_ns].
    Preserve the original pack order/ID when no extra sidecars are discovered.
    """
    stem = photo.stem.lower()
    ext = photo.suffix.lower()
    main = members.get(photo.name.lower())
    if main is None:
        return []
    def companions(types):
        return [members[stem+s] for s in types if stem+s in members]
    extras = companions(SIDE)
    paired = []
    if ext in RAW | JPG:
        raws, jpgs = companions(RAW), companions(JPG)
        # Never hide a file behind two different possible primary photos.
        # HEIF/HIF and unrelated rendered versions are always separate photos.
        if len(raws) == len(jpgs) == 1:
            # Preserve the pre-upgrade primary path. For newly supported cameras
            # that is the JPEG; indexer.inherited can then retain existing P/X
            # decisions while invalidating any JPEG-only backup.
            raw_first = Path(raws[0][0]).suffix.lower() in LEGACY_RAW
            if (ext in RAW) != raw_first:
                return []
            paired = jpgs if raw_first else raws
    pack = [main, *sorted(extras + paired, key=lambda e: e[0])]
    for entry in (main, *sorted(paired, key=lambda e: e[0])):
        name = Path(entry[0]).name.lower()
        pack.extend(members[name+s] for s in sorted(SIDE) if name+s in members)
    return pack

def current_group(photo, root):
    """Probe just possible companions, including JPEG sidecars. No directory walks.

    NTFS lookups are case insensitive. Resolve existing entries to their actual
    casing before grouping so the order remains the same as during a scan.
    Only FileNotFoundError denotes an absent companion; unreadable files abort.
    """
    check(photo, root)
    stem = photo.stem
    ext = photo.suffix.lower()
    if ext not in EXT:
        raise ValueError('索引中的主片格式不受支持')
    names = {photo.name}
    if ext in RAW | JPG:
        names.update(stem+s for s in RAW | JPG if s != ext)
    members = {}
    def probe(name):
        p = photo.with_name(name)
        try:
            st = p.lstat()
        except FileNotFoundError:
            return False
        if st.st_file_attributes & BAD or not stat.S_ISREG(st.st_mode):
            raise ValueError('关联文件是链接、目录或脱机文件，未处理')
        actual = p.resolve(strict=True)
        if actual != p or not actual.is_relative_to(root):
            raise ValueError('关联文件路径不符')
        members[name.lower()] = [actual.relative_to(root).as_posix(), st.st_size, st.st_mtime_ns]
        return True
    for name in names:
        if probe(name):
            for suffix in SIDE:
                probe(name+suffix)
    for suffix in SIDE:
        probe(stem+suffix)
    return _group(photo, members)

def list_files(identities=None, on_count=None, folders=None):
    volume(ROOT)
    out = []
    inspected = 0
    def fail(err):
        raise err
    for folder, dirs, names in os.walk(ROOT, onerror=fail):
        d = Path(folder)
        dirs[:] = sorted(s for s in dirs if not (d/s).lstat().st_file_attributes & BAD)
        start = len(out)
        files, mains = {}, []
        for name in sorted(names):
            p = d / name
            if p.suffix.lower() not in EXT | SIDE:
                continue
            st = p.lstat()
            if st.st_file_attributes & BAD or not stat.S_ISREG(st.st_mode):
                continue
            inspected += 1
            if on_count:
                on_count(inspected)
            if p.name.lower() in files:
                raise ValueError('同一文件夹中有仅大小写不同的重名文件，请先区分文件名')
            files[p.name.lower()] = [p.relative_to(ROOT).as_posix(), st.st_size, st.st_mtime_ns]
            if p.suffix.lower() in EXT:
                mains.append((p,st))
        for p,st in mains:
            pack = _group(p,files)
            if not pack:
                continue
            rel = p.relative_to(ROOT)
            level = 0 if REF and rel.is_relative_to(REF) else 2 if p.suffix.lower() in RAW else 3
            key = uid(pack)
            if identities is not None:
                identities[key] = source_id(st)
            out.append((level,key,pack))
        if folders is not None:
            folders[d.relative_to(ROOT).as_posix() if d != ROOT else ''] = len(out) - start
    volume(ROOT)
    return sorted(out, key=lambda x: (x[0], x[2][0][0].casefold()))

@contextmanager
def connect(db=None):
    cx = sqlite3.connect(db or DB, timeout=60)
    cx.row_factory = sqlite3.Row
    try:
        with cx:
            yield cx
    finally:
        cx.close()

# A narrow, contiguous contact sheet. Reading in path order through bypath
# otherwise seeks back to the large vector / thumbnail database for every row.
SHEET_COLUMNS = ('path,id,bytes,meta,score,sharp,exposure,style,error,reason,grp,rk,kind,'
                 'mark,backed,ref,origin,tech,taste,gem,taste_pick,gem_pick,pref,check_state,checked_at,moment')
SHEET_QUERY = f'SELECT {SHEET_COLUMNS} FROM photos INDEXED BY grid_v1 WHERE active=1 ORDER BY path'
USABLE = "ref=0 AND error='' AND length(vec)>0"

def init():
    DATA.mkdir(exist_ok=True)
    with connect() as cx:
        cx.execute('PRAGMA temp_store=MEMORY')
        cx.execute('PRAGMA cache_size=-81920')
        cx.executescript('''
        PRAGMA journal_mode=WAL;
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS photos(
          id TEXT PRIMARY KEY, path TEXT NOT NULL, pack TEXT NOT NULL, bytes INTEGER NOT NULL,
          ref INTEGER NOT NULL, meta TEXT NOT NULL, metrics TEXT NOT NULL, error TEXT NOT NULL,
          vec BLOB, active INTEGER DEFAULT 1, score INTEGER DEFAULT 0, sharp INTEGER DEFAULT 0,
          exposure INTEGER DEFAULT 0, style INTEGER, reason TEXT DEFAULT '等待评分',
          grp TEXT, rk INTEGER DEFAULT 1, kind TEXT DEFAULT 'review', mark INTEGER DEFAULT 0,
          backed INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS thumbs(id TEXT PRIMARY KEY, jpg BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS review_crops(id TEXT PRIMARY KEY, jpg BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS bypath ON photos(path);
        CREATE TABLE IF NOT EXISTS photo_history(
          id TEXT NOT NULL, path TEXT NOT NULL, pack TEXT NOT NULL, source_id TEXT,
          mark INTEGER, origin TEXT, mark_rev INTEGER, backed INTEGER,
          check_state TEXT, checked_at INTEGER, retired_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS backup_manifest(
          id TEXT NOT NULL, recorded_at INTEGER NOT NULL, hashes TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS by_backup_id ON backup_manifest(id);
        ''')
        # Do not rebuild the 500 MiB database or lose legacy feedback on upgrade.
        old = {r['name'] for r in cx.execute('PRAGMA table_info(photos)')}
        columns = {
            'origin': "TEXT NOT NULL DEFAULT 'legacy'",
            'mark_rev': 'INTEGER NOT NULL DEFAULT 0',
            'tech': 'INTEGER DEFAULT 0', 'taste': 'INTEGER DEFAULT 0',
            'gem': 'INTEGER DEFAULT 0', 'taste_pick': 'INTEGER DEFAULT 0',
            'gem_pick': 'INTEGER DEFAULT 0', 'pref': 'INTEGER',
            'source_id': 'TEXT', 'check_state': "TEXT NOT NULL DEFAULT ''",
            'checked_at': 'INTEGER', 'moment': 'TEXT',
        }
        for name,spec in columns.items():
            if name not in old:
                cx.execute(f'ALTER TABLE photos ADD COLUMN {name} {spec}')
        cx.execute('CREATE INDEX IF NOT EXISTS feedback_idx ON photos(origin,mark) WHERE active=1 AND mark<>0')
        cx.execute("INSERT OR IGNORE INTO state VALUES('scan_rev','0')")
        # Upgrade the covering index in the same transaction as the column.
        if 'moment' not in old:
            cx.execute('DROP INDEX IF EXISTS grid_v1')
        cx.execute(f'CREATE INDEX IF NOT EXISTS grid_v1 ON photos(active,{SHEET_COLUMNS})')
        cx.execute('CREATE INDEX IF NOT EXISTS burst_members ON photos(grp) WHERE active=1')
        cx.execute(f'''CREATE INDEX IF NOT EXISTS sample_counts_v1 ON photos(origin,mark)
                       WHERE active=1 AND mark<>0 AND {USABLE}''')

def state(cx, key, value):
    cx.execute('INSERT OR REPLACE INTO state VALUES(?,?)', (key,json.dumps(value,ensure_ascii=False)))

def get_state(cx, key, default=None):
    row = cx.execute('SELECT value FROM state WHERE key=?',(key,)).fetchone()
    return json.loads(row[0]) if row else default
