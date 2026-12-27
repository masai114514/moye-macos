let blank, pdfData, fields=[], selected=-1, reportState, formState
const layer=$('boxes')
const props={boxName:'name',boxText:'text',boxSize:'size',boxGap:'gap',boxLead:'leading',boxAlign:'align',boxColor:'color'}
function switchMode(on){
  const save={result,index,dirty,zoom,name:$('filename').textContent,writer:$('writer').value}
  if(on)reportState=save
  else formState=save
  const state=on?formState:reportState
  pdfMode=on
  $('import').hidden=on
  layer.hidden=true
  error()
  result=state?.result
  index=state?.index||1
  zoom=state?.zoom||0
  dirty=state?.dirty??true
  $('filename').textContent=state?.name||'PDF 模板'
  $('writer').value=state?.writer||save.writer
  $('png').disabled=$('pdf').disabled=dirty||!result
  $('preview').hidden=!result
  $('prev').disabled=$('next').disabled=true
  status(dirty?'待生成':'已生成',dirty)
  if(result)showPage(index)
  else if(on)examplePdf()
}

function newBox(rect,name,text=''){
  return {name,page:index,rect,text,size:34,gap:3,leading:16,align:'left',color:'blue'}
}
async function openPdf(data,name,demo=false){
  if(busy)return
  if(fields.some(f=>f.text.trim())&&!confirm('替换当前 PDF 和填写区域？请先导出所需内容。'))return
  error()
  busy=true
  status('载入中')
  $('mask').hidden=false
  try{
    const pages=await post('/pdf',JSON.stringify({pdf:data}))
    pdfData=data
    result=blank=pages
    index=1
    zoom=0
    $('filename').textContent=name
    $('formTools').hidden=false
    fields=[]
    if(demo){
      fields=[[138,126,333,163,'申请小组','机器视觉组'],[436,126,574,163,'资料编号','A-026'],
        [138,170,572,206,'申请资料','灰度图像与实验记录'],
        [144,228,566,333,'用途说明','拟使用原图与带噪图像，比较均值滤波和中值滤波对图像边缘与细节的影响。']]
        .map(([x,y,r,b,n,t])=>({...newBox([x/620,y/474,r/620,b/474],n,t),size:36,leading:40}))
    }
    selected=fields.length?0:-1
    $('batchPanel').open=false
    readTable(null)
    showPage(1)
  }catch(e){error(e.message);status('载入失败',true)}
  finally{busy=false;$('mask').hidden=true}
}
async function examplePdf(){
  try{await openPdf((await (await fetch('/form-example')).json()).pdf,'示例 · 图像资料使用申请表.pdf',true)}
  catch(e){error(e.message)}
}
$('tryForm').onclick=examplePdf
$('openPdf').onclick=()=>pick('.pdf',async f=>openPdf(await base64(f),f.name))
function fillPdf(){
  if(tableData)checkColumns()
  const boxes=tableData?fields.map(f=>({...f,text:mappedText(f,currentRow())})):fields
  if(!boxes.some(f=>f.text.trim()))throw Error(tableData?'当前行没有可填写的内容':'请先框选并填写内容')
  return post('/pdf',JSON.stringify({pdf:pdfData,sizes:blank.sizes,writer:$('writer').value,fields:boxes}))
}
function editPdf(){
  $('getZip').hidden=true
  changed()
  error()
  if(!blank)return
  if(result!==blank){
    result=blank
    showPage(index)
  }
  drawFields()
}
$('editBoxes').onclick=editPdf
function editor(){
  const f=fields[selected]
  $('fieldEditor').hidden=!f
  if(!f)return
  for(const [key,attr] of Object.entries(props))$(key).value=f[attr]
  $('boxText').readOnly=!!tableData&&f.column!==null
  if($('boxText').readOnly)$('boxText').value=mappedText(f,currentRow())
}
function drawFields(){
  layer.replaceChildren()
  layer.hidden=!dirty||!blank
  $('editBoxes').hidden=dirty
  $('fieldList').replaceChildren()
  if(!blank)return
  if(fields[selected]?.page!==index){
    selected=fields.findIndex(f=>f.page===index)
    editor()
  }
  fields.forEach((f,i)=>{
    const button=document.createElement('button')
    button.textContent=f.page+' 页 · '+(f.name||'区域 '+(i+1))
    button.classList.toggle('current',i===selected)
    button.onclick=()=>{
      selected=i
      editPdf()
      selected=i
      showPage(f.page)
      editor()
    }
    $('fieldList').append(button)
    if(f.page!==index)return
    const box=document.createElement('div')
    const [x,y,r,b]=f.rect
    Object.assign(box.style,{left:x*100+'%',top:y*100+'%',width:(r-x)*100+'%',height:(b-y)*100+'%'})
    box.dataset.id=i
    box.classList.toggle('current',i===selected)
    box.title=f.name
    box.innerHTML='<em>'+(i+1)+'</em><b></b>'
    layer.append(box)
    if(i===selected){
      const [w,h]=blank.sizes[index-1]
      const width=Math.round(w*(r-x)),height=Math.round(h*(b-y))
      const lines=Math.floor((height+f.leading)/(f.size+f.leading))
      $('boxInfo').textContent=width+' × '+height+' 像素  ·  约 '+lines+' 行，每行 '+Math.floor(width/(f.size+f.gap))+' 个汉字'
      $('boxInfo').classList.toggle('full',lines<1||width<f.size)
    }
  })
}
for(const [key,attr] of Object.entries(props)){
  $(key).oninput=()=>{
    const f=fields[selected]
    if(!f)return
    f[attr]=$(key).type==='number'?$(key).valueAsNumber:$(key).value
    if(tableData&&(attr==='name'||attr==='text')){
      drawMapping()
      if(attr==='name')editor()
    }
    editPdf()
  }
}
$('removeBox').onclick=()=>{
  fields.splice(selected,1)
  selected=-1
  syncTable()
}

let drag
const clamp=(v,lo=0,hi=1)=>Math.min(hi,Math.max(lo,v))
function pointer(e){
  const b=layer.getBoundingClientRect()
  return [clamp((e.clientX-b.left)/b.width),clamp((e.clientY-b.top)/b.height)]
}
layer.onpointerdown=e=>{
  if(!e.isPrimary||e.button!==0||busy)return
  e.preventDefault()
  const [x,y]=pointer(e)
  const node=e.target.closest('[data-id]')
  const mode=!node?'new':e.target.tagName==='B'?'resize':'move'
  if(node)selected=Number(node.dataset.id)
  else{
    fields.push(newBox([x,y,x,y],'区域 '+(fields.length+1)))
    selected=fields.length-1
  }
  layer.setPointerCapture(e.pointerId)
  drag={x,y,mode,rect:fields[selected].rect.slice()}
  editor()
  drawFields()
}
layer.onpointermove=e=>{
  if(!drag||!e.isPrimary)return
  const [x,y]=pointer(e)
  const [l,t,r,b]=drag.rect
  const dx=clamp(x-drag.x,-l,1-r), dy=clamp(y-drag.y,-t,1-b)
  fields[selected].rect=drag.mode==='new'?[Math.min(x,l),Math.min(y,t),Math.max(x,l),Math.max(y,t)]:
    drag.mode==='resize'?[l,t,clamp(x,l+.01),clamp(y,t+.01)]:
    [clamp(l+dx),clamp(t+dy),clamp(r+dx),clamp(b+dy)]
  editPdf()
}
layer.onlostpointercapture=()=>{
  if(!drag)return
  const [l,t,r,b]=fields[selected].rect
  const fresh=drag.mode==='new'
  drag=null
  if(r-l<.008||b-t<.008)$('removeBox').click()
  else if(fresh){syncTable();if(!tableData)$('boxText').focus()}
}
$('saveBoxes').onclick=()=>{
  if(!fields.length)return error('请先框选区域')
  const template={sizes:blank.sizes,fields:fields.map(({text,...rest})=>rest)}
  saveText(JSON.stringify(template,null,2),docname()+'-区域.json')
}
$('loadBoxes').onclick=()=>pick('.json',async file=>{
  const obj=JSON.parse(await file.text())
  if(JSON.stringify(obj.sizes)!==JSON.stringify(blank.sizes))throw Error('页数或纸张尺寸不匹配，请换用相同的 PDF 版式')
  if(!Array.isArray(obj.fields)||!obj.fields.length)throw Error('区域列表为空')
  const clean=obj.fields.map(f=>{
    const [l,t,r,b]=f.rect||[]
    if(!Number.isInteger(f.page)||f.page<1||f.page>blank.pages||
      !Array.isArray(f.rect)||f.rect.length!==4||![l,t,r,b].every(v=>Number.isFinite(v)&&v>=0&&v<=1)||
      r<=l||b<=t||typeof f.name!=='string'||!['left','center','right'].includes(f.align)||
      !['blue','navy','black'].includes(f.color)||![f.size,f.leading,f.gap].every(Number.isInteger)||
      f.size<8||f.size>180||f.gap<0||f.gap>60||f.leading<0||f.leading>150)throw Error('请检查模板内的区域和字号')
    if(f.column!=null&&typeof f.column!=='string')throw Error('模板列名无效')
    return {...f,text:''}
  })
  if(fields.length&&!confirm('载入模板会替换当前区域和填入内容，继续吗？'))return
  fields=clean
  selected=0
  index=fields[0].page
  syncTable()
  showPage(index)
})

let tableData
const currentRow=()=>tableData.rows[$('batchRow').selectedIndex]
function mappedText(f,row){
  if(!tableData||f.column===null)return f.text
  return row.values[tableData.headers.indexOf(f.column)]??''
}
function readTable(data,name){
  tableData=data
  $('batchData').hidden=!data
  $('batchRow').replaceChildren()
  if(data){
    $('tableName').textContent=name+' · '+data.rows.length+' 条'
    for(const row of data.rows){
      $('batchRow').add(new Option('第 '+row.line+' 行 · '+row.values.find(v=>v.trim()).slice(0,18)))
    }
  }
  syncTable()
}
async function importTable(file,name){
  if(busy)return
  busy=true
  try{
    const data=await post('/records',file)
    readTable(data,name)
  }catch(e){error(e.message)}
  finally{busy=false}
}
$('openTable').onclick=()=>pick('.csv,.xlsx',f=>importTable(f,f.name))
$('tryBatch').onclick=()=>importTable(`申请小组,资料编号,申请资料,用途说明
机器视觉组,A-026,灰度图像与实验记录,比较均值滤波和中值滤波对图像边缘与细节的影响。
图像处理组,B-017,带噪图像,比较图像处理前后的细节。
光学组,C-008,光学实验记录,分析不同方向的图像。`,'示例表格')
$('clearTable').onclick=()=>readTable(null)
$('batchRow').onchange=syncTable
function syncTable(){
  drawMapping()
  editor()
  editPdf()
}
function drawMapping(){
  const map=$('mapping')
  map.replaceChildren()
  if(!tableData)return
  const {headers,rows}=tableData
  fields.forEach((f,i)=>{
    if(f.column===undefined&&headers.includes(f.name))f.column=f.name
    const label=document.createElement('label')
    const title=document.createElement('div')
    title.textContent=(i+1)+' · '+(f.name||'区域')
    const choice=document.createElement('select')
    choice.setAttribute('aria-label',title.textContent+' 对应列')
    choice.add(new Option('留空',''))
    choice.add(new Option('固定文字','fixed'))
    headers.forEach((h,k)=>choice.add(new Option(h,String(k))))
    choice.value=f.column===null?'fixed':f.column?String(headers.indexOf(f.column)):''
    if(choice.selectedIndex===-1){
      choice.add(new Option('缺少列 · '+f.column,'missing',false,true))
      choice.classList.add('missing')
    }
    choice.onchange=()=>{
      f.column=choice.value==='fixed'?null:choice.value===''?'':headers[Number(choice.value)]
      if(f.column===null){
        selected=i
        showPage(f.page)
      }
      syncTable()
    }
    const hint=document.createElement('span')
    hint.textContent=mappedText(f,currentRow())||'空白'
    hint.title=hint.textContent
    title.append(hint)
    label.append(title,choice)
    map.append(label)
  })
  $('makeZip').textContent='批量生成 '+rows.length+' 份 PDF'
}
function checkColumns(){
  const missing=fields.find(f=>f.column&&!tableData.headers.includes(f.column))
  if(missing)throw Error('表格缺少「'+missing.column+'」，请重新选择对应列')
  if(!fields.some(f=>f.column))throw Error('请为至少一个区域选择表格列')
}
$('makeZip').onclick=async()=>{
  if(busy||!tableData)return
  error()
  const link=$('getZip')
  link.hidden=true
  busy=true
  $('pdfPane').inert=$('writer').disabled=$('render').disabled=true
  $('mask').hidden=false
  status('批量生成中')
  try{
    checkColumns()
    const rows=tableData.rows.map(row=>({line:row.line,values:fields.map(f=>mappedText(f,row))}))
    const layout=fields.map(({text,...rest})=>rest)
    const data=await post('/pdf',JSON.stringify({pdf:pdfData,sizes:blank.sizes,writer:$('writer').value,fields:layout,rows}))
    link.onclick=()=>download('/file/'+data.id+'/batch.zip',docname()+'-批量.zip')
    link.textContent='保存 ZIP · '+rows.length+' 份 PDF'
    link.hidden=false
    status('已生成 '+rows.length+' 份')
  }catch(e){
    error(e.message)
    status('请检查输入',true)
  }finally{
    busy=false
    $('pdfPane').inert=$('writer').disabled=$('render').disabled=false
    $('mask').hidden=true
    if(!link.hidden)link.scrollIntoView({block:'nearest'})
  }
}
