"""No gallery access. Optional argument: directory of three public test images."""
from pathlib import Path
import json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import library,defects
import cv2 as cv
import numpy as np


def scene():
    rng=np.random.default_rng(902)
    img=np.zeros((512,512),np.uint8)
    for x,y,r,g in rng.integers(0,512,(320,4)):
        cv.circle(img,(int(x),int(y)),int(4+r%36),int(15+g%235),-1,cv.LINE_AA)
    return img


class TestDefects(unittest.TestCase):
    def check(self,image,issue=None,**metrics):
        info=defects.inspect(image,metrics)
        json.dumps(info,allow_nan=False)
        self.assertEqual(info['issues'],[issue] if issue else [],info)
        self.assertEqual(len(info['issues']),len(info['issueNotes']))
        return ''.join(info['issueNotes'])

    def test_tone(self):
        for level,issue in [(2,'近全黑'),(252,'近全白'),(90,'近乎纯色')]:
            self.check(np.full((320,384),level,'uint8'),issue)
        self.check(np.full((320,384),90,'uint8'),tint=[0,155,0,255,10,42])
        sky=np.zeros((384,384),'uint8');sky[10:15,10:15]=255
        self.check(sky);self.check(255-sky)

    def test_negative(self):
        img=scene();self.check(img);self.check(img[:32,:32]);self.check(img//8)
        self.check(np.random.default_rng(11).integers(0,256,img.shape,dtype='uint8'))
        x,y=np.indices(img.shape)
        for k in (6,9,12,15,24):
            for stripes in (x//k,(x+y)//k,x//k+y//k):
                self.check(np.uint8(255*(stripes%2)))
            self.check(np.uint8(125+50*(np.sin(x/k)+np.cos(y/k))))

    def test_motion(self):
        img=scene()
        for kernel,axis in [((11,1),'水平'),((1,11),'垂直')]:
            note=self.check(cv.blur(img,kernel),'疑似拖影')
            self.assertIn(axis,note);self.assertIn('全图',note)
        diag=cv.filter2D(img,-1,np.eye(11,dtype='f')/11)
        self.assertIn('斜向',self.check(diag,'疑似拖影'))

    def test_local(self):
        img=scene();rect=np.s_[128:384,128:384]
        target=dict(target=dict(box=[.25,.25,.75,.75]))
        smear=cv.blur(img,(11,1));blur=cv.GaussianBlur(img,(0,0),6.)
        self.check(blur,'严重模糊')
        for background in [smear,blur]:
            shot=background.copy();shot[rect]=img[rect]
            self.check(shot,insights=target)
        local=img.copy();local[rect]=smear[rect]
        self.assertIn('主体局部',self.check(local,'疑似拖影',insights=target))
        local[rect]=blur[rect]
        self.check(local,'严重模糊',insights=target)
        target['target']['eye']=78
        self.check(local,insights=target)


def examples(folder):
    import tempfile,time,vision,insights
    from PIL import Image
    with tempfile.TemporaryDirectory() as temp:
        insights.HOME=Path(temp);engine=vision.Vision(cpu=True)
        for name in ('eyes-astronaut.png','cat.png','dog.jpg'):
            image=Image.open(folder/name).convert('RGB');image.thumbnail((896,896))
            a=np.asarray(image)
            for variant,im in [('original',a),('horizontal',cv.blur(a,(9,1))),
                               ('vertical',cv.blur(a,(1,9))),('defocus',cv.GaussianBlur(a,(0,0),6.))]:
                metrics=engine.analyse(im)[0];gray=cv.cvtColor(im,cv.COLOR_RGB2GRAY)
                before=time.perf_counter()
                for _ in range(20):info=defects.inspect(gray,metrics)
                print(name,variant,info['issueNotes'],round(50*(time.perf_counter()-before),2),'ms')
                if variant=='original':assert not info['issues']


if __name__=='__main__':
    cv.setNumThreads(1)
    if len(sys.argv)==2 and Path(sys.argv[1]).is_dir():examples(Path(sys.argv.pop()))
    unittest.main()
