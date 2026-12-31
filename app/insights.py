"""Conservative preview hints. No identification, no landmark persistence."""
import os
import threading
import cv2 as cv
import numpy as np
from library import MODEL, HOME


class Expressions:
    def __init__(self):
        self.lock = threading.Lock()
        self.model = None
        self.failed = False

    def detect(self, rgb, face):
        x,y,u,v = face
        pad = int(max(u-x,v-y)*.48)
        if min(u-x,v-y) < 76:
            return '面部较小'
        region = np.ascontiguousarray(rgb[max(0,y-pad):v+pad,max(0,x-pad):u+pad])
        with self.lock:
            if self.failed:
                return '表情分析不可用'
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
                return '表情分析不可用'
        if not result.face_landmarks:
            return '检查遮挡或侧脸'
        # Associate the nose with the primary face, not a nearby bystander.
        def offset(points):
            return max(abs(points[1].x*region.shape[1]+max(0,x-pad)-(x+u)/2)/(u-x),
                       abs(points[1].y*region.shape[0]+max(0,y-pad)-(y+v)/2)/(v-y))
        i = min(range(len(result.face_landmarks)),key=lambda j:offset(result.face_landmarks[j]))
        if offset(result.face_landmarks[i]) > .36:
            return '检查遮挡或侧脸'
        return expression({a.category_name:a.score for a in result.face_blendshapes[i]})


def expression(scores):
    if min(scores.get('eyeBlink'+s,0) for s in ('Left','Right')) > .62:
        return '疑似闭眼'
    if min(scores.get('mouthSmile'+s,0) for s in ('Left','Right')) > .54:
        return '微笑候选'
    return ''


def analyse(rgb, gray, metrics, expressions):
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
    if face:
        x,y,u,v=face
        cx,cy=(x+u)/2/w,(y+v)/2/h
        if min(x,y,w-u,h-v)<3:
            flags.append('面部贴边')
        emotion=expressions.detect(rgb,face)
        if emotion: flags.append(emotion)
        if metrics['local'] < 1.1 and metrics['best']-metrics['local']>.75:
            flags.append('检查面部焦点')
        subject='主脸'
    else:
        # Edge centroid is only a composition cue, not a detected object.
        edges=cv.Canny(small,32,96)
        moments=cv.moments(edges)
        cx,cy=(moments['m10']/moments['m00']/192,moments['m01']/moments['m00']/144) if moments['m00'] else (.5,.5)
        subject='画面纹理重心'
        if metrics['best']<1.16:flags.append('检查主体清晰度')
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
    return dict(topic=topic,flags=flags,detail=f'{why} · {subject}{pos}。题材和提示仅供复核。')
