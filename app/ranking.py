"""Offline contact-sheet ranking. Recompute from current labels, never from past predictions."""
from collections import Counter, defaultdict
from datetime import datetime
import json
import math
from pathlib import Path

from library import connect, get_state, state
import moments
import numpy as np


ALGORITHM = 2
# Use the same relative technical weights in all three scores. The two shortlists
# are computed independently: no feedback signal can change the technical list.
COLUMNS = ('score', 'sharp', 'exposure', 'style', 'reason', 'grp', 'rk', 'kind',
           'tech', 'taste', 'gem', 'taste_pick', 'gem_pick', 'pref')


def clip(x):
    return max(0, min(100, round(x)))


def _detail(x):
    # Soft shoulders: avoid tying a large number of highly textured images at 100.
    return 100 / (1 + math.exp(max(-50, min(50, -2.8*(x-1.72)))))**.85


def _face_scale(m):
    if not m.get('face'):
        return 0.
    x, y, u, v = m['face']
    return min(1., max(0., max(u-x, v-y)/max(1, m['side'])))


def _low_key(m):
    # A dark median alone is insufficient evidence of a night scene. Require
    # actual tonal structure, not an almost-black frame with one speck of light.
    a, b, mid, d, e = m['q']
    return mid < 55 and e-a >= 95 and d-b >= 24 and m['low'] < .76


def base_scores(m):
    a, b, mid, d, e = m['q']
    night = _low_key(m)
    # These are preview histograms, not measurements of RAW clipping. Avoid
    # forcing a well-structured low-key image to a daytime target brightness.
    center = 42 if night else 124
    exposure = clip(98 - 11*abs(mid-center)/124 - (33 if night else 59)*m['low']**.7
                    - 75*m['high']**.7 - max(0, (16 if night else 48)-mid)*.44
                    - max(0, mid-204)*.52 - max(0, 85-(e-a))*.33)
    scale = _face_scale(m)
    peak = _detail(m['best'] + .30*scale)
    if m.get('local') is not None:
        # Larger faces have less fine texture per pixel than distant subjects.
        # A small compensation for scale avoids rewarding textured backgrounds.
        face = _detail(m['local'] + .27 + min(.54, .95*scale))
        sharp = clip(.60*face + .40*peak)
    else:
        sharp = clip(peak)
    target = m.get('insights',{}).get('target') or {}
    if target:
        # Use only measured local detail: missing eyes are not a zero score.
        local, eye = target.get('sharp'), target.get('eye')
        if eye is not None:
            local = eye if local is None else .60*eye + .40*local
        if local is not None:
            sharp = clip(.80*local + .20*sharp)
        # Preview clipping, not RAW headroom. Keep some full-frame context.
        dark, bright = target['dark']/100, target['bright']/100
        region = clip(98 - (60 if night else 91)*dark**.72 - 100*bright**.72)
        exposure = clip(.75*region + .25*exposure)
    contrast = clip(20 + 40*min(1, (d-b)/215) + 40*min(1, (e-a)/255))
    issue = ''
    if m['side'] < 500:
        issue = '预览较小，建议核对原片'
    elif not target and (e-a < 26 or (m['high']+m['low'] > .88 and d-b < 50)):
        issue = '画面细节很少，建议核对'
    elif exposure < 35:
        issue = '亮部或暗部占比较大'
    elif sharp < 26:
        issue = '局部细节偏弱，建议放大'
    return sharp, exposure, contrast, issue


def similarity(x, y):
    return (float(x['v']@y['v']), (x['m']['hash'] ^ y['m']['hash']).bit_count(),
            float(np.abs(x['tint'] - y['tint']).mean()))


def fits(group, row):
    if not group or len(group) >= 10:
        return False
    first, last = group[0], group[-1]
    if row['camera'] != last['camera'] or row['ref'] or last['ref']:
        return False
    t = row['t']
    if t is None or last['t'] is None:
        if t != last['t']:
            return False
        v, h, c = similarity(row, first)
        return v > .967 and h <= 6 and c < 9
    delta = t-last['t']
    span = t-first['t']
    if delta > 10 or span > 14 or delta < 0:
        return False
    v, h, c = similarity(row, last)
    if delta > 2.3 or span > 4:
        close = v > .955 and h <= 12 and c < 16
    elif delta <= .85:
        close = (v > .79 and (c < 28 or h <= 19)) or (v > .71 and h <= 13 and c < 21)
    else:
        close = v > .865 and (c < 20 or h <= 17)
    if not close:
        return False
    if len(group) > 1:
        va, ha, ca = similarity(first, row)
        return va > .74 and (ca < 32 or ha <= 21)
    return True


def _signature(m):
    """Cheap supplementary descriptors for restrained tone/portrait matching."""
    a, b, mid, d, e = m['q']
    tint = m['tint']
    channels = [sum(tint[j::3])/max(1, len(tint[j::3])) for j in range(3)]
    return (mid/145, (d-b)/155, (e-a)/200, m['low'], m['high'],
            (channels[0]-channels[1])/90, (channels[2]-channels[1])/90,
            .6*bool(m.get('face')), 1.5*_face_scale(m))


def _prepare(rows):
    """Load valid vectors, compact similarity keys, and retain unreadable items for review."""
    usable, failed, vectors = [], [], []
    for r in rows:
        try:
            if r['error'] or not r['vec']:
                raise ValueError()
            vec = np.frombuffer(r.pop('vec'), dtype='<f4')
            if not vec.size or (vectors and vec.shape != vectors[0].shape):
                raise ValueError()
            m = json.loads(r.pop('metrics'))
            meta = json.loads(r.pop('meta'))
            stamp = meta.get('date')
            when = datetime.fromisoformat(stamp) if stamp else None
            sharp, exp, contrast, issue = base_scores(m)
            quality = .36*sharp + .22*exp + .12*contrast
            hints = m.get('insights', {})
            flags = hints.get('flags', [])
            # Secondary faces can be bystanders. Only penalize the primary face.
            people = hints.get('people')
            closed = people[0]['state']=='疑似闭眼' if people else '疑似闭眼' in flags
            target = hints.get('target') or {}
            risk = 5*closed+3*('检查面部焦点' in flags and not target)
            r.update(topic=hints.get('topic','其他'),flags=flags,risk=risk)
            quality = max(0, quality-risk)
            # Main-file byte count instead of package size: sidecars may differ.
            # Exact pHash AND all thumbnail colour cells, NOT just a file name.
            # A display-only proxy; never claim hash equality or merge user data.
            main_size = json.loads(r['pack'])[0][1] if r.get('pack') else r['bytes']
            proxy = (main_size, m['hash'], bytes(m['tint']))
            key = (r['path'].rpartition('/')[0], meta.get('camera') or '')
            r.update(i=len(usable), m=m, proxy=proxy, album=key[0], camera=key[1],
                     day=when.toordinal() if when else 0,
                     t=(when-datetime(1970, 1, 1)).total_seconds() if when else None,
                     tint=np.asarray(m['tint'], dtype='f'), signature=_signature(m),
                     sharp=sharp, exp=exp, quality=quality, tech=clip(quality/.70), issue=issue,
                     label=r['mark'] if r.get('origin') == 'manual' and not r['ref'] else 0,
                     kind='review' if issue else 'alt', taste_pick=0, gem_pick=0)
        except (IndexError, KeyError, TypeError, OverflowError, ValueError):
            failed.append(r)
            continue
        vectors.append(vec)
        usable.append(r)
    if not usable:
        return usable, failed, None
    matrix = np.stack(vectors)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    good = np.isfinite(norms[:, 0]) & (norms[:, 0] > 1.e-7)
    if not good.all():
        failed.extend(r for r, ok in zip(usable, good) if not ok)
        usable = [r for r, ok in zip(usable, good) if ok]
        matrix, norms = matrix[good], norms[good]
    matrix /= norms
    proxies = {}
    for i, r in enumerate(usable):
        r['i'] = i
        r['v'] = matrix[i]
        r['key'] = proxies.setdefault(r.pop('proxy'), i)
    return usable, failed, matrix


def _cluster(rows):
    albums = defaultdict(list)
    for r in rows:
        albums[r['album']].append(r)
    sizes = Counter()
    for frames in albums.values():
        frames.sort(key=lambda r: (r['camera'], r['t'] is None, r['t'] or 0, r['path']))
        groups = []
        for r in frames:
            if groups and fits(groups[-1], r):
                groups[-1].append(r)
            else:
                groups.append([r])
        for group in groups:
            gid = group[0]['id']
            sizes[len(group)] += 1
            # The cover and the technical shortlist are independent of all labels.
            moments.order(group)
            for rank, r in enumerate(group, 1):
                r.update(gid=gid, rk=rank, count=len(group))
    return albums, sizes


def _reference(matrix, rows, exclude_same_day):
    # Reference exports are only a prior. Unedited photos are NOT negatives.
    refs = list({r['key']:r['i'] for r in rows if r['ref']}.values())
    if not refs:
        return [None]*len(rows)
    bank = matrix[refs].T.copy()
    dates = np.asarray([r['day'] for r in rows])
    keys = np.asarray([r['key'] for r in rows])
    ref_dates, ref_keys = dates[refs], keys[refs]
    k = min(4, len(refs))
    result = []
    for pos in range(0, len(rows), 384):
        batch = slice(pos, pos+384)
        sims = matrix[batch] @ bank
        sims[keys[batch, None] == ref_keys] = -2
        if exclude_same_day:
            sims[dates[batch, None] == ref_dates] = -2
        top = np.partition(sims, -k, axis=1)[:, -k:]
        n = (top > -2).sum(axis=1)
        mean = np.where(top > -2, top, 0).sum(axis=1)/np.maximum(n, 1)
        # Avoid compressing dark near-monochrome images to an identical 100.
        scaled = np.clip((mean-.20)/.76, 0, 1)
        prior = np.rint(50 + (scaled-.5)*100*n/(n+1)).astype(int)
        result.extend(int(x) if count else None for x, count in zip(prior, n))
    return result


def _feedback(matrix, rows):
    """A bounded, removable kernel model of independent positive/negative neighbourhoods.

    Per-sign neighbours prevent many X marks from drowning rare P marks or vice
    versa. Same-photo copies and bursts cannot train themselves. No stateful model
    to undo: U takes the example completely out of the next computation.
    """
    examples = sorted((r for r in rows if r['label'] in (-1, 1)),
                      key=lambda r: (-r['mark_rev'], r['path']))
    if not examples:
        return None, None
    # Count distinct feedback events, not the revision number itself. Undoing a
    # choice restores the preceding distribution; importing 100 marks is one event.
    recency = {v:i for i, v in enumerate(dict.fromkeys(r['mark_rev'] for r in examples))}
    keys = np.asarray([r['key'] for r in rows])
    groups = np.asarray([r['gid'] for r in rows])
    topics = np.asarray([r['topic'] for r in rows])
    features = np.asarray([r['signature'] for r in rows], dtype='f')
    lengths = np.sum(features**2, axis=1)
    def evidence(sign):
        indices, ages, seen, seen_groups = [], [], set(), set()
        for r in examples:
            if r['label'] != sign or r['key'] in seen or r['gid'] in seen_groups:
                continue
            indices.append(r['i']); ages.append(recency[r['mark_rev']])
            seen.add(r['key']); seen_groups.add(r['gid'])
        strength = np.zeros(len(rows), dtype='f')
        if not indices:
            return strength
        weights = .80 + .20*np.exp(-np.asarray(ages, dtype='f')/50)
        bank = matrix[indices].T.copy()
        tone = features[indices].T.copy()
        label_norm = lengths[indices]
        label_keys, label_groups = keys[indices], groups[indices]
        # Diminishing returns, bounded memory, and a gentle single-sample effect.
        k = min(len(indices), 6)
        decay = np.geomspace(1, .16, 6, dtype='f')[:k]
        for pos in range(0, len(rows), 256):
            batch = slice(pos, pos+256)
            cos = matrix[batch] @ bank
            delta = lengths[batch, None] + label_norm - 2*(features[batch] @ tone)
            # Colour, subject scale and tonal range refine semantic similarity.
            sim = .82*cos + .18*np.exp(-np.maximum(delta, 0))
            sim = np.clip((sim-.36)/.58, 0, 1)**1.5 * weights
            # Keep a global prior for unknown scenes, downweight cross-genre votes.
            target, source = topics[batch,None], topics[indices]
            sim *= np.where((target==source)|(target=='其他')|(source=='其他'),1.,.32)
            sim[(keys[batch, None] == label_keys) | (groups[batch, None] == label_groups)] = 0
            top = np.partition(sim, -k, axis=1)[:, -k:]
            local = np.sort(top, axis=1)[:, ::-1] @ decay
            strength[batch] = local/(local+1.55)
        return strength
    return evidence(1), evidence(-1)


def _scores(rows, matrix, exclude_same_day):
    styles = _reference(matrix, rows, exclude_same_day)
    pos, neg = _feedback(matrix, rows)
    for r, style in zip(rows, styles):
        if r['ref']:
            style = None
        prior = style if style is not None else 50
        pref = None
        i = r['i']
        if pos is not None and not r['ref'] and (pos[i] > 0 or neg[i] > 0):
            # Move the prior up toward liked work or down more gently toward
            # rejected work. Unrelated subjects keep their original score.
            pref = clip(prior + float(pos[i])*(100-prior) - .56*float(neg[i])*prior)
        taste_signal = prior if pref is None else pref
        quality = r['quality']/.70
        r.update(style=style, pref=pref, score=clip(r['quality']+.30*taste_signal),
                 taste_raw=.40*quality+.60*taste_signal)
        r['taste'] = clip(r['taste_raw'])
        # Alternate moments can get a second look even if their group cover
        # was picked. Duplicates are suppressed separately by _shortlists.
        hint = None
        face = _face_scale(r['m'])
        if r['rk'] > 1:
            hint = '连拍备选，留意不同瞬间'
        if face >= .12:
            hint = '人像候选，留意表情与焦点'
        if _low_key(r['m']):
            hint = '低调光影，留意暗部层次'
        novelty = 1-(style if style is not None else 50)/100
        if not hint:
            hint = '探索不同题材或构图'
        gem = .43*quality + .27*taste_signal + 14*novelty
        gem += min(11, 2+face*35) if face else 0
        gem += 10*_low_key(r['m']) + 8*(r['rk'] > 1)
        r.update(gem=clip(gem), gem_raw=gem, hint=hint)


def _near(a, b):
    if a['camera'] != b['camera']:
        return False
    if a['t'] is not None and b['t'] is not None and abs(a['t']-b['t']) > 90:
        return False
    v = float(a['v']@b['v'])
    if v <= .91:
        return False
    if (a['m']['hash'] ^ b['m']['hash']).bit_count() <= 14:
        return True
    return float(np.abs(a['tint']-b['tint']).mean()) < (25 if v > .975 else 15)


def _shortlists(albums):
    # Only one displayed path per proxy across all three shortlists. No files,
    # group assignments, labels or backup paths are merged or deleted.
    representatives = {}
    for channel, fraction, order in [('tech', .17, 'quality'), ('taste', .17, 'taste_raw'), ('gem', .065, 'gem_raw')]:
        for frames in albums.values():
            pool = [r for r in frames if not r['issue'] and not r['ref']]
            budget = math.ceil(len(pool)*fraction)
            if not budget:
                continue
            selected = []
            used = set()
            for r in sorted(pool, key=lambda q: (-q[order], q['path'])):
                if len(selected) >= budget:
                    break
                if r['gid'] in used or representatives.get(r['key'], r['id']) != r['id']:
                    continue
                if channel == 'tech':
                    if r['rk'] != 1 or r['tech'] < 62:
                        continue
                elif r['label'] == -1 or r['sharp'] < 35 or r['exp'] < 40 or r['tech'] < 48:
                    continue
                elif channel == 'taste':
                    if r['taste'] < 51:
                        continue
                elif r['kind'] == 'pick' or r['taste_pick'] or r['gem'] < 45:
                    continue
                if any(_near(r, other) for other in selected):
                    continue
                selected.append(r)
                used.add(r['gid'])
                representatives[r['key']] = r['id']
                if channel == 'tech':
                    r['kind'] = 'pick'
                else:
                    r[channel+'_pick'] = 1


def _result(r):
    note = []
    hints = r['m'].get('insights',{})
    issues = hints.get('issues') or []
    severe = next((s for s in moments.SEVERE if s in issues), None)
    if r['count'] > 1:
        note.append(f"同组 {r['rk']}/{r['count']}")
        if r['moment']['closeCall']:
            note.append('分数接近，建议对比')
        elif r['rk']==1 and not r['issue'] and not severe:
            note.append('连拍首选')
    if r['risk']:
        note.extend(f for f in r['flags'] if f in ('疑似闭眼','检查面部焦点'))
    if r['ref']:
        note.append('修图参考，不参与自动推荐')
    if r['issue']:
        note.append(r['issue'])
    else:
        if r['gem_pick']:
            note.append(r['hint'])
        target = hints.get('target')
        if severe:
            note.append(severe+'，建议核对')
        elif target and target.get('sharp') is not None and target['sharp']>=70:
            note.append(f"{target['label']}区域细节较好")
        elif not target and r['m'].get('face') and r['sharp'] >= 70 and '检查面部焦点' not in r['flags']:
            note.append('面部区域细节较好')
        elif r['sharp'] >= 75:
            note.append('局部细节丰富')
        elif r['sharp'] < 52:
            note.append('建议放大检查焦点')
        if r['exp'] >= 88 and severe not in moments.FLAT:
            note.append('预览明暗保留较好')
        elif r['exp'] < 63:
            note.append('留意明暗细节')
        if (r['style'] or 0) >= 65:
            note.append('接近修图参考')
        if r['pref'] is not None and r['pref'] >= (r['style'] if r['style'] is not None else 50)+3:
            note.append('接近手选偏好')
        elif r['pref'] is not None and r['pref'] <= (r['style'] if r['style'] is not None else 50)-3:
            note.append('与手动排除的画面相似')
    return (r['score'], r['sharp'], r['exp'], r['style'], ' · '.join(note) or '可结合构图和瞬间复选',
            r['gid'], r['rk'], r['kind'], r['tech'], r['taste'], r['gem'], r['taste_pick'], r['gem_pick'], r['pref'])


def _calculate(rows, exclude_same_day=False):
    valid, failed, matrix = _prepare(rows)
    albums, sizes = _cluster(valid)
    if valid:
        _scores(valid, matrix, exclude_same_day)
        _shortlists(albums)
    result = [(r, _result(r)) for r in valid]
    for r in failed:
        result.append((r, (0, 0, 0, None, r['error'] or '无有效特征，请重扫', r['id'], 1, 'review', 0, 0, 0, 0, 0, None)))
    kinds = Counter(values[7] for r, values in result)
    summary = dict(algorithm=ALGORITHM, items=len(rows), refs=sum(r['ref'] for r in valid), valid=len(valid),
                   unreadable=len(failed), albums=len(albums), groups=sum(sizes.values()),
                   bursts=sum(sizes.values())-sizes[1], burst_frames=len(valid)-sizes[1],
                   choices=sum(r['label'] == 1 for r in valid), negatives=sum(r['label'] == -1 for r in valid),
                   kinds=dict(kinds), taste_picks=sum(r['taste_pick'] for r in valid),
                   gem_picks=sum(r['gem_pick'] for r in valid))
    return result, summary


def _revision(cx):
    return get_state(cx, 'feedback_rev', 0), get_state(cx, 'scan_rev', 0)


def rank(*, exclude_same_day=False):
    """Score one consistent library snapshot; caller reschedules on a stale revision.

    exclude_same_day is for offline validation on an isolated copy. It removes
    all reference photos shot on the candidate's date from its prior.
    """
    with connect() as cx:
        # Reuse the read page cache for updates without keeping a transaction
        # open during model computation. Defer checkpoint work to the service
        # idle loop (or the final connection close); durability is unchanged.
        cx.execute('PRAGMA cache_size=-131072')
        cx.execute('PRAGMA wal_autocheckpoint=0')
        cx.execute('BEGIN')
        rev = _revision(cx)
        cols = {r[1] for r in cx.execute('PRAGMA table_info(photos)')}
        fields = COLUMNS + (('moment',) if 'moment' in cols else ())
        names = ['rowid AS _rid','id','path','pack','ref','bytes','mark','meta','error','metrics','vec',*fields]
        names.extend(['origin' if 'origin' in cols else "'legacy' AS origin",
                      'mark_rev' if 'mark_rev' in cols else '0 AS mark_rev'])
        rows = [dict(r) for r in cx.execute('SELECT '+','.join(names)+' FROM photos WHERE active=1 ORDER BY rowid')]
        cx.commit()
        rows.sort(key=lambda r:r['path'])
        previous = {r['id']: tuple(r.pop(k) for k in fields) for r in rows}
        result, report = _calculate(rows, exclude_same_day)
        changed = []
        for r, values in result:
            if 'moment' in cols:
                values += (json.dumps(r.get('moment',{}), ensure_ascii=False, separators=(',',':')),)
            if values != previous[r['id']]:
                changed.append(values+(r['_rid'], r['id']))
        changed.sort(key=lambda item:item[-2])
        cx.execute('BEGIN IMMEDIATE')
        if _revision(cx) != rev:
            return None
        cur = cx.executemany('UPDATE photos SET '+','.join(k+'=?' for k in fields)+
                             ' WHERE rowid=? AND id=? AND active=1', changed)
        if cur.rowcount != len(changed):
            cx.rollback()
            return None
        state(cx, 'summary', report)
        state(cx, 'trained_rev', rev[0])
        state(cx, 'ranked_scan_rev', rev[1])
        state(cx, 'ranking_epoch', get_state(cx, 'ranking_epoch', 0)+1)
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return report


if __name__ == '__main__':
    from library import init
    init()
    if rank() is None:
        print('图库或选择已更新，本轮未写入，请稍后重新评分。')
