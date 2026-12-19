import hashlib
import os
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import piexif
from PIL import Image

from rescue import process, friendly
from scan import scan, Cancelled
from tests.fixtures import export, picture


class Rescue(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / 'output'

    def test_mixed(self):
        clip = os.environ.get('TEST_CLIP')
        paths = export(self.root, clip=Path(clip).read_bytes() if clip else None)
        before = [hashlib.sha256(p.read_bytes()).digest() for p in paths]
        plan = scan(paths)
        self.assertFalse(self.out.exists())
        self.assertEqual(len(plan.items), 512)
        counts, summary, notes, report = process(plan, self.out)
        print(summary, flush=True)
        self.assertIn('Missing media', report.read_text(encoding='utf8'))
        self.assertEqual([counts[k] for k in ('processed', 'duplicates', 'skipped', 'merged')], [510, 1, 1, 1])
        photos = sorted(self.out.rglob('*.jpg'))
        videos = sorted(self.out.rglob('*.mp4'))
        self.assertEqual((len(photos), len(videos)), (459, 51))
        self.assertEqual(photos[1].name, '2021-06-14_153022_01.jpg')
        for index, path in enumerate(photos[:5]):
            data = piexif.load(str(path))
            expected = f'2021:06:14 15:30:{22+max(index-1,0)}'
            self.assertEqual(data['Exif'][36867].decode(), expected)
            self.assertEqual(data['GPS'][3], b'W')
            self.assertEqual(datetime.fromtimestamp(path.stat().st_mtime, UTC).strftime('%Y:%m:%d %H:%M:%S'), expected)
        with Image.open(photos[0]) as image:
            self.assertGreater(image.getpixel((5, 5))[0], 240)
            self.assertGreater(image.getpixel((25, 25))[2], 240)
        data = videos[0].read_bytes()
        for kind in (b'mvhd', b'tkhd', b'mdhd'):
            pos = data.index(kind) + 8
            self.assertEqual(int.from_bytes(data[pos:pos+4], 'big') - 2082844800,
                             int(datetime(2021, 6, 14, 15, 30, 30, tzinfo=UTC).timestamp()))
        rerun = process(scan(paths), self.out)[0]
        self.assertEqual(rerun['processed'], 0)
        self.assertEqual(len(list(self.out.rglob('*.jpg'))) + len(list(self.out.rglob('*.mp4'))), 510)
        self.assertEqual(before, [hashlib.sha256(p.read_bytes()).digest() for p in paths])

    def test_cancel_resume(self):
        paths = export(self.root, 10)
        with self.assertRaises(Cancelled):
            scan(paths, stop=lambda: True)
        plan = scan(paths)
        progress = []
        result = process(plan, self.out, True, lambda *p: progress.append(p), lambda: len(progress) >= 3)
        self.assertIn('Cancelled', result[1])
        self.assertEqual(process(plan, self.out, True)[0]['processed'], 7)
        self.assertEqual(len(list(self.out.rglob('*clean.jpg'))), 1)

    def test_folder_without_history(self):
        folder = self.root / 'unpacked'
        library = folder / 'memories'
        library.mkdir(parents=True)
        (library / '2023-03-04_052030.jpg').write_bytes(picture())
        plan = scan([folder])
        with self.assertRaises(ValueError):
            process(plan, library)
        process(plan, self.out)
        self.assertTrue((self.out / '2023/2023-03/2023-03-04_052030.jpg').exists())

    def test_html(self):
        path = self.root / 'html.zip'
        with ZipFile(path, 'w') as z:
            z.writestr('memories_history.html', '<tr><td>2022-02-01 00:00:00 UTC</td><td>Image</td><td><a href="a.jpg">Get</a></td></tr>')
            z.writestr('a.jpg', picture())
        self.assertEqual(process(scan([path]), self.out)[0]['processed'], 1)

    def test_wrong_files(self):
        path = self.root / 'bad.zip'
        path.write_bytes(b'not a zip')
        with self.assertRaises(BadZipFile) as caught:
            scan([path])
        self.assertIn('damaged', friendly(caught.exception))
        with ZipFile(path, 'w') as z:
            z.writestr('holiday.jpg', picture())
        with self.assertRaisesRegex(ValueError, 'No Snapchat'):
            scan([path])
        with self.assertRaisesRegex(ValueError, 'Choose My Data'):
            scan([self.root / 'other.txt'])

    def test_day_and_identifier(self):
        folder = self.root / 'memories'
        folder.mkdir()
        (folder / '2022-11-04_abcdef-main.jpg').write_bytes(picture())
        item = scan([folder]).items[0]
        self.assertEqual(item.date, datetime(2022, 11, 4, tzinfo=UTC))

    def test_bad_image_and_existing_output(self):
        folder = self.root / 'memories'
        folder.mkdir()
        (folder / '20230101_135959.jpg').write_bytes(b'bad')
        (folder / '20230101_140000.jpg').write_bytes(picture())
        existing = self.out / '2023/2023-01/2023-01-01_140000.jpg'
        existing.parent.mkdir(parents=True)
        existing.write_bytes(b'existing')
        result = process(scan([folder]), self.out)
        self.assertEqual(result[0]['skipped'], 1)
        self.assertEqual(result[0]['processed'], 1)
        self.assertEqual(existing.read_bytes(), b'existing')

    def test_storage_errors(self):
        import errno
        self.assertIn('Disk full', friendly(OSError(errno.ENOSPC, 'write')))
        self.assertIn('writable', friendly(PermissionError()))
