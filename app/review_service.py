"""Review one active frame or burst. Decode outside SQLite, publish one revision."""
from contextlib import contextmanager
from io import BytesIO
import json
import traceback

import library as lib
from feedback import worker
from vault import verify_pack


@contextmanager
def _reserve(scanner):
    # Don't hold the desktop gate during a long RAW conversion. Marks, scrolling
    # and backup stay available. Shutdown can cancel before the next frame.
    with scanner.gate:
        if scanner.busy() or scanner.closing:
            raise ValueError('请等扫描完成后再复查原片')
        if scanner.reviewing:
            raise ValueError('已有原片正在复查，请稍后重试')
        scanner.reviewing = True
    try:
        yield
    finally:
        with scanner.gate:
            scanner.reviewing = False


def _verify(row):
    path, size, mtime = verify_pack(row)[0]
    if ':' in path:
        raise ValueError('原片路径无效，请重新扫描')
    lib.volume(lib.ROOT)
    src = lib.ROOT / path
    st = lib.check(src, lib.ROOT)
    if (st.st_size, st.st_mtime_ns, lib.source_id(st)) != (size, mtime, row['source_id']):
        raise ValueError('主文件已变更，请重新扫描')
    return src


def _crop(image, result, meta):
    # Never resize or export EXIF. For portraits centre the detail on the
    # eyes rather than the nose; limit the cache to one small sample per shot.
    boxes = [result['box']]
    people = meta['insights'].get('people')
    if people and result['label'] == '主脸':
        eyes = [b for b in people[0].get('eyeBoxes', []) if b]
        if eyes:
            boxes = eyes
    w, h = image.size
    def start(axis, side, length, regions):
        center = sum(b[axis]+b[axis+2] for b in regions)/(2*len(regions))
        return max(0, min(side-length, round(center*side-length/2)))
    def tile(regions, width):
        x, y = start(0,w,width,regions), start(1,h,256,regions)
        return image.crop((x,y,min(w,x+width),min(h,y+256)))
    def span(axis):
        return max(b[axis+2] for b in boxes)-min(b[axis] for b in boxes)
    split = len(boxes)==2 and (w*span(0)>480 or h*span(1)>256)
    if split:
        from PIL import Image
        side = min(w,238)
        sample = Image.new('RGB',(side*2+4,min(h,256)),(32,32,32))
        for i,eye in enumerate(boxes):
            with tile([eye],side) as part:
                sample.paste(part,(i*(side+4),0))
    else:
        sample = tile(boxes,480)
    with sample as patch:
        patch.info.clear()
        out = BytesIO()
        patch.save(out, 'JPEG', quality=96, subsampling=0)
        result['crop'] = dict(width=patch.width,height=patch.height,split=split)
        return out.getvalue()


def _measure(row, previews):
    import native_review
    from indexer import ANALYSIS_VERSION
    meta = json.loads(row['meta'])
    if meta.get('analysis_version') != ANALYSIS_VERSION or not meta.get('insights'):
        raise ValueError('请先用新版完成扫描')
    src = _verify(row)
    crops = []
    def capture(image, result):
        crops.append(_crop(image, result, meta))
    with previews:
        result = native_review.measure(src, dict(meta, previewThumb=row['jpg'], capture=capture))
    if not crops:
        raise ValueError('未取得有效局部图，请重新复查')
    metrics = json.loads(row['metrics'])
    # The sheet reads meta, ranking reads metrics. Never put the JPEG in either.
    for data in (meta, metrics):
        data['insights']['nativeReview'] = result
    return result, crops[-1], meta, metrics


def _load(ids):
    if not 1 <= len(ids) <= 10 or len(set(ids)) != len(ids):
        raise ValueError('每次只复查一组连拍，最多 10 张')
    with lib.connect() as cx:
        cx.execute('BEGIN')
        rev = lib.get_state(cx, 'scan_rev', 0)
        rows = [cx.execute('''SELECT id, path, pack, source_id, grp, meta, metrics, jpg
            FROM photos LEFT JOIN thumbs USING(id) WHERE active=1 AND error='' AND id=?''',
            (key,)).fetchone() for key in ids]
        if not all(rows) or len({r['grp'] or r['id'] for r in rows}) != 1:
            raise ValueError('请在同一组有效照片内复查，图库有变化时请刷新')
        group = rows[0]['grp']
        members = cx.execute('SELECT id,meta FROM photos WHERE active=1 AND grp=?', (group,)).fetchall()
    return rows, members, rev


def _publish(pending, members, rev):
    def encode(value):
        return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    # Neither singletons nor incomplete bursts use native data in their rank.
    # Avoid rescoring the entire library after each single-frame inspection.
    complete = len(members)>1 and all(r['id'] in pending or
        json.loads(r['meta']).get('insights',{}).get('nativeReview') for r in members)
    changed = False
    with lib.connect() as cx:
        cx.execute('BEGIN IMMEDIATE')
        if lib.get_state(cx, 'scan_rev', 0) != rev:
            raise ValueError('复查时图库发生变化，请刷新后再试')
        for key,(row,(result,jpg,meta,metrics)) in pending.items():
            prior = json.loads(row['meta'])['insights'].get('nativeReview')
            if prior != result:
                cur = cx.execute('''UPDATE photos SET meta=?,metrics=? WHERE id=? AND active=1
                                    AND source_id=? AND meta=? AND metrics=? AND grp IS ?''',
                    (encode(meta),encode(metrics),key,row['source_id'],row['meta'],row['metrics'],row['grp']))
                if cur.rowcount != 1:
                    raise ValueError('复查时照片记录已变化，请刷新后再试')
                changed = True
            cx.execute('INSERT OR REPLACE INTO review_crops VALUES(?,?)', (key,jpg))
        if complete and changed:
            lib.state(cx,'scan_rev',rev+1)
    if complete and changed:
        # Publish the entire list together: the technical shortlist, gem lane
        # and rank explanations also depend on the cover, not only photos.rk.
        try:
            import ranking
            if not worker.busy and ranking.rank() is not None:
                return True
        except Exception:
            traceback.print_exc()
        worker.wake.set()  # includes concurrent feedback invalidating the snapshot
        return False
    return True


def request(ids, scanner, previews):
    with _reserve(scanner):
        rows, members, rev = _load(ids)
        pending, errors = {}, {}
        for row in rows:
            key = row['id']
            if scanner.closing:
                raise ValueError('光选正在退出，已停止复查')
            try:
                pending[key] = row, _measure(row, previews)
            except (OSError, ValueError) as exc:
                errors[key] = str(exc)[:140] or '无法读取原片'
            except Exception:
                traceback.print_exc()
                errors[key] = '复查失败，请检查文件格式和可用内存'
        # The first file may have been replaced while a later RAW was decoded.
        for key,(row,_) in list(pending.items()):
            try:
                _verify(row)
            except (OSError, ValueError):
                errors[key] = '原片不可用或已变化，请重新扫描'
                del pending[key]
        ranked = _publish(pending,members,rev) if pending else False
        return dict(ranked=ranked, results=[dict(id=k,error=errors[k]) if k in errors else
                    dict(id=k,review=pending[k][1][0]) for k in ids])
