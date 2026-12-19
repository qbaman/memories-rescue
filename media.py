"""Metadata edits operate only on staged copies."""
import piexif
from PIL import Image, ImageOps


def dms(value):
    minutes, fraction = divmod(round(abs(value) * 3600_000_000), 60_000_000)
    return ((minutes // 60, 1), (minutes % 60, 1), (fraction, 1_000_000))


def photo(path, item, overlay=None):
    stamp = item.date.strftime('%Y:%m:%d %H:%M:%S').encode()
    with Image.open(path) as image:
        if image.format not in ('JPEG', 'PNG') or image.width * image.height > 40_000_000:
            raise ValueError('Unsupported image or over 40 megapixels.')
        image.load()
        orientation = image.getexif().get(274, 1)
        render = image.format != 'JPEG' or overlay
        if render:
            base = ImageOps.exif_transpose(image).convert('RGB')
            orientation = 1
            if overlay:
                with Image.open(overlay) as layer:
                    if layer.width * layer.height > 40_000_000:
                        raise ValueError('Overlay exceeds 40 megapixels.')
                    mask = layer.convert('RGBA').resize(base.size, Image.Resampling.LANCZOS)
                    base.paste(mask, mask=mask.getchannel('A'))
    metadata = {'0th': {306: stamp, 274: orientation},
                'Exif': {36867: stamp, 36868: stamp}}
    if item.location:
        lat, lon = item.location
        metadata['GPS'] = {1: b'N' if lat >= 0 else b'S', 2: dms(lat),
                           3: b'E' if lon >= 0 else b'W', 4: dms(lon)}
    exif = piexif.dump(metadata)
    if render:
        base.save(path, format='JPEG', quality=95, subsampling=0, exif=exif)
    else:
        piexif.insert(exif, str(path))
