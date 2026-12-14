import metrics from '../../results/final/detector_metrics.csv?raw'
import traffic from '../../results/final/traffic_metrics.csv?raw'
import { keys, names } from './engine'

// These committed aggregate tables contain only identifiers and numeric fields.
export function table(csv: string) {
  const [header, ...body] = csv
    .trim()
    .split(/\r?\n/)
    .map((row) => row.split(','))
  return body.map((row) => Object.fromEntries(header.map((field, i) => [field, row[i]])))
}

const rows = table(metrics)
const rates = table(traffic)
const choices = ['clean', 'jitter', 'burst-loss']
function filter(id: string, values: string[], labels: string[], initial: number) {
  const root = document.getElementById(id)!
  root.insertAdjacentHTML(
    'beforeend',
    '<div>' +
      values
        .map(
          (v, i) =>
            `<label><input type="radio" name="${id}" value="${v}" ${i === initial ? 'checked' : ''}><span>${labels[i]}</span></label>`,
        )
        .join('') +
      '</div>',
  )
  root.addEventListener('change', draw)
  return () => root.querySelector<HTMLInputElement>('input:checked')!.value
}
const condition = filter('conditions', choices, ['Clean', 'Jitter', 'Burst loss'], 2)
const interval = filter('interval', ['0.5', '1.0', '2.0'], ['0.5 s', '1 s', '2 s'], 1)

// Interpret the selected experiment. All measurements come from the CSVs.
function takeaway(data: typeof rows) {
  const [two, three, five, adaptive] = data
  const delay = (r: typeof two) => Number(r.delay_median_s).toFixed(2) + ' s'
  const rate = (r: typeof two) => Number(r.false_alerts_per_device_minute).toFixed(2)
  const traffic = rates.find((r) => r.interval_s === interval())!
  const volume = `At this interval the four senders generated ${Number(traffic.mean_offered_packets_per_s)} packets per second.`
  let finding: string
  if (condition() === 'clean') {
    finding = `No detector raised a false alarm. Fixed 2× and Adaptive tied for the shortest median delay at ${delay(two)}, compared with ${delay(five)} for Fixed 5×.`
  } else if (condition() === 'jitter') {
    if (interval() === '0.5') {
      finding = `Fixed 2× had a median delay of ${delay(two)} but raised ${rate(two)} false alerts per device-minute. It had already flagged ${two.already_offline_at_stop} of ${two.client_stops} senders offline when they stopped. Fixed 5× avoided false alarms and had a shorter median delay than Adaptive (${delay(five)} vs. ${delay(adaptive)}).`
    } else if (interval() === '1.0') {
      finding = `Fixed 3× recorded no false alerts and a median delay of ${delay(three)}. Adaptive took ${delay(adaptive)} and raised ${rate(adaptive)} false alerts per device-minute.`
    } else {
      finding = `With two seconds between heartbeats, all four detectors avoided false alerts. Fixed 2× detected stops fastest, with a median delay of ${delay(two)}.`
    }
  } else if (interval() === '0.5') {
    finding = `Bursts of loss outlasted even the five-interval timer. All four rules raised false alarms. Adaptive had the lowest rate at ${rate(adaptive)} per device-minute, with a median delay of ${delay(adaptive)}.`
  } else if (interval() === '1.0') {
    finding = `Fixed 5× raised fewer false alerts per device-minute than Adaptive (${rate(five)} vs. ${rate(adaptive)}) and had a shorter median delay (${delay(five)} vs. ${delay(adaptive)}).`
  } else {
    finding = `Only Fixed 5× avoided false alarms. Its median delay was ${delay(five)}. Adaptive detected stops sooner at ${delay(adaptive)} but raised ${rate(adaptive)} false alerts per device-minute.`
  }
  return finding + ' ' + volume
}

function draw() {
  const matches = rows.filter((row) => row.scenario === condition())
  const data = keys.map(
    (key) => matches.find((row) => row.interval_s === interval() && row.detector === key)!,
  )
  function series(title: string, field: string, units: string, delay = false) {
    const max = delay ? 12 : 25
    return `<div><h3>${title}</h3><p>${units} <span class="scale">0–${max}${delay ? ' s' : ''}</span></p>${data
      .map((row, i) => {
        const n = Number(row[field])
        return `<div class="datum color-${i}"><span>${names[i]}</span><div class="track"><div style="width:${(100 * n) / max}%"></div></div>
        <strong>${n.toFixed(2)}${delay ? ' s' : ''}</strong>${delay ? `<small>${row.measured_delays}/${row.client_stops} stops</small>` : ''}</div>`
      })
      .join('')}</div>`
  }
  document.getElementById('chart')!.innerHTML =
    series('False alerts', 'false_alerts_per_device_minute', 'Per device-minute') +
    series('Detection delay', 'delay_median_s', 'Median time after the sender stops', true)
  document.getElementById('finding')!.textContent = takeaway(data)
  document.getElementById('traffic')!.innerHTML = rates
    .map(
      (r) =>
        `<div class="rate ${r.interval_s === interval() ? 'selected' : ''}"><strong>${+r.interval_s} s</strong>
    <div class="track"><div style="width:${(+r.mean_offered_packets_per_s / 8) * 100}%"></div></div>
    <span>${+r.mean_offered_packets_per_s} packets/s</span><small>${(+r.mean_offered_payload_bytes_per_s).toFixed(2)} B/s</small></div>`,
    )
    .join('')
}
draw()
