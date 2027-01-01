"""Only generated data; no gallery, network or camera files required."""
import io,json,struct,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch,MagicMock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import library,photoio,native_review,insights,rawpy
from PIL import Image
import cv2 as cv
import numpy as np


def bars(w,h):
    x=np.arange(w)[None,:]//15%2
    y=np.arange(h)[:,None]//50%2
    return ((x*125+y*53)+20).astype(np.uint8)


def thumb(im):
    buf=io.BytesIO()
    ref=im.copy();ref.thumbnail((512,512));ref.save(buf,'JPEG',quality=86)
    return buf.getvalue()


def dng(p):
    # Minimal uncompressed CFA 16-bit DNG; exercises the actual LibRaw build.
    w,h=1248,832
    pixels=(bars(w,h).astype('<u2')*240).tobytes()
    tags={254:(4,0),256:(4,w),257:(4,h),258:(3,16),259:(3,1),262:(3,32803),
          271:(2,b'GX\0'),272:(2,b'TestCamera\0'),273:(4,4096),274:(3,6),277:(3,1),
          278:(4,h),279:(4,len(pixels)),284:(3,1),33421:(3,2,2),33422:(1,0,1,1,2),
          50706:(1,1,4,0,0),50707:(1,1,1,0,0),50708:(2,b'GX TestCamera\0'),
          50714:(3,0),50717:(4,65535),50721:(10,1,1,0,1,0,1,0,1,1,1,0,1,0,1,0,1,1,1),
          50728:(5,1,1,1,1,1,1),50778:(3,21)}
    out=bytearray(b'II*\0'+struct.pack('<IH',8,len(tags)));extra=bytearray()
    start=14+len(tags)*12
    for tag,(typ,*vals) in sorted(tags.items()):
        n=len(vals)//2 if typ in (5,10) else len(vals)
        if typ==2:
            data=vals[0];n=len(data)
        else:
            data=struct.pack('<'+{1:'B',3:'H',4:'I',5:'II',10:'ii'}[typ]*n,*vals)
        if len(data)>4:
            data0=data;data=struct.pack('<I',start+len(extra));extra.extend(data0)
            if len(extra)%2:extra.append(0)
        out.extend(struct.pack('<HHI4s',tag,typ,n,data))
    out.extend(b'\0'*4+extra)
    p.write_bytes(out.ljust(4096,b'\0')+pixels)


class NativeReview(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)

    def test_orientations_tiles_and_capture(self):
        scene=bars(2400,1500);scene[:,1200:]=cv.GaussianBlur(scene[:,1200:],(0,0),4.)
        im=Image.fromarray(scene).convert('RGB')
        for orient in range(1,9):
            p=self.root/'旋转.jpg';tags=Image.Exif();tags[274]=orient
            inv={6:8,8:6}.get(orient,orient)
            src=im.transpose(photoio._TRANSPOSE[inv]) if inv!=1 else im
            src.save(p,quality=96,exif=tags)
            preview,meta=photoio.load_photo(p,896)
            self.assertEqual(preview.size,(896,560))
            captured=[]
            def capture(pic,res):
                self.assertEqual(pic.size,im.size);self.assertEqual(pic.mode,'RGB')
                captured.append(res)
            target=dict(label='主脸',box=[.02,.02,.98,.98])
            person=dict(state='睁眼',eyeBoxes=[[.1,.3,.22,.55],[.7,.3,.82,.55]])
            meta.update(previewSize=preview.size,previewThumb=thumb(preview),capture=capture,
                        insights=dict(target=target,people=[person]))
            r=native_review.measure(p,meta);json.dumps(r,allow_nan=False)
            self.assertIs(captured[0],r);self.assertTrue(r['native'])
            left,right=r['eyeScores'];self.assertGreater(left,65);self.assertLess(right,35)
            self.assertEqual(r['eye'],left);self.assertIsNotNone(r['sharp'])
            target.update(label='动物',box=[.56,.04,.98,.96])
            self.assertLess(native_review.measure(p,meta)['sharp'],35)

    def test_center_limits_and_bad_alignment(self):
        p=self.root/'center.png';x=bars(1280,800);x[220:590,310:920]=124
        Image.fromarray(x).save(p);preview,meta=photoio.load_photo(p,896)
        meta.update(previewSize=preview.size,previewThumb=thumb(preview))
        r=native_review.measure(p,meta);self.assertIn('中心',r['label']);self.assertIsNone(r['sharp'])
        for bad in [dict(previewSize=(560,896)),dict(previewThumb=thumb(Image.fromarray(np.roll(x,112,axis=1)))),
                    dict(insights={'target':dict(label='主脸',box=[.9,.5,.3,.7])})]:
            with self.assertRaises(ValueError):native_review.measure(p,meta|bad)
        for size in [(30000,20000),(100000,8)]:
            with self.assertRaises(ValueError):photoio._native_size(size)

    def test_sensor_decode(self):
        p=self.root/'合成.dng';dng(p)
        preview,meta=photoio.load_photo(p,896)
        meta.update(previewSize=preview.size,previewThumb=thumb(preview))
        result=native_review.measure(p,meta)
        self.assertTrue(result['native']);self.assertIn('RAW',result['source'])
        self.assertEqual((result['width'],result['height']),(832,1248));self.assertIsNotNone(result['sharp'])

    def test_raw_fallback(self):
        p=self.root/'合成.nef';p.write_bytes(b'X'*128)
        im=Image.fromarray(bars(1440,900)).convert('RGB')
        meta=dict(previewSize=(896,560),previewThumb=thumb(im))
        with patch.object(rawpy,'imread',side_effect=RuntimeError('unsupported')):
            with self.assertRaises(ValueError):native_review.measure(p,meta)
            with patch.object(photoio,'_Tiff',return_value=SimpleNamespace(tags={})),patch.object(photoio,'_embedded',return_value=(im,{})):
                result=native_review.measure(p,meta);self.assertFalse(result['native']);self.assertIn('内嵌',result['source'])
        m=MagicMock();m.__enter__.return_value=m;m.sizes=SimpleNamespace(width=1440,height=900,raw_width=1440,raw_height=900,flip=0)
        m.postprocess.return_value=np.repeat(bars(1440,900)[:,:,None],3,axis=2)
        with patch.object(rawpy,'imread',return_value=m):
            self.assertTrue(native_review.measure(p,meta)['native']);m.extract_thumb.assert_not_called()
            self.assertIs(m.postprocess.call_args.kwargs['half_size'],False)
            m.sizes.raw_width=140000
            with self.assertRaises(ValueError):native_review.measure(p,meta)
            self.assertEqual(m.postprocess.call_count,1)

    def test_largest_embedded_jpeg(self):
        p=self.root/'多预览.nef'
        payload=[]
        for size in ((320,200),(1440,900),(1024,640)):
            buf=io.BytesIO();Image.fromarray(bars(*size)).save(buf,'JPEG');payload.append(buf.getvalue())
        # 3 IFDs, each 2 entries (offset, length) and next-IFD pointer.
        out=bytearray(b'II*\0'+struct.pack('<I',8));offset=8+30*len(payload)
        for i,data in enumerate(payload):
            out.extend(struct.pack('<HHHIIHHIII',2,513,4,1,offset,514,4,1,len(data),8+30*(i+1) if i<2 else 0))
            offset+=len(data)
        p.write_bytes(out+b''.join(payload))
        with patch.object(rawpy,'imread',side_effect=RuntimeError('unsupported')):
            pic,source,native=photoio.load_native(p)
            self.assertEqual(pic.size,(1440,900));self.assertFalse(native);self.assertIn('内嵌',source)
            pic.close()

    def test_boxes_in_screen_order(self):
        eyes=[np.array([[n,80],[n+40,80],[n+12,74],[n+12,86],[n+28,74],[n+28,86]]) for n in [120,20]]
        r=insights.eye_report(bars(200,200),(0,0,200,200),eyes,dict(eyeBlinkLeft=.1,eyeBlinkRight=.1))
        self.assertEqual(r['eyeBoxes'],[[.095,.295,.305,.505],[.595,.295,.805,.505]])

if __name__=='__main__':unittest.main()
