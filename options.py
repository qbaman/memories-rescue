"""Plan the output once per preview or restore, without reading media again."""
from collections import Counter
from dataclasses import dataclass
from datetime import date

CAPTIONS = ('With captions', 'Clean photos only', 'Both')
MEDIA = ('Photos + videos', 'Photos only', 'Videos only')


@dataclass(frozen=True)
class Options:
    captions: str = CAPTIONS[0]
    media: str = MEDIA[0]
    start: date | None = None
    end: date | None = None
    duplicates: bool = False
    undated: bool = False


def select(plan, options):
    if options.start and options.end and options.start > options.end:
        raise ValueError('From must be on or before To.')
    seen, reasons, counts = set(), [], Counter()
    for item in plan.items:
        reason = None
        day = item.date.date() if item.date else None
        if not item.source:
            reason = 'missing'
        elif options.media not in (MEDIA[0], MEDIA[2 if item.video else 1]):
            reason = 'media'
        elif day and ((options.start and day < options.start) or (options.end and day > options.end)):
            reason = 'date'
        elif not options.duplicates and item.identity in seen:
            reason = 'duplicates'
        elif not day and not options.undated:
            reason = 'undated'
        reasons.append(reason)
        if reason:
            counts[reason] += 1
            continue
        seen.add(item.identity)
        counts['bytes'] += item.source.size
        counts['videos' if item.video else 'photos'] += 1
        if not item.video and item.overlay and options.captions != 'Clean photos only':
            counts['bytes'] += item.overlay.size
            if options.captions == 'Both':
                counts['photos'] += 1
                counts['clean'] += 1
                counts['bytes'] += item.source.size
    return reasons, counts


def describe(options, counts):
    return [
        'Restore options',
        'Captions — ' + options.captions + (' (extra copies use _clean)' if options.captions == 'Both' else ''),
        'Media — ' + options.media,
        f'Dates — {options.start or "earliest"} to {options.end or "latest"} inclusive (UTC)',
        'Keep duplicates — ' + ('yes' if options.duplicates else 'no'),
        'Include undated items — ' + ('yes (Undated/)' if options.undated else 'no'),
        f"Planned files — {counts['photos']} photos, {counts['videos']} videos",
        *[f"Excluded by {label} — {counts[key]}" for key, label in
          [('media', 'media type'), ('date', 'date range'), ('undated', 'unknown date'),
           ('duplicates', 'duplicate removal'), ('missing', 'missing media')]], ''
    ]
