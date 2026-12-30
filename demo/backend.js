// Runs simulations in a background worker, so the demo needs no server. Same exports as web/backend.js.
export const { defaults, limits, live } = await fetch('settings.json').then((r) => r.json())
export const engine = 'Plain-loop engine'
export const note =
  'This demo runs in your browser on a plain-loop engine, tested to match the LangGraph version in the ' +
  '<a href="https://github.com/tayseerr0/finflow">repository</a>.'
export const opening = 'opening.json'

const worker = new Worker(new URL('worker.js', import.meta.url), { type: 'module' })
let ready = false
let failure = null
let latest = 0
let receive = () => {}
worker.onmessage = ({ data }) => {
  if (data.ready) ready = true
  else if (data.failure) failure = data.failure
  if (data.failure || data.id === latest) receive(data)
}
worker.onerror = () => {
  failure = 'The simulation engine could not start in this browser.'
  receive({ failure })
}

// Yields { day } for each computed day, then { seconds }. A new run replaces the one before it.
export async function* simulate(config) {
  if (failure) throw Error(failure)
  const id = ++latest
  const inbox = []
  let wake
  receive = (message) => {
    inbox.push(message)
    wake?.()
  }
  worker.postMessage({ id, config: JSON.stringify(config) })
  if (!ready) yield { waiting: 'Starting Python in your browser…' }
  while (id === latest) {
    if (!inbox.length) await new Promise((resolve) => (wake = resolve))
    const message = inbox.shift()
    if (message.failure || message.error) throw Error(message.failure || message.error)
    const record = JSON.parse(message.record)
    yield record
    if (record.seconds !== undefined) return
  }
}

// Sends every answer so far and returns the days from `known` on, with the next question.
export async function play(config, answers, known) {
  if (failure) throw Error(failure)
  const id = ++latest
  const message = await new Promise((resolve) => {
    receive = resolve
    worker.postMessage({ id, config: JSON.stringify(config), answers, known })
  })
  if (message.failure || message.error) throw Error(message.failure || message.error)
  return JSON.parse(message.record)
}
