"""Opt-in review hints from a single preview; no judgement of intent or cause."""
from functools import lru_cache
import math
import cv2 as cv
import numpy as np


@lru_cache(maxsize=3)
def _window(n):
    # Linear integration leaves a trough in the real log-spectrum cepstrum
    # at the displacement vector. Ignore the origin and its symmetric copy.
    y,x=np.mgrid[-n//4:n//4+1,-n//4:n//4+1]
    r=x*x+y*y
    valid=((x>0)|((x==0)&(y>0))) & (r>=25) & (r<=min(n//5,26)**2)
    return cv.createHanningWindow((n,n),cv.CV_32F),y[valid],x[valid]


def _spectrum(image,window,dy,dx):
    centered=(image-cv.mean(image)[0])*window
    dft=cv.dft(centered,flags=cv.DFT_COMPLEX_OUTPUT)
    power=cv.magnitude(dft[:,:,0],dft[:,:,1])
    # Lower the influence of the noise floor and of very dark patches.
    real=cv.dft(cv.log(power+3.),flags=cv.DFT_COMPLEX_OUTPUT|cv.DFT_SCALE)
    return -real[dy,dx,0]


def _structure(image,sigma):
    sm=cv.GaussianBlur(image,(0,0),sigma)
    # Reflected borders would damp the coarse peak and mimic a sharp edge.
    gx=cv.Sobel(sm,cv.CV_32F,1,0,scale=.125)
    gy=cv.Sobel(sm,cv.CV_32F,0,1,scale=.125)
    xx,yy,xy=cv.mean(gx*gx)[0],cv.mean(gy*gy)[0],cv.mean(gx*gy)[0]
    return xx+yy,xx-yy,2*xy,cv.minMaxLoc(cv.magnitude(gx,gy)[5:-5,5:-5])[1]


def _tiles(gray,rect,n):
    x,y,u,v=rect
    def starts(a,b):
        length=b-a-n
        return [a,a+length//2,a+length] if length>=n else [a,a+length]
    window,dy,dx=_window(n)
    for top in starts(y,v):
        for left in starts(x,u):
            patch=gray[top:top+n,left:left+n].astype('f')
            if cv.meanStdDev(patch)[1].item()<7:
                continue
            coarse=_structure(patch,3.)
            # A lone edge, railings, or stripes aren't evidence of motion.
            if coarse[0]<1 or math.hypot(*coarse[1:3])>.94*coarse[0]:
                continue
            fine=_structure(patch,.65)
            yield (_spectrum(patch,window,dy,dx),fine,coarse)


def _direction(tiles,n):
    if len(tiles)<3:
        return None
    _,dy,dx=_window(n)
    # A shared displacement must recur in several textured areas, not only
    # along a single high-contrast edge or in the average spectrum.
    spectra=np.stack([t[0] for t in tiles])
    pooled=np.minimum(spectra,.15).mean(axis=0)
    k=int(pooled.argmax())
    if pooled[k]<.042:
        return None
    angle=math.atan2(int(dy[k]),int(dx[k]))
    c,s=math.cos(2*angle),math.sin(2*angle)
    def alignment(t):
        return (t[1]*c+t[2]*s)/max(1e-6,t[0])
    votes=0
    for spec,fine,coarse in tiles:
        # Fine gradients along the displacement should be attenuated more
        # than cross-track gradients, relative to the same edges at scale 3.
        if spec[k]>.033 and spec[k]>.55*spec.max() and alignment(coarse)-alignment(fine)>.075:
            votes+=1
    if votes<max(3,math.ceil(len(tiles)*.45)):
        return None
    return round(math.degrees(angle)/45)%4


def _soft(tiles,small=False):
    # Only report severe blur on diverse, well-defined coarse structures.
    # A sharp island vetoes this warning (shallow depth of field).
    if len(tiles)<3 or max(t[2][3] for t in tiles)<4:
        return False
    # Perfectly periodic cross-hatching has nearly identical contrast at
    # every sample site, even when no visible edge is actually smeared.
    strengths=[c[0] for _,_,c in tiles]
    if max(strengths)<1.3*min(strengths):
        return False
    limit,peak=(1.65,1.5) if small else (1.48,1.4)
    return all(f[0]<limit*c[0] and f[3]<peak*c[3] for _,f,c in tiles)


def _flat(gray,metrics):
    lo,hi,_,_=cv.minMaxLoc(gray)
    if hi<=16 or lo>=239 or hi-lo<=12:
        hist=np.bincount(gray.ravel(),minlength=256)
        if hist[:9].sum()>=.998*gray.size:
            return '近全黑','预览至少 99.8% 像素灰度不超过 8，未见明显亮点。'
        if hist[247:].sum()>=.998*gray.size:
            return '近全白','预览至少 99.8% 像素灰度不低于 247，未见明显暗部。'
        tint=np.asarray(metrics.get('tint',[]),dtype='f').reshape(-1,3)
        if hi-lo<=12 and cv.meanStdDev(gray)[1].item()<2 and (not len(tint) or np.ptp(tint,axis=0).max()<8):
            return '近乎纯色','预览灰度波动极小，未见明显明暗层次。'


def _sample(gray,box=None):
    h,w=gray.shape
    if box is not None:
        x,y,u,v=[round(a*b) for a,b in zip(box,(w,h,w,h))]
        dx,dy=(round((u-x)*.08),round((v-y)*.08)) if min(u-x,v-y)>=128 else (0,0)
        rect=(x+dx,y+dy,u-dx,v-dy)
        length=min(u-x-2*dx,v-y-2*dy)
    else:
        rect=(0,0,w,h)
        length=min(w,h)
    n=128 if length>=320 else 96 if length>=240 else 64
    if length<80:
        return [],None
    tiles=list(_tiles(gray,rect,n))
    return tiles,_direction(tiles,n)


def inspect(gray,metrics):
    """Return at most one strong, localizable signal; abstention is not a pass."""
    def hint(issue,note):
        return dict(issues=[issue],issueNotes=[note])
    empty=dict(issues=[],issueNotes=[])
    flat=_flat(gray,metrics)
    if flat:
        return hint(*flat)
    subject=metrics.get('insights',{}).get('target') or {}
    box=subject.get('box')
    small=box and min((box[2]-box[0])*gray.shape[1],(box[3]-box[1])*gray.shape[0])<128
    tiles,axis=_sample(gray,box)
    if axis is not None:
        region='全图多处'
        if box is not None:
            _,overall=_sample(gray)
            if small and overall!=axis:
                return empty  # small crops have overlapping windows
            region='主体与全图采样区' if overall==axis else '主体局部'
        direction=('水平','左上至右下斜向','垂直','右上至左下斜向')[axis]
        return hint('疑似拖影',f'{region}出现一致的{direction}拖影特征；可能是追焦或运动效果，请放大判断。')
    if (subject.get('sharp') or 0)<25 and (subject.get('eye') or 0)<35:
        if small and not tiles and subject.get('sharp') is not None and subject['sharp']<15:
            if _soft(_sample(gray)[0]):
                return hint('严重模糊','主体清晰度很低，全图多处仅见宽缓轮廓；请放大确认。')
        if not _soft(tiles,small) or (small and not _soft(_sample(gray)[0])):
            return empty
        region='主体' if box is not None else '画面'
        return hint('严重模糊',f'{region}多处只见宽缓轮廓，细节明显偏弱；请放大核实是否刻意柔焦。')
    return empty
