export const names = ['Fixed 2×', 'Fixed 3×', 'Fixed 5×', 'Adaptive']
export const keys = ['fixed-2', 'fixed-3', 'fixed-5', 'adaptive']
const list = new Intl.ListFormat('en')
type Packet = { session: number; seq: number; sent: number; arrival: number; lost: boolean }
type Event = { time: number; type: 'received' | 'ignored' | 'lost' }

export class Monitor {
  session = -1
  seq = -1
  retired = new Set<number>()
  seen = -Infinity
  gaps: number[] = []
  rules = names.map((name, i) => ({
    name,
    timeout: [2, 3, 5, 3][i],
    online: false,
    alerts: 0,
    lastAlertAt: -Infinity,
    delay: null as number | 'already offline' | null,
  }))

  expire(time: number, stoppedAt = Infinity) {
    for (const rule of this.rules) {
      const deadline = this.seen + rule.timeout
      if (rule.online && deadline <= time) {
        rule.online = false
        if (deadline < stoppedAt) {
          rule.alerts++
          rule.lastAlertAt = deadline
        } else if (rule.delay === null) rule.delay = deadline - stoppedAt
      }
    }
  }

  recordStop(time: number) {
    // Expiries exactly at the stop count as zero-delay detections, including
    // when the simulation advanced through that timestamp before the click.
    this.expire(time, time)
    for (const rule of this.rules) {
      if (rule.lastAlertAt === time) {
        rule.alerts--
        rule.lastAlertAt = -Infinity
        rule.delay = 0
      } else if (!rule.online && rule.delay === null) {
        rule.delay = 'already offline'
      }
    }
  }

  // Timer deadlines at an arrival timestamp take priority, as in DetectorMonitor.
  receive(time: number, session: number, seq: number, stoppedAt = Infinity) {
    this.expire(time, stoppedAt)
    if (this.retired.has(session) || (session === this.session && seq <= this.seq)) return false
    const gap = time - this.seen
    let wait = 3
    if (session !== this.session || gap > 6) {
      if (session !== this.session && this.session >= 0) this.retired.add(this.session)
      this.gaps = []
    } else {
      this.gaps.push(gap)
      if (this.gaps.length > 20) this.gaps.shift()
      if (this.gaps.length >= 5) {
        const mean = this.gaps.reduce((a, b) => a + b) / this.gaps.length
        const variance = this.gaps.reduce((a, b) => a + (b - mean) ** 2, 0) / this.gaps.length
        wait = Math.min(6, Math.max(2, mean + 4 * Math.sqrt(variance)))
      }
    }
    this.rules[3].timeout = wait
    this.seen = time
    this.session = session
    this.seq = seq
    this.rules.forEach((r) => (r.online = true))
    return true
  }
}

export class Simulation {
  monitor = new Monitor()
  now = 0
  next = 0
  seq = 0
  session = 1
  stoppedAt = Infinity
  jitter = false
  toDrop = 0
  packets: Packet[] = []
  history: Event[] = []
  action: 'ready' | 'drop' | 'jitter' | 'steady' | 'stop' | 'restart' = 'ready'
  dropSeq = -1
  before = 0
  recovery = ''
  learning: { at: number; from: number; to: number } | null = null
  ignored = ''
  private jitterIndex = 0
  private jitterBaseline = 2

  constructor() {
    this.advance(12.3)
  }

  get running() {
    return this.stoppedAt === Infinity
  }
  get totalAlerts() {
    return this.monitor.rules.reduce((n, r) => n + r.alerts, 0)
  }
  get dropping() {
    return (
      this.toDrop > 0 ||
      this.packets.some((p) => p.lost) ||
      (this.action === 'drop' && this.monitor.seq <= this.dropSeq)
    )
  }

  drop() {
    if (!this.running || this.dropping) return
    this.learning = null
    this.before = this.totalAlerts
    this.recovery = ''
    this.dropSeq = this.seq + 2
    this.toDrop = 3
    this.action = 'drop'
  }
  toggleJitter() {
    this.learning = null
    this.ignored = ''
    this.jitterBaseline = this.monitor.rules[3].timeout
    this.jitter = !this.jitter
    this.action = this.jitter ? 'jitter' : 'steady'
  }
  toggleDevice() {
    this.learning = null
    this.ignored = ''
    if (this.running) {
      this.stoppedAt = this.now
      this.monitor.recordStop(this.now)
      this.toDrop = 0
      this.action = 'stop'
    } else {
      for (const rule of this.monitor.rules) rule.delay = null
      this.stoppedAt = Infinity
      this.next = this.now
      this.jitterBaseline = 3
      this.session++
      this.seq = 0
      this.action = 'restart'
      this.advance(this.now)
    }
  }
  advance(time: number) {
    // Repeatable delay pattern, including packets overtaken by their successors.
    const delays = [1.85, 0.12, 0.6, 1.94, 0.42, 1.1, 0.16, 1.6, 0.8, 0.28]
    while (this.running && this.next <= time) {
      const lost = this.toDrop > 0
      if (lost) this.toDrop--
      const lag = this.jitter && !lost ? delays[this.jitterIndex++ % delays.length] : 0
      const sent = this.next++
      this.packets.push({
        session: this.session,
        seq: this.seq++,
        sent,
        lost,
        arrival: sent + (lost ? 0.43 : 0.86 + lag),
      })
    }
    this.packets.sort((a, b) => a.arrival - b.arrival)
    while (this.packets.length && this.packets[0].arrival <= time) {
      const p = this.packets.shift()!
      const previous = this.monitor.rules[3].timeout
      const sameSession = this.monitor.session === p.session && p.session === this.session
      const type = p.lost
        ? 'lost'
        : this.monitor.receive(p.arrival, p.session, p.seq, this.stoppedAt)
          ? 'received'
          : 'ignored'
      if (type === 'ignored' && sameSession && this.jitter && !this.ignored) {
        this.ignored = 'Ignored #' + p.seq + ' because #' + this.monitor.seq + ' arrived first.'
      }
      const recovered =
        type === 'received' &&
        this.action === 'drop' &&
        !this.recovery &&
        p.seq > this.dropSeq &&
        p.session === this.session
      const current = this.monitor.rules[3].timeout
      // Jitter can shift the estimate gradually over several arrivals. Compare
      // with the last reported value, or the actual pre-loss value on recovery.
      const from = recovered ? previous : this.jitterBaseline
      const trackingJitter = this.jitter && this.action !== 'drop'
      const significant = Math.abs(current - from) >= (this.learning ? 0.5 : 0.25)
      if (
        type === 'received' &&
        this.running &&
        sameSession &&
        this.monitor.gaps.length >= 5 &&
        (recovered || trackingJitter) &&
        significant
      ) {
        this.learning = { at: p.arrival, from, to: current }
        this.jitterBaseline = current
      }
      if (recovered) {
        const n = this.totalAlerts - this.before
        const gap = this.monitor.gaps.at(-1)
        const detail =
          gap && Math.abs(gap - 4) < 1e-6
            ? 'Fixed 5× stayed online through the 4-second gap.'
            : 'The sender kept running even when packets went missing.'
        this.recovery = 'Signal restored. ' + n + ' false alert' + (n === 1 ? '' : 's') + '. ' + detail
      }
      this.history.push({ time: p.arrival, type })
    }
    this.monitor.expire(time, this.stoppedAt)
    this.now = time
    while (this.history.length && this.history[0].time < time - 11) this.history.shift()
  }

  get learningNote() {
    if (!this.learning) return ''
    const { from, to } = this.learning
    const change = 'from ' + from.toFixed(1) + 's to ' + to.toFixed(1) + 's'
    return to > from
      ? 'Adaptive increased its timeout ' + change + ' to allow for uneven arrivals.'
      : 'Shorter or steadier gaps reduced the adaptive timeout ' + change + '.'
  }

  explain() {
    const offline = this.monitor.rules.filter((r) => !r.online)
    if (!this.running) {
      if (offline.length === 4 && !this.packets.length) {
        const measured = this.monitor.rules.filter((r) => typeof r.delay === 'number')
        if (!measured.length) return 'All four detectors were already offline when the sender stopped.'
        const first = Math.min(...measured.map((r) => Number(r.delay)))
        const fastest = measured.filter((r) => r.delay === first).map((r) => r.name)
        return (
          list.format(fastest) +
          ' detected the stop first, ' +
          first.toFixed(2) +
          's after the sender stopped.'
        )
      }
      return 'The sender has stopped. Packets in flight can still arrive and reset the timers.'
    }
    if (this.action === 'restart') {
      if (this.monitor.session !== this.session)
        return 'Waiting for the new session’s first heartbeat. It will reset the adaptive timeout to 3 seconds.'
      if (this.monitor.gaps.length < 5 && !offline.length)
        return 'New session started. Adaptive reset to 3 seconds and is learning the new packet gaps.'
    }
    if (this.action === 'drop' && this.recovery && !offline.length) return this.recovery
    if (offline.length === 3 && this.monitor.rules[2].online) {
      return 'Three false alarms. Only Fixed 5× is still waiting because its five-second timeout hasn’t expired.'
    }
    if (offline.length) {
      const rules = list.format(offline.map((r) => r.name))
      return (
        rules +
        ' timed out, but the sender is still running. ' +
        (offline.length === 1 ? 'That’s a false alarm.' : 'These are false alarms.')
      )
    }
    if (this.action === 'drop')
      return 'Dropping three heartbeats. Watch which timers expire before the next packet arrives.'
    if (this.jitter)
      return (
        'Jitter adds up to 2 seconds of delay. ' +
        (this.ignored || 'Older packets cannot reset the timers.')
      )
    if (this.action === 'steady')
      return 'New packets travel at a steady pace. Delayed packets may still arrive out of order.'
    if (this.action === 'restart')
      return 'The sender restarted at packet zero. Adaptive now uses the gaps in this session.'
    return 'Drop three packets to see which timers expire while the sender is still running.'
  }
}
