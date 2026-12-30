// What the player sees and reads during a game. app.js holds the state and the buttons.
export const GAME = { fishers: 2, consumers: 6, days: 7, catch_min: 4, catch_max: 6 }
export const PLAYER = 1
const NIGHT = 2

export function supply(person, config) {
  const value = (item) => (config.bonus && item.type === person.preference ? 2 : 1)
  return person.food + person.stock.reduce((total, item) => total + value(item), 0)
}
// One sentence on how safe the player is. After dinner, tonight is already covered.
export function outlook(person, config, fed) {
  const food = supply(person, config)
  const missing = (nights) => `${nights * NIGHT - food} more food`
  if (fed) return food < NIGHT ? `Tomorrow you need ${missing(1)}.` : 'You are safe tomorrow too.'
  if (food < NIGHT) return `You need ${missing(1)} to survive tonight.`
  if (food < 2 * NIGHT) return `Safe tonight. Tomorrow you need ${missing(2)}.`
  return 'You have enough for tonight and tomorrow.'
}
export function pantry(person, config, day, names) {
  if (!person.stock.length) return 'Empty'
  return person.stock
    .map((item) => {
      const left = item.day + config.shelf_life - 1 - day
      const when = left <= 0 ? 'tonight' : left === 1 ? 'tomorrow' : `in ${left} days`
      return `${names[item.type]} <small>spoils ${when}</small>`
    })
    .join(', ')
}
// The price that comes next if nobody buys, or null at the lowest one.
export function nextPrice(lot, price, floor) {
  if (price === floor) return null
  return Math.max(floor, price - Math.max(1, Math.ceil((lot.prices[0] - floor) / 4)))
}

// Bids the player made at the price that sold the fish, and how many a random draw decided against them.
function luck(run) {
  const bids = run.days
    .flatMap((day) => day.lots)
    .filter((lot) => lot.rounds.at(-1)?.some((b) => b.id === PLAYER && b.action === 'BUY'))
  return { bids: bids.length, lost: bids.filter((lot) => lot.winner !== PLAYER).length }
}
export function ending(run) {
  const you = run.days.at(-1).people[PLAYER - 1]
  const computer = run.computer
  const nights = (person) => (person.death ? person.death - 1 : run.config.days)
  const [mine, theirs] = [nights(you), nights(computer)]
  const { bids, lost } = luck(run)
  const row = (label, value) =>
    `<tr><td>${label}</td><td>${value(you)}</td><td>${value(computer)}</td></tr>`
  const verdict =
    mine > theirs
      ? 'You outlasted a computer player in the same market.'
      : mine < theirs
        ? 'A computer player lasted longer in the same market.'
        : 'A computer player lasted just as long in the same market.'
  return {
    title: you.death ? `You starved on day ${you.death}` : `You survived all ${run.config.days} days`,
    html: `<p>${verdict}</p>
      <table><thead><tr><th></th><th>You</th><th>Computer</th></tr></thead><tbody>
      ${row('Nights survived', nights)}
      ${row('Fish bought', (p) => p.wins)}
      ${row('Average price', (p) => (p.wins ? Math.round(p.spent / p.wins) : '—'))}
      ${row('Coins left', (p) => p.budget)}</tbody></table>
      <p class="note">${bids ? `You bid on ${bids} fish at the selling price and lost ${lost} of them to the random draw.` : 'You never bid on a fish.'}
      The computer had the same catches, coins and neighbors.</p>`,
  }
}
