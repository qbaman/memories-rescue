const el=id=>document.getElementById(id)
const visible=(id,show)=>{ el(id).hidden=!show }
const text=(id,value)=>{ el(id).textContent=value }
const size=n=>n<1048576 ? Math.ceil(n/1024)+' KB' : (n/1048576).toFixed(1)+' MB'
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
  el('keep').checked=false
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
function receive({data:{type,data:d}}) {
  if (type==='error') return reset(d)
  if (type==='progress') {
    el('bar').max=d[1]
    el('bar').value=d[0]
    text('count',d[0]+' of '+d[1]+' Memories')
  } else if (type==='review') {
    screen('review')
    stats('stats',{Memories:d.total,Photos:d.photos,Videos:d.videos,Duplicates:d.duplicates,
      Overlays:d.overlays,Missing:d.missing})
    text('range',d.range+' UTC · '+size(d.bytes))
    text('warnings',d.warnings.join(' ')+(d.undated ? ' Skipping '+d.undated+' undated items.' : ''))
    visible('clean',!!d.overlays)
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
  worker.postMessage({folder,keep:el('keep').checked})
}
el('direct').onclick=async()=>{
  try {
    const folder=await window.showDirectoryPicker({mode:'readwrite'})
    if (confirm('Write dated copies to “'+folder.name+'”? Use a separate folder outside your export.')) restore(folder)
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
