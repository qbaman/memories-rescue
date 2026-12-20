"""Metadata edits operate only on staged copies."""
import piexif
from PIL import Image, ImageOps


def dms(value):
    minutes, fraction = divmod(round(abs(value) * 3600_000_000), 60_000_000)
    return ((minutes // 60, 1), (minutes % 60, 1), (fraction, 1_000_000))


def photo(path, item, overlay=None):
    with Image.open(path, formats=('JPEG', 'PNG')) as image:
        if image.format not in ('JPEG', 'PNG') or image.width * image.height > 40_000_000:
            raise ValueError('Unsupported image or over 40 megapixels.')
        image.load()
        orientation = image.getexif().get(274, 1)
        render = image.format != 'JPEG' or overlay
        if render:
            base = ImageOps.exif_transpose(image).convert('RGB')
            orientation = 1
            if overlay:
                with Image.open(overlay, formats=('PNG', 'JPEG')) as layer:
                    if layer.width * layer.height > 40_000_000:
                        raise ValueError('Overlay exceeds 40 megapixels.')
                    mask = layer.convert('RGBA').resize(base.size, Image.Resampling.LANCZOS)
                    base.paste(mask, mask=mask.getchannel('A'))
    metadata = {'0th': {274: orientation}}
    if item.date:
        stamp = item.date.strftime('%Y:%m:%d %H:%M:%S').encode()
        metadata['0th'][306] = stamp
        metadata['Exif'] = {36867: stamp, 36868: stamp}
    if item.location:
        lat, lon = item.location
        metadata['GPS'] = {1: b'N' if lat >= 0 else b'S', 2: dms(lat),
                           3: b'E' if lon >= 0 else b'W', 4: dms(lon)}
    exif = piexif.dump(metadata)
    if render:
        base.save(path, format='JPEG', quality=95, subsampling=0, exif=exif)
    else:
        piexif.insert(exif, str(path))


def video(path, item):
    # ISO BMFF timestamps count seconds from 1904. Never move the media data.
    seconds = int(item.date.timestamp()) + 2082844800
    invalid = ValueError('Damaged or unsupported MP4/MOV header.')
    found = set()

    def number(width):
        data = stream.read(width)
        if len(data) != width:
            raise invalid
        return int.from_bytes(data, 'big')

    def boxes(start, end, depth):
        while start < end:
            stream.seek(start)
            size = number(4)
            kind = stream.read(4)
            if size == 1:
                size = number(8)
            limit = start + size if size else end
            pos = stream.tell()
            if limit < pos or limit > end or pos > end:
                raise invalid
            if depth < 3 and kind == (b'moov', b'trak', b'mdia')[depth]:
                boxes(pos, limit, depth + 1)
            elif depth and kind == (b'mvhd', b'tkhd', b'mdhd')[depth - 1]:
                version = number(1)
                width = 8 if version else 4
                if version > 1 or pos + 4 + width * 2 > limit or not 0 <= seconds < 2**(8*width):
                    raise invalid
                stream.seek(pos + 4)
                stream.write(seconds.to_bytes(width, 'big') * 2)
                found.add(kind)
            start = limit

    with path.open('r+b') as stream:
        boxes(0, path.stat().st_size, 0)
    if b'mvhd' not in found:
        raise invalid
