"""Current, reversible choices are the training set; no inference from unmarked photos."""
from contextlib import contextmanager
import threading
import time
import traceback

from library import connect, get_state, state, USABLE
from vault import WRITE

# The reference album already contributes via style. A second vote would overfit it.
LANES = {'tech': "kind='pick'", 'taste': 'taste_pick=1', 'gem': 'gem_pick=1'}


def learning(cx):
    info = dict(positive=0, negative=0, legacy=0, batch=0,
                rev=get_state(cx, 'feedback_rev', 0), trained=get_state(cx, 'trained_rev', 0),
                epoch=get_state(cx, 'ranking_epoch', 0), busy=worker.busy, error=worker.error)
    for origin, flag, n in cx.execute(f'''SELECT origin,mark,count(*) FROM photos INDEXED BY sample_counts_v1
            WHERE active=1 AND mark<>0 AND {USABLE} GROUP BY origin,mark'''):
        if origin == 'manual':
            info['positive' if flag == 1 else 'negative'] += n
        elif origin in ('legacy', 'batch'):
            info[origin] += n
    return info


@contextmanager
def edit_selection():
    # Don't queue a stale request for minutes behind a backup or verification.
    if not WRITE.acquire(timeout=1):
        raise ValueError('备份或核验中，请稍候再标记')
    try:
        with connect() as cx:
            # The worker checkpoints its large ranking write in the background.
            # Do not make the first interactive key press do it synchronously.
            if worker.thread and worker.thread.is_alive():
                cx.execute('PRAGMA wal_autocheckpoint=0')
            cx.execute('BEGIN IMMEDIATE')
            yield cx
    finally:
        WRITE.release()


def result(cx, changed):
    if changed:
        state(cx, 'feedback_rev', get_state(cx, 'feedback_rev', 0) + 1)
    return {'ok': True, 'learning': learning(cx)}


def mark(ids, flag, source='manual', lane=None):
    if type(flag) is not int or flag not in (-1, 0, 1):
        raise ValueError('标记无效')
    if source == 'batch':
        if flag != 1 or not isinstance(lane, str) or lane not in LANES or not ids:
            raise ValueError('请重新选择一个推荐入口')
        with edit_selection() as cx:
            # Check each item against the *current* list within the same write
            # transaction. A stale page cannot silently restore an excluded shot.
            n = cx.executemany(f'''UPDATE photos SET mark=1,origin='batch',mark_rev=0
                    WHERE id=? AND active=1 AND mark=0 AND backed=0 AND {USABLE}
                    AND {LANES[lane]}''', ((key,) for key in ids)).rowcount
            if n != len(ids):
                raise ValueError('照片标记或推荐已变化，本次批量操作未写入，请刷新并重新确认')
            return result(cx, False)
    if source != 'manual' or len(ids) != 1 or lane is not None:
        raise ValueError('手动标记只接受一张照片')
    with edit_selection() as cx:
        row = cx.execute(f'''SELECT mark,origin,({USABLE}) AS usable FROM photos
                             WHERE active=1 AND id=?''', ids).fetchone()
        if row is None:
            raise ValueError('图库已更新，请刷新')
        if row['mark'] == flag and (not flag or row['origin'] == 'manual'):
            return result(cx, False)
        changed = bool(row['usable'] and (flag or row['origin'] == 'manual'))
        rev = get_state(cx, 'feedback_rev', 0) + 1 if flag and changed else 0
        cx.execute("UPDATE photos SET mark=?,origin='manual',mark_rev=? WHERE id=?", (flag, rev, ids[0]))
        return result(cx, changed)


def adopt():
    """One explicit opt-in for pre-upgrade votes; never promote a batch selection."""
    with edit_selection() as cx:
        rev = get_state(cx, 'feedback_rev', 0) + 1
        n = cx.execute(f'''UPDATE photos SET origin='manual',mark_rev=?
                WHERE active=1 AND mark<>0 AND origin='legacy' AND {USABLE}''', (rev,)).rowcount
        return {**result(cx, n > 0), 'adopted': n}


class Learner:
    """One debounced local worker. SQLite revisions survive crashes and cancellations."""
    def __init__(self):
        self.busy = False
        self.error = ''
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.thread = None

    def start(self):
        self.thread = threading.Thread(target=self.run, name='photo-preferences', daemon=True)
        self.thread.start()
        self.wake.set()  # finish pending choices, or the first ranking after migration

    def close(self):
        self.stop.set()
        self.wake.set()
        if self.thread:
            self.thread.join(timeout=5)

    def pending(self):
        with connect() as cx:
            cx.execute('BEGIN')
            p = get_state(cx, 'progress', {})
            if p.get('running') and time.time() - p.get('at', 0) < 300:
                return 'scan'
            old = get_state(cx, 'summary', {}).get('algorithm') != 2
            unranked = get_state(cx, 'scan_rev', 0) != get_state(cx, 'ranked_scan_rev', 0)
            if old or unranked or get_state(cx, 'feedback_rev', 0) != get_state(cx, 'trained_rev', 0):
                if cx.execute("SELECT 1 FROM photos WHERE active=1 AND error='' AND length(vec)>0 LIMIT 1").fetchone():
                    return 'rank'
        return None

    def run(self):
        # Hold an idle connection so that closing a thumbnail or mark request
        # doesn't repeatedly checkpoint and tear down the entire WAL.
        with connect() as guard:
            guard.execute('SELECT 1 FROM state LIMIT 1').fetchone()
            self._loop(guard)

    def _loop(self, guard):
        while not self.stop.is_set():
            # Checkpoint even if the only activity was a large batch. A passive
            # checkpoint never waits for readers or writers to release a lock.
            if not self.wake.wait(45):
                try:
                    guard.execute('PRAGMA wal_checkpoint(PASSIVE)').fetchone()
                except Exception:
                    traceback.print_exc()
                continue
            self.wake.clear()
            # Coalesce rapid keystrokes, but don't starve a long selection session.
            deadline = time.monotonic() + 12
            while not self.stop.is_set() and time.monotonic() < deadline and self.wake.wait(1.25):
                self.wake.clear()
            if self.stop.is_set():
                return
            try:
                task = self.pending()
                if task == 'scan':
                    if not self.stop.wait(4):
                        self.wake.set()
                elif task == 'rank':
                    self.busy = True
                    self.error = ''
                    from ranking import rank
                    # rank discards its snapshot if labels or the library changed.
                    if rank() is None:
                        self.wake.set()
                    else:
                        self.busy = False
                        guard.execute('PRAGMA wal_checkpoint(PASSIVE)').fetchone()
                else:
                    self.error = ''
            except Exception:
                traceback.print_exc()
                self.error = '标记已保存，推荐更新失败。请检查光选窗口；下次标记或重启时将重试。'
            finally:
                self.busy = False


worker = Learner()
