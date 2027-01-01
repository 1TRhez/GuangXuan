"""No gallery or connectivity needed. Optional portrait path exercises both local models."""
import json,sys,tempfile
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import library,focus,insights
import cv2 as cv
import numpy as np


def synthetic():
    x=np.indices((200,200))[1]
    strips=((x//20%2)*150+50).astype('uint8')
    blurred=cv.GaussianBlur(strips,(0,0),4.)
    assert focus.sharpness(strips)>65 and focus.sharpness(blurred)<35
    blank=np.full_like(strips,123)
    noise=np.random.default_rng(4).normal(123,18,blank.shape).astype('uint8')
    for patch in [blank,noise,blank[:10],x.astype('uint8')]:
        assert focus.sharpness(patch) is None
    det=dict(label='鸟',box=[50,50,150,150],confidence=.85)
    def result(gray,face=None,subject=det):
        expr=Mock();expr.detect.return_value=dict(state='看不清')
        report=insights.analyse(cv.cvtColor(gray,cv.COLOR_GRAY2RGB),gray,dict(face=face),expr,detection=subject)
        return json.loads(json.dumps(report,allow_nan=False))['target']
    assert result(strips,subject=None) is None
    assert result(blank,(1,1,51,51))['label']=='鸟'
    assert result(blank,(1,1,101,101))['label']=='主脸'
    scene=strips.copy();scene[50:150,50:150]=blurred[50:150,50:150]
    target=result(scene)
    assert target['box']==[.25,.25,.75,.75] and target['sharp']<35 and target['eye'] is None
    scene[:]=255;scene[50:150,50:150]=127
    assert result(scene)['bright']==0 and result(scene)['sharp'] is None
    scene[50:150,50:100]=12;scene[50:150,100:150]=250
    assert result(scene)['dark']==result(scene)['bright']==50
    eyes=[np.array([[n,80],[n+40,80],[n+12,74],[n+12,86],[n+28,74],[n+28,86]]) for n in [120,20]]
    mixed=strips.copy();mixed[:,100:]=blurred[:,100:]
    eye=insights.eye_report(mixed,(0,0,200,200),eyes,dict(eyeBlinkLeft=.1,eyeBlinkRight=.1))
    left,right=eye['eyeScores'];assert left>65 and right<35,(left,right)
    assert focus.target(mixed,(0,0,200,200),[eye],det)['eye']==left
    print('PASS soft vs sharp, low-detail abstention, noise, eye ordering, local clipping, subject precedence')


def portrait(path):
    from PIL import Image
    import vision
    rgb=np.array(Image.open(path).convert('RGB').crop((117,15,337,235)).resize((448,448)))
    with tempfile.TemporaryDirectory() as tmp:
        insights.HOME=Path(tmp)
        expr=insights.Expressions()
        detector=vision.Vision.__new__(vision.Vision)
        detector.face=vision.runtime('yunet.onnx')
        values=[]
        for sigma in [0,1,2,4]:
            image=cv.GaussianBlur(rgb,(0,0),sigma) if sigma else rgb
            face=detector.detect_faces(image)[0]
            report=insights.analyse(image,cv.cvtColor(image,cv.COLOR_RGB2GRAY),dict(face=face),expr)
            values.append([report['target']['sharp'],*report['people'][0]['eyeScores']])
        print('face, left eye, right eye at blur sigma 0, 1, 2, 4:',values)
        for a,b,c,d in zip(*values):assert a>=50 and a>b>c>d and d<35


if __name__=='__main__':
    synthetic()
    if len(sys.argv)>1:portrait(sys.argv[1])
