// PokéRace: the end-of-episode wheel on the race pages, the bonuses (green) and the maluses (red)
// on one wheel. Each slot has a slice as wide as its chance (its weight against the others'; a
// weight of 0 leaves it off), and its prize follows the player's badges (pokerace/effects.py: the
// tiers). The relay draws the result; the wheel turns until its slice is under the pointer, for as
// long as its sound lasts (web/sounds/wheel.mp3, the organiser's own), and the game gets the
// effect when it stops.
// The slices take the colours of Pokémon types, darkened so white text reads on them: the bonuses
// the cool ones (Grass, Water, Ice, Bug, Steel), the maluses the hot and dark ones (Fire,
// Fighting, Poison, Psychic, Rock, Dark, Ghost).
const WHEEL_COLOURS = {
  bonus: ["#3a8032", "#3768c8", "#1f7f7c", "#617a10", "#4f6b80"],
  malus: ["#c84a16", "#b3261e", "#8c348e", "#c7365f", "#8f7420", "#5b463a", "#5d4a8a"],
};
const WHEEL_FONT = 'Figtree, system-ui, sans-serif';
const TAU = Math.PI * 2;
const POINTER = -Math.PI / 2; // the pointer, at the top
const WHEEL_TURNS = 8;

function mod(a, n) { return ((a % n) + n) % n; }

// The tier of a player with this many badges, and the badges a tier is for (`tiers`: the badges
// each tier starts at, as the relay says them).
function wheelTier(badges, tiers) {
  if (typeof badges !== "number") return 0;
  return tiers.filter((b, i) => i > 0 && badges >= b).length;
}
function tierText(tier, tiers) {
  const from = tiers[tier], to = tier + 1 < tiers.length ? tiers[tier + 1] - 1 : from;
  return (from === to ? from : from + "-" + to) + (to > 1 ? " badges" : " badge");
}

// The wheel's sound, for those who want it (a browser plays it only once the page has been clicked).
const WheelSound = {
  audio: null,
  on: (() => { try { return localStorage.getItem("pokerace-sound") !== "off"; } catch (e) { return true; } })(),
  set(on) {
    this.on = on;
    try { localStorage.setItem("pokerace-sound", on ? "on" : "off"); } catch (e) {}
    if (!on && this.audio) this.audio.pause();
  },
  play() {
    if (!this.on) return;
    if (!this.audio) this.audio = new Audio("/sounds/wheel.mp3");
    this.audio.currentTime = 0;
    this.audio.play().catch(() => {});
  },
};

// The slices: each slot with a chance, from angle 0 (where the canvas starts its arcs), the
// bonuses first and then the maluses (each in the server's order), their colours counted apart.
function wheelSlices(labels, weights, bonus) {
  const total = weights.reduce((s, w) => s + (w > 0 ? w : 0), 0);
  const seen = { bonus: 0, malus: 0 };
  let at = 0;
  return labels.map((label, i) => ({ label, i, w: weights[i] || 0, bonus: bonus[i] })).filter(s => s.w > 0)
    .sort((a, b) => b.bonus - a.bonus).map(s => {
    const span = s.w / total * TAU, kind = s.bonus ? "bonus" : "malus";
    const slice = { ...s, start: at, end: at + span, colour: WHEEL_COLOURS[kind][seen[kind]++ % WHEEL_COLOURS[kind].length] };
    at += span;
    return slice;
  });
}

function fitText(ctx, text, width) {
  if (ctx.measureText(text).width <= width) return text;
  while (text.length > 1 && ctx.measureText(text + "…").width > width) text = text.slice(0, -1);
  return text + "…";
}

function drawWheel(canvas, slices, angle, winner) {
  const size = canvas.clientWidth || 300, dpr = window.devicePixelRatio || 1;
  if (canvas.width !== Math.round(size * dpr)) canvas.width = canvas.height = Math.round(size * dpr);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, size, size);
  const c = size / 2, r = c - 4;
  const wedge = s => { ctx.beginPath(); ctx.moveTo(c, c); ctx.arc(c, c, r, s.start + angle, s.end + angle); ctx.closePath(); };
  for (const s of slices) {
    wedge(s);
    ctx.fillStyle = s.colour;
    ctx.fill();
    if (slices.length > 1) {
      ctx.lineWidth = 2;
      ctx.strokeStyle = "#fff";
      ctx.stroke();
    }
    // The prize along the slice, as large as its width allows, smaller to fit in whole (none when
    // the slice is too thin to read; cut short only past the smallest size).
    const span = s.end - s.start, room = r * 0.7;
    let font = Math.min(15, span * r * 0.62 * 0.7);
    if (font < 8) continue;
    ctx.font = "600 " + font.toFixed(1) + "px " + WHEEL_FONT;
    const width = ctx.measureText(s.label).width;
    if (width > room) {
      font = Math.max(Math.min(font, 9), font * room / width * 0.95); // (a margin for the rounding)
      ctx.font = "600 " + font.toFixed(1) + "px " + WHEEL_FONT;
    }
    ctx.save();
    ctx.translate(c, c);
    ctx.rotate(s.start + angle + span / 2);
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#fff";
    ctx.fillText(fitText(ctx, s.label, room), r - 10, 0);
    ctx.restore();
  }
  const won = winner === null || winner === undefined ? null : slices.find(s => s.i === winner);
  if (won) {
    wedge(won);
    ctx.lineWidth = 5;
    ctx.strokeStyle = "#ffd43b";
    ctx.stroke();
  }
  pokeBall(ctx, c, r * 0.16, angle);
  // The pointer, over the rim at the top.
  ctx.beginPath();
  ctx.moveTo(c - 13, 0);
  ctx.lineTo(c + 13, 0);
  ctx.lineTo(c, 26);
  ctx.closePath();
  ctx.fillStyle = "#ffd43b";
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = "#1d1d1f";
  ctx.stroke();
}

// The wheel's hub: a Poké Ball, turning with it (red above, white below, the black band and its button).
function pokeBall(ctx, c, size, angle) {
  ctx.save();
  ctx.translate(c, c);
  ctx.rotate(angle);
  ctx.beginPath(); ctx.arc(0, 0, size, Math.PI, TAU); ctx.fillStyle = "#d6381c"; ctx.fill();
  ctx.beginPath(); ctx.arc(0, 0, size, 0, Math.PI); ctx.fillStyle = "#fff"; ctx.fill();
  ctx.fillStyle = "#222";
  ctx.fillRect(-size, -size * 0.09, size * 2, size * 0.18);
  ctx.lineWidth = size * 0.1; ctx.strokeStyle = "#222";
  ctx.beginPath(); ctx.arc(0, 0, size, 0, TAU); ctx.stroke();
  ctx.beginPath(); ctx.arc(0, 0, size * 0.34, 0, TAU); ctx.fillStyle = "#fff"; ctx.fill(); ctx.lineWidth = size * 0.12; ctx.stroke();
  ctx.restore();
}

// What the wheel gave, in large over the page once it stops, for ANNOUNCE_SECONDS (a click or
// Escape puts it away sooner). Wheels that stop together (an episode's end) side by side.
const ANNOUNCE_SECONDS = 10;
let announceTimer = null;
function announceSpin(who, bonus, label, info) {
  let box = document.getElementById("wheel-announce");
  if (!box) {
    box = document.createElement("div");
    box.id = "wheel-announce";
    box.className = "wheel-announce";
    box.setAttribute("role", "alert");
    box.hidden = true;
    box.onclick = () => { box.hidden = true; };
    document.addEventListener("keydown", e => { if (e.key === "Escape") box.hidden = true; });
    box.append(Object.assign(document.createElement("div"), { className: "announce-cards" }),
               Object.assign(document.createElement("div"), { className: "announce-hint", textContent: "Clique pour fermer" }));
    document.body.appendChild(box);
  }
  const card = document.createElement("div");
  card.className = "announce-card";
  const row = document.createElement("div");
  row.className = "announce-line " + (bonus ? "bonus" : "malus");
  row.append(Object.assign(document.createElement("span"), { className: "announce-kind", textContent: bonus ? "Bonus" : "Malus" }),
             Object.assign(document.createElement("span"), { className: "announce-what", textContent: label }));
  card.append(Object.assign(document.createElement("div"), { className: "announce-who", textContent: who }), row,
              ...(info ? [Object.assign(document.createElement("div"), { className: "announce-info", textContent: info })] : []));
  const cards = box.querySelector(".announce-cards");
  if (box.hidden) cards.replaceChildren();
  cards.appendChild(card);
  box.classList.toggle("many", cards.childElementCount > 1);
  box.hidden = false;
  clearTimeout(announceTimer);
  announceTimer = setTimeout(() => { box.hidden = true; }, ANNOUNCE_SECONDS * 1000);
}

// A room's wheels: at rest one with the odds (the prizes of `restTier`); for its last spins, one
// per player, turning together to (and then showing) each one's own result (an episode's end
// turns everyone's at once). A left click on a turning wheel stops it on its result; `onStop`
// (the organiser's pages) has the relay give its effect then too (server.py, Hub.wheel_stop).
class RaceWheel {
  constructor() {
    this.el = document.createElement("div");
    this.el.className = "wheel-pair";
    this.title = Object.assign(document.createElement("div"), { className: "wheel-title", textContent: "Roue de fin d'épisode" });
    this.hint = Object.assign(document.createElement("div"), { className: "wheel-hint", textContent: "Clique sur une roue pour l'arrêter tout de suite (sauf celle d'un joueur qui peut encore jouer son Joker)", hidden: true });
    this.row = Object.assign(document.createElement("div"), { className: "wheels" });
    this.el.append(this.title, this.hint, this.row);
    this.cols = [];       // a wheel each: its canvas, its result, its angle, its spin
    this.batchAt = null;  // the last spin shown (its time), so that each one turns once
    this.mode = "odds";   // "odds": at rest, every slot's chance; "spin": the spins' results
    this.onStop = null;
  }

  get turning() { return this.cols.some(c => c.turning); }

  // Each poll: the wheel (its slots, labels and odds, or the organiser's draft), the room's spins
  // (newest last), and the tier whose prizes it shows at rest.
  update(wheel, spins, restTier) {
    if (!wheel) return;
    spins = (spins || []).filter(s => typeof s.i === "number");
    // (Stopped by the organiser, here or on another page: at once on every page.)
    for (const c of this.cols)
      if (c.turning && spins.some(s => s.at === c.spin.at && s.player === c.spin.player && s.stopped)) c.land(true);
    if (this.turning) return;
    const last = spins[spins.length - 1];
    if (last && last.at !== this.batchAt) {
      this.batchAt = last.at;
      this.turn(spins.filter(s => last.at - s.at < 2), wheel); // (those that turn together)
      return;
    }
    if (this.mode === "odds") {
      const tier = Math.min(restTier || 0, wheel.labels.length - 1);
      this.title.textContent = "Roue de fin d'épisode · " + tierText(tier, wheel.tiers);
      const [c] = this.show(1);
      c.who.textContent = c.result.textContent = "";
      c.result.className = "wheel-result";
      drawWheel(c.canvas, wheelSlices(wheel.labels[tier], wheel.odds, wheel.bonus), c.angle, null);
    }
  }

  // Back to the odds (the organiser changing them): the last results are put away.
  preview() {
    if (!this.turning) this.mode = "odds";
  }

  // `n` wheels in the row, made once each and kept from one poll to the next.
  show(n) {
    while (this.cols.length < n) {
      const c = { el: Object.assign(document.createElement("div"), { className: "wheel-col" }), angle: 0, turning: false };
      c.who = Object.assign(document.createElement("div"), { className: "wheel-who" });
      c.canvas = Object.assign(document.createElement("canvas"), { className: "wheel-canvas" });
      c.canvas.setAttribute("role", "img");
      c.canvas.setAttribute("aria-label", "Roue des bonus et des malus");
      c.result = Object.assign(document.createElement("div"), { className: "wheel-result" });
      c.el.append(c.who, c.canvas, c.result);
      const stop = () => {
        // (A wheel its player's Joker could still save turns to its end: the time to play it,
        // server.py's Hub.wheel_stop.)
        if (!c.turning || c.spin.joker) return;
        c.land(true);
        if (this.onStop) this.onStop(c.spin);
      };
      c.el.addEventListener("click", stop);
      c.el.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); stop(); } });
      this.cols.push(c);
    }
    const cols = this.cols.slice(0, n);
    if (this.row.childElementCount !== n) this.row.replaceChildren(...cols.map(c => c.el));
    this.row.classList.toggle("many", n > 1);
    return cols;
  }

  turn(spins, wheel) {
    this.mode = "spin";
    const cols = this.show(spins.length);
    const fresh = spins.some(s => Date.now() / 1000 - s.at < 1.5);
    spins.forEach((spin, k) => this.spin(cols[k], spin, wheel, spins.length > 1));
    this.title.textContent = spins.length > 1 ? "Roues de fin d'épisode" + (spins[0].episode ? " " + spins[0].episode : "") : cols[0].label;
    this.hint.hidden = !this.turning;
    if (this.turning && fresh) WheelSound.play();
  }

  spin(c, spin, wheel, many) {
    const tier = Math.min(spin.tier || 0, wheel.labels.length - 1);
    const who = "Roue de " + spin.player + " · " + (typeof spin.badges === "number" ? spin.badges + (spin.badges > 1 ? " badges" : " badge") : tierText(tier, wheel.tiers));
    c.label = who;
    c.who.textContent = many ? who : "";
    c.result.textContent = "";
    c.result.className = "wheel-result";
    c.spin = spin;
    const slices = wheelSlices(wheel.labels[tier], spin.odds, wheel.bonus);
    const s = slices.find(x => x.i === spin.i) || slices[0];
    const stop = s.start + (s.end - s.start) * (0.2 + 0.6 * Math.random()); // (not on a line between two)
    const from = mod(c.angle, TAU), to = from + TAU * WHEEL_TURNS + mod(POINTER - stop - from, TAU);
    // (Against the relay's clock: one a little behind it starts from the beginning.)
    const secs = spin.secs || 12, elapsed = Math.max(0, Date.now() / 1000 - spin.at);
    c.turning = true;
    // While it turns, a button that stops it (a click, or Enter for the keyboard).
    c.el.classList.add("turning");
    c.el.tabIndex = 0;
    c.el.setAttribute("role", "button");
    c.el.setAttribute("aria-label", "Arrêter la " + who.charAt(0).toLowerCase() + who.slice(1));
    const land = c.land = live => {
      if (!c.turning || c.spin !== spin) return;
      c.turning = false;
      c.el.classList.remove("turning");
      c.el.removeAttribute("tabindex");
      c.el.removeAttribute("role");
      c.el.removeAttribute("aria-label");
      c.angle = mod(to, TAU);
      drawWheel(c.canvas, slices, c.angle, spin.i);
      c.result.className = "wheel-result " + (spin.bonus ? "bonus" : "malus");
      c.result.textContent = (spin.bonus ? "Bonus : " : "Malus : ") + spin.label;
      if (spin.info) c.result.appendChild(Object.assign(document.createElement("small"), { className: "wheel-info", textContent: spin.info }));
      this.hint.hidden = !this.turning;
      if (!this.turning && WheelSound.audio) WheelSound.audio.pause(); // (all stopped, some by a click)
      if (live) announceSpin(who, spin.bonus, spin.label, spin.info);
    };
    if (elapsed >= secs || spin.stopped) { land(false); return; }   // (an earlier spin, on opening the page)
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      drawWheel(c.canvas, slices, from, null);
      setTimeout(() => land(true), (secs - elapsed) * 1000);
      return;
    }
    const t0 = performance.now() - elapsed * 1000;
    const frame = now => {
      if (!c.turning || c.spin !== spin) return; // (stopped by a click)
      const k = Math.min(1, (now - t0) / (secs * 1000)), eased = 1 - Math.pow(1 - k, 4);
      if (k >= 1) { land(true); return; }
      c.angle = from + (to - from) * eased;
      drawWheel(c.canvas, slices, c.angle, null);
      requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  }
}

// (The wheel's styles: theme.css.)

// What a slot does, in full, over its row (driver.js): what it does, its prize at each tier of
// badges, its chance, when the wheel leaves it out, what stops it, which games can do it.
const CONSOLE_KINDS = ["speed", "invert", "blackout", "freeze", "lock", "fog", "drunk", "lag", "flip", "night"];
const RELAY_KINDS = ["shield", "mirror", "double", "duel", "scout", "blind", "rivals_freeze", "rivals_speed", "steal",
  "joker", "sabotage", "swap", "spy", "chests", "auction", "potato"];
const TEAM_NEEDED = "Seulement une fois que le jeu du joueur a envoyé son équipe.";
const RIVAL_NEEDED = "Seulement s'il y a un adversaire dans la salle (l'autre équipe en 2v2, tous les autres en 1v1).";
const SLOT_WHEN = {
  heal: TEAM_NEEDED, halfhp: TEAM_NEEDED, poison: TEAM_NEEDED, sleep: TEAM_NEEDED,
  shuffle: "Seulement avec au moins 2 Pokémon dans l'équipe.",
  tm: "Seulement sur Noir, Blanc, Noir 2 et Blanc 2 : le jeu envoie ses propres CT (celles de sa ROM randomisée), jamais une CS.",
  rivals_freeze: RIVAL_NEEDED, rivals_speed: RIVAL_NEEDED,
  steal: RIVAL_NEEDED + " L'argent est pris au plus avancé d'entre eux (badges, puis niveaux de l'équipe).",
  shiny: "Une des deux cases les plus rares de la roue, avec la Master Ball. Seulement un Pokémon tiré au hasard (herbe, eau, canne), pas un combat contre deux Pokémon, et il attend que le joueur ait une Poké Ball. En Nuzlocke, un shiny se capture même dans une zone déjà faite. En Soul-Link, le coéquipier lié a le même bonus.",
  noheal: "Seulement si le jeu du joueur sait bloquer ses soins. L'infirmière parle comme d'habitude mais ne soigne pas ; ta mère non plus. Après un K.O. de toute l'équipe, le jeu soigne quand même.",
  duel: "À partir du 1er badge, et seulement si un adversaire en a un aussi : le Club Wi-Fi des Centres Pokémon est au sous-sol en Platine, à l'étage dans les autres jeux.",
  teleport: "Seulement là où le jeu laisserait s'envoler avec Vol : jamais dans un bâtiment, une grotte, un lieu où le jeu l'interdit, ni avec un partenaire. Dans une discussion, un menu ou un combat, il attend que le joueur soit libre.",
  scout: "Seulement si « Qui voit qui » est réglé par équipe.",
  blind: "Seulement en 2v2, avec « Qui voit qui » réglé par équipe.",
  rare: "Seulement un Pokémon tiré au hasard (herbe, eau, canne) que le joueur peut capturer : il attend d'avoir une Poké Ball, une zone dont la capture n'est pas encore faite en Nuzlocke, et pas un combat contre deux Pokémon sauvages. Un combat scénarisé ou un légendaire n'est jamais remplacé. En Nuzlocke, il compte comme la rencontre de la zone.",
  double: "La roue retourne aussitôt, jamais sur Double ou rien.",
  mirror: "Un malus renvoyé ne rebondit pas sur un autre Miroir.",
  night: "Dure 1 épisode de jeu. L'heure de la course ou du PC revient ensuite.",
  parade: "Les Pokémon viennent de la ROM du joueur (ses sprites de combat), tirés au hasard à chaque fois. Ils passent aussi en combat et dans les menus ; le temps ne passe que pendant que l'on joue.",
};
const html = text => String(text).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
function slotDetails(tr, wheelInfo, i, weights, tier, chanceNote) {
  const kind = (wheelInfo.kinds || [])[i], bonus = wheelInfo.bonus[i];
  const prizes = wheelInfo.labels.map(labels => labels[i]);
  const total = weights.reduce((s, w) => s + w, 0);
  const parts = [`<p>${html(wheelInfo.info[i])}</p>`];
  if (new Set(prizes).size > 1)
    parts.push(`<p><b>Selon les badges du joueur</b></p><ul>${prizes.map((p, t) => `<li>${html(tierText(t, wheelInfo.tiers))} : ${html(p)}</li>`).join("")}</ul>`);
  parts.push(`<p><b>Chance</b> : ${total ? (weights[i] / total * 100).toFixed(1).replace(".", ",") : 0} % (${html(chanceNote)}).</p>`);
  const when = [SLOT_WHEN[kind], /Rappel/.test(prizes[0]) && "En Nuzlocke : très rare, un seul Rappel par tirage, et le seul moyen de ramener un Pokémon mort ; en Soul-Link, le coéquipier lié en reçoit un aussi."].filter(Boolean);
  if (when.length) parts.push(`<p><b>Quand</b> : ${html(when.join(" "))}</p>`);
  if (!bonus && kind !== "rivals_speed")
    parts.push(`<p><b>Ce qui l'arrête</b> : le Bouclier la bloque ; le Miroir la renvoie à celui qui l'a envoyée, ou à un adversaire au hasard ; Double ou rien l'annule si elle sort au second tour.</p>`);
  if (CONSOLE_KINDS.includes(kind) && kind !== "night")
    parts.push(`<p><b>Durée</b> : le temps ne passe que pendant que l'on joue (ni en pause, ni entre deux épisodes, ni menu Échap ouvert).</p>`);
  parts.push(`<p><b>Jeux</b> : ${CONSOLE_KINDS.includes(kind) ? "tous les jeux DS : c'est l'émulateur qui s'en charge."
    : RELAY_KINDS.includes(kind) ? "tous les jeux : c'est le serveur qui s'en charge."
    : "seulement si le jeu du joueur sait le faire : la roue ne la propose pas aux autres."}</p>`);
  const title = (bonus ? "Bonus · " : "Malus · ") + wheelInfo.labels[tier][i];
  if (!window.driver || !window.driver.js) { alert(title + "\n\n" + parts.join("\n").replace(/<[^>]+>/g, "")); return; } // (no driver.js: offline)
  window.driver.js.driver({ popoverClass: "slot-popover", stagePadding: 4, stageRadius: 8 })
    .highlight({ element: tr, popover: { title: html(title), description: parts.join(""), side: "left", align: "start" } });
}
