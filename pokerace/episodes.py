"""PokeRace's random events: at an episode's start, the organiser's chance that one comes (the
mutator's "event_chance", in percent), then one of those its weights leave on ("event_weights":
each event's share, 0 for none), for every player at once and for the whole episode.

Some the relay does with what the games already do, for the episode's length (a timed effect that
lasts all of it, or one sent again every few minutes); some are its own (who sees whom, the wheel,
the tiles, the deaths); the others change the game's own rules (the trainers' levels, the
experience, the shops...): a game does them only once it says it can (its caps' kinds), so the
pages offer only what every game of the room does. An event goes to a game as an effect,
{"t": "effect", "kind": ..., "secs": the episode's time left, ...}, as the wheel's do
(frontend/mp_effects.h).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import race as race_mod

NUZLOCKE = ("nuzlocke", "nuzlocke_soullink")  # (rules.NUZLOCKE: rules.py imports this module)

MAX_WEIGHT = 10
REPEAT_SECONDS = 300  # (the Regeneration's healing, the Epidemic's poison: every 5 min of play)
# The games keep a timed effect 10 min at most (frontend/mp_effects.h, Start), less than an episode:
# these are sent again every few minutes with the time left, so that they last all of it.
REFRESHED_KINDS = {"noheal", "lock"}
REFRESH_SECONDS = 300

# The kinds a game does for an event that changes its rules (its caps' kinds say which), and what
# goes with them: a factor (the levels, the experience, the money, the prices, the catch rate, the
# encounters' rate), a mode (the wild Pokemon's species: rare, a type, any), a weather.
# ("noballs": not the Nuzlocke's "nocatch", one Pokemon's Balls refused, which the games already do.)
MOD_KINDS = {"trainerlv", "wildlv", "wildrate", "wildspecies", "shinyrate", "noballs", "nohealitems",
             "exp", "prize", "prices", "catchrate", "weather"}
TYPES = ("Normal", "Combat", "Vol", "Poison", "Sol", "Roche", "Insecte", "Spectre", "Acier",
         "Feu", "Eau", "Plante", "Électrik", "Psy", "Glace", "Dragon", "Ténèbres")
WEATHERS = (("rain", "la pluie", "PLUIE"), ("sun", "le soleil", "SOLEIL"), ("sand", "une tempête de sable", "TEMPETE DE SABLE"))


@dataclass(frozen=True)
class Event:
    id: str
    name: str      # for the pages
    info: str      # what it does, in a sentence (the pages, the log)
    hud: str       # the game's message (its font: capitals without accents, 40 at most)
    weight: float  # its default share
    effect: dict = field(default_factory=dict)  # what goes to every game for the episode ({}: none)
    needs: frozenset = frozenset()  # what every game must do (games.FEATURES: the room's "has")
    repeat: bool = False  # its effect again every REPEAT_SECONDS of play
    relay: bool = False   # the relay's own (it changes nothing the games do)


def _ev(id_, name, info, hud, weight, effect=None, needs=(), repeat=False, relay=False):
    return Event(id_, name, info, hud, weight, effect or {}, frozenset(needs), repeat, relay)


EVENTS = [
    # What the games already do, for the whole episode, or again and again.
    _ev("desert", "Désert médical", "Pas de soins au Centre Pokémon (ni chez ta mère) de tout l'épisode.",
        "EVENEMENT : DESERT MEDICAL", 2, {"kind": "noheal"}),
    _ev("regen", "Régénération", "Toutes les équipes sont soignées, puis encore toutes les 5 min de jeu.",
        "EVENEMENT : REGENERATION", 2, {"kind": "heal"}, repeat=True),
    _ev("epidemic", "Épidémie", "Toutes les équipes sont empoisonnées, puis encore toutes les 5 min de jeu.",
        "EVENEMENT : EPIDEMIE", 1, {"kind": "poison"}, repeat=True),
    _ev("night", "Nuit éternelle", "Il fait nuit dans tous les jeux pendant l'épisode : d'autres Pokémon sauvages, d'autres évolutions.",
        "EVENEMENT : NUIT ETERNELLE", 2, {"kind": "night"}),
    _ev("norun", "Défense de courir", "Le bouton B ne répond plus de tout l'épisode : impossible de courir (ni d'annuler).",
        "EVENEMENT : DEFENSE DE COURIR", 1, {"kind": "lock", "keys": 2}),
    # The relay's own.
    _ev("hardcore", "Hardcore", "Un Pokémon mis K.O. pendant l'épisode est mort pour de bon, même hors Nuzlocke.",
        "EVENEMENT : HARDCORE", 1, needs={"party"}, relay=True),
    _ev("allsee", "Grand jour", "Tout le monde se voit dans le jeu jusqu'au prochain épisode.",
        "EVENEMENT : TOUT LE MONDE SE VOIT", 2, needs={"peers"}, relay=True),
    _ev("nosee", "Nuit noire", "Personne ne voit plus personne dans le jeu jusqu'au prochain épisode, même ses coéquipiers.",
        "EVENEMENT : PERSONNE NE SE VOIT", 1, needs={"peers"}, relay=True),
    _ev("blessed", "Roue bénie", "Jusqu'au prochain épisode, la roue et les cases ne donnent que des bonus.",
        "EVENEMENT : ROUE BENIE", 2, relay=True),
    _ev("cursed", "Roue maudite", "Jusqu'au prochain épisode, la roue et les cases ne donnent que des malus.",
        "EVENEMENT : ROUE MAUDITE", 1, relay=True),
    # (The duels at the Wi-Fi Club: with two teams of two, a duel between two rivals brings their two
    # teammates' after it; with three sides or more, duels drawn between all the players at once.)
    _ev("brothers", "Duel fraternel", "Pendant l'épisode, quand deux adversaires se battent en duel, leurs deux coéquipiers doivent "
        "s'affronter aussi ; à trois camps ou plus, des duels tirés au sort entre tous les joueurs.",
        "EVENEMENT : DUEL FRATERNEL", 1, needs={"wifi", "badges", "money"}, relay=True),
    _ev("minefield", "Champ de mines", "Pendant l'épisode, les cases événements ne donnent que des malus (celles du rattrapage restent des bonus).",
        "EVENEMENT : CHAMP DE MINES", 1, needs={"map"}, relay=True),
    # (No Legendary offering: a legend comes only at a streak of missions' end, strategy.py.)
    # The wild Pokemon (the games' hooks on their encounters).
    _ev("wildup", "Sauvages costauds", "Les Pokémon sauvages ont 1,3 fois leur niveau pendant l'épisode.",
        "EVENEMENT : SAUVAGES NIVEAU X1.3", 2, {"kind": "wildlv", "factor": 1.3}),
    _ev("wilddown", "Nurserie", "Les Pokémon sauvages ont 0,7 fois leur niveau pendant l'épisode.",
        "EVENEMENT : SAUVAGES NIVEAU X0.7", 2, {"kind": "wildlv", "factor": 0.7}),
    _ev("nowild", "Herbes calmes", "Aucune rencontre sauvage de tout l'épisode, comme avec un Repousse sans fin.",
        "EVENEMENT : AUCUNE RENCONTRE", 1, {"kind": "wildrate", "factor": 0}),
    _ev("morewild", "Herbes folles", "Trois fois plus de rencontres sauvages pendant l'épisode.",
        "EVENEMENT : RENCONTRES X3", 1, {"kind": "wildrate", "factor": 3}),
    _ev("migration", "Migration", "Une rencontre sauvage sur cinq est un Pokémon rare pendant l'épisode.",
        "EVENEMENT : MIGRATION DE POKEMON RARES", 1, {"kind": "wildspecies", "mode": "rare", "every": 5}),
    _ev("monotype", "Monotype", "Seuls des Pokémon sauvages d'un type tiré au hasard apparaissent pendant l'épisode.",
        "EVENEMENT : MONOTYPE", 1, {"kind": "wildspecies", "mode": "type"}),
    _ev("wildchaos", "Chaos sauvage", "Chaque Pokémon sauvage est une espèce tirée au hasard pendant l'épisode.",
        "EVENEMENT : CHAOS SAUVAGE", 1, {"kind": "wildspecies", "mode": "any"}),
    # (In a Nuzlocke, one shiny a zone may be caught all the same: rules.Tracker.encounter.)
    _ev("shinyseason", "Saison chromatique", "Un Pokémon sauvage sur vingt est chromatique pendant l'épisode (en Nuzlocke, un seul capturable par zone).",
        "EVENEMENT : SAISON CHROMATIQUE", 0.5, {"kind": "shinyrate", "every": 20}),
    _ev("nocatch", "Captures interdites", "Les Poké Balls sont refusées en combat de tout l'épisode.",
        "EVENEMENT : CAPTURES INTERDITES", 1, {"kind": "noballs"}),
    _ev("nohealitems", "Pharmacie fermée", "Potions, baies (même celles que tiennent tes Pokémon), Rappels et autres soins du sac sont inutilisables en combat pendant l'épisode (hors combat, ils marchent).",
        "EVENEMENT : PHARMACIE FERMEE", 1, {"kind": "nohealitems"}),
    # The game's own rules (new hooks in each game).
    _ev("trainerup", "Dresseurs survoltés", "Les Pokémon des dresseurs ont 1,2 fois leur niveau pendant l'épisode.",
        "EVENEMENT : DRESSEURS NIVEAU X1.2", 2, {"kind": "trainerlv", "factor": 1.2}),
    _ev("trainerdown", "Dresseurs fatigués", "Les Pokémon des dresseurs ont 0,8 fois leur niveau pendant l'épisode.",
        "EVENEMENT : DRESSEURS NIVEAU X0.8", 2, {"kind": "trainerlv", "factor": 0.8}),
    _ev("leaders", "Champions en colère", "Les Pokémon des Champions d'Arène et du Conseil 4 ont 1,3 fois leur niveau pendant l'épisode.",
        "EVENEMENT : CHAMPIONS NIVEAU X1.3", 1, {"kind": "trainerlv", "factor": 1.3, "leaders": 1}),
    # (Its id from when it doubled: the rooms' weights keep it.)
    _ev("doubleexp", "Bonus d'EXP", "Les Pokémon gagnent 1,4 fois plus d'expérience pendant l'épisode.",
        "EVENEMENT : EXPERIENCE X1.4", 2, {"kind": "exp", "factor": 1.4}),
    _ev("prizeup", "Prime de victoire", "L'argent gagné contre les dresseurs est doublé pendant l'épisode.",
        "EVENEMENT : ARGENT DES DRESSEURS X2", 2, {"kind": "prize", "factor": 2}),
    _ev("noprize", "Bénévolat", "Aucun argent gagné contre les dresseurs de tout l'épisode.",
        "EVENEMENT : PAS D ARGENT DES DRESSEURS", 1, {"kind": "prize", "factor": 0}),
    _ev("inflation", "Inflation", "Les prix des boutiques sont doublés pendant l'épisode.",
        "EVENEMENT : PRIX X2", 1, {"kind": "prices", "factor": 2}),
    _ev("sales", "Soldes", "Les prix des boutiques sont divisés par deux pendant l'épisode.",
        "EVENEMENT : SOLDES PRIX /2", 1, {"kind": "prices", "factor": 0.5}),
    _ev("rustyballs", "Balls rouillées", "Le taux de capture est divisé par deux pendant l'épisode.",
        "EVENEMENT : CAPTURES /2", 1, {"kind": "catchrate", "factor": 0.5}),
    _ev("easycatch", "Captures faciles", "Le taux de capture est doublé pendant l'épisode.",
        "EVENEMENT : CAPTURES X2", 1, {"kind": "catchrate", "factor": 2}),
    _ev("weather", "Météo", "La même météo tirée au hasard (pluie, soleil ou tempête de sable) dans tous les combats de l'épisode.",
        "EVENEMENT : METEO", 1, {"kind": "weather"}),
]
BY_ID = {e.id: e for e in EVENTS}
# (Off from 21 to 25 November 2026, then back as before at the player's word: the randomized games'
# trainers 15 % lower and the new bonuses make the race easier enough. 30 % of the episodes kept.)
DEFAULT_CHANCE = 30
DEFAULT_WEIGHTS = {e.id: e.weight for e in EVENTS}
# The two super-events, each with its own chance an episode (both may come): the Mad episode draws a
# new event every few minutes in place of the last, and says so only from the second of its own
# episode; the Bipolar episode has BIPOLAR_COUNT events at once. Both: that many, all changing.
DEFAULT_MAD_CHANCE, DEFAULT_BIPOLAR_CHANCE, DEFAULT_MAD_MINUTES = 10, 10, 2
MAX_MAD_MINUTES = 30
BIPOLAR_COUNT = 4
# Events that undo each other, or leave one another nothing to do, never together (nor two of the
# same kind: two trainer levels): the Blessed wheel's bonus tiles and the Minefield's malus ones, the
# healing and the poison every 5 minutes, and no catching with what is about catching.
CLASHES = ({"allsee", "nosee"}, {"blessed", "cursed"}, {"blessed", "minefield"}, {"regen", "epidemic"},
           {"nocatch", "rustyballs"}, {"nocatch", "easycatch"}, {"nocatch", "shinyseason"}, {"nocatch", "migration"})


def _number(body: dict, key: str, default, lo, hi, what: str):
    value = body.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
        raise ValueError(what)
    return value


def check_rules(body: dict) -> dict:
    """The mutator's chances and weights, checked (ValueError says what is wrong): an organiser's page
    of before sends none of them (the defaults), an event it does not know keeps its default, and one
    no longer here (a room's rules kept from before) is dropped."""
    out = {"event_chance": _number(body, "event_chance", DEFAULT_CHANCE, 0, 100, "the random events' chance goes from 0 to 100 %"),
           "mad_chance": _number(body, "mad_chance", DEFAULT_MAD_CHANCE, 0, 100, "the Mad episode's chance goes from 0 to 100 %"),
           "bipolar_chance": _number(body, "bipolar_chance", DEFAULT_BIPOLAR_CHANCE, 0, 100,
                                     "the Bipolar episode's chance goes from 0 to 100 %"),
           "mad_minutes": _number(body, "mad_minutes", DEFAULT_MAD_MINUTES, 1, MAX_MAD_MINUTES,
                                  "the Mad episode changes its event every 1 to %d minutes" % MAX_MAD_MINUTES)}
    weights = body.get("event_weights", {})
    if not isinstance(weights, dict):
        raise ValueError("the random events' weights: {event: weight}")
    weights = {k: v for k, v in weights.items() if k in BY_ID}
    if not all(not isinstance(v, bool) and isinstance(v, (int, float)) and 0 <= v <= MAX_WEIGHT for v in weights.values()):
        raise ValueError("each random event's weight goes from 0 to %d" % MAX_WEIGHT)
    return {**out, "event_weights": {**DEFAULT_WEIGHTS, **weights}}


def public() -> list:
    """The events, for the organiser's page."""
    return [{"id": e.id, "name": e.name, "info": e.info, "weight": e.weight,
             "game": bool(e.effect) and e.effect["kind"] in MOD_KINDS} for e in EVENTS]


def clash(a: Event, b: Event) -> bool:
    """Two events that cannot be on together."""
    kind = a.effect.get("kind")
    return a.id == b.id or (kind is not None and kind == b.effect.get("kind")) or any({a.id, b.id} == c for c in CLASHES)


class Episodes:
    """The Hub's random events (server.Hub), in its rooms: `event_list` (those on now, each
    {"id", "effect": what goes to the games, its draws made}), `event_ep` (the episode they are for),
    `event_mad` and `event_bipolar` (the super-events), `event_draws` (how many draws the episode
    made), `event_seen` (the events drawn in this race: none comes again before all have come),
    `event_change` (the played time of the Mad episode's next change), `event_next` (of the next
    repeat)."""

    @staticmethod
    def _events_on(room) -> list:
        """The room's events while they last: their episode, until the next one starts (its wheel too)."""
        return [BY_ID[e["id"]] for e in room.event_list if e["id"] in BY_ID] if room.event_ep == room.race.episode else []

    def _event_off(self, room, ev: Event) -> str:
        """Why an event cannot come in a room ("" when it can): a game of the room that does not do it,
        or rules that leave it nothing to do. In French, for the organiser's page."""
        if not ev.needs <= self._has(room):
            return "un jeu de la salle ne sait pas le faire"
        if ev.id == "allsee" and room.rules["visibility"] == "all":
            return "tout le monde se voit déjà (Mutateur)"
        if ev.id == "minefield" and not room.rules["events"]:
            return "les cases événements sont coupées (Mutateur)"
        if ev.id == "hardcore" and room.rules["mode"] in NUZLOCKE:
            return "en Nuzlocke, un Pokémon K.O. est déjà mort"
        if ev.id == "nocatch" and room.rules["mode"] in NUZLOCKE:
            return "en Nuzlocke, la capture de chaque zone est la règle même"
        if ev.id == "nowild" and room.rules["mode"] in NUZLOCKE:
            return "en Nuzlocke, une zone traversée sans rencontre perdrait sa capture"
        if ev.id == "brothers" and not self._brothers_way(room):
            return "il faut deux équipes de deux, ou au moins trois camps"
        kind = ev.effect.get("kind")
        if not kind:
            return ""
        if not room.players:
            # (No game here yet: as this repository's build of the room's pair does, or of any pair.)
            import games
            fams = [games.family(room.game)] if room.game else list(games.FAMILIES.values())
            if not any(f and kind in f.kinds for f in fams):
                return "pas encore dans les jeux (à faire dans le jeu)" if kind in MOD_KINDS else "ce jeu ne sait pas le faire"
            return ""
        if not all(kind in (p.caps if p.caps is not None else self._legacy_kinds()) for p in room.players.values()):
            return "pas encore dans les jeux de la salle (à faire dans le jeu)" if kind in MOD_KINDS else "un jeu de la salle ne sait pas le faire (à mettre à jour ?)"
        return ""

    def _event_possible(self, room, ev: Event) -> bool:
        """Whether every game of the room does an event (and the rules leave it something to do)."""
        return not self._event_off(room, ev)

    @staticmethod
    def _legacy_kinds() -> set:
        import effects as fx  # (a game of before: the effects its build did)
        return fx.LEGACY_KINDS

    def events_possible(self, room) -> list:
        """The ids of the events the room's games all do."""
        return [e.id for e in EVENTS if self._event_possible(room, e)]

    def events_off(self, room) -> dict:
        """The events that cannot come in a room, and why (the organiser's page)."""
        return {e.id: why for e in EVENTS for why in [self._event_off(room, e)] if why}

    def _chance(self, room, key: str, default) -> bool:
        chance = room.rules.get(key, default)
        return bool(chance) and self.rng.random() * 100 < chance

    def _roll_event(self, room) -> list:
        """A new episode: maybe its events (the Bipolar episode's several, the Mad one's first, or one
        by the mutator's chance), announced to every game, in the log and on the pages."""
        room.event_list, room.event_ep, room.event_draws = [], room.race.episode, 0
        room.event_mad = self._chance(room, "mad_chance", DEFAULT_MAD_CHANCE)
        room.event_bipolar = self._chance(room, "bipolar_chance", DEFAULT_BIPOLAR_CHANCE)
        if not (room.event_mad or room.event_bipolar) and not self._chance(room, "event_chance", DEFAULT_CHANCE):
            return []
        out = []
        if room.event_bipolar:
            room.note(EVERYONE, "🎭 Épisode bipolaire : %d événements en même temps pendant tout l'épisode" % BIPOLAR_COUNT, "event")
            for p in room.players.values():
                out += self._effects(p, {"kind": "note", "hud": "EPISODE BIPOLAIRE !", "hint": "%d EVENEMENTS EN MEME TEMPS" % BIPOLAR_COUNT})
        return out + self._draw_events(room)

    def _pick(self, room, picked: list):
        """One event by its weight among those the room's games do, none drawn yet in this race (all
        of them again once they all have been), none undoing one already picked; None if none can."""
        weights = room.rules.get("event_weights", DEFAULT_WEIGHTS)
        pool = [(e, weights.get(e.id, e.weight)) for e in EVENTS if self._event_possible(room, e)]
        pool = [(e, w) for e, w in pool if w > 0 and not any(clash(e, p) for p in picked)]
        fresh = [(e, w) for e, w in pool if e.id not in room.event_seen]
        if not fresh and pool:
            room.event_seen = {p.id for p in picked}  # (all of them have come: they all may again)
            fresh = [(e, w) for e, w in pool if e.id not in room.event_seen]
        if not fresh:
            return None
        pick, chosen = self.rng.random() * sum(w for _, w in fresh), fresh[-1][0]
        for e, w in fresh:
            pick -= w
            if pick < 0:
                chosen = e
                break
        room.event_seen.add(chosen.id)
        return chosen

    def _draw_events(self, room) -> list:
        """The episode's events drawn (again, for the Mad episode: the last ones go), announced."""
        picked = []
        for _ in range(BIPOLAR_COUNT if room.event_bipolar else 1):
            ev = self._pick(room, picked)
            if ev is None:
                break
            picked.append(ev)
        room.event_list = [{"id": e.id, "effect": self._event_draws(e)} for e in picked]
        room.event_draws += 1
        minutes = room.rules.get("mad_minutes", DEFAULT_MAD_MINUTES)
        room.event_next = room.race.elapsed() + REPEAT_SECONDS
        room.event_refresh = room.race.elapsed() + REFRESH_SECONDS
        room.event_change = room.race.elapsed() + 60 * minutes
        out = []
        if room.event_mad and room.event_draws == 2:
            # (The Mad episode says what it is only from the second draw of its own episode.)
            room.note(EVERYONE, "🌀 Épisode fou : de nouveaux événements toutes les %s min jusqu'à la fin de l'épisode" % minutes, "event")
            for p in room.players.values():
                out += self._effects(p, {"kind": "note", "hud": "EPISODE FOU !", "hint": "TOUT CHANGE TOUTES LES %s MIN" % minutes})
        for e in room.event_list:
            ev = BY_ID[e["id"]]
            room.note(EVERYONE, "🎲 Événement de l'épisode %d : %s. %s" % (room.race.episode, self._event_label(ev, e["effect"]), ev.info),
                      "event", ev.info)
        for p in room.players.values():
            out += self._event_send(room, p, announce=True)
        return out

    def _event_draws(self, ev: Event) -> dict:
        """An event's effect with what it draws once for everyone: the type, the weather."""
        effect = dict(ev.effect)
        if effect.get("mode") == "type":
            effect["type"] = self.rng.randrange(len(TYPES))
        if effect.get("kind") == "weather":
            effect["weather"] = self.rng.choice(WEATHERS)[0]
        return effect

    @staticmethod
    def _event_label(ev: Event, effect: dict) -> str:
        if "type" in effect:
            return "%s (type %s)" % (ev.name, TYPES[effect["type"]])
        if "weather" in effect:
            return "%s (%s)" % (ev.name, next(w[1] for w in WEATHERS if w[0] == effect["weather"]))
        return ev.name

    @staticmethod
    def _event_secs(room) -> int:
        """How long an event's effect lasts in the games from now: the episode's time left, or to the
        Mad episode's next change (its game effects end by themselves as the next ones come)."""
        left = room.race.left()
        if room.event_mad:
            left = min(left, room.event_change - room.race.elapsed())
        return max(1, round(left))

    def _event_send(self, room, player, announce: bool = False, only: str | None = None) -> list:
        """What a player's game gets of the room's events (`only` that one): the announcements (at
        their draw), and their effects for the time they last (a game that joins in the middle gets
        them too)."""
        if room.event_ep != room.race.episode or room.race.state not in (race_mod.RUNNING, race_mod.PAUSED):
            return []
        out = []
        for e in room.event_list:
            ev = BY_ID.get(e["id"])
            if ev is None or (only is not None and e["id"] != only):
                continue
            if announce:
                note = self._effects(player, {"kind": "note", "hud": ev.hud, "hint": "" if room.event_mad else "TOUT L EPISODE",
                                              "src": "EVENEMENT AU HASARD, POUR TOUS"})
                # (Its effect has the same words: only that one's doing in the log, beside the event's own line.)
                self._quiet.update(m["id"] for _, m in note if m["t"] == "effect")
                out += note
            if ev.id == "brothers" and announce and self._brothers_way(room) == "draw" \
                    and player is next(iter(room.players.values()), None):
                out += self._brothers_draw(room)  # (once, with the first player's announcement: duels for all)
            if e["effect"]:
                effect = {**e["effect"], "secs": self._event_secs(room), "hud": ev.hud, "event": ev.id}
                if "weather" in effect:
                    effect["hint"] = "METEO : " + next(w[2] for w in WEATHERS if w[0] == effect["weather"])
                out += self._effects(player, effect)
        return out

    def force_event(self, room_code, event_id) -> list:
        """The organiser's event, now, in the episode under way: added to its events, in place of
        those it cannot be on with (episodes.clash); counted as drawn. Returns what to send."""
        room = self._existing(room_code)
        ev = BY_ID.get(event_id) if isinstance(event_id, str) else None
        if ev is None:
            raise race_mod.RaceError("no such random event")
        why = self._event_off(room, ev)
        if why:
            raise race_mod.RaceError("impossible ici : " + why)
        if room.race.state not in (race_mod.RUNNING, race_mod.PAUSED):
            raise race_mod.RaceError("lance l'épisode d'abord")
        if room.event_ep != room.race.episode or not room.event_list:
            # (The episode had none, even when its draw found none: its first, as one drawn, its
            # clocks from now, not an earlier episode's.)
            room.event_list, room.event_ep, room.event_draws = [], room.race.episode, 1
            room.event_mad = room.event_bipolar = False
            room.event_next = room.race.elapsed() + REPEAT_SECONDS
            room.event_refresh = room.race.elapsed() + REFRESH_SECONDS
            room.event_change = room.race.elapsed() + 60 * room.rules.get("mad_minutes", DEFAULT_MAD_MINUTES)
        room.event_list = [e for e in room.event_list if e["id"] in BY_ID and not clash(BY_ID[e["id"]], ev)]
        room.event_list.append({"id": ev.id, "effect": self._event_draws(ev)})
        room.event_seen.add(ev.id)
        room.note(EVERYONE, "🎲 Événement déclenché par l'organisation : %s. %s" % (self._event_label(ev, room.event_list[-1]["effect"]), ev.info),
                  "event", ev.info)
        out = []
        for p in room.players.values():
            out += self._event_send(room, p, announce=True, only=ev.id)
        return out

    def stop_event(self, room, event_id) -> list:
        """The organiser takes back an event of the episode under way: out of its events, and each
        game's effect of it stopped, sent again for 1 second (the shortest a game keeps one), then
        another event's of the same kind again. Returns what to send."""
        on = room.event_list if room.event_ep == room.race.episode else []
        found = next((e for e in on if e["id"] == event_id), None)
        if found is None:
            raise race_mod.RaceError("no such event under way")
        room.event_list = [e for e in room.event_list if e is not found]
        ev = BY_ID[found["id"]]
        room.note(EVERYONE, "🎲 Événement retiré par l'organisation : %s" % self._event_label(ev, found["effect"]), "event")
        kind, out = found["effect"].get("kind"), []
        if not kind or ev.repeat:
            return out  # (the relay's own, or one that heals or poisons again and again: no more of it)
        for p in room.players.values():
            out += self._effects(p, {**found["effect"], "secs": 1, "hud": "", "event": ev.id})
            for other in room.event_list:
                if other["effect"].get("kind") == kind:
                    out += self._event_send(room, p, only=other["id"])
        return out

    def _brothers_way(self, room) -> str:
        """How the Brothers' duel goes in a room: "pairs" (two teams of two: the teammates of two who
        duel duel too), "draw" (three sides or more: duels drawn for all), or "" (it cannot)."""
        import rules as rules_mod
        names = [p.name for p in room.players.values()] or sum(room.rules["teams"].values(), [])
        sides = rules_mod.sides(room.rules, names)
        if len(sides) >= 3:
            return "draw"
        if len(sides) == 2 and room.rules["format"] == "2v2" and all(len(s) == 2 for s in sides):
            return "pairs"
        return ""

    def _brothers_after(self, room, by, against, duel=None) -> list:
        """A duel has started, or is set for the episode's end: during the Brothers' duel with two
        teams of two, the duel of the two duellists' teammates, next (the organiser starts it once
        this one is over; at the episode's end, it starts by itself). One it imposed brings no other."""
        import duels
        import rules as rules_mod
        if not self._event_on(room, "brothers") or self._brothers_way(room) != "pairs" or (duel is not None and duel.why):
            return []
        mates = [rules_mod.teammate(room.rules, p.name) for p in (by, against)]
        here = {p.name for p in room.players.values()}
        if None in mates or not set(mates) <= here or mates[0] == mates[1] or {by.name, against.name} == set(mates):
            return []
        if any({d.by, d.rival or d.against} == set(mates) for d in room.duels):
            return []  # (theirs is on its way already)
        room.duels.append(duels.Duel(self._next_duel, mates[0], rival=mates[1], why="Duel fraternel", later=duel is not None and duel.later))
        self._next_duel += 1
        room.note(EVERYONE, "⚔ Duel fraternel : %s contre %s, après le duel de leurs coéquipiers" % tuple(mates), "event")
        out = []
        for p in room.players.values():
            if p.name in mates:
                other = mates[1] if p.name == mates[0] else mates[0]
                out += self._effects(p, {"kind": "note", "hud": "DUEL FRATERNEL CONTRE " + other, "hint": "APRES CELUI DE TON COEQUIPIER"})
        return out

    def _brothers_draw(self, room) -> list:
        """The Brothers' duel with three sides or more: the players drawn in pairs of rivals (never two
        teammates), each pair a duel for the organiser to start, one after the other."""
        import duels
        import rules as rules_mod
        left = [p for p in room.players.values() if duels.ready(p.state.get("badges"))]
        self.rng.shuffle(left)
        pairs = []
        while len(left) >= 2:
            a = left.pop(0)
            b = next((q for q in left if rules_mod.teammate(room.rules, a.name) != q.name), None)
            if b is None:
                continue
            left.remove(b)
            pairs.append((a, b))
        out = []
        for a, b in pairs:
            room.duels.append(duels.Duel(self._next_duel, a.name, rival=b.name, why="Duel fraternel"))
            self._next_duel += 1
            for me, other in ((a, b), (b, a)):
                out += self._effects(me, {"kind": "note", "hud": "DUEL FRATERNEL CONTRE " + other.name, "hint": "L ORGANISATION LE LANCE"})
        room.note(EVERYONE, "⚔ Duel fraternel : " + (", ".join("%s contre %s" % (a.name, b.name) for a, b in pairs)
                                                    or "personne n'a encore de badge pour un duel"), "event")
        return out

    def _event_tick(self, room) -> list:
        """As the episode is played: the Mad episode's changes, and the repeats (Regeneration, Epidemic)."""
        if room.event_ep != room.race.episode or room.race.state != race_mod.RUNNING or not room.event_list:
            return []
        if room.event_mad and room.race.elapsed() >= room.event_change and room.race.left() > 1:
            return self._draw_events(room)
        out = []
        if room.race.elapsed() >= room.event_refresh:
            room.event_refresh += REFRESH_SECONDS
            for e in room.event_list:
                if e["effect"].get("kind") in REFRESHED_KINDS and e["id"] in BY_ID:
                    for p in room.players.values():
                        out += self._effects(p, {**e["effect"], "secs": self._event_secs(room), "hud": "", "event": e["id"]})
        repeats = [(BY_ID[e["id"]], e) for e in room.event_list if e["id"] in BY_ID and BY_ID[e["id"]].repeat]
        if not repeats or room.race.elapsed() < room.event_next:
            return out
        room.event_next += REPEAT_SECONDS
        for ev, e in repeats:
            room.note(EVERYONE, "🎲 %s : encore une fois" % ev.name, "event")
            for p in room.players.values():
                out += self._effects(p, {**e["effect"], "hud": ev.hud})
        return out

    def _event_on(self, room, event_id: str) -> bool:
        return any(e.id == event_id for e in self._events_on(room))

    def _event_odds(self, room, odds: list) -> list:
        """The wheel's odds as the room's events leave them (the Blessed and Cursed wheels)."""
        import effects as fx
        if not (self._event_on(room, "blessed") or self._event_on(room, "cursed")):
            return odds
        want = self._event_on(room, "blessed")
        kept = [w if fx.SLOTS[i][0] == want else 0 for i, w in enumerate(odds)]
        return kept if any(kept) else odds

    def _event_tile_odds(self, room, odds: list) -> list:
        """An event tile's odds during the Minefield: its maluses only."""
        import effects as fx
        if not self._event_on(room, "minefield"):
            return odds
        kept = [0 if fx.SLOTS[i][0] else w for i, w in enumerate(odds)]
        return kept if any(kept) else odds

    def _event_rules(self, room) -> dict:
        """The rules the tracker goes by (the Hardcore's deaths for good)."""
        return {**room.rules, "hardcore": True} if self._event_on(room, "hardcore") else room.rules

    @staticmethod
    def _event_sees(room):
        """Who sees whom as the room's events have it: True (everyone), False (no one), None (the rules)."""
        ids = {e.id for e in Episodes._events_on(room)}
        return False if "nosee" in ids else True if "allsee" in ids else None

    def event_public(self, room) -> dict | None:
        """The room's events, for the pages (the Mad episode once it has said so)."""
        on = [e for e in room.event_list if e["id"] in BY_ID] if room.event_ep == room.race.episode else []
        if not on:
            return None
        said = bool(room.event_mad and room.event_draws >= 2)
        return {"events": [{"id": e["id"], "name": self._event_label(BY_ID[e["id"]], e["effect"]), "info": BY_ID[e["id"]].info}
                           for e in on],
                "mad": said, "bipolar": bool(room.event_bipolar),
                "change_in": max(0, round(room.event_change - room.race.elapsed())) if said else None,
                # (The organiser's alone, before the Mad episode says what it is: server.py takes it out for the others.)
                "organiser": {"mad": bool(room.event_mad), "change_in": max(0, round(room.event_change - room.race.elapsed()))}
                             if room.event_mad else None}


EVERYONE = "Tous"  # (who a log line is about when it is about every player: server.Room.note)
