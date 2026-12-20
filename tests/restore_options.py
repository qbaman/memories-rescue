"""Browser option matrix. Set RESTORE_URL, SAMPLE_ZIP or SCREENSHOTS to override defaults."""
import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import piexif
from PIL import Image
from playwright.sync_api import sync_playwright, expect
from tests.fixtures import export, picture, movie

CASES = [
    ('default', {}, 9, 1),
    ('clean', {'captions': 'clean'}, 9, 1),
    ('both', {'captions': 'both'}, 10, 1),
    ('photos', {'media': 'photos'}, 9, 0),
    ('videos', {'media': 'videos'}, 0, 1),
    ('repeat', {'duplicates': True}, 10, 1),
    ('day', {'from': '2025-01-01'}, 1, 0),
    ('year', {'preset': '2021'}, 9, 1),
    ('skip unknown', {}, 9, 1),
    ('include unknown', {'undated': True}, 10, 2),
    ('combined', {'captions': 'both', 'duplicates': True, 'undated': True, 'media': 'photos'}, 12, 0),
]


def apply_settings(page, settings):
    for key, value in settings.items():
        if value is True:
            page.check('#' + key)
        elif key == 'from':
            page.fill('#from', value)
        else:
            page.select_option('#' + key, value)


def check_folder(page, inputs, extra):
    # Exercise the real browser file APIs in isolated storage without an OS picker.
    page.on('dialog', lambda dialog: dialog.accept())
    for i, (name, settings, photos, videos) in enumerate(CASES):
        page.evaluate("""name => {
          window.showDirectoryPicker = async () =>
            (await navigator.storage.getDirectory()).getDirectoryHandle(name, {create:true})
        }""", name)
        for attempt in range(2 if name == 'combined' else 1):
            page.set_input_files('#archives', inputs if i < 8 else [*inputs, extra])
            page.wait_for_selector('#review')
            apply_settings(page, settings)
            page.click('#direct')
            page.wait_for_selector('#result')
            names = page.evaluate("""async () => {
              async function list(dir) {
                const files = []
                for await (const entry of dir.values()) {
                  if (entry.kind === 'directory') files.push(...await list(entry))
                  else files.push(entry.name)
                }
                return files
              }
              return list(await window.showDirectoryPicker())
            }""")
            assert sum(f.endswith('.jpg') for f in names) == photos, names
            assert sum(f.endswith('.mp4') for f in names) == videos, names
            if attempt:
                assert 'No new media' in page.inner_text('#finished')
            print('folder', name, photos, videos)
            page.click('#reset')


def check(browser, mobile, root):
    label = 'mobile' if mobile else 'desktop'
    page = browser.new_page(viewport={'width': 390 if mobile else 1360, 'height': 900},
                            is_mobile=mobile, has_touch=mobile, color_scheme='dark')
    page.set_default_timeout(10000)
    page.goto(os.getenv('RESTORE_URL', 'http://127.0.0.1:3000/'))
    requests, errors = [], []
    page.on('request', lambda r: requests.append(r.url) if r.url.startswith('http') else None)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.route('http**://**', lambda r: r.abort())
    inputs = [Path(os.environ['SAMPLE_ZIP'])] if os.getenv('SAMPLE_ZIP') else export(root, count=10)
    extra = root / 'extra.zip'
    with ZipFile(extra, 'w') as archive:
        archive.writestr('memories/unknown.jpg', picture(9000))
        archive.writestr('memories/unknown.mp4', movie(9000))
    for i, (name, settings, photos, videos) in enumerate(CASES):
        page.set_input_files('#archives', inputs if i < 8 else [*inputs, extra])
        page.wait_for_selector('#review')
        apply_settings(page, settings)
        expect(page.locator('#zip')).to_be_enabled()
        summary = page.inner_text('#selected')
        print(label, name, summary)
        assert summary.startswith(f"{photos} photo{'s' if photos != 1 else ''} · {videos} video")
        assert page.is_visible('#missingParts')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        if name == 'both' and os.getenv('SCREENSHOTS'):
            for mode in ['dark', 'light']:
                expect(page.locator('html')).to_have_attribute('data-theme', mode)
                page.screenshot(path=Path(os.environ['SCREENSHOTS']) / f'{label}-{mode}.png', full_page=True)
                page.click('#themeBtn')
        if mobile and name == 'photos':
            page.set_viewport_size({'width': 320, 'height': 720})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.click('#zip')
        page.wait_for_selector('#result')
        with page.expect_download() as download:
            page.click('#download')
        with ZipFile(download.value.path()) as archive:
            images = sorted(f for f in archive.namelist() if f.endswith('.jpg'))
            clips = [f for f in archive.namelist() if f.endswith('.mp4')]
            report = archive.read('report.txt').decode()
            assert len(images) == photos and len(clips) == videos, report
            assert f'Planned files — {photos} photos, {videos} videos' in report
            if name in ('default', 'clean', 'both'):
                with Image.open(io.BytesIO(archive.read(images[0]))) as im:
                    assert (im.getpixel((4, 4))[0] > 230) == (name != 'clean')
                if name == 'both':
                    clean, = [f for f in images if f.endswith('_clean.jpg')]
                    with Image.open(io.BytesIO(archive.read(clean))) as im:
                        assert im.getpixel((4, 4))[2] > 230
            if name == 'day':
                assert images[0].startswith('2025/') and 'Excluded by date range — 10' in report
            if name == 'skip unknown':
                assert 'Excluded undated — 2' in report
            if settings.get('undated'):
                assert images[-1].startswith('Undated/')
                tags = piexif.load(archive.read(images[-1]))
                assert 306 not in tags['0th'] and 36867 not in tags['Exif']
                if videos:
                    assert archive.read(next(f for f in clips if f.startswith('Undated/'))) == movie(9000)
        page.click('#reset')
    page.set_input_files('#archives', inputs)
    page.fill('#from', '2024-01-01')
    page.fill('#to', '2023-01-01')
    expect(page.locator('#dateError')).to_be_visible()
    expect(page.locator('#zip')).to_be_disabled()
    page.select_option('#preset', 'all')
    page.fill('#from', '2019-01-01')
    page.dispatch_event('#from', 'change')
    expect(page.locator('#from')).to_have_value('2021-06-14')
    page.select_option('#preset', '2024')
    expect(page.locator('#selected')).to_have_text('No files match these options')
    expect(page.locator('#zip')).to_be_disabled()
    if not mobile:
        page.click('#reset')
        check_folder(page, inputs, extra)
    assert not requests and not errors, (requests, errors)
    print(label, 'No HTTP requests or page errors')
    browser.close()


if __name__ == '__main__':
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        check(pw.chromium.launch(executable_path=os.getenv('CHROMIUM')), False, Path(temp))
        check(pw.webkit.launch(executable_path=os.getenv('WEBKIT')), True, Path(temp))
