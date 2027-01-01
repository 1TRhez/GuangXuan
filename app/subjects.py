"""NanoDet-Plus 416 (OpenCV Zoo), one salient COCO box, offline CPU inference."""
import numpy as np
import cv2 as cv

LABELS = ('人物 自行车 汽车 摩托车 飞机 公交车 火车 卡车 船 交通灯 消防栓 停车标志 停车计时器 长椅 '
          '鸟 猫 狗 马 羊 牛 大象 熊 斑马 长颈鹿 背包 伞 手提包 领带 行李箱 飞盘 滑雪板 单板滑雪板 球 '
          '风筝 棒球棒 棒球手套 滑板 冲浪板 网球拍 瓶子 酒杯 杯子 叉子 餐刀 勺子 碗 香蕉 苹果 三明治 '
          '橙子 西兰花 胡萝卜 热狗 披萨 甜甜圈 蛋糕 椅子 沙发 盆栽 床 餐桌 马桶 电视 笔记本电脑 鼠标 '
          '遥控器 键盘 手机 微波炉 烤箱 烤面包机 水槽 冰箱 书 钟 花瓶 剪刀 泰迪熊 吹风机 牙刷').split()
MEAN = np.array([103.53,116.28,123.675],dtype='f')
STD = np.array([57.375,57.12,58.395],dtype='f')
BINS = np.arange(8,dtype='f')


def detect(session, rgb):
    h,w = rgb.shape[:2]
    scale = 416/max(h,w)
    rw,rh = max(1,round(w*scale)),max(1,round(h*scale))
    dx,dy = (416-rw)//2,(416-rh)//2
    data = np.zeros((416,416,3),dtype='f')
    data[dy:dy+rh,dx:dx+rw] = (cv.resize(rgb,(rw,rh))[:,:,::-1]-MEAN)/STD
    outputs = session.run(None,{'input.1':np.ascontiguousarray(data.transpose(2,0,1)[None])})
    # ONNX Runtime groups all three class outputs before the box outputs.
    candidates = []
    for stride,cls,reg in zip((8,16,32),outputs[:3],outputs[3:]):
        cls = cls[0]
        indices = np.flatnonzero(cls.max(axis=1)>=.46)
        if not indices.size:
            continue
        logits = reg[0,indices].reshape(-1,4,8)
        probs = np.exp(logits-logits.max(axis=2,keepdims=True))
        distances = (probs @ BINS) / probs.sum(axis=2) * stride
        for i,(left,top,right,bottom) in zip(indices,distances.tolist()):
            row,col = divmod(int(i),416//stride)
            cx,cy = (col+.5)*stride-.5-dx,(row+.5)*stride-.5-dy
            x,y = max(0,round((cx-left)*w/rw)),max(0,round((cy-top)*h/rh))
            u,v = min(w,round((cx+right)*w/rw)),min(h,round((cy+bottom)*h/rh))
            area = (u-x)*(v-y)/(w*h)
            if min(u-x,v-y)<48 or area<.016:
                continue
            idx = int(cls[i].argmax())
            score = float(cls[i,idx])
            candidates.append((score,idx,(x,y,u,v)))
    # Suppress duplicate anchors before ranking: otherwise inflated boxes win.
    kept = []
    for score,idx,box in sorted(candidates,reverse=True):
        x,y,u,v = box
        area = (u-x)*(v-y)
        for _,other,_,(a,b,c,d) in kept:
            intersection = max(0,min(c,u)-max(a,x))*max(0,min(d,v)-max(b,y))
            if idx==other and intersection>.5*(area+(c-a)*(d-b)-intersection):
                break
        else:
            offset = ((x+u)/(2*w)-.5)**2+((y+v)/(2*h)-.5)**2
            priority = score*(area/(h*w))**.38*(1-.8*offset)
            kept.append((priority,idx,score,box))
    if kept:
        _,idx,score,box = max(kept)
        # Similar species and vehicle types are easy to confuse. For culling
        # we care about the focus region rather than exact species or make.
        category = LABELS[idx]
        label = ('人物' if category=='人物' else '交通工具' if category in LABELS[1:9]
                 else '动物' if category in LABELS[14:24] else '食物' if category in LABELS[46:56] else '物品')
        return dict(label=label,confidence=round(score,3),box=list(box))
