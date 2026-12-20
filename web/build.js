import {build} from 'esbuild'
import {readFileSync,writeFileSync} from 'node:fs'

const read=name=>readFileSync(name,'utf8')
const bundle=async (entry,define={})=>(await build({
  entryPoints:[entry],bundle:true,platform:'browser',target:'es2022',
  write:false,minify:true,define
})).outputFiles[0].text
const worker=await bundle('worker.js')
const app=await bundle('app.js',{WORKER_SOURCE:JSON.stringify(worker)})
const licenses=['@zip.js/zip.js/LICENSE','piexifjs/LICENSE.txt']
  .map(path=>read('node_modules/'+path)).join('\n')
const html=read('page.html')
  .replace('/*THEME*/',()=>read('theme.js'))
  .replace('/*STYLE*/',()=>read('style.css'))
  .replace('<!--ART-->',()=>read('postcards.svg'))
  .replace('/*SCRIPT*/',()=>app)
writeFileSync('index.html',html+'\n<!--\n'+licenses+'\n-->\n')
