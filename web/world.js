// The same world coordinates drive the overview, auction zoom and hit testing.
const canvas = document.querySelector('#island')
const ctx = canvas.getContext('2d')
const atlas = new Image()
atlas.src = 'harbor.png'
const [rects] = await Promise.all([fetch('harbor.json').then((r) => r.json()), atlas.decode()])
const ground = document.createElement('canvas')
ground.width = 640
ground.height = 440
let c = ground.getContext('2d')
c.translate(320, 220)
c.imageSmoothingEnabled = false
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
  const angle = Math.atan2(y / 132, x / 238)
  return (
    Math.hypot(x / 238, y / 132) +
    0.029 * Math.sin(7 * angle) +
    0.021 * Math.cos(11 * angle) +
    0.015 * Math.sin(15 * angle)
  )
}
function shore() {
  // Paint from offshore shallows up to two stepped beach terraces.
  for (let y = -175; y < 176; y += 3)
    for (let x = -294; x < 294; x += 3) {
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
  for (let y = -140; y < 130; y += 16)
    for (let x = -240; x < 240; x += 16) {
      if (coast(x + 8, y + 13) < 0.79) tile(rand() < 0.75 ? 0 : 1, x, y)
    }
  for (let i = 0; i < 3200; i++) {
    const x = Math.floor(rand() * 536) - 268,
      y = Math.floor(rand() * 310) - 155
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
  [-142, -29],
  [139, -29],
  [-170, 35],
  [174, 35],
  [-78, -82],
  [74, -82],
]
const decor = []
function prop(key, x, y, scale = 1) {
  decor.push({ x, y, draw: () => sprite(key, x, y, scale) })
}
function build() {
  shore()
  path(-176, 32, 352, 14)
  path(-148, -32, 296, 12)
  for (const side of [-1, 1]) {
    path(side * 136 - 6, -30, 12, 70)
    path(side * 76 - 6, -83, 12, 190)
    path(side * 168 - 6, 32, 12, 39)
    path(side * 76 - 6, 65, 90, 10)
  }
  path(-13, 36, 26, 86)
  path(-8, -90, 16, 62)
  path(-87, -35, 174, 103)
  path(-96, -24, 192, 82)
  for (let k = 0; k < 6; k++) {
    const [x, y] = homes[k]
    prop(
      [
        'house_large_red',
        'house_large_blue',
        'house_small_blue',
        'house_small_red',
        'house_small_green',
        'house_small_red',
      ][k],
      x,
      y,
      0.9,
    )
    prop('flower_pot_red', x + 19, y + 1, 0.9)
    prop('barrel', x - 22, y + 1, 0.8)
  }
  prop('inn', 0, -84, 0.88)
  for (const side of [-1, 1]) {
    for (let i = 0; i < 4; i++) prop('fence_h', side * (98 + i * 14), 65, 0.9)
    for (let i = 0; i < 3; i++) prop('fence_h', side * (105 + i * 14), -10, 0.9)
    prop('bench', side * 113, 14)
    prop('lantern_post', side * 93, 36, 1.5)
    prop('lantern_post', side * 96, -26, 1.5)
    prop('rock_large', side * 210, 48)
    prop('bush_flowers_pink', side * 179, 46)
    prop('tree_round_blossom', side * 194, 6)
    prop('tree_oak_large', side * 193, -14)
    prop('tree_apple', side * 154, 73, 0.8)
    prop('tree_pine', side * 200, 36, 0.9)
    prop('tree_apple', side * 115, 0, 0.85)
    prop('tree_oak_large', side * 45, -83, 0.85)
    prop('tree_pine', side * 116, -66)
    prop('tree_pine', side * 130, -62, 0.8)
    prop('tree_pine', side * 145, -61, 0.7)
    for (const x of [30, 49, 66]) prop('bush_berries', side * x, 83, 0.92)
    for (const x of [23, 41, 59]) prop('bush_flowers_pink', side * x, -62)
    for (const x of [98, 113, 128]) prop('bush_flowers_pink', side * x, 59)
    for (const x of [101, 132, 162]) prop('flowers_mixed', side * x, 26)
    for (const x of [15, 30]) prop('tree_pine', side * x, -106, 0.84)
    for (const x of [45, 61]) prop('tree_oak_large', side * x, -98, 0.72)
    prop('rock_large', side * 176, 76, 0.8)
    prop('rock_large', side * 227, 8, 0.7)
  }
  // Tiny Town orchard and railings fill the green edges of the village.
  for (const x of [-66, -50, 36, 52]) tile(5, x, 84)
  for (let i = 0; i < 62; i++) {
    const a = rand() * Math.PI * 2
    const x = Math.round(Math.cos(a) * 195),
      y = Math.round(Math.sin(a) * 106)
    if (Math.abs(x) > 98 && Math.abs(y) > 43 && y < 59) prop('bush_berries', x, y, 0.85)
  }
  for (const x of [-76, 0, 76]) {
    const y = x ? 103 : 114
    pier(x, y, 48)
    prop('crate', x - 17, y + 2, 0.88)
    prop('barrel', x - 30, y + 1)
    prop('lantern_post', x + 16, y + 3, 1.6)
  }
  decor.push({ x: -113, y: 91, draw: () => sprite('windmill_anim', -113, 91, 0.65, 8, time * 5) })
  decor.push({ x: 0, y: -18, draw: stall })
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
    x: limit(x + dx + ((base.x - x) * zoom) / base.zoom, innerWidth, 255),
    y: limit(y + dy + ((base.y - y) * zoom) / base.zoom, innerHeight, 165),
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
  c.drawImage(ground, -320, -220)
  for (let i = 0; i < 110; i++) {
    const a = i * 2.4,
      r = 1.09 + 0.025 * Math.sin(time + i)
    const x = Math.cos(a) * 238 * r,
      y = Math.sin(a) * 132 * r
    if (coast(x, y) > 1.04 && Math.sin(time * 1.3 + i) > 0.1) box(x, y, 4 + (i % 4), 1, '#d7ffec')
  }
  for (const side of [-1, 1]) {
    for (let i = 0; i < 3; i++)
      sprite('buoy_red', side * (146 + i * 17), 113 + Math.sin(time + i) * 2 + i * 4, 0.95)
    sprite('fishing_boat', side * 110, 153 + Math.sin(time + side) * 2, 2)
  }
  sprite('fishing_boat', 31, 160 + Math.sin(time) * 2, 1.8)
}
function seat(id) {
  const n = id - 1
  return [((n % 6) - 2.5) * 26, 22 + Math.floor(n / 6) * 24]
}
function position(actor, role, scene) {
  const n = actor.id - 1
  const consumer = role === 'consumer'
  const home = homes[(n + (consumer ? 0 : 2)) % 6]
  const offset = consumer ? (Math.floor(n / 6) - 1) * 17 : 10
  const start = [home[0] + offset, home[1] + (consumer ? 12 : 27)]
  const dock = [
    [-76, 138],
    [0, 149],
    [76, 138],
    [-76, 117],
    [76, 117],
  ][n]
  const market = consumer
    ? seat(actor.id)
    : [
        [-79, -8],
        [79, -8],
        [-79, 15],
        [79, 15],
        [-79, 40],
      ][n]
  const { phase, progress, lot } = scene
  const p = ease(clamp((progress - 0.025 * (n % 6)) / 0.82))
  let from = start,
    to = start,
    t = 0
  if (phase === 'morning') {
    to = consumer ? [start[0] * 0.78, start[1] + 6] : dock
    t = scene.event === 'Catch' ? 1 : consumer ? p : ease(clamp(progress * 1.65))
  } else if (phase === 'gathering') {
    from = consumer ? [start[0] * 0.78, start[1] + 6] : dock
    to = market
    t = p
  } else if (phase === 'auction') {
    from = market
    to = !consumer && lot?.fisher === actor.id ? [0, -28] : market
    if (!consumer && scene.lastSeller === actor.id) from = [0, -28]
    t = scene.event === 'Offer' && from !== to ? ease(clamp(progress * 1.6)) : 1
  } else if (phase === 'evening') {
    from = !consumer && scene.lastSeller === actor.id ? [0, -28] : market
    t = scene.event === 'Return home' ? ease(clamp(progress * 1.3)) : 1
  } else if (phase === 'preview') {
    to = consumer ? market : dock
    t = 1
  }
  const moving = t > 0 && t < 1 && (from[0] !== to[0] || from[1] !== to[1])
  const dx = to[0] - from[0],
    dy = to[1] - from[1]
  const direction = Math.abs(dx) > Math.abs(dy) ? 'left' : dy < 0 ? 'up' : 'down'
  const fishing = !consumer && (phase === 'preview' || (phase === 'morning' && t === 1))
  const key = consumer ? buyers[n % buyers.length] : 'fisherman'
  return {
    x: mix(from[0], to[0], t),
    y: mix(from[1], to[1], t),
    draw() {
      const scale = consumer ? 0.69 : 0.82
      shadow(this.x, this.y, 13)
      if (fishing) sprite('fisherman_fish_left', this.x - 7, this.y, 0.82, 8, time * 6 + n)
      else if (moving)
        sprite(
          key + '_walk_' + direction,
          this.x,
          this.y,
          scale,
          6,
          time * 10 + n,
          dx > 0 && direction === 'left',
        )
      else sprite(key + '_idle_down', this.x, this.y, scale, 4, time * 3 + n)
    },
  }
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
  const { phase, progress, people, fleet, lot, bids, outcome, day } = scene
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
  let wide = Math.min((W - panel) / 540, (H - (preview ? 12 : 110)) / 353)
  if (preview && small) wide = Math.max(W / 520, H / 720)
  if (!preview && small) wide = Math.min(W / 437, (H - 160) / 350)
  const near = Math.min(W / (small ? 190 : 295), Math.max(0.7, (H - 190) / 180))
  if (!preview) wide = Math.max(0.6, Math.min(wide, (H - (small ? 270 : 185)) / 330))
  let zoom = mix(wide, near, close)
  let targetX = (W + panel) / 2,
    targetY = preview && small ? H * 0.23 : H * 0.5 + (preview ? 0 : -20) + close * 42
  const focus = scene.follow
  if (focus && !preview && phase !== 'night') {
    const actor = (focus.role === 'consumer' ? people : fleet)[focus.id - 1]
    const pos = position(actor, focus.role, scene)
    zoom = followZoom ?? Math.max(zoom, Math.min(near * 1.28, 6))
    targetX = W / 2 - pos.x * zoom
    targetY = H / 2 - (pos.y - 10) * zoom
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
  const list = preview ? Array.from({ length: 9 }, (_, i) => ({ id: i + 1 })) : people
  const fishers = preview ? [{ id: 1 }, { id: 2 }, { id: 3 }] : fleet
  for (const [role, actors] of [
    ['consumer', list],
    ['fisher', fishers],
  ]) {
    for (const a of actors) {
      const consumer = role === 'consumer'
      const dead = a.death && (phase === 'night' || a.death < day?.day)
      if (dead) {
        const x = 91 + ((a.id - 1) % 6) * 9,
          y = 79 + Math.floor((a.id - 1) / 6) * 7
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
      const pos = position(a, role, scene)
      objects.push(pos)
      const { x, y } = pos
      const bid = consumer && bids?.find((b) => b.id === a.id)
      if (!preview)
        hits.push({
          x: view.x + x * view.zoom,
          y: view.y + (y - 10) * view.zoom,
          r: Math.max(9, 8 * view.zoom),
          role,
          id: a.id,
          bid,
        })
      if (bid) {
        const won = (scene.event === 'Winner' || outcome) && lot.winner === a.id
        if (won)
          labels.push(() => {
            badge(x, y - 22, 'WON', '#ffcd54', '#422645')
            if (!outcome) {
              const r = 11 + 2 * Math.sin(progress * Math.PI)
              for (let i = 0; i < 10; i++) {
                const angle = (i * Math.PI) / 5
                box(x + r * Math.cos(angle), y - 9 + r * Math.sin(angle), 2, 2, '#fff17a')
              }
            }
          })
        else if (!outcome)
          labels.push(() => {
            const bounce =
              scene.event === 'Decisions' ? 3 * Math.sin(Math.min(1, progress * 3) * Math.PI) : 0
            decisionIcon(x + 10, y - 17 - bounce, bid.action)
          })
      } else if (scene.event === 'Catch' && !consumer) {
        labels.push(() => badge(x, y - 22, day.catches[a.id - 1] + ' fish', '#137498'))
      } else if (scene.event === 'Fishing' && consumer && progress > 0.35) {
        labels.push(() => badge(x, y - 22, '+' + scene.income, '#90602a'))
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
  objects.sort((a, b) => a.y - b.y)
  for (const item of objects) item.draw()
  // Small shore birds, independent of simulation events.
  for (let i = 0; i < 5; i++) {
    const x = ((time * 10 + i * 135) % 660) - 330,
      y = -122 + Math.sin(time * 0.7 + i) * 13 + (i % 2) * 37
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
    for (const [x, y] of [...homes, [0, -84], [-60, 116], [16, 127], [92, 116]]) {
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
}
