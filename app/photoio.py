"""Read-only photo previews. No catalog, sidecars, or process-wide decoder settings."""
from __future__ import annotations

import io
import os
import re
import struct
from datetime import datetime
from pathlib import Path

from PIL import Image
from library import HEIF, RAW


# TIFF tags needed here. In particular, never fetch raster arrays or whole MakerNotes.
_META = {271, 272, 274, 306, 33434, 33437, 34855, 34867, 36867, 36868,
         37377, 37378, 37386, 37520, 37521, 37522, 40962, 40963, 50708}
_TAGS = _META | {254, 256, 257, 259, 262, 273, 279, 324, 325, 330, 513, 514,
                 34665, 50720, 50829}
_FORMATS = {1: 'B', 2: 's', 3: 'H', 4: 'I', 5: 'II', 7: 'B', 9: 'i', 10: 'ii', 13: 'I'}
_TRANSPOSE = {2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180,
              4: Image.Transpose.FLIP_TOP_BOTTOM, 5: Image.Transpose.TRANSPOSE,
              6: Image.Transpose.ROTATE_270, 7: Image.Transpose.TRANSVERSE,
              8: Image.Transpose.ROTATE_90}
_INVALID = (OSError, ValueError, TypeError, SyntaxError, IndexError, OverflowError,
            struct.error, Image.DecompressionBombError)


def _text(v):
    if isinstance(v, bytes):
        v = v.decode('utf-8', 'replace')
    return str(v or '').split('\x00')[0].strip()


def _num(v):
    if isinstance(v, tuple):
        v = v[0] if v else 0
    try:
        x = float(v)
        return x if -1e12 < x < 1e12 else 0
    except (ValueError, TypeError, ZeroDivisionError, OverflowError):
        return 0


def _date(tags):
    for t, sub in ((36867, 37521), (36868, 37522), (306, 37520)):
        value = _text(tags.get(t))
        if len(value) < 19:
            continue
        try:
            stamp = datetime.fromisoformat(value[:19].replace(':', '-', 2))
        except ValueError:
            continue
        frac = _text(tags.get(sub)) or _text(tags.get(37520)) or value[19:].lstrip('.')
        digits = re.match(r'[0-9]{0,3}', frac)[0].ljust(3, '0')
        return stamp.isoformat(' ', timespec='seconds') + '.' + digits
    return ''


def _metadata(tags, size, orientation, source):
    w, h = size
    if orientation in (5, 6, 7, 8):
        w, h = h, w
    camera = _text(tags.get(272)) or _text(tags.get(50708)) or _text(tags.get(271))
    focal, aperture, shutter, iso = (_num(tags.get(t)) for t in (37386, 33437, 33434, 34855))
    if iso in (0, 65535):
        iso = _num(tags.get(34867)) or iso
    if not aperture and 37378 in tags and abs(av := _num(tags[37378])) < 30:
        aperture = 2 ** (av / 2)
    if not shutter and 37377 in tags and abs(tv := _num(tags[37377])) < 60:
        shutter = 2 ** -tv
    fields = []
    if focal > 0:
        fields.append(f'{focal:g}mm')
    if aperture > 0:
        fields.append(f'f/{round(aperture, 1):g}')
    if shutter > 0:
        fields.append(f'1/{round(1 / shutter)}s' if shutter <= 0.5 else f'{shutter:.3g}s')
    if iso > 0:
        fields.append(f'ISO {iso:g}')
    return dict(camera=camera, date=_date(tags), exif=' · '.join(fields),
                width=w, height=h, source=source)


class _Section:
    """A seekable JPEG window. Never close or read past the underlying RAW stream."""
    def __init__(self, fp, start, length):
        self.fp, self.start, self.length, self.pos = fp, start, length, 0

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        pos = (0, self.pos, self.length)[whence] + offset
        if pos < 0:
            raise ValueError('Negative JPEG position')
        self.pos = pos
        return pos

    def read(self, n=-1):
        left = max(0, self.length - self.pos)
        self.fp.seek(self.start + self.pos)
        data = self.fp.read(left if n < 0 else min(n, left))
        self.pos += len(data)
        return data


class _Tiff:
    """Bounded TIFF/EP reader, including Nikon MakerNotes and Canon CMT records."""
    def __init__(self, fp, base=0, end=None):
        self.fp = fp
        self.length = os.fstat(fp.fileno()).st_size
        self.tags = {}
        self.size = (0, 0)
        self.previews = {}
        self._seen = set()
        self._walk(base, self.length if end is None else end, False)

    def _read(self, pos, length, end):
        if pos < 0 or length < 0 or pos + length > end:
            raise ValueError('TIFF range outside file')
        self.fp.seek(pos)
        data = self.fp.read(length)
        if len(data) != length:
            raise ValueError('Truncated TIFF record')
        return data

    def _walk(self, base, end, maker):
        header = self._read(base, 8, end)
        order = {b'II*\x00': '<', b'MM\x00*': '>', b'IIU\x00': '<',
                 b'IIRO': '<', b'IIRS': '<', b'MMOR': '>'}.get(header[:4])
        if not order:
            raise ValueError('Unsupported TIFF header')
        u16 = struct.Struct(order + 'H').unpack
        u32 = struct.Struct(order + 'I').unpack_from
        entry = struct.Struct(order + 'HHII').unpack_from
        pending = [(u32(header, 4)[0], 'maker' if maker else 'root')]
        while pending and len(self._seen) < 48:
            offset, kind = pending.pop()
            pos = base + offset
            if not offset or pos in self._seen:
                continue
            self._seen.add(pos)
            try:
                n = u16(self._read(pos, 2, end))[0]
                if n > 1024:
                    continue
                block = self._read(pos + 2, 12 * n + 4, end)
            except ValueError:
                continue
            tags = {}
            for i in range(0, n * 12, 12):
                tag, typ, count, pointer = entry(block, i)
                if kind == 'maker' and tag != 17:
                    continue
                if tag == 37500 and not maker and count >= 18:
                    start = base + pointer
                    if start + count <= end and self._read(start, 7, end) == b'Nikon\0\x02':
                        try:
                            self._walk(start + 10, start + count, True)
                        except ValueError:
                            pass
                    continue
                if tag not in _TAGS and not (tag == 17 and kind == 'maker'):
                    continue
                fmt = _FORMATS.get(typ)
                if not fmt or not 1 <= count <= (256 if typ == 2 else 32):
                    continue
                length = count * struct.calcsize(order + fmt)
                try:
                    raw = (block[i+8:i+8+length] if length <= 4 else
                           self._read(base + pointer, length, end))
                except ValueError:
                    continue
                if typ == 2:
                    tags[tag] = _text(raw)
                    continue
                values = struct.unpack(order + fmt * count, raw)
                if typ in (5, 10):
                    values = tuple(a / b if b else 0 for a, b in zip(values[::2], values[1::2]))
                tags[tag] = values if count > 1 else values[0]
            pending.append((u32(block, 12 * n)[0], 'next'))
            for key, target in ((330, 'sub'), (34665, 'exif'), (17, 'preview')):
                value = tags.get(key, ())
                for ptr in value if isinstance(value, tuple) else (value,):
                    if isinstance(ptr, int) and ptr:
                        pending.append((ptr, target))
            if kind in ('root', 'exif'):
                self.tags.update({k: v for k, v in tags.items() if k in _META and v})
            if kind not in ('maker', 'exif'):
                self._image(tags, base, end)

    def _image(self, t, base, end):
        w, h = (int(_num(t.get(k))) for k in (256, 257))
        crop = t.get(50720)
        if isinstance(crop, tuple) and len(crop) == 2:
            w, h = (round(_num(v)) for v in crop)
        elif isinstance(area := t.get(50829), tuple) and len(area) == 4:
            top, left, bottom, right = map(_num, area)
            w, h = round(right - left), round(bottom - top)
        if 0 < w <= 200000 and 0 < h <= 200000 and w*h > self.size[0]*self.size[1]:
            self.size = w, h
        if t.get(262) in (32803, 34892) or int(_num(t.get(254))) & 4:
            return  # CFA/LinearRaw data can itself be lossless JPEG, not display RGB.
        for off, count in ((513, 514), (273, 279), (324, 325)):
            a, b = t.get(off), t.get(count)
            if not isinstance(a, int) or not isinstance(b, int) or not (32 <= b <= 96*1024**2):
                continue
            start = base + a
            if start + b <= end and len(self.previews) < 16:
                self.previews[start, b] = int(_num(t.get(274)))


def _jpeg_tags(im):
    try:
        exif = im.getexif()
        out = {t: exif[t] for t in _META if t in exif}
        if 34665 in exif:
            out.update({t: v for t, v in exif.get_ifd(34665).items() if t in _META})
        return out
    except (*_INVALID, KeyError, ZeroDivisionError):
        return {}


def _cr3_tags(fp):
    """Canon CR3 stores camera and exposure in separate TIFF-in-BMFF boxes.

    Walk only the metadata path; never scan or materialize the mdat payload.
    Unrecognized/damaged metadata must not prevent LibRaw from opening the file.
    """
    canon = bytes.fromhex('85c0b687820f11e08111f4ce462b6a48')
    tags = {}
    pending = [(0, os.fstat(fp.fileno()).st_size, 0)]
    budget = 512
    while pending and budget:
        pos, end, depth = pending.pop()
        while pos + 8 <= end and budget:
            budget -= 1
            fp.seek(pos)
            size, kind = struct.unpack('>I4s', fp.read(8))
            if size == 1 and pos + 16 <= end:
                size = struct.unpack('>Q', fp.read(8))[0]
            start = fp.tell()
            pos = pos + size if size else end
            if pos < start or pos > end:
                break
            if depth == 0 and kind == b'moov':
                pending.append((start, pos, 1))
            elif depth == 1 and kind == b'uuid' and pos-start >= 16 and fp.read(16) == canon:
                pending.append((start + 16, pos, 2))
            elif depth == 2 and kind in (b'CMT1', b'CMT2'):
                try:
                    tags.update(_Tiff(fp, start, pos).tags)
                except _INVALID:
                    continue
    return tags


def _heif(fp, limit, *, native=False):
    # Decode the primary still only. libheif applies irot/imir itself and
    # pillow-heif normalizes EXIF orientation. Never rotate these pixels twice.
    try:
        from pi_heif import HeifImageFile
        if os.fstat(fp.fileno()).st_size > 256 * 1024**2:
            raise ValueError('oversize HEIF')
        im = HeifImageFile(fp)
        if native:
            _native_size(im.size)
        if im.width * im.height > 100_000_000:
            raise ValueError('oversize image')
        im.load()
        return _finish(im, limit, _jpeg_tags(im), im.size, 'HEIF', 1)
    except ImportError as exc:
        raise ValueError('缺少 HEIF 解码组件，请重新完整解压光选') from exc
    except (*_INVALID, RuntimeError, EOFError) as exc:
        raise ValueError('HEIF 预览失败：文件损坏、过大或编码暂不支持') from exc


def _finish(im, limit, tags, size, label, orientation=0):
    w, h = im.size
    turn = orientation or int(_num(tags.get(274))) or 1
    info = _metadata(tags, size, turn, f'{label} {w}×{h}')
    if limit and max(w, h) > limit:
        scale = limit / max(w, h)
        target = max(1, round(w*scale)), max(1, round(h*scale))
        im.draft('RGB', target)  # libjpeg DCT downscale before the final resize
        if im.size != target:
            im = im.resize(target, Image.Resampling.LANCZOS, reducing_gap=2.0)
    im.load()
    if turn in _TRANSPOSE:
        im = im.transpose(_TRANSPOSE[turn])
    if im.mode != 'RGB':
        im = im.convert('RGB')
    # Browser thumbnails are untagged JPEGs. Convert tagged Display P3 (iPhone)
    # and other RGB inputs to sRGB rather than simply discarding their profiles.
    profile = im.info.pop('icc_profile', None)
    if profile and len(profile) <= 4 * 1024**2:
        try:
            from PIL import ImageCms
            src = ImageCms.ImageCmsProfile(io.BytesIO(profile))
            im = ImageCms.profileToProfile(im, src, ImageCms.createProfile('sRGB'), outputMode='RGB')
        except (ImportError, OSError, ValueError, TypeError):
            pass
        except Exception as exc:
            if not isinstance(exc, ImageCms.PyCMSError):
                raise
    im.info.pop('exif', None)  # orientation is baked into the returned pixels
    return im, info


def _embedded(raw, limit, *, native=False):
    options = []
    for (pos, length), orientation in raw.previews.items():
        stream = _Section(raw.fp, pos, length)
        if stream.read(2) != b'\xff\xd8':
            continue
        try:
            preview = Image.open(stream, formats=('JPEG',))
            options.append((preview, orientation))
        except _INVALID:
            continue
    if not options:
        return None
    # D610 includes a medium preview, D80 generally has only a thumbnail and full JPEG.
    def priority(pair):
        if native:
            return -pair[0].width*pair[0].height
        side = max(pair[0].size)
        return (0, side) if limit and side >= limit else (1, -side)
    largest = max((im.size for im, _ in options), key=lambda s: s[0] * s[1])
    size = raw.size
    if max(largest) >= max(size) * 0.96:
        size = largest  # exclude NEF sensor margins from dimensions
    for im, orientation in sorted(options, key=priority):
        if native:
            _native_size(im.size)
        try:
            tags = _jpeg_tags(im) | raw.tags
            return _finish(im, limit, tags, size, '内嵌 JPEG', orientation)
        except _INVALID:
            continue  # malformed or truncated preview, retry another level
    return None


def _libraw(path, limit, tags, rawpy):
    with rawpy.imread(str(path)) as raw:
        s = raw.sizes
        size = (s.width, s.height)
        if not tags.get(274) and 1 <= s.flip <= 7:
            tags[274] = {1: 2, 2: 4, 3: 3, 4: 5, 5: 8, 6: 6, 7: 7}[s.flip]
        try:
            thumb = raw.extract_thumb()
            if thumb.format == rawpy.ThumbFormat.JPEG:
                im = Image.open(io.BytesIO(thumb.data), formats=('JPEG',))
            else:
                im = Image.fromarray(thumb.data)
            return _finish(im, limit, _jpeg_tags(im) | tags, size, 'LibRaw 预览')
        except (rawpy.LibRawError, *_INVALID):
            data = raw.postprocess(half_size=bool(limit and max(size) >= 2*limit),
                                   use_camera_wb=True, user_flip=0)
            # raw.other unpacks the full raster. Only use it on this slow path.
            try:
                other = raw.other
                tags.setdefault(34855, other.iso_speed)
                tags.setdefault(33434, other.shutter_speed)
                tags.setdefault(33437, other.aperture)
                tags.setdefault(37386, other.focal_length)
                if not _date(tags) and other.timestamp.year > 1970:
                    tags[36867] = other.timestamp.strftime('%Y:%m:%d %H:%M:%S')
            except (AttributeError, rawpy.LibRawError, *_INVALID):
                pass
            return _finish(Image.fromarray(data), limit, tags, size, 'RAW 解码')


def load_photo(path: Path, max_side: int = 1024) -> tuple[Image.Image, dict]:
    """Return a detached, upright RGB preview and oriented source dimensions.

    max_side=0 requests the largest available preview. The capture time is local
    camera time; missing dates stay empty rather than using file-system times.
    """
    if not isinstance(max_side, int) or max_side < 0:
        raise ValueError('max_side must be a non-negative integer')
    path = Path(path)
    ext = path.suffix.lower()
    tags = {}
    # The D610 metadata and medium JPEG usually fit together in the first 2 MiB.
    # Read them contiguously instead of seeking between IFDs on a busy HDD.
    with path.open('rb', buffering=2**21) as fp:
        magic = fp.read(4)
        fp.seek(0)
        if ext in HEIF:
            return _heif(fp, max_side)
        if magic[:2] == b'\xff\xd8' and ext not in RAW:
            im = Image.open(fp, formats=('JPEG',))
            return _finish(im, max_side, _jpeg_tags(im), im.size, 'JPEG')
        if ext not in RAW:
            im = Image.open(fp)
            # Pillow's TIFF decoder already applies orientation upon load.
            if im.format == 'TIFF':
                tags = _jpeg_tags(im)
                im.load()
                return _finish(im, max_side, tags, im.size, 'TIFF', 1)
            return _finish(im, max_side, _jpeg_tags(im), im.size, im.format or '图片')
        try:
            if ext == '.cr3':
                tags = _cr3_tags(fp)
            elif ext != '.raf':
                raw = _Tiff(fp)
                tags = raw.tags
                # Do not prefer a tiny EXIF thumbnail over a full CR2, ARW,
                # ORF or RW2 preview discovered by the camera-specific decoder.
                if ext in ('.nef', '.nrw', '.dng'):
                    result = _embedded(raw, max_side)
                    if result is not None:
                        return result
        except _INVALID:
            pass
    try:
        import rawpy
    except ImportError as exc:
        raise ValueError('缺少 RAW 解码组件，请重新完整解压光选') from exc
    try:
        return _libraw(path, max_side, tags, rawpy)
    except (rawpy.LibRawError, RuntimeError, *_INVALID) as exc:
        raise ValueError(f'{ext[1:].upper()} 预览失败：文件损坏、相机型号或压缩方式暂不支持') from exc


# A review is serialised by native_review. Refuse large allocations before
# reading pixels; RAW unpacking/demosaicing needs several raster-sized buffers.
def _native_size(size, *, sensor=False):
    w,h=map(int,size)
    if min(w,h)<1 or max(w,h)>32768 or w*h>(66_000_000 if sensor else 80_000_000):
        raise ValueError('图像尺寸超出原尺寸复核上限')


def _raw_native(path, ext):
    tags={}
    with path.open('rb') as fp:
        try:
            if ext=='.cr3':
                tags=_cr3_tags(fp)
            elif ext!='.raf':
                tags=_Tiff(fp).tags
        except _INVALID:
            pass
    raw_errors=()
    try:
        import rawpy
        raw_errors=(rawpy.LibRawError,)
        with rawpy.imread(str(path)) as raw:
            s=raw.sizes
            _native_size((s.raw_width,s.raw_height),sensor=True)
            _native_size((s.width,s.height),sensor=True)
            if not tags.get(274):
                tags[274]={1:2,2:4,3:3,4:5,5:8,6:6,7:7}.get(s.flip,1)
            # Never let LibRaw rotate *and* apply EXIF later. No half_size,
            # thumbnail, or reconstruction from the scanned preview here.
            data=raw.postprocess(half_size=False,use_camera_wb=True,user_flip=0,output_bps=8)
            if data.shape[:2]!=(s.height,s.width):
                raise ValueError('RAW 开发尺寸与有效像素尺寸不符')
        im=Image.fromarray(data)
        del data
        return _finish(im,0,tags,im.size,'RAW',0)[0], 'RAW 全尺寸开发', True
    except MemoryError:
        raise
    except (ImportError,RuntimeError,*raw_errors,*_INVALID) as exc:
        failure=str(exc) if isinstance(exc,ValueError) and str(exc).startswith(('图像尺寸','RAW 开发尺寸')) else 'RAW 全尺寸开发失败'
    # Only fall back to a display JPEG actually identified in the file.
    # Never call load_photo here: it can silently choose a thumbnail or
    # perform a second, unbounded RAW conversion after a decoder failure.
    if ext not in ('.cr3','.raf'):
        with path.open('rb') as fp:
            try:
                result=_embedded(_Tiff(fp),0,native=True)
            except _INVALID:
                result=None
            if result is not None:
                return result[0], 'RAW 最大可读内嵌 JPEG（降级）', False
    raise ValueError(failure+'，没有可安全读取的内嵌预览')


def load_native(path: Path) -> tuple[Image.Image,str,bool]:
    """Upright, unscaled RGB raster for measurement. Caller owns the image."""
    path=Path(path)
    ext=path.suffix.lower()
    try:
        if path.stat().st_size>256*1024**2:
            raise ValueError('文件超过 256 MiB，跳过原尺寸复核')
        if ext in RAW:
            return _raw_native(path,ext)
        with path.open('rb') as fp:
            if ext in HEIF:
                return _heif(fp,0,native=True)[0], 'HEIF 原尺寸', True
            im=Image.open(fp)
            _native_size(im.size)
            tags=_jpeg_tags(im)
            fmt=im.format or '图片'
            # Pillow applies the TIFF orientation when loading the raster.
            if fmt=='TIFF':
                im.load()
            return _finish(im,0,tags,im.size,fmt,1 if fmt=='TIFF' else 0)[0], fmt+' 原尺寸', True
    except MemoryError as exc:
        raise ValueError('可用内存不足，请稍后复核') from exc
    except (Image.DecompressionBombError,RuntimeError,OSError,SyntaxError) as exc:
        raise ValueError('原片解码失败，文件过大、损坏或暂不支持') from exc
