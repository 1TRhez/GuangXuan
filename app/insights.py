"""Conservative preview hints. No identification, no landmark persistence."""
import os
import threading
import cv2 as cv
import numpy as np
from library import MODEL, HOME
import focus


class Expressions:
    def __init__(self):
        self.lock = threading.Lock()
        self.model = None
        self.failed = False

    def detect(self, rgb, face, gray=None):
        x,y,u,v = face
        pad = int(max(u-x,v-y)*.48)
        if min(u-x,v-y) < 76:
            return {'state':'看不清','why':'面部较小'}
        region = np.ascontiguousarray(rgb[max(0,y-pad):v+pad,max(0,x-pad):u+pad])
        with self.lock:
            if self.failed:
                return {'state':'看不清','why':'表情分析不可用'}
            try:
                if self.model is None:
                    os.environ['MPLBACKEND'] = 'Agg'
                    os.environ['MPLCONFIGDIR'] = str(HOME/'mpl')
                    import mediapipe as mp
                    self.mp = mp
                    vision = mp.tasks.vision
                    options = vision.FaceLandmarkerOptions(
                        base_options=mp.tasks.BaseOptions(model_asset_buffer=(MODEL/'face_landmarker.task').read_bytes()),
                        output_face_blendshapes=True, num_faces=3)
                    self.model = vision.FaceLandmarker.create_from_options(options)
                result = self.model.detect(self.mp.Image(image_format=self.mp.ImageFormat.SRGB,data=region))
            except Exception as exc:
                self.failed = True
                print('表情模型不可用', repr(exc), flush=True)
                return {'state':'看不清','why':'表情分析不可用'}
        if not result.face_landmarks:
            return {'state':'看不清','why':'检查遮挡或侧脸'}
        # Associate the nose with the primary face, not a nearby bystander.
        def offset(points):
            return max(abs(points[1].x*region.shape[1]+max(0,x-pad)-(x+u)/2)/(u-x),
                       abs(points[1].y*region.shape[0]+max(0,y-pad)-(y+v)/2)/(v-y))
        i = min(range(len(result.face_landmarks)),key=lambda j:offset(result.face_landmarks[j]))
        if offset(result.face_landmarks[i]) > .36 or i >= len(result.face_blendshapes):
            return {'state':'看不清','why':'检查遮挡或侧脸'}
        points = result.face_landmarks[i]
        scores = {a.category_name:a.score for a in result.face_blendshapes[i]}
        if gray is None:
            gray = cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
        def xy(j):
            return np.array([points[j].x*region.shape[1]+max(0,x-pad),
                             points[j].y*region.shape[0]+max(0,y-pad)])
        eyes = [np.array([xy(j) for j in ids]) for ids in
                ((33,133,160,144,158,153),(362,263,385,380,387,373))]
        return eye_report(gray,face,eyes,scores)


def expression(scores):
    if min(scores.get('eyeBlink'+s,0) for s in ('Left','Right')) > .62:
        return '疑似闭眼'
    if min(scores.get('mouthSmile'+s,0) for s in ('Left','Right')) > .54:
        return '微笑候选'
    return ''


def eye_report(gray,face,eyes,scores):
    # Require agreement between both blink coefficients and lid geometry.
    # Neither the coefficients nor these thresholds are calibrated probabilities.
    x,y,u,v = face
    widths,ratios = [],[]
    for eye in eyes:
        a,b,c,d,e,f = eye
        width = np.linalg.norm(b-a)
        cx,cy = (a+b)/2
        if not (width >= 10 and x < cx < u and y < cy < v):
            return {'state':'看不清','why':'眼部过小或定位不稳'}
        widths.append(width)
        ratios.append((np.linalg.norm(c-d)+np.linalg.norm(e-f))/(2*width))
    if min(widths) < .60*max(widths):
        return {'state':'看不清','why':'两眼角度差异大'}
    blink = [scores.get('eyeBlink'+s) for s in ('Left','Right')]
    if None in blink or not np.isfinite(blink+ratios).all():
        return {'state':'看不清','why':'缺少眼部数据'}
    if expression(scores)=='疑似闭眼' and max(ratios)<.19:
        return {'state':'疑似闭眼'}
    if max(blink)<.32 and min(ratios)>.20:
        def measure(eye):
            a,b=eye[:2]
            width=np.linalg.norm(b-a)
            if width<18:
                return None
            cx,cy=map(round,(a+b)/2)
            r=round(width*.52)
            patch=gray[max(0,cy-r):cy+r,max(0,cx-r):cx+r]
            return focus.sharpness(patch) if patch.shape==(2*r,2*r) else None
        ordered=sorted(eyes,key=lambda eye:eye[:2,0].mean())
        detail=[measure(eye) for eye in ordered]
        # Keep only the patches, not landmarks. Even if too small to score in
        # this preview, an open eye may have enough pixels at native scale.
        h,w=gray.shape
        def eye_box(eye):
            a,b=eye[:2]
            cx,cy=map(round,(a+b)/2)
            r=round(np.linalg.norm(b-a)*.52)
            if cx-r<0 or cy-r<0 or cx+r>w or cy+r>h:
                return None
            return [round(n/side,6) for n,side in zip((cx-r,cy-r,cx+r,cy+r),(w,h,w,h))]
        report = {'state':'睁眼','eyeScores':detail,'eyeBoxes':[eye_box(eye) for eye in ordered]}
        if None not in detail:
            report['focus'] = '眼部细节偏弱' if max(detail)<50 else '可见眼部细节'
        if expression(scores)=='微笑候选':
            report['smile'] = True
        return report
    return {'state':'看不清','why':'单眼或开合不确定'}


def portrait(rgb,gray,faces,expressions,flags):
    h,w = gray.shape
    people = []
    for box in faces[:8]:
        person = expressions.detect(rgb,box,gray)
        person.setdefault('eyeScores',[None,None])
        person['box'] = [round(n/side,5) for n,side in zip(box,(w,h,w,h))]
        people.append(person)
    states = [p['state'] for p in people]
    if '疑似闭眼' in states:
        flags.append('疑似闭眼')
    if '看不清' in states or len(faces)>len(people):
        flags.append('眼睛待确认')
    elif all(s=='睁眼' for s in states):
        flags.append('检测到的脸均睁眼')
    if any(p.get('focus')=='眼部细节偏弱' for p in people):
        flags.append('眼部细节偏弱')
    if people[0].get('smile'):
        flags.append('微笑候选')
    if people[0].get('why') in ('面部较小','表情分析不可用','检查遮挡或侧脸'):
        flags.append(people[0]['why'])
    return dict(people=people,detected=len(faces))


def analyse(rgb, gray, metrics, expressions, faces=None, detection=None):
    h,w = gray.shape
    small = cv.resize(gray,(192,144),interpolation=cv.INTER_AREA)
    lines = cv.HoughLinesP(cv.Canny(small,65,145),1,np.pi/180,36,minLineLength=45,maxLineGap=4)
    vertical = horizontal = 0
    if lines is not None:
        for x,y,u,v in lines.reshape(-1,4):
            vertical += int(abs(x-u)<6)
            horizontal += int(abs(y-v)<6)
    hsv = cv.cvtColor(cv.resize(rgb,(64,48)),cv.COLOR_RGB2HSV)
    nature = float(np.mean((hsv[:,:,0]>32)&(hsv[:,:,0]<124)&(hsv[:,:,1]>55)))
    face = metrics['face']
    flags=[]
    report={}
    if face:
        x,y,u,v=face
        cx,cy=(x+u)/2/w,(y+v)/2/h
        if min(x,y,w-u,h-v)<3:
            flags.append('面部贴边')
        report=portrait(rgb,gray,faces or [face],expressions,flags)
        subject='主脸'
    else:
        # Edge centroid is only a composition cue, not a detected object.
        edges=cv.Canny(small,32,96)
        moments=cv.moments(edges)
        cx,cy=(moments['m10']/moments['m00']/192,moments['m01']/moments['m00']/144) if moments['m00'] else (.5,.5)
        subject='画面纹理重心'
    target=focus.target(gray,face,report.get('people'),detection)
    if target and not focus.usable_face(face):
        x0,y0,x1,y1=target['box']
        cx,cy=(x0+x1)/2,(y0+y1)/2
        subject=target['label']
    if target and target['sharp'] is not None and target['sharp']<50:
        flags.append('检查面部焦点' if focus.usable_face(face) else '检查主体清晰度')
    pos='居中' if max(abs(cx-.5),abs(cy-.5))<.1 else '靠近三分点' if max(abs(min(cx,1-cx)-1/3),abs(min(cy,1-cy)-1/3))<.1 else ('偏左' if cx<.4 else '偏右' if cx>.6 else '偏上' if cy<.5 else '偏下')
    if face and (u-x)/w>.125:
        topic,why='人像','主要面部占比较大'
    elif vertical>=3 and horizontal>=2:
        topic,why='建筑','横竖长直线密集'
    elif nature>.28 and w>=h:
        topic,why='风景','横幅且蓝绿色占比较高'
    elif face:
        topic,why='街拍','含小幅人物与环境'
    else:
        topic,why='其他','题材线索不足'
    return dict(topic=topic,flags=flags,target=target,detail=f'{why} · {subject}{pos}。题材和提示仅供复核。',**report)
