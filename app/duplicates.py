"""Session-local, read-only duplicate reports. No file paths accepted over HTTP."""
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import os
import threading
import time

import library as lib
import vault

KINDS = ('exact', 'near', 'burst')
PAGE = 12


class Cancelled(Exception):
    pass


@dataclass(slots=True)
class Photo:
    key: str
    path: str
    size: int
    extras: list
    ok: bool
    rank: int
    tech: int
    signature: tuple | None = None

    def describe(self):
        return dict(id=self.key, path=self.path, bytes=self.size, extras=self.extras,
                    ok=self.ok, rank=self.rank, tech=self.tech, verified=self.signature is not None)


def side_key(photo, name):
    # Ignore the album and the renamed base, distinguish A.xmp vs A.NEF.xmp.
    return Path(name).name[len(Path(photo.path).stem):].casefold()


@dataclass(slots=True)
class Group:
    members: list
    side: str
    cross: bool

    def summary(self, index):
        return dict(index=index, count=len(self.members), first=self.members[0].describe(),
                    side=self.side, cross=self.cross)


def group(members):
    cross = len({p.path.rpartition('/')[0] for p in members}) > 1
    if not any(p.extras for p in members):
        side = 'none'
    elif all(p.signature is not None for p in members):
        side = 'same' if len({p.signature for p in members}) == 1 else 'different'
    else:
        shapes = {tuple(sorted((side_key(p, name), size) for name, size, *_ in p.extras)) for p in members}
        side = 'different' if len(shapes) > 1 else 'unknown'
    return Group(members, side, cross)


def revision(cx):
    if lib.get_state(cx, 'progress', {}).get('running'):
        raise ValueError('请等待图库扫描完成，再检查重复照片。')
    return lib.get_state(cx, 'scan_rev', 0)


def digest(entry, stop):
    name, size, tick = entry
    rel = Path(name)
    if rel.drive or rel.root or '..' in rel.parts or ':' in name:
        raise ValueError('文件路径异常')
    path = lib.ROOT / rel
    before = vault.fingerprint(path, lib.ROOT)
    if before[:2] != (size, tick):
        raise ValueError('文件已变化')
    sha = hashlib.sha256()
    with path.open('rb') as stream:
        st = os.fstat(stream.fileno())
        if (st.st_size, st.st_mtime_ns, st.st_ino, st.st_dev) != before:
            raise ValueError('文件已替换')
        while chunk := stream.read(1024 * 1024):
            if stop.is_set():
                raise Cancelled
            sha.update(chunk)
    if vault.fingerprint(path, lib.ROOT) != before:
        raise ValueError('文件在读取时变化')
    return sha.hexdigest()


def verify(row, photo, stop):
    items = vault.verify_pack(row)
    identity = vault._live(row, items)
    main = digest(items[0], stop)
    sides = [(item[0], item[1], digest(item, stop)) for item in items[1:]]
    if identity != vault._live(row, items):
        raise ValueError('照片组已变化')
    photo.signature = tuple(sorted((side_key(photo, name), sha) for name, _, sha in sides))
    photo.extras = sides
    return main


def visual(rows, tick):
    """Candidate search by disjoint pHash bands; confirm against a fixed anchor.

    Bound even a flat/monochrome album: at most 6*20 contenders per frame,
    no dense N x N matrix, no similarity chains. Approximate, not exhaustive.
    """
    import numpy as np
    buckets = defaultdict(lambda: deque(maxlen=20))
    anchors, groups = [], defaultdict(list)
    for i, (photo, ph, tint, raw) in enumerate(rows):
        rows[i] = None  # release vector blob as its normalized anchor takes over
        tick(i + 1, len(rows))
        vec = np.frombuffer(raw, dtype='<f4')
        norm = np.linalg.norm(vec)
        if not np.isfinite(norm) or norm < 1e-7:
            continue
        vec = vec / norm
        bands = [(j, (ph >> (j * 10)) & 1023) for j in range(6)]
        candidates = set()
        for band in bands:
            candidates.update(buckets[band])
        best = None
        for index in candidates:
            _, bits, colors, v = anchors[index]
            distance = (ph ^ bits).bit_count()
            if distance > 12 or v.shape != vec.shape or len(tint) != len(colors):
                continue
            cos = float(v @ vec)
            if cos < .93:
                continue
            delta = sum(abs(a-b) for a, b in zip(tint, colors)) / len(tint)
            if delta < 24 and (distance <= 7 or cos >= .965):
                score = (cos - distance * .002 - delta * .001, -index)
                if best is None or score > best:
                    best = score
        if best is None:
            for band in bands:
                buckets[band].append(len(anchors))
            anchors.append((photo, ph, tint, vec))
        else:
            groups[-best[1]].append(photo)
    return [group([anchors[k][0], *members]) for k, members in groups.items()]


class Manager:
    def __init__(self):
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.thread = None
        self.closed = False
        self.generation = 0
        self.report = None
        self.status = self._empty()

    def _empty(self):
        return dict(stage='尚未检查', running=False, done=0, total=0, skipped=0, unavailable=0,
                    finished=False, error='', generation=self.generation, counts=dict.fromkeys(KINDS, 0))

    def close(self):
        with self.lock:
            self.closed = True
            self.stop.set()
            thread = self.thread
        if thread:
            thread.join(timeout=3)

    def request(self, body):
        if not isinstance(body, dict):
            raise ValueError('请求格式有误')
        action = body.get('action')
        if action not in ('start', 'status', 'cancel', 'list', 'members'):
            raise ValueError('未知检查操作')
        allowed = {'action'}
        if action in ('list', 'members'):
            allowed |= {'kind', 'generation', 'page', 'index' if action == 'members' else 'filter'}
        if body.keys() - allowed:
            raise ValueError('多余的检查参数')
        with self.lock:
            if self.closed:
                raise ValueError('服务已退出')
            if action == 'start':
                if self.status['running']:
                    raise ValueError('重复照片检查正在进行')
                self.generation += 1
                self.report = None
                self.status = self._empty()
                self.status.update(stage='读取图库', running=True)
                self.stop.clear()
                self.thread = threading.Thread(target=self._run, name='duplicates', daemon=True)
                self.thread.start()
            elif action == 'cancel' and self.status['running']:
                self.stop.set()
                self.status['stage'] = '正在停止'
            result = self.status.copy()
            report = self.report
        if report is not None:
            with lib.connect() as cx:
                stale = lib.get_state(cx, 'scan_rev', 0) != report[0] or lib.get_state(cx, 'progress', {}).get('running')
            if stale:
                if action == 'status':
                    result.update(finished=False, counts=dict.fromkeys(KINDS, 0), stage='图库已更新，请在扫描结束后重新检查')
                    return result
                raise ValueError('图库已更新，请重新检查')
        if action in ('list', 'members'):
            if not report or body.get('generation', result['generation']) != result['generation']:
                raise ValueError('报告已失效，请重新打开')
            return self._page(report[1], body)
        return result

    @staticmethod
    def _page(groups, body):
        kind, page = body.get('kind'), body.get('page', 0)
        if kind not in KINDS or type(page) is not int or not 0 <= page <= 10**8:
            raise ValueError('类别或页码无效')
        start = page * PAGE
        if body['action'] == 'members':
            index = body.get('index')
            if type(index) is not int or not 0 <= index < len(groups[kind]):
                raise ValueError('照片组无效')
            members = groups[kind][index].members
            return dict(total=len(members), pageSize=PAGE,
                        members=[m.describe() for m in members[start:start+PAGE]])
        mode = body.get('filter', 'all')
        if mode not in ('all', 'cross', 'different'):
            raise ValueError('筛选条件无效')
        choices = groups[kind]
        indices = range(len(choices)) if mode == 'all' else [
            i for i, g in enumerate(choices) if (g.cross if mode == 'cross' else g.side == 'different')]
        return dict(total=len(indices), pageSize=PAGE,
                    groups=[choices[i].summary(i) for i in indices[start:start+PAGE]])

    def _run(self):
        try:
            rev, groups = self._analyse()
            with self.lock:
                if self.stop.is_set():
                    raise Cancelled
                self.report = (rev, groups)
                self.status.update(stage='检查完成', running=False, finished=True,
                                   counts={k: len(v) for k, v in groups.items()})
            return
        except Cancelled:
            stage, error = '检查已停止，未保留部分结果', ''
        except (ValueError, OSError) as exc:
            stage, error = '检查未完成', str(exc)
        except Exception:
            stage, error = '检查未完成', '无法读取图库，请检查磁盘与索引后再试。'
        with self.lock:
            self.status.update(stage=stage, running=False, error=error)

    def _analyse(self):
        skipped = unavailable = 0
        last = 0

        def tick(stage, done, total):
            nonlocal last
            if self.stop.is_set():
                raise Cancelled
            now = time.monotonic()
            if done in (0, total) or now - last > .16:
                last = now
                with self.lock:
                    self.status.update(stage=stage, done=done, total=total, skipped=skipped, unavailable=unavailable)

        lib.volume(lib.ROOT)
        rows, sizes, features, bursts = [], Counter(), [], defaultdict(list)
        with lib.connect() as cx:
            cx.execute('BEGIN')
            rev = revision(cx)
            total = cx.execute('SELECT count(*) FROM photos WHERE active=1').fetchone()[0]
            query = '''SELECT id,path,pack,source_id,grp,rk,tech,error,metrics,vec
                       FROM photos NOT INDEXED WHERE active=1 ORDER BY rowid'''
            for i, row in enumerate(cx.execute(query)):
                tick('读取图库与特征', i + 1, total)
                try:
                    items = vault.verify_pack(row)
                    size = items[0][1]
                    if type(size) is not int or size <= 0:
                        raise ValueError
                    extras = [(name, n, '') for name, n, _ in items[1:]]
                except (ValueError, IndexError, KeyError, TypeError):
                    skipped += 1
                    continue
                p = Photo(row['id'], row['path'], size, extras, not row['error'], row['rk'], row['tech'])
                rows.append((p, {k: row[k] for k in ('id', 'path', 'pack', 'source_id')}))
                sizes[size] += 1
                if p.ok and row['grp']:
                    bursts[row['grp']].append(p)
                try:
                    raw = row['vec']
                    m = json.loads(row['metrics'])
                    ph, tint = m['hash'], bytes(m['tint'])
                    if not p.ok or not raw or len(raw) % 4 or not tint or type(ph) is not int:
                        raise ValueError
                    features.append((p, ph, tint, raw))
                except (KeyError, TypeError, ValueError, OverflowError):
                    unavailable += 1

        # Never hold the database transaction open while reading original files.
        hashes, stale, copies = defaultdict(list), set(), set()
        candidates = [(p, row) for p, row in rows if sizes[p.size] > 1]
        del rows, sizes
        tick('核验同尺寸主文件与关联文件', 0, len(candidates))
        for i, (p, row) in enumerate(candidates):
            lib.volume(lib.ROOT)
            try:
                sha = verify(row, p, self.stop)
                if hashes[sha]:
                    copies.add(p.key)
                hashes[sha].append(p)
            except (ValueError, OSError):
                lib.volume(lib.ROOT)
                stale.add(p.key)
                skipped += 1
            tick('核验同尺寸主文件与关联文件', i + 1, len(candidates))
        del candidates
        exact = [group(items) for items in hashes.values() if len(items) > 1]
        burst = []
        for frames in bursts.values():
            valid = [p for p in frames if p.key not in stale]
            if len(valid) > 1:
                burst.append(group(sorted(valid, key=lambda p: (p.rank, -p.tech, p.path))))
        excluded = stale | copies
        features = [f for f in features if f[0].key not in excluded]
        del bursts, hashes, excluded, copies, stale
        tick('查找视觉近似照片', 0, len(features))
        near = visual(features, lambda i, n: tick('查找视觉近似照片', i, n)) if features else []
        groups = dict(exact=exact, near=near, burst=burst)
        for items in groups.values():
            items.sort(key=lambda g: (-len(g.members), g.members[0].path.casefold()))
        lib.volume(lib.ROOT)
        with lib.connect() as cx:
            if revision(cx) != rev:
                raise ValueError('图库已变化，请重新检查。')
        return rev, groups
