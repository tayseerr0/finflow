// Loads Python once, then answers each { id, config } message with one record per
// simulated day. A message that also has answers is a move in a game and gets one record.
const PYODIDE = 'https://cdn.jsdelivr.net/pyodide/v314.0.8/full/'

async function start() {
  const { loadPyodide } = await import(PYODIDE + 'pyodide.mjs')
  const [python, archive] = await Promise.all([
    loadPyodide({ indexURL: PYODIDE }),
    fetch('engine.zip').then((r) => {
      if (!r.ok) throw Error('engine.zip: ' + r.status)
      return r.arrayBuffer()
    }),
  ])
  python.unpackArchive(archive, 'zip')
  return python.pyimport('bridge')
}

const engine = start()
engine.then(
  () => postMessage({ ready: true }),
  (error) => {
    console.error(error)
    postMessage({
      failure: 'The simulation engine could not load. Check your connection and reload the page.',
    })
  },
)

onmessage = async ({ data: { id, config, answers, known } }) => {
  const bridge = await engine.catch(() => null)
  if (!bridge) return
  try {
    if (answers !== undefined) postMessage({ id, record: bridge.move(config, answers, known) })
    else bridge.run(config, (record) => postMessage({ id, record }))
  } catch (error) {
    console.error(error)
    postMessage({ id, error: 'The market could not run. Check settings and retry.' })
  }
}
