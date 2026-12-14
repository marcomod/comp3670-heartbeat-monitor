import '@fontsource/ibm-plex-sans/latin-400.css'
import '@fontsource/ibm-plex-sans/latin-500.css'
import '@fontsource/ibm-plex-sans/latin-600.css'
import '@fontsource/ibm-plex-mono/latin-500.css'
import './style.css'
import {
  createIcons,
  createElement,
  Pause,
  Play,
  RotateCcw,
  ArrowUpRight,
  ArrowDown,
  Unplug,
  Shuffle,
  Square,
  Info,
  Radio,
  ListOrdered,
  Timer,
} from 'lucide'
import { Simulation, names } from './engine'
import './results'

const $ = <T extends HTMLElement = HTMLElement>(selector: string) => document.querySelector<T>(selector)!
function set(el: HTMLElement, value: string) {
  if (el.textContent !== value) el.textContent = value
}
createIcons({
  icons: {
    Pause,
    RotateCcw,
    ArrowUpRight,
    ArrowDown,
    Unplug,
    Shuffle,
    Square,
    Info,
    Radio,
    ListOrdered,
    Timer,
  },
  attrs: { 'aria-hidden': 'true' },
})

$('#rules').innerHTML = names
  .map(
    (name, i) => `
  <article class="paper rule color-${i}">
    <div><h3>${name}</h3><span class="badge"></span></div>
    <div class="count"><strong></strong><span></span></div>
    <div class="track"><div></div></div>
    <div class="alerts">False alerts since reset <b></b></div>
  </article>`,
  )
  .join('')
const cards = Array.from(document.querySelectorAll<HTMLElement>('.rule'))
$('#compact').innerHTML = names.map((name) => `<div><b>${name}</b><span></span></div>`).join('')
const compact = Array.from(document.querySelectorAll<HTMLElement>('#compact span'))
const canvas = $<HTMLCanvasElement>('#timeline')
const ctx = canvas.getContext('2d')!
let sim = new Simulation()
let paused = false
const reduced = matchMedia('(prefers-reduced-motion: reduce)')
const drop = $<HTMLButtonElement>('#drop')
const jitter = $<HTMLButtonElement>('#jitter')
const pause = $('#pause')
const flights = $('#flights')

function trace() {
  const w = canvas.clientWidth,
    h = canvas.clientHeight,
    scale = window.devicePixelRatio || 1
  if (canvas.width !== Math.round(w * scale) || canvas.height !== Math.round(h * scale)) {
    canvas.width = Math.round(w * scale)
    canvas.height = Math.round(h * scale)
  }
  ctx.setTransform(scale, 0, 0, scale, 0, 0)
  ctx.clearRect(0, 0, w, h)
  ctx.lineWidth = 1
  for (let k = 0; k <= 20; k++) {
    ctx.fillStyle = k % 4 ? '#86aff313' : '#83b6ff28'
    ctx.fillRect(Math.floor((k * (w - 1)) / 20), 0, 1, h)
  }
  ctx.fillStyle = '#86aff319'
  for (let k = 1; k <= 3; k++) ctx.fillRect(0, (k * h) / 4, w, 1)
  const mid = h * 0.53
  const xAt = (t: number) => w - 5 - ((sim.now - t) * (w - 5)) / 10
  const width = Math.min(w / 10, 100)
  const cyan = '#50f4ef'
  ctx.save()
  ctx.lineJoin = 'round'
  ctx.strokeStyle = ctx.shadowColor = cyan
  ctx.shadowBlur = 6 * scale
  ctx.lineWidth = 2
  ctx.beginPath()
  ctx.moveTo(0, mid)
  const pulse = [
    [-0.29, 0],
    [-0.21, -0.06],
    [-0.16, 0],
    [-0.1, 0],
    [-0.056, 0.13],
    [0, -0.42],
    [0.062, 0.33],
    [0.116, -0.12],
    [0.17, 0],
    [0.23, 0],
    [0.31, -0.05],
    [0.39, 0],
  ]
  let previous = -Infinity
  for (const e of sim.history) {
    if (e.type !== 'received') continue
    const x = xAt(e.time)
    const unit = Math.min(width, Math.max(0, (x - previous) * 1.4))
    for (const [dx, dy] of pulse) {
      const px = x + unit * dx
      if (px > previous && px <= w - 5) ctx.lineTo(px, mid + dy * h)
    }
    previous = x + 0.39 * unit
  }
  ctx.lineTo(w - 5, mid)
  ctx.stroke()
  ctx.beginPath()
  ctx.arc(w - 5, mid, 3.7, 0, 2 * Math.PI)
  ctx.fillStyle = cyan
  ctx.fill()
  ctx.restore()
  for (const e of sim.history) {
    if (e.type === 'received') continue
    const x = xAt(e.time)
    ctx.fillStyle = '#0e1c36'
    ctx.beginPath()
    ctx.arc(x, mid, 8, 0, Math.PI * 2)
    ctx.fill()
    ctx.strokeStyle = e.type === 'lost' ? '#ffb353' : '#bfabff'
    ctx.lineWidth = 2.4
    ctx.beginPath()
    ctx.moveTo(x - 5, mid + 5)
    ctx.lineTo(x + 5, mid - 5)
    if (e.type === 'lost') {
      ctx.moveTo(x + 5, mid + 5)
      ctx.lineTo(x - 5, mid - 5)
    }
    ctx.stroke()
  }
}

function render() {
  const m = sim.monitor
  set(
    $('#clock'),
    [Math.floor(sim.now / 3600), Math.floor(sim.now / 60) % 60, Math.floor(sim.now) % 60]
      .map((n) => String(n).padStart(2, '0'))
      .join(':'),
  )
  set($('#sender-state'), sim.running ? 'Sender running' : 'Sender stopped')
  set($('#sent'), '#' + (sim.seq - 1))
  set($('#accepted'), m.session === sim.session ? '#' + m.seq : '—')
  set($('#explanation'), sim.explain())
  set($('#learning'), sim.learningNote)
  const recent = sim.history.filter((e) => sim.now - e.time <= 10)
  const count = (key: string) => recent.filter((e) => e.type === key).length
  const description = `Last ten seconds. ${count('received')} accepted, ${count('lost')} dropped, ${count('ignored')} ignored.`
  if (canvas.getAttribute('aria-label') !== description) canvas.setAttribute('aria-label', description)
  $('.late').hidden = !sim.history.some((e) => e.type === 'ignored')
  drop.disabled = sim.dropping || !sim.running
  set($('#drop span'), sim.dropping ? (sim.toDrop ? 'Dropping…' : 'Waiting…') : 'Drop 3 packets')
  jitter.disabled = !sim.running
  jitter.setAttribute('aria-pressed', String(sim.jitter))
  set($('#jitter span'), sim.jitter ? 'End jitter' : 'Add jitter')
  $('#device').classList.toggle('down', !sim.running)
  while (flights.childElementCount > sim.packets.length) flights.lastChild?.remove()
  sim.packets.forEach((p, i) => {
    const el = (flights.children[i] as HTMLElement) || flights.appendChild(document.createElement('b'))
    const progress = ((sim.now - p.sent) / (p.arrival - p.sent)) * (p.lost ? 0.5 : 1)
    el.style.left = (reduced.matches ? 50 : progress * 100) + '%'
    el.className = p.lost ? 'bad' : ''
  })
  $('#wire').classList.toggle(
    'loss',
    sim.history.some((e) => e.type === 'lost' && sim.now - e.time < 0.55),
  )
  m.rules.forEach((r, i) => {
    const el = cards[i]
    const left = Math.max(0, m.seen + r.timeout - sim.now)
    el.classList.toggle('offline', !r.online)
    const status = r.online ? 'Online' : 'Offline'
    set(el.querySelector('.badge')!, status)
    set(compact[i], status)
    compact[i].classList.toggle('offline', !r.online)
    el.classList.toggle('adjusted', i === 3 && !!sim.learning && sim.now - sim.learning.at < 2.4)
    const measured = typeof r.delay === 'number'
    const already = r.delay === 'already offline'
    el.classList.toggle('recorded', r.delay !== null)
    el.classList.toggle('prior', already)
    const remaining = Math.min(Math.ceil(left * 10) / 10, +r.timeout.toFixed(1)).toFixed(1)
    set(
      el.querySelector('.count strong')!,
      already
        ? 'Already offline'
        : typeof r.delay === 'number'
          ? r.delay.toFixed(2) + 's'
          : remaining + 's',
    )
    set(
      el.querySelector('.count span')!,
      already ? 'at stop' : measured ? 'after stop' : ' / ' + r.timeout.toFixed(1) + 's left',
    )
    el.querySelector<HTMLElement>('.track div')!.style.width = (100 * left) / r.timeout + '%'
    set(el.querySelector('.alerts b')!, String(r.alerts))
  })
  trace()
}

let last = performance.now(),
  lastPaint = -Infinity
function tick(now: number) {
  if (now <= last) return
  if (!paused && !document.hidden) sim.advance(sim.now + (now - last) / 1000)
  last = now
}
function animate(now: number) {
  if (!paused && !document.hidden && now - lastPaint >= (reduced.matches ? 245 : 1000 / 60 - 1)) {
    tick(now)
    render()
    lastPaint = now
  }
  requestAnimationFrame(animate)
}
function playState(value: boolean) {
  paused = value
  const label = paused ? 'Resume simulation' : 'Pause simulation'
  pause.title = label
  pause.setAttribute('aria-label', label)
  pause.replaceChildren(createElement(paused ? Play : Pause))
  set($('#mode'), paused ? 'Simulation paused' : 'Live simulation')
  $('.live').classList.toggle('paused', paused)
}
function syncDevice() {
  $('#stop').replaceChildren(createElement(sim.running ? Square : Play), document.createElement('span'))
  set($('#stop span'), sim.running ? 'Stop device' : 'Restart device')
}
function control(action: () => void) {
  tick(performance.now())
  if (paused) playState(false)
  action()
  syncDevice()
  render()
}
pause.onclick = () => {
  tick(performance.now())
  playState(!paused)
  render()
}
$('#reset').onclick = () =>
  control(() => {
    sim = new Simulation()
  })
drop.onclick = () => control(() => sim.drop())
jitter.onclick = () => control(() => sim.toggleJitter())
$('#stop').onclick = () => control(() => sim.toggleDevice())
document.addEventListener('visibilitychange', () => {
  last = performance.now()
})
new ResizeObserver(trace).observe(canvas)
function navigation() {
  const links = document.querySelectorAll<HTMLAnchorElement>('nav a')
  let active = links[0]
  for (const link of links)
    if ($(link.hash).getBoundingClientRect().top < innerHeight * 0.32) active = link
  if (innerHeight + scrollY >= document.documentElement.scrollHeight - 2)
    active = links[links.length - 1]
  for (const link of links)
    if (link === active) link.setAttribute('aria-current', 'location')
    else link.removeAttribute('aria-current')
}
window.addEventListener('scroll', navigation, { passive: true })
navigation()
render()
requestAnimationFrame(animate)
