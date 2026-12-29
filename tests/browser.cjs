/* Optional local UI acceptance. Requires an existing Playwright + Chromium installation. */
const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const {spawn} = require('node:child_process')
const {chromium} = require('playwright')
const root = path.resolve(__dirname,'..')
const project = process.env.APP_ROOT || root
const work = fs.mkdtempSync(path.join(os.tmpdir(),'change review '))
const folder=path.join(work,'cart sample')
const shots = path.join(root,'work','checks')
const pictures=process.env.CAPTURE_UI==='1'
if(pictures)fs.mkdirSync(shots,{recursive:true})
const fixture=name=>path.join(project,name)
fs.cpSync(fixture('examples/01-late-purchase'),folder,{recursive:true})

const actor=spawn(process.env.PYTHON || 'python',['-B','-S',process.env.REVIEW_APP || fixture('app.py'),folder,'--serve'],{
  windowsHide:true,stdio:['ignore','pipe','inherit'],cwd:root
})
const address=new Promise((resolve,reject)=>{
  const timer=setTimeout(()=>reject(Error('Local server startup timed out')),90000)
  actor.on('error',reject)
  actor.on('exit',code=>{clearTimeout(timer);reject(Error('Server stopped: '+code))})
  actor.stdout.on('data',buf=>{
    const url=buf.toString().match(/http:\/\/127\.0\.0\.1:\d+\//)
    if(url){clearTimeout(timer);resolve(url[0])}
  })
})
const errors=[]
let browser,page,base
const button=(name,scope=page)=>scope.getByRole('button',{name,exact:true})
const waitFor=locator=>locator.waitFor({state:'visible'})
const text=txt=>page.getByText(txt,{exact:true}).first()
async function shot(name,full=true){
  if(pictures)await page.screenshot({path:path.join(shots,name+'.png'),fullPage:full,animations:'disabled'})
}
async function checkLayout() {
  const widths=await page.evaluate(()=>[document.documentElement.scrollWidth,window.innerWidth])
  assert.ok(widths[0]<=widths[1]+1,'Page overflow: '+widths)
}
async function visibleBasis(label) {
  assert.ok(await page.locator('.source-note').isVisible(),'Keep source status visible at every width')
  assert.match(await page.locator('.source-note').innerText(),new RegExp(label+' · [a-f0-9]{8}'))
}
async function reviewWhileDelayed(){
  const snapshot=await download('Snapshot','earlier.json')
  let complete
  const held=new Promise(resolve=>{complete=resolve})
  const started=page.waitForRequest('**/api/compare')
  await page.route('**/api/compare',async route=>{
    const response=await route.fetch()
    await held
    await route.fulfill({response})
  },{times:1})
  await button('Open files').click()
  await dialog().locator('[name=saved]').setInputFiles(snapshot)
  await button('Compare snapshot').click()
  await started
  const disabled=await button('Compare snapshot').isDisabled()
  await page.keyboard.press('Escape')
  await button('Try a change').click()
  const finished=page.waitForResponse('**/api/compare')
  complete()
  await (await finished).finished()
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))))
  assert.equal(await page.locator('#dialogTitle').innerText(),'Try a change','A canceled comparison replaced the next form')
  assert.ok(disabled,'Prevent double submission while comparing')
  await page.keyboard.press('Escape')
  await button('Open files').click()
  await dialog().locator('[name=saved]').setInputFiles(snapshot)
  await button('Compare snapshot').click()
  await waitFor(text('Snapshot comparison'))
  assert.match(await page.locator('#dialogBody').innerText(),/Same input basis/)
  await page.keyboard.press('Escape')

  const original=path.join(folder,'stock.csv')
  const input=fs.readFileSync(original,'utf8')
  await button('Source records').click()
  await waitFor(page.locator('#dialogBody'))
  let allow
  const gate=new Promise(resolve=>{allow=resolve})
  const startedCheck=page.waitForRequest('**/api/basis')
  await page.route('**/api/basis',async route=>{
    await gate
    await route.continue()
  })
  fs.writeFileSync(original,input.replace('14,','13,'))
  try {
    await page.evaluate(()=>window.dispatchEvent(new Event('focus')))
    await startedCheck
    assert.equal(await page.locator('#review').isVisible(),false,'Conceal advice on return until the basis is verified')
    assert.equal(await page.locator('#dialogBody').isVisible(),false,'Conceal stale detail while checking')
    assert.ok(await dialog().getByRole('status').isVisible())
  }finally{allow()}
  await waitFor(text('Source changed'))
  await page.unroute('**/api/basis')
  fs.writeFileSync(original,input)
  await button('Reload source').click()
  await waitFor(button('Preview earlier availability'))
  console.log('PASS: canceled comparison, repeated submission and checking before returning to evidence')
}
async function checkContrast(){
  const readings=await page.evaluate(()=>{
    function luminance(rgb){
      const [r,g,b]=rgb.match(/[0-9.]+/g).slice(0,3).map(v=>{
        const s=Number(v)/255
        return s<=.04045?s/12.92:((s+.055)/1.055)**2.4
      })
      return .2126*r+.7152*g+.0722*b
    }
    const checks=['.badge','.option.leading .primary','.option.leading .tag','.access',
      '.job[aria-pressed="true"] .queue-state','.subtitle','#roles [aria-pressed="true"]',
      '.option .benefit','.muted','.swatch.delayed','.swatch.solid','.swatch.missing',
      '.effects summary','#filter','#filter:focus-visible']
    return checks.map(selector=>{
      const node=document.querySelector(selector)
      const boundary=selector==='#filter'
      const focus=selector.endsWith(':focus-visible')
      const graphic=selector.includes('.swatch')||boundary||focus
      let background=graphic?node.parentElement:node
      while (getComputedStyle(background).backgroundColor==='rgba(0, 0, 0, 0)')background=background.parentElement
      const style=getComputedStyle(node)
      const foreground=boundary?style.borderTopColor:focus?style.outlineColor:graphic?style.backgroundColor:style.color
      const canvas=getComputedStyle(background).backgroundColor
      const a=luminance(foreground), b=luminance(canvas)
      return {selector,foreground,canvas,ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05),threshold:graphic?3:4.5}
    })
  })
  if(pictures)fs.writeFileSync(path.join(shots,'contrast.json'),JSON.stringify(readings,null,2))
  for (const reading of readings)assert.ok(reading.ratio>=reading.threshold,JSON.stringify(reading))
  console.log('PASS: sampled contrast',readings.length,'checks')
}

async function importDocument(doc, name='fictional.json') {
  await button('Open files').click()
  await dialog().locator('[name=source]').setInputFiles({
    name,mimeType:'application/json',buffer:Buffer.from(JSON.stringify(doc))
  })
  await button('Review files').click()
  await dialog().waitFor({state:'hidden'})
  await waitFor(page.locator('#review h1'))
}

async function checkLongText(){
  const name='Ersatzteilfreigabe-Förderanlagenbaugruppe-Überarbeitungsstufe-009'
  const doc=JSON.parse(fs.readFileSync(fixture('prototype/carts.json'),'utf8'))
  doc.jobs[0].id=name
  doc.jobs[0].qty=123456789
  doc.receipts[0].id='Ligne-de-commande-de-réapprovisionnement-en-attente-de-contrôle'
  await importDocument(doc,name+'.json')
  assert.ok((await page.locator('#review h1').innerText()).includes(name))
  await page.setViewportSize({width:320,height:740})
  await checkLayout()
  await visibleBasis('Frozen copy')
  await shot('long-label',false)
  await page.setViewportSize({width:1090,height:850})
  await page.evaluate(()=>document.documentElement.style.fontSize='32px')
  assert.equal(await page.evaluate(()=>getComputedStyle(document.documentElement).fontSize),'32px')
  await checkLayout()
  await page.locator('#filter').fill('no-such-requirement')
  await waitFor(text('No matching requirements.'))
  await button('Clear filters').click()
  await waitFor(page.locator('#jobs [data-row]').first())
  await button('Source records').click()
  await page.keyboard.press('Tab')
  assert.ok(await page.evaluate(()=>document.activeElement.closest('dialog')!==null))
  await page.keyboard.press('Escape')
  await shot('large-text',false)
  await page.evaluate(()=>document.documentElement.style.removeProperty('font-size'))
  await page.setViewportSize({width:1360,height:920})
  console.log('PASS: long identifiers, large counts, empty filter, modal tab order and doubled root text size')
}
async function checkDisplacement(){
  const doc={
    stock:{P:{on_hand:0,held:0}},
    assemblies:{R:{pin:['P',1]}},
    jobs:[{id:'A',qty:2,need:'2027-01-12',before:'R',after:'R'},
          {id:'B',qty:1,need:'2027-01-13',before:'R',after:'R'}],
    receipts:[{id:'L1',part:'P',qty:1,usable:'2027-01-13'},
              {id:'L2',part:'P',qty:2,usable:'2027-01-15'}]
  }
  await importDocument(doc)
  await button('Planner').click()
  await button('Try priority').click()
  await dialog().locator('[name=priority]').first().selectOption('B')
  await dialog().locator('[name=priority]').last().selectOption('A')
  await button('Preview change').click()
  await waitFor(text('Check harm to job A'))
  assert.match(await page.locator('#scenario').innerText(),/1 delayed from 2027-01-13 to 2027-01-15/)
  await shot('priority-loss')
  await button('Undo').click()
  await text('Check harm to job A').waitFor({state:'hidden'})
  await button('Buyer').click()

  const source=JSON.parse(fs.readFileSync(fixture('samples/bearings.json'),'utf8'))
  source.inventory[1].count=0
  source.context.calendar.inspection_minutes=75
  for(const bid of source.context.offers)bid.arrival='2027-01-13T14:30'
  await importDocument(source)
  await page.locator('#jobs button').filter({hasText:'A03'}).first().click()
  await button('Try a change').click()
  await dialog().locator('#changeType').selectOption('source')
  await dialog().locator('[name=offer]').selectOption('Q-24')
  await dialog().locator('[name=qty]').fill('1')
  await button('Preview change').click()
  await waitFor(button('Discard scenario'))
  assert.match(await page.locator('.option').filter({hasText:'Foam Works'}).innerText(),/Estimated use Thu, Jan 14/)
  assert.match(await page.getByRole('table',{name:'Supplier offers'}).innerText(),/2027-01-14 09:00/)
  console.log('PASS: priority loss and next available supplier inspection on screen')
}
async function checkSharedReceipt(){
  await importCase('samples/three-jobs')
  const doc=JSON.parse(fs.readFileSync(await download('Snapshot','timing.json'),'utf8'))
  doc.context={plant:'Example',as_of:'2027-01-11',
    calendar:{id:'Day shift',weekdays:[1,2,3,4,5],start:'08:00',cutoff:'15:00',
      end:'16:00',inspection_minutes:30,closed:[],inspection_closed:[]}}
  await importDocument(doc)
  await page.locator('#jobs button').filter({hasText:'Job 43'}).click()
  await button('Preview earlier availability').click()
  await waitFor(button('Preview recovery for 2 jobs'))
  const lead=page.locator('.options article').first()
  await button('Adjust',lead).click()
  const timing=dialog().locator('[name=timing]')
  await timing.selectOption('arrival')
  assert.equal(await dialog().locator('[name=arrival]').inputValue(),'2027-01-13T09:00')
  await button('Preview change').click()
  await waitFor(text('Restored coverage on job 42, 43'))
  await button('Undo').click()
  await waitFor(button('Preview recovery for 2 jobs'))
  await button('Adjust',page.locator('.options article').nth(1)).click()
  await dialog().locator('[name=qty]').fill('1')
  await button('Preview change').click()
  await waitFor(button('Preview shared improvement'))
  assert.match(await lead.innerText(),/Wed, Jan 13[\s\S]*Job 42.*1 CLIP still short/)
  assert.match(await lead.innerText(),/Job 43.*2 of 2/)
  await shot('partial-follow-up')
  await button('Preview shared improvement').click()
  await waitFor(text('Restored coverage on job 43'))
  assert.match(await page.locator('#jobs button').filter({hasText:'Job 42'}).innerText(),/1 short/)
  console.log('PASS: arrival date retained and partial recovery visible on both jobs')
}

const dialog=()=>page.getByRole('dialog')
async function importCase(caseName,success=true){
  const file=fixture(caseName)
  const list=fs.statSync(file).isDirectory()?fs.readdirSync(file).filter(p=>p.endsWith('.csv')).map(p=>path.join(file,p)):[file]
  await button('Open files').click()
  await dialog().locator('input[name=source]').setInputFiles(list)
  await button('Review files').click()
  await dialog().waitFor({state:'hidden'})
  if(success){
    await waitFor(page.locator('#review h1'))
    assert.match(await page.locator('#source').innerText(),/Frozen copy/)
  }else await waitFor(text('Check the evidence'))
}
async function download(title,name) {
  await button('Export').click()
  const event=page.waitForEvent('download')
  await dialog().getByRole('button',{name:new RegExp('^'+title)}).click()
  const item=await event
  const dest=path.join(work,name)
  await item.saveAs(dest)
  return dest
}
async function stopOnChange(){
  const original=path.join(folder,'stock.csv')
  const input=fs.readFileSync(original,'utf8')
  await page.route('**/api/review',async route=>{
    const response=await route.fetch()
    fs.writeFileSync(original,input.replace('14,','13,'))
    await route.fulfill({response})
  },{times:1})
  await button('Preview earlier availability').click()
  await waitFor(text('Source changed'))
  assert.equal(await page.locator('#review').innerText(),'')
  assert.equal(await button('Export').isDisabled(),true)
  await shot('stale')
  fs.writeFileSync(original,input)
  await button('Reload source').click()
  await waitFor(button('Preview earlier availability'))
  assert.equal(await page.locator('#scenario').innerText(),'')
}
async function verify() {
  base=await address
  browser=await chromium.launch({headless:true,timeout:180000,args:['--disable-gpu']})
  const context=await browser.newContext({viewport:{width:1360,height:920},reducedMotion:'reduce',acceptDownloads:true})
  page=await context.newPage()
  page.setDefaultTimeout(45000)
  page.on('pageerror',e=>errors.push(e.message))
  page.on('console',msg=>{
    if (msg.type()==='error' && !msg.text().includes('Failed to load resource'))errors.push(msg.text())
  })
  await page.route('**/*',route=>{
    if (route.request().url().startsWith(base))return route.continue()
    errors.push('Unexpected non-local request')
    return route.abort()
  })
  await page.goto(base)
  await waitFor(button('Preview earlier availability'))
  assert.match(await page.locator('h1').innerText(),/Job 42.*CLIP/)
  assert.match(await page.locator('.benefit').innerText(),/\+2 on time/)
  await checkLayout()
  await page.locator('#filter').focus()
  await checkContrast()
  await page.locator('#filter').blur()
  await shot('buyer')
  await reviewWhileDelayed()
  await button('Source records').focus()
  await page.keyboard.press('Enter')
  await waitFor(page.getByRole('dialog'))
  assert.match(await page.locator('#dialogBody').innerText(),/assemblies.csv · record 9/)
  await page.keyboard.press('Escape')
  assert.equal(await page.evaluate(()=>document.activeElement.dataset.act),'evidence')
  await page.locator('#jobs button').first().focus()
  await page.keyboard.press('ArrowDown')
  assert.match(await page.locator('h1').innerText(),/Job 41/)
  await page.keyboard.press('ArrowUp')
  await button('Preview earlier availability').click()
  await waitFor(text('Restored coverage on job 42'))
  await shot('preview')
  await button('Discard scenario').click()
  await waitFor(button('Preview earlier availability'))
  await button('Planner').click()
  await checkLayout()
  await shot('planner')
  await button('Engineering').click()
  await waitFor(text('Changed positions'))
  await shot('engineering')
  await button('Buyer').click()
  await page.setViewportSize({width:390,height:840})
  await checkLayout()
  await shot('mobile')
  await button('All requirements').click()
  await page.locator('#jobs button').last().click()
  assert.match(await page.locator('h1').innerText(),/Job 41/)
  await page.setViewportSize({width:320,height:700})
  await checkLayout()
  await visibleBasis('Watched')
  await page.setViewportSize({width:1360,height:920})
  await page.reload()
  await waitFor(button('Preview earlier availability'))
  assert.deepEqual(errors,[])
  console.log('PASS: buyer, planner, engineering, keyboard, recovery, 320 and 390 px')

  await stopOnChange()
  await button('Adjust').click()
  await dialog().locator('[name="qty"]').fill('4')
  await button('Preview change').click()
  await waitFor(dialog().locator('.warning'))
  assert.equal(await dialog().locator('[name="qty"]').inputValue(),'4')
  await dialog().locator('[name="qty"]').fill('1')
  await button('Preview change').click()
  await waitFor(text('Partial recovery'))
  await page.route('**/api/review',route=>route.abort(),{times:1})
  await button('Undo').click()
  await waitFor(button('Recover last preview'))
  await button('Recover last preview').click()
  await waitFor(text('Partial recovery'))
  const saved=await download('Review','saved.json')
  const parsed=JSON.parse(fs.readFileSync(saved,'utf8'))
  assert.equal(parsed.after.at(-1).late,1)
  await button('Undo').click()
  await text('Partial recovery').waitFor({state:'hidden'})
  await waitFor(button('Preview earlier availability'))
  await button('Open files').click()
  await dialog().locator('input[name=saved]').setInputFiles(saved)
  await button('Restore review').click()
  await waitFor(text('Partial recovery'))
  await button('Discard scenario').click()
  await waitFor(button('Preview earlier availability'))
  const paper=await download('Case sheet','sheet.html')
  const content=fs.readFileSync(paper,'utf8')
  assert.ok(content.includes('PO-72/1') && !content.includes('<script'))
  const sheet=await page.context().newPage()
  await sheet.setContent(content)
  const pdf=await sheet.pdf({format:'Letter',printBackground:true})
  assert.equal((pdf.toString('latin1').match(/\/Type\s*\/Page\b/g)||[]).length,1)
  if(pictures)fs.writeFileSync(path.join(shots,'case-sheet.pdf'),pdf)
  await sheet.close()
  console.log('PASS: stale response, partial quantity, invalid edit, undo, restore and PDF')
  await importCase('samples/three-jobs')
  // L1 alone restores the selected job 42. Job 43 needs both lines.
  const lead=page.locator('.options article').first()
  assert.match(await lead.innerText(),/L1[\s\S]*Still short on 43/)
  await page.locator('#jobs button').filter({hasText:'Job 43'}).click()
  assert.ok(await lead.getByText('Two changes together').isVisible())
  await button('Preview both changes').click()
  await waitFor(text('Restored coverage on job 42, 43'))
  await button('Undo').click()
  await text('Restored coverage on job 42, 43').waitFor({state:'hidden'})
  await page.locator('#jobs button').filter({hasText:'Job 43'}).click()
  await waitFor(text('No on-time gain'))
  await button('Preview earlier availability').click()
  await waitFor(page.locator('#scenario').getByRole('heading',{name:'No on-time gain'}))
  assert.match(await page.locator('#scenario').innerText(),/42 · CLIP · 2 earlier.*2027-01-14.*still late/)
  assert.match(await page.locator('#scenario').innerText(),/43 · CLIP · 2 earlier.*2027-01-15.*still late/)
  await waitFor(button('Preview recovery for 2 jobs'))
  assert.match(await lead.innerText(),/L1[\s\S]*Wed, Jan 13[\s\S]*Restores coverage for jobs 42, 43/)
  await shot('ineffective')
  await button('Preview earlier availability').click()
  await waitFor(text('Restored coverage on job 43'))
  assert.match(await page.locator('#scenario').innerText(),/Still short on job 42/)
  await button('Undo').click()
  await waitFor(button('Preview recovery for 2 jobs'))
  await button('Preview recovery for 2 jobs').click()
  await waitFor(text('Restored coverage on job 42, 43'))
  assert.match(await page.locator('#scenario').innerText(),/All material needs covered/)
  await button('Undo').click()
  await waitFor(button('Preview recovery for 2 jobs'))
  console.log('PASS: after L2, L1 Thursday restores only 43, Wednesday restores both, and both undo')
  await button('Try a change').click()
  await dialog().locator('select[name=line]').selectOption('L1')
  await dialog().locator('input[name=usable]').fill('2027-01-13')
  await dialog().locator('input[name=qty]').fill('2')
  await button('Preview change').click()
  await waitFor(text('Restored coverage on job 42, 43'))
  await button('Planner').click()
  await shot('two-lines')
  await button('Discard scenario').click()
  await waitFor(button('Preview earlier availability'))
  await button('Buyer').click()
  await importCase('examples/03-paths-cancel')
  await button('Engineering').click()
  const positions=await page.locator('#review').innerText()
  assert.ok(positions.includes('left')&&positions.includes('right')&&positions.includes('Total demand is unchanged'))
  await importCase('examples/05-duplicate-slot',false)
  assert.match(await page.locator('#alert').innerText(),/Which position/)
  assert.match(await page.locator('#alert').innerText(),/Record 11/)
  await button('Reload source').click()
  await waitFor(text('Changed positions'))
  await button('Buyer').click()
  await importCase('samples/bearings.json')
  await page.setViewportSize({width:320,height:700})
  await visibleBasis('Frozen copy')
  await checkLayout()
  await page.setViewportSize({width:1360,height:920})
  await waitFor(button('Preview substitute'))
  const swap=page.locator('.option').filter({has:button('Preview substitute')})
  const consequences=swap.locator('details')
  await consequences.locator('summary').focus()
  await page.keyboard.press('Enter')
  await waitFor(consequences.locator('p').first())
  assert.match(await consequences.innerText(),/USD 2.00/)
  assert.match(await consequences.innerText(),/B-16 · idle stock 3 → 2/)
  assert.match(await consequences.innerText(),/A03 · Late.*2027-01-15/)
  await shot('alternative')
  await button('Preview substitute').click()
  await waitFor(text('Partial recovery'))
  await waitFor(button('Preview earlier availability'))
  await button('Preview earlier availability').click()
  await waitFor(text('Restored coverage on job A03'))
  await button('Planner').click()
  await page.setViewportSize({width:375,height:760})
  await checkLayout()
  await button('Engineering').click()
  await checkLayout()
  await page.setViewportSize({width:1360,height:920})
  await button('Buyer').click()
  await importCase('samples/erp/serial-split.json')
  assert.match(await page.locator('.why').innerText(),/1 of 2 units/)
  await button('Source records').click()
  assert.match(await page.locator('#dialogBody').innerText(),/1 adopt CART-B, 1 keep CART-A/)
  assert.match(await page.locator('#dialogBody').innerText(),/Adopt 0100.*Keep 0099/)
  await page.keyboard.press('Escape')
  await importCase('samples/erp/inspection.json')
  await waitFor(text('Check inspection on R1'))
  await importCase('samples/erp/work-center.json')
  await waitFor(text('Production still constrained'))
  await button('Preview earlier availability').click()
  await waitFor(button('Preview route'))
  await button('Preview route').click()
  await waitFor(text('Restored coverage on job 42'))
  await button('Planner').click()
  await shot('capacity')
  const packet=await download('Planning request','planning.json')
  assert.equal(JSON.parse(fs.readFileSync(packet,'utf8')).operations[0].first_slot,'2027-01-13')
  console.log('PASS: three jobs, retained paths, missing mapping, bearing alternative, inspection and capacity')
  await button('Buyer').click()
  await checkSharedReceipt()
  await checkDisplacement()
  await checkLongText()
  assert.deepEqual(errors,[])
}
verify().catch(async error=>{
  console.error(error,errors)
  if(page)await shot('ui-failure').catch(()=>{})
  process.exitCode=1
}).finally(async()=>{
  if(browser)await browser.close()
  if(actor.exitCode===null && actor.signalCode===null && actor.pid){
    const ended=new Promise(resolve=>actor.once('exit',resolve))
    actor.kill()
    await ended
  }
  // The temporary fixture contains only fictional copies made for this test.
  assert.equal(path.dirname(path.resolve(work)),path.resolve(os.tmpdir()))
  assert.match(path.basename(work),/^change review [a-zA-Z0-9]{6}$/)
  fs.rmSync(work,{recursive:true,force:true,maxRetries:4,retryDelay:500})
})
