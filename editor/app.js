const $ = id => document.getElementById(id)
const all = s => [...document.querySelectorAll(s)]
const icons = {
  pen:'M3 21l3-12 9-4 5 5-4 9-13 2 7-8 M14 6l3-3 5 5-3 3 M12 11a1.7 1.7 0 1 1-2 2 1.7 1.7 0 0 1 2-2',
  upload:'M12 16V3m-5 5 5-5 5 5 M4 15v5h16v-5',
  download:'M12 3v13m-5-5 5 5 5-5 M4 15v5h16v-5',
  edit:'M13 4H4v16h16v-9 M9 15l1-4 9-9 3 3-9 9-4 1',
  sliders:'M3 6h5m4 0h9M3 12h11m4 0h3M3 18h3m4 0h11 M8 4v4h4V4z M14 10v4h4v-4z M6 16v4h4v-4z',
  chart:'M3 3v17h18 M6 15l5-6 4 3 6-8',
  table:'M3 4h18v16H3z M3 10h18 M3 15h18 M10 4v16',
  image:'M3 4h18v16H3z M3 17l5-5 4 4 4-6 5 6 M8 8h.5',
  break:'M5 9V3h14v6M5 15v6h14v-6M2 12h4m4 0h4m4 0h4',
  help:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M9 9a3 3 0 1 1 4 3q-1 .5-1 2m0 3v-.2',
  fit:'M3 5v14M21 5v14M6 12h12m-3-3 3 3-3 3M9 9l-3 3 3 3',
  refresh:'M4 10a8 8 0 0 1 14-4l2 3m0-6v6h-6M20 14a8 8 0 0 1-14 4l-2-3m0 6v-6h6'
}
for(const el of all('[data-icon]')) el.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[el.dataset.icon]+'"/></svg>'

let pdfMode=false
let example, result, index=1, zoom=0, version=0, dirty=true, busy=false, images={}, paper='white', background=''
function status(text,flag=false){
  $('status').textContent=text
  $('status').classList.toggle('dirty',flag)
}
function error(msg=''){
  $('error').textContent=msg
  $('error').hidden=!msg
}
let sourceName=''
function reportName(){
  const heading=$('text').value.match(/^# ([^\r\n]+)/m)
  return heading?.[1].trim()||sourceName||'未命名文档'
}
function changed(){
  if(!pdfMode)$('filename').textContent=reportName()
  $('calcOutput').textContent=''
  version++
  dirty=true
  status('待生成',true)
  $('count').textContent=$('text').value.replace(/\s/g,'').length+' 字符'
  $('pdf').disabled=$('png').disabled=true
}
$('text').oninput=changed
$('layout').oninput=changed
$('csv').oninput=changed
$('calcPanel').oninput=changed
$('loadCalc').onclick=async()=>{
  if(!confirm('用计算示例替换当前正文和数据？'))return
  const sample=await (await fetch('/measurement')).json()
  for(const key of ['expr','limits','units','outunit'])$(key).value=$(key).defaultValue
  loadDoc('',sample)
}
$('insertCalc').onclick=()=>insert('\n@measure table\n\n@measure direct\n@measure result\n')
function analysis(){
  if(!/^@measure\b|\{\{\w+\.(mean|result)\}\}/m.test($('text').value))return null
  return {expression:$('expr').value,limits:$('limits').value,units:$('units').value,unit:$('outunit').value}
}
$('writer').onchange=()=>pdfMode?editPdf():changed()
function tab(id){
  if((id==='pdfPane')!==pdfMode){
    if(busy)return
    switchMode(!pdfMode)
  }
  all('[data-tab]').forEach(b=>b.classList.toggle('selected',b.dataset.tab===id))
  all('.panel').forEach(p=>p.classList.toggle('active',p.id===id))
}
all('[data-tab]').forEach(b=>b.onclick=()=>tab(b.dataset.tab))
function insert(value){
  tab('content')
  const t=$('text')
  t.setRangeText(value,t.selectionStart,t.selectionEnd,'end')
  t.focus()
  changed()
}
const fragments={title:'\n# 标题\n',section:'\n## 小标题\n',math:'\n$$y=ax+b$$\n',table:'\n| x | y |\n| 1 | 2 |\n',break:'\n---\n'}
all('[data-insert]').forEach(b=>b.onclick=()=>insert(fragments[b.dataset.insert]))
$('help').onclick=()=>$('guide').showModal()
$('close').onclick=()=>$('guide').close()
$('insertPlot').onclick=()=>insert('\n@plot data.csv\n')
function download(path,name){
  window.webkit.messageHandlers.save.postMessage({path,name})
}
function docname(){
  const name=$('filename').textContent.replace(/\.(docx|txt|md|pdf)$/i,'')
  return Array.from(name.replace(/[\\/:*?"<>|\x00-\x1f]/g,'_')).slice(0,64).join('').trim()||'未命名文档'
}
function saveText(text,name){
  window.webkit.messageHandlers.save.postMessage({text,name})
}
$('saveText').onclick=()=>saveText($('text').value,docname()+'.md')
function pick(accept,fn){
  const file=$('picker')
  file.accept=accept
  file.value=''
  file.onchange=async()=>{
    try{
      if(!file.files.length) return
      error()
      const f=file.files[0]
      if(f.size>20*1024*1024) throw Error('单个文件请控制在 20 MB 以内')
      await fn(f)
    }catch(e){error(e.message)}
  }
  file.click()
}
function base64(file){
  return new Promise((resolve,reject)=>{
    const reader=new FileReader()
    reader.onload=()=>resolve(reader.result.split(',')[1])
    reader.onerror=()=>reject(Error('文件读取失败'))
    reader.readAsDataURL(file)
  })
}
async function post(path,body){
  const res=await fetch(path,{method:'POST',headers:{'X-Editor':'1'},body})
  const data=await res.json()
  if(!res.ok) throw Error(data.error||'生成失败')
  return data
}
function loadDoc(name,data){
  sourceName=name
  $('text').value=data.text
  $('csv').value=data.csv||''
  images=data.images||{}
  $('text').scrollTop=0
  tab('content')
  changed()
}
$('import').onclick=()=>pick('.docx,.txt,.md',async f=>{
  const data=/\.docx$/i.test(f.name)?await post('/word',f):{text:await f.text()}
  if(!data.text.trim()) throw Error('文档中没有正文')
  if(!confirm('将当前编辑区替换为 '+f.name+'？如需保留，请先保存正文。'))return
  loadDoc(f.name,data)
})
$('reset').onclick=()=>{if(example&&confirm('载入示例将替换当前正文与曲线数据，继续吗？'))loadDoc('',example)}
$('pic').onclick=()=>pick('.png,.jpg,.jpeg',async f=>{
  const name='img-'+(Object.keys(images).length+1)+(/\.png$/i.test(f.name)?'.png':'.jpg')
  images[name]=await base64(f)
  insert('\n![]('+name+')\n')
})
$('loadCsv').onclick=()=>pick('.csv',async f=>{$('csv').value=await f.text();changed()})
all('[data-paper]').forEach(btn=>btn.onclick=()=>{
  function select(){
    paper=btn.dataset.paper
    all('[data-paper]').forEach(b=>b.classList.toggle('chosen',b===btn))
    changed()
  }
  if(btn.dataset.paper==='custom')pick('.png,.jpg,.jpeg',async f=>{
    background=await base64(f)
    $('bgname').textContent=f.name
    select()
  })
  else select()
})
function boxState(){
  $('box').hidden=!$('usebox').checked
  $('margin').disabled=$('usebox').checked
}
$('usebox').onchange=boxState
function field(data){
  const row=document.createElement('div')
  row.innerHTML='<input type="text" placeholder="姓名、学号或其他文字" aria-label="字段文字"><div class="four"><label>左 X<input type="number"></label><label>上 Y<input type="number"></label><label>字号<input type="number"></label><button type="button">删除</button></div>'
  row.querySelectorAll('input').forEach((input,i)=>input.value=data[['text','x','y','size'][i]])
  row.querySelector('button').onclick=()=>{row.remove();changed()}
  $('fields').append(row)
}
$('add').onclick=()=>{
  $('usebox').checked=true
  boxState()
  const n=$('fields').childElementCount
  field({text:'',x:104+(n%3)*350,y:90+Math.floor(n/3)*46,size:31})
  $('fields').lastElementChild.firstElementChild.focus()
  changed()
}
const num=id=>$(id).valueAsNumber
const axes=['left','top','right','bottom']
function template(){
  const layout={footer:$('footer').checked,fields:[]}
  if($('usebox').checked)layout.box=axes.map(num)
  for(const k of ['title','section']) if($(k).value)layout[k+'_size']=num(k)
  for(const row of $('fields').children){
    const [t,x,y,s]=row.querySelectorAll('input')
    if(t.value.trim())layout.fields.push({text:t.value,x:x.valueAsNumber,y:y.valueAsNumber,size:s.valueAsNumber})
  }
  return layout
}
$('saveLayout').onclick=()=>saveText(JSON.stringify(template(),null,2),'layout.json')
$('loadLayout').onclick=()=>pick('.json',async f=>{
  const d=JSON.parse(await f.text())
  if(!d||Array.isArray(d)||typeof d!=='object'||(d.box&&(!Array.isArray(d.box)||d.box.length!==4))||!Array.isArray(d.fields||[]))throw Error('模板格式错误')
  $('usebox').checked=!!d.box
  boxState()
  if(d.box)axes.forEach((key,i)=>$(key).value=d.box[i])
  $('title').value=d.title_size??''
  $('section').value=d.section_size??''
  $('footer').checked=d.footer!==false
  $('fields').replaceChildren()
  for(const f of d.fields||[])field(f)
  changed()
})
function fit(){
  const el=$('stage')
  const width=Math.max(160,el.clientWidth-48)
  const height=Math.max(160,el.clientHeight-48)
  const [w,h]=pdfMode&&result?.sizes?result.sizes[index-1]:[1240,1754]
  $('paper').style.aspectRatio=w+'/'+h
  const pixels=zoom===0?Math.min(width,height*w/h):zoom===-1?width:1240*zoom
  $('paper').style.width=Math.floor(pixels)+'px'
  $('zoom').textContent=zoom===0?'整页':zoom===-1?'页宽':Math.round(zoom*100)+'%'
}
new ResizeObserver(fit).observe($('stage'))
function scale(delta){
  zoom=Math.max(.2,Math.min(2.5,$('paper').clientWidth/1240+delta))
  fit()
}
$('zoom').onclick=()=>{zoom=0;fit()}
$('fit').onclick=()=>{zoom=-1;fit()}
$('minus').onclick=()=>scale(-.12)
$('plus').onclick=()=>scale(.12)
function path(file){return '/file/'+result.id+'/'+file}
function pageName(){return 'page-'+String(index).padStart(3,'0')+'.png'}
function showPage(n){
  if(!result||n<1||n>result.pages)return
  index=n
  $('page').textContent=index+' / '+result.pages
  $('prev').disabled=index===1
  $('next').disabled=index===result.pages
  $('preview').src=path(pageName())
  $('preview').hidden=false
  $('stage').scrollTo(0,0)
  fit()
  if(pdfMode)drawFields()
}
$('prev').onclick=()=>showPage(index-1)
$('next').onclick=()=>showPage(index+1)
$('pdf').onclick=()=>download(path('report.pdf'),docname()+'.pdf')
$('png').onclick=()=>download(path(pageName()),docname()+'-'+index+'.png')
async function render(){
  if(busy)return
  if(pdfMode && !blank)return error("请先导入 PDF")
  const rev=version
  busy=true
  error()
  $('render').disabled=$('pdf').disabled=$('png').disabled=true
  $('mask').hidden=false
  status('生成中')
  try{
    const data={analysis:analysis(),text:$('text').value,csv:$('csv').value,images,writer:$('writer').value,
      natural:$('natural').checked,paper,template:template(),background:paper==='custom'?background:''}
    for(const key of ['size','leading','gap','margin','seed'])data[key]=num(key)
    const response=pdfMode?await fillPdf():await post('/render',JSON.stringify(data))
    dirty=version!==rev
    if(!dirty){
      result=response
      showPage(pdfMode?index:1)
    }
    if(!dirty){
      status('已生成')
      $('calcOutput').textContent=Object.entries(result.values||{}).filter(([k])=>k.endsWith('.result')).map(([k,v])=>k.split('.')[0]+' = '+v).join('\n')
    }
    else status('待生成',true)
  }catch(e){
    error(e.message)
    dirty=true
    status('请检查输入',true)
  }finally{
    busy=false
    $('mask').hidden=true
    if(pdfMode)drawFields()
    $('render').disabled=false
    $('pdf').disabled=$('png').disabled=dirty
  }
}
$('render').onclick=render
document.addEventListener('keydown',e=>{
  if((e.metaKey||e.ctrlKey)&&e.key==='Enter'){e.preventDefault();render()}
})
async function start(){
  $('prev').disabled=$('next').disabled=true
  example=await (await fetch('/example')).json()
  for(const w of example.writers)$('writer').add(new Option(w==='sdt'?'SDT 生成笔迹':'内置笔迹 · '+w,w))
  if(!version&&!pdfMode){loadDoc('',example);await render()}
}
start().catch(e=>error(e.message))
