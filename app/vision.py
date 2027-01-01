"""Local inference. Only relative saliency/quality, never an automated reject decision."""
from library import MODEL
import cv2 as cv
import numpy as np
import onnxruntime as ort
from PIL import Image
import math
import insights
import subjects, focus, defects

cv.setNumThreads(1)
MEAN = np.array([.485,.456,.406], dtype='f')
STD = np.array([.229,.224,.225], dtype='f')

def runtime(name, gpu=False):
    opt = ort.SessionOptions()
    opt.enable_mem_pattern = not gpu
    opt.log_severity_level = 3
    opt.intra_op_num_threads = 2 if gpu else 1
    opt.inter_op_num_threads = 1
    opt.add_session_config_entry('session.intra_op.allow_spinning','0')
    providers = ['CPUExecutionProvider']
    if gpu and 'DmlExecutionProvider' in ort.get_available_providers():
        providers.insert(0, 'DmlExecutionProvider')
    return ort.InferenceSession(str(MODEL/name), sess_options=opt,providers=providers)

class Vision:
    def __init__(self, cpu=False):
        self.expressions = insights.Expressions()
        self.face = runtime('yunet.onnx')
        self.objects = runtime('nanodet.onnx')
        try:
            self.dino = runtime('dino.onnx', not cpu)
        except Exception:
            if cpu: raise
            self.dino = runtime('dino.onnx', False)

    def embed(self, batch):
        x = np.asarray(batch,dtype='f')
        x = ((x/255-MEAN)/STD).transpose(0,3,1,2).copy()
        try:
            y = self.dino.run(None, {'pixel_values': x})[0][:,0,:]
        except Exception:
            if 'DmlExecutionProvider' not in self.dino.get_providers():
                raise
            self.dino = runtime('dino.onnx')
            y = self.dino.run(None, {'pixel_values': x})[0][:,0,:]
        if not np.isfinite(y).all():
            raise ValueError('模型返回非数值特征')
        return y / np.maximum(1e-9,np.linalg.norm(y,axis=1,keepdims=True))

    def detect_faces(self, rgb):
        h,w = rgb.shape[:2]
        scale = 640/max(h,w)
        a = np.zeros((640,640,3),dtype='f')
        nh,nw = max(1,round(h*scale)),max(1,round(w*scale))
        a[:nh,:nw] = cv.resize(rgb,(nw,nh))[:,:,::-1]
        vals = self.face.run(None, {'input': np.ascontiguousarray(a.transpose(2,0,1)[None])})
        candidates = []
        for i,stride in enumerate((8,16,32)):
            conf = vals[i][0,:,0]*vals[3+i][0,:,0]
            for j in np.flatnonzero(conf>.78**2):
                dx,dy,lw,lh = vals[6+i][0,j].tolist()
                row,col = divmod(int(j),640//stride)
                x,y = (col+dx)*stride/scale,(row+dy)*stride/scale
                fw,fh = math.exp(lw)*stride/scale, math.exp(lh)*stride/scale
                if min(fw,fh)<30 or not (0<x<w and 0<y<h):
                    continue
                box = max(0,round(x-fw*.48)),max(0,round(y-fh*.48)),min(w,round(x+fw*.48)),min(h,round(y+fh*.48))
                weight = fw*fh*float(conf[j])*(1-.6*abs(x/w-.5))
                candidates.append((weight, box))
        return distinct_faces(candidates)

    def analyse(self, image):
        rgb = np.asarray(image,dtype='uint8')
        h,w = rgb.shape[:2]
        if min(h,w)<24:
            raise ValueError('可用预览尺寸过小')
        gray = cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
        faces = self.detect_faces(rgb)
        face = faces[0] if faces else None
        hist = np.bincount(gray.ravel(), minlength=256)/gray.size
        low,high = float(hist[:6].sum()),float(hist[250:].sum())
        q01,q10,q50,q90,q99 = np.searchsorted(np.cumsum(hist),[.01,.1,.5,.9,.99]).tolist()
        small = cv.resize(gray,(32,32),interpolation=cv.INTER_AREA).astype('f')
        dc = cv.dct(small)[:8,:8].ravel()[1:]
        ph = int.from_bytes(np.packbits(dc>np.median(dc)).tobytes(),'big')
        tint = cv.resize(rgb,(6,6),interpolation=cv.INTER_AREA).ravel().tolist()
        edge, best, local = detail(gray, face)
        metrics = dict(edge=edge,best=best,local=local,face=face,low=round(low,5),high=round(high,5),
                       q=[q01,q10,q50,q90,q99],hash=ph,tint=tint,side=max(w,h))
        obj = None if focus.usable_face(face) else subjects.detect(self.objects,rgb)
        metrics['insights'] = insights.analyse(rgb,gray,metrics,self.expressions,faces,obj)
        metrics['insights'].update(defects.inspect(gray,metrics))
        # A full-frame embedding keeps off-centre action; soften extreme aspect ratios by padding.
        resized = cv.resize(rgb,(max(1,round(w*224/max(w,h))),max(1,round(h*224/max(w,h)))),interpolation=cv.INTER_AREA)
        rh,rw = resized.shape[:2]
        canvas = cv.copyMakeBorder(resized,(224-rh)//2,(225-rh)//2,(224-rw)//2,(225-rw)//2,cv.BORDER_REPLICATE)
        scale = min(1,512/max(h,w))
        thumb = cv.resize(rgb,(round(w*scale),round(h*scale)),interpolation=cv.INTER_AREA)
        ok,jpg = cv.imencode('.jpg',thumb[:,:,::-1],[cv.IMWRITE_JPEG_QUALITY,86])
        if not ok:
            raise ValueError('缩略图编码失败')
        return metrics, canvas, jpg.tobytes()

def distinct_faces(candidates):
    # YuNet returns overlapping anchors at several scales. Keep the previous
    # primary face first, then suppress duplicate boxes before counting people.
    kept = []
    for _, box in sorted(candidates, reverse=True):
        x,y,u,v = box
        for a,b,c,d in kept:
            overlap = max(0,min(u,c)-max(x,a))*max(0,min(v,d)-max(y,b))
            if overlap > .35*((u-x)*(v-y)+(c-a)*(d-b)-overlap):
                break
        else:
            kept.append(box)
    return kept


def detail(gray,face):
    # Ratio of fine/coarse edge response; penalize textureless/noisy patches.
    sm = cv.GaussianBlur(gray,(5,5),.75)
    blurred = cv.GaussianBlur(sm,(11,11),1.85)
    def grad(im):
        return cv.magnitude(cv.Sobel(im,cv.CV_32F,1,0,scale=.125),cv.Sobel(im,cv.CV_32F,0,1,scale=.125))
    hi,lo = grad(sm),grad(blurred)
    def grid(a):
        return cv.resize(a*a,(9,9),interpolation=cv.INTER_AREA)
    def measure(a,b):
        return np.log1p(a**.5)*.48 + np.log((a+5)/(b+5))*.84
    fine,coarse = grid(hi),grid(lo)
    energy = measure(fine,coarse)
    mid = energy[1:-1,1:-1].ravel()
    best = float(np.partition(mid,-7)[-7:].mean())
    local = None
    if face:
        x,y,u,v = face
        area = np.s_[y:v,x:u]
        local = round(float(measure(float(np.mean(hi[area]**2)),float(np.mean(lo[area]**2)))),4)
    return round(float(np.median(energy)),4),round(best,4),local
