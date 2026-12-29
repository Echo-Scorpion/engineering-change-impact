import {html, icon, view, evidence, scenarioPanel, rowsFor, queueRow} from './views.js'
import {openForm, exportForm, editor, editorFields, actionFrom, difference} from './forms.js'

const $ = selector => document.querySelector(selector)
const $$ = selector => [...document.querySelectorAll(selector)]
for(const el of $$('[data-icon]'))el.innerHTML=icon(el.dataset.icon)

const small=matchMedia('(max-width: 760px)')
const modal=$('#modal')
let info, result, rows=[], active, role='buyer', filter='all', sourceFiles=null,
    sourceName='', epoch=0, busy=false, checking=false, lastFocus, recoverable, history=[]
let checkVersion=0, returnFocus
const selected=()=>rows.find(x=>x.key===active)
const announce=text=>{ $('#status').textContent=text }
const payload=()=>sourceFiles?{files:sourceFiles}:{}
const scenario=()=>({...payload(),basis:result.basis,actions:result.scenario})
const basename=()=> 'change-review-'+result.basis.slice(0,10)
const asError=(message,kind)=>Object.assign(new Error(message),{kind})
function block(on){
  busy=on
  $('#openSource').disabled=on
  $('#export').disabled=on||!info
  for(const el of $$('#subhead button'))el.disabled=on
  $('#workspace').inert=on
  $('#workspace').setAttribute('aria-busy',String(on))
  for(const el of $$('dialog button:not([data-act=close])'))el.disabled=on
  if(!on)$('#waiting').hidden=true
}
async function request(url,body,asText=false) {
  const args={cache:'no-store',signal:AbortSignal.timeout(45000)}
  if(body)Object.assign(args,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  try {
    const response=await fetch(url,args)
    if(!response.ok){
      const data=await response.json()
      const error=asError(data.error||'Unable to load this review.',data.kind)
      error.finding=data.finding
      error.evidence=data.evidence
      throw error
    }
    return asText?await response.text():await response.json()
  } catch(error) {
    if(error.kind)throw error
    throw asError('The local review connection was interrupted. Check the server and retry.','source')
  }
}
async function checkBasis(id) {
  const v=await request('/api/basis')
  if(v.basis!==id)throw asError('Source changed. Reopen the export to recalculate the decision.','stale')
}
function close(){
  if(modal.open)modal.close()
  $('#dialogBody').replaceChildren()
  $('#formError').replaceChildren()
  if(lastFocus?.isConnected)lastFocus.focus({preventScroll:true})
  lastFocus=null
  if($('#app').classList.contains('verifying')) conceal(true)
}
function dialog(title,body,wide=false){
  $('#formError').replaceChildren()
  $('#dialogTitle').textContent=title
  $('#dialogBody').innerHTML=body
  modal.classList.toggle('wide',wide)
  if(!modal.open){
    lastFocus=document.activeElement
    modal.showModal()
  }
  modal.scrollTop=0
  const target=modal.querySelector('input:not([type=hidden]),select,.exportrow')||modal.querySelector('[data-act="close"]')
  target?.focus({preventScroll:true})
}
function failure(error,force=false){
  block(false)
  if(!force && error.kind!=='stale' && error.kind!=='source' && modal.open) {
    $('#formError').innerHTML=html`<p class="warning">${error.message}</p>`
    modal.scrollTop=0
    return
  }
  const stale=error.kind==='stale'
  if(info && result?.scenario.length && !sourceFiles && !stale)
    recoverable={basis:result.basis,actions:result.scenario}
  if(stale)recoverable=null
  resetGuard()
  epoch++
  info=null
  result=null
  rows=[]
  active=null
  history=[]
  close()
  clearPrint()
  $('#subhead').hidden=true
  $('#workspace').hidden=true
  $('#jobs').replaceChildren()
  $('#scenario').replaceChildren()
  $('#review').replaceChildren()
  $('#export').disabled=true
  const position=error.finding?.code==='duplicate_slot'
  const child=error.finding?.code==='unknown_child'
  $('#alert').innerHTML=html`<section class="recovery">
    <span class="tag">${icon('alert')} Review on hold</span>
    <h1>${stale?'Source changed':'Check the evidence'}</h1>
    <p>${error.message}</p>
    ${error.evidence?.map(line=>html`<p><b>Record ${line.record}</b> · ${line.parent} / ${line.slot} → ${line.qty} × ${line.child}</p>`)}
    ${error.evidence && error.finding.records.length>error.evidence.length ? html`<p>Showing the first ${error.evidence.length} flagged records.</p>`:''}
    ${position?html`<p>Which position belongs to each component? Give each slot under its parent a stable, unique ID and reopen the files.</p>`:''}
    ${child?html`<p>Which stock item or assembly does this child refer to? Check the exact identifier in the source.</p>`:''}
    <p>No advice is displayed. The source is unchanged by this tool.</p>
    <div class="buttons"><button type="button" data-act="reload" class="primary">${icon('refresh')}Reload source</button>
    <button type="button" data-act="open" class="outline">Choose files</button>
    ${recoverable?html`<button type="button" data-act="recover" class="outline">Recover last preview</button>`:''}
    </div></section>`
  $('#alert button')?.focus()
  document.title='Review on hold'
}
function renderList() {
  const query=$('#filter').value.toLocaleLowerCase().trim()
  const matching=rows.filter(row=>
    (!query||[row.job,row.part].some(s=>s.toLocaleLowerCase().includes(query))) &&
    (filter==='all'||(filter==='short'?row.short>0:['resolved','restored'].includes(row.state))))
  $('#total').textContent=rows.length
  $('#jobs').innerHTML=matching.length?html`${matching.map(x=>queueRow(x,x.key===active,rows.indexOf(x)))}`:
    html`<p class="empty">No matching requirements.</p><button class="quiet" type="button" data-act="clear">Clear filters</button>`
  const n=new Set(rows.filter(x=>x.short).map(x=>x.job)).size
  $('#counts').innerHTML=html`<span>${icon(n?'clock':'check')}${n?n+' of '+result.jobs.length+' jobs short':'No material shortages'}</span>
    <button type="button" data-act="evidence" class="quiet">${icon('file')}Review basis</button>`
  for(const el of $$('[data-filter]'))el.setAttribute('aria-pressed',String(el.dataset.filter===filter))
}
function render(focus=false) {
  const row=selected()
  $('#alert').replaceChildren()
  $('#workspace').hidden=false
  $('#subhead').hidden=false
  $('#export').disabled=busy
  const name=info.watched?info.name:sourceName
  $('#source').innerHTML=html`<span class="source-title">${icon('folder')}${name}</span>
    <span class="source-note">${info.watched?'Watched':'Frozen copy'} · ${result.basis.slice(0,8)}</span>
    ${info.watched ? html`<button class="icon-only" type="button" data-act="reload" title="Reload source" aria-label="Reload source">${icon('refresh')}</button>`:''}`
  for(const button of $$('[data-role]'))button.setAttribute('aria-pressed',String(button.dataset.role===role))
  renderList()
  $('#review').innerHTML=view(result,rows,row,role)
  $('#scenario').innerHTML=scenarioPanel(result)
  document.title='Job '+row.job+' · '+row.part+' | Change review'
  if(focus){
    $('#detail').focus({preventScroll:true})
    if($('#detail').getBoundingClientRect().top<0||small.matches)$('#detail').scrollIntoView({block:'start'})
  }
  announce('Job '+row.job+', '+row.part+', '+row.short+' short. '+($('#scenario h2')?.textContent||'Original proposal.'))
}
function install(data,keep=false,focus=false) {
  resetGuard()
  info=data
  result=info.result
  const previous=selected()
  rows=rowsFor(result)
  if(!keep){
    $('#filter').value=''
    filter='all'
    active=rows[0].key
    history=[]
  }else if(!selected()){
    active=(rows.find(x=>x.job===previous?.job)||rows[0]).key
  }
  $('#workspace').classList.remove('show-list')
  recoverable=null
  close()
  clearPrint()
  render(focus)
}

async function load(files=null,name='',extra={}) {
  const serial=++epoch
  resetGuard()
  block(true)
  $('#waiting').hidden=false
  $('#workspace').hidden=true
  $('#alert').replaceChildren()
  try{
    const data=await request('/api/review',{...(files?{files}:{}),...extra})
    if(data.watched)await checkBasis(data.result.basis)
    if(serial!==epoch)return
    sourceFiles=files
    sourceName=name
    install(data)
  }catch(error){if(serial===epoch)failure(error,true)}
  finally{if(serial===epoch)block(false)}
}
async function change(actions,mode='preview',saved=null) {
  if(!result||busy)return
  const serial=++epoch
  const original=result.scenario
  const body=saved?{...payload(),saved}:{...payload(),basis:result.basis,actions}
  block(true)
  announce('Rechecking all jobs…')
  try{
    const data=await request('/api/review',body)
    if(data.watched)await checkBasis(data.result.basis)
    if(serial!==epoch)return
    if(mode==='undo') history.pop()
    else if(mode==='discard')history=[]
    else history.push(original)
    block(false)
    install(data,true,true)
  }catch(error){
    if(serial!==epoch)return
    if(!modal.open && error.kind==='scenario')dialog('Review this change',html`<p>Your previous review is intact.</p>`)
    failure(error)
  }finally{if(serial===epoch)block(false)}
}
function add(action) {
  const items=result.scenario.filter(a=>!(['sequence','slots'].includes(action.type)&&action.type===a.type))
  change([...items,action])
}
function select(index,focus=true) {
  if(!rows[index])return
  active=rows[index].key
  $('#workspace').classList.remove('show-list')
  render(focus)
}
function editorFor(init=null){
  dialog('Try a change',editor(result,selected(),init))
}
function clearPrint() {
  $('#paper').replaceChildren()
}
function conceal(on) {
  const app=$('#app')
  if(on && !app.classList.contains('verifying'))returnFocus=document.activeElement
  app.classList.toggle('verifying',on)
  $('#checkingSource').hidden=!on||modal.open
  $('#checkingDialog').hidden=!on||!modal.open
  if(!on){
    if(returnFocus?.isConnected && [document.body,modal].includes(document.activeElement))
      returnFocus.focus({preventScroll:true})
    returnFocus=null
  }
}
function resetGuard() {
  checkVersion++
  checking=false
  conceal(false)
}
async function guard(returning=false) {
  if(!info?.watched||$('#workspace').hidden||(!returning&&checking))return
  const version=++checkVersion
  if(document.hidden){checking=false; conceal(true); return}
  if(returning)conceal(true)
  checking=true
  // Quiet fast background checks. Hide the review during a delayed read.
  const slow=setTimeout(()=>{if(version===checkVersion)conceal(true)},500)
  try{await checkBasis(result.basis)}
  catch(error){if(version===checkVersion)failure(error,true)}
  finally{
    clearTimeout(slow)
    if(version===checkVersion){checking=false; conceal(false)}
  }
}
function bytes(file){
  if(!file||file.size>16*1024*1024)throw new Error('Select a complete file of up to 16 MiB.')
  return new Promise((resolve,reject)=>{
    const reader=new FileReader()
    reader.onerror=()=>reject(asError('Cannot read that file. Select the current export again.','source'))
    reader.onload=()=>resolve(reader.result.split(',')[1])
    reader.readAsDataURL(file)
  })
}
async function readFiles(files) {
  if(files.length===1 && files[0].name.toLowerCase().endsWith('.json')){
    return [{'input.json':await bytes(files[0])},files[0].name]
  }
  const expected=['assemblies.csv','jobs.csv','receipts.csv','stock.csv']
  if(files.map(f=>f.name).sort().join('|')!==expected.join('|'))
    throw new Error('Choose a JSON file or all four expected CSV files together.')
  if(files.reduce((sum,f)=>sum+f.size,0)>16*1024*1024)
    throw new Error('Use the command line for a packet over 16 MiB.')
  const items={}
  for(const f of files)items[f.name]=await bytes(f)
  return [items,'Four CSV files']
}
async function save(kind) {
  if(!result || busy)return
  const serial=epoch
  const {job,part}=selected()
  block(true)
  try{
    const paper=kind==='report'||kind==='print'
    let data
    if(paper) data=await request('/api/report',{...scenario(),job,part},true)
    else if(kind==='planning')data=await request('/api/planning',scenario())
    else if(kind==='scenario')data={schema:'change-impact.scenario/1',basis:result.basis,actions:result.scenario}
    else data=kind==='snapshot'?info.snapshot:result
    if(info.watched)await checkBasis(result.basis)
    if(serial!==epoch)return
    if(kind==='print'){
      const page=new DOMParser().parseFromString(data,'text/html')
      $('#paper').replaceChildren(document.importNode(page.querySelector('article'),true))
      window.print()
      return
    }
    const content=paper?data:JSON.stringify(data,null,2)
    const blob=new Blob([content],{type:paper?'text/html':'application/json'})
    const link=document.createElement('a')
    link.download=basename()+'-'+kind+(paper?'.html':'.json')
    link.href=URL.createObjectURL(blob)
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),5000)
    close()
    announce('Local '+kind+' export prepared.')
  }catch(error){if(serial===epoch)failure(error)}
  finally{if(serial===epoch)block(false)}
}
async function submit(event) {
  event.preventDefault()
  if(busy||$('#app').classList.contains('verifying'))return
  const form=event.target
  if(form.id==='scenarioForm'){
    try{add(actionFrom(form))}catch(error){failure(error)}
    return
  }
  const serial=++epoch
  const compare=event.submitter?.value==='compare'
  block(true)
  try{
    if(form.id==='importForm'){
      const next=await readFiles([...form.elements.source.files])
      if(serial===epoch && modal.open)await load(...next)
    }
    if(form.id==='restoreForm'){
      const saved=await bytes(form.elements.saved.files[0])
      if(serial!==epoch || !modal.open)return
      if(compare){
        const data=await request('/api/compare',{...payload(),basis:result.basis,previous:saved})
        if(serial!==epoch || !modal.open)return
        if(info.watched)await checkBasis(result.basis)
        if(serial===epoch && modal.open)dialog('Snapshot comparison',difference(data))
      }else{
        block(false)
        await change([],'restore',saved)
      }
    }
  }catch(error){if(serial===epoch)failure(error)}
  finally{if(serial===epoch)block(false)}
}
function click(event) {
  const btn=event.target.closest('button')
  if(!btn||btn.disabled)return
  const d=btn.dataset
  if(d.act==='close'){
    const canceled=busy
    if(busy){epoch++;block(false);if(info)$('#workspace').hidden=false}
    close()
    if(canceled && info?.watched)guard(true)
    return
  }
  if(busy||$('#app').classList.contains('verifying'))return
  if(d.act==='open'){dialog('Open local files',openForm(!!result));return}
  if(d.act==='reload'){close();load();return}
  if(d.act==='recover'){load(null,'',recoverable);return}
  if(!result)return
  if(d.role){
    role=d.role
    $('#workspace').classList.remove('show-list')
    render()
    return
  }
  if(d.filter){filter=d.filter;renderList();return}
  if(d.row!=null){select(Number(d.row));return}
  if(d.focus!=null){select(Number(d.focus));return}
  if(d.option!=null){add(result.actions[Number(d.option)].proposal);return}
  if(d.pair!=null){change([...result.scenario,...result.combinations[Number(d.pair)].proposals]);return}
  if(d.adjust!=null){editorFor(result.actions[Number(d.adjust)].proposal);return}
  if(d.save){save(d.save);return}
  switch(d.act){
    case 'clear':filter='all';$('#filter').value='';renderList();$('#filter').focus();break
    case 'back':$('#workspace').classList.add('show-list'); ($('#jobs [aria-pressed=true]')||$('#filter')).focus();break
    case 'evidence':dialog('Source records',evidence(result,selected()),true);break
    case 'export':dialog('Export review',exportForm(result));break
    case 'try':editorFor();break
    case 'sequence':editorFor({type:'sequence'});break
    case 'undo':change(history.at(-1) ?? result.scenario.slice(0,-1),'undo');break
    case 'discard':change([],'discard');break
    case 'print':save('print');break
  }
}
document.addEventListener('click',click)
document.addEventListener('submit',submit)
$('#filter').addEventListener('input',renderList)
$('#jobs').addEventListener('keydown',event=>{
  if(!['ArrowDown','ArrowUp','Home','End'].includes(event.key))return
  const entries=$$('#jobs [data-row]')
  const start=entries.indexOf(document.activeElement)
  if(start<0)return
  event.preventDefault()
  const target=event.key==='Home'?0:event.key==='End'?entries.length-1:
    Math.max(0,Math.min(entries.length-1,start+(event.key==='ArrowDown'?1:-1)))
  const index=Number(entries[target].dataset.row)
  if(!small.matches)select(index,false)
  $('#jobs [data-row="'+index+'"]')?.focus()
})
modal.addEventListener('cancel',event=>{
  event.preventDefault()
  modal.querySelector('[data-act=close]').click()
})
modal.addEventListener('change',event=>{
  if(event.target.id==='changeType')$('#fields').innerHTML=editorFields(result,selected(),event.target.value)
  if(event.target.id==='timing')for(const name of ['arrival','usable']){
    const el=$('#'+name)
    el.hidden=event.target.value!==name
    el.querySelector('input').disabled=el.hidden
    el.querySelector('input').required=!el.hidden
  }
})
document.addEventListener('visibilitychange',()=>guard(true))
window.addEventListener('afterprint',clearPrint)
window.addEventListener('focus',()=>guard(true))
window.addEventListener('pageshow',event=>{if(event.persisted)guard(true)})
setInterval(guard,3000)
load()
