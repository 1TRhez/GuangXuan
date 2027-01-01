"""Local preview measurements, not lens telemetry or probabilities."""
import cv2 as cv
import numpy as np


def usable_face(face):
    return face is not None and min(face[2]-face[0],face[3]-face[1]) >= 76


def edge_ratios(patch):
    """Find narrow edges with real contrast persisting across scales.

    A step edge's gradient peak decays roughly as 1/sqrt(blur² + sigma²)
    under Gaussian smoothing. Compare local peaks instead of raw gradient
    strength: a bright, high contrast edge need not be in focus.
    """
    if min(patch.shape)<16:
        return None
    image=patch.astype(np.float32)
    def gradient(sigma):
        sm=cv.GaussianBlur(image,(0,0),sigma)
        x=cv.Sobel(sm,cv.CV_32F,1,0,scale=.125)
        y=cv.Sobel(sm,cv.CV_32F,0,1,scale=.125)
        return x,y,cv.magnitude(x,y)
    fx,fy,fine=gradient(.65)
    cx,cy,coarse=gradient(2.)
    # Estimate noise from mixed second differences; never reward isolated
    # high frequency speckles without a supporting coarser edge.
    noise=np.median(np.abs(cv.Sobel(image,cv.CV_32F,1,1)))*.7413
    good=(coarse>max(4.,noise*.40)) & (fx*cx+fy*cy>.92*fine*coarse)
    # Ignore reflections from the patch boundary, especially on small eyes.
    good[:4]=good[-4:]=False
    good[:,:4]=good[:,-4:]=False
    # Compare against the nearby coarse peak to allow a one-pixel shift.
    peak=cv.dilate(coarse,None)
    good &= (fine>=cv.dilate(fine,None)*.94) & (coarse>=.78*peak)
    good &= fine>1.03*cv.erode(fine,None,iterations=2)
    y,x=np.nonzero(good)
    if len(y)<max(8,patch.size//600):
        return None
    return fine[y,x]/peak[y,x]


def sharpness(patch):
    ratios=edge_ratios(patch)
    if ratios is None:
        return None
    # Prefer the better resolved edges without trusting isolated outliers.
    ratio=float(np.percentile(ratios,70))
    return round(float(np.interp(ratio,[1.,1.18,1.34,1.5,1.72,2.1,2.6],[0,20,35,50,65,85,100])))


def target(gray,face,people,detection):
    h,w=gray.shape
    eye=None
    if usable_face(face):
        label,box,confidence='主脸',face,None
        if people:
            pair=people[0]['eyeScores']
            # A shallow depth of field can leave just the near eye sharp.
            if None not in pair:
                eye=max(pair)
    elif detection:
        label,box,confidence=detection['label'],detection['box'],float(detection['confidence'])
        if not 0<=confidence<=1:
            return None
    else:
        return None
    x,y,u,v=map(int,box)
    x,y,u,v=max(x,0),max(y,0),min(u,w),min(v,h)
    if min(u-x,v-y)<24:
        return None
    # Inset the detector's rectangle to reduce influence from its background.
    dx,dy=round((u-x)*.14),round((v-y)*.14)
    patch=gray[y+dy:v-dy,x+dx:u-dx]
    return dict(label=label,box=[round(a/b,5) for a,b in zip((x,y,u,v),(w,h,w,h))],
                confidence=confidence,sharp=sharpness(patch),eye=eye,
                dark=round(100*float(np.mean(patch<=12)),2),
                bright=round(100*float(np.mean(patch>=250)),2))
