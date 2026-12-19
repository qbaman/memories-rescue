import {BlobReader,BlobWriter,ZipReader,ZipWriter,configure} from '@zip.js/zip.js/index-native.js'
import {match,rowsOf,table} from './history.js'
import {photo,movie} from './media.js'

configure({useWebWorkers:false})
const MiB = 1024*1024
let plan, nextBatch
const send = (type,data) => postMessage({type,data})
const fail = text => { throw new Error(text) }
async function hash(blob) {
  const digest = await crypto.subtle.digest('SHA-256',await blob.arrayBuffer())
  return Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,'0')).join('')
}

async function scan(inputs) {
  if (!self.crypto?.subtle) fail('Open the page over HTTPS or on this computer using localhost.')
  const media=[], history=[], rows=[], warnings=[]
  let recognized=false
  function add(name,size,read,part) {
    if (/(^|\/)(__MACOSX|chat_media|chat|chat_history|stories|bitmoji)\//i.test(name)) return
    if (/(^|\/)(memories[_ -]?history|saved[_ -]?memories|memories)\.(json|html?)$/i.test(name)) {
      history.push({name,size,read})
    } else if (/\.(jpe?g|png|mp4|mov)$/i.test(name)) {
      if (/(^|\/)memories\/|[-_](main|overlay)\./i.test(name)) recognized=true
      media.push({name,size,read,part})
    }
  }
  for (const file of inputs) {
    if (file.webkitRelativePath) add(file.webkitRelativePath,file.size,()=>file,0)
    else if (/\.zip$/i.test(file.name)) {
      try {
        const reader = new ZipReader(new BlobReader(file))
        for (const entry of await reader.getEntries()) {
          if (entry.encrypted) throw Error()
          if (!entry.directory) add(entry.filename,entry.uncompressedSize,
            ()=>entry.getData(new BlobWriter(),{checkSignature:true}),file)
        }
      } catch { fail('This ZIP is damaged, incomplete or encrypted. Download each part again.') }
    } else fail('Choose the ZIP files from My Data, or use the folder picker.')
  }
  if (!recognized && !history.length) fail('No Snapchat Memories found. Select all export parts together.')
  for (const html of [false,true]) {
    for (const h of history) {
      if (/\.json$/i.test(h.name)===html) continue
      if (h.size>32*MiB) fail('Large history file. Use the desktop app for this export.')
      try {
        const text = await (await h.read()).text()
        rowsOf(html ? table(text) : JSON.parse(text),rows)
      } catch { warnings.push('Some history could not be read.') }
    }
    if (rows.length) break
  }
  if (!rows.length) warnings.push('Using filename dates. A date without a time uses midnight UTC.')
  plan = match(media,rows)
  if (!plan.length) fail('No media or history entries found. Check that Export your Memories was enabled.')
  const seen = new Set(), dates=[]
  const stats = {total:plan.length,photos:0,videos:0,missing:0,duplicates:0,overlays:0,bytes:0,undated:0,warnings}
  for (const [i,item] of plan.entries()) {
    send('progress',[i+1,plan.length])
    stats[item.video?'videos':'photos']++
    if (item.date) dates.push(item.date.toISOString().slice(0,10))
    if (!item.file) { stats.missing++; item.reason='Missing media'; continue }
    if (!item.date) stats.undated++
    if (item.overlay) stats.overlays++
    stats.bytes+=item.file.size+(item.overlay?.size || 0)
    for (const source of [item.file,item.overlay]) {
      if (!source || source.hash) continue
      if (source.size>128*MiB) {
        item.reason='Over 128 MiB. Use the desktop app.'
        warnings.push(item.reason)
        break
      }
      try { source.hash=await hash(await source.read()) }
      catch { fail('A file could not be read. Check for a damaged ZIP or try a smaller export.') }
    }
    if (item.reason) continue
    const id = item.file.hash+'-'+(item.overlay?.hash || '')
    if (seen.has(id)) { stats.duplicates++; item.duplicate=true }
    else seen.add(id)
    if (!item.date) item.reason='No reliable date'
  }
  stats.range = dates.length ? dates[0]+' – '+dates.at(-1) : 'Unknown'
  stats.warnings=[...new Set(warnings)]
  send('review',stats)
}
