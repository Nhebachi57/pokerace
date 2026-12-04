"""What is under way for each player, always shown in a corner of their game (frontend/multiplayer.h,
DrawNow): what the relay does on its own and the games do not count down, the episode's events of
that kind, the player page's choices waiting, the shield and the Mirror, the mission...

The games count their timed effects down themselves (the wheel's, the events' that change their
rules); a game that comes back (a reconnection, or started again) gets those still under way again
for the time they have left (remember, resume), as it gets the episode's events (Episodes._event_send).

To a game: {"t": "now", "rows": "k:WORDS|k:WORDS|..."}, k "b" a bonus, "m" a malus, "i" to know,
sent when it changed and only to the games that say they draw it (their caps' "now")."""
from __future__ import annotations

import unicodedata

import bingo
import eggs
import episodes

# The episode's events the games do not count down (the relay's own, and those done again and
# again), as a bonus or a malus for the colour (the others: to know).
GOOD_EVENTS = {"regen", "blessed", "allsee"}
BAD_EVENTS = {"epidemic", "hardcore", "nosee", "cursed", "minefield"}
MAX_ROWS, MAX_ROW = 12, 60
PAGE = "SUR TA PAGE"


def text(words: str) -> str:
    """Words in the overlay's font (mp_net.cpp, FontText): capitals, digits, a few signs; no "|"."""
    words = unicodedata.normalize("NFKD", words).encode("ascii", "ignore").decode().upper().replace("P$", "ARGENT")
    return " ".join("".join(c if c.isalnum() or c in ":+-./<>!()" else " " for c in words).split())[:MAX_ROW]


def _without(hud: str, *prefixes: str) -> str:
    for prefix in prefixes:
        if hud.startswith(prefix):
            return hud[len(prefix):]
    return hud


def _mission(m: dict) -> str:
    if m["done"]:
        return "BINGO : LIGNE FAITE"
    return "BINGO : %d/%d CASES - UNE LIGNE A FAIRE" % (sum(bingo.ticked(m["cells"], m["got"])), bingo.CELLS)


def _events(room) -> list:
    out = [("b" if ev.id in GOOD_EVENTS else "m" if ev.id in BAD_EVENTS else "i", ev.hud)
           for ev in episodes.Episodes._events_on(room) if ev.relay or ev.repeat]
    if room.event_mad and room.event_draws >= 2 and room.event_ep == room.race.episode:  # (said at its 2nd draw only)
        out.append(("i", "EPISODE FOU : TOUT CHANGE TOUTES LES %d MIN" % room.rules.get("mad_minutes", episodes.DEFAULT_MAD_MINUTES)))
    return out


def _plays(room, name: str) -> list:
    plays, out = room.plays, []
    if plays.potato and plays.potato["holder"] == name:
        out.append(("m", "PATATE CHAUDE : PASSE-LA " + PAGE))
    if name in plays.chests:
        out.append(("b", "3 COFFRES A OUVRIR " + PAGE))
    if name in plays.legends:
        out.append(("b", "LEGENDAIRE A CHOISIR " + PAGE))
    for egg in plays.eggs.get(name, []):
        out.append(("b", "OEUF %s : %s" % (eggs.RARITIES[egg["rarity"]][1], "EQUIPE PLEINE" if egg.get("full") else "ECLOT DANS %d PAS" % egg["left"])))
    if plays.revenge and plays.revenge["by"] == name:
        out.append(("b", "VENGEANCE : CHOISIS UN MALUS " + PAGE))
    if plays.auction:
        out.append(("i", "ENCHERE : %s %s" % (plays.auction["prize"].get("label", ""), PAGE)))
    mission = plays.missions.get(name)
    if mission and mission.get("kind") == "bingo" and mission["episode"] == room.race.episode:
        out.append(("b" if mission["done"] else "i", _mission(mission)))
    on_me = sum(b["amount"] for n, b in plays.bounties.items() if b["target"] == name and n != name)
    if on_me:
        out.append(("m", "PRIME SUR TOI : %d ARGENT" % on_me))
    if name in plays.bounties:
        out.append(("i", "TA PRIME SUR %s : %d ARGENT" % (plays.bounties[name]["target"], plays.bounties[name]["amount"])))
    if name in plays.bets:
        out.append(("i", "TON PARI : %s (%d ARGENT)" % (plays.bets[name]["on"], plays.bets[name]["amount"])))
    spy = plays.spies.get(name)
    if spy and spy["until"] > room.race.elapsed():
        out.append(("b", "ESPION SUR " + spy["target"]))
    kept = [_without(it["effect"].get("hud", "") or it["label"], "BONUS : ", "BONUS ") for it in plays.inventory.get(name, [])]
    if kept:
        out.append(("b", "EN RESERVE : " + " / ".join(kept)))
    return out


def rows(room, name: str) -> list:
    """A player's rows, "k:WORDS" each (k: b, m or i), the most pressing first."""
    out = []
    for duel in room.duels:
        other = duel.against or duel.rival
        if duel.by == name:
            out.append(("i", "DUEL CONTRE " + other if other else "DUEL : DIS QUI TU DEFIES " + PAGE))
        elif other == name:
            out.append(("i", "DUEL CONTRE " + duel.by))
    out += _plays(room, name)
    if name in room.shields:
        out.append(("b", "BOUCLIER : PROCHAIN MALUS BLOQUE"))
    if name in room.mirrors:
        out.append(("b", "MIROIR : PROCHAIN MALUS RENVOYE"))
    vision, elapsed = room.vision.get(name, {}), room.race.elapsed()
    if vision.get("scout", 0) > elapsed:
        out.append(("b", "TU VOIS LES ADVERSAIRES (EPISODE)"))
    if vision.get("blind", 0) > elapsed:
        out.append(("m", "COEQUIPIER INVISIBLE (EPISODE)"))
    out += _events(room)
    return ["%s:%s" % (k, text(words)) for k, words in out if text(words)][:MAX_ROWS]


def messages(room) -> list:
    """Each game's rows, when they changed (the Hub's tick), to the games that draw them."""
    out = []
    for p in room.players.values():
        if not p.caps or "now" not in p.caps:
            continue
        line = "|".join(rows(room, p.name))
        if line != p.now:
            p.now = line
            out.append((p.id, {"t": "now", "rows": line}))
    return out


def remember(room, name: str, msg: dict) -> None:
    """A timed effect sent to a player's game (not an event's: those come again on their own), kept
    until it runs out, on the race's played time as the games count it."""
    now = room.race.elapsed()
    room.timed = [t for t in room.timed if t["until"] > now] + [
        {"id": msg["id"], "player": name, "until": now + msg["secs"],
         "msg": {k: v for k, v in msg.items() if k not in ("t", "id", "hud", "hint", "secs")}}]


def resume(hub, room, player) -> list:
    """What a game that comes back gets again: its timed effects still under way, for the time
    they have left (the same kind again replaces it in the game: mp_effects.h, StartConsole)."""
    now, out = room.race.elapsed(), []
    for t in room.timed:
        if t["player"] == player.name and t["until"] - now >= 1:
            out.append((player.id, {"t": "effect", "id": hub._next_effect, **t["msg"], "secs": int(t["until"] - now), "hud": ""}))
            hub._next_effect += 1
    return out
