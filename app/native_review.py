"""Measure the selected region at 1:1, independently of the preview score."""
import io
import threading
from pathlib import Path

from PIL import Image
import numpy as np
import cv2 as cv
import focus, photoio


_lock=threading.Lock()
_CENTER=[.3,.3,.7,.7]


def _box(values):
    try:
        x,y,u,v=map(float,values)
        if 0<=x<u<=1 and 0<=y<v<=1:
            return [x,y,u,v]
    except (TypeError,ValueError,OverflowError):
        pass
    raise ValueError('复核区域无效，请重新扫描')


def _rect(box,size):
    return tuple(round(n*side) for n,side in zip(box,size*2))


def _verify(im,meta,box):
    """The reference is used only to check alignment, never as score input."""
    w,h=im.size
    try:
        pw,ph=map(int,meta['previewSize'])
        if min(pw,ph)<=0 or max(pw,ph)>4096:
            raise ValueError()
    except (KeyError,TypeError,ValueError,OverflowError) as exc:
        raise ValueError('缺少扫描预览尺寸，请重新扫描') from exc
    if abs(w*ph-h*pw)>max(w,h)+.012*h*pw:
        raise ValueError('原片与扫描预览方向或宽高比不同，无法可靠定位')
    thumb=meta.get('previewThumb')
    if not thumb:
        return
    if len(thumb)>4*1024**2:
        raise ValueError('扫描缩略图异常，请重新扫描')
    with Image.open(io.BytesIO(thumb),formats=('JPEG',)) as ref:
        if max(ref.size)>1024 or abs(ref.width*ph-ref.height*pw)>max(pw,ph)+.01*ref.height*pw:
            raise ValueError('扫描缩略图尺寸不匹配，请重新扫描')
        # Keep native pixels untouched for the measurement below. Only these
        # two independent scratch views are reduced for geometric validation.
        size=(min(w,ref.width),min(h,ref.height))
        a=np.asarray(ref.resize(size,Image.Resampling.BILINEAR).convert('L'))
        b=np.asarray(im.resize(size,Image.Resampling.BILINEAR,reducing_gap=2.).convert('L'))
    def check(a,b):
        if min(a.shape)<24:
            return
        a,b=(cv.GaussianBlur(t,(5,5),1.) for t in (a,b))
        if min(a.std(),b.std())<3:
            return  # no distinctive structure; flat regions score unknown
        margin=max(3,min(a.shape)//10)
        core=a[margin:-margin,margin:-margin]
        if core.std()<3:
            return
        values=cv.matchTemplate(b,core,cv.TM_CCOEFF_NORMED)
        _,best,_,(x,y)=cv.minMaxLoc(values)
        origin=values[margin,margin]
        if origin<.55 or (best-origin>.035 and max(abs(x-margin),abs(y-margin))>max(2,.01*min(a.shape))):
            raise ValueError('原片与扫描预览位置不一致，无法可靠复核')
    check(a,b)
    x,y,u,v=_rect(box,size)
    check(a[y:v,x:u],b[y:v,x:u])


def _score(im,box,inset=0.):
    """Bound temporary memory to one 512 px tile plus a fixed histogram.

    Merge edge ratios rather than tile scores: every supported edge has equal
    weight, irrespective of foreground coverage in a given tile.
    """
    x,y,u,v=_rect(box,im.size)
    dx,dy=round((u-x)*inset),round((v-y)*inset)
    x,y,u,v=x+dx,y+dy,u-dx,v-dy
    if min(u-x,v-y)<16:
        return None
    if max(u-x,v-y)<=512:
        return focus.sharpness(np.asarray(im.crop((x,y,u,v)).convert('L')))
    hist=np.zeros(2601,dtype=np.int64)
    for top in range(y,v,512):
        for left in range(x,u,512):
            patch=im.crop((left,top,min(left+512,u),min(top+512,v))).convert('L')
            ratios=focus.edge_ratios(np.asarray(patch))
            if ratios is not None:
                counts=np.bincount(np.clip(np.rint(ratios*1000),0,2600).astype('i'))
                hist[:len(counts)]+=counts
    if hist.sum()<max(8,(u-x)*(v-y)//600):
        return None
    peak=hist.cumsum().searchsorted(hist.sum()*.70)/1000
    return round(float(np.interp(peak,[1.,1.18,1.34,1.5,1.72,2.1,2.6],[0,20,35,50,65,85,100])))


def _eyes(im,person,box):
    scores=[None,None]
    boxes=person.get('eyeBoxes')
    if person.get('state')!='睁眼' or not boxes or len(boxes)!=2:
        return scores
    for i,values in enumerate(boxes):
        if values is None:
            continue
        x,y,u,v=_box(values)
        if not (box[0]<(x+u)/2<box[2] and box[1]<(y+v)/2<box[3]):
            raise ValueError('眼部区域与主脸位置不一致，请重新扫描')
        scores[i]=_score(im,[x,y,u,v])
    return scores


def measure(path:Path,meta:dict) -> dict:
    path=Path(path)
    hints=meta.get('insights') or {}
    target=hints.get('target')
    label=target['label'] if target else '中心区域（未定位主体）'
    box=_box(target['box'] if target else _CENTER)
    with _lock:
        im,source,native=photoio.load_native(path)
        try:
            if not meta.get('previewThumb') and path.suffix.lower() in photoio.RAW and target:
                # A RAW camera preview can have a different crop even at the
                # same aspect ratio. Do not assume matching coordinates.
                raise ValueError('缺少 RAW 扫描缩略图，无法核对主体位置')
            _verify(im,meta,box)
            sharp=_score(im,box,.14 if target else 0.)
            people=hints.get('people') or []
            scores=_eyes(im,people[0],box) if label=='主脸' and people else [None,None]
            notes=['原尺寸像素细节，非相机对焦点' if native else '仅内嵌预览，非 RAW 全尺寸']
            if not target:
                notes.append('仅测中心区域')
            if sharp is None:
                notes.append('有效边缘不足')
            if label=='主脸' and None in scores:
                notes.append('双眼未能完整测量')
            result=dict(source=source,native=native,width=im.width,height=im.height,
                        label=label,box=box,sharp=sharp,eyeScores=scores,
                        eye=max(scores) if None not in scores else None,note='；'.join(notes))
            capture=meta.get('capture')
            if capture is not None:
                capture(im,result)
            return result
        finally:
            im.close()
