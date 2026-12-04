// PokéRace: the map of Sinnoh on the race pages. Either the official map the organiser sent
// (an image of their own, with how the game's tiles fall on it: pixel = a * tile + b), or, until
// then, one drawn from the outdoors' grid a game sent (each cell a 32 by 32 tile chunk and its map
// header). On it: the players at their tile (indoors: at their last tile outdoors, hollow) and the
// event tiles (the organiser's page only).
const TILES = 32;
const PLAYER_COLOURS = ["#e8590c", "#1971c2", "#2f9e44", "#ae3ec9"]; // as the games draw them
let maps = null;
const images = {};

// The players' icons on the map: a trainer's head, drawn here (no art of the games'), chosen per
// player on the organiser's page. hat: cap, beanie, beret, band or none; long: long hair.
const PLAYER_ICONS = [
  { name: "Casquette rouge", hat: "cap", hatColour: "#e03131", hair: "#2b2b38" },
  { name: "Bonnet blanc", hat: "beanie", hatColour: "#f8f9fa", band: "#f06595", hair: "#1c2b5a", long: true },
  { name: "Casquette bleue", hat: "cap", hatColour: "#1971c2", hair: "#7a4b2a" },
  { name: "Béret vert", hat: "beret", hatColour: "#2f9e44", hair: "#f2c14e", long: true },
  { name: "Bandeau orange", hat: "band", hatColour: "#f76707", hair: "#1a1a1a" },
  { name: "Chapeau violet", hat: "beanie", hatColour: "#9c36b5", band: "#e599f7", hair: "#c92a2a", long: true },
  { name: "Cheveux blonds", hat: "none", hair: "#f5c542" },
  { name: "Bonnet jaune", hat: "beanie", hatColour: "#fcc419", band: "#e8590c", hair: "#5c3a21" },
];

function drawIcon(ctx, x, y, s, icon, ring) {
  const ic = PLAYER_ICONS[icon] || PLAYER_ICONS[0];
  const disc = (cx, cy, r, colour) => { ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.fillStyle = colour; ctx.fill(); };
  disc(x, y, s * 0.62, "#fff");
  disc(x, y, s * 0.55, ring);
  if (ic.long) { ctx.beginPath(); ctx.ellipse(x, y + s * 0.12, s * 0.42, s * 0.36, 0, 0, Math.PI * 2); ctx.fillStyle = ic.hair; ctx.fill(); }
  disc(x, y + s * 0.06, s * 0.34, "#f8d7b5");                       // the face
  ctx.fillStyle = ic.hair;                                         // the fringe
  ctx.beginPath(); ctx.ellipse(x, y - s * 0.12, s * 0.34, s * 0.16, 0, Math.PI, Math.PI * 2); ctx.fill();
  ctx.fillStyle = ic.hatColour || ic.hair;
  if (ic.hat === "cap" || ic.hat === "beanie") {
    ctx.beginPath(); ctx.arc(x, y - s * 0.08, s * 0.37, Math.PI, Math.PI * 2); ctx.fill();
    if (ic.hat === "cap") ctx.fillRect(x - s * 0.05, y - s * 0.12, s * 0.48, s * 0.09);  // the peak
    else { ctx.fillStyle = ic.band; ctx.fillRect(x - s * 0.38, y - s * 0.14, s * 0.76, s * 0.09); }
  } else if (ic.hat === "beret") {
    ctx.beginPath(); ctx.ellipse(x - s * 0.06, y - s * 0.24, s * 0.4, s * 0.15, -0.25, 0, Math.PI * 2); ctx.fill();
  } else if (ic.hat === "band") {
    ctx.fillRect(x - s * 0.36, y - s * 0.16, s * 0.72, s * 0.1);
  } else {
    for (let i = -2; i <= 2; i++) {                                // spiky hair
      ctx.beginPath(); ctx.moveTo(x + i * s * 0.14 - s * 0.08, y - s * 0.16); ctx.lineTo(x + i * s * 0.14, y - s * 0.42); ctx.lineTo(x + i * s * 0.14 + s * 0.08, y - s * 0.16); ctx.fill();
    }
  }
  ctx.fillStyle = "#1a1a1a";                                       // the eyes
  for (const dx of [-0.12, 0.12]) { ctx.beginPath(); ctx.ellipse(x + dx * s, y + s * 0.1, s * 0.04, s * 0.07, 0, 0, Math.PI * 2); ctx.fill(); }
}

// Each pair's maps' table (games.py: Family.maps), fetched once; `maps` is the one being drawn
// (useMaps), the empty one for a pair without a table yet: the map then has no names.
const mapTables = {}, NO_MAPS = { names: [], kinds: [], parent: [] };
async function loadMaps(file) {
  if (file && !mapTables[file]) {
    try { mapTables[file] = await (await fetch("/" + file)).json(); } catch (e) { mapTables[file] = NO_MAPS; }
  }
  return useMaps(file);
}
function useMaps(file) { maps = (file && mapTables[file]) || NO_MAPS; return maps; }

// The organiser's image for a game, once it has loaded (null until then, or without one).
function officialImage(entry) {
  if (!entry || !entry.image) return null;
  const key = entry.image + "?v=" + (entry.v || 0);
  let img = images[key];
  if (!img) { img = images[key] = new Image(); img.src = "/maps/" + key; }
  return img.complete && img.naturalWidth ? img : null;
}

// The French names of Sinnoh's towns (the decompilation's names are the English ones); another
// pair's table brings its own ("french"), as its towns kept from its data ("town_like") and its
// places worth a name ("spots").
const FRENCH = {
  "Twinleaf Town": "Bonaugure", "Sandgem Town": "Littorella", "Jubilife City": "Féli-Cité", "Canalave City": "Joliberges",
  "Oreburgh City": "Charbourg", "Floaroma Town": "Floraville", "Eterna City": "Vestigion", "Hearthome City": "Unionpolis",
  "Solaceon Town": "Bonville", "Veilstone City": "Voilaroc", "Pastoria City": "Verchamps", "Celestic Town": "Célestia",
  "Snowpoint City": "Frimapic", "Sunyshore City": "Rivamar", "Fight Area": "Aire de Combat", "Survival Area": "Aire de Survie",
  "Resort Area": "Aire de Détente", "Pokémon League": "Ligue Pokémon", "Battle Frontier": "Zone de Combat",
  "Lake Verity": "Lac Vérité", "Lake Valor": "Lac Courage", "Lake Acuity": "Lac Savoir", "Mt Coronet": "Mont Couronné",
  "Iron Island": "Île de Fer", "Pal Park": "Parc des Amis", "Victory Road": "Route Victoire", "Eterna Forest": "Forêt Vestigion",
  "Great Marsh": "Grand Marais", "Spear Pillar": "Colonnes Lances", "Distortion World": "Monde Distorsion",
  "Old Chateau": "Vieux Château", "Oreburgh Mine": "Mine de Charbourg", "Snowpoint Temple": "Temple de Frimapic",
  "Solaceon Ruins": "Ruines Bonville", "Stark Mountain": "Mont Abrupt", "Turnback Cave": "Grotte Retour",
  "Wayward Cave": "Grotte Égarée", "Fuego Ironworks": "Forge Fuego",
  "Valley Windworks": "Les Éoliennes", "Fullmoon Island": "Île Pleine Lune", "Newmoon Island": "Île Nouvellune",
  "Flower Paradise": "Paradis Fleuri", "Spring Path": "Chemin Source", "Seabreak Path": "Passage Marin",
  "Verity Lakefront": "Lac Vérité", "Valor Lakefront": "Lac Courage", "Acuity Lakefront": "Lac Savoir",
};
const SIDES = { North: "nord", South: "sud", East: "est", West: "ouest", Middle: "du milieu", Northeast: "nord-est",
  Northwest: "nord-ouest", Southeast: "sud-est", Southwest: "sud-ouest" };
// The buildings' names in French (the rarer ones stay as the decompilation names them).
const BUILDINGS = [
  [/Pokémon Center/, "Centre Pokémon"], [/^Mart$/, "Boutique"], [/^Gym$/, "Arène"],
  [/^Player House/, "Maison du joueur"], [/^Rival House/, "Maison du rival"], [/^Counterpart House/, "Maison de l'assistant"],
  [/^(North|South|East|West|Middle|Northeast|Northwest|Southeast|Southwest) House/, (_, side) => "Maison " + SIDES[side]],
  [/^House/, "Maison"], [/^Inside$/, "Intérieur"], [/^Lab$/, "Labo"], [/^(.+ )?Gate$/, "Portail"],
];
// A map's name in French: the town's own, or a building's with its town's in front.
function french(name) {
  for (const [en, fr] of Object.entries({ ...FRENCH, ...((maps && maps.french) || {}) })) if (name === en || name.startsWith(en + " ")) return fr + name.slice(en.length);
  return name;
}
function frenchBuilding(name) {
  for (const [en, fr] of BUILDINGS) if (en.test(name)) return name.replace(en, fr);
  return name;
}

function calibrated(entry) { return entry && ["ax", "bx", "az", "bz"].every(k => typeof entry[k] === "number"); }

// A game's map drawn as a diagram (Black 2's): each zone a line on the picture (`zones`, from the
// server: its start and end), as the game puts its own player at the zone's place. A tile goes on
// its zone's line, as far along as it is across the zone's blocks the long way (the line's start at
// the left or top, as on the grid); a zone without a line, by the straight calibration.
function zoneLines(m, zones) {
  const boxes = {}, lines = {};
  m.cells.forEach((h, i) => {
    if (!zones[h]) return;
    const x = i % m.w, z = Math.floor(i / m.w), b = boxes[h] || [x, z, x, z];
    boxes[h] = [Math.min(b[0], x), Math.min(b[1], z), Math.max(b[2], x), Math.max(b[3], z)];
  });
  for (const [h, [x0, z0, x1, z1]] of Object.entries(boxes)) {
    const across = x1 - x0 >= z1 - z0, [sx, sy, ex, ey] = zones[h], flip = across ? sx > ex : sy > ey;
    lines[h] = { across, from: (across ? x0 : z0) * TILES, span: ((across ? x1 - x0 : z1 - z0) + 1) * TILES,
                 a: flip ? [ex, ey] : [sx, sy], b: flip ? [sx, sy] : [ex, ey] };
  }
  return lines;
}

// Where a tile falls on the picture, and back: the tile nearest a point of it (on the nearest line,
// within a block's width; elsewhere by the straight calibration).
function pictureProjection(official, m) {
  const lines = official.zones && m ? zoneLines(m, official.zones) : {};
  const lineAt = (tx, tz) => m && tx >= 0 && tz >= 0 && tx < m.w * TILES ? lines[m.cells[Math.floor(tz / TILES) * m.w + Math.floor(tx / TILES)]] : null;
  const at = (l, t) => [l.a[0] + t * (l.b[0] - l.a[0]), l.a[1] + t * (l.b[1] - l.a[1])];
  const onPicture = (tx, tz) => {
    const l = lineAt(tx, tz);
    if (!l) return [official.ax * tx + official.bx, official.az * tz + official.bz];
    return at(l, Math.min(1, Math.max(0, ((l.across ? tx : tz) - l.from) / l.span)));
  };
  const toTile = (ix, iy) => {
    let best = null, near = (official.ax * TILES) ** 2;
    for (const [h, l] of Object.entries(lines)) {
      const dx = l.b[0] - l.a[0], dy = l.b[1] - l.a[1], len = dx * dx + dy * dy;
      const t = len ? Math.min(1, Math.max(0, ((ix - l.a[0]) * dx + (iy - l.a[1]) * dy) / len)) : 0.5;
      const [px, py] = at(l, t), d = (px - ix) ** 2 + (py - iy) ** 2;
      if (d <= near) { near = d; best = { h: Number(h), l, t }; }
    }
    const straight = { x: Math.floor((ix - official.bx) / official.ax), z: Math.floor((iy - official.bz) / official.az) };
    if (!best) return straight;
    const { h, l, t } = best, along = Math.floor(l.from + t * (l.span - 1));
    // (The other way: the middle of the zone's block there.)
    const i = m.cells.findIndex((c, j) => c === h && Math.floor(l.across ? j % m.w : j / m.w) === Math.floor(along / TILES));
    if (i < 0) return straight;
    const other = (l.across ? Math.floor(i / m.w) : i % m.w) * TILES + TILES / 2;
    return l.across ? { x: along, z: other } : { x: other, z: along };
  };
  // The places off the grid (Volucité, the bridges, the caves... their own grids): each one's middle.
  const offGrid = h => Boolean(official.zones && official.zones[h] && !lines[h]);
  const middle = h => { const [sx, sy, ex, ey] = official.zones[h]; return [(sx + ex) / 2, (sy + ey) / 2]; };
  const placesOff = () => Object.keys(official.zones || {}).filter(offGrid).map(h => ({ zone: Number(h), at: middle(h) }));
  // A player's zone off the grid, or a building in one (its parent's place): where, and whether outside.
  const away = zone => {
    const parent = maps && maps.parent ? maps.parent[zone] : null;
    const h = offGrid(zone) ? zone : offGrid(parent) ? parent : null;
    return h === null ? null : { at: middle(h), own: h === zone };
  };
  return { onPicture, toTile, placesOff, away };
}

// The places off a diagram map's grid, named: a city's or a town's (or a TOWN_LIKE one's) as a town,
// the others as spots. Black City is Black's and Black 2's place, White Forest White's and White 2's
// (one place on the map).
const VERSION_ONLY = { "Black City": ["IRB", "IRE"], "White Forest": ["IRA", "IRD"] };
function namedOffGrid(places, game) {
  const names = (maps && maps.names) || [];
  const theirs = en => !VERSION_ONLY[en] || VERSION_ONLY[en].some(v => (game || "").startsWith(v));
  return places.map(p => ({ ...p, en: names[p.zone] || "" }))
    .filter(p => p.en && theirs(p.en))
    .map(p => ({ at: p.at, name: french(p.en), kind: / (City|Town)$/.test(p.en) || TOWN_LIKE.has(p.en) ? "town" : "spot" }));
}

function cellColour(kind, dark) {
  if (kind === "route") return dark ? "#2b4a35" : "#cfe8c6";
  if (kind === "town") return dark ? "#5a3b22" : "#f6d3a8";
  return dark ? "#2f3542" : "#dde3ea";
}

// Places the game's data does not call towns that are towns on its Town Map.
const TOWN_LIKE = new Set(["Pokémon League", "Fight Area", "Survival Area", "Resort Area"]);
// The outdoors' other places worth a name on the map (lakes, forest, islands...): "spot"s.
const SPOTS = new Set(["Valley Windworks Outside", "Eterna Forest Outside", "Fuego Ironworks Outside", "Fullmoon Island",
  "Stark Mountain Outside", "Flower Paradise", "Iron Island", "Newmoon Island", "Verity Lakefront", "Valor Lakefront",
  "Acuity Lakefront", "Spring Path", "Seabreak Path"]);

// The towns, routes and spots on the grid, with the middle of their chunks in tiles. (A route's
// halves, "Route 204 South", are routes and named as the route; "Outside" goes.)
function placesOnGrid(m) {
  const kinds = (maps && maps.kinds) || [], centres = {};
  const listed = (set, key, h) => set.has(maps.names[h]) || (maps[key] || []).includes(maps.names[h]);
  const kind = h => listed(TOWN_LIKE, "town_like", h) ? "town" : listed(SPOTS, "spots", h) ? "spot"
    : /^Route \d+/.test(maps.names[h] || "") ? "route" : kinds[h];
  for (let i = 0; i < m.cells.length; i++) {
    const h = m.cells[i];
    if (h !== 0xFFFF && ["route", "town", "spot"].includes(kind(h))) (centres[h] = centres[h] || []).push([i % m.w, Math.floor(i / m.w)]);
  }
  return Object.entries(centres).map(([h, cells]) => ({
    header: Number(h), kind: kind(h), name: french((maps.names[h] || "").replace(/ (Outside|North|South|East|West)$/, "")),
    x: cells.reduce((s, c) => s + (c[0] + 0.5) * TILES, 0) / cells.length,
    z: cells.reduce((s, c) => s + (c[1] + 0.5) * TILES, 0) / cells.length,
  }));
}

// The towns on the map's picture: a dot and the French name, outlined to read on any colour. Each
// name goes above its dot, or below, right or left: the first place clear of the others' (on a
// phone the towns are close), inside the picture. Then the routes' and the spots' names, smaller
// and without a dot, where they fit: one that would cover another is left out.
function drawTowns(ctx, m, project, unit, offGrid = []) {
  const size = Math.max(9, Math.round(unit * 14)), r = Math.max(2.5, unit * 4);
  const W = ctx.canvas.width, H = ctx.canvas.height, taken = []; // [middle x, middle y, width, height]
  // (Zoomed in, only the places in view: the others' names would be pushed to the edges.)
  const inView = ([x, z]) => x >= 0 && x <= W && z >= 0 && z <= H;
  // (With the places off the grid, `offGrid`: their names and where they are on the canvas.)
  const places = [...placesOnGrid(m).filter(p => p.name).map(p => ({ ...p, at: project(p.x, p.z) })), ...offGrid];
  const towns = places.filter(p => p.kind === "town").filter(t => inView(t.at));
  for (const { at: [x, z] } of towns) {
    ctx.beginPath(); ctx.arc(x, z, r, 0, Math.PI * 2);
    ctx.fillStyle = "#fff"; ctx.fill();
    ctx.lineWidth = 2; ctx.strokeStyle = "#1d1d1f"; ctx.stroke();
    taken.push([x, z, 2 * r, 2 * r]);
  }
  ctx.font = "bold " + size + "px Figtree, system-ui, sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.lineJoin = "round";
  for (const { name, at: [x, z] } of towns) {
    const w = ctx.measureText(name).width + 4, h = size + 2;
    const spots = [[x, z - r - h / 2 - 1], [x, z + r + h / 2 + 1], [x + r + w / 2 + 1, z], [x - r - w / 2 - 1, z]]
      .map(([cx, cy]) => [Math.min(Math.max(cx, w / 2), W - w / 2), Math.min(Math.max(cy, h / 2), H - h / 2)]);
    const clear = ([cx, cy]) => !taken.some(([bx, by, bw, bh]) => Math.abs(bx - cx) * 2 < bw + w && Math.abs(by - cy) * 2 < bh + h);
    const [cx, cy] = spots.find(clear) || spots[0];
    taken.push([cx, cy, w, h]);
    ctx.lineWidth = 3; ctx.strokeStyle = "rgba(29,29,31,.85)"; ctx.strokeText(name, cx, cy);
    ctx.fillStyle = "#fff"; ctx.fillText(name, cx, cy);
  }
  const small = Math.max(8, Math.round(size * 0.75));
  for (const p of places.filter(p => p.kind !== "town")) {
    const [x, z] = p.at;
    if (!inView([x, z])) continue;
    ctx.font = (p.kind === "spot" ? "italic 600 " : "600 ") + small + "px Figtree, system-ui, sans-serif";
    const w = ctx.measureText(p.name).width + 4, h = small + 2;
    const at = [[x, z], [x, z - h], [x, z + h]].map(([cx, cy]) => [Math.min(Math.max(cx, w / 2), W - w / 2), Math.min(Math.max(cy, h / 2), H - h / 2)])
      .find(([cx, cy]) => !taken.some(([bx, by, bw, bh]) => Math.abs(bx - cx) * 2 < bw + w && Math.abs(by - cy) * 2 < bh + h));
    if (!at) continue;
    taken.push([at[0], at[1], w, h]);
    ctx.lineWidth = 2.5; ctx.strokeStyle = "rgba(29,29,31,.8)"; ctx.strokeText(p.name, at[0], at[1]);
    ctx.fillStyle = p.kind === "spot" ? "#d8f1ff" : "#fff3d6"; ctx.fillText(p.name, at[0], at[1]);
  }
  ctx.textBaseline = "alphabetic";
}

// Draws one room's map into `canvas` (`official`: the organiser's image entry for its game, if
// any). Returns where a click lands: {x, z} in tiles (null when not known) and {ix, iy} on the image.
// The regions of a pair's map, to switch between (HeartGold, SoulSilver: Johto and Kanto; its
// maps' table, "regions": each one's blocks across): buttons above the map, the first shown first.
function regionSwitch(canvas, redraw) {
  const regions = (maps && maps.regions) || [];
  if (regions.length < 2) { if (canvas.regionBar) canvas.regionBar.remove(); return null; }
  if (!canvas.regionBar) {
    canvas.regionBar = Object.assign(document.createElement("div"), { className: "region-switch" });
    canvas.regionBar.setAttribute("role", "group");
    canvas.regionBar.setAttribute("aria-label", "Région de la carte");
  }
  const bar = canvas.regionBar, chosen = Math.min(canvas.region || 0, regions.length - 1);
  if (bar.dataset.names !== regions.map(r => r.name).join() || Number(bar.dataset.chosen) !== chosen) {
    bar.dataset.names = regions.map(r => r.name).join(); bar.dataset.chosen = chosen;
    bar.replaceChildren(...regions.map((r, i) => {
      const b = Object.assign(document.createElement("button"), { type: "button", textContent: r.name });
      b.setAttribute("aria-pressed", String(i === chosen));
      b.style.fontWeight = i === chosen ? "700" : "400";
      // (On the press, not the click: the race page draws itself again twice a second, which can
      // take the button away between press and release. A key's click still goes, detail 0.)
      const choose = () => { canvas.region = i; if (canvas.view) Object.assign(canvas.view, { zoom: 1, x: 0.5, y: 0.5 }); redraw(); };
      b.onpointerdown = choose;
      b.onclick = ev => { if (!ev.detail) choose(); };
      return b;
    }));
  }
  if (canvas.parentNode && bar.nextSibling !== canvas) canvas.parentNode.insertBefore(bar, canvas);
  return regions[chosen];
}

function drawMap(canvas, room, official) {
  const ctx = canvas.getContext("2d");
  const m = room.matrix;
  const dark = matchMedia("(prefers-color-scheme: dark)").matches;
  // (canvas.fit, a box: the whole map in it, as wide as it allows without being taller (the player's
  // page on one screen). Otherwise as wide as the canvas, as tall as that makes it.)
  const box = canvas.fit, width = box ? box.clientWidth : canvas.clientWidth || 600;
  const fit = (w, h) => Math.min(width / w, box && box.clientHeight ? box.clientHeight / h : Infinity);
  const size = (w, h) => { canvas.width = w; canvas.height = h; canvas.style.width = box ? w + "px" : ""; };
  const img = officialImage(official);
  // The region shown (regionSwitch): its blocks across, the rest of the map left out.
  const region = regionSwitch(canvas, () => (canvas.redraw ? canvas.redraw() : drawMap(canvas, room, official)));
  // The part shown (makeZoomable): the whole map drawn `z` times larger, from (ox, oy) on.
  const view = canvas.view || { zoom: 1, x: 0.5, y: 0.5 }, z = view.zoom;
  let ox = 0, oy = 0, cx = 0; // (cx: where the region starts, in the picture's or the grid's own units)
  const viewFrom = () => { ox = view.x * canvas.width * z - canvas.width / 2 + cx * scale * z; oy = view.y * canvas.height * z - canvas.height / 2; };
  let project, toTile, scale, away = () => null, placesOff = () => [];
  if (img) {
    // (The region's blocks on the picture, by its calibration.)
    const span = region && calibrated(official) ? region.x.map(b => Math.min(img.naturalWidth, Math.max(0, official.ax * b * TILES + official.bx))) : [0, img.naturalWidth];
    cx = span[0];
    scale = fit(span[1] - span[0], img.naturalHeight);
    size(Math.round((span[1] - span[0]) * scale), Math.round(img.naturalHeight * scale));
    viewFrom();
    ctx.drawImage(img, -ox, -oy, img.naturalWidth * scale * z, img.naturalHeight * scale * z);
    if (calibrated(official)) {
      const picture = pictureProjection(official, m), toCanvas = ([x, y]) => [x * scale * z - ox, y * scale * z - oy];
      project = (tx, tz) => toCanvas(picture.onPicture(tx, tz));
      toTile = picture.toTile;
      away = zone => { const a = picture.away(zone); return a && { ...a, at: toCanvas(a.at) }; };
      placesOff = () => picture.placesOff().map(p => ({ ...p, at: toCanvas(p.at) }));
    }
  } else if (m) {
    const span = region ? region.x.map(b => Math.min(m.w, Math.max(0, b)) * TILES) : [0, m.w * TILES];
    cx = span[0];
    scale = fit(span[1] - span[0], m.h * TILES);
    size(Math.round((span[1] - span[0]) * scale), Math.round(m.h * TILES * scale));
    viewFrom();
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const kinds = (maps && maps.kinds) || [], cellSize = TILES * scale * z;
    for (let i = 0; i < m.cells.length; i++) {
      const h = m.cells[i];
      if (h === 0xFFFF) continue;
      ctx.fillStyle = cellColour(kinds[h], dark);
      ctx.fillRect((i % m.w) * cellSize - ox, Math.floor(i / m.w) * cellSize - oy, cellSize + 0.5, cellSize + 0.5);
    }
    ctx.font = Math.max(9, Math.round(TILES * scale * 0.32)) + "px Figtree, system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.fillStyle = dark ? "rgba(236,236,241,.75)" : "rgba(29,29,31,.7)";
    project = (tx, tz) => [tx * scale * z - ox, tz * scale * z - oy];
    // (The towns' names first, then the spots' and the routes'; one that would cover a name already
    // written is left out until the map is zoomed in far enough.)
    const written = [], first = { town: 0, spot: 1, route: 2 }, high = parseInt(ctx.font, 10);
    for (const p of placesOnGrid(m).sort((a, b) => first[a.kind] - first[b.kind])) {
      const [x, y] = project(p.x, p.z), half = ctx.measureText(p.name).width / 2 + 2;
      const box = [x - half, y - high, x + half, y + 3];
      if (written.some(b => box[0] < b[2] && b[0] < box[2] && box[1] < b[3] && b[1] < box[3])) continue;
      written.push(box);
      ctx.fillText(p.name, x, y);
    }
    toTile = (ix, iy) => ({ x: Math.floor(ix), z: Math.floor(iy) });
  } else {
    size(width, 80);
    ctx.fillStyle = dark ? "#9a9aa3" : "#6b6b70";
    ctx.font = "14px Figtree, system-ui, sans-serif";
    ctx.fillText("La carte apparaît quand un joueur est dehors.", 12, 44);
    return null;
  }
  if (project) {
    // (Canvas pixels per tile; on a picture, as its straight calibration has it.)
    const unit = img && calibrated(official) ? official.ax * scale * z : Math.abs(project(TILES, 0)[0] - project(0, 0)[0]) / TILES;
    // (The names keep their size zoomed in, as the players' icons do: closer, they no longer overlap.)
    if (img && m) drawTowns(ctx, m, project, unit / z, namedOffGrid(placesOff(), room.game));
    for (const t of room.events || []) {
      const bonus = t.bonus && !t.used_by, [x, z] = project(t.x + 0.5, t.z + 0.5), r = Math.max(bonus ? 7 : 5, (t.r + 0.5) * unit);
      ctx.beginPath(); ctx.arc(x, z, r, 0, Math.PI * 2);
      // (Yellow with a dark ring and a "+": a catch-up tile, bonuses only. Not gold: it was lost on the
      // Town Map's orange routes, where the tiles are.)
      ctx.fillStyle = t.used_by ? "rgba(120,120,130,.4)" : bonus ? "#ffd43b" : "rgba(174,62,201,.5)";
      ctx.fill();
      ctx.strokeStyle = t.used_by ? "#888" : bonus ? "#1d1d1f" : "#ae3ec9"; ctx.lineWidth = bonus ? 2 : 1.5; ctx.stroke();
      if (bonus) {
        const a = r * 0.5;
        ctx.beginPath(); ctx.moveTo(x - a, z); ctx.lineTo(x + a, z); ctx.moveTo(x, z - a); ctx.lineTo(x, z + a); ctx.stroke();
      }
    }
    // (A timelapse's ways so far, each in its player's colour: admin.html, lapseRoom.)
    for (const p of room.players) {
      const way = (room.paths || {})[p.name];
      if (!way || way.length < 2) continue;
      ctx.beginPath();
      way.forEach(([tx, tz], i) => { const [x, y] = project(tx + 0.5, tz + 0.5); if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y); });
      // (A dark edge under the colour: it stays seen on the Town Map's own orange routes.)
      ctx.lineJoin = ctx.lineCap = "round";
      ctx.lineWidth = 6; ctx.strokeStyle = "rgba(0,0,0,.45)"; ctx.stroke();
      ctx.lineWidth = 3.5; ctx.strokeStyle = PLAYER_COLOURS[p.colour]; ctx.stroke();
    }
    ctx.font = "bold 12px Figtree, system-ui, sans-serif"; ctx.textAlign = "center";
    const drawn = [];
    for (const p of room.players) {
      const outdoors = p.mx === 0 && p.x !== undefined, off = outdoors ? null : away(p.map);
      const tx = outdoors ? p.x : p.ox, tz = outdoors ? p.z : p.oz;
      if (!off && tx === undefined) continue;
      let [x, z] = off ? off.at : project(tx + 0.5, tz + 0.5);
      const colour = PLAYER_COLOURS[p.colour];  // (theirs for the race: server.py, Hub._give_colour)
      // (Several at one spot, as in a town off the grid: side by side.)
      while (drawn.some(([dx, dz]) => Math.abs(dx - x) < 20 && Math.abs(dz - z) < 20)) x += 28;
      drawn.push([x, z]);
      // (Indoors: faded, at the last tile outdoors. Off the grid, on a diagram map: at its place,
      // faded in one of its buildings.)
      ctx.globalAlpha = outdoors || (off && off.own) ? 1 : 0.55;
      drawIcon(ctx, x, z, 26, p.icon || 0, colour);
      ctx.globalAlpha = 1;
      ctx.lineWidth = 3; ctx.strokeStyle = "rgba(0,0,0,.6)"; ctx.strokeText(p.name, x, z - 21);
      ctx.fillStyle = "#fff"; ctx.fillText(p.name, x, z - 21);
    }
  }
  return ev => {
    const r = canvas.getBoundingClientRect();
    const ix = (ev.clientX - r.left + ox) / (scale * z), iy = (ev.clientY - r.top + oy) / (scale * z); // (ox counts the region's start)
    return { ix, iy, ...(toTile ? toTile(ix, iy) : { x: null, z: null }) };
  };
}

// A page's map, zoomed and moved by whoever looks at it: a click zooms in twice as close where it
// lands (at the closest, back to the whole map), unless the page takes the click (onClick: the
// organiser's tiles); the + and − buttons above it zoom on its middle, the wheel where the pointer
// is, and a drag moves the map. (While the whole map is shown, the wheel scrolls a page that has
// something to scroll.) The canvas keeps its view between the page's redraws; canvas.redraw, set by
// the page, draws it at once.
const MAX_ZOOM = 8;
function makeZoomable(canvas, onClick) {
  const view = canvas.view = { zoom: 1, x: 0.5, y: 0.5 }; // (x, y: the middle of the view, in parts of the map)
  canvas.title = onClick ? "Clique pour poser une case ; + et − ou la molette pour zoomer, glisse pour te déplacer"
    : "Clique pour zoomer, molette pour régler, glisse pour te déplacer";
  const bar = Object.assign(document.createElement("div"), { className: "map-zoom" });
  bar.setAttribute("role", "group");
  bar.setAttribute("aria-label", "Zoom de la carte");
  const button = (text, label, zoom) => {
    const b = Object.assign(document.createElement("button"), { type: "button", textContent: text, title: label });
    b.setAttribute("aria-label", label);
    b.onclick = () => zoomAt([0.5, 0.5], zoom());
    return bar.appendChild(b);
  };
  const less = button("−", "Dézoomer", () => view.zoom / 2), more = button("+", "Zoomer", () => view.zoom * 2);
  canvas.before(bar);
  const changed = () => {
    const half = 0.5 / view.zoom;
    view.x = Math.min(1 - half, Math.max(half, view.x));
    view.y = Math.min(1 - half, Math.max(half, view.y));
    canvas.style.cursor = onClick ? "crosshair" : view.zoom >= MAX_ZOOM ? "zoom-out" : view.zoom > 1 ? "grab" : "zoom-in";
    canvas.style.touchAction = view.zoom > 1 ? "none" : ""; // (zoomed in, a finger moves the map, not the page)
    less.disabled = view.zoom <= 1; more.disabled = view.zoom >= MAX_ZOOM;
    if (canvas.redraw) canvas.redraw();
  };
  // (Where the pointer is, in parts of the canvas: its middle while it has no size, out of the page.)
  const at = ev => {
    const r = canvas.getBoundingClientRect();
    return r.width && r.height ? [(ev.clientX - r.left) / r.width, (ev.clientY - r.top) / r.height] : [0.5, 0.5];
  };
  // (The map's point at (fx, fy), in parts of the canvas, stays there.)
  const zoomAt = ([fx, fy], zoom) => {
    const mx = view.x + (fx - 0.5) / view.zoom, my = view.y + (fy - 0.5) / view.zoom;
    view.zoom = Math.min(MAX_ZOOM, Math.max(1, zoom));
    view.x = mx - (fx - 0.5) / view.zoom; view.y = my - (fy - 0.5) / view.zoom;
    changed();
  };
  canvas.addEventListener("wheel", ev => {
    if (view.zoom <= 1 && document.documentElement.scrollHeight > innerHeight) return;
    ev.preventDefault();
    zoomAt(at(ev), view.zoom * Math.exp(-ev.deltaY * 0.002));
  }, { passive: false });
  let drag = null;
  canvas.addEventListener("pointerdown", ev => { if (ev.button === 0) drag = { x: ev.clientX, y: ev.clientY, vx: view.x, vy: view.y, moved: false }; });
  // (On the window: the page takes the canvas out and puts it back as it redraws, mid-drag.)
  window.addEventListener("pointermove", ev => {
    if (!drag || view.zoom <= 1) return;
    const r = canvas.getBoundingClientRect(), dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
    if (!r.width || !r.height) return;
    if (!drag.moved && Math.abs(dx) + Math.abs(dy) < 5) return;
    drag.moved = true;
    canvas.style.cursor = "grabbing";
    view.x = drag.vx - dx / r.width / view.zoom; view.y = drag.vy - dy / r.height / view.zoom;
    changed();
  });
  window.addEventListener("pointerup", ev => {
    if (drag && !drag.moved && ev.target === canvas) {
      if (onClick) onClick(ev); else zoomAt(at(ev), view.zoom >= MAX_ZOOM ? 1 : view.zoom * 2);
    } else if (drag) changed();
    drag = null;
  });
  changed();
  return canvas;
}

// Where a player is, in words: the map's name, or the building and the town it is in.
function placeName(p) {
  if (!maps || p.map === undefined) return "—";
  const name = maps.names[p.map] || ("carte " + p.map);
  const parent = maps.parent[p.map];
  return parent !== null && parent !== undefined && p.mx !== 0
    ? frenchBuilding(name.replace(maps.names[parent] + " ", "")) + " (" + french(maps.names[parent]) + ")" : french(name);
}
