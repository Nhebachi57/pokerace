// PokéRace: what the two pages share (a player's own at /joueur, the organiser's at /admin): the
// menu between them, the race's words, the teams' cards, the duels' line and the log.
const PAGES = [["/joueur", "Joueur"], ["/admin", "Organisation"]];
const RACE_STATES = { idle: "pas commencée", running: "en cours", paused: "en pause", over: "épisode terminé" };
const MODES = { classic: "Classique", nuzlocke: "Nuzlocke", nuzlocke_soullink: "Nuzlocke Soul-Link" };
const NO_RULES = { mode: "classic", format: "1v1", teams: { A: [], B: [] }, visibility: "teams", duel_pause: true };
// Who sees whom, for an episode (the wheel's bonus and forfeit): a mark by the player's name (its icon, theme.css).
const VISION = { scout: ["eye", "voit l'équipe adverse"], blind: ["eye-off", "ne voit plus ses coéquipiers"] };
// A party Pokemon's status, as the games send it: the low byte (sleep's turns, then the others).
const STATUS = [[7, "SOM"], [8, "PSN"], [16, "BRL"], [32, "GEL"], [64, "PAR"], [128, "TOX"]];
// What a game may not do (games.py, FEATURES), as the organiser's page says it.
const FEATURE_NAMES = { peers: "montrer les autres joueurs", map: "la carte", badges: "les badges", money: "l'argent",
  playtime: "le temps de jeu", league: "l'arrivée", progress: "l'avancée de l'histoire", party: "l'équipe",
  encounters: "les rencontres (Nuzlocke)", wifi: "les duels au Club Wi-Fi", trainers: "les dresseurs battus (bingo)",
  beaten: "les sauvages battus (bingo)", items: "les objets utilisés (bingo)", balls: "les Balls lancées (bingo)",
  dex: "le Pokédex (bingo)", fishing: "la pêche (bingo)" };
let species = []; // the French names, by species number
// The game the pages show (?jeu=CPU: its pair's key), as if it were open: the rooms that play it,
// or with none, the relay's preview of one (server.py, Hub.preview), even with no game launched.
const VIEW = new URLSearchParams(location.search).get("jeu");
const viewQuery = key => key ? "?jeu=" + encodeURIComponent(key) : "";

// The room's pair of versions (games.py, as the relay sends it: data.games), and whether its games
// can all do an option (room.can, after games.py's OPTIONS): the pages offer only what they can.
function pairOf(data, room) { return (room && data && data.games && data.games.families[room.family]) || null; }
function roomCan(room, option) { return !room || !room.can || room.can[option] !== false; }
// The wheel's tiers in the badges of the room's pair (HeartGold, SoulSilver: 16, two for one of Platinum's).
function pairTiers(data, room, tiers) {
  const f = pairOf(data, room);
  return f && f.badges !== 8 ? tiers.map(b => Math.round(b * f.badges / 8)) : tiers;
}
// The wheel as the room's games can turn it: its tiers, and the slots none of them can do left out (room.cant).
function roomWheel(data, room) {
  const w = data.wheel;
  if (!w || !room) return w;
  const cant = new Set(room.cant || []);
  return { ...w, tiers: pairTiers(data, room, w.tiers), odds: (room.odds || w.odds).map((x, i) => cant.has((w.kinds || [])[i]) ? 0 : x) };
}
// The room's pair's maps' table (map.js loads it), null while there is none.
function mapsFile(data, room) { const f = pairOf(data, room); return f ? f.maps : null; }
const speciesLoaded = fetch("/species_fr.json").then(r => r.json()).then(n => { species = n; }).catch(() => {});

// The menu between the pages, the one shown marked: the organiser's only to whoever may open it
// (/whoami: the relay's PC or a browser signed in with the organiser key). Below it, the games to
// choose from (filled by getState) and, in a game's view, what it shows and the way back.
function pagesMenu(current) {
  const box = Object.assign(document.createElement("div"), { className: "menus" });
  const nav = Object.assign(document.createElement("nav"), { className: "pages" });
  nav.setAttribute("aria-label", "Pages de la PokéRace");
  for (const [href, text] of PAGES) {
    const a = Object.assign(document.createElement("a"), { href: href + viewQuery(VIEW), textContent: text, hidden: href === "/admin" && current !== "/admin" });
    a.dataset.page = href;
    if (href === current) a.setAttribute("aria-current", "page");
    nav.appendChild(a);
  }
  const games = Object.assign(document.createElement("nav"), { className: "games" });
  games.setAttribute("aria-label", "Choisir un jeu");
  box.append(nav, games, Object.assign(document.createElement("p"), { className: "view", hidden: true }));
  pagesMenu.refresh = () => fetch("/whoami", { cache: "no-store" }).then(r => r.json()).then(w => {
    pagesMenu.who = w; // (also for what only the organiser may do here: web/wheel.js, onStop)
    nav.querySelector('a[data-page="/admin"]').hidden = !w.organiser && current !== "/admin";
  }).catch(() => {});
  pagesMenu.refresh();
  return box;
}

// The relay's state, as the pages show it: in a game's view (VIEW), only the rooms of that game,
// or its preview when none plays it. The chooser of games filled, and a game newly launched offered.
async function getState() {
  const data = await (await fetch("/state" + viewQuery(VIEW), { cache: "no-store" })).json();
  const pairs = (data.games && data.games.families) || {};
  gamesMenu(pairs);
  gameNotice(data, pairs);
  if (VIEW && pairs[VIEW]) {
    const playing = data.rooms.filter(r => r.family === VIEW);
    data.rooms = playing.length ? playing : data.preview ? [data.preview] : [];
    viewLine(pairs[VIEW], playing.length, data.preview);
  }
  return data;
}

function gamesMenu(pairs) {
  const nav = document.querySelector("nav.games");
  if (!nav || nav.childElementCount) return;
  nav.append(Object.assign(document.createElement("span"), { textContent: "Jeu :" }));
  for (const [key, text] of [[null, "Tous les jeux"], ...Object.entries(pairs).map(([k, f]) => [k, f.name])]) {
    const a = Object.assign(document.createElement("a"), { href: location.pathname + viewQuery(key), textContent: text });
    if (key === (pairs[VIEW] ? VIEW : null)) a.setAttribute("aria-current", "page");
    nav.appendChild(a);
  }
}

// What a game's view shows: its rooms, or the page as it is with that game launched; and the way back.
function viewLine(pair, playing, preview) {
  const line = document.querySelector(".menus p.view");
  if (!line) return;
  const text = playing ? pair.name + " : les salles qui y jouent." :
    "Aperçu de " + pair.name + " : la page telle qu'elle est avec ce jeu lancé (aucun ne l'est)." +
    (preview && !preview.has.length ? " Ce jeu ne rejoint pas encore la course." : "");
  if (line.dataset.text === text) return;
  line.dataset.text = text;
  line.replaceChildren(text + " ", Object.assign(document.createElement("a"), { href: location.pathname, textContent: "← Revenir à tous les jeux" }));
  line.hidden = false;
}

// A game launched (a player's game in a room): a note offering its game's page, on every page of
// this tab until it is answered (or that game's page is open). `told`: the games answered, room/id.
const TOLD_KEY = "pokerace-told";
let told = new Set();
try { told = new Set(JSON.parse(sessionStorage.getItem(TOLD_KEY) || "[]")); } catch (e) {}
function tell(keys) {
  keys.forEach(k => told.add(k));
  try { sessionStorage.setItem(TOLD_KEY, JSON.stringify([...told].slice(-200))); } catch (e) {}
}
function gameNotice(data, pairs) {
  const shown = [], waiting = [];
  for (const room of data.rooms) for (const p of room.players) {
    const key = room.code + "/" + p.id;
    if (!pairs[room.family] || told.has(key)) continue;
    (room.family === VIEW ? shown : waiting).push({ key, family: room.family, name: pairs[room.family].name, who: p.name });
  }
  if (shown.length) tell(shown.map(g => g.key));
  let note = document.querySelector(".game-note");
  if (!waiting.length) { if (note) note.remove(); return; }
  const g = waiting[waiting.length - 1], text = "Jeu détecté : " + g.name + " (" + g.who + "). Voir la page de ce jeu ?";
  if (note && note.dataset.text === text) return;  // (not made again at each poll: its buttons keep the focus)
  if (!note) {
    note = Object.assign(document.createElement("div"), { className: "game-note" });
    note.setAttribute("role", "status");
    document.body.appendChild(note);
  }
  note.dataset.text = text;
  const answer = () => { tell(waiting.map(w => w.key)); note.remove(); };
  note.replaceChildren(Object.assign(document.createElement("span"), { textContent: text }),
    Object.assign(document.createElement("a"), { href: location.pathname + viewQuery(g.family), textContent: "Y aller", onclick: answer }),
    Object.assign(document.createElement("button"), { type: "button", textContent: "Non merci", onclick: answer }));
}

// An icon of theme.css (its --i-name), in the colour of the text around it.
function icon(name, title) {
  const span = Object.assign(document.createElement("span"), { className: "ic" });
  span.style.setProperty("--i", "var(--i-" + name + ")");
  if (title) Object.assign(span, { title, role: "img", ariaLabel: title });
  return span;
}

// The games' HP bar (theme.css, .hp): green above half, yellow, then red under a fifth.
function hpBar(share, className = "hp") {
  const bar = Object.assign(document.createElement("div"), { className });
  bar.appendChild(Object.assign(document.createElement("i"), { className: share > 0.5 ? "" : share > 0.2 ? "mid" : "low",
                                                                style: "width:" + (Math.max(0, Math.min(1, share)) * 100).toFixed(1) + "%" }));
  return bar;
}
// The episode's time left, drawn as that bar.
function timeBar(race) { return hpBar(race && race.total ? race.left / race.total : 0, "hp time"); }

// The race's buttons, on the organiser's page and, for the organiser who plays, on the player's:
// the main one's words, and which are off now.
function raceButtons(race) {
  return {
    start: race.state === "paused" ? "Reprendre" : race.state === "over" ? "Lancer l'épisode suivant" : "Lancer l'épisode",
    startOff: race.state === "running",
    pauseOff: race.state !== "running" && !race.bug,
    bugOff: race.bug || !["running", "paused"].includes(race.state),
  };
}

function raceText(race) {
  const s = Math.max(0, Math.ceil(race.left / 1000));
  const clock = String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
  return (race.ep ? "Épisode " + race.ep + " · " : "Course ") + clock + " · " + (race.bug ? "pause bug, jouez librement" : RACE_STATES[race.state] || race.state);
}

// The episode's random events, in a line ("" for none): the Bipolar episode's several, the Mad one once it has
// said so, with the time to its next change (server: episodes.py, event_public).
function eventParts(ev) {
  return [ev.mad && ev.bipolar ? "Épisode fou et bipolaire" : ev.mad ? "Épisode fou" : ev.bipolar ? "Épisode bipolaire" : ev.events.length > 1 ? "Événements" : "Événement",
          ev.mad && typeof ev.change_in === "number" ? " · ça change dans " + Math.max(0, Math.ceil(ev.change_in / 60)) + " min" : ""];
}
function eventText(room) {
  const ev = room && room.event;
  if (!ev || !ev.events || !ev.events.length) return "";
  const [head, next] = eventParts(ev);
  return head + " : " + ev.events.map(e => e.name).join(", ") + next;
}
// The same with what each event does, one under another (the player page: a player sees what is on).
function eventExplained(box, room) {
  const ev = room && room.event, events = ev && ev.events || [], list = document.createElement("dl");
  const make = (tag, text) => Object.assign(document.createElement(tag), { textContent: text });
  const key = JSON.stringify([events.length && eventParts(ev), events]);
  if (box.dataset.key === key) return; // unchanged: rebuilding every second would lose a text selection
  box.dataset.key = key;
  list.className = "event-list";
  list.append(...events.flatMap(e => [make("dt", e.name), make("dd", e.info)]));
  box.replaceChildren(...(events.length ? [make("span", eventParts(ev).join("")), list] : []));
  box.hidden = !events.length;
}
function eventLine(room) {
  const ev = room && room.event, text = eventText(room);
  if (!text) return null;
  return Object.assign(document.createElement("p"), { className: "event-line", textContent: text, title: ev.events.map(e => e.name + " : " + e.info).join("\n") });
}

// A duel under way, in a line; null when none is.
function fightingDuel(room) { return (room.duels || []).find(d => d.against) || null; }
function duelText(d) {
  return d.by + " contre " + (d.against || d.rival) + " · tous au niveau " + (d.level || 50) + " (règle « Level " + (d.level || 50) + " » du Club Wi-Fi) · " + (d.stake || "");
}
// What a duel is worth (duels.STAKE), as a sentence.
function duelStake(d) { const s = d.stake || ""; return s.charAt(0).toUpperCase() + s.slice(1) + "."; }

// The Pokemon's icons, drawn by the relay from the organiser's ROMs (icons.py: species n in cell n,
// 32 to a row): each game's picture, once it has loaded (none: no icons, the names alone).
const ICON_PAIRS = { IPG: "IPK", IRA: "IRB", IRD: "IRE" }; // (games.VERSIONS: a pair's one picture)
const iconSheets = {};
for (const k of ["CPU", "IPK", "IRB", "IRE", "IMW"]) {
  const img = new Image();
  img.onload = () => { iconSheets[k] = true; };
  img.src = "/maps/" + k + ".icons.png";
}
function monIcon(s, game) {
  const own = game ? ICON_PAIRS[game.slice(0, 3)] || game.slice(0, 3) : null;
  // (Platinum's and HeartGold's pictures stop at n° 493: Unova's Pokemon come from Black's or Black 2's;
  // Boundless Black 2's, IMW, has them all, the only one after n° 649: else the name alone.)
  const k = [own, "IRE", "IRB", "IMW", "CPU", "IPK"].find(k => iconSheets[k]
    && (k === "IMW" || s <= 493 || (s <= 649 && (k === "IRB" || k === "IRE"))));
  if (!k || !s) return null;
  const icon = Object.assign(document.createElement("span"), { className: "mon-icon" });
  icon.style.backgroundImage = "url(/maps/" + k + ".icons.png)";
  icon.style.backgroundPosition = -(s % 32) * 32 + "px " + -Math.floor(s / 32) * 32 + "px";
  return icon;
}

// A Pokemon of a player's team as their game sends it ([species, level, hp, max hp, status, egg,
// personality, met location]): the dead by the rules greyed out.
function monCard([s, level, hp, max, status, egg, pid], p) {
  const gone = pid !== undefined && (p.dead || []).includes(pid);
  const mon = Object.assign(document.createElement("div"), { className: "mon" + (gone ? " dead" : hp === 0 && !egg ? " ko" : "") });
  const top = Object.assign(document.createElement("div"), { className: "mon-top" });
  const icon = egg ? null : monIcon(s, p.game);
  if (icon) top.appendChild(icon);
  top.appendChild(Object.assign(document.createElement("b"), { textContent: egg ? "Œuf" : species[s] || "n° " + s }));
  mon.appendChild(top);
  if (!egg) {
    top.appendChild(Object.assign(document.createElement("span"), { className: "lv", textContent: "N." + level }));
    const foot = Object.assign(document.createElement("div"), { className: "mon-foot" });
    const tag = gone ? "MORT" : hp === 0 ? "K.O." : (STATUS.find(([bit]) => status & bit) || [])[1];
    if (tag) foot.appendChild(Object.assign(document.createElement("span"), { className: "st", textContent: tag })).dataset.st = tag;
    foot.appendChild(Object.assign(document.createElement("span"), { className: "hpnum", textContent: hp + "/" + max }));
    mon.append(hpBar(max ? hp / max : 0), foot);
  }
  return mon;
}

// The players' teams, each Pokemon as monCard draws it.
function teams(players) {
  const box = Object.assign(document.createElement("div"), { className: "teams" });
  for (const p of players) {
    if (!p.party || !p.party.length) continue;
    const row = Object.assign(document.createElement("div"), { className: "team" });
    row.appendChild(Object.assign(document.createElement("span"), { className: "team-who", textContent: p.name }));
    for (const slot of p.party) row.appendChild(monCard(slot, p));
    box.appendChild(row);
  }
  return box;
}

// The race's ranking, by side (a team in 2v2, each player in 1v1, as the relay's catch-up counts
// them): those in the Hall of Fame first, in their order of arrival (a team's: its last player's,
// once all of them are in), then badges on average, then the levels of the teams. place(p): the
// place of the player's side, from 1.
function ranking(room) {
  const rules = room.rules || NO_RULES, duo = rules.format === "2v2";
  const levels = p => (p.party || []).reduce((sum, m) => sum + (m[5] ? 0 : m[1]), 0);
  const side = p => duo && rules.teams.A.includes(p.name) ? "A" : duo && rules.teams.B.includes(p.name) ? "B" : "=" + p.name;
  const at = name => { const i = (room.finish || []).findIndex(f => f.name === name); return i < 0 ? Infinity : i; };
  const arrived = p => at(p.name);
  const sideIn = s => s[0] === "=" ? at(s.slice(1)) : Math.max(...rules.teams[s].map(at));
  const score = {};
  for (const p of room.players) {
    const s = score[side(p)] || (score[side(p)] = { badges: 0, levels: 0, n: 0, in: sideIn(side(p)) });
    s.badges += p.badges || 0; s.levels += levels(p); s.n++;
  }
  // (Infinity - Infinity is NaN, which || passes over: neither arrived, the badges decide.)
  const ahead = (a, b) => score[a].in - score[b].in || score[b].badges / score[b].n - score[a].badges / score[a].n || score[b].levels - score[a].levels;
  const ranked = [...room.players].sort((a, b) => ahead(side(a), side(b)) || side(a).localeCompare(side(b)) ||
    arrived(a) - arrived(b) || (b.badges || 0) - (a.badges || 0) || levels(b) - levels(a));
  const sides = [...new Set(ranked.map(side))];
  return { ranked, side, sides: sides.length, place: p => sides.indexOf(side(p)) + 1, arrived: p => arrived(p) + 1 };
}

// The finish line's news (`pair`: pairOf's, whose finish it is): who won, and who followed ("" before anyone reached it).
// In 2v2 a team wins when all its players are in: until then, those in are only named.
function finishText(room, pair) {
  const done = room.finish || [], f = done[0];
  if (!f) return "";
  const rules = room.rules || NO_RULES;
  const when = x => { const h = Math.floor(x.at / 3600), m = Math.floor(x.at / 60) % 60;
    return " (épisode " + x.ep + ", après " + (h ? h + " h " + String(m).padStart(2, "0") : m ? m + " min" : "moins d'une minute") + " de course)"; };
  const then = list => list.length ? " · puis " + list.map(x => x.name).join(", ") : "";
  if (rules.format !== "2v2") return f.name + " " + ((pair && pair.finish) || "est arrivé") + " en premier" + when(f) + then(done.slice(1)) + ".";
  const last = t => { const i = rules.teams[t].map(n => done.findIndex(x => x.name === n)); return !i.length || i.includes(-1) ? -1 : Math.max(...i); };
  const won = ["A", "B"].filter(t => last(t) >= 0).sort((a, b) => last(a) - last(b))[0];
  if (!won) return done.map(x => x.name).join(", ") + (done.length > 1 ? " sont arrivés" : " " + ((pair && pair.finish) || "est arrivé")) +
    when(done[done.length - 1]) + " · une équipe gagne quand tous ses joueurs sont arrivés.";
  return "L'équipe " + won + " gagne : " + rules.teams[won].join(" et ") + " sont arrivés" + when(done[last(won)]) +
    then(done.filter(x => !rules.teams[won].includes(x.name))) + ".";
}

// The journals' choice (player.html, admin.html): every line, or the wheel's and the random events'
// alone (Room.note's "wheel" and "event": spins, sabotages, kept items, tiles, the episode's events...).
const PLAY_KINDS = ["wheel", "event"];
function journalShown(entries, kind) {
  return kind === "play" ? entries.filter(e => PLAY_KINDS.includes(e.kind)) : entries;
}

// The room's log, newest first.
function logList(entries) {
  const list = Object.assign(document.createElement("ul"), { className: "log" });
  for (const e of entries.slice().reverse()) {
    const li = Object.assign(document.createElement("li"), { className: e.kind + (e.mate ? " mate" : "") });
    if (e.mate) li.appendChild(Object.assign(document.createElement("b"), { className: "ally", textContent: "Allié " + e.mate + " · " }));  // (player.html: a Soul-Link teammate's line)
    // (shortcut: some of the relay's texts start with an emoji, taken off here; drop this once server.py, strategy.py,
    // episodes.py and rules.py write them without.)
    const text = e.text.replace(/^(?:[\p{Extended_Pictographic}\u{FE0F}\u{200D}]+\s*)+/u, "");
    li.append(Object.assign(document.createElement("span"), { className: "when", textContent: new Date(e.at * 1000).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }) }),
              (e.ep ? " · ép. " + e.ep : "") + " · " + e.player + " · " + text);  // (ep: a player's history, Room.note)
    if (e.about) li.appendChild(Object.assign(document.createElement("small"), { className: "about", textContent: e.about }));
    list.appendChild(li);
  }
  return list;
}
