// Two local audio sprites keep playback independent of the network and provider.
const [ranges, parts] = await Promise.all(
  ['sounds.json', 'music.json'].map((file) => fetch(file).then((r) => r.json())),
)
const music = document.querySelector('#music')
const ambience = document.querySelector('#ambience')
const effects = document.querySelector('#effects')
let context, buffer, output, score, background, foreground, current, sleep
let running = false
const stems = new Map()
const loops = new Map()
const active = new Set()

function fade(gain, value, seconds) {
  gain.cancelScheduledValues(context.currentTime)
  gain.setTargetAtTime(value, context.currentTime, seconds)
}

function volumes() {
  if (!context) return
  fade(score.gain, music.valueAsNumber / 100, 0.04)
  fade(background.gain, ambience.valueAsNumber / 100, 0.04)
  fade(foreground.gain, effects.valueAsNumber / 100, 0.04)
}
music.oninput = ambience.oninput = effects.oninput = volumes

let playbackSpeed = 1
function play(key, volume, delay = 0, loop = false) {
  const [offset, length] = ranges[key]
  const source = context.createBufferSource()
  source.buffer = buffer
  const channel = context.createGain()
  channel.gain.value = volume
  source.connect(channel).connect(loop ? background : foreground)
  if (loop) {
    source.loop = true
    source.loopStart = offset
    source.loopEnd = offset + length
    loops.set(key, channel.gain)
    source.start(0, offset)
  } else {
    source.onended = () => active.delete(source)
    active.add(source)
    const start = context.currentTime + delay
    const duration = Math.min(
      length,
      key === 'bell' ? 0.72 : key === 'steps' ? 1.45 / playbackSpeed : length,
    )
    channel.gain.setValueAtTime(volume, start + duration * 0.72)
    channel.gain.linearRampToValueAtTime(0, start + duration)
    source.start(start, offset, duration)
  }
}

// The parts are the same length and start together, so any mix of them stays in time.
function startMusic(audio) {
  const start = context.currentTime + 0.05
  for (const [key, [offset, length]] of Object.entries(parts)) {
    const source = context.createBufferSource()
    source.buffer = audio
    source.loop = true
    source.loopStart = offset
    source.loopEnd = offset + length
    const channel = context.createGain()
    channel.gain.value = 0
    source.connect(channel).connect(score)
    source.start(start, offset)
    stems.set(key, channel.gain)
  }
  mixMusic(current)
}

// Guitar runs through the day. The flute joins it in the morning and for two sales in every
// four, the marimba plays for the market, and a lullaby takes over from dinner.
function mixMusic(scene) {
  if (!stems.size) return
  const { phase, event, day, lot } = scene || {}
  const auction = phase === 'auction'
  const late = phase === 'evening' || phase === 'night'
  const grief = event === 'Night' && day.deaths.length
  const mix = {
    base: !scene || phase === 'night' ? 0 : late ? 0.4 : auction ? 0.8 : 1,
    tune: phase === 'morning' ? 1 : auction && day.lots.indexOf(lot) % 4 > 1 ? 0.8 : 0,
    groove: auction ? 1 : phase === 'gathering' ? 0.6 : 0,
    lullaby: !late ? 0 : grief ? 0.35 : 1,
  }
  for (const [key, gain] of stems) fade(gain, mix[key], 0.7)
}

export function unlock() {
  if (context || !window.AudioContext) return
  context = new AudioContext()
  output = context.createGain()
  output.connect(context.destination)
  ;[score, background, foreground] = [0, 1, 2].map(() => {
    const channel = context.createGain()
    channel.connect(output)
    return channel
  })
  volumes()
  fetch('harbor.mp3')
    .then((r) => r.arrayBuffer())
    .then((bytes) => context.decodeAudioData(bytes))
    .then((audio) => {
      buffer = audio
      for (const key of ['surf', 'night', 'market']) play(key, 0, 0, true)
      if (current)
        soundStep(current, current.event === 'Fishing' && current.progress < 0.25, playbackSpeed)
    })
    .catch(() => {
      document.querySelector('#sound summary').textContent = 'Audio unavailable'
    })
  // The game plays on without music if this file fails.
  fetch('music.mp3')
    .then((r) => r.arrayBuffer())
    .then((bytes) => context.decodeAudioData(bytes))
    .then(startMusic)
    .catch(() => {
      music.disabled = true
    })
}

export function soundRunning(on) {
  if (!context || on === running) return
  running = on
  // A short fade keeps the music from being cut off mid-note.
  clearTimeout(sleep)
  fade(output.gain, on ? 1 : 0, 0.04)
  if (on) context.resume()
  else sleep = setTimeout(() => context.suspend(), 200)
}

export function soundStep(scene, cue = true, speed = 1) {
  current = scene
  playbackSpeed = speed
  mixMusic(scene)
  if (!buffer) return
  if (!cue || !scene) {
    for (const source of active) source.stop()
    active.clear()
  }
  const { phase, event, day, bids } = scene || {}
  const night = phase === 'night'
  const market = phase === 'auction' || phase === 'gathering'
  const buyers = bids?.filter((b) => b.action === 'BUY').length
  const audible = event === 'Decisions' ? buyers : event !== 'Price' || scene.round > 1
  const duck = cue && phase === 'auction' && audible
  const crowd = loops.get('market')
  fade(crowd, market ? (duck ? 0.08 : 0.16) : 0, duck ? 0.035 : 0.25)
  if (duck) crowd.setTargetAtTime(0.16, context.currentTime + 0.45, 0.25)
  fade(loops.get('night'), night ? 0.12 : 0, 0.32)
  fade(loops.get('surf'), !scene ? 0 : night ? 0.05 : 0.09, 0.25)
  if (!scene || !cue) return
  const fast = speed >= 5
  switch (event) {
    case 'Fishing':
      play('wash', 0.08)
      play('reel', 0.22, Math.max(0, 2.1 - scene.progress * scene.duration) / speed)
      break
    case 'Catch':
      if (day.lots.length) {
        play('splash', 0.15)
        play('catch', 0.19, 0.12 / speed)
      }
      break
    case 'Gathering':
    case 'Return home':
      if (!fast) play('steps', 0.34)
      break
    case 'Offer':
      if (scene.lot === day.lots[0]) play('bell', 0.14)
      play('fish', 0.31, 0.22 / speed)
      play('tap', 0.15, 0.24 / speed)
      break
    case 'Price':
      if (scene.round > 1) play('tick', fast ? 0.13 : 0.24)
      break
    case 'Decisions':
      if (buyers) play('card', 0.62)
      if (buyers > 1 && !fast) play('card', 0.43, 0.085)
      break
    case 'Tie':
      for (let i = 0; i < (fast ? 1 : 4); i++) play('tick', 0.2, (i * (i + 3) * 0.09) / speed)
      break
    case 'Winner':
      play('chime', fast ? 0.055 : 0.11)
      break
    case 'Exchange':
      play('coins', 0.47)
      break
    case 'Discard':
      play('tap', 0.23)
      break
    case 'Dinner':
      if (day.meals.length || day.morning.some((p) => p.credit)) play('meal', 0.4)
      break
    case 'Night':
      if (day.deaths.length) {
        fade(loops.get('surf'), 0.008, 0.08)
        loops.get('surf').setTargetAtTime(0.05, context.currentTime + 0.7, 0.35)
      }
  }
}
