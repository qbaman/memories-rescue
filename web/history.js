const key = text => text.toLowerCase().replace(/[^a-z0-9]/g, '')
export const stem = path => path.split(/[\\/]/).pop().toLowerCase()
  .replace(/\.(jpe?g|png|mp4|mov)$/, '').replace(/[-_](main|overlay)$/, '')

export function dateOf(value) {
  const s = String(value).trim()
  const match = s.match(/((?:19|20)\d\d)[-_]?(\d\d)[-_]?(\d\d)(?:[ T_-]?(\d\d)[:_-]?(\d\d)[:_-]?(\d\d))?/)
  if (!match) {
    const epoch = s.match(/(?:^|\D)(1\d{12}|1\d{9})(?!\d)/)?.[1]
    return epoch ? new Date(Number(epoch.padEnd(13, '0'))) : null
  }
  const [, y, m, d, h='00', min='00', sec='00'] = match
  const zone = s.match(/[ T]\d\d:\d\d:\d\d(?:\.\d+)?([+-]\d\d:\d\d)$/)?.[1] || 'Z'
  const date = new Date(y+'-'+m+'-'+d+'T'+h+':'+min+':'+sec+zone)
  return Number.isFinite(+date) ? date : null
}

function locationOf(row) {
  const place = row.location ?? row.gps ?? row
  const coords = typeof place === 'object'
    ? [place.latitude ?? place.Latitude ?? place.lat, place.longitude ?? place.Longitude ?? place.lon ?? place.lng]
    : String(place).match(/[+-]?\d+(?:\.\d+)?/g)
  if (coords?.length === 2 && Math.abs(coords[0]) <= 90 && Math.abs(coords[1]) <= 180)
    return coords.map(Number)
}

export function rowsOf(obj, rows) {
  if (Array.isArray(obj)) return obj.forEach(x => rowsOf(x, rows))
  if (!obj || typeof obj !== 'object') return
  const r = Object.fromEntries(Object.entries(obj).map(([k,v]) => [key(k),v]))
  const date = dateOf(r.date ?? r.datetime ?? r.createdat ?? r.timestamp ?? r.datetaken ?? r.creationtime)
  const names = []
  for (const val of [r.filename,r.file,r.mediapath,r.mediafilename,r.mediaid,r.snapid,r.id,
                     r.downloadlink,r.mediadownloadurl,r.downloadurl,r.link,r.url]) {
    if (!val) continue
    try {
      const url = new URL(String(val), 'https://local.invalid/')
      for (const [k,v] of url.searchParams)
        if (/^(id|mid|mediaid|snapid|filename|file)$/.test(key(k))) names.push(stem(v))
      names.push(stem(decodeURIComponent(url.pathname)))
    } catch { names.push(stem(String(val))) }
  }
  if (date || names.length || r.mediatype)
    rows.push({date,names,gps:locationOf(r), video:/video|mp4/i.test(r.mediatype ?? r.type)})
  else Object.values(obj).forEach(x => rowsOf(x,rows))
}

// Read inert table text. Never attach export markup to a document.
export function table(text) {
  const rows = []
  for (const [tr] of text.matchAll(/<tr\b[^>]*>[\s\S]*?<\/tr>/gi)) {
    const cells = [...tr.matchAll(/<td\b[^>]*>([\s\S]*?)<\/td>/gi)].map(m => m[1].replace(/<[^>]*>/g,'').trim())
    if (cells.length) rows.push({date:cells[0],mediaType:cells[1],location:cells[2],
      link:tr.match(/href=["']([^"']+)/i)?.[1].replaceAll('&amp;', '&')})
  }
  return rows
}

export function match(files, rows) {
  const index = new Map(), times = new Map(), used = new Set(), layers = new Map()
  function add(map,k,f) {
    if (!map.has(k)) map.set(k,[])
    map.get(k).push(f)
  }
  for (const f of files) {
    f.id = stem(f.name)
    if (/[-_]overlay\.png$/i.test(f.name)) { add(layers,f.id,f); continue }
    f.video = /\.(mov|mp4)$/i.test(f.name)
    f.date = dateOf(f.id)
    add(index, f.id, f)
    const uuid = f.id.match(/[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}/)?.[0]
    if (uuid && uuid !== f.id) add(index,uuid,f)
    if (f.date) add(times,+f.date+'-'+f.video,f)
  }
  const items = []
  function attach(row,file) {
    if (file) used.add(file)
    const options = layers.get(file?.id) || []
    const overlay = options.find(o=>o.part === file.part) || options[0]
    items.push({file,date:row.date || file?.date,gps:row.gps,video:file?.video ?? row.video,overlay})
  }
  for (const row of rows) {
    const options = row.names.map(n=>index.get(n)).find(Boolean) || []
    const same = times.get(+row.date+'-'+row.video) || []
    attach(row,options.find(f=>!used.has(f)) || options[0] ||
      (same.length === 1 && !used.has(same[0]) ? same[0] : undefined))
  }
  for (const group of index.values()) for (const f of group) if (!used.has(f)) attach({},f)
  return items.sort((a,b)=>(a.date?.getTime() ?? Infinity)-(b.date?.getTime() ?? Infinity))
}
