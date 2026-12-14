import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { Monitor, Simulation, keys } from '../src/engine'

test('Drop 3 packets gives three false alarms, recovery and adaptive backoff', () => {
  const s = new Simulation()
  s.drop()
  s.advance(16)
  assert.deepEqual(
    s.monitor.rules.map((r) => r.online),
    [false, false, true, false],
  )
  s.advance(17)
  assert.equal(s.totalAlerts, 3)
  assert.equal(s.history.filter((h) => h.type === 'lost').length, 3)
  assert.ok(s.monitor.rules.every((r) => r.online))
  assert.ok(s.monitor.rules[3].timeout > 3)
  s.advance(39)
  assert.equal(s.monitor.rules[3].timeout, 2)
})

test('A stop lets packets in flight arrive, and a restart warms up from 3s', () => {
  const s = new Simulation()
  s.toggleDevice()
  s.advance(20)
  assert.equal(s.monitor.seq, 12)
  assert.deepEqual(
    s.monitor.rules.map((r) => Number(r.delay).toFixed(2)),
    ['2.56', '3.56', '5.56', '2.56'],
  )
  assert.match(s.explain(), /Fixed 2× and Adaptive/)
  assert.equal(s.totalAlerts, 0)
  assert.ok(s.monitor.rules.every((r) => !r.online))
  s.toggleDevice()
  s.advance(21)
  assert.equal(s.monitor.seq, 0)
  assert.ok(s.monitor.rules.every((r) => r.delay === null))
  assert.deepEqual(s.monitor.gaps, [])
  assert.equal(s.monitor.rules[3].timeout, 3)
  assert.ok(s.monitor.rules.every((r) => r.online))
  assert.equal(s.monitor.receive(21, 1, 13), false)
  assert.equal(s.monitor.receive(21, 2, 0), false)
  assert.equal(s.monitor.seen, 20.86)
})

test('Jitter reorders packets and older ones are ignored', () => {
  const s = new Simulation()
  s.toggleJitter()
  s.advance(16)
  assert.equal(s.monitor.seq, 14)
  assert.ok(s.history.some((h) => h.type === 'ignored'))
  assert.ok(s.totalAlerts > 0)
})

test('Expire before an equal-time arrival and clear history after long silence', () => {
  const m = new Monitor()
  for (let i = 0; i <= 6; i++) m.receive(i, 0, i)
  m.receive(8, 0, 8)
  assert.deepEqual(
    m.rules.map((r) => r.alerts),
    [1, 0, 0, 1],
  )
  m.receive(15, 0, 9)
  assert.equal(m.rules[3].timeout, 3)
  assert.equal(m.gaps.length, 0)
})

function csv(name: string) {
  const lines = readFileSync(new URL('../../results/final/' + name + '.csv', import.meta.url), 'utf8')
    .trim()
    .split(/\r?\n/)
  const heading = lines.shift()!.split(',')
  return lines.map((line) => {
    const row = line.split(',')
    return Object.fromEntries(heading.map((k, i) => [k, row[i]]))
  })
}
function id(row: Record<string, string>) {
  return [row.scenario, row.seed, row.interval_s, row.device].join('/')
}

test('All 90 Python trials match for each sender and detector', () => {
  // Express times in heartbeat intervals so all input cadences use the same model.
  const groups = new Map<string, { time: number; seq: number }[]>()
  for (const p of csv('packets')) {
    if (!p.arrival_at_s) continue
    if (!groups.has(id(p))) groups.set(id(p), [])
    groups.get(id(p))!.push({ time: +p.arrival_at_s / +p.interval_s, seq: +p.seq })
  }
  const summaries = csv('summary')
  assert.equal(groups.size, 360)
  assert.equal(summaries.length, 1440)
  for (const row of summaries) {
    const m = new Monitor()
    const stop = +row.stop_at_s / +row.interval_s
    const r = m.rules[keys.indexOf(row.detector)]
    const arrivals = groups.get(id(row))!.sort((a, b) => a.time - b.time)
    for (const p of arrivals.filter((a) => a.time < stop)) m.receive(p.time, 0, p.seq, stop)
    m.recordStop(stop)
    for (const p of arrivals.filter((a) => a.time >= stop)) m.receive(p.time, 0, p.seq, stop)
    m.expire(Infinity, stop)
    assert.equal(r.alerts, +row.false_offline_alerts, id(row))
    if (+row.already_offline_at_stop) assert.equal(r.delay, 'already offline', id(row))
    else {
      assert.ok(typeof r.delay === 'number', id(row))
      assert.ok(Math.abs(r.delay * +row.interval_s - +row.detection_delay_s) < 1e-8, id(row))
    }
  }
})

test('Stop records prior false alarms separately and handles deadlines on the boundary', () => {
  const s = new Simulation()
  s.drop()
  s.advance(15.86)
  s.toggleDevice()
  s.advance(23)
  assert.deepEqual(
    s.monitor.rules.map((r) => r.delay),
    ['already offline', 0, 2, 'already offline'],
  )
  assert.deepEqual(
    s.monitor.rules.map((r) => r.alerts),
    [1, 0, 0, 1],
  )
})

test('A late in-flight arrival revives a rule without replacing its first detection', () => {
  const m = new Monitor()
  m.receive(0, 0, 0)
  m.recordStop(1)
  m.receive(2.1, 0, 1, 1)
  assert.equal(m.rules[0].online, true)
  m.expire(10, 1)
  assert.equal(m.rules[0].delay, 1)
  assert.equal(m.rules[0].alerts, 0)
})

test('The adaptive explanation reflects actual history, then stays visible until the next action', () => {
  for (const [start, expected] of [
    [12.3, '4.4s'],
    [29.3, '3.8s'],
  ]) {
    const s = new Simulation()
    s.advance(Number(start))
    s.drop()
    s.advance(Number(start) + 4.7)
    assert.ok(s.learningNote.includes('2.0s to ' + expected))
    assert.equal(s.learning?.to, s.monitor.rules[3].timeout)
    s.advance(65)
    assert.ok(s.learningNote.includes('2.0s to ' + expected))
    s.toggleJitter()
    assert.equal(s.learningNote, '')
  }
})

test('Jitter explains rejected packets and confirms a new session after restart', () => {
  const s = new Simulation()
  s.toggleJitter()
  s.advance(16)
  assert.match(s.explain(), /Ignored #13 because #14/)
  assert.ok(s.learning)
  s.toggleDevice()
  s.advance(25)
  s.toggleDevice()
  s.advance(28)
  assert.match(s.explain(), /New session started/)
})
