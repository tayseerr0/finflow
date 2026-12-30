// The same world coordinates drive the overview, auction zoom and hit testing.
const canvas = document.querySelector('#island')
const ctx = canvas.getContext('2d')
const atlas = new Image()
atlas.src = 'harbor.png'
const [rects] = await Promise.all([fetch('harbor.json').then((r) => r.json()), atlas.decode()])
const ground = document.createElement('canvas')
ground.width = 800
ground.height = 520
let c = ground.getContext('2d')
c.translate(400, 260)
c.imageSmoothingEnabled = false
// Half the width and height of the island.
const RX = 300
const RY = 168
let time = 0
let seed = 5392
const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647
const clamp = (x) => Math.max(0, Math.min(x, 1))
const ease = (x) => x * x * (3 - 2 * x)
const mix = (a, b, t) => a + (b - a) * t
const box = (x, y, w, h, color) => {
  c.fillStyle = color
  c.fillRect(Math.round(x), Math.round(y), w, h)
}
function sprite(key, x, y, scale = 1, frames = 1, frame = 0, flip = false) {
  const [u, v, width, h] = rects[key]
  const w = width / frames
  c.save()
  c.translate(Math.round(x), Math.round(y))
  if (flip) c.scale(-1, 1)
  c.drawImage(
    atlas,
    u + w * (Math.floor(frame) % frames),
    v,
    w,
    h,
    -Math.round((w * scale) / 2),
    -Math.round(h * scale),
    Math.round(w * scale),
    Math.round(h * scale),
  )
  c.restore()
}
function tile(n, x, y) {
  const [u, v] = rects.town
  c.drawImage(atlas, u + (n % 12) * 16, v + Math.floor(n / 12) * 16, 16, 16, x, y, 16, 16)
}
function shadow(x, y, w = 10) {
  box(x - w / 2, y - 2, w, 3, '#392c432e')
  box(x - w / 2 + 2, y - 3, w - 4, 5, '#392c4326')
}
function coast(x, y) {
  const angle = Math.atan2(y / RY, x / RX)
  return (
    Math.hypot(x / RX, y / RY) +
    0.029 * Math.sin(7 * angle) +
    0.021 * Math.cos(11 * angle) +
    0.015 * Math.sin(15 * angle)
  )
}
function shore() {
  // Paint from offshore shallows up to two stepped beach terraces.
  for (let y = -222; y < 223; y += 3)
    for (let x = -372; x < 372; x += 3) {
      const r = coast(x, y)
      const land = coast(x, y + 5)
      let color
      if (land < 0.88) color = '#8ccc58'
      else if (land < 0.895) color = '#639746'
      else if (land < 0.91) color = '#a77a4b'
      else if (r < 0.975) color = '#ffdc87'
      else if (r < 0.99) color = '#ffecac'
      else if (r < 1.005) color = '#e7a65a'
      else if (r < 1.028) color = '#e0fff3'
      else if (r < 1.075) color = '#5ae3ce'
      else if (r < 1.15) color = '#27c7c1'
      else if (r < 1.21) color = '#19aeb7'
      else continue
      box(x, y, 3, 3, color)
    }
  for (let y = -172; y < 172; y += 16)
    for (let x = -304; x < 304; x += 16) {
      if (coast(x + 8, y + 13) < 0.79) tile(rand() < 0.75 ? 0 : 1, x, y)
    }
  for (let i = 0; i < 5100; i++) {
    const x = Math.floor(rand() * 676) - 338,
      y = Math.floor(rand() * 396) - 198
    const r = coast(x, y)
    if (r < 0.845) {
      box(x, y, 2, 1, rand() < 0.5 ? '#b8e566' : '#70b054')
      if (i % 16 === 0) box(x + 1, y - 1, 1, 2, '#488850')
    } else if (r > 0.93 && r < 0.98) box(x, y, 2, 1, '#e7b46b')
    else if (r > 1.025 && r < 1.18) box(x, y, 3, 1, '#aefff37a')
  }
}
function path(x, y, w, h) {
  box(x - 1, y + 1, w + 2, h, '#719548')
  box(x, y, w, h, '#edbb75')
  box(x + 1, y + 1, w - 2, h - 2, '#f8ce85')
  for (let i = 0; i < (w * h) / 16; i++) {
    box(
      x + rand() * (w - 4),
      y + rand() * (h - 2),
      2 + Math.floor(rand() * 2),
      1,
      i % 2 ? '#eeb879' : '#ffe19f',
    )
  }
}
function pier(x, y, h) {
  box(x - 17, y, 34, h + 4, '#16465d')
  for (let j = 0; j < h; j += 16) {
    sprite('planks_center', x - 8, y + j + 16)
    sprite('planks_center', x + 8, y + j + 16)
    for (const side of [-1, 1]) sprite('pier_post', x + side * 16, y + j + 12)
  }
  for (const dx of [-8, 8]) sprite('planks_bottom', x + dx, y + h)
}
const homes = [
  [-158, -42],
  [158, -42],
  [-228, 30],
  [228, 30],
  [-92, -98],
  [92, -98],
  [-170, 92],
  [170, 92],
]
const decor = []
// Where nobody strolls, as [left, top, right, bottom]: inside scenery, or hidden right behind it.
const solid = [[-84, -72, 84, -12]]
// What stops the player: only the ground that things stand on, so they can walk behind the rest.
const bases = []
function base(x, y, half, depth) {
  bases.push([x - half - 3, y - depth, x + half + 3, y + 2])
}
function prop(key, x, y, scale = 1) {
  const half = (rects[key][2] * scale) / 2
  const top = rects[key][3] * scale
  if (!key.startsWith('flower'))
    solid.push([x - half - 5, y - Math.max(7, top - 7), x + half + 5, y + 6])
  const building = key.startsWith('house') || key === 'inn'
  // Trees stand on their trunks and lanterns on their posts.
  const foot = key === 'tree_pine' || key === 'lantern_post' ? 3 : key.startsWith('tree') ? 6 : 0
  if (key !== 'flowers_mixed') base(x, y, foot ? foot * scale : half, building ? top * 0.4 : 5)
  decor.push({ x, y, half, top, draw: () => sprite(key, x, y, scale) })
}
function build() {
  shore()
  path(-240, 32, 480, 14)
  path(-172, -40, 344, 14)
  for (const side of [-1, 1]) {
    path(side * 158 - 6, -40, 12, 80)
    path(side * 82 - 6, -96, 12, 238)
    path(side > 0 ? 82 : -190, 101, 108, 12)
  }
  path(-13, 36, 26, 114)
  path(-8, -100, 16, 72)
  path(-87, -35, 174, 118)
  path(-96, -24, 192, 97)
  for (let k = 0; k < homes.length; k++) {
    const [x, y] = homes[k]
    prop(
      [
        'house_large_red',
        'house_large_blue',
        'house_small_blue',
        'house_small_red',
        'house_small_green',
        'house_small_red',
        'house_small_green',
        'house_small_blue',
      ][k],
      x,
      y,
      0.9,
    )
    prop('flower_pot_red', x + 24, y - 1, 0.9)
    prop('barrel', x - 26, y - 1, 0.8)
  }
  prop('inn', 0, -96, 0.88)
  for (const side of [-1, 1]) {
    for (let i = 0; i < 4; i++) prop('fence_h', side * (112 + i * 14), 72, 0.9)
    prop('bench', side * 124, 18)
    prop('lantern_post', side * 100, 34, 1.5)
    prop('lantern_post', side * 100, -28, 1.5)
    prop('tree_apple', side * 116, 0, 0.85)
    if (side > 0) prop('tree_apple', 118, 90, 0.8)
    prop('tree_oak_large', side * 48, -98, 0.85)
    prop('tree_round_blossom', side * 262, 6)
    prop('tree_oak_large', side * 200, -44)
    prop('tree_pine', side * 218, -36, 0.9)
    prop('tree_pine', side * 128, -98)
    prop('tree_pine', side * 143, -94, 0.8)
    prop('tree_pine', side * 158, -103, 0.7)
    prop('tree_pine', side * 270, 38, 0.9)
    prop('tree_apple', side * 226, 86, 0.8)
    prop('bush_flowers_pink', side * 270, 50)
    prop('rock_large', side * 272, 60)
    prop('rock_large', side * 228, 118, 0.8)
    prop('rock_large', side * 285, 10, 0.7)
    for (const x of [30, 49, 66]) prop('bush_berries', side * x, 100, 0.92)
    for (const x of [23, 41, 59]) prop('bush_flowers_pink', side * x, -66)
    for (const x of [112, 126, 140]) prop('bush_flowers_pink', side * x, 62)
    for (const x of [112, 140, 180]) prop('flowers_mixed', side * x, 28)
    for (const x of [18, 34]) prop('tree_pine', side * x, -128, 0.84)
  }
  for (const x of [-66, -50, 36, 52]) tile(5, x, 102)
  for (const x of [-82, 0, 82]) {
    const y = x ? 138 : 146
    pier(x, y, 48)
    prop('crate', x - 19, y + 2, 0.88)
    prop('barrel', x - 32, y + 1)
    prop('lantern_post', x + 18, y + 3, 1.6)
  }
  base(-118, 100, 15, 22)
  decor.push({ x: -118, y: 100, half: 17, top: 60, draw: () => sprite('windmill_anim', -118, 100, 0.65, 8, time * 5) })
  solid.push([-148, 33, -88, 105])
  base(0, -18, 80, 10)
  decor.push({ x: 0, y: -18, half: 40, top: 54, draw: stall })
  for (const side of [-1, 1]) {
    prop('goods_fish', side * 56, -19, 1.25)
    prop('crate', side * 48, -17)
    prop('barrel', side * 65, -16, 1.1)
  }
}
function stall() {
  shadow(0, -17, 80)
  for (let j = 0; j < 4; j++) sprite('planks_bottom', -24 + 16 * j, -17)
  for (const side of [-1, 1]) {
    box(side * 31 - 2, -63, 5, 43, '#513346')
    box(side * 31 - 1, -62, 2, 40, '#bc6937')
    sprite('lantern_post', side * 39, -19, 1.4)
    for (let j = 0; j < 47; j++) {
      const x = side * (j + 32),
        y = -57 + Math.round(7 * Math.sin(j / 15))
      box(x, y, 2, 1, '#764346')
      if (j % 8 === 5)
        for (let h = 0; h < 5; h++)
          box(
            x - 2 + Math.floor(h / 2),
            y + 1 + h,
            5 - 2 * Math.floor(h / 2),
            1,
            ['#e55142', '#fff2ab', '#277db6'][j % 3],
          )
    }
    box(side * 78, -58, 2, 37, '#704032')
    box(side * 78 - 1, -60, 4, 4, '#f5ad3c')
  }
  for (let i = -2; i <= 2; i++) sprite('stall_counter', i * 14, -21)
  for (const x of [-24, 24]) sprite('goods_fish', x, -26)
  // Scalloped sailcloth and painted timber sign.
  for (let i = 0; i < 9; i++) {
    const x = i * 8 - 36,
      red = i % 2 === 0
    box(x, -66, 8, 15, red ? '#c23938' : '#f1ba79')
    box(x, -64, 8, 10, red ? '#f35c40' : '#fff4c4')
    box(x + 1, -53, 6, 5, '#622c38')
    box(x + 1, -54, 6, 4, red ? '#df3933' : '#ffdf95')
  }
  box(-34, -68, 68, 2, '#6d3942')
  box(-14, -72, 28, 17, '#512e38')
  box(-12, -70, 24, 13, '#c57235')
  sprite('tuna', 0, -52, 1.45)
}
build()
c = ctx
const buyers = [
  'merchant',
  'villager',
  'farmer',
  'bard',
  'innkeeper',
  'elder',
  'priestess',
  'hero',
  'blacksmith',
]
const sea = Array.from({ length: 850 }, () => [
  rand() * 1300 - 650,
  rand() * 790 - 395,
  rand() * 6.28,
  rand() * 10,
])
const view = { x: 0, y: 0, zoom: 1 }
let freeView
let followZoom
export function resetCamera() {
  freeView = null
  followZoom = null
}
export function cameraGesture(x, y, factor, dx, dy, tracking) {
  const base = freeView || view
  const zoom = Math.max(0.55, Math.min(10, (followZoom ?? base.zoom) * factor))
  if (tracking) {
    followZoom = zoom
    return
  }
  followZoom = null
  const limit = (v, size, range) =>
    Math.max(size / 2 - range * zoom, Math.min(size / 2 + range * zoom, v))
  freeView = {
    x: limit(x + dx + ((base.x - x) * zoom) / base.zoom, innerWidth, 320),
    y: limit(y + dy + ((base.y - y) * zoom) / base.zoom, innerHeight, 205),
    zoom,
  }
}
let hits = []
export function pick(x, y) {
  return hits.findLast((h) => Math.abs(x - h.x) < h.r && Math.abs(y - h.y) < h.r * 1.35)
}
function waves() {
  box(-1000, -1000, 2000, 2000, '#128abb')
  for (const [x, y, t, w] of sea) {
    const wave = Math.sin(t + time * 1.4)
    box(x + wave * 3, y, 4 + Math.floor(w), 2, '#209ccb')
    box(x + wave * 3 + 2, y + 2, 3 + Math.floor(w), 1, '#1079b0')
    if (wave > 0.5) box(x + 2, y, 4, 1, '#82e5ed')
    if (wave > 0.95 && w > 7) {
      box(x + 4, y - 2, 1, 5, '#defdff')
      box(x + 2, y, 5, 1, '#defdff')
    }
  }
  c.drawImage(ground, -400, -260)
  for (let i = 0; i < 140; i++) {
    const a = i * 2.4,
      r = 1.09 + 0.025 * Math.sin(time + i)
    const x = Math.cos(a) * RX * r,
      y = Math.sin(a) * RY * r
    if (coast(x, y) > 1.04 && Math.sin(time * 1.3 + i) > 0.1) box(x, y, 4 + (i % 4), 1, '#d7ffec')
  }
  for (const side of [-1, 1]) {
    for (let i = 0; i < 3; i++)
      sprite('buoy_red', side * (190 + i * 17), 146 + Math.sin(time + i) * 2 + i * 4, 0.95)
    sprite('fishing_boat', side * 118, 190 + Math.sin(time + side) * 2, 2)
  }
  sprite('fishing_boat', 34, 198 + Math.sin(time) * 2, 1.8)
}
function seat(id) {
  const n = id - 1
  return [((n % 6) - 2.5) * 26, 22 + Math.floor(n / 6) * 27]
}
// Consumers spend the morning out in the open: on the square, by the stall and along the road.
const mornings = [
  [-78, 4],
  [28, 6],
  [118, 40],
  [-26, 52],
  [78, 50],
  [-78, 76],
  [0, 28],
  [-46, 78],
  [-78, 28],
  [78, 4],
  [0, 112],
  [-52, 28],
  [52, 28],
  [78, 28],
  [82, 112],
  [-78, 52],
  [26, 52],
  [-26, 6],
]
// Where the auction manager stands, on a small podium in front of the stall.
const PODIUM = [-44, -4]
const COUNTER = [0, -28]
function route(actor, role, scene) {
  const n = actor.id - 1
  const { phase, progress, lot, event } = scene
  const p = ease(clamp((progress - 0.025 * (n % 6)) / 0.82))
  if (role === 'manager') {
    const door = [0, -88]
    if (phase === 'morning') return [door, door, 1]
    if (phase === 'gathering') return [door, PODIUM, p]
    if (phase === 'evening') return [PODIUM, door, event === 'Return home' ? p : 1]
    return [PODIUM, PODIUM, 1]
  }
  if (role === 'consumer') {
    // Up to three people per house, standing clear of the trees and of each other.
    const start = doorstep(n)
    const outside = mornings[n]
    const market = seat(actor.id)
    if (phase === 'morning') return [outside, outside, 1]
    if (phase === 'gathering') return [outside, market, p]
    if (phase === 'evening')
      return [market, start, event === 'Return home' ? ease(clamp(progress * 1.3)) : 1]
    return [market, market, 1]
  }
  const start = [
    [-82, 112],
    [0, 112],
    [82, 112],
    [-104, 122],
    [104, 122],
  ][n]
  const dock = [
    [-82, 172],
    [0, 180],
    [82, 172],
    [-82, 152],
    [82, 152],
  ][n]
  const market = [
    [-88, -8],
    [88, -8],
    [-88, 18],
    [88, 18],
    [-88, 46],
  ][n]
  if (phase === 'morning')
    return [start, dock, event === 'Catch' ? 1 : ease(clamp(progress * 1.65))]
  if (phase === 'gathering') return [dock, market, p]
  const from = scene.lastSeller === actor.id ? COUNTER : market
  if (phase === 'auction') {
    const to = lot?.fisher === actor.id ? COUNTER : market
    if (event !== 'Offer') return [to, to, 1]
    return [from, to, ease(clamp(progress * 1.6))]
  }
  if (phase === 'evening')
    return [from, start, event === 'Return home' ? ease(clamp(progress * 1.3)) : 1]
  return [start, dock, 1]
}
// People stroll around the island in the morning, until they gather for the auction, and again
// after dinner, until they sleep. This is only for show and never touches the recorded run.
const strolls = new Map()
const spots = new Map()
const goals = new Map()
const REACH = 46
const STROLL = 16
function open(x, y, blocks = solid) {
  if (coast(x, y) > 0.89) return false
  return !blocks.some(([l, t, r, b]) => x > l && x < r && y > t && y < b)
}
function clear(x, y, dx, dy, stride = 5, blocks = solid) {
  const steps = Math.ceil(Math.hypot(dx, dy) / stride)
  for (let i = 1; i <= steps; i++)
    if (!open(x + (dx * i) / steps, y + (dy * i) / steps, blocks)) return false
  return true
}
function stroll(key, x, y, roaming, delta, gap) {
  let s = strolls.get(key)
  if (!s)
    strolls.set(key, (s = { x: 0, y: 0, goal: null, wait: Math.random() * 0.8, dx: 0, dy: 0 }))
  s.moving = false
  // Seeking can put someone somewhere else entirely, where the old stroll makes no sense.
  if (Math.hypot(x - s.px, y - s.py) > 30) s.x = s.y = 0
  s.px = x
  s.py = y
  if (!roaming) {
    s.goal = null
    goals.delete(key)
    s.wait = Math.random() * 0.8
    const far = Math.hypot(s.x, s.y)
    if (!far) return s
    // Home within about a third of a second, however far the stroll went.
    const back = Math.min(1, (delta * Math.max(110, far * 5)) / far)
    s.dx = -s.x
    s.dy = -s.y
    s.x = back === 1 ? 0 : s.x * (1 - back)
    s.y = back === 1 ? 0 : s.y * (1 - back)
    s.moving = back < 1
    return s
  }
  if (!s.goal) {
    s.wait -= delta
    if (s.wait > 0) return s
    for (let i = 0; i < 8 && !s.goal; i++) {
      const angle = Math.random() * Math.PI * 2
      const far = 14 + Math.random() * 30
      const gx = s.x + Math.cos(angle) * far
      const gy = s.y + Math.sin(angle) * far * 0.7
      // Avoid both where the others are and where they are heading.
      const crowded = [...spots, ...goals].some(
        ([other, [a, b]]) =>
          other !== key && Math.abs(a - x - gx) < gap && Math.abs(b - y - gy) < 14,
      )
      if (!crowded && Math.hypot(gx, gy) < REACH && clear(x + s.x, y + s.y, gx - s.x, gy - s.y))
        s.goal = [gx, gy]
    }
    if (s.goal) goals.set(key, [x + s.goal[0], y + s.goal[1]])
    if (!s.goal) {
      s.wait = 0.4
      return s
    }
  }
  s.dx = s.goal[0] - s.x
  s.dy = s.goal[1] - s.y
  const left = Math.hypot(s.dx, s.dy)
  const pace = Math.min(left, STROLL * delta)
  if (left > 0) {
    s.x += (s.dx / left) * pace
    s.y += (s.dy / left) * pace
  }
  s.moving = true
  if (left <= pace) {
    s.goal = null
    s.wait = 0.5 + Math.random() * 2
  }
  return s
}
// The player's own villager. They walk where the keys or a click send them, around the scenery.
const PACE = 52
const CELL = 6
let me = null
let heading = [0, 0]
let trail = []
let marked = null
let pointer = null
export function steer(dx, dy) {
  heading = [dx, dy]
  if (dx || dy) trail = []
}
export function walkTo(clientX, clientY) {
  if (!me) return
  let goal = [(clientX - view.x) / view.zoom, (clientY - view.y) / view.zoom]
  // A click on the marker, or on the arrow that points to it, leads to its middle.
  const near = marked && Math.abs(goal[0] - marked[0]) < 14 && Math.abs(goal[1] - marked[1] + 16) < 28
  if (near || (pointer && Math.hypot(clientX - pointer[0], clientY - pointer[1]) < 32)) goal = marked
  trail = findPath([me.x, me.y], goal)
}
// Breadth first over a coarse grid, to the reachable cell nearest the goal.
function findPath(from, goal) {
  const key = (i, j) => i + ',' + j
  const at = (i, j) => [from[0] + i * CELL, from[1] + j * CELL]
  const came = new Map([[key(0, 0), null]])
  const queue = [[0, 0]]
  let best = [0, 0]
  let shortest = Math.hypot(goal[0] - from[0], goal[1] - from[1])
  for (let head = 0; head < queue.length; head++) {
    const [i, j] = queue[head]
    const [x, y] = at(i, j)
    const left = Math.hypot(goal[0] - x, goal[1] - y)
    if (left < shortest) {
      shortest = left
      best = [i, j]
    }
    if (left < CELL) break
    for (const [a, b] of [
      [1, 0],
      [-1, 0],
      [0, 1],
      [0, -1],
    ]) {
      const next = key(i + a, j + b)
      if (came.has(next) || !open(...at(i + a, j + b), bases)) continue
      came.set(next, [i, j])
      queue.push([i + a, j + b])
    }
  }
  const cells = []
  for (let cell = best; cell; cell = came.get(key(...cell))) cells.unshift(at(...cell))
  if (shortest < CELL * 1.5 && open(...goal, bases)) cells.push(goal)
  // Cut the corners of the grid wherever the straight line is free.
  const path = []
  let here = from
  while (cells.length) {
    let n = cells.length - 1
    while (n > 0 && !clear(...here, cells[n][0] - here[0], cells[n][1] - here[1], 1, bases)) n--
    here = cells[n]
    path.push(here)
    cells.splice(0, n + 1)
  }
  return path
}
function walk(delta) {
  let [dx, dy] = heading
  let far = PACE * delta
  // A path already leads around everything.
  const guided = !dx && !dy && trail.length > 0
  if (guided) {
    dx = trail[0][0] - me.x
    dy = trail[0][1] - me.y
    const left = Math.hypot(dx, dy)
    if (left <= far) {
      far = left
      trail.shift()
    }
  }
  const length = Math.hypot(dx, dy)
  me.moving = length > 0 && delta > 0
  if (!me.moving) return
  me.dx = dx
  me.dy = dy
  const x = me.x + (dx / length) * far
  const y = me.y + (dy / length) * far
  // Slide along whatever is in the way. Someone who starts inside an obstacle may walk out.
  const stuck = guided || !open(me.x, me.y, bases)
  if (stuck || open(x, me.y, bases)) me.x = x
  if (stuck || open(me.x, y, bases)) me.y = y
}
const doorstep = (n) => {
  const [x, y] = homes[n % homes.length]
  const row = Math.floor(n / homes.length)
  return [x + [-15, 15, 0][row], y + [14, 14, 32][row]]
}
const roams = (scene) => scene.phase === 'morning' || scene.event === 'Hunger'
// Where the player should go next: their place at the auction, or home to sleep once they left it.
function destination(scene) {
  if (!scene.arrive || !me || !roams(scene)) return null
  if (scene.phase === 'morning') return seat(scene.player)
  const home = doorstep(scene.player - 1)
  if (Math.hypot(me.x - home[0], me.y - home[1]) > 24) me.away = true
  return me.away ? home : null
}
function placePlayer(actor, scene, delta) {
  const home = doorstep(actor.id - 1)
  if (roams(scene)) {
    if (!me) {
      me = { x: home[0], y: home[1], dx: 0, dy: 1, moving: false, away: false }
      trail = []
    }
    walk(delta / (scene.speed || 1))
    return { x: me.x, y: me.y, dx: me.dx, dy: me.dy, moving: me.moving }
  }
  if (scene.phase === 'gathering') {
    const from = me ? [me.x, me.y] : home
    const to = seat(actor.id)
    const t = ease(clamp(scene.progress / 0.82))
    const [dx, dy] = [to[0] - from[0], to[1] - from[1]]
    const moving = t < 1 && Math.hypot(dx, dy) > 2
    return { x: mix(from[0], to[0], t), y: mix(from[1], to[1], t), dx, dy, moving }
  }
  me = null
  return null
}
// Scenery in front of the player turns see-through, so that they never lose their villager.
function hides(item) {
  const middle = me ? me.y - 9 : 0
  return (
    !!me &&
    me.y < item.y &&
    Math.abs(me.x - item.x) < item.half + 2 &&
    middle > item.y - item.top &&
    middle < item.y
  )
}
function ellipse(x, y, r, color, alpha, line) {
  c.save()
  c.globalAlpha = alpha
  c.beginPath()
  c.ellipse(x, y, r, r * 0.6, 0, 0, Math.PI * 2)
  c.lineWidth = line || 1
  c[line ? 'strokeStyle' : 'fillStyle'] = color
  c[line ? 'stroke' : 'fill']()
  c.restore()
}
function ring(x, y) {
  ellipse(x, y - 1, 9, '#ffcf61', 0.45)
  ellipse(x, y - 1, 9, '#112844', 0.7, 2.4)
  ellipse(x, y - 1, 9, '#ffe27a', 1, 1.2)
}
// Unlike anything else on the island, so that it stands out on sand and grass.
const SIGN = '#38e1ff'
// A glowing spot on the ground with a beam and an arrow, as many games mark the next place to go.
function marker([x, y]) {
  const beat = (time * 0.8) % 1
  ellipse(x, y, 13, SIGN, 0.45)
  ellipse(x, y, 13, '#0b4f7a', 0.9, 2.6)
  ellipse(x, y, 13, '#c9f8ff', 1, 1.3)
  ellipse(x, y, 13 + beat * 9, SIGN, 1 - beat, 1.5)
  const beam = c.createLinearGradient(0, y - 46, 0, y)
  beam.addColorStop(0, SIGN + '00')
  beam.addColorStop(1, SIGN + 'aa')
  c.fillStyle = beam
  c.fillRect(Math.round(x - 11), Math.round(y - 46), 22, 46)
}
function arrowDown(x, y) {
  const top = Math.round(y - 38 + Math.sin(time * 5) * 3)
  for (const [grow, color] of [
    [1, '#112844'],
    [0, '#8ff0ff'],
  ]) {
    box(x - 2 - grow, top - grow, 5 + 2 * grow, 7 + grow, color)
    for (let i = 0; i < 6; i++) box(x - 5 - grow + i, top + 6 + i + grow, 11 + 2 * grow - 2 * i, 1, color)
  }
}
// On the edge of the screen, an arrow points to a marker that is out of view.
function compass([x, y], W, H) {
  const sx = view.x + x * view.zoom
  const sy = view.y + y * view.zoom
  const small = W < 760
  const [left, right, top, bottom] = [34, W - 34, small ? 150 : 130, H - (small ? 290 : 230)]
  if (sx > left && sx < right && sy > top && sy < bottom) return
  const px = Math.max(left, Math.min(sx, right))
  const py = Math.max(top, Math.min(sy, bottom))
  pointer = [px, py]
  c.save()
  c.translate(px, py)
  c.rotate(Math.atan2(sy - py, sx - px))
  const push = Math.sin(time * 5) * 3
  c.fillStyle = SIGN
  c.strokeStyle = '#112844'
  c.lineWidth = 4
  c.beginPath()
  c.moveTo(18 + push, 0)
  c.lineTo(-10 + push, -15)
  c.lineTo(-3 + push, 0)
  c.lineTo(-10 + push, 15)
  c.closePath()
  c.stroke()
  c.fill()
  c.restore()
}
function place(actor, role, scene, delta = 0) {
  const n = actor.id - 1
  const consumer = role === 'consumer'
  const { phase } = scene
  const own = consumer && scene.player === actor.id ? placePlayer(actor, scene, delta) : null
  const [from, to, t] = route(actor, role, scene)
  const travelling = !own && t > 0 && t < 1 && (from[0] !== to[0] || from[1] !== to[1])
  const x = own ? own.x : mix(from[0], to[0], t)
  const y = own ? own.y : mix(from[1], to[1], t)
  const fishing = role === 'fisher' && (phase === 'preview' || (phase === 'morning' && t === 1))
  const key = role + actor.id
  const free = (consumer && phase === 'morning') || scene.event === 'Hunger'
  // The walk to the auction starts wherever a stroll ended. After that everyone keeps their place.
  if (!free && phase !== 'gathering') strolls.delete(key)
  const s = own ? { x: 0, y: 0, dx: own.dx, dy: own.dy, moving: own.moving } : stroll(
    key,
    x,
    y,
    free,
    delta,
    // Keep room for the coin signs and food bars above their heads.
    30,
  )
  const dx = travelling ? to[0] - from[0] : s.dx
  const dy = travelling ? to[1] - from[1] : s.dy
  const direction = Math.abs(dx) > Math.abs(dy) ? 'left' : dy < 0 ? 'up' : 'down'
  const name = consumer ? buyers[n % buyers.length] : role === 'manager' ? 'manager' : 'fisherman'
  spots.set(key, [x + s.x, y + s.y])
  return {
    x: x + s.x,
    y: y + s.y,
    angry: false,
    draw() {
      const scale = consumer ? 0.69 : 0.82
      const shake = this.angry ? Math.round(Math.sin(time * 38 + n)) : 0
      if (role === 'manager' && to === PODIUM && t === 1) podium()
      if (consumer && scene.player === actor.id) ring(this.x, this.y)
      shadow(this.x, this.y, 13)
      if (fishing) sprite('fisherman_fish_left', this.x - 7, this.y, 0.82, 8, time * 6 + n)
      else if (travelling || s.moving)
        sprite(
          name + '_walk_' + direction,
          this.x,
          this.y,
          scale,
          6,
          time * 10 + n,
          dx > 0 && direction === 'left',
        )
      else sprite(name + '_idle_down', this.x + shake, this.y, scale, 4, time * 3 + n)
    },
  }
}
function podium() {
  const [x, y] = PODIUM
  box(x - 11, y - 1, 22, 6, '#513346')
  box(x - 10, y - 2, 20, 4, '#e09a55')
  box(x - 10, y + 2, 20, 2, '#a85f38')
}
// What the auction manager calls out at each moment of a sale.
function call(scene) {
  const { event, lot, price, people, fleet } = scene
  if (event === 'Offer') return fishNames[lot.type] + ' from ' + fleet[lot.fisher - 1].name + '!'
  if (event === 'Price') return price + ' coins!'
  if (event === 'Decisions') return 'Any bids?'
  if (event === 'Tie') return 'Tie! I pick…'
  if (event === 'Winner') return lot.winner === scene.player ? 'You win!' : people[lot.winner - 1].name + '!'
  if (event === 'Exchange') return 'Sold!'
  if (event === 'Discard') return 'No buyer!'
}
const fishNames = { H: 'Hake', S: 'Sole', T: 'Tuna' }
function speech(x, y, text) {
  c.font = '800 7px Nunito'
  c.textAlign = 'center'
  const w = Math.ceil(c.measureText(text).width) + 8
  box(x - w / 2 - 1, y - 9, w + 2, 11, '#142d42')
  box(x - w / 2, y - 10, w, 13, '#142d42')
  box(x - w / 2, y - 9, w, 11, '#fff8dc')
  box(x - 2, y + 2, 5, 2, '#142d42')
  box(x - 1, y + 2, 3, 1, '#fff8dc')
  box(x, y + 3, 1, 1, '#fff8dc')
  c.fillStyle = '#2b2438'
  c.fillText(text, Math.round(x), Math.round(y - 1))
}
function coins(x, y, text) {
  c.font = '900 7px Nunito'
  c.textAlign = 'left'
  const w = Math.ceil(c.measureText(text).width) + 11
  const left = Math.round(x - w / 2)
  box(left - 1, y - 9, w + 2, 11, '#142d42')
  box(left, y - 8, w, 9, '#90602a')
  sprite('coin_gold', left + 4, y + 1, 0.55)
  c.fillStyle = '#fff8dc'
  c.fillText(text, left + 9, Math.round(y - 1))
}
function angryFace(x, y) {
  const jump = Math.round(Math.abs(Math.sin(time * 9)) * 2)
  y -= jump
  box(x - 6, y - 5, 13, 11, '#142d42')
  box(x - 5, y - 6, 11, 13, '#142d42')
  box(x - 5, y - 4, 11, 9, '#e5483f')
  box(x - 4, y - 5, 9, 11, '#e5483f')
  // Slanted brows, eyes and a turned-down mouth.
  for (let i = 0; i < 3; i++) {
    box(x - 4 + i, y - 3 + i, 1, 1, '#3a1220')
    box(x + 4 - i, y - 3 + i, 1, 1, '#3a1220')
  }
  box(x - 3, y, 1, 1, '#fff8dc')
  box(x + 3, y, 1, 1, '#fff8dc')
  box(x - 1, y + 2, 3, 1, '#3a1220')
  box(x - 2, y + 3, 1, 1, '#3a1220')
  box(x + 2, y + 3, 1, 1, '#3a1220')
}
function star(x, y) {
  box(x - 6, y - 5, 13, 11, '#142d42')
  box(x - 5, y - 6, 11, 13, '#142d42')
  box(x - 5, y - 4, 11, 9, '#ffcd54')
  box(x - 4, y - 5, 9, 11, '#ffcd54')
  const rows = [
    '....x....',
    '....x....',
    '...xxx...',
    'xxxxxxxxx',
    '.xxxxxxx.',
    '..xxxxx..',
    '..xxxxx..',
    '.xxx.xxx.',
    '.x.....x.',
  ]
  rows.forEach((row, j) =>
    [...row].forEach((dot, i) => dot === 'x' && box(x - 4 + i, y - 4 + j, 1, 1, '#8a3b12')),
  )
}
function die(x, y, face) {
  box(x - 5, y - 5, 11, 11, '#142d42')
  box(x - 4, y - 4, 9, 9, '#fff8dc')
  const pips = [
    [[0, 0]],
    [
      [-2, -2],
      [2, 2],
    ],
    [
      [-2, -2],
      [0, 0],
      [2, 2],
    ],
    [
      [-2, -2],
      [2, 2],
      [-2, 2],
      [2, -2],
    ],
  ]
  for (const [a, b] of pips[face % 4]) box(x + a, y + b, 1, 1, '#c23938')
}
// The recorded winner of a tie, shown as a light that slows down over the tied bidders.
function drawn({ tied, lot, progress }) {
  const hops = tied.length * Math.ceil(12 / tied.length) + tied.indexOf(lot.winner)
  const done = Math.floor(hops * (1 - (1 - clamp(progress / 0.85)) ** 2) + 1e-6)
  return tied[done % tied.length]
}
function badge(x, y, text, bg, fg = '#fff8dc') {
  c.font = '900 7px Nunito'
  c.textAlign = 'center'
  const w = Math.ceil(c.measureText(text).width) + 6
  box(x - w / 2 - 1, y - 9, w + 2, 12, '#142d42')
  box(x - w / 2, y - 8, w, 10, bg)
  box(x - 1, y + 2, 3, 2, bg)
  c.fillStyle = fg
  c.fillText(text, Math.round(x), Math.round(y))
}
function foodBar(x, y, level) {
  box(x - 8, y, 16, 6, '#112844')
  for (let i = 0; i < 3; i++) {
    const empty = level <= 0 ? '#ab3541' : '#53677a'
    box(x - 7 + i * 5, y + 1, 4, 4, i >= level ? empty : level === 1 ? '#ffcd54' : '#73ed96')
  }
}
function decisionIcon(x, y, action) {
  const buy = action === 'BUY'
  box(x - 6, y - 5, 12, 10, '#142d42')
  box(x - 5, y - 6, 10, 12, '#142d42')
  box(x - 5, y - 4, 10, 8, buy ? '#059c6c' : '#526583')
  box(x - 4, y - 5, 8, 10, buy ? '#059c6c' : '#526583')
  if (buy) {
    for (let i = 0; i < 3; i++) box(x - 4 + i, y - 1 + i, 2, 2, '#eeffb2')
    for (let i = 0; i < 5; i++) box(x - 2 + i, y + 1 - i, 2, 2, '#eeffb2')
  } else if (action === 'WAIT') {
    box(x - 3, y - 3, 6, 1, '#fff3c9')
    box(x - 3, y + 3, 6, 1, '#fff3c9')
    for (let i = -2; i <= 2; i++) box(x - Math.abs(i), y + i, 2 * Math.abs(i) + 1, 1, '#fff3c9')
  } else box(x - 3, y - 1, 6, 2, '#ffc49a')
}
function transfer(lot, progress) {
  const [x, y] = seat(lot.winner)
  const p = ease(clamp(progress * 1.65))
  const arc = Math.sin(p * Math.PI) * 29
  if (p < 1) {
    drawFish(c, lot.type, x * p, mix(-27, y - 10, p) - arc, 1.05)
    sprite('coin_gold', x * (1 - p) + 8, mix(y - 10, -26, p) - arc, 0.85)
  }
  for (let i = 0; i < 6; i++) {
    const r = 10 + Math.sin(progress * Math.PI) * 4
    box(
      x + Math.cos((i * Math.PI) / 3) * r,
      y - 9 + Math.sin((i * Math.PI) / 3) * r,
      2,
      2,
      '#ffec70',
    )
  }
}
// Distinct silhouettes for the two species absent from the source pack.
export function drawFish(context, kind, x, y, scale) {
  const old = c
  c = context
  c.save()
  c.translate(Math.round(x), Math.round(y))
  c.scale(scale, scale)
  if (kind === 'T') sprite('tuna', 0, 8)
  else {
    const sole = kind === 'S'
    const tone = sole ? '#e09541' : '#9ae0d9'
    const light = sole ? '#ffd27b' : '#edfff4'
    const edge = sole ? '#71394a' : '#244461'
    for (let i = -6; i <= 5; i++) {
      const h = Math.round(Math.sqrt(1 - (i / 6) ** 2) * (sole ? 5 : 3))
      box(i, -h, 1, h * 2 + 1, edge)
      if (h > 0) box(i, 1 - h, 1, 2 * h - 1, tone)
      if (h > 1) box(i, h - 1, 1, 1, light)
    }
    box(5, -2, 2, 5, edge)
    box(7, -3, 1, 7, edge)
    box(5, -1, 2, 3, tone)
    box(-4, -1, 2, 2, edge)
    if (sole)
      for (const [a, b] of [
        [0, -2],
        [2, 1],
        [-1, 2],
      ])
        box(a, b, 1, 1, edge)
    else box(0, -4, 3, 2, edge)
  }
  c.restore()
  c = old
}
export function render(scene, seconds, delta) {
  // The clock stands still while playback is paused, and so does everyone on the island.
  const passed = Math.max(0, seconds - time) * (scene.speed || 1)
  time = seconds
  const W = innerWidth,
    H = innerHeight
  const ratio = Math.min(devicePixelRatio, 2)
  if (canvas.width !== Math.round(W * ratio) || canvas.height !== Math.round(H * ratio)) {
    canvas.width = Math.round(W * ratio)
    canvas.height = Math.round(H * ratio)
  }
  c.setTransform(ratio, 0, 0, ratio, 0, 0)
  c.imageSmoothingEnabled = false
  const { phase, progress, people, fleet, lot, bids, outcome, day, tied } = scene
  const preview = phase === 'preview'
  const small = W < 760
  const panel = preview && !small ? Math.min(W * 0.345, 414) : 0
  const close =
    phase === 'auction'
      ? 1
      : phase === 'gathering'
        ? ease(progress)
        : scene.event === 'Return home'
          ? 1 - ease(clamp(progress * 2))
          : 0
  let wide = Math.min((W - panel) / 676, (H - (preview ? 12 : 110)) / 440)
  if (preview && small) wide = Math.max(W / 650, H / 900)
  if (!preview && small) wide = Math.min(W / 548, (H - 160) / 440)
  const near = Math.min(W / (small ? 190 : 295), Math.max(0.7, (H - 190) / 180))
  if (!preview) wide = Math.max(0.5, Math.min(wide, (H - (small ? 270 : 185)) / 412))
  let zoom = mix(wide, near, close)
  let targetX = (W + panel) / 2,
    targetY = preview && small ? H * 0.23 : H * 0.5 + (preview ? 0 : -20) + close * 42
  const focus = scene.follow
  if (focus && !preview && phase !== 'night') {
    const actor = (focus.role === 'consumer' ? people : fleet)[focus.id - 1]
    const pos = place(actor, focus.role, scene)
    zoom = followZoom ?? Math.max(zoom, Math.min(near * 1.28, 6))
    targetX = W / 2 - pos.x * zoom
    targetY = H / 2 - (pos.y - 10) * zoom
  }
  if (scene.arrive && me && !focus) {
    zoom = Math.max(wide, near * (small ? 0.85 : 0.72))
    targetX = W / 2 - me.x * zoom
    targetY = H * (small ? 0.42 : 0.46) - me.y * zoom
  }
  if (freeView && !preview) {
    zoom = freeView.zoom
    targetX = freeView.x
    targetY = freeView.y
  }
  const f = view.zoom === 1 || delta > 1 ? 1 : 1 - Math.exp(-delta * 9)
  view.zoom = mix(view.zoom, zoom, f)
  view.x = mix(view.x, targetX, f)
  view.y = mix(view.y, targetY, f)
  c.translate(Math.round(view.x), Math.round(view.y))
  c.scale(view.zoom, view.zoom)
  waves()
  const objects = decor.slice()
  const labels = []
  hits = []
  if (preview || phase === 'night') me = null
  const list = preview ? Array.from({ length: 9 }, (_, i) => ({ id: i + 1 })) : people
  const fishers = preview ? [{ id: 1 }, { id: 2 }, { id: 3 }] : fleet
  for (const [role, actors] of [
    ['consumer', list],
    ['fisher', fishers],
    ['manager', [{ id: 1 }]],
  ]) {
    for (const a of actors) {
      const consumer = role === 'consumer'
      const dead = a.death && (phase === 'night' || a.death < day?.day)
      if (dead) {
        const x = 150 + ((a.id - 1) % 6) * 9,
          y = 58 + Math.floor((a.id - 1) / 6) * 7
        box(x - 3, y - 6, 6, 7, '#48546b')
        box(x - 2, y - 7, 4, 6, '#a4b6bb')
        box(x, y - 5, 1, 3, '#4e5867')
        box(x - 1, y - 4, 3, 1, '#4e5867')
        hits.push({
          x: view.x + x * view.zoom,
          y: view.y + (y - 4) * view.zoom,
          r: 4 * view.zoom,
          role,
          id: a.id,
        })
        continue
      }
      if (phase === 'night') continue
      const pos = place(a, role, scene, passed)
      objects.push(pos)
      const { x, y } = pos
      if (consumer && scene.player === a.id)
        labels.push(() => {
          c.font = '900 7px Nunito'
          c.textAlign = 'center'
          box(x - 9, y + 5, 18, 9, '#112844')
          box(x - 8, y + 6, 16, 7, '#ffcf61')
          c.fillStyle = '#112844'
          c.fillText('You', Math.round(x), Math.round(y + 12))
        })
      const bid = consumer && bids?.find((b) => b.id === a.id)
      if (!preview && role !== 'manager')
        hits.push({
          x: view.x + x * view.zoom,
          y: view.y + (y - 10) * view.zoom,
          r: Math.max(9, 8 * view.zoom),
          role,
          id: a.id,
          bid,
        })
      if (bid) {
        const decided = scene.event === 'Winner' || outcome
        const won = decided && lot.winner === a.id
        if (scene.event === 'Tie' && tied.includes(a.id)) {
          const lit = drawn(scene) === a.id
          labels.push(() => {
            if (lit) {
              box(x - 10, y + 1, 20, 2, '#fff17a')
              box(x - 8, y + 3, 16, 1, '#ffcd54')
            }
            die(x + 11, y - 17 - (lit ? 3 : 0), lit ? Math.floor(time * 12) : a.id)
          })
        } else if (won)
          labels.push(() => {
            star(x + 11, y - 17)
            if (!outcome) {
              const r = 11 + 2 * Math.sin(progress * Math.PI)
              for (let i = 0; i < 10; i++) {
                const angle = (i * Math.PI) / 5
                box(x + r * Math.cos(angle), y - 9 + r * Math.sin(angle), 2, 2, '#fff17a')
              }
            }
          })
        else if (decided && lot.winner && bid.action === 'BUY') {
          pos.angry = true
          labels.push(() => angryFace(x + 11, y - 17))
        } else if (scene.event === 'Decisions')
          labels.push(() => {
            const bounce = 3 * Math.sin(Math.min(1, progress * 3) * Math.PI)
            decisionIcon(x + 10, y - 17 - bounce, bid.action)
          })
      } else if (role === 'manager') {
        const words = !preview && call(scene)
        if (words) labels.push(() => speech(x, y - 27, words))
      } else if (scene.event === 'Discard' && lot.fisher === a.id) {
        pos.angry = true
        labels.push(() => angryFace(x + 14, y - 14))
      } else if (scene.event === 'Catch' && !consumer) {
        labels.push(() => badge(x, y - 22, day.catches[a.id - 1] + ' fish', '#137498'))
      } else if (scene.event === 'Fishing' && consumer && progress > 0.35) {
        labels.push(() => coins(x, y - 21, '+' + scene.income))
      } else if (scene.event === 'Hunger' && consumer) {
        labels.push(() =>
          a.food !== undefined
            ? foodBar(x, y - 27, a.food)
            : badge(x, y - 23, a.hunger ? '!' + a.hunger : 'OK', a.hunger ? '#b5443d' : '#16785c'),
        )
      } else if (scene.event === 'Dinner' && consumer) {
        const ate = day.meals.find((m) => m.consumer === a.id)
        labels.push(() => {
          if (a.food !== undefined) foodBar(x, y - 40, a.food)
          if (ate) drawFish(c, ate.type, x, y - 25 + Math.sin(progress * 36) * 2, 0.8)
          else if (day.morning[a.id - 1].credit) badge(x, y - 23, '+1', '#16785c')
          else badge(x, y - 23, '!', '#b5443d')
        })
      }
    }
  }
  marked = destination(scene)
  pointer = null
  if (marked) marker(marked)
  objects.sort((a, b) => a.y - b.y)
  for (const item of objects) {
    if (item.top) {
      item.alpha = mix(item.alpha ?? 1, hides(item) ? 0.5 : 1, Math.min(1, delta * 10))
      c.globalAlpha = item.alpha
    }
    item.draw()
    c.globalAlpha = 1
  }
  // Small shore birds, independent of simulation events.
  for (let i = 0; i < 5; i++) {
    const x = ((time * 10 + i * 165) % 820) - 410,
      y = -150 + Math.sin(time * 0.7 + i) * 13 + (i % 2) * 37
    sprite('seagull', x, y, 0.85)
  }
  if (phase === 'evening')
    box(
      -900,
      -700,
      1800,
      1400,
      'rgba(235,95,24,' + 0.34 * (scene.event === 'Return home' ? progress : 1) + ')',
    )
  if (phase === 'night') {
    box(-900, -700, 1800, 1400, 'rgba(18,21,64,' + (0.36 + 0.36 * ease(progress)) + ')')
    for (const [x, y] of [...homes, [0, -96], [-64, 151], [18, 159], [100, 151]]) {
      const glow = c.createRadialGradient(x, y - 12, 1, x, y - 12, 24)
      glow.addColorStop(0, '#ffd56ba8')
      glow.addColorStop(1, '#ffb83d00')
      box(x - 24, y - 36, 48, 48, glow)
      box(x - 4, y - 14, 6, 5, '#ffe999')
    }
  }
  labels.forEach((draw) => draw())
  if (lot && !outcome) {
    const lift = scene.event === 'Offer' ? 10 * (1 - ease(clamp(progress * 2))) : 0
    drawFish(c, lot.type, 0, -22 - lift, 1.05)
  }
  if (scene.event === 'Discard' && progress < 0.8) {
    c.globalAlpha = 1 - progress / 0.8
    drawFish(c, lot.type, progress * 24, -22 + progress * 22, 1)
    c.globalAlpha = 1
  }
  if (outcome && lot.winner) transfer(lot, progress)
  if (marked) {
    arrowDown(...marked)
    c.setTransform(ratio, 0, 0, ratio, 0, 0)
    compass(marked, W, H)
    if (Math.hypot(me.x - marked[0], me.y - marked[1]) < 9) scene.arrive?.()
  }
}
