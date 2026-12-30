// Runs simulations on the FinFlow server. The browser demo replaces this file with demo/backend.js.
export const { defaults, limits, live } = await fetch('/settings').then((r) => r.json())
export const engine = 'LangGraph'
export const note = ''
export const opening = null

// Yields { day } for each computed day, then { seconds }.
export async function* simulate(config, signal) {
  const headers = { 'Content-Type': 'application/json' }
  if (config.policy === 'gemini') headers['X-FinFlow-Live'] = 'confirmed'
  const response = await fetch('/simulate', {
    method: 'POST',
    headers,
    body: JSON.stringify(config),
    signal,
  })
  if (response.status === 409)
    throw Error('Gemini is busy or over budget. Reload to check the remaining allowance.')
  if (!response.ok)
    throw Error('Market unavailable (' + response.status + '). Check settings and retry.')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let text = ''
  while (true) {
    const { value, done } = await reader.read()
    if (done) return
    text += value
    const records = text.split('\n')
    text = records.pop()
    for (const line of records) yield JSON.parse(line)
  }
}

// Sends every answer so far and returns the days from `known` on, with the next question.
export async function play(config, answers, known, signal) {
  const response = await fetch('/play', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ config, answers, known }),
    signal,
  })
  if (!response.ok) throw Error('Game unavailable (' + response.status + ').')
  return response.json()
}
