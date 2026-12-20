"""Publish complete files and checkpoint each one locally."""
import errno
import hashlib
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, LargeZipFile

from PIL import Image

from options import Options, describe, select
from media import photo, video
from scan import Cancelled, Reader, check


def friendly(error):
    if isinstance(error, (BadZipFile, LargeZipFile, EOFError)):
        return 'This ZIP is damaged or incomplete. Download every part again.'
    if isinstance(error, (RuntimeError, NotImplementedError)):
        return 'Cannot open this export. Check for encrypted ZIPs or unsupported compression.'
    if isinstance(error, PermissionError):
        return 'Access denied. Check the export and choose a writable local output folder.'
    if isinstance(error, FileNotFoundError):
        return 'A file moved or is missing. Select the export again.'
    if isinstance(error, OSError) and error.errno == errno.ENOSPC or 'disk is full' in str(error):
        return 'Disk full. Free up space and run again in the same folder.'
    if isinstance(error, sqlite3.Error):
        return 'Cannot update the progress database. Check folder permissions and free space.'
    if isinstance(error, ValueError):
        return str(error)[:180]
    return 'Could not read or write the file. Check the export, available space and permissions.'


def output_path(plan, destination):
    if str(destination).replace(chr(92), '/').startswith('//'):
        raise ValueError('Choose a local output folder, outside network shares.')
    root = Path(destination).resolve()
    if any(p.is_dir() and root.is_relative_to(p) for p in plan.roots):
        raise ValueError('Choose an output folder outside your extracted export.')
    root.mkdir(parents=True, exist_ok=True)
    if (root / '.rescue.sqlite').is_symlink():
        raise ValueError('Choose a folder without a linked progress database.')
    return root


def publish(reader, db, root, temp, occurrences, item, overlay, clean, stop):
    date = item.date
    src = item.source
    identity = (src.digest, date.isoformat() if date else None, item.location, overlay.digest if overlay else '', clean)
    # Preserve existing first-copy checkpoints across upgrades and retries.
    number = occurrences.get(identity, 0)
    occurrences[identity] = number + 1
    if number:
        identity += (number,)
    token = hashlib.sha256(repr(identity).encode()).hexdigest()
    folder = root / (date.strftime('%Y/%Y-%m') if date else 'Undated')
    if folder.resolve() != folder:
        raise ValueError('Choose an output folder without linked subfolders.')
    folder.mkdir(parents=True, exist_ok=True)
    previous = db.execute('SELECT name, size FROM files WHERE token=?', (token,)).fetchone()
    if previous:
        name, size = previous
        existing = folder / name
        if existing.parent == folder and existing.is_file() and existing.stat().st_size == size:
            return False, size

    extension = Path(src.name).suffix.lower() if item.video else '.jpg'
    staged = temp / ('media' + extension)
    with staged.open('wb') as stream:
        reader.transfer(src, stop, stream)
    if item.video:
        if date:
            video(staged, item)
    else:
        layer = None
        if overlay:
            layer = temp / 'overlay.png'
            with layer.open('wb') as stream:
                reader.transfer(overlay, stop, stream)
        photo(staged, item, layer)
    check(stop)
    if date:
        os.utime(staged, (date.timestamp(), date.timestamp()))
    size = staged.stat().st_size
    base = date.strftime('%Y-%m-%d_%H%M%S') if date else 'memory_' + src.digest[:12]
    index = 0
    while True:
        name = base + (f'_{index:02}' if index else '') + ('_clean' if clean else '') + extension
        target = folder / name
        if not target.exists():
            # Checkpoint first so a process exit after publication can resume.
            with db:
                db.execute('INSERT OR REPLACE INTO files VALUES (?,?,?)', (token, name, size))
            try:
                if os.name == 'nt':
                    staged.rename(target)
                else:
                    os.link(staged, target)
                    staged.unlink()
                return True, size
            except FileExistsError:
                pass
        index += 1


def process(plan, destination, keep=False, progress=lambda *args: None, stop=lambda: False):
    options = keep if isinstance(keep, Options) else Options(captions='Both' if keep else 'With captions')
    reasons, planned = select(plan, options)
    occurrences = {}
    root = output_path(plan, destination)
    counts = dict(processed=0, skipped=0, duplicates=0, merged=0, clean=0, bytes=0)
    notes = describe(options, planned) + plan.warnings
    total = len(plan.items)
    status = 'Complete'
    with closing(sqlite3.connect(root / '.rescue.sqlite')) as db, Reader() as reader, TemporaryDirectory(dir=root) as work:
        db.execute('CREATE TABLE IF NOT EXISTS files(token TEXT PRIMARY KEY, name TEXT, size INTEGER)')
        for i, item in enumerate(plan.items, 1):
            label = Path(item.source.name).name if item.source else f'History entry {i}'
            try:
                check(stop)
                reason = reasons[i - 1]
                if reason == 'duplicates':
                    counts['duplicates'] += 1
                elif not item.source:
                    raise ValueError('Missing media. Check for another ZIP part.')
                elif reason == 'undated':
                    raise ValueError('No reliable date in history or filename.')
                elif reason:
                    counts['skipped'] += 1
                else:
                    overlay = None if item.video or options.captions == 'Clean photos only' else item.overlay
                    args = reader, db, root, Path(work), occurrences, item
                    if options.captions == 'Both' and overlay:
                        created, size = publish(*args, None, True, stop)
                        counts['clean'] += created
                        counts['bytes'] += size
                    created, size = publish(*args, overlay, False, stop)
                    counts['bytes'] += size
                    if created:
                        counts['processed'] += 1
                        counts['merged'] += bool(overlay)
                    else:
                        raise ValueError('Already processed.')
            except Cancelled:
                status = 'Cancelled'
                counts['skipped'] += total - i + 1
                notes.append(f'{total-i+1} remaining entries skipped after cancellation.')
                break
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError, BadZipFile) as error:
                if isinstance(error, OSError) and error.errno in (errno.ENOSPC, errno.EACCES, errno.EROFS):
                    raise
                counts['skipped'] += 1
                notes.append(f'{label} — {friendly(error)}')
            progress('Restoring', i, total)
    summary = (f"{status}  ·  {total:,} Memories\n"
               f"Processed {counts['processed']:,}    Skipped {counts['skipped']:,}    "
               f"Duplicates removed {counts['duplicates']:,}\n"
               f"Overlays merged {counts['merged']:,}    Clean copies added {counts['clean']:,}\n"
               f"Output {counts['bytes']:,} bytes\n{root}")
    index = 0
    while True:
        report = root / (f'report-{index}.txt' if index else 'report.txt')
        try:
            with report.open('x', encoding='utf-8') as stream:
                stream.write('\n'.join([summary, '', *notes]))
            break
        except FileExistsError:
            index += 1
    return counts, summary, notes, report
