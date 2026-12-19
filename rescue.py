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
    root = Path(destination).resolve()
    if any(p.is_dir() and root.is_relative_to(p) for p in plan.roots):
        raise ValueError('Choose an output folder outside your extracted export.')
    root.mkdir(parents=True, exist_ok=True)
    if (root / '.rescue.sqlite').is_symlink():
        raise ValueError('Choose a folder without a linked progress database.')
    return root


def publish(reader, db, root, temp, item, overlay, clean, stop):
    date = item.date
    src = item.source
    identity = (src.digest, date.isoformat(), item.location, overlay.digest if overlay else '', clean)
    token = hashlib.sha256(repr(identity).encode()).hexdigest()
    folder = root / date.strftime('%Y/%Y-%m')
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
        video(staged, item)
    else:
        layer = None
        if overlay:
            layer = temp / 'overlay.png'
            with layer.open('wb') as stream:
                reader.transfer(overlay, stop, stream)
        photo(staged, item, layer)
    check(stop)
    os.utime(staged, (date.timestamp(), date.timestamp()))
    size = staged.stat().st_size
    base = date.strftime('%Y-%m-%d_%H%M%S') + ('_clean' if clean else '')
    index = 0
    while True:
        name = base + (f'_{index:02}' if index else '') + extension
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
