"""Read-only indexing and bounded media reads."""
import hashlib
import re
from collections import defaultdict
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from history import DATES, gps, key, records, references, stem, timestamp


class Cancelled(Exception):
    pass


def check(stop):
    if stop():
        raise Cancelled


@dataclass
class Source:
    path: Path
    member: ZipInfo | None
    name: str
    size: int
    digest: str = ''

    @property
    def video(self):
        return self.name.lower().endswith(('.mp4', '.mov'))


class Reader(ExitStack):
    def __init__(self):
        super().__init__()
        self.archives = {}

    def archive(self, path):
        if path not in self.archives:
            self.archives[path] = self.enter_context(ZipFile(path))
        return self.archives[path]

    def open(self, source):
        if source.member:
            return self.archive(source.path).open(source.member)
        return source.path.open('rb')

    def transfer(self, source, stop, output=None):
        digest = hashlib.sha256()
        with self.open(source) as stream:
            while True:
                check(stop)
                block = stream.read(1024 * 1024)
                if not block:
                    break
                digest.update(block)
                if output:
                    output.write(block)
        if source.digest and source.digest != digest.hexdigest():
            raise ValueError('The source changed. Scan again.')
        return digest.hexdigest()


def sources(paths, reader, stop):
    for path in paths:
        check(stop)
        if path.is_dir():
            for file in path.rglob('*'):
                check(stop)
                if file.is_file() and not file.is_symlink() and file.resolve().is_relative_to(path):
                    yield Source(file, None, file.relative_to(path).as_posix(), file.stat().st_size)
        elif path.suffix.lower() == '.zip':
            for info in reader.archive(path).infolist():
                check(stop)
                if not info.is_dir():
                    yield Source(path, info, info.filename.replace('\\', '/'), info.file_size)
        else:
            raise ValueError('Choose My Data ZIP files or an extracted export folder.')


@dataclass
class Memory:
    source: Source | None
    date: datetime | None
    video: bool
    location: tuple | None = None
    overlay: Source | None = None
    duplicate: bool = False

    @property
    def identity(self):
        return self.source.digest, self.overlay.digest if self.overlay else ''


@dataclass
class Scan:
    roots: list
    items: list
    warnings: list

    @property
    def incomplete(self):
        parts = sorted(int(match[1]) for path in self.roots
                       if (match := re.search(r'(?:part[ _-]*|[-_])(\d{1,4})\.zip$', path.name, re.I)))
        numbered = any(re.search(r'part[ _-]*\d{1,4}\.zip$', path.name, re.I) for path in self.roots)
        return bool(parts and numbered and parts[0] > 1) or any(b > a + 1 for a, b in zip(parts, parts[1:]))

    def summary(self):
        dates = [m.date.date() for m in self.items if m.date]
        videos = sum(m.video for m in self.items)
        size = sum(s.size for m in self.items for s in (m.source, m.overlay) if s)
        span = f'{min(dates)} to {max(dates)}' if dates else 'Unknown dates'
        return [
            ('Memories', len(self.items)), ('Photos', len(self.items) - videos),
            ('Videos', videos), ('Media size', f'{size:,} bytes'),
            ('Duplicates', sum(m.duplicate for m in self.items)),
            ('Overlay pairs', sum(bool(m.overlay) for m in self.items)),
            ('Missing media', sum(not m.source for m in self.items)),
            ('Unknown date', len(self.items) - len(dates)), ('Dates · UTC', span)
        ]


def scan(inputs, progress=lambda *args: None, stop=lambda: False):
    inputs = list(inputs)
    if any(str(p).replace(chr(92), '/').startswith('//') for p in inputs):
        raise ValueError('Choose a local export, outside network shares.')
    roots = list(dict.fromkeys(Path(p).resolve() for p in inputs))
    media, histories, warnings = [], [], []
    overlays = defaultdict(list)
    recognized = False
    with Reader() as reader:
        for source in sources(roots, reader, stop):
            path = Path(source.name.lower())
            in_library = any(key(p) in ('memories', 'savedmemories', 'memoriesmedia')
                             for p in path.parts[:-1])
            if path.name == 'index.html':
                with reader.open(source) as stream:
                    recognized |= b'snapchat' in stream.read(65536).lower()
            if key(path.stem) in ('memorieshistory', 'savedmemories', 'memories') and path.suffix in ('.json', '.html', '.htm'):
                histories.append(source)
            elif path.suffix in ('.jpg', '.jpeg', '.png', '.mp4', '.mov'):
                if any(key(p) in ('chatmedia', 'chat', 'chathistory', 'stories', 'bitmoji') for p in path.parts[:-1]):
                    continue
                paired = re.search(r'[-_](main|overlay)$', path.stem)
                recognized |= bool(in_library or paired or
                                   (source.member is None and key(source.path.parent.name) == 'memories') or
                                   (timestamp(path.stem) and any('mydata' in key(p) or 'snapchat' in key(p)
                                                                  for p in (source.path.stem, path.stem))))
                if paired and paired[1] == 'overlay':
                    overlays[stem(path.name)].append(source)
                else:
                    media.append((source, in_library))
        rows = []
        for html in (False, True):
            for source in histories:
                check(stop)
                if source.name.lower().endswith('.json') == html:
                    continue
                if source.size > 64 * 1024**2:
                    raise ValueError('History exceeds 64 MB. Try a smaller date range.')
                try:
                    with reader.open(source) as stream:
                        rows.extend(list(records(stream.read(), html)))
                except (ValueError, RecursionError):
                    warnings.append('Unreadable history. Check the dates before importing.')
            if rows:
                break
        if not histories and not recognized:
            raise ValueError('No Snapchat Memories found. Choose all My Data ZIP parts or the export folder.')
        if not rows:
            warnings.append('No readable history. Using filename dates where available.')
        items = match(media, rows, overlays, warnings)
        if any(item.source and item.date and item.date.time() == datetime.min.time()
               for item in items):
            warnings.append('Dates without a time use midnight UTC.')
        if not items:
            raise ValueError('No Memories found. Request an export with “Export your Memories” enabled.')
        for i, item in enumerate(items, 1):
            check(stop)
            for src in (item.source, item.overlay):
                if src and not src.digest:
                    src.digest = reader.transfer(src, stop)
            progress('Checking files', i, len(items))
    items.sort(key=lambda m: m.date.timestamp() if m.date else float('inf'))
    seen = set()
    for item in items:
        if item.source:
            identity = item.identity
            item.duplicate = identity in seen
            seen.add(identity)
    return Scan(roots, items, warnings)


def match(media, rows, overlays, warnings):
    by_name, by_time = defaultdict(list), defaultdict(list)
    library = any(flag for _, flag in media)
    for src, _ in media:
        name = stem(Path(src.name).name)
        by_name[name].append(src)
        date = timestamp(name)
        if date:
            by_time[date, src.video].append(src)
        for uid in re.findall(r'[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}', name):
            if uid != name:
                by_name[uid].append(src)

    used, items, assigned = set(), [], {}
    for row in rows:
        date = next((dt for k in DATES if row.get(k) and (dt := timestamp(row[k]))), None)
        kind = str(row.get('mediatype', row.get('type', ''))).lower()
        video = 'video' in kind or 'mp4' in kind
        names = list(references(row))
        candidates = next((by_name[n] for n in names if n in by_name), [])
        if video or kind in ('photo', 'image', 'jpg', 'jpeg', 'png'):
            candidates = [s for s in candidates if s.video == video]
        if not candidates and date:
            possible = by_time[date, video]
            if len(possible) == 1 and id(possible[0]) not in used:
                candidates = possible
        src = next((s for s in candidates if id(s) not in used), None)
        if candidates and not src:
            src = candidates[0]
        if src:
            used.add(id(src))
            date = date or timestamp(stem(Path(src.name).name))
            video = src.video
            assigned[stem(Path(src.name).name)] = (date, gps(row))
        items.append(Memory(src, date, video, gps(row)))

    for src, inside in media:
        name = stem(Path(src.name).name)
        if id(src) in used:
            continue
        if library and not inside and name not in assigned:
            continue
        date, location = assigned.get(name, (timestamp(name), None))
        items.append(Memory(src, date, src.video, location))

    for item in items:
        if not item.source:
            continue
        src = item.source
        options = overlays.get(stem(Path(src.name).name), [])
        if options:
            item.overlay = next((o for o in options if o.path.parent == src.path.parent
                                 and o.path == src.path and Path(o.name).parent == Path(src.name).parent), options[0])
            if src.video and 'Video overlays are kept separate in the export only.' not in warnings:
                warnings.append('Video overlays are kept separate in the export only.')
    return items
