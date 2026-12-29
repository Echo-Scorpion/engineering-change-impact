import {html, icon, date, money} from './views.js'

export function openForm(loaded) {
  return html`<p>Choose a snapshot, an equipment export, the original JSON plan or a set of four CSV files.</p>
    <form id="importForm">
      <label>Local source files
        <input required type="file" name="source" accept=".json,.csv" multiple aria-describedby="filesHelp">
      </label>
      <p class="muted" id="filesHelp">For CSV, select assemblies.csv, jobs.csv, receipts.csv and stock.csv together. Use a stable position for each component.</p>
      <p class="notice">${icon('info')}A browser import is a frozen copy. Reopen it after exporting changes. Files stay on this computer.</p>
      <div class="buttons"><button type="submit" class="primary">Review files</button>
        <button type="button" class="outline" data-act="reload">Open watched source</button></div>
    </form>
    ${loaded?html`<section>
      <h3>Recover or compare</h3>
      <p>Restore a saved review or scenario against this source. Or compare with an earlier snapshot.</p>
      <form id="restoreForm"><label>Saved JSON<input required type="file" name="saved" accept=".json"></label>
        <div class="buttons"><button type="submit" class="outline" name="mode" value="restore">Restore review</button>
        <button type="submit" class="outline" name="mode" value="compare">Compare snapshot</button></div>
      </form>
    </section>`:''}`
}
export function exportForm(r) {
  return html`<p>These files contain the selected evidence. Keep them with the local project. Recheck the basis before relying on a saved decision.</p>
    ${[['report','Case sheet','Printable HTML of the selected job and part.'],
        ['snapshot','Snapshot','Complete source data for an independent review.'],
        ['result','Review','Evidence and calculated outcomes for verification.'],
        ['scenario','Scenario','Just the changes and their input identity.'],
        ...(r.evidence.production.length?[['planning','Planning request','Day-level capacity evidence for a separate planner.']]:[])
       ].map(([key,title,note])=>html`<button type="button" data-save="${key}" class="exportrow">
        ${icon('download')}<span><strong>${title}</strong><span>${note}</span></span></button>`)}`
}
function select(options, selected) {
  return options.map(([key,title])=>html`<option value="${key}" ${selected===key?'selected':''}>${title}</option>`)
}
function number(name,label,value,minimum=1,required=true) {
  return html`<label>${label}<input type="number" name="${name}" value="${value ?? ''}" min="${minimum}" step="1" ${required?'required':''}></label>`
}
export function editor(r,row,init) {
  const available = r.receipts.length ? [['move','Earlier receipt']] : []
  if (r.evidence.substitutes.length) available.push(['substitute','Substitute'])
  if (r.evidence.offers.length) available.push(['source','Supplier quote'])
  if (r.evidence.routes.length) available.push(['route','Alternate route'])
  if (r.jobs.length>1) available.push(['sequence','Job priority'])
  if (!available.length) return html`<p>No eligible adjustments in this export. Add evidence for another job, open supply or an approved alternative.</p>`
  const chosen=init?.type || available[0][0]
  return html`<p>Test a change against every job. The original source stays untouched.</p>
    <form id="scenarioForm">
      <label>Change type<select name="type" id="changeType">${select(available,chosen)}</select></label>
      <div id="fields">${editorFields(r,row,chosen,init)}</div>
      <div class="buttons"><button type="submit" class="primary">Preview change ${icon('arrow')}</button>
        <button type="button" data-act="close" class="quiet">Cancel</button></div>
    </form>`
}
export function editorFields(r,row,type,init) {
  const ctx=r.evidence
  if(type==='move'){
    const lines=r.receipts.map(line=>{
      const taken=r.scenario.filter(x=>x.type==='move'&&x.line===line.id).reduce((n,x)=>n+x.qty,0)
      return {...line,qty:line.qty-taken}
    }).filter(line=>line.qty>0)
    const suggested=init || r.actions.find(x=>x.kind==='move' && x.proposal && x.part===row.part &&
      (x.job===row.job || x.also_for?.includes(row.job)))?.proposal
    const day=suggested?.usable || row.need
    const line=lines.find(x=>x.id===suggested?.line) || lines.find(x=>x.part===row.part) || lines[0]
    if(!line)return html`<p>No unadjusted receipt quantities left. Undo an earlier change to reconsider it.</p><input name="unavailable" hidden>`
    return html`<label>Receipt line<select name="line">${select(lines.map(x=>[x.id,x.id+' · '+x.qty+' '+x.part+' · '+x.usable]),line.id)}</select></label>
      ${number('qty','Pieces to move',suggested?.qty || Math.min(row.short||1,line.qty))}
      ${ctx.calendar?html`<label>Timing evidence<select name="timing" id="timing"><option value="usable">First usable date</option>
        <option value="arrival">Arrival at receiving</option></select></label>`:''}
      <label id="usable">First usable date<input type="date" required name="usable" value="${day}"></label>
      <label id="arrival" hidden>Local arrival time<input type="datetime-local" disabled name="arrival" value="${day}T09:00"></label>
      <p class="muted">A usable date assumes receiving and inspection have finished. ${ctx.calendar?'Arrival mode runs the working calendar. The default 09:00 is a test time. Verify it with the supplier.':'No working calendar was supplied.'}</p>
      ${ctx.currency?number('premium_minor',ctx.currency+' premium in minor units (optional)',null,0,false):''}`
  }
  if(type==='sequence'){
    const order=ctx.sequence || [...new Set(r.proposed.map(x=>x.job))]
    return html`<p>Set each position once. This also changes the order of capacity checks. Protected stock stays assigned.</p>
      ${order.map((key,i)=>html`<label>Priority ${i+1}<select name="priority">${select(order.map(j=>[j,'Job '+j]),key)}</select></label>`)}`
  }
  if(type==='substitute')return html`<label>Approval<select name="approval">${select(ctx.substitutes.map(x=>[x.id,x.id+' · job '+x.job+' · '+x.part+' → '+x.alternative+' · '+(x.reason||x.remaining+' available')]),init?.approval)}</select></label>
    ${number('qty','Original pieces to replace',init?.qty || row.short || 1)}<p>Subject to the approved position, ratio and revision.</p>`
  if(type==='source')return html`<label>Offer<select name="offer">${select(ctx.offers.map(x=>[x.id,x.id+' · '+x.supplier+' · '+x.part+' · '+(x.reason||money(r,x.price_minor)+' per pack')]),init?.offer)}</select></label>
    ${number('qty','Unsourced pieces requested',init?.qty || row.after?.unsourced || 1)}<p>Pack rounding may create excess. Existing supply remains assigned.</p>`
  if(type==='route')return html`<label>Approved route<select name="route">${select(ctx.routes.map(x=>[x.id,x.id+' · job '+x.job+' · '+(x.reason||x.resource)]),init?.route)}</select></label>`
}
export function actionFrom(form) {
  const data=new FormData(form)
  if(data.has('unavailable'))throw new Error('No remaining quantity. Undo a move first.')
  const action={type:data.get('type')}
  for(const key of ['line','usable','arrival','approval','offer','route'])if(data.has(key)) action[key]=data.get(key)
  for(const key of ['qty','premium_minor'])if(data.get(key)){
    action[key]=Number(data.get(key))
    if(!Number.isSafeInteger(action[key]))throw new Error('Enter whole quantities within the supported range.')
  }
  if(action.type==='sequence')action.order=data.getAll('priority')
  return action
}
export function difference(d) {
  return html`<p>${date(d.previous_date)} → ${date(d.current_date)} · ${d.superseded ? 'Earlier advice withdrawn' : 'Same input basis'}</p>
    <p>Changed fields · ${d.changed.join(', ')||'None'}</p>
    ${d.releases.map(x=>html`<p>Job ${x.job} · ${x.current?x.current.reason:'Release removed'}.
      ${x.current?html`${x.current.adopt} adopt and ${x.current.keep} retain. ${x.current.kept_serials.join(', ')}`:''}</p>`)}
    <section><h3>Coverage changes</h3>
      ${d.coverage.differences.length?d.coverage.differences.map(x=>html`<p><b>Job ${x.job} · ${x.part}</b><br>
        Short ${x.short_before} → ${x.short_after}. Unsourced ${x.unsourced_before} → ${x.unsourced_after}. On time ${x.on_time_before} → ${x.on_time_after}.</p>`):
        html`<p>No coverage differences.</p>`}
    </section><p>These comparisons use the two proposals, without any preview changes.</p>`
}
