"""Read local history records without following any links."""
import json
import re
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import parse_qsl, unquote, urlsplit


def key(value):
    return re.sub('[^a-z0-9]', '', str(value).lower())


def timestamp(value):
    text = str(value).strip().replace(' UTC', '+00:00')
    try:
        if re.fullmatch(r'\d{10}|\d{13}', text):
            return datetime.fromtimestamp(int(text) / (1000 if len(text) == 13 else 1), UTC)
        dt = datetime.fromisoformat(text)
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    except (ValueError, OverflowError, OSError):
        pass
    match = re.search(r'((?:19|20)\d\d)[_-]?(\d\d)[_-]?(\d\d)[ T_-]?(\d\d)[:_-]?(\d\d)[:_-]?(\d\d)', text)
    try:
        if match:
            return datetime(*map(int, match.groups()), tzinfo=UTC)
        epoch = re.search(r'(?<!\d)(1\d{12}|1\d{9})(?!\d)', text)
        if epoch:
            return timestamp(epoch[1])
        day = re.match(r'((?:19|20)\d\d)[_-](\d\d)[_-](\d\d)(?:[_-]|$)', text)
        if day:
            return datetime(*map(int, day.groups()), tzinfo=UTC)
    except ValueError:
        pass


def gps(row):
    place = row.get('location', row.get('gps', row))
    try:
        if isinstance(place, dict):
            values = {key(k): v for k, v in place.items()}
            lat = float(values.get('latitude', values.get('lat')))
            lon = float(values.get('longitude', values.get('lon', values.get('lng'))))
        else:
            lat, lon = map(float, re.findall(r'[+-]?\d+(?:\.\d+)?', str(place)))
        if abs(lat) <= 90 and abs(lon) <= 180:
            return lat, lon
    except (ValueError, TypeError):
        pass


def stem(name):
    base = PurePosixPath(unquote(name).replace('\\', '/')).name.lower()
    return re.sub(r'[-_](main|overlay)$', '', re.sub(r'\.(jpe?g|png|mp4|mov)$', '', base))


def references(row):
    for field in ('filename', 'file', 'mediapath', 'mediafilename', 'mediaid', 'snapid',
                  'id', 'downloadlink', 'mediadownloadurl', 'downloadurl', 'url', 'link'):
        if not row.get(field):
            continue
        try:
            url = urlsplit(str(row[field]))
            for k, value in parse_qsl(url.query):
                if key(k) in ('id', 'mid', 'mediaid', 'filename', 'snapid', 'file'):
                    yield stem(value)
            if url.path:
                yield stem(url.path)
        except ValueError:
            continue


class Table(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.headers = []
        self.cell = None
        self.cells = []
        self.link = ''

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.cells, self.link = [], ''
        elif tag in ('td', 'th'):
            self.cell = ''
        elif tag == 'a':
            self.link = dict(attrs).get('href')

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None:
            self.cells.append(self.cell.strip())
            self.cell = None
        if tag == 'tr' and self.cells:
            if any(key(c) in ('date', 'datetime', 'timestamp') for c in self.cells):
                self.headers = list(map(key, self.cells))
            else:
                row = dict(zip(self.headers or ['date', 'mediatype', 'location'], self.cells))
                if self.link:
                    row['link'] = self.link
                self.rows.append(row)


DATES = ('date', 'datetime', 'timestamp', 'createdat', 'creationtime', 'datetaken', 'created')


def records(data, html=False):
    if html:
        table = Table()
        table.feed(data.decode('utf-8-sig'))
        yield from table.rows
        return

    def walk(obj):
        if isinstance(obj, list):
            for item in obj:
                yield from walk(item)
        elif isinstance(obj, dict):
            row = {key(k): v for k, v in obj.items()}
            if any(k in row for k in (*DATES, 'filename', 'mediatype', 'downloadlink')):
                yield row
            else:
                for child in obj.values():
                    yield from walk(child)

    yield from walk(json.loads(data))
