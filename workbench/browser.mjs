import { chromium } from 'playwright-core'
import { spawn, execFileSync } from 'node:child_process'
import { once } from 'node:events'
import { mkdtempSync, readFileSync, renameSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import assert from 'node:assert/strict'

const dir = mkdtempSync(join(tmpdir(), 'weaver-browser-'))
const cli = (cmd, ...args) => JSON.parse(execFileSync('../bin/weaver', [cmd, dir, ...args]))
cli('init', '--world', '../examples/seam/world.json', '--tag', 'R0')
const server = spawn('../bin/weaver', ['serve', dir, '--port', '0'])
let browser
try {
  const { url } = JSON.parse((await once(server.stdout, 'data'))[0])
  browser = await chromium.launch({ channel: 'chrome', headless: true })
  const errors = []
  async function editor() {
    const page = await browser.newPage({ viewport: { width: 1280, height: 920 } })
    page.setDefaultTimeout(9000)
    page.on('pageerror', (e) => {
      console.error(e)
      errors.push(String(e))
    })
    await page.goto(url)
    await page.waitForFunction(() => document.querySelector('#head').textContent.length > 0)
    await page.waitForSelector('#newRun:enabled')
    return page
  }
  const a = await editor()
  await a.click('#newRun')
  await a.click('#confirm')
  await a.waitForSelector('#preview:enabled')
  if (process.env.WEAVER_SHOTS) await a.screenshot({ path: '../.cache/view.png', fullPage: true })
  const pin = async (page) => {
    await page.click('#pin')
    await page.click('#confirm')
    await page.waitForSelector('#pin:enabled')
  }
  await pin(a)
  await a.fill('#note', 'Check the split')
  await a.waitForSelector('#preview:enabled')
  await a.click('#grid', { position: { x: 45, y: (await a.locator('#grid').boundingBox()).height / 2 } })
  await a.waitForSelector('#commit:visible')
  if (process.env.WEAVER_SHOTS) await a.screenshot({ path: '../.cache/draft.png', fullPage: true })
  const candidate = (await a.textContent('#summary')).split('Candidate ')[1]
  assert.ok(candidate)
  for (const method of ['text', 'patch', 'field']) {
    await a.click('[data-method=' + method + ']')
    await a.click('#preview')
    await a.waitForSelector('#commit:visible')
    assert.equal((await a.textContent('#summary')).split('Candidate ')[1], candidate)
  }
  await a.click('[data-method=text]')
  await a.fill('#phrase', 'Stop wrapping the left and right edges.')
  await a.click('#preview')
  await a.waitForSelector('#readings:visible')
  assert.equal(await a.locator('#readings > div').count(), 3)
  assert.equal(await a.isVisible('#commit'), false)
  assert.match(await a.textContent('#readings'), /world · hypothetical/)
  assert.match(await a.textContent('#readings'), /Live cells  3 → 0 → 0/)
  if (process.env.WEAVER_SHOTS) await a.screenshot({ path: '../.cache/readings.png', fullPage: true })
  a.once('dialog', (d) => d.accept('Keep the same cells'))
  await a.click('#readings > div button')
  await a.waitForSelector('#commit:visible')
  assert.equal((await a.textContent('#summary')).split('Candidate ')[1], candidate)
  const b = await editor()
  await b.click('#preview')
  await b.waitForSelector('#commit:visible')
  await a.click('#commit')
  await a.waitForFunction(() => document.querySelector('#head').textContent === 'R1')
  await b.waitForFunction(() => document.querySelector('#head').textContent === 'R1')
  assert.match(await b.textContent('#alert'), /invalidated|Conflict|changed/)
  assert.equal(await b.isVisible('#commit'), false)
  await pin(a)
  await a.click('[data-view=query]')
  await a.click('#evaluate')
  await a.waitForFunction(() => document.querySelector('#output').textContent.includes('"value"'))
  assert.deepEqual(JSON.parse(await a.textContent('#output')).value, [
    { tick: 0, old: 1, new: 2 },
    [1, 0, 1],
  ])
  assert.equal(await a.locator('#queryTable tbody tr').count(), 3)
  a.on('dialog', (d) => d.accept())
  await a.click('#history button')
  await a.waitForFunction(() => document.querySelector('#head').textContent === 'R0')
  await a.reload()
  await a.waitForSelector('#preview:enabled')
  assert.equal(await a.inputValue('#note'), 'Check the split')
  await a.click('[data-view=reports]')
  await a.click('#compare')
  await a.waitForFunction(() => document.querySelector('#comparison').textContent.includes('new_counts'))
  assert.deepEqual(JSON.parse(await a.textContent('#comparison')).new_counts, [2, 1, 2])
  await a.setViewportSize({ width: 390, height: 820 })
  await a.click('[data-panel=world]')
  await a.click('#next')
  assert.match(await a.textContent('#tick'), /001/)
  assert.ok(await a.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  const refs = JSON.parse(readFileSync(join(dir, 'refs/main.json')))
  const r = JSON.parse(readFileSync(join(dir, 'runs', refs.runs['run-1'])))
  renameSync(join(dir, 'blobs', r.frames[1].blob), join(dir, 'removed'))
  await a.reload()
  await a.waitForSelector('#alert:visible')
  assert.match(await a.textContent('#alert'), /MISSING_FRAME.*tick 1/)
  assert.deepEqual(errors, [])
  console.log(
    'PASS browser edit equivalence, two editors, pin/restore, query, mobile timeline and missing tick',
  )
} finally {
  await browser?.close()
  server.kill()
  rmSync(dir, { recursive: true, force: true })
}
