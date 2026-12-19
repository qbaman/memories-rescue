"""Run with python -m tests.browser against the local static page."""
import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

import piexif
from PIL import Image
from playwright.sync_api import sync_playwright
from tests.fixtures import export


def check(browser, width, root, inputs):
    page = browser.new_page(viewport={'width': width, 'height': 840})
    page.goto('http://127.0.0.1:3000/')
    requests = []
    page.on('request', lambda req: requests.append(req.url) if req.url.startswith('http') else None)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    bad = root / 'bad.zip'
    bad.write_bytes(b'invalid')
    page.set_input_files('#archives', bad)
    page.wait_for_selector('#error:has-text("damaged")')
    with ZipFile(bad, 'w') as z:
        z.writestr('other.txt', 'unrelated')
    page.set_input_files('#archives', bad)
    page.wait_for_selector('#error:has-text("No Snapchat")')
    page.set_input_files('#archives', inputs)
    page.wait_for_selector('#review')
    assert '512' in page.inner_text('#stats')
    page.click('#zip')
    page.wait_for_selector('#download', timeout=90000)
    with page.expect_download() as download:
        page.click('#download')
    with ZipFile(download.value.path()) as z:
        photos = sorted(n for n in z.namelist() if n.endswith('.jpg'))
        videos = sorted(n for n in z.namelist() if n.endswith('.mp4'))
        assert len(photos) == 459 and len(videos) == 51
        report = z.read('report.txt').decode()
        assert 'processed 510\nduplicates 1\nskipped 1\nmerged 1' in report
        assert photos[1].endswith('_01.jpg')
        for i, name in enumerate(photos[:5]):
            exif = piexif.load(z.read(name))
            assert exif['Exif'][36867] == f'2021:06:14 15:30:{22+max(i-1,0)}'.encode()
            assert exif['GPS'][3] == b'W'
        with Image.open(io.BytesIO(z.read(photos[0]))) as image:
            assert image.getpixel((4, 4))[0] > 235
            assert image.getpixel((24, 24))[2] > 235
        data = z.read(videos[0])
        start = data.index(b'mvhd') + 8
        assert int.from_bytes(data[start:start+4], 'big') == 3706529430
    assert not requests, requests
    print(width, report.splitlines()[:5], 'No HTTP requests after loading')
    browser.close()


if __name__ == '__main__':
    with TemporaryDirectory() as tmp, sync_playwright() as p:
        root = Path(tmp)
        paths = export(root)
        inputs = []
        for path in paths:
            target = root / ('compressed-' + path.name)
            with ZipFile(path) as src, ZipFile(target, 'w', ZIP_DEFLATED) as dst:
                for name in src.namelist():
                    dst.writestr(name, src.read(name))
            inputs.append(target)
        check(p.chromium.launch(executable_path=os.getenv('CHROMIUM')), 1360, root, inputs)
        check(p.webkit.launch(executable_path=os.getenv('WEBKIT')), 390, root, inputs)
