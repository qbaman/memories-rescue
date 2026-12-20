const el=id=>document.getElementById(id)
const visible=(id,show)=>{ el(id).hidden=!show }
const text=(id,value)=>{ el(id).textContent=value }
const size=n=>n>=1024**3 ? (n/1024**3).toFixed(2)+' GB' : n<1048576 ? Math.ceil(n/1024)+' KB' : (n/1048576).toFixed(1)+' MB'
const source=URL.createObjectURL(new Blob([WORKER_SOURCE],{type:'text/javascript'}))
let worker,url,folderName

for (const button of document.querySelectorAll('[data-guide]')) {
  const dialog=el(button.dataset.guide)
  button.onclick=()=>dialog.showModal()
  const close=document.createElement('button')
  close.className='primary'
  close.textContent='Got it'
  close.onclick=()=>dialog.close()
  dialog.append(close)
}

function screen(name) {
  document.body.classList.toggle('reviewing',name==='review')
  document.body.classList.toggle('active',name!=='start')
  for (const id of ['start','work','review','result','batch']) visible(id,id===name)
  visible('reset',name!=='start')
  text('reset',name==='work'?'Cancel':'Start over')
}
function reset(message='') {
  worker?.terminate()
  worker=null
  if (url) URL.revokeObjectURL(url)
  url=folderName=null
  text('error',message)
  el('archives').value=el('directory').value=''
  selection=null
  requestId++
  screen('start')
}
function busy(phase) {
  screen('work')
  text('phase',phase)
  el('bar').removeAttribute('value')
  text('count','Keep this tab open.')
}
function stats(id,values) {
  el(id).replaceChildren()
  for (const [label,value] of Object.entries(values)) {
    const cell=document.createElement('div')
    cell.className='cell'
    const number=document.createElement('b')
    number.textContent=value
    cell.append(number,label)
    el(id).append(cell)
  }
}
let requestId=0, selection
function enableRestore(enabled) {
  el('direct').disabled=el('zip').disabled=!enabled
}

function configureReview(d) {
  el('options').reset()
  const preset=el('preset')
  preset.replaceChildren(new Option('All time','all'))
  const lastYear=String(new Date().getUTCFullYear()-1)
  for (const year of d.years) {
    preset.add(new Option(year===lastYear?'Last year ('+year+')':year,year))
  }
  const custom=new Option('Custom','custom')
  custom.disabled=true
  preset.add(custom)
  preset.disabled=!d.first
  for (const id of ['from','to']) {
    const input=el(id)
    input.min=d.first
    input.max=d.last
    input.value=id==='from'?d.first:d.last
    input.disabled=!d.first
  }
  el('duplicates').disabled=!d.duplicates
  el('undated').disabled=!d.undated
  visible('missingParts',d.missing>0 || d.incomplete)
  const missing=d.missing ? d.missing.toLocaleString()+' missing '+(d.missing===1?'file':'files')+' in the full export. ' : ''
  text('missingText',missing+'Start over and select every ZIP together, or continue with the available files.')
  text('warnings',d.warnings.join(' '))
  preview()
}

function preview() {
  const id=++requestId
  enableRestore(false)
  selection=null
  const from=el('from'),to=el('to')
  const invalid=!from.disabled && (!from.value || !to.value || from.value>to.value)
  text('dateError',invalid?'Choose both dates. From must be on or before To.':'')
  for (const field of [from,to]) field.setAttribute('aria-invalid',String(invalid))
  if (invalid) {
    text('selected','Check the date range')
    text('excluded','')
    return
  }
  const media=el('media').value
  el('captions').disabled=media==='videos'
  selection={captions:el('captions').value,media,from:from.value,to:to.value,
    duplicates:el('duplicates').checked,undated:el('undated').checked}
  worker.postMessage({preview:selection,id})
}

function updateEstimate(d) {
  if (d.id!==requestId) return
  const e=d.excluded
  const photos=d.photos+' '+(d.photos===1?'photo':'photos')
  const videos=d.videos+' '+(d.videos===1?'video':'videos')
  text('selected',d.photos+d.videos ? photos+' · '+videos+' · about '+size(d.bytes) : 'No files match these options')
  const extras=d.clean ? 'Includes '+d.clean+' extra clean '+(d.clean===1?'copy. ':'copies. ') : ''
  text('excluded',extras+'Excluded by media type '+e.media+' · date range '+e.date+
    ' · undated '+e.undated+' · duplicates '+e.duplicates+' · missing '+e.missing+
    (e.unsupported?' · unsupported '+e.unsupported:''))
  enableRestore(d.photos+d.videos>0)
}

el('options').onsubmit=event=>event.preventDefault()
el('options').oninput=event=>{
  const target=event.target
  if (target.type==='date') {
    el('preset').value='custom'
    // Allow keyboard entry of a partial year before clamping on change.
    if (target.validity.rangeOverflow || target.validity.rangeUnderflow) {
      enableRestore(false)
      requestId++
      return
    }
  }
  if (target.id!=='preset') preview()
}
el('options').onchange=event=>{
  const target=event.target
  const from=el('from'), to=el('to')
  if (target.id==='preset') {
    const year=target.value
    from.value=year==='all'?from.min:year+'-01-01'
    to.value=year==='all'?to.max:year+'-12-31'
  } else if (target.type==='date') el('preset').value='custom'
  else return
  for (const input of [from,to]) {
    if (input.validity.rangeUnderflow) input.value=input.min
    if (input.validity.rangeOverflow) input.value=input.max
  }
  preview()
}

function receive({data:{type,data:d}}) {
  if (type==='error') return reset(d)
  if (type==='selection') return updateEstimate(d)
  if (type==='progress') {
    el('bar').max=d[1]
    el('bar').value=d[0]
    text('count',d[0]+' of '+d[1]+' Memories')
  } else if (type==='review') {
    screen('review')
    stats('stats',{Memories:d.total,Photos:d.photos,Videos:d.videos,Duplicates:d.duplicates,
      Overlays:d.overlays,Missing:d.missing})
    text('range',d.range+' UTC · '+size(d.bytes))
    configureReview(d)
    el('reviewTitle').focus({preventScroll:true})
    window.scrollTo(0,0)
    visible('direct',!!window.showDirectoryPicker)
    el('zip').className=window.showDirectoryPicker?'':'primary'
  } else if (type==='batch') {
    screen('batch')
    url=URL.createObjectURL(d.blob)
    el('download').href=url
    el('download').download='Memories-'+d.number+'.zip'
    text('download','Download ZIP '+d.number+' · '+size(d.blob.size))
    visible('batchNote',!d.last)
    visible('more',!d.last)
    el('more').disabled=true
  } else if (type==='done') {
    screen('result')
    visible('batch',!!url)
    text('finished',d.processed ? 'Your library is ready' : 'No new media restored')
    stats('totals',{Restored:d.processed,Skipped:d.skipped,Duplicates:d.duplicates,
      Merged:d.merged,'Clean copies':d.clean,Size:size(d.bytes)})
    text('summary',folderName ? 'Saved to '+folderName+' with a text report.' :
      'Save the download below. The final ZIP includes report.txt with any skipped files.')
  }
}
function scan(files) {
  if (!files.length || worker) return
  text('error','')
  busy('Checking your export…')
  try {
    worker=new Worker(source)
    worker.onmessage=receive
    worker.onerror=()=>reset('Your browser could not open the export. Try an updated browser or the Windows app.')
    worker.postMessage({files:Array.from(files)})
  } catch { reset('This browser cannot start local processing. Try an updated browser.') }
}
function restore(folder) {
  folderName=folder?.name
  busy('Restoring Memories…')
  worker.postMessage({folder,options:selection})
}
el('direct').onclick=async()=>{
  try {
    const folder=await window.showDirectoryPicker({mode:'readwrite'})
    if (confirm('Write selected copies to “'+folder.name+'”? Use a separate folder outside your export.')) restore(folder)
  } catch (error) {
    if (error.name!=='AbortError') reset('Folder access unavailable. Choose ZIP output instead.')
  }
}
el('download').onclick=()=>{ el('more').disabled=false }
el('more').onclick=()=>{
  URL.revokeObjectURL(url)
  url=null
  busy('Restoring Memories…')
  worker.postMessage({next:true})
}
el('reset').onclick=()=>reset()
el('zip').onclick=()=>restore()
el('archives').onchange=el('directory').onchange=e=>scan(e.target.files)
visible('folderLabel','webkitdirectory' in el('directory'))
window.ondragover=e=>{ e.preventDefault(); if (!worker) el('card').classList.add('drag') }
window.ondragleave=()=>el('card').classList.remove('drag')
window.ondrop=e=>{ e.preventDefault(); window.ondragleave(); scan(e.dataTransfer.files) }
