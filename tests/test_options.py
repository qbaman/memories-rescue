from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

import piexif
from PIL import Image

from options import Options, select
from rescue import process
from scan import scan
from tests.fixtures import export, movie, picture


class RestoreOptions(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        parts = export(self.root, count=10)
        with ZipFile(parts[0], 'a') as archive:
            archive.writestr('memories/unknown.jpg', picture(9000))
            archive.writestr('memories/unknown.mp4', movie(9000))
        self.plan = scan(parts)

    def test_counts_and_metadata(self):
        day = date(2025, 1, 1)
        for i, (options, photos, videos) in enumerate([
            (Options(), 9, 1), (Options(captions='Both'), 10, 1),
            (Options(captions='Clean photos only'), 9, 1),
            (Options(media='Photos only'), 9, 0), (Options(media='Videos only'), 0, 1),
            (Options(start=day, end=day), 1, 0), (Options(duplicates=True), 10, 1),
            (Options(undated=True), 10, 2)
        ]):
            with self.subTest(options=options):
                out = self.root / str(i)
                _, counts = select(self.plan, options)
                self.assertEqual((counts['photos'], counts['videos']), (photos, videos))
                result, _, _, report = process(self.plan, out, options)
                self.assertEqual(len(list(out.rglob('*.jpg'))), photos)
                self.assertEqual(len(list(out.rglob('*.mp4'))), videos)
                self.assertEqual(result['processed'] + result['clean'], photos + videos)
                self.assertIn('Excluded by date range', report.read_text(encoding='utf8'))
                if options.undated:
                    image, = (out / 'Undated').glob('*.jpg')
                    self.assertNotIn(36867, piexif.load(str(image))['Exif'])
                    clip, = (out / 'Undated').glob('*.mp4')
                    self.assertEqual(clip.read_bytes(), movie(9000))
                if options.captions == 'Clean photos only':
                    with Image.open(next(out.rglob('*153022.jpg'))) as image:
                        self.assertGreater(image.getpixel((4, 4))[2], 230)
        with self.assertRaises(ValueError):
            select(self.plan, Options(start=day, end=date(2024, 1, 1)))

    def test_identical_undated_entries_resume(self):
        path = self.root / 'part3.zip'
        with ZipFile(path, 'w') as archive:
            for name in ('one', 'two'):
                archive.writestr(f'memories/{name}.jpg', picture())
        plan = scan([path])
        self.assertTrue(plan.incomplete)
        out = self.root / 'out'
        options = Options(undated=True, duplicates=True)
        self.assertEqual(process(plan, out, options)[0]['processed'], 2)
        self.assertEqual(process(plan, out, options)[0]['processed'], 0)
        self.assertEqual(len(list((out / 'Undated').glob('*.jpg'))), 2)
