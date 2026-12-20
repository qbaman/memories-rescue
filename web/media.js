import exif from 'piexifjs'

function degrees(x) {
  const t = Math.round(Math.abs(x)*3600000000)
  return [[Math.floor(t/3600000000),1],[Math.floor(t/60000000)%60,1],[t%60000000,1000000]]
}

function binary(bytes) {
  let result = ''
  for (let i=0; i<bytes.length; i+=8192)
    result += String.fromCharCode(...bytes.subarray(i,i+8192))
  return result
}

export async function photo(blob,item,overlay) {
  let orientation = 1
  const render = overlay || /\.png$/i.test(item.file.name)
  if (render) {
    const image = await createImageBitmap(blob)
    const canvas = new OffscreenCanvas(image.width,image.height)
    try {
      const ctx = canvas.getContext('2d')
      ctx.drawImage(image,0,0)
      if (overlay) {
        const layer = await createImageBitmap(overlay)
        ctx.drawImage(layer,0,0,image.width,image.height)
        layer.close()
      }
      blob = await canvas.convertToBlob({type:'image/jpeg',quality:0.95})
    } finally {
      image.close()
      canvas.width = canvas.height = 1
    }
  }
  const jpg = binary(new Uint8Array(await blob.arrayBuffer()))
  if (!render) {
    try { orientation = exif.load(jpg)['0th'][274] || 1 } catch {}
  }
  const data = {'0th':{274:orientation}}
  if (item.date) {
    const stamp = item.date.toISOString().slice(0,19).replaceAll('-',':').replace('T',' ')
    data['0th'][306]=stamp
    data.Exif={36867:stamp,36868:stamp}
  }
  if (item.gps) {
    const [lat,lon] = item.gps
    data.GPS = {1:lat<0?'S':'N',2:degrees(lat),3:lon<0?'W':'E',4:degrees(lon)}
  }
  const result = exif.insert(exif.dump(data),jpg)
  const bytes = new Uint8Array(result.length)
  for (let i=0;i<bytes.length;i++) bytes[i]=result.charCodeAt(i)
  return new Blob([bytes],{type:'image/jpeg'})
}

export async function movie(blob,date) {
  const bytes = new DataView(await blob.arrayBuffer())
  const seconds = Math.floor(+date/1000)+2082844800
  const invalid = Error('Unsupported movie header')
  let found = false
  function walk(start,end,depth) {
    while (start<end) {
      let size = bytes.getUint32(start), pos = start+8
      const kind = String.fromCharCode(...new Uint8Array(bytes.buffer,start+4,4))
      if (size===1) { size=Number(bytes.getBigUint64(pos)); pos+=8 }
      const next = size ? start+size : end
      if (next<pos || next>end) throw invalid
      if (kind===['moov','trak','mdia'][depth]) walk(pos,next,depth+1)
      if (kind===['mvhd','tkhd','mdhd'][depth-1]) {
        const version = bytes.getUint8(pos)
        const width = version ? 8 : 4
        if (version>1 || pos+4+2*width>next || (!version && seconds>0xffffffff)) throw invalid
        for (const at of [pos+4,pos+4+width])
          version ? bytes.setBigUint64(at,BigInt(seconds)) : bytes.setUint32(at,seconds)
        if (kind==='mvhd') found=true
      }
      start=next
    }
  }
  walk(0,bytes.byteLength,0)
  if (!found) throw invalid
  return new Blob([bytes.buffer],{type:'video/mp4'})
}
