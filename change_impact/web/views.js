// Only markup constructed from static templates can bypass text escaping.
class Markup {
  constructor(text) { this.text = text }
  toString() { return this.text }
}
function escaped(value) {
  if (value instanceof Markup) return value.text
  if (Array.isArray(value)) return value.map(escaped).join('')
  if (value == null || value === false) return ''
  return String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&#39;')
}
export function html(strings, ...values) {
  return new Markup(strings.reduce((s, t, i) => s + t + escaped(values[i]), ''))
}
const paths = {
  folder:'M3 6a2 2 0 012-2h5l2 3h7a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2Z M3 10h18',
  download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  file:'M6 3h8l5 5v13H6z M14 3v6h5 M9 13h7 M9 17h5',
  close:'M5 5l14 14M19 5 5 19', search:'M17 10a7 7 0 11-14 0a7 7 0 0114 0M15 15l6 6',
  left:'M20 12H4l7-7M4 12l7 7', arrow:'M4 12h16l-7-7m7 7-7 7',
  check:'M4 13l5 5L20 6', down:'M6 9l6 6 6-6',
  calendar:'M4 5h16v16H4z M8 3v4 M16 3v4 M4 10h16 M8 15h2 M14 15h2',
  info:'M21 12a9 9 0 11-18 0a9 9 0 0118 0M12 16v-5M12 8h.02',
  alert:'M12 4 2 20h20zM12 10v4m0 3h.01', undo:'M3 10h11c9 0 9 10 1 10h-4M8 5l-5 5 5 5',
  refresh:'M4 10a8 8 0 0114-3l2 3m0-6v6h-6M20 14a8 8 0 01-14 3l-2-3m0 6v-6h6',
  plus:'M12 4v16M4 12h16', print:'M6 8V3h12v5M6 17H3V9h18v8h-3M6 14h12v7H6zM17 11h1',
  box:'M3 7l9-4 9 4v10l-9 4-9-4zm0 0 9 4 9-4M12 11v10M7.5 5l9 4',
  edit:'M5 15L16 4l4 4L9 19l-5 1zM13 7l4 4', clock:'M21 12a9 9 0 11-18 0a9 9 0 0118 0 M12 7v5l4 2',
  shield:'M12 3l8 3v5c0 5-4 8-8 10-4-2-8-5-8-10V6zM8 12l3 3 5-6'
}
export function icon(name) {
  return html`<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`
}
export const date = (iso, full = false) => !iso ? '—' : new Intl.DateTimeFormat('en-US', {
  weekday: full ? 'long' : 'short', month: full ? 'long' : 'short', day: 'numeric',
  ...(full ? {year:'numeric'} : {}), timeZone:'UTC'
}).format(new Date(iso.slice(0,10) + 'T00:00:00Z'))
export const money = (r, n) => n == null || !r.evidence.currency ? 'Not priced' :
  r.evidence.currency + ' ' + Math.floor(Math.abs(n) / 100).toLocaleString('en-US')
    .padStart(1,'0').replace(/^/, n < 0 ? '−' : '') + '.' + String(Math.abs(n) % 100).padStart(2,'0')
const signed = n => n > 0 ? '+' + n : String(n)
export const shortage = row => row ? row.unsourced + row.late : 0
export const rowKey = row => JSON.stringify([row.job, row.part])
const jobFor = (r, id) => r.jobs.find(job => job.id === id)
const coverage = row => row ? row.on_time + ' of ' + row.required : '—'
const description = item => item ? item.qty + ' ' + item.part : 'Absent'
const kindNames = {stock:'Free stock', protected:'Protected stock', cleared:'Cleared',
  inspection:'Pending inspection', scenario:'Scenario', scheduled:'Scheduled'}
const stateNames = {new:'New shortage',existing:'Existing shortage',worse:'Worse',
  improved:'Improved', resolved:'Resolved', restored:'Restored',ready:'Covered',removed:'Removed',
  scheduled:'Scheduled', forecast:'Forecast only'}
const productionStatus = {late:'Late',missing_supply:'No material source',beyond_horizon:'No slot in horizon',conditional:'Conditional'}
const matches = (v, row) => v.job === row.job && v.part === row.part
export function rowsFor(r) {
  const store = new Map()
  for (const side of ['before','proposed','after','findings']) {
    for (const row of r[side]) {
      const key = rowKey(row)
      if (!store.has(key)) store.set(key, {key,job:row.job,part:row.part,need:row.need})
      store.get(key)[side]=row
    }
  }
  return [...store.values()].map(row => {
    const {after,proposed,findings} = row
    row.short = shortage(after)
    row.state = row.short ? findings?.state || 'new' :
      shortage(proposed) ? 'restored' : findings ? 'resolved' :
      !after ? 'removed' : after.forecast_on_time ? 'forecast' :
      after.scheduled_on_time ? 'scheduled' : 'ready'
    return row
  }).sort((a,b) => Number(!!b.short)-Number(!!a.short) || (a.need < b.need ? -1 : a.need > b.need ? 1 : 0))
}
export function badge(row) {
  const warn = row.short > 0
  return html`<span class="badge ${warn?'bad':row.after?.confirmation_gap?'pending':'good'}">${icon(warn?'clock':row.after?.confirmation_gap?'info':'check')}${stateNames[row.state]}</span>`
}
export function queueRow(row,selected,index) {
  return html`<button type="button" class="job" data-row="${index}" aria-pressed="${String(selected)}">
      <span class="line"><strong>Job ${row.job}</strong> <span class="due">${date(row.need)}</span></span>
      <span class="line"><span class="mono">${row.part}</span><span class="queue-state ${row.short?'warn':''}">${row.short ? row.short + ' short' : stateNames[row.state]}</span></span>
    </button>`
}
function meter(row) {
  if (!row || !row.required) return html`<p>No remaining requirement for this part.</p>`
  const bins = [row.confirmed_on_time,row.on_time-row.confirmed_on_time,row.late,row.unsourced]
  const names = ['solid','provisional','delayed','missing']
  let x=0
  const bands=bins.map((n,index) => {
    const start=x
    x+=n*600/row.required
    return html`<rect x="${start}" y="0" height="12" width="${x-start}" class="${names[index]}"/>`
  })
  const gaps=row.required<=20 ? Array.from({length:row.required-1},(_,i)=>
    html`<rect x="${(i+1)*600/row.required-1.5}" y="0" height="12" width="3" fill="white"/>`) : []
  return html`<section class="numbers" aria-label="Coverage on need date">
      <div class="metrics ${row.required>=100000?'large':''}">
        <div><strong>${row.on_time}<small> of ${row.required}</small></strong><span><i class="swatch solid"></i>On time</span></div>
        <div><strong class="${row.late?'warn':''}">${row.late}</strong><span><i class="swatch delayed"></i>Late</span></div>
        <div><strong class="${row.unsourced?'danger':''}">${row.unsourced}</strong><span><i class="swatch missing"></i>Unsourced</span></div>
      </div>
      <svg class="meter" viewBox="0 0 600 12" preserveAspectRatio="none" aria-hidden="true">${bands}${gaps}</svg>
      ${bins[1] ? html`<p class="fine"><i class="swatch solid"></i> ${bins[0]} confirmed · <i class="swatch provisional"></i> ${row.scheduled_on_time} scheduled · ${row.forecast_on_time} forecast or simulated. Verify readiness before release.</p>` : ''}
    </section>`
}

function earlierSupply(effect) {
  return effect.differences.map(d=>d.earlier_supply.map(t=>html`<p>Job ${d.job} · ${d.part} · ${t.qty} earlier from ${t.from} to ${t.to}, still late.</p>`))
}
function impacts(r,effect) {
  const names={idle_stock:'idle stock',unused_protected:'protected',unused_incoming:'incoming',unused_pending:'in inspection'}
  return html`<details class="effects"><summary>Compare whole plan</summary>
    <p>Incremental cost · ${money(r,effect.cost_minor)}. ${effect.net_avoided_minor!=null ? 'Net delay cost avoided '+money(r,effect.net_avoided_minor)+'.' : 'Net benefit unknown.'}</p>
    ${effect.differences.length?table('Impact on requirements',['Job · part','Short','No source','Confirmed on time'],
      effect.differences.map(d=>html`<tr><th scope="row">${d.job} · ${d.part}</th>
      <td>${d.short_before} → ${d.short_after}</td><td>${d.unsourced_before} → ${d.unsourced_after}</td>
      <td>${d.confirmed_before} → ${d.confirmed_after}</td></tr>`)):html`<p>Material allocations unchanged.</p>`}
    ${effect.losses.map(d=>d.delayed_supply.map(t=>html`<p class="warn">Job ${d.job} · ${d.part} · ${t.qty} delayed from ${t.from} to ${t.to}.</p>`))}
    ${earlierSupply(effect)}
    ${effect.stock_changes.length ? html`<p><strong>Unused quantities in this workload</strong></p>
      ${effect.stock_changes.map(s=>html`<p>${s.part} · ${Object.keys(names).filter(k=>s.before[k]!==s.after[k]).map(k=>names[k]+' '+s.before[k]+' → '+s.after[k]).join(' · ')}</p>`)}` :
      html`<p>Unused quantities unchanged.</p>`}
    ${effect.unmodeled_jobs.length?html`<p>Capacity unverified for ${effect.unmodeled_jobs.join(', ')}.</p>`:''}
    ${effect.production_restored.length?html`<p>Conditional slot recovered for ${effect.production_restored.join(', ')}.</p>`:''}
    ${effect.later_slots.length?html`<p class="warn">Later or lost slots on ${effect.later_slots.join(', ')}.</p>`:''}
    ${effect.production_limits.map(t=>html`<p class="warn">Job ${t.job} · ${productionStatus[t.status]} · ${t.first_slot||'No slot'} · due ${t.due}</p>`)}
    <p class="muted">Compared with the current review. Verify supplier, inspection and kit readiness.</p>
  </details>`
}
function optionCard(r,item,idx,first) {
  const {kind,qty,outcome,effect} = item
  const bid=r.evidence.offers.find(b=>b.id===item.proposal?.offer)
  const field=kind==='move'
  const heading={
    move:html`${item.line} <span>· ${qty} ${item.part}</span>`,
    inspect:html`Check inspection on ${item.arrival}`,
    investigate:html`Investigate ${qty} unsourced ${item.part}`,
    replan:html`Recheck availability of ${item.line}`,
    substitute:html`Use ${item.replacement_qty} ${item.alternative} <span>on job ${item.target_job}</span>`,
    route:html`Review route ${item.route}`,
    source:html`${item.supplier} ${item.packs?html`<span>· ${item.packs} ${item.packs===1?'pack':'packs'}</span>`:''}`
  }[kind]
  let note=''
  if (field) note=html`<div class="dates"><s>${date(item.usable)}</s> ${icon('arrow')} <strong>${date(item.need)}</strong> <span>first usable</span></div>`
  if (kind==='inspect') note=html`<p>${qty} arrived on ${item.line}. Forecast usable ${date(item.usable)}. Confirm clearance separately.</p>`
  if (kind==='investigate') note=html`<p>Only this amount lacks an assigned supply. Keep delayed units out of a new request.</p>`
  if (kind==='source' && bid) note=html`<p>${qty} without a source. ${item.pieces} in packs, ${item.excess} above request. Estimated use ${date(item.usable)}. ${money(r,item.cost_minor)}.</p>`
  if (kind==='substitute') note=html`<p>Replace ${qty} ${item.part} at ${item.slots.join(' / ')}. Approval ${item.proposal?.approval || 'requires review'}.</p>`
  if (kind==='replan') note=html`<p>${qty} late. Check the source and the production sequence.</p>`
  const label={effective:'Restores coverage',partial:'Partial recovery',none:item.also_for?.length?'Helps another job':'No on-time gain',
    capacity:'Production still constrained',displaces:'Displaces other work',blocked:'Unavailable'}[outcome]
  const loss=effect?[...new Set([...effect.losses.map(d=>d.job),...effect.later_slots])]:[]
  const shared=!!item.also_for?.length
  const gains=shared ? effect.differences.filter(d=>d.part===item.part && d.gain>0) : []
  const overview=effect ? html`<p class="benefit">
      ${kind==='route'?label:kind==='substitute'?html`<b>Shortfall reduced by ${item.gain}</b> for job ${item.job}`:html`<b>${signed(item.gain)} on time</b> for job ${item.job}`}
      ${shared && effect.restored_jobs.length?html` · Restores coverage for ${effect.restored_jobs.length===1?'job':'jobs'} ${effect.restored_jobs.join(', ')}`:''}
      ${loss.length?html` · <b class="danger">Check job ${loss.join(', ')}</b>`:html` · No other job loses coverage`}
      ${effect.remaining_jobs.length?html` · Still short on ${effect.remaining_jobs.join(', ')}`:''}
      ${outcome==='capacity'?html` · <b>Check the production slot</b>`:''}
    </p>` : ''
  const primary=first && ['effective','partial'].includes(outcome)
  const title=shared ? (effect.restored_jobs.length>1?'Preview recovery for '+effect.restored_jobs.length+' jobs':'Preview shared improvement') :
    field?'Preview earlier availability':kind==='substitute'?'Preview substitute':kind==='route'?'Preview route':'Preview offer'
  return html`<article class="option ${primary?'leading':''}">
    <div class="line"><span class="tag">${({move:'Existing receipt',source:'Supplier quote',substitute:'Approved substitute',route:'Alternate route',inspect:'Physical receipt',investigate:'Supply gap',replan:'Timing check'})[kind]}</span>
    ${label?html`<span class="outcome ${outcome==='effective'?'':'warn'}">${label}</span>`:''}</div>
    <h3 id="action-${idx}">${heading}</h3>${note}${overview}
    ${gains.map(d=>html`<p>Job ${d.job} · ${d.on_time_before} → ${d.on_time_after} of ${d.required_after} on time${d.short_after?' · '+d.short_after+' '+d.part+' still short':''}.</p>`)}
    ${item.reason?html`<p>${item.reason}</p>`:''}
    ${effect?impacts(r,effect):''}
    ${effect && effect.break_even_minor != null?html`<p>Modeled delay cost avoided ${money(r,effect.break_even_minor)}. ${effect.net_avoided_minor!=null ? 'Net ' + money(r,effect.net_avoided_minor) + '.' : 'Premium unconfirmed.'}</p>`:''}
    ${item.proposal?html`<div class="buttons"><button class="${primary?'primary':'outline'}" type="button" data-option="${idx}" aria-describedby="action-${idx}">${title} ${icon('arrow')}</button>
      ${field?html`<button type="button" data-adjust="${idx}" aria-describedby="action-${idx}" class="quiet">${icon('edit')}Adjust</button>`:''}</div>`:''}
  </article>`
}
function jointOptions(r,row,lead) {
  return r.combinations.map((pair,i)=>{
    const {effect,proposals} = pair
    if (!effect.restored_jobs.includes(row.job) && !effect.production_restored.includes(row.job))return ''
    return html`<article class="option joint ${i===lead?'leading':''}">
      <div class="tag">Two changes together</div>
      <h3>${effect.restored_jobs.length?'Restore job coverage · '+effect.restored_jobs.join(', '):'Restore production timing'}</h3>
      <ol id="pair-${i}">${proposals.map(a=>html`<li>${actionName(a)}</li>`)}</ol>
      <p>${effect.production_restored.length?'Production slot recovered for '+effect.production_restored.join(', ')+'. ':''}
        ${effect.remaining_jobs.length?'Still short on job '+effect.remaining_jobs.join(', ')+'.':'All material needs covered.'}
        No modeled losses. ${money(r,effect.cost_minor)}.</p>
      ${impacts(r,effect)}
      <div class="buttons"><button type="button" class="${i===lead?'primary':'outline'}" aria-describedby="pair-${i}" data-pair="${i}">Preview both changes ${icon('arrow')}</button></div>
    </article>`
  })
}
function options(r,row) {
  const items=r.actions.map((item,i)=>({item,i})).filter(({item})=>
    matches(item,row) || (item.kind==='route'&&item.job===row.job) ||
    (item.part===row.part && item.also_for?.includes(row.job)))
  const best=r.combinations.findIndex(p=>p.effect.restored_jobs.includes(row.job) || p.effect.production_restored.includes(row.job))
  const lead=best>=0 && !items.some(x=>x.item.outcome==='effective') ? best : -1
  const pairs=jointOptions(r,row,lead)
  const safe=!row.short && row.after?.confirmation_gap
  const note=row.short ? 'No verified recovery for this requirement. Check missing dates and constraints.' :
    safe ? 'Verify forecast availability before releasing the job.' : 'No supply action indicated for this requirement.'
  return html`<section class="options">
    <div class="line"><h2>${items.length||best>=0?'Actions to review':'Supply review'}</h2>
      <button data-act="try" class="quiet" type="button">${icon('plus')}Try a change</button></div>
    ${lead>=0?pairs[lead]:''}
    ${items.length ? items.map(({item,i},j)=>optionCard(r,item,i,j===0&&lead<0)) : best>=0 ? '' :
      html`<div class="notice">${icon(row.short?'alert':safe?'info':'check')}<span>${note}</span></div>`}
    ${row.after?.late && !row.after.unsourced?html`<p class="muted">The quantity is sourced. Confirm the usable date and inspection before considering any new purchase.</p>`:''}
    ${pairs.filter((_,i)=>i!==lead)}
    ${r.evidence.omitted_options || r.evidence.omitted_pairs ? html`<p class="warning">${r.evidence.omitted_options} individual options and ${r.evidence.omitted_pairs} pairs need manual preview. This comparison is incomplete.</p>`:''}
  </section>`
}
function railDiagram(r, job, part) {
  // Draw real positions only for the two-rail example with one fastener occurrence on each side.
  const sides=['before','after'].map(side=>r.requirements[side].filter(x=>x.job===job.id))
  if(sides.some(rows=>rows.length!==2 || rows.some((x,i)=>x.slots.length!==2 ||
    x.slots[0]!==['left','right'][i]||x.slots[1]!=='fastener'||x.part!==part||
    x.units!==job.qty||x.qty%x.units||x.qty/x.units>6))) return ''
  function schematic(rows) {
    const counts=rows.map(x=>x.qty/x.units)
    const nodes=counts.map((count,i)=>Array.from({length:count},(_,idx)=>{
      const y=count===1?47:19+56*idx/(count-1)
      const previous=sides[0][i].qty/job.qty
      const added=previous===2&&count===3 ? idx===1 : idx>=previous
      return html`<circle cx="${i?103:21}" cy="${y}" r="6" fill="${added?'#ae4900':'#006a60'}" />
        <circle cx="${i?103:21}" cy="${y}" r="2" fill="white" />`
    }))
    return html`<figure>
      <svg viewBox="0 0 124 94" aria-hidden="true">
        <path d="M21 19H103V75H21Z" fill="#f6fbfa" stroke="#618985" stroke-width="2"/>
        <path d="M21 10V84M103 10V84" stroke="#7fa7a3" stroke-width="11" />
        <path d="M21 10V84M103 10V84" stroke="#c6ded9" stroke-width="9"/>${nodes}
      </svg>
      <figcaption>${rows[0].revision} · ${counts[0]+counts[1]}<span class="sr-only"> (${counts[0]} left, ${counts[1]} right)</span></figcaption>
    </figure>`
  }
  return html`<div class="diagram" aria-label="Parts on one cart">${schematic(sides[0])} ${icon('arrow')} ${schematic(sides[1])}</div>`
}

function why(r,row) {
  const risk=r.proposed_findings.find(x=>matches(x,row)) || row.findings
  const drivers=risk?.drivers || []
  const job=jobFor(r,drivers[0]?.job || row.job)
  const balance=r.stock[row.part]
  const competing=r.proposed.filter(x=>x.part===row.part && x.job!==row.job)
  const changed=r.changes.filter(c=>c.job===job.id && (c.before?.part===row.part||c.after?.part===row.part))
  const assumptions=r.evidence.reservations?.filter(x=>x.part===row.part) || []
  const physical=balance.on_hand-balance.held
  const ready=r.proposed.find(x=>matches(x,row))
  const source=competing.find(x=>x.job===job.id)
  const stockUsed=source?.allocations.filter(x=>['stock','protected','cleared'].includes(x.kind)).reduce((n,x)=>n+x.qty,0)
  const chart=railDiagram(r,job,row.part)
  return html`<section class="why">
    <div class="line"><h2>Why this result</h2><button type="button" data-act="evidence" class="quiet">${icon('file')}Source records</button></div>
    <div class="reason ${chart?'illustrated':''}">
      ${chart}
      <div>
        ${drivers.length ? drivers.map(d=>{
          const j=jobFor(r,d.job)
          const release=r.evidence.effectivity.find(x=>x.job===d.job)
          const count=release?.keep ? release.adopt+' of '+j.qty+' units' : j.qty+(j.qty===1?' unit':' units')
          return html`<strong>Job ${j.id} · ${j.before} → ${j.after}</strong>
            <p>${d.changes.map(i=>r.changes[i].slots.join(' / ')).join(', ')} · ${signed(d.delta)} ${row.part} across ${count}.</p>
            ${release?.keep?html`<p>${release.release} · ${release.keep} keep ${j.before}. See source records for the release scope.</p>`:''}`
        }) : changed.length ? html`<strong>${changed.length} changed ${changed.length===1?'position':'positions'} on job ${job.id}</strong>
          <p>${changed.map(c=>c.slots.join(' / ')).join(', ')}. ${row.before?.required===row.proposed?.required?'Total demand is unchanged.':'Check the engineering comparison.'}</p>` :
          html`<strong>Job ${row.job} · ${jobFor(r,row.job).after}</strong><p>No net revision change driving this requirement.</p>`}
        <p>${balance.on_hand} in stock − ${balance.held} held = ${physical} unheld. ${stockUsed?html`Job ${job.id} takes ${stockUsed} under the proposed plan.`:''}
          ${assumptions.map(a=>html`${a.qty} protected for job ${a.job}. `)}
          ${ready?html`Job ${row.job} has ${coverage(ready)} on time before any scenario.`:''}</p>
      </div>
    </div>
  </section>`
}
function table(label,heads,body) {
  return html`<div class="table" tabindex="0" role="region" aria-label="${label}">
    <table><caption class="sr-only">${label}</caption><thead><tr>${heads.map(t=>html`<th scope="col">${t}</th>`)}</tr></thead>
      <tbody>${body}</tbody></table></div>`
}
const countAs = value => value ? value.on_time + ' / ' + value.required : '—'
function coverageTable(r,rows,row) {
  const list=rows.slice().sort((a,b)=>r.after.findIndex(x=>matches(x,a))-r.after.findIndex(x=>matches(x,b)))
  return html`<section><div class="line"><h2>Coverage by job</h2>
      <button type="button" class="quiet" data-act="sequence">${icon('edit')}Try priority</button></div>
    <p class="muted">On time / required. ${r.evidence.sequence ? 'Scenario priority order.' : 'Earliest need first, then job ID.'}</p>
    ${table('Coverage by job',['Job / part','Need','Original','Proposed','Review','Late','Unsourced'],
      list.map(x=>html`<tr class="${x.key===row.key?'selected':''}">
        <th scope="row"><button type="button" class="link" data-focus="${rows.indexOf(x)}">${x.job} · ${x.part}</button></th>
        <td>${x.need}</td><td>${countAs(x.before)}</td><td>${countAs(x.proposed)}</td>
        <td><b>${countAs(x.after)}</b></td><td>${x.after?.late ?? 0}</td><td>${x.after?.unsourced ?? 0}</td>
      </tr>`))}
    </section>`
}
function allocations(r,row) {
  const assigned=row.after?.allocations || []
  const balance=r.stock[row.part]
  return html`<section><h2>Supply for job ${row.job}</h2>
    <p class="muted">${row.part} · ${balance.on_hand} physical · ${balance.held} held · ${row.after?.confirmed_on_time || 0} confirmed on time for this job</p>
    ${assigned.length ? table('Assigned supply',['Source','Evidence','Quantity','First usable','Timing'],assigned.map(a=>html`
      <tr><th scope="row">${a.receipt || 'On hand'}</th><td>${kindNames[a.kind]} ${a.order?html`· ${a.order}`:''}</td>
      <td>${a.qty}</td><td>${a.usable || 'Stock'}</td><td class="${a.late?'warn':''}">${a.late?'Late':'On time'}</td></tr>`)) :
      html`<p>No material allocated.</p>`}
    ${r.evidence.reservations?.filter(v=>v.part===row.part).map(v=>html`<p>Job ${v.job} protects ${v.qty} ${v.part}. ${v.unused_after} unused, still protected.</p>`)}
    </section>`
}
function production(r) {
  const tasks=r.evidence.production
  if (!tasks.length) return html`<section><h2>Production readiness</h2><p class="notice">${icon('info')}Capacity and kit handoff are unverified. Add resource days and operations to estimate slots.</p></section>`
  return html`<section><h2>Production readiness</h2><p class="muted">Shared daily minutes. A conditional day still requires a kit and a confirmed shift.</p>
    ${table('Production',['Job','Resource','Material','First slot','Due','Status','Kit'],tasks.map(t=>html`
      <tr><th scope="row">${t.job}</th><td>${[t.resource,...(t.also||[]).map(x=>x.resource)].join(' + ')}</td>
      <td>${t.material_day || 'Missing'}</td><td>${t.first_slot||'—'}</td><td>${t.due}</td>
      <td class="${t.status!=='conditional'?'warn':''}">${productionStatus[t.status]}</td><td>${t.kit}</td></tr>`))}
    ${tasks.map(t=>t.limits.length ? html`<p>Job ${t.job} · ${t.limits.map(v=>v.day+' lacks minutes on '+v.resources.join(', ')).join('. ')}.</p>`:'')}
    </section>`
}
function exposure(r) {
  return html`<section><h2>Unused stock</h2>
    <p class="muted">Within these orders only. Check other demand before treating a balance as obsolete.</p>
    ${table('Unused material',['Part','Original','Proposed','Review','Unused protected','Unused incoming','Unused pending'],r.exposure.map(v=>html`
      <tr><th scope="row">${v.part}</th><td>${v.before.idle_stock}</td><td>${v.proposed.idle_stock}</td><td>${v.after.idle_stock}</td>
        <td>${v.after.unused_protected}</td><td>${v.after.unused_incoming}</td><td>${v.after.unused_pending}</td></tr>`))}
    </section>`
}

function releaseDetails(r,rule) {
  return html`<div class="rowtext">
      <strong>Job ${rule.job} · ${rule.release} · ${rule.approved?'Approved':'Not approved'}</strong>
      <p>${rule.adopt} adopt ${rule.revision}, ${rule.keep} keep ${jobFor(r,rule.job).before}. ${rule.reason}.</p>
      <p class="muted">${rule.plant} · Build ${rule.effective_on} · From ${rule.start}
        ${rule.until ? 'until ' + rule.until + ' (exclusive)' : ''}</p>
      ${rule.configuration?html`<p>Approved configuration · ${rule.configuration}</p>`:''}
      ${rule.all_units?html`<p>Scope · Entire job.</p>`:''}
      ${rule.serials?html`<p>Serials ${rule.serial_from}–${rule.serial_through} inclusive. Adopt ${rule.applicable_serials.join(', ') || 'none'}. Keep ${rule.kept_serials.join(', ') || 'none'}.</p>`:''}
      ${rule.lots?html`<p>Eligible lots ${rule.lots.join(', ')} · Retained ${Object.keys(rule.kept_lots).join(', ') || 'none'}</p>`:''}
      </div>`
}
function engineering(r) {
  const rules=r.evidence.effectivity
  return html`<section><h2>Revision applicability</h2>
    ${rules.length ? rules.map(rule=>releaseDetails(r,rule)) : html`<p class="notice">${icon('info')}The export specifies revisions directly. No release approval or serial scope was supplied.</p>`}
  </section>
  <section><h2>Changed positions</h2>
    ${r.changes.length ? table('Changed positions',['Job','Slot path','Original','Revision','Delta'],r.changes.map(x=>html`
      <tr><th scope="row">${x.job}</th><td>${x.slots.join(' / ')}</td>
      <td>${description(x.before)}</td><td>${description(x.after)}</td>
      <td>${x.before?.part===x.after?.part?signed(x.after.qty-x.before.qty):'Part change'}</td></tr>`)) :
      html`<p>No occurrence-level changes in the applicable build.</p>`}
  </section>`
}
function alternatives(r) {
  const {offers,substitutes,routes} = r.evidence
  if (!offers.length && !substitutes.length && !routes.length) return ''
  return html`<section><h2>Alternative evidence</h2>
    ${substitutes.map(a=>html`<p>${a.id} · Job ${a.job}, ${a.revision}, ${a.slots.join(' / ')} · ${a.replace} ${a.part} for ${a.with} ${a.alternative}.
      ${a.reason || ('Approved · '+a.remaining+' eligible pieces remaining')}.</p>`)}
    ${routes.map(x=>html`<p>${x.id} · Job ${x.job}, ${x.resource} · ${x.reason||'Approved'} · ${money(r,x.cost_minor)}</p>`)}
    ${offers.length?table('Supplier offers',['Supplier','Part / pack','Lead','First usable','Min / step / max','Pack price','Reliability','Eligibility'],offers.map(b=>html`
      <tr><th scope="row">${b.supplier} · ${b.id}</th><td>${b.part} · ${b.pack_size||'?'} / ${b.unit}</td><td>${b.lead_days} d</td><td>${b.first_usable.replace('T',' ')}</td>
      <td>${b.minimum} / ${b.multiple} / ${b.max_packs}</td><td>${money(r,b.price_minor)}</td>
      <td>${b.reliability_bp!=null ? (b.reliability_bp / 100) + '%' : 'Unknown'}</td><td>${b.reason || 'Eligible'}</td></tr>`)):''}
    ${offers.length?html`<p class="muted">Supplier figures are supplied evidence. Quotes are unconfirmed. Only supply gaps can use new packs.</p>`:''}
  </section>`
}
export function view(r,rows,row,role) {
  const job=jobFor(r,row.job)
  const split=r.evidence.effectivity.find(x=>x.job===job.id && x.adopt && x.keep)
  const revision=split ? split.adopt+' × '+job.after+' · '+split.keep+' × '+job.before :
    job.before===job.after?job.after+' unchanged':job.before+' → '+job.after
  const summary=html`<div class="titleblock">
    <div class="line"><div class="jobname"><h1>Job ${row.job} <span>/</span> ${row.part}</h1> ${badge(row)}</div>
    <button data-act="print" type="button" class="icon-only" title="Print case sheet" aria-label="Print case sheet">${icon('print')}</button></div>
    <div class="subtitle"><span>${icon('calendar')} Need ${date(row.need,true)}</span><span class="sep">·</span><span>${revision}</span></div>
  </div>`
  const body=role==='engineer' ? [engineering(r),why(r,row),coverageTable(r,rows,row),alternatives(r),options(r,row)] :
    role==='planner' ? [coverageTable(r,rows,row),production(r),allocations(r,row),options(r,row),exposure(r),why(r,row)] :
      [options(r,row),why(r,row),allocations(r,row),alternatives(r),production(r)]
  return html`${summary}${meter(row.after)}${body}
    <div class="endline"><button data-act="evidence" class="quiet" type="button">${icon('file')}All evidence</button>
    <span>${r.policy} · ${r.mapping}</span></div>`
}
export function actionName(a) {
  switch (a.type) {
    case 'move':return a.line+' · '+a.qty+(a.usable?' usable '+a.usable:' arriving '+a.arrival)
    case 'source':return a.offer+' · '+a.qty+' requested'
    case 'substitute':return a.approval+' · replace '+a.qty
    case 'sequence':return 'Priority '+a.order.join(' → ')
    case 'route':return 'Route '+a.route
    case 'slots':return 'Proposed days · '+a.provider
  }
}
export function scenarioPanel(r) {
  if (!r.scenario.length) return ''
  const effect=r.effect
  const harm=[...new Set([...effect.losses.map(d=>d.job),...effect.later_slots])]
  const improvement=effect.differences.some(d=>d.gain>0)
  const heading=harm.length ? 'Check harm to job '+harm.join(', ') :
    effect.restored_jobs.length ? 'Restored coverage on job '+effect.restored_jobs.join(', ') :
    effect.production_restored.length ? 'Production slot restored' :
    improvement ? 'Partial recovery' : 'No on-time gain'
  return html`<section class="preview ${harm.length?'harm':''}">
    <div class="line"><span class="tag">Scenario · ${r.scenario.length} ${r.scenario.length===1?'change':'changes'}</span>
      <div class="buttons"><button type="button" data-act="undo" class="quiet">${icon('undo')}Undo</button>
      <button type="button" data-act="discard" class="outline">Discard scenario</button></div>
    </div>
    <h2>${heading}</h2>
    ${earlierSupply(effect)}
    ${effect.losses.map(d=>html`<p><b>${d.job} · ${d.part}</b> ${d.loss_reasons.map(k=>({
      more_short:'Short '+d.short_before+' → '+d.short_after,source_lost:'Unsourced '+d.unsourced_before+' → '+d.unsourced_after,
      confirmation_lost:'Confirmed '+d.confirmed_before+' → '+d.confirmed_after,
      later_supply:d.delayed_supply.map(t=>t.qty+' delayed from '+t.from+' to '+t.to).join(', ')
    })[k]).join(' · ')}</p>`)}
    <p>${effect.remaining_jobs.length?'Still short on job '+effect.remaining_jobs.join(', ')+'.':'All material needs covered in this scenario.'}
      ${effect.production_displaced.length?' Production displaced on '+effect.production_displaced.join(', ')+'.':''}
      ${!r.evidence.production.length?' Production capacity unverified.':''}
      ${r.evidence.production.filter(t=>t.status!=='conditional').map(t=>html` Job ${t.job} · ${productionStatus[t.status]}.`)}
    </p>
    ${effect.cost_minor != null && r.evidence.currency ? html`<p>Extra cost ${money(r,effect.cost_minor)}.
      ${effect.net_avoided_minor!=null ? 'Net delay cost avoided '+money(r,effect.net_avoided_minor)+'.' : 'Delay benefit unknown.'}</p>`:
      html`<p>No complete cost comparison.</p>`}
    <details><summary>Changes and consequences</summary><ol>${r.scenario.map(a=>html`<li>${actionName(a)}</li>`)}</ol>
      ${table('Whole-plan replay',['Job · part','On time','Now','Short','Now','No source now'],effect.differences.map(x=>html`
        <tr><th scope="row">${x.job} · ${x.part}</th><td>${x.on_time_before}</td><td>${x.on_time_after}</td>
        <td>${x.short_before}</td><td>${x.short_after}</td><td>${x.unsourced_after}</td></tr>`))}
      <p>Compared with the proposal. No orders changed.</p>
    </details>
  </section>`
}

export function evidence(r,row) {
  const lookup=(name,key)=>r.records[name]?.[key] ? name+'.csv · record '+r.records[name][key]:name+' / '+key
  const contributing=new Set([...r.requirements.before,...r.requirements.after].filter(t=>t.part===row.part).map(t=>t.job))
  const jobs=r.jobs.filter(j=>j.id===row.job || contributing.has(j.id))
  const releases=new Map(r.evidence.effectivity.map(x=>[x.job,x]))
  const calendar=r.evidence.calendar
  return html`<p class="tag">Job ${row.job} · ${row.part}</p>
    <p>${r.evidence.configuration||'No configuration supplied'} · ${r.evidence.plant||'No plant specified'} · ${r.evidence.as_of||'Undated export'}</p>
    <section><h3>Job records</h3>
    ${jobs.map(j=>html`<p><b>${lookup('jobs',j.id)}</b><br>Job ${j.id} · ${j.qty} × ${j.before}${releases.has(j.id)?'':' → '+j.after} · Need ${j.need}</p>
      ${releases.has(j.id)?releaseDetails(r,releases.get(j.id)):''}`)}</section>
    <section><h3>Demand by position</h3>
    ${['before','after'].map(side=>html`<h4>${side==='before'?'Original':'Reviewed'}</h4>
    ${r.requirements[side].filter(x=>x.job===row.job||x.part===row.part).map(x=>html`<div class="rowtext">
      <strong>Job ${x.job} · ${x.units} × ${x.revision} · ${x.qty} ${x.part}</strong>
      ${x.path.map(s=>html`<p>${s.record?html`<b>assemblies.csv · record ${s.record}</b> · `:''}
          ${s.parent} / ${s.slot} → ${s.factor} × ${s.child}</p>`)}
      ${x.approval?html`<p>${x.approval} replaces ${x.replaces} original units.</p>`:''}
    </div>`)}`)}</section>
    <section><h3>Stock and receipts</h3>
      <p><b>${lookup('stock',row.part)}</b> · ${r.stock[row.part].on_hand} physical · ${r.stock[row.part].held} held</p>
      ${r.receipts.filter(x=>x.part===row.part).map(x=>html`<p><b>${lookup('receipts',x.id)}</b><br>${x.id} · ${x.qty} open · usable ${x.usable}</p>`)}
      ${r.evidence.orders?.filter(x=>x.part===row.part).map(po=>html`<p>${po.id} · ${po.qty} ordered − ${po.cancelled||0} canceled − ${po.arrivals.reduce((s,a)=>s+a.qty,0)} received = ${po.open} open.</p>
        ${po.arrivals.map(a=>html`<p>${a.id} · ${a.qty} arrived ${a.arrived} · ${a.cleared?'Cleared '+a.cleared:'Awaiting inspection · forecast '+a.forecast}</p>`)}`)}
      ${calendar?html`<p>${calendar.id} · Local receiving ${calendar.start} until ${calendar.cutoff} exclusive. ${calendar.inspection_minutes} staffed inspection minutes. Shift ends ${calendar.end}.</p>
        <p>Closed ${calendar.closed.join(', ')||'none listed'} · No inspection ${calendar.inspection_closed.join(', ')||'none listed'}.</p>`:''}
    </section>
    ${allocations(r,row)}
    <section><h3>Review identity</h3>
      <p>${r.mapping} · ${r.policy}. Stock after holds and reservations, then earliest usable supply. Earlier claims keep late lines. Same-day use counts.</p>
      <p>${r.evidence.sequence?'Chosen priority '+r.evidence.sequence.join(' → '):'Earliest need first, then job ID.'}</p>
      <p>Basis<br><code>${r.basis}</code></p><p>Scenario<br><code>${r.scenario_id}</code></p>
      ${Object.entries(r.sources).map(([source,id])=>html`<p>${source}<br><code>${id}</code></p>`)}
    </section>`
}
