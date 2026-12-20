// The scan is sorted oldest first. Deduplicate within the chosen range so a
// matching copy outside it cannot suppress the only copy the user selected.
export function select(plan, options) {
  const {captions,media,from,to,duplicates,undated}=options
  const excluded={missing:0,unsupported:0,media:0,date:0,undated:0,duplicates:0}
  const counts={photos:0,videos:0,clean:0,bytes:0,excluded}
  const seen=new Set()
  const reasons=plan.map(item=>{
    let reason
    if (!item.file) reason='missing'
    else if (item.reason) reason='unsupported'
    else if (media!=='all' && media!==(item.video?'videos':'photos')) reason='media'
    else if (item.day && (item.day<from || item.day>to)) reason='date'
    else if (!duplicates && seen.has(item.identity)) reason='duplicates'
    else if (!item.day && !undated) reason='undated'
    if (reason) {
      excluded[reason]++
      return reason
    }
    seen.add(item.identity)
    counts.bytes+=item.file.size
    if (item.video) counts.videos++
    else {
      counts.photos++
      if (item.overlay && captions!=='clean') {
        counts.bytes+=item.overlay.size
        if (captions==='both') {
          counts.photos++
          counts.clean++
          counts.bytes+=item.file.size
        }
      }
    }
    return null
  })
  return {counts,reasons}
}

export function describe(options,counts) {
  const {captions,media,from,to,duplicates,undated}=options
  const e=counts.excluded
  return [
    'Restore options',
    'Captions — '+({merged:'With captions',clean:'Clean photos only',both:'Both (additional photos end in _clean.jpg)'})[captions],
    'Media — '+({all:'Photos + videos',photos:'Photos only',videos:'Videos only'})[media],
    'Dates — '+(from ? from+' to '+to+' inclusive (UTC)' : 'No dated entries'),
    'Keep duplicates — '+(duplicates?'yes':'no'),
    'Include undated items — '+(undated?'yes (Undated/)':'no'),
    'Planned files — '+counts.photos+' photos, '+counts.videos+' videos',
    'Excluded by media type — '+e.media,
    'Excluded by date range — '+e.date,
    'Excluded undated — '+e.undated,
    'Excluded duplicates — '+e.duplicates,
    'Missing media — '+e.missing,
    'Unsupported — '+e.unsupported
  ]
}
