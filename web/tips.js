// What the Learn run explains, by event. Each tip appears once, when its event has played out.
const many = (n, thing) => `${n} ${thing}${n === 1 ? '' : 's'}`
const tips = {
  Fishing: ({ income }) =>
    `A new day starts. Everyone earns ${many(income, 'coin')} while the fishermen are at sea.`,
  Catch: ({ day }) =>
    `Today's catch is ${day.lots.length} fish. Each neighbor uses up 2 food a night, and a fish gives back 1.`,
  Price: ({ price }) =>
    `Every fish is sold on its own. This one starts at ${price} coins, and the price drops until somebody wants it.`,
  Decisions: () =>
    'A green check means "I want it at this price". An hourglass means "I will wait for a lower one". Click a neighbor to read why.',
  Tie: () => 'More than one neighbor wants this fish at the same price, so luck picks the winner.',
  Exchange: () => 'The winner pays the fisherman and keeps the fish for dinner.',
  Discard: () => 'Nobody wanted this fish, even at the lowest price, so it is thrown away.',
  Dinner: () =>
    'Everyone has eaten what they could. The bar above each neighbor shows their food, from 0 to 3.',
  Night: ({ day }) =>
    (day.deaths.length ? 'Some neighbors ran out of food tonight. ' : 'Everyone made it through the night. ') +
    'Whoever falls below 0 food dies. Tomorrow the market opens again, and you can speed it up or skip ahead below.',
}
export const tipFor = (scene) => tips[scene.event]?.(scene)
