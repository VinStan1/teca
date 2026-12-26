// Both ports are mapped to loopback in Test.ps1. The certificate belongs to the test container only.
const assert = require('node:assert/strict')
const {chromium} = require(process.env.TECA_PLAYWRIGHT)
const {randomUUID} = require('node:crypto')
const local = 'http://127.0.0.1:18731'
const remote = 'https://192.168.77.42:8743'
const container = process.env.TECA_TEST_CONTAINER
const password = randomUUID()
const out = process.env.TECA_REPORT

async function test(){
  assert.match(container,/^teca-collaudo-\d+$/)
  assert.equal((await (await fetch(local+'/api/v1/health')).json()).mode,'test')
  const browser = await chromium.launch({channel:'chrome',headless:true})
  const admin = await browser.newPage({locale:'it-IT',viewport:{width:1366,height:850}})
  admin.setDefaultTimeout(7500)
  let mobile
  try {
    await admin.goto(local+'/archivio')
    await admin.getByLabel('Password LAN').fill(password)
    await admin.getByRole('button',{name:'Attiva LAN'}).click()
    const qr=admin.locator('#rete img')
    await qr.waitFor()
    assert(await qr.evaluate(i=>i.decode().then(()=>i.naturalWidth>100)))
    assert.equal(await admin.locator('#rete code').innerText(),remote)
    await admin.screenshot({path:out+'/lan-settings.png'})
    mobile=await chromium.launch({channel:'chrome',headless:true,args:[
      '--host-resolver-rules=MAP 192.168.77.42:8743 127.0.0.1:18743, MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
      '--disable-background-networking','--no-proxy-server']})
    // The test CA is never installed on Windows. The backend suite verifies the TLS chain and IP.
    const page=await mobile.newPage({viewport:{width:390,height:844},locale:'it-IT',ignoreHTTPSErrors:true})
    page.setDefaultTimeout(8000)
    // Both origins use loopback. Let Chrome set the navigation headers itself.
    await page.goto(local)
    await page.locator('main').waitFor()
    await page.setContent('<a href="'+remote+'/">Apri Teca</a>')
    const navigation=page.waitForResponse(remote+'/')
    await page.getByRole('link',{name:'Apri Teca'}).click()
    const response=await navigation
    assert.equal(response.status(),200)
    assert.equal(await response.request().headerValue('sec-fetch-site'),'cross-site')
    const input=page.getByLabel('Password della collezione')
    await input.waitFor()
    await page.screenshot({path:out+'/lan-login.png'})
    async function login(){
      await input.fill(password)
      await page.getByRole('button',{name:'Accedi'}).click()
      await page.locator('main').waitFor()
    }
    await login()
    await page.getByText('LAN · Sola lettura',{exact:true}).waitFor()
    assert.equal(await page.getByRole('button',{name:'Aggiungi'}).count(),0)
    await page.screenshot({path:out+'/lan-read.png'})
    await admin.getByLabel('Modifica completa').check()
    await admin.getByRole('button',{name:'Applica modifiche'}).click()
    await admin.getByText('Attivo · Modifica completa',{exact:true}).waitFor()
    await page.reload()
    await login()
    await page.getByText('LAN · Modifica completa',{exact:true}).waitFor()
    await page.getByRole('button',{name:'Aggiungi'}).click()
    await page.locator('.dialog').waitFor()
    await page.getByRole('button',{name:'Chiudi'}).click()
    await page.getByRole('button',{name:'Esci da Teca'}).click()
    await input.waitFor()
    await admin.getByRole('button',{name:'Disattiva LAN'}).click()
    await admin.getByText('Disattivato',{exact:true}).waitFor()
    console.log('LAN, QR, login HTTPS, sola lettura, modifica e revoca OK')
  } finally {
    if(mobile)await mobile.close()
    await browser.close()
  }
}
test().catch(error=>{console.error(error);process.exitCode=1})
