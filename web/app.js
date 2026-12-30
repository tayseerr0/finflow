import { resetCamera, cameraGesture, render, pick, drawFish, steer, walkTo } from './world.js'
import { defaults, limits, live, engine, note, opening, play, simulate } from './backend.js'
import { save, show, resultsUI, earlier } from './results.js'
import { daySteps, fedCount } from './playback.js'
import { unlock, soundStep, soundRunning } from './audio.js'
import { tipFor } from './tips.js'
import { GAME, PLAYER, ending, nextPrice, outlook, pantry, supply } from './play.js'
const $ = (selector) => document.querySelector(selector)
const [atlas, presets] = await Promise.all(
  ['harbor.json', 'presets.json'].map((file) => fetch(file).then((r) => r.json())),
)
const form = $('#settings')
const fields = form.elements
if (live) fields.policy.add(new Option('Gemini · live API', 'gemini'))
const fish = { H: 'Hake', S: 'Sole', T: 'Tuna' }
// The number settings on each tab of the advanced screen, in the order they appear.
const tabs = {
  market: {
    fishers: 'Fishermen',
    consumers: 'Consumers',
    days: 'Days',
    memory: 'Days remembered',
  },
  food: {
    food: 'Starting food',
    catch_min: 'Smallest catch',
    catch_max: 'Largest catch',
    shelf_life: 'Fish keeps (days)',
  },
  money: {
    cash: 'Starting coins',
    income: 'Daily income',
    start: 'Opening price',
    floor: 'Lowest price',
  },
}
function art(key, size = 22) {
  const [x, y, w, h] = atlas[key]
  const scale = size / h
  const width = key.includes('idle') ? w / 4 : w
  return (
    '<i aria-hidden="true" class="art" style="width:' +
    width * scale +
    'px;height:' +
    size +
    'px;background-size:' +
    1024 * scale +
    'px auto;background-position:' +
    -x * scale +
    'px ' +
    -y * scale +
    'px"></i>'
  )
}
for (const [tab, names] of Object.entries(tabs)) {
  const rows = Object.entries(names).map(([key, name]) => {
    const [min, max] = limits[key]
    return `
    <div class="row"><label for="field-${key}">${name}</label>
      <span class="stepper">
        <button type="button" data-step="-1" aria-label="Decrease ${name}">−</button>
        <input id="field-${key}" name="${key}" type="number" min="${min}" max="${max}" required>
        <button type="button" data-step="1" aria-label="Increase ${name}">+</button>
      </span>
    </div>`
  })
  $(`#${tab}-fields`).insertAdjacentHTML('afterbegin', rows.join(''))
}
fields.seed.min = limits.seed[0]
fields.seed.max = limits.seed[1]
if (live)
  presets.push({
    name: 'Gemini demo',
    mood: 'Live',
    icon: 'inn',
    about: 'One fish and one buyer, decided by Gemini. Uses up to ten billed requests.',
    settings: { policy: 'gemini', days: 1, fishers: 1, consumers: 1, catch_min: 1, catch_max: 1 },
  })
for (const preset of presets) preset.settings = { ...defaults, ...preset.settings }

function configure(settings) {
  for (const [key, value] of Object.entries({ ...earlier, ...settings })) {
    if (key === 'dynamic' || key === 'bonus') fields[key].checked = value
    else if (fields[key])
      // Runs saved under earlier rules can hold settings that no longer exist.
      fields[key].value = key === 'policy' && value === 'gemini' && !live ? 'adaptive' : value
  }
  $('#validation').textContent = ''
}
function chosen() {
  const config = {}
  for (const key in limits) config[key] = Number(fields[key].value)
  config.policy = fields.policy.value
  config.bonus = fields.bonus.checked
  config.dynamic = fields.dynamic.checked
  return config
}
const differences = (a, b) => Object.keys(a).filter((key) => a[key] !== b[key])

// The selected market, and the visitor's own one once they have changed a preset.
let market, own
function select(choice) {
  market = choice
  configure(choice.settings)
}
// A new seed is only another run of the same market.
const isMarket = (settings, { settings: preset }) =>
  differences(settings, preset).every((key) => key === 'seed')
// Match the fields to a preset, or keep them as the visitor's own market.
function recognize() {
  const settings = chosen()
  market = presets.find((preset) => isMarket(settings, preset))
  if (market) return
  market = own = {
    name: 'Your market',
    mood: 'Custom',
    icon: 'house_small_red',
    about: 'The settings you chose yourself.',
    settings,
  }
}
function listMarkets() {
  const choices = own ? [...presets, own] : presets
  $('#presets').innerHTML = choices
    .map((choice, i) => {
      const { days, consumers } = choice.settings
      const facts = [
        days + (days === 1 ? ' day' : ' days'),
        consumers + (consumers === 1 ? ' consumer' : ' consumers'),
      ]
      if (choice.minutes) facts.push(`${choice.minutes} min`)
      return `<button type="button" data-market="${i}" aria-pressed="${choice === market}">
        <span class="icon-cell">${art(choice.icon, 30)}</span><b>${choice.name}</b><small>${choice.mood}</small>
        <span class="about">${choice.about}<em>${facts.join(' · ')}</em></span></button>`
    })
    .join('')
  for (const button of $('#presets').children)
    button.onclick = () => {
      select(choices[button.dataset.market])
      for (const other of $('#presets').children)
        other.setAttribute('aria-pressed', String(other === button))
    }
}

// The advanced screen edits a copy of the selected market and marks what differs from the defaults.
function markChanges() {
  const settings = chosen()
  const changed = differences(settings, market.settings)
  $('#based').textContent = market.name + (changed.some((key) => key !== 'seed') ? ', changed' : '')
  $('#undo').disabled = !changed.length
  for (const key in settings)
    if (key !== 'seed')
      fields[key].closest('.row').classList.toggle('changed', settings[key] !== defaults[key])
}
function openTab(name) {
  for (const button of $('#tabs').children) {
    const open = button.dataset.tab === name
    button.setAttribute('aria-pressed', String(open))
    $(`#${button.dataset.tab}-fields`).hidden = !open
  }
}
// Keep every value usable, so that a run can always start.
form.addEventListener('change', ({ target }) => {
  if (target.type === 'number') {
    const value = target.value === '' ? defaults[target.name] : Math.round(target.valueAsNumber)
    target.value = Math.max(target.min, Math.min(value, target.max))
  }
  const { catch_min, catch_max, start, floor } = fields
  if (Number(catch_min.value) > Number(catch_max.value)) {
    if (target === catch_min) catch_max.value = catch_min.value
    else catch_min.value = catch_max.value
  }
  if (Number(start.value) <= Number(floor.value)) {
    if (target === floor) start.value = Number(floor.value) + 1
    else floor.value = Number(start.value) - 1
  }
  $('#validation').textContent = ''
  markChanges()
})
for (const button of form.querySelectorAll('[data-step]'))
  button.onclick = () => {
    const input = button.parentNode.querySelector('input')
    input.stepUp(Number(button.dataset.step))
    input.dispatchEvent(new Event('change', { bubbles: true }))
  }
for (const button of $('#tabs').children) button.onclick = () => openTab(button.dataset.tab)
$('#undo').onclick = () => {
  configure(market.settings)
  markChanges()
}
$('#shuffle').onclick = () => {
  fields.seed.value = Math.floor(Math.random() * (limits.seed[1] + 1))
  markChanges()
}

// The menu shares its volume sliders with the playback controls.
const volumes = $('#sound .hud')
let screen = 'menu'
function go(name) {
  // Let visitors hear the volumes they set. Everywhere else the menu is silent.
  if (name === 'mixer') {
    unlock()
    soundStep({ phase: 'preview' })
  } else if (screen === 'mixer') soundStep(null)
  if (name === 'markets') {
    recognize()
    listMarkets()
  }
  if (name === 'advanced') {
    openTab('market')
    markChanges()
  }
  screen = name
  const settings = name === 'markets' || name === 'advanced'
  $('.brand').hidden = name !== 'menu'
  $('#menu').hidden = name !== 'menu'
  $('#mixer').hidden = name !== 'mixer'
  form.hidden = !settings
  $('#markets').hidden = name !== 'markets'
  $('#advanced').hidden = name !== 'advanced'
  $('#customize').hidden = name !== 'markets'
  $(name === 'mixer' ? '#mixer' : '#sound').append(volumes)
  $('#setup').scrollTop = 0
}
for (const button of document.querySelectorAll('[data-go]'))
  button.onclick = () => {
    go(button.dataset.go)
    // Keyboard users carry on from the top of the new screen.
    $(screen === 'menu' ? '#menu button' : `#${screen} [data-go]`).focus()
  }
select(presets[0])
$('#engine').innerHTML = note
form.onsubmit = (e) => {
  e.preventDefault()
  const config = chosen()
  if (config.policy === 'gemini') {
    const maximum = 10 * config.days * config.catch_max * config.fishers * config.consumers
    if (maximum > live) {
      $('#validation').textContent =
        'Up to ' +
        maximum +
        ' calls exceeds the ' +
        live +
        ' attempt limit. Reduce days, agents or max catch.'
      return
    }
    if (
      !confirm(
        'Start live Gemini decisions? Up to ' +
          maximum +
          ' API attempts may be billed. Closing playback may still allow the current day to finish.',
      )
    )
      return
  }
  start(config, presets.some((preset) => preset.guided && isMarket(config, preset)))
}
let scene = { phase: 'preview' },
  run,
  request,
  paused = false,
  index = 0,
  elapsed = 0,
  jump = null,
  inspected,
  following,
  single = false,
  guided = false
// The game in progress: its answers so far, the open question and where the current day's frames begin.
let game = null
const explained = new Set()
const frames = []
const showResults = resultsUI({
  reset(config) {
    home()
    pickMarket(config)
  },
  experiment(config) {
    configure(config)
    start(config)
  },
  replay(record, product) {
    unlock()
    load(record)
    if (product) {
      pause(true)
      seek(
        frames.findIndex((f) => f.lot?.product === product),
        true,
        false,
      )
    } else seek(0)
  },
})
function load(record) {
  request?.abort()
  request = null
  game = null
  run = record
  configure(run.config)
  resetPlayback()
  run.days.forEach(addDay)
  $('#stats').disabled = false
}
function addDay(day) {
  frames.push(...daySteps(day, run.config.income))
  $('#seek').max = frames.length - 1
}
function resetPlayback() {
  soundStep(null)
  single = false
  guided = false
  explained.clear()
  $('#tip').hidden = true
  follow(null)
  scene = { phase: 'preview' }
  index = 0
  elapsed = 0
  jump = null
  inspected = null
  frames.length = 0
  $('#setup').hidden = true
  $('#game').hidden = false
  $('#stats').disabled = true
  $('#seek').value = 0
  $('#seek').max = 0
  $('#invite').hidden = true
  $('#market').hidden = true
  $('#play').hidden = true
  $('#game').append($('.controls'))
  $('#inspector').hidden = true
  $('#tooltip').hidden = true
  $('#phase').textContent = 'Opening the harbor…'
  $('#resources').textContent = ''
  $('#progress').textContent = 'Computing day 1…'
  pause(false)
}
async function start(config, tips = false) {
  request?.abort()
  const controller = (request = new AbortController())
  game = null
  run = { id: Date.now(), config, days: [], seconds: null, engine }
  unlock()
  resetPlayback()
  guided = tips
  try {
    for await (const record of simulate(config, controller.signal)) {
      if (controller !== request) return
      if (record.waiting) {
        $('#progress').textContent = record.waiting
        continue
      }
      if (record.day) {
        run.days.push(record.day)
        addDay(record.day)
        if (run.days.length === 1) seek(0)
      } else run.seconds = record.seconds
      checkJump()
      status()
    }
    if (controller !== request) return
    if (run.seconds === null || !run.days.length)
      throw Error('The market stream ended early. Retry the run.')
    $('#stats').disabled = false
    save(run)
  } catch (error) {
    if (controller !== request) return
    home()
    pickMarket(config)
    $('#validation').textContent = error.message
  }
}
async function startGame(config) {
  request?.abort()
  request = new AbortController()
  game = { answers: '', question: null, busy: false, openAt: 0, leaving: false, left: false, over: false }
  run = { id: Date.now(), config, days: [], seconds: null, engine, player: PLAYER, started: Date.now() }
  unlock()
  resetPlayback()
  $('#parts').append($('.controls'))
  $('#progress').textContent = 'Setting up your market…'
  if (!(await answer(''))) return
  seek(0)
}
// Send one more answer and take in what happened up to the next question.
async function answer(letter) {
  const current = game
  const { signal } = request
  current.busy = true
  current.problem = ''
  showPlay()
  try {
    const next = await play(run.config, current.answers + letter, run.days.length, signal)
    if (current !== game) return false
    current.answers += letter
    current.question = next.question
    current.leaving = false
    frames.length = current.openAt
    for (const day of next.days) {
      if (!day.open) run.days.push(day)
      addDay(day)
      if (!day.open) current.openAt = frames.length
    }
    if (!next.question) {
      run.seconds = Math.round((Date.now() - run.started) / 1000)
      run.computer = next.computer
      run.answers = current.answers
      save(run)
    }
    return true
  } catch (error) {
    if (current !== game) return false
    if (!frames.length) {
      home()
      show('The game could not start', `<p>${escapeText(error.message)}</p>`, true)
    } else current.problem = 'That did not go through. Try again.'
    return false
  } finally {
    current.busy = false
    if (current === game) showPlay()
  }
}
const myTurn = () =>
  !!game?.question && !game.busy && index === frames.length - 1 && scene.event === 'Price'
async function bid(letter) {
  if (!myTurn()) return
  const at = index
  if (!(await answer(letter))) return
  pause(false)
  seek(at + 1)
}
async function leaveAuction(watch) {
  if (!game.left) {
    if (!myTurn()) return
    game.left = true
    if (!(await answer('D'))) {
      game.left = false
      return showPlay()
    }
  }
  pause(false)
  if (watch) seek(index + 1)
  else seek(frames.findIndex((f, i) => i > index && f.event === 'Return home'), false, false)
}
// The player walks around until they choose to move on, in the morning and after dinner.
const roaming = () =>
  !!game && !game.over && !!scene.people && !scene.people[PLAYER - 1].death &&
  (scene.phase === 'morning' || scene.event === 'Hunger')
function onward() {
  if (!roaming()) return
  steer(0, 0)
  resetCamera()
  $('#unfollow').hidden = true
  pause(false)
  const next = scene.phase === 'morning' ? 'Gathering' : 'Night'
  if (next === 'Gathering') game.left = false
  seek(frames.findIndex((f, i) => i > index && f.event === next))
}
function showPlay() {
  $('#play').hidden = !game || !frames.length || !scene.people
  if ($('#play').hidden) return
  const { phase, event, day, lot, price, people } = scene
  const you = people[PLAYER - 1]
  const { config } = run
  const turn = myTurn()
  const roam = roaming()
  const alive = !you.death
  const part = phase === 'gathering' ? 'auction' : phase === 'night' ? 'evening' : phase
  for (const button of $('#parts').querySelectorAll('[data-part]')) {
    const name = button.dataset.part
    button.setAttribute('aria-current', String(name === part))
    button.disabled = !(
      (name === 'auction' && roam && part === 'morning') ||
      (name === 'evening' && part === 'auction' && (turn || game.left))
    )
  }
  const fed = event === 'Hunger' || phase === 'night'
  $('#me').innerHTML = alive
    ? `${foodBar(you.food)}<span>${art('coin_gold')}<b>${you.budget}</b> coins <small>+${config.income} each morning</small></span>
      <span>Pantry · ${pantry(you, config, day.day, fish)}</span>
      <strong class="${supply(you, config) < 2 ? 'danger' : ''}">${day.day === config.days && fed ? 'That was the last dinner.' : outlook(you, config, fed)}</strong>`
    : `<strong class="danger">You starved on day ${you.death}.</strong>`
  const auction = part === 'auction' && phase === 'auction' && alive
  const asking = auction && (game.leaving || game.left)
  $('#bids').hidden = !auction || asking
  $('#leaving').hidden = !asking
  $('#watch-rest').hidden = $('#keep-bidding').hidden = game.left
  for (const button of $('#bids').children) button.disabled = !turn
  for (const button of $('#leaving').children) button.disabled = game.busy
  $('[data-move="B"]').textContent = turn ? `Buy for ${price}` : 'Buy'
  const last = day.day === config.days
  $('#onward').hidden = !roam && (alive || game.over === false)
  $('#onward').textContent = !alive
    ? 'Skip to the end'
    : phase === 'morning'
      ? 'Go to the auction'
      : last
        ? 'Sleep through the last night'
        : 'Sleep until day ' + (day.day + 1)
  $('#hint').textContent = hint({ turn, roam, alive, phase, lot, price, you })
}
function hint({ turn, roam, alive, phase, lot, price, you }) {
  if (game.problem) return game.problem
  if (!alive) return 'The others play on without you.'
  if (phase === 'morning' && roam)
    return 'Walk with the arrow keys, or click or tap. The glowing spot is your place at the auction.'
  if (roam) return 'Take a walk if you like, then go home to sleep.'
  if (phase !== 'auction') return ''
  if (game.left) return 'You stopped bidding for today.'
  if (game.leaving)
    return supply(you, run.config) < 2
      ? 'You do not have enough food for tonight. If you stop now, you will starve.'
      : 'Stop bidding for today?'
  if (!turn) return ''
  if (game.question.stocked) return 'You have enough food, so you wait unless you press Buy.'
  const next = nextPrice(lot, price, run.config.floor)
  return next === null
    ? 'This is the lowest price. If nobody buys, the fish is thrown away.'
    : `If nobody buys now, the price drops to ${next}.`
}
for (const button of document.querySelectorAll('[data-move]'))
  button.onclick = () => bid(button.dataset.move)
$('#leave-auction').onclick = () => {
  if (!myTurn()) return
  game.leaving = true
  showPlay()
}
$('#keep-bidding').onclick = () => {
  game.leaving = false
  elapsed = 0
  showPlay()
}
$('#watch-rest').onclick = () => leaveAuction(true)
$('#to-evening').onclick = () => leaveAuction(false)
$('#onward').onclick = () => {
  if (roaming()) return onward()
  pause(false)
  seek(frames.length - 1, true, false)
}
$('[data-part="auction"]').onclick = onward
$('[data-part="evening"]').onclick = () =>
  game.left ? leaveAuction(false) : $('#leave-auction').click()
const newSeed = () => Math.floor(Math.random() * (limits.seed[1] + 1))
$('#start-game').onclick = () => startGame({ ...defaults, ...GAME, seed: newSeed() })
// Shown when the player dies, and again when the market closes.
function endGame() {
  const { title, html } = ending(run)
  const dead = run.days.at(-1).people[PLAYER - 1].death
  const more = dead && index < frames.length - 1
  game.over = true
  $('#stats').disabled = false
  pause(true)
  showPlay()
  show(
    title,
    `${html}<div class="actions"><button id="again" class="primary">New game</button>
    <button id="same">Same fish again</button>
    ${more ? '<button id="rest">Watch the others</button>' : ''}
    <button id="all">All results</button><button id="leave">Main menu</button></div>`,
    true,
  )
  const { config } = run
  const click = (id, action) => {
    const button = $('#' + id)
    if (button)
      button.onclick = () => {
        $('#modal').close()
        action()
      }
  }
  click('again', () => startGame({ ...config, seed: newSeed() }))
  click('same', () => startGame(config))
  click('rest', () => {
    pause(false)
    seek(index + 1)
  })
  click('all', () => showResults('results', run))
  click('leave', home)
}
function pickMarket(config) {
  configure(config)
  go('markets')
}
function home() {
  soundStep(null)
  soundRunning(false)
  $('#sound').open = false
  request?.abort()
  request = null
  game = null
  steer(0, 0)
  $('#modal').close()
  $('#game').hidden = true
  $('#setup').hidden = false
  go('menu')
  scene = { phase: 'preview' }
  frames.length = 0
  jump = null
}
let holding = false
function pause(value, manual = false) {
  if (!value) $('#tip').hidden = true
  holding = manual
  paused = value
  $('#pause').textContent = (value || single ? '▶' : 'Ⅱ') + (game ? '' : value || single ? ' Play' : ' Pause')
  $('#pause').setAttribute('aria-label', value || single ? 'Play' : 'Pause')
  $('#game').dataset.playback = value ? 'paused' : single ? 'step' : 'playing'
}
// In a guided run, stop at the end of the first event of each kind and explain it.
function explain() {
  const text = guided && !explained.has(scene.event) && tipFor(scene)
  if (!text) return false
  explained.add(scene.event)
  pause(true, true)
  $('#tip p').textContent = text
  $('#tip').hidden = false
  return true
}
$('#continue').onclick = () => $('#pause').click()
$('#quiet').onclick = () => {
  guided = false
  $('#pause').click()
}
function status() {
  if (game) {
    $('#progress').textContent = ''
    return
  }
  const waiting = jump || index === frames.length - 1
  const day = waiting ? Math.min(run.days.length + 1, run.config.days) : run.days.length
  $('#progress').textContent =
    run.seconds !== null
      ? ''
      : (waiting ? 'Computing' : 'Ready through') + ' day ' + day + ' / ' + run.config.days
}
function seek(i, settled = false, cue = true) {
  if (!frames[i]) return
  $('#tip').hidden = true
  index = i
  elapsed = settled ? frames[i].duration : 0
  scene = { ...frames[i], progress: settled ? 1 : 0 }
  soundStep(scene, cue, Number($('#speed').value))
  $('#back').disabled = index === 0
  $('#seek').value = i
  $('#tooltip').hidden = true
  const { day, lot, people, fleet, outcome, price, round, bids, tied } = scene
  const alive = people.filter((p) => !p.death)
  $('#phase').innerHTML = `Day ${day.day}/${run.config.days} <strong>${scene.event}</strong>`
  $('#resources').innerHTML =
    `<span title="Surviving consumers">${art('heart')}${alive.length}/${people.length} <small>alive</small></span>
    <span title="Coins the fishermen have earned so far">${art('coin_gold')}${sum(fleet, 'revenue')} <small>in sales</small></span>
    <span title="Fish sold today">${art('tuna')}${sum(fleet, 'sold') - sum(day.fleet_start, 'sold')}/${scene.event === 'Fishing' ? '…' : day.catches.reduce((a, b) => a + b, 0)} <small>sold today</small></span>`
  const market = $('#market')
  market.textContent = ''
  if (scene.event === 'Catch')
    market.textContent = day.catches.map((count, i) => fleet[i].name + ' × ' + count).join(' · ')
  if (scene.event === 'Dinner') {
    const fed = fedCount(day)
    market.textContent = fed + ' ate · ' + (alive.length - fed) + ' had nothing to eat'
  }
  if (scene.event === 'Hunger')
    market.textContent =
      alive.filter((p) => p.hunger).length +
      ' still short of food after dinner · ' +
      day.spoiled.length +
      ' fish spoiled'
  if (scene.event === 'Night')
    market.textContent = day.deaths.length
      ? 'Died · ' + day.deaths.map((id) => nameOf(people[id - 1])).join(', ')
      : 'Everyone survived tonight'
  market.hidden = !lot && !market.textContent
  if (lot) {
    let label = 'Presenting'
    if (round) label = 'Round ' + round
    if (scene.event === 'Tie') label = tied.length + ' equal bids'
    if (scene.event === 'Winner') label = 'Winner · ' + nameOf(people[lot.winner - 1])
    if (outcome) label = lot.winner ? 'Sold to ' + nameOf(people[lot.winner - 1]) : 'Discarded'
    const missing = bids?.filter((b) => b.action === 'NO_DECISION').length
    const count =
      scene.event === 'Decisions'
        ? bids.filter((b) => b.action === 'BUY').length +
          ' want it · ' +
          bids.filter((b) => b.action === 'WAIT').length +
          ' wait' +
          (missing ? ' · ' + missing + ' missing' : '')
        : scene.event === 'Tie'
          ? 'Winner picked at random'
          : tied
            ? 'Random pick from ' + tied.length
            : ''
    market.innerHTML = `<canvas width="16" height="16"></canvas>
      <span>${fish[lot.type]} #${lot.product} <small>${fleet[lot.fisher - 1].name}</small></span>
      ${price ? '<strong>' + art('coin_gold', 20) + price + '</strong>' : ''}
      <span>${label}<small>${count}</small></span>`
    drawFish($('#market canvas').getContext('2d'), lot.type, 8, 8, 1)
  }
  if (following?.role === 'consumer' && people[following.id - 1].death) follow(null)
  if (inspected) inspect(inspected)
  status()
  if (game) showPlay()
}
const nameOf = (person) => (person.id === run.player ? 'You' : person.name)
const sum = (items, key) => items.reduce((total, x) => total + x[key], 0)
function checkJump() {
  if (!jump) return
  if (jump === 'step') {
    if (index + 1 < frames.length) {
      jump = null
      single = true
      pause(false)
      seek(index + 1)
    } else if (run.seconds !== null) {
      jump = null
      complete()
    } else status()
    return
  }
  const next =
    jump === 'finish'
      ? -1
      : frames.findIndex((f, i) => {
          if (i <= index) return false
          if (jump === 'day') return f.day !== scene.day
          return jump === 'lot' && f.lot && f.lot !== scene.lot
        })
  if (next !== -1) {
    jump = null
    seek(next, paused, false)
  } else if (run.seconds !== null) {
    jump = null
    seek(frames.length - 1, true, false)
    complete()
  } else status()
}
function complete() {
  if (game) return endGame()
  single = false
  soundRunning(false)
  pause(true)
  showResults('done', run)
}
function step(direction) {
  jump = null
  single = false
  if (!frames.length) return
  if (direction < 0 && index === 0) return
  if (direction > 0 && index + 1 === frames.length) {
    jump = 'step'
    pause(true)
    checkJump()
    return
  }
  single = true
  pause(false)
  seek(index + direction, false, direction > 0)
}
$('#back').onclick = () => step(-1)
$('#next').onclick = () => step(1)
$('#pause').onclick = () => {
  jump = null
  const resume = paused || single
  single = false
  pause(!resume)
  status()
}
$('#seek').oninput = (e) => {
  jump = null
  single = false
  seek(+e.target.value, paused, false)
}
// Leaving a run takes a second, deliberate click, so that this button never loses one.
$('#home').onclick = () => {
  const resume = !paused && !single
  jump = null
  single = false
  pause(true)
  if (run.days.length) status()
  show(
    'Paused',
    `<div class="actions"><button id="resume" class="primary">${resume ? 'Resume' : 'Back to the island'}</button>
    ${game ? '' : `<button id="restart" ${frames.length ? '' : 'disabled'}>Watch from day 1</button>`}
    <button id="leave">Main menu</button></div>
    <p class="note">Going to the main menu ends this ${game ? 'game' : 'run'}.</p>`,
    true,
  )
  $('#resume').onclick = () => {
    $('#modal').close()
    if (resume) pause(false)
  }
  if (!game)
    $('#restart').onclick = () => {
      $('#modal').close()
      pause(false)
      seek(0)
    }
  $('#leave').onclick = home
}
$('#invite').onclick = () => {
  home()
  select(presets[0])
  go('markets')
}
$('#stats').onclick = () => showResults('results', run)
for (const [id, kind] of [
  ['lot', 'lot'],
  ['tomorrow', 'day'],
  ['finish', 'finish'],
]) {
  $('#' + id).onclick = () => {
    if (single) pause(true, true)
    single = false
    jump = kind
    checkJump()
  }
}
function foodBar(level) {
  const cells = [1, 2, 3].map((n) => `<i class="${n <= level ? 'full' : ''}"></i>`).join('')
  return `<span class="food level-${Math.max(0, level)}">Food ${Math.max(0, level)}/3 ${cells}</span>`
}
function condition(actor) {
  if (actor.death) return 'Died on day ' + actor.death
  if (actor.food !== undefined) return foodBar(actor.food)
  return actor.hunger + ' / ' + run.config.hunger_limit + ' missed meals'
}
function details(hit) {
  const isBuyer = hit.role === 'consumer'
  const actor = (isBuyer ? scene.people : scene.fleet)[hit.id - 1]
  const bid = isBuyer && scene.bids?.find((b) => b.id === hit.id)
  if (!isBuyer)
    return `<strong>${actor.name} · Fisherman</strong><p>${actor.caught} caught · ${actor.sold} sold</p>${actor.revenue} coins earned`
  const secret = game && actor.id !== PLAYER
  const stock = actor.stock.map((i) => fish[i.type]).join(', ') || 'Empty'
  // A player may not look into the purses and plans of the others.
  const purse = secret ? '' : actor.budget + ' coins · '
  return `<strong>${nameOf(actor)}${run.player === actor.id ? '' : ' · Consumer'}</strong>
    ${run.player === actor.id ? '' : `<p>${actor.personality} · Prefers ${fish[actor.preference]}</p>`}
    <p>${purse}${actor.wins} won<br>Stock · ${stock}${actor.credit ? '<br>One bonus dinner available' : ''}</p>
    ${condition(actor)}
    ${secret ? '' : memories(actor)}
    ${bid ? '<p><strong>' + bid.action + '</strong> ' + (secret ? '' : escapeText(bid.reason)) + '</p>' : ''}`
}
function memories(actor) {
  if (actor.death || !actor.memory?.length) return ''
  const days = actor.memory.map(({ day, prices, lost, hungry }) => {
    const paid = Object.entries(prices)
      .filter(([, price]) => price !== null)
      .map(([kind, price]) => fish[kind] + ' ' + price)
    const notes = [paid.join(', ') || 'No sales']
    if (lost) notes.push(lost + (lost === 1 ? ' sale' : ' sales') + ' lost')
    if (hungry) notes.push('went hungry')
    return `<br>Day ${day} · ${notes.join(' · ')}`
  })
  return `<p><strong>Remembers</strong>${days.join('')}</p>`
}
function escapeText(text) {
  const element = document.createElement('span')
  element.textContent = text
  return element.innerHTML
}
const island = $('#island')
const pointers = new Map()
let dragging = false
function gesture(x, y, factor, dx = 0, dy = 0) {
  if (!frames.length) return
  if (dx || dy) following = null
  cameraGesture(x, y, factor, dx, dy, following)
  $('#unfollow').hidden = false
  $('#tooltip').hidden = true
}
island.onwheel = (e) => {
  if (!frames.length) return
  e.preventDefault()
  gesture(e.clientX, e.clientY, Math.exp(-e.deltaY * 0.0015))
}
island.onpointerdown = (e) => {
  if (!frames.length) return
  if (!pointers.size) dragging = false
  island.setPointerCapture(e.pointerId)
  pointers.set(e.pointerId, e)
}
island.onlostpointercapture = (e) => pointers.delete(e.pointerId)
function follow(hit) {
  resetCamera()
  following = hit
  $('#unfollow').hidden = !hit
}
$('#unfollow').onclick = () => follow(null)
$('#island').ondblclick = (e) => {
  const hit = pick(e.clientX, e.clientY)
  const dead = hit?.role === 'consumer' && scene.people[hit.id - 1].death
  follow(dead ? null : hit)
}
function historyFor(id, start = index) {
  const rows = []
  for (let i = start; i >= 0; i--) {
    const frame = frames[i]
    if (frame.event !== 'Decisions') continue
    const bid = frame.bids.find((b) => b.id === id)
    if (!bid) continue
    if (rows.length === 30) {
      rows.push(`<button data-older="${i}">Earlier decisions</button>`)
      break
    }
    rows.push(`<p>Day ${frame.day.day} · ${fish[frame.lot.type]} #${frame.lot.product} · ${frame.price} coins<br>
      <strong>${bid.action}</strong> ${game && id !== PLAYER ? '' : escapeText(bid.reason)}${bid.dialogue ? '<br>“' + escapeText(bid.dialogue) + '”' : ''}</p>`)
  }
  return rows.join('') || '<p>No decisions revealed yet.</p>'
}
function inspect(hit) {
  const previousLog = $('#inspector details')
  const sameBuyer = inspected?.id === hit?.id && hit?.role === 'consumer'
  const open = sameBuyer && previousLog?.open
  const scroll = $('#inspector').scrollTop
  inspected = hit
  $('#inspector').hidden = !hit
  if (!hit) return
  $('#inspector').innerHTML = '<button aria-label="Close details">×</button>' + details(hit)
  if (hit.role === 'consumer') {
    const log = document.createElement('details')
    log.innerHTML = '<summary>Decision history</summary><div></div>'
    log.ontoggle = () => {
      if (log.open && !log.lastChild.childElementCount) log.lastChild.innerHTML = historyFor(hit.id)
    }
    log.onclick = (event) => {
      const older = event.target.dataset.older
      if (older) event.target.outerHTML = historyFor(hit.id, Number(older))
    }
    $('#inspector').append(log)
    if (open) {
      log.open = true
      log.lastChild.innerHTML = historyFor(hit.id)
      $('#inspector').scrollTop = scroll
    }
  }
  $('#inspector button').onclick = () => inspect(null)
}
$('#island').onpointermove = (e) => {
  const last = pointers.get(e.pointerId)
  if (last) {
    const dx = e.clientX - last.clientX,
      dy = e.clientY - last.clientY
    if (!dragging && Math.hypot(dx, dy) < 4) return
    dragging = true
    pointers.set(e.pointerId, e)
    const other = [...pointers.values()].find((p) => p.pointerId !== e.pointerId)
    if (other) {
      const distance = (p) =>
        Math.max(1, Math.hypot(p.clientX - other.clientX, p.clientY - other.clientY))
      gesture(
        (last.clientX + other.clientX) / 2,
        (last.clientY + other.clientY) / 2,
        distance(e) / distance(last),
        dx / 2,
        dy / 2,
      )
    } else gesture(last.clientX, last.clientY, 1, dx, dy)
    return
  }
  if (!frames.length) return
  const hit = pick(e.clientX, e.clientY)
  const tip = $('#tooltip')
  tip.hidden = !hit
  $('#island').style.cursor = hit ? 'pointer' : 'default'
  if (!hit) return
  tip.innerHTML = details(hit)
  tip.style.left = Math.min(e.clientX + 13, innerWidth - tip.offsetWidth - 8) + 'px'
  tip.style.top = Math.max(6, e.clientY - tip.offsetHeight - 8) + 'px'
}
$('#island').onpointerleave = () => ($('#tooltip').hidden = true)
$('#island').onclick = (e) => {
  if (dragging) return
  if (!frames.length) return
  $('#tooltip').hidden = true
  const hit = pick(e.clientX, e.clientY)
  if (roaming() && (!hit || (hit.role === 'consumer' && hit.id === PLAYER))) {
    walkTo(e.clientX, e.clientY)
    inspect(null)
  } else inspect(hit)
}
const directions = {
  ArrowUp: [0, -1],
  ArrowDown: [0, 1],
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  KeyW: [0, -1],
  KeyS: [0, 1],
  KeyA: [-1, 0],
  KeyD: [1, 0],
}
const held = new Set()
function walkKeys() {
  let [dx, dy] = [0, 0]
  for (const code of held) {
    dx += directions[code][0]
    dy += directions[code][1]
  }
  steer(dx, dy)
}
document.addEventListener('keyup', (e) => {
  if (held.delete(e.code)) walkKeys()
})
addEventListener('blur', () => {
  held.clear()
  steer(0, 0)
})
function playKey(e) {
  if (roaming() && directions[e.code]) {
    e.preventDefault()
    held.add(e.code)
    walkKeys()
  } else if (!e.repeat && myTurn() && !game.leaving) {
    const letter = e.key.toUpperCase()
    if ('BWS'.includes(letter)) bid(letter)
  }
}
document.addEventListener('keydown', (e) => {
  if (!frames.length || $('#modal').open || e.target.matches('select,input')) return
  if (e.code === 'Space' && !e.target.matches('button,summary')) {
    e.preventDefault()
    $('#pause').click()
  }
  if (game) {
    if (!e.ctrlKey && !e.metaKey && !e.altKey) playKey(e)
  } else if (e.key === 'ArrowRight') $('#next').click()
  else if (e.key === 'ArrowLeft') $('#back').click()
  if (e.key === 'Escape') {
    follow(null)
    inspect(null)
  }
})
document.addEventListener('visibilitychange', () => {
  if (document.hidden) soundRunning(false)
})
let previous = performance.now(),
  clock = 0
function animate(now) {
  const dt = Math.min(0.12, (now - previous) / 1000)
  previous = now
  if (scene.phase === 'preview' || (!paused && !$('#modal').open && !jump)) {
    clock += dt
    if (frames.length) {
      elapsed += dt * Number($('#speed').value)
      scene.progress = Math.min(1, elapsed / scene.duration)
      if (scene.progress >= 1) {
        if (single) {
          single = false
          if (!explain()) pause(true, true)
        } else if (explain()) {
          // Playback waits for the visitor.
        } else if (roaming() && scene.event !== 'Fishing') {
          // The player moves on when they are ready.
        } else if (myTurn()) {
          // Someone with enough food lets the sales run, with a moment to step in.
          if (game.question.stocked && !game.leaving && !game.problem && elapsed > 2.4) bid('W')
        } else if (game && !game.over && scene.event === 'Night' && scene.people[PLAYER - 1].death)
          endGame()
        else if (index + 1 < frames.length) seek(index + 1)
        else if (run.seconds !== null) complete()
      }
    }
  }
  if (holding && !$('#modal').open) clock += dt
  scene.follow = following
  scene.speed = Number($('#speed').value)
  scene.player = run?.player
  scene.arrive = roaming() ? onward : null
  const buffering = !game && index === frames.length - 1 && scene.progress === 1 && run?.seconds === null
  soundRunning(
    (screen === 'mixer' && !document.hidden) ||
    !!frames.length &&
      (!paused || holding) &&
      !jump &&
      !buffering &&
      !$('#modal').open &&
      !document.hidden,
  )
  render(scene, clock, dt)
  requestAnimationFrame(animate)
}
requestAnimationFrame(animate)
// Clicks are lost until everything above has loaded.
$('#menu').inert = false
if (opening) {
  const record = await fetch(opening).then((r) => r.json())
  save(record)
  // A quick visitor may already have started a run.
  if (!run) {
    load(record)
    seek(0)
    $('#invite').hidden = false
    // Browsers only allow sound after a click.
    document.addEventListener('click', unlock, { once: true })
  }
}
