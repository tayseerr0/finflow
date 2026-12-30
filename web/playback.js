// Consumers who ate tonight. Runs saved under earlier rules also have nights covered by a credit.
export function fedCount(day) {
  return new Set(day.meals.map((m) => m.consumer)).size + day.morning.filter((p) => p.credit).length
}

// Each step represents the visible state at its destination. Share unchanged
// snapshots so long runs and backward seeks never need a second simulation.
// In a game, an open day ends at the price that the player is asked about.
export function daySteps(day, income) {
  const steps = []
  let people = day.morning
  let fleet = day.fleet_start.map((boat, i) => ({
    ...boat,
    caught: boat.caught - day.catches[i],
  }))
  function add(phase, event, duration, extra = {}) {
    steps.push({ day, phase, event, duration, people, fleet, ...extra })
  }
  add('morning', 'Fishing', 3.3, { income })
  fleet = day.fleet_start
  add('morning', 'Catch', 1.6)
  add('gathering', 'Gathering', 2.4)
  let lastSeller
  for (const lot of day.lots) {
    add('auction', 'Offer', 1.2, { lot, lastSeller })
    lastSeller = lot.fisher
    let offer
    lot.rounds.forEach((bids, i) => {
      offer = { lot, price: lot.prices[i], round: i + 1 }
      add('auction', 'Price', 0.9, offer)
      offer = { ...offer, bids }
      add('auction', 'Decisions', 1.25, offer)
    })
    if (lot.open) {
      add('auction', 'Price', 0.9, { lot, price: lot.prices.at(-1), round: lot.prices.length })
      return steps
    }
    if (!lot.winner) {
      add('auction', 'Discard', 1.2, { ...offer, outcome: true })
      continue
    }
    const budget = new Map(people.map((p) => [p.id, p.budget]))
    const tied = offer.bids
      .filter((b) => b.action === 'BUY' && budget.get(b.id) >= offer.price)
      .map((b) => b.id)
    if (tied.length > 1) {
      offer = { ...offer, tied }
      add('auction', 'Tie', 1.5, offer)
    }
    add('auction', 'Winner', 1.15, offer)
    people = people.map((p) =>
      p.id !== lot.winner
        ? p
        : {
            ...p,
            budget: p.budget - lot.price,
            spent: p.spent + lot.price,
            wins: p.wins + 1,
            favorites: p.favorites + Number(p.preference === lot.type),
            stock: [...p.stock, { id: lot.product, type: lot.type, day: day.day }],
          },
    )
    fleet = fleet.map((boat) =>
      boat.id !== lot.fisher
        ? boat
        : {
            ...boat,
            revenue: boat.revenue + lot.price,
            sold: boat.sold + 1,
          },
    )
    add('auction', 'Exchange', 1.5, { ...offer, outcome: true })
  }
  add('evening', 'Return home', 2.2, { lastSeller })
  const consumed = new Set(day.meals.map((m) => m.id))
  people = people.map((p) => {
    const stock = p.stock.filter((item) => !consumed.has(item.id))
    const final = day.people[p.id - 1]
    return { ...p, stock, food: final.food, meals: final.meals, credit: final.credit }
  })
  add('evening', 'Dinner', 1.8)
  people = day.people.map((p) => (p.death === day.day ? { ...p, death: null } : p))
  add('evening', 'Hunger', 3.2)
  people = day.people
  fleet = day.fleet
  add('night', 'Night', 2.5)
  return steps
}
