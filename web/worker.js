import {BlobReader,BlobWriter,ZipReader,ZipWriter,configure} from '@zip.js/zip.js/index-native.js'
import {select,describe} from './selection.js'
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
    item.day=item.date?.toISOString().slice(0,10)
    if (item.day) dates.push(item.day)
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
    item.identity=id
    if (seen.has(id)) stats.duplicates++
    else seen.add(id)
  }
  // Some exports contain no history. Look for gaps in numbered ZIP parts too.
  const parts=inputs.map(f=>f.name.match(/(?:part[ _-]*|[-_])(\d{1,4})\.zip$/i)?.[1])
  const numbers=parts.filter(Boolean).map(Number).sort((a,b)=>a-b)
  const numbered=inputs.some(f=>/part[ _-]*\d{1,4}\.zip$/i.test(f.name))
  stats.incomplete=(numbered && numbers[0]>1) || numbers.some((n,i)=>i && n>numbers[i-1]+1)
  stats.first=dates[0] || ''
  stats.last=dates.at(-1) || ''
  stats.years=[...new Set(dates.map(d=>d.slice(0,4)))].reverse()
  stats.range = dates.length ? dates[0]+' – '+dates.at(-1) : 'Unknown'
  stats.warnings=[...new Set(warnings)]
  send('review',stats)
}

async function save(root,path,blob,reserved) {
  const names=path.split('/'), file=names.pop()
  for (const dir of names) root=await root.getDirectoryHandle(dir,{create:true})
  const digest=await hash(blob)
  for (let i=0;;i++) {
    const name=i ? file.replace(/(\.\w+)$/,'_'+String(i).padStart(2,'0')+'$1') : file
    const full=names.concat(name).join('/')
    if (reserved.has(full)) continue
    try {
      const old=await (await root.getFileHandle(name)).getFile()
      if (old.size===blob.size && await hash(old)===digest) {
        reserved.add(full)
        return false
      }
    } catch (error) {
      if (error.name!=='NotFoundError') throw error
      const handle=await root.getFileHandle(name,{create:true})
      const writer=await handle.createWritable()
      await writer.write(blob)
      await writer.close()
      reserved.add(full)
      return true
    }
  }
}

async function restore({folder,options}) {
  const {counts,reasons}=select(plan,options)
  const notes=[], used=new Set(), reserved=new Set()
  const stats={processed:0,duplicates:0,skipped:0,merged:0,bytes:0,clean:0}
  let zip, size=0, batch=0
  async function flush(last) {
    const blob=await zip.close()
    send('batch',{blob,number:++batch,last})
    zip=null
    size=0
    if (!last) await new Promise(resolve=>{ nextBatch=resolve })
  }
  async function write(path,blob,date) {
    if (folder) return save(folder,path,blob,reserved)
    if (zip && size+blob.size>48*MiB) await flush(false)
    zip ??= new ZipWriter(new BlobWriter('application/zip'),{level:0})
    await zip.add(path,new BlobReader(blob),date ? {lastModDate:date,level:0} : {level:0})
    size+=blob.size
    return true
  }
  for (const [i,item] of plan.entries()) {
    send('progress',[i+1,plan.length])
    const {file,date,video}=item
    const overlay=!video && options.captions!=='clean' ? item.overlay : null
    if (reasons[i]==='duplicates') { stats.duplicates++; continue }
    const skip=why=>{
      stats.skipped++
      notes.push((file?.name || 'History entry '+(i+1))+' — '+why)
    }
    if (item.reason) { skip(item.reason); continue }
    if (reasons[i]==='undated') { skip('No reliable date'); continue }
    if (reasons[i]) { stats.skipped++; continue }
    const iso=date?.toISOString()
    const base=!date ? 'Undated/memory_'+String(i+1).padStart(6,'0') : iso.slice(0,4)+'/'+iso.slice(0,7)+'/'+iso.slice(0,10)+'_'+iso.slice(11,19).replaceAll(':','')
    const ext=video ? file.name.slice(-4).toLowerCase() : '.jpg'
    let blob,clean
    try {
      const src=await file.read()
      if (video) blob=date ? await movie(src,date) : src
      else {
        blob=await photo(src,item,overlay && await overlay.read())
        if (options.captions==='both' && overlay) clean=await photo(src,item)
      }
    } catch { skip('Unable to restore this media or overlay. Try the desktop app.'); continue }
    let path=base+ext
    for (let n=1;used.has(path);n++) path=base+'_'+String(n).padStart(2,'0')+ext
    used.add(path)
    if (clean) {
      if (await write(path.slice(0,-4)+'_clean.jpg',clean,date)) stats.clean++
      stats.bytes+=clean.size
    }
    if (await write(path,blob,date)) {
      stats.processed++
      if (overlay && !video) stats.merged++
    } else skip('Already restored')
    stats.bytes+=blob.size
  }
  const report=['Memories Rescue',...Object.entries(stats).map(([k,v])=>k+' '+v),
    folder?'Selected folder':'Memories ZIP downloads','',...describe(options,counts),'',...notes].join('\n')
  await write('report.txt',new Blob([report],{type:'text/plain'}),new Date())
  if (zip) await flush(true)
  send('done',stats)
}

onmessage=async ({data})=>{
  try {
    if (data.files) await scan(data.files)
    else if (data.preview) send('selection',{id:data.id,...select(plan,data.preview).counts})
    else if (data.next) nextBatch?.()
    else await restore(data)
  } catch(error) {
    send('error',data.files && error.constructor===Error ? error.message :
      'Could not finish. Check available storage and folder permissions, or try the desktop app.')
  }
}
