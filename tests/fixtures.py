"""Only generated pixels, container data and history records."""
import io
import json
import struct
from datetime import UTC, datetime, timedelta
from zipfile import ZipFile

from PIL import Image


def picture(i=0, overlay=False):
    stream = io.BytesIO()
    if overlay:
        image = Image.new('RGBA', (32, 32))
        image.paste((255, 0, 0, 255), (0, 0, 16, 16))
        image.save(stream, 'PNG')
    else:
        image = Image.new('RGB', (32, 32), (0, 30, 255))
        image.save(stream, 'JPEG', comment=str(i).encode())
    return stream.getvalue()


def box(name, data):
    return struct.pack('>I4s', 8 + len(data), name) + data


def movie(i):
    header = bytes(100)
    track = box(b'tkhd', header) + box(b'mdia', box(b'mdhd', header))
    return (box(b'ftyp', b'isom0000') + box(b'moov', box(b'mvhd', header) + box(b'trak', track))
            + box(b'mdat', str(i).encode()))


def export(root, count=510, clip=None):
    paths = root / 'part1.zip', root / 'part2.zip'
    rows = []
    with ZipFile(paths[0], 'w') as first, ZipFile(paths[1], 'w') as second:
        for i in range(count):
            video = i % 10 == 9
            name = f'snap{i}-main.' + ('mp4' if video else 'jpg')
            capture = datetime(2021, 6, 14, 15, 30, 22, tzinfo=UTC) + timedelta(seconds=max(i-1, 0))
            rows.append({'Date': capture.strftime('%Y-%m-%d %H:%M:%S UTC'),
                         'Media Type': 'Video' if video else 'Image',
                         'Location': 'Latitude, Longitude: 51.5, -0.12',
                         'Download Link': 'https://example.invalid/?mid=snap' + str(i)})
            payload = (clip + box(b'free', str(i).encode()) if clip else movie(i)) if video else picture(i)
            (first if i % 2 else second).writestr('memories/' + name, payload)
        first.writestr('layers/snap0-overlay.png', picture(overlay=True))
        first.writestr('memories/repeat.jpg', picture(2))
        rows.extend([{'Date': '2025-01-01 00:00:00 UTC', 'Filename': 'repeat.jpg'},
                     {'Date': '2024-01-01 00:00:00 UTC', 'Filename': 'missing.jpg'}])
        second.writestr('json/memories_history.json', json.dumps({'Saved Media': rows}))
    return paths
