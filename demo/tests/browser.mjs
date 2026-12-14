import { chromium } from 'playwright'
import { preview } from 'vite'
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'

const server = process.env.DEMO_URL
  ? null
  : await preview({ preview: { host: '127.0.0.1', port: 4189 } })
const url = process.env.DEMO_URL || server.resolvedUrls.local[0]
const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL || undefined })
const errors = []
const csv = (file) =>
  readFileSync(new URL('../../results/final/' + file + '.csv', import.meta.url), 'utf8')
    .trim()
    .split(/\r?\n/)
    .slice(1)
    .map((line) => line.split(','))
try {
  const page = await browser.newPage({ viewport: { width: 1366, height: 768 } })
  page.setDefaultTimeout(8000)
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('response', (r) => {
    if (r.status() >= 400) errors.push(r.url())
  })
  assert.equal((await page.goto(url)).status(), 200)
  const text = (selector) => page.locator(selector).allTextContents()
  const press = (key) => page.keyboard.press(key)
  const click = (selector) => page.locator(selector).click()
  const wait = (selector) => page.locator(selector).first().waitFor()
  await wait('.badge')
  await page.evaluate(() => document.fonts.ready)
  assert.equal(await page.locator('.badge').count(), 4)
  for (const width of [320, 375, 390, 768, 1024, 1366, 1440]) {
    await page.setViewportSize({
      width,
      height: { 320: 568, 375: 812, 390: 844, 768: 1024, 1366: 768 }[width] || 900,
    })
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width)
    if (width <= 390) {
      assert.deepEqual(await text('#compact span'), Array(4).fill('Online'))
      assert.ok(
        await page
          .locator('#compact')
          .evaluate((el) => el.getBoundingClientRect().bottom <= innerHeight),
      )
    }
    assert.ok(
      await page.evaluate(() =>
        [...document.querySelectorAll('.buttons button, .rule, .datum')].every(
          (el) => el.scrollWidth <= el.clientWidth + 1,
        ),
      ),
    )
  }
  console.log('Seven viewport widths fit')
  await page.setViewportSize({ width: 390, height: 844 })
  await page.locator('#pause').focus()
  await press('Space')
  const t = await text('#clock')
  await page.waitForTimeout(1100)
  assert.deepEqual(t, await text('#clock'))
  await press('Enter')
  await press('Tab')
  assert.ok(await page.locator('#reset').evaluate((el) => el === document.activeElement))
  await press('Enter')
  await press('Tab')
  await press('Space')
  await wait('.rule:nth-child(2).offline')
  assert.deepEqual(await text('.badge'), ['Offline', 'Offline', 'Online', 'Offline'])
  assert.deepEqual(await text('#compact span'), ['Offline', 'Offline', 'Online', 'Offline'])
  assert.ok(
    await page.locator('#compact').evaluate((el) => el.getBoundingClientRect().bottom <= innerHeight),
  )
  assert.ok((await text('#sent'))[0] !== (await text('#accepted'))[0])
  await wait('#explanation:text("Signal restored")')
  assert.match((await text('#learning'))[0], /from 2.0s to [34]\.\ds/)
  assert.ok(await page.locator('.adjusted').isVisible())
  assert.deepEqual(await text('.alerts b'), ['1', '1', '0', '1'])
  await click('#jitter')
  await wait('.legend.late:not([hidden])')
  await click('#jitter')
  await click('#reset')
  await click('#stop')
  await wait('.rule:nth-child(3).offline')
  assert.deepEqual(await text('.badge'), Array(4).fill('Offline'))
  assert.deepEqual(await text('.alerts b'), Array(4).fill('0'))
  assert.deepEqual(await text('#sender-state'), ['Sender stopped'])
  const measured = (await text('.count strong')).map(parseFloat)
  assert.ok(measured[0] > 0 && measured[0] === measured[3])
  assert.ok(Math.abs(measured[2] - measured[0] - 3) < 1e-6)
  assert.deepEqual(await text('.count span'), Array(4).fill('after stop'))
  await click('#stop')
  await wait('.rule:not(.offline)')
  assert.equal(await page.locator('.recorded').count(), 0)
  assert.match((await text('#explanation'))[0], /New session/)
  assert.deepEqual(await text('.badge'), Array(4).fill('Online'))
  console.log('Keyboard, pause, drop, recovery, jitter, stop, restart all passed')
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.setViewportSize({ width: 375, height: 812 })
  await click('#reset')
  await wait('#flights b')
  assert.equal(
    await page
      .locator('#flights b')
      .first()
      .evaluate((el) => el.style.left),
    '50%',
  )
  await click('a[href="#results"]')
  const findings = new Set()
  for (const scenario of ['clean', 'burst-loss', 'jitter']) {
    for (const interval of ['1.0', '2.0', '0.5']) {
      await click('#conditions label:has([value="' + scenario + '"])')
      await click('#interval label:has([value="' + interval + '"])')
      const rows = csv('detector_metrics').filter((r) => r[0] === scenario && r[1] === interval)
      assert.deepEqual(await text('#chart .datum strong'), [
        ...rows.map((r) => (+r[6]).toFixed(2)),
        ...rows.map((r) => (+r[10]).toFixed(2) + ' s'),
      ])
      assert.deepEqual(
        await text('#chart .datum small'),
        rows.map((r) => r[8] + '/' + r[3] + ' stops'),
      )
      const finding = (await text('#finding'))[0]
      findings.add(finding)
      if (scenario === 'jitter' && interval === '0.5')
        assert.ok(['0.63 s', '23.38', '13 of 40'].every((v) => finding.includes(v)))
      const expected = [...rows.map((r) => +r[6] / 25), ...rows.map((r) => +r[10] / 12)]
      const widths = await page
        .locator('#chart .track div')
        .evaluateAll((els) => els.map((e) => parseFloat(e.style.width) / 100))
      assert.equal(widths.length, 8)
      assert.ok(widths.every((w, i) => Math.abs(w - expected[i]) < 0.00001))
      const traffic = csv('traffic_metrics').find((r) => r[0] === interval)
      assert.deepEqual(await text('.rate.selected span'), [+traffic[2] + ' packets/s'])
      assert.deepEqual(await text('.rate.selected small'), [(+traffic[3]).toFixed(2) + ' B/s'])
    }
  }
  assert.equal(findings.size, 9)
  await click('nav a[href="#method"]')
  assert.ok(await page.locator('.build').isVisible())
  await click('details:first-of-type summary')
  await wait('details[open] p')
  assert.deepEqual(errors, [])
  console.log(
    'Reduced motion, all nine chart settings, navigation and technical details passed at ' + url,
  )
} finally {
  await browser.close()
  await server?.close()
}
