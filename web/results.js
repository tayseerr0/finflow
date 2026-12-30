import { fedCount } from './playback.js'
const content = document.querySelector('#content')
const modal = document.querySelector('#modal')
const historyButton = document.querySelector('#history')
const saved = new Map()
const policies = {
  adaptive: 'Adaptive survival',
  frugal: 'Frugal bidding',
  baseline: 'Original collection',
}
function providerSummary(run) {
  const engine = (run.player ? 'Played by you · ' : '') + (run.engine ?? 'LangGraph')
  if (run.config.policy !== 'gemini') return engine + ' · Local decisions · 0 API calls'
  const bids = run.days.flatMap((d) => d.lots.flatMap((l) => l.rounds.flat()))
  const attempts = bids.flatMap((b) => b.attempts || [])
  const missing = bids.filter((b) => b.action === 'NO_DECISION').length
  return (
    engine +
    ' · Gemini 3.5 Flash-Lite · ' +
    attempts.length +
    ' API attempts · ' +
    missing +
    ' missing decisions'
  )
}
const species = { H: 'Hake', S: 'Sole', T: 'Tuna' }
// What runs saved before these settings existed were played with.
export const earlier = { bonus: false, food: 3, memory: 0 }
const total = (rows, key) => rows.reduce((s, r) => s + r[key], 0)
const average = (value, n) => (n ? (value / n).toFixed(2) : '—')
let db
let storageMessage = ''
let loaded

function query(request) {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}
async function loadHistory() {
  const req = indexedDB.open('finflow-harbor', 1)
  req.onupgradeneeded = () => req.result.createObjectStore('markets', { keyPath: 'id' })
  db = await query(req)
  const rows = await query(db.transaction('markets').objectStore('markets').getAll())
  for (const row of rows) saved.set(row.id, row)
  historyButton.hidden = !saved.size
}
function storageFailed() {
  storageMessage = 'Browser storage unavailable. Export JSON to keep this run.'
}
export async function save(run) {
  await loaded
  saved.set(run.id, run)
  historyButton.hidden = false
  const expired = Array.from(saved.keys())
    .sort((a, b) => b - a)
    .slice(6)
  expired.forEach((id) => saved.delete(id))
  if (!db) return storageFailed()
  try {
    const tx = db.transaction('markets', 'readwrite')
    const store = tx.objectStore('markets')
    store.put(run)
    expired.forEach((id) => store.delete(id))
    await new Promise((resolve, reject) => {
      tx.oncomplete = resolve
      tx.onabort = reject
    })
  } catch {
    storageFailed()
  }
}
function overview(run) {
  const last = run.days.at(-1)
  const lots = run.days.flatMap((d) => d.lots)
  const revenue = total(last.fleet, 'revenue')
  const sold = total(last.fleet, 'sold')
  return {
    Survivors: last.alive + ' / ' + run.config.consumers,
    'Fish sold': sold + ' / ' + lots.length,
    Revenue: revenue,
    'Mean sale': average(revenue, sold),
    Meals: total(last.people, 'meals'),
    Spoiled: run.days.reduce((n, d) => n + d.spoiled.length, 0),
    Discarded: lots.length - sold,
    'In stock': last.people.reduce((n, p) => n + p.stock.length, 0),
    Bids: lots.reduce((n, l) => n + l.rounds.flat().filter((b) => b.action === 'BUY').length, 0),
    Runtime: run.seconds + ' s',
  }
}
function metrics(values) {
  return (
    '<div class="metrics">' +
    Object.entries(values)
      .map(([label, v]) => `<div>${label}<b>${v}</b></div>`)
      .join('') +
    '</div>'
  )
}
function table(headers, rows) {
  return (
    '<table><thead><tr>' +
    headers.map((h) => '<th>' + h + '</th>').join('') +
    '</tr></thead><tbody>' +
    rows
      .map((row) => '<tr>' + row.map((value) => '<td>' + value + '</td>').join('') + '</tr>')
      .join('') +
    '</tbody></table>'
  )
}
function daily(run) {
  return run.days.map((day) => {
    const sold = day.lots.filter((l) => l.winner)
    const revenue = total(sold, 'price')
    const hungry = day.people.filter((p) => !p.death && p.hunger).length
    return [
      day.day,
      day.alive,
      hungry,
      day.deaths.length,
      day.lots.length,
      sold.length,
      fedCount(day),
      day.spoiled.length,
      revenue,
      average(revenue, sold.length),
    ]
  })
}
const dailyFields = [
  'Day',
  'Alive',
  'Hungry',
  'Deaths',
  'Catch',
  'Sold',
  'Meals',
  'Spoiled',
  'Revenue',
  'Mean sale',
]
function trend(run) {
  const rows = daily(run)
  const max = Math.max(run.config.consumers, ...rows.map((row) => row[4]))
  const bars = rows
    .map(([day, alive, hungry, , caught, sold]) => {
      const values = [alive, hungry, caught, sold]
      return `<div class="bar" title="Day ${day} · ${alive} alive · ${hungry} hungry · ${caught} caught · ${sold} sold">
      ${values.map((n) => '<i style="height:' + (n * 100) / max + '%"></i>').join('')}<small>${day}</small></div>`
    })
    .join('')
  return `<div class="card"><h3>Island by day</h3><div class="legend"><span>Alive</span><span>Hungry</span><span>Caught</span><span>Sold</span></div>
    <div class="trend">${bars}</div></div>`
}
function ledger(run) {
  const last = run.days.at(-1)
  const buyers = last.people.map((p) => [
    p.name + (p.id === run.player ? ' (you)' : ''),
    species[p.preference],
    p.wins,
    p.favorites,
    p.meals,
    p.spent,
    p.budget,
    p.death
      ? 'Died day ' + p.death
      : p.food !== undefined
        ? 'Food ' + p.food + '/3'
        : p.hunger
          ? 'Hungry · ' + p.hunger
          : 'Fed',
  ])
  const fleet = last.fleet.map((f) => [f.name, f.caught, f.sold, f.caught - f.sold, f.revenue])
  const byFish = Object.entries(species).map(([k, name]) => {
    const lots = run.days.flatMap((d) => d.lots).filter((l) => l.type === k)
    const sold = lots.filter((l) => l.winner)
    return [
      name,
      lots.length,
      sold.length,
      total(sold, 'price'),
      average(total(sold, 'price'), sold.length),
    ]
  })
  return `<div class="card"><h3>Consumers</h3>${table(['Name', 'Favorite', 'Won', 'Preferred', 'Meals', 'Spent', 'Coins', 'Status'], buyers)}</div>
    <div class="card"><h3>Fishermen</h3>${table(['Name', 'Caught', 'Sold', 'Discarded', 'Revenue'], fleet)}</div>
    <div class="card"><h3>Species</h3>${table(['Fish', 'Caught', 'Sold', 'Revenue', 'Mean sale'], byFish)}</div>`
}
function marketRows(run) {
  return run.days.flatMap((d) =>
    d.lots.map((l) => [
      d.day,
      l.product,
      species[l.type],
      d.fleet[l.fisher - 1].name,
      l.rounds.length,
      l.price,
      l.winner ? d.people[l.winner - 1].name : 'Discarded',
    ]),
  )
}
const lotFields = ['Day', 'Lot', 'Fish', 'Seller', 'Rounds', 'Price', 'Buyer']
function description(run) {
  const c = run.config
  return `${run.player ? 'Your game against ' : ''}${policies[c.policy] || 'Gemini'} · ${c.bonus ? 'Preferred bonus' : 'Standard'} · Seed ${c.seed} · ${c.fishers} fishermen · ${c.consumers} consumers · ${run.days.length}/${c.days} days`
}
function download(run, format) {
  const json = format === 'json'
  const data = json
    ? JSON.stringify(run)
    : [lotFields, ...marketRows(run)].map((r) => r.join(',')).join('\r\n')
  const link = document.createElement('a')
  link.download = 'finflow-' + run.config.seed + '-' + run.id + '.' + format
  link.href = URL.createObjectURL(
    new Blob([data], { type: json ? 'application/json' : 'text/csv' }),
  )
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}
export function show(title, html, compact = false) {
  modal.classList.toggle('compact', compact)
  content.innerHTML =
    '<h2>' +
    title +
    '<button class="icon" aria-label="Close">×</button></h2><section>' +
    html +
    '</section>'
  content.querySelector('h2 button').onclick = () => modal.close()
  if (!modal.open) modal.showModal()
  modal.scrollTop = 0
}
function compare(run) {
  const others = [...saved.values()].filter((r) => r.id !== run.id)
  if (!others.length) return ''
  return `<div class="card"><h3>Compare saved runs</h3><select id="comparison" aria-label="Compare with">
    <option value="">Choose another run</option>${others.map((r) => '<option value="' + r.id + '">' + description(r) + ' · ' + new Date(r.id).toLocaleTimeString() + '</option>').join('')}
    </select><div id="difference"></div></div>`
}
function difference(run, other) {
  if (!other) return ''
  const mine = { ...earlier, ...run.config },
    theirs = { ...earlier, ...other.config }
  const changes = Object.keys(mine).filter((k) => mine[k] !== theirs[k])
  const same = changes.every((k) => k === 'policy' || k === 'bonus')
  const a = overview(run),
    b = overview(other)
  return `<p class="note">${same ? 'Matched starting settings and catch schedule.' : 'Different scenarios. Compare descriptively.'}</p>
    ${table(
      ['Measure', 'Selected run', 'Other run'],
      [
        ...changes.map((k) => [k, mine[k], theirs[k]]),
        ...Object.keys(a).map((k) => [k, a[k], b[k]]),
      ],
    )}`
}
export function resultsUI({ replay, reset, experiment }) {
  loaded = loadHistory().catch(storageFailed)
  historyButton.onclick = () => {
    show(
      'Past runs',
      '<p class="note">Last six completed runs on this browser</p>' +
        [...saved.values()]
          .sort((a, b) => b.id - a.id)
          .map(
            (r) => `
        <button data-id="${r.id}">${new Date(r.id).toLocaleString()}<br>${description(r)}</button>`,
          )
          .join(''),
    )
    for (const button of content.querySelectorAll('[data-id]')) {
      button.onclick = () => report('results', saved.get(Number(button.dataset.id)))
    }
  }
  function report(type, run) {
    const done = type === 'done'
    const last = run.days.at(-1)
    const c = run.config
    const buttons = `<div class="actions">
      ${done ? '<button id="analyze" class="primary">View results</button>' : '<button id="csv">Sales CSV</button><button id="json">Run JSON</button>'}
      <button id="replay">Replay</button><button id="new">Pick a market</button></div>`
    const title = done ? (last.alive ? 'Simulation complete' : 'No survivors') : 'Market results'
    show(
      title,
      `<p>${description(run)}</p>${metrics(overview(run))}${buttons}
      <p class="note">${providerSummary(run)} ${storageMessage}</p>` +
        (done
          ? ''
          : `
        ${trend(run)}${compare(run)}
        <div class="card"><h3>Matched experiment</h3>
        <p class="note">${c.cash} starting coins · +${c.income}/day · Catch ${c.catch_min}–${c.catch_max} · Prices ${c.start}–${c.floor}
        · ${c.dynamic ? 'Variable' : 'Fixed'} opening · Shelf life ${c.shelf_life} · ${c.hunger_limit ? 'Earlier rules, hunger limit ' + c.hunger_limit : 'Food starts at ' + (c.food ?? 3) + ' of 3, 2 per night'} · ${c.memory ? 'Remembers ' + c.memory + (c.memory === 1 ? ' day' : ' days') : 'No memory'}</p>
        <div class="actions"><select id="variant" aria-label="Alternative strategy">${Object.entries(
          policies,
        )
          .filter(([id]) => id !== c.policy)
          .map(([id, name]) => '<option value="' + id + '">' + name + '</option>')
          .join('')}</select>
        <button id="experiment">Run with same seed</button></div></div>
        ${c.policy !== 'gemini' && !c.hunger_limit ? '<button id="compareFood">Run same seed ' + (c.bonus ? 'without' : 'with') + ' preferred bonus</button>' : ''}
        ${ledger(run)}
        <div class="card"><h3>Daily ledger</h3>${table(dailyFields, daily(run))}</div>
        <div class="card"><h3>Auction log</h3>${table(
          [...lotFields, ''],
          marketRows(run).map((row) => [
            ...row,
            '<button class="visit" data-product="' + row[1] + '">Watch</button>',
          ]),
        )}</div>`),
      done,
    )
    const get = (id) => content.querySelector('#' + id)
    get('replay').onclick = () => {
      modal.close()
      replay(run)
    }
    get('new').onclick = () => reset(c)
    if (done) get('analyze').onclick = () => report('results', run)
    else {
      for (const button of content.querySelectorAll('[data-product]')) {
        button.onclick = () => {
          modal.close()
          replay(run, Number(button.dataset.product))
        }
      }
      for (const type of ['json', 'csv']) get(type).onclick = () => download(run, type)
      if (get('comparison'))
        get('comparison').onchange = (e) =>
          (get('difference').innerHTML = difference(run, saved.get(+e.target.value)))
      if (get('compareFood'))
        get('compareFood').onclick = () => {
          modal.close()
          experiment({ ...earlier, ...c, bonus: !c.bonus })
        }
      get('experiment').onclick = () => {
        const policy = get('variant').value
        modal.close()
        // The server rejects settings from earlier rules.
        const { hunger_limit, ...settings } = c
        experiment({ ...earlier, ...settings, policy })
      }
    }
  }
  return report
}
