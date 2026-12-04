"""PokeRace's eggs (asked on 21 November 2026). The wheel's Œuf slot gives an egg, and so do the
event tiles, the catch-up tiles and the missions, which draw from the wheel's slots. Its rarity is
drawn at the player's tier (the further on, the rarer), its Pokemon at once (said only when it
hatches). The relay counts the player's steps (Strategy._bingo_moved's) and, once the egg's are
walked, gives its Pokemon to their game at their best Pokemon's level, as it did a streak's legend
(the game's caps' "givemon"). A streak of missions' legend comes in the rarest egg, its species
chosen on the player's page (Strategy._take_legend). In a Soul-Link 2v2 the teammate gets an egg of
the same rarity, and the two Pokemon hatched are linked, each knocked out until the other is out
(rules.Tracker.gifts: no zone's encounter, no catch, their own link)."""
from __future__ import annotations

import games
import rules as rules_mod
from strategy import overlay

# Each rarity: its name on the pages, in the games' font, and the steps that hatch it.
RARITIES = (("commun", "COMMUN", 300), ("peu commun", "PEU COMMUN", 600), ("rare", "RARE", 1000),
            ("épique", "EPIQUE", 1500), ("légendaire", "LEGENDAIRE", 2500))
LEGENDARY = len(RARITIES) - 1  # (a streak of missions' only: never drawn)
# The rarity's weights, commun to épique, by the player's tier (effects.tier: their badges).
ODDS = ((60, 30, 10, 0), (40, 40, 18, 2), (25, 40, 28, 7), (15, 35, 35, 15), (10, 30, 40, 20))
# Their Pokemon by national number, each game's own Pokedex only (games.top_species: after Genesect,
# a Black 2 hack's later generations).
POOLS = (
    # commun: ordinary first stages
    (16, 19, 21, 23, 27, 29, 32, 41, 43, 46, 48, 50, 52, 54, 56, 60, 69, 72, 74, 77, 79, 81, 84, 86, 88,
     90, 96, 98, 100, 102, 109, 116, 118, 120, 161, 163, 165, 167, 170, 177, 187, 191, 194, 204, 209,
     216, 218, 220, 223, 231, 261, 263, 265, 270, 273, 276, 278, 283, 285, 293, 296, 300, 309, 316, 322,
     325, 339, 341, 343, 396, 399, 401, 415, 418, 420, 422, 431, 434, 504, 506, 509, 519, 522, 524, 527,
     535, 540, 543, 546, 548, 550, 554, 557, 562, 568, 572, 580, 585, 588, 590, 592, 616,
     659, 661, 664, 667, 669, 672, 674, 677, 679, 682, 684, 686, 688, 690, 692, 694, 731, 734, 736, 739,
     742, 744, 747, 749, 751, 753, 755, 757, 759, 761, 767, 769, 819, 821, 824, 827, 829, 831, 833, 835,
     837, 840, 843, 848, 850, 852, 854, 856, 859, 915, 917, 919, 921, 924, 926, 928, 932, 935, 938, 940,
     942, 944, 946, 948, 951, 953, 955, 957, 960, 963, 965, 971),
    # peu commun: first stages of strong lines, and strong ones alone
    (37, 58, 63, 66, 92, 95, 104, 111, 123, 127, 129, 133, 138, 140, 175, 179, 183, 198, 200, 207, 215,
     227, 228, 239, 240, 280, 287, 304, 318, 328, 333, 345, 347, 349, 355, 359, 361, 363, 403, 408, 410,
     425, 436, 447, 449, 451, 453, 459, 529, 532, 551, 559, 564, 566, 570, 574, 577, 595, 597, 599, 602,
     607, 610, 613, 619, 622, 624, 627, 629,
     696, 698, 701, 702, 703, 707, 708, 710, 712, 714, 741, 746, 764, 765, 766, 771, 774, 775, 776, 777,
     778, 779, 780, 781, 845, 846, 868, 870, 871, 872, 874, 875, 876, 877, 878, 967, 968, 969, 973, 974,
     976, 977, 978),
    # rare: the generations' starters
    games.STARTERS,
    # épique: the pseudo-legends' first stages (Minidraco, Embrylex, Draby, Terhal, Griknot, Solochi,
    # Mucuscule, Bébécaille, Fantyrm, Frigodo)
    (147, 246, 371, 374, 443, 633, 704, 782, 885, 996),
)


class Eggs:
    """The Hub's eggs (server.Hub), kept in its rooms' plays (strategy.Plays.eggs)."""

    def _lay_eggs(self, room, player, effect: dict) -> list:
        """The wheel's egg (Hub._effects): its `count` eggs, each of a rarity drawn at its `tier`;
        in a Soul-Link 2v2, one of each rarity for the teammate too, even away."""
        odds = ODDS[min(effect.get("tier") or 0, len(ODDS) - 1)]
        mate = rules_mod.teammate(room.rules, player.name) if room.rules["mode"] in rules_mod.SOULLINK else None
        out = []
        for _ in range(max(1, effect.get("count", 1))):
            rarity = self.rng.choices(range(LEGENDARY), odds)[0]
            pair = "egg%d" % room.plays.next_id  # (the two Pokemon of a Soul-Link's pair of eggs: linked, rules.Mon.gift)
            room.plays.next_id += 1
            out += self._new_egg(room, player.name, rarity, None, effect.get("src", ""), pair=pair, mate=mate)
            if mate:
                out += self._new_egg(room, mate, rarity, None, "SOUL-LINK", "lien d'âme avec " + player.name, pair, player.name)
        return out

    def _new_egg(self, room, name: str, rarity: int, species: int | None, src: str = "", why: str = "", pair: str = "",
                 mate: str | None = None) -> list:
        """An egg for a player, its Pokemon drawn now unless chosen (`species`), and the words to
        their game if it is there (`mate`: the teammate whose egg is laid with it). A legendary one
        has no `pair`: it goes with the teammate's legend."""
        if species is None:
            # (An absent teammate's: as a player of the room says, all on the same game.)
            p = next((p for p in room.players.values() if p.name == name), None)
            said = p.species if p else next((o.species for o in room.players.values() if o.species), None)
            top = games.top_species(p.game if p else room.game, said)
            species = self.rng.choice([s for s in POOLS[rarity] if s <= top])
        label, big, steps = RARITIES[rarity]
        room.plays.eggs.setdefault(name, []).append({"rarity": rarity, "species": species, "left": steps, "pair": pair})
        room.note(name, "🥚 %s reçoit un œuf %s%s : il éclot dans %d pas" % (name, label, " (%s)" % why if why else "", steps), "wheel")
        hint = "ECLOT DANS %d PAS" % steps + (overlay(", LIE A L OEUF DE " + mate) if mate else "")
        return [m for p in room.players.values() if p.name == name
                for m in self._effects(p, {"kind": "note", "hud": "BONUS : OEUF " + big, "hint": hint, "src": src})]

    def _legend_egg(self, room, player, species: int) -> list:
        """A streak of missions' legend, chosen on the player's page (Strategy._take_legend), in the
        rarest egg."""
        return self._new_egg(room, player.name, LEGENDARY, species, "SERIE DE MISSIONS")

    @staticmethod
    def _walk_eggs(room, name: str, steps: int) -> None:
        """A player's steps (Strategy._bingo_moved, while an episode runs), off their eggs'."""
        for egg in room.plays.eggs.get(name, []):
            egg["left"] = max(0, egg["left"] - steps)

    def _hatch(self, room, player) -> list:
        """The player's eggs whose steps are walked, given to their game at their best Pokemon's
        level; a game that cannot give one (Strategy.can_give_legend) keeps them ready."""
        eggs = room.plays.eggs.get(player.name, [])
        ready = [e for e in eggs if e["left"] <= 0]
        if not ready or not self.can_give_legend(player):
            return []
        if len(player.party) >= 6:
            # (Kept here, saved with the room, till a slot is free: a gift waiting in the game alone
            # would be lost if it closed. Said once.)
            out = []
            for egg in ready:
                if not egg.get("full"):
                    egg["full"] = True
                    room.note(player.name, "🥚 L'œuf %s de %s est prêt : équipe pleine, il attend une place" % (RARITIES[egg["rarity"]][0], player.name), "wheel")
                    out += self._effects(player, {"kind": "note", "hud": "OEUF %s PRET : EQUIPE PLEINE" % RARITIES[egg["rarity"]][1],
                                                  "hint": "LIBERE UNE PLACE POUR QU IL ECLOSE"})
            return out
        level = max(1, min(100, max([m[1] for m in player.party if not m[5]], default=5)))
        out = []
        for egg in ready:
            eggs.remove(egg)
            species, (label, big, _) = egg["species"], RARITIES[egg["rarity"]]
            name = rules_mod.species_name(species)
            # (Its own: no zone, no catch; a legend's linked as a streak's always was.)
            room.tracker.gifts.setdefault(player.name, []).append([species, egg["pair"]] if egg["pair"] else species)
            room.note(player.name, "🐣 L'œuf %s de %s éclot : %s, niveau %d" % (label, player.name, name, level), "wheel")
            hint, mate = "SORTI DE TON OEUF " + big, self._egg_mate(room, player.name, egg["pair"])
            theirs = mate and self._hatched(room, mate, egg["pair"])
            if mate:  # (a Soul-Link's pair: whose it goes with, and the teammate told once both are out)
                hint = overlay("LIE AU %s DE %s" % (rules_mod.species_name(theirs), mate) if theirs else "LIE A L OEUF DE %s, PAS ENCORE ECLOS" % mate)
            if theirs:
                room.note(player.name, "🐣 Œufs liés : %s de %s et %s de %s" % (name, player.name, rules_mod.species_name(theirs), mate), "rule")
                out += [m for p in room.players.values() if p.name == mate
                        for m in self._effects(p, {"kind": "note", "hud": "SOUL-LINK : OEUFS LIES",
                                                   "hint": overlay("%s DE %s, LIE A TON %s" % (name, player.name, rules_mod.species_name(theirs)))})]
            out += self._effects(player, {"kind": "givemon", "species": species, "level": level,
                                          "hud": overlay("OEUF ECLOS : %s N.%d" % (name, level)), "hint": hint})
        return out

    @staticmethod
    def _egg_mate(room, name: str, pair: str) -> str | None:
        """The teammate whose egg was laid with this one (a Soul-Link 2v2's pair), if any."""
        soullink = room.rules["mode"] in rules_mod.SOULLINK and room.rules["format"] == "2v2"
        return rules_mod.teammate(room.rules, name) if pair and soullink else None

    @staticmethod
    def _hatched(room, name: str, pair: str) -> int:
        """The species out of a player's egg of this pair, once it has hatched (0: not yet)."""
        t = room.tracker
        seen = [m.species for m in t.mons.get(name, {}).values() if m.gift == pair]
        given = [g[0] for g in t.gifts.get(name, []) if isinstance(g, list) and g[1] == pair]
        return (seen + given + [0])[0]

    @staticmethod
    def eggs_public(room) -> dict:
        """Each player's eggs for the pages: rarity, steps left of how many, and the legend's name
        (chosen on the page; the others' a surprise till they hatch)."""
        return {n: [{"rarity": RARITIES[e["rarity"]][0], "left": e["left"], "total": RARITIES[e["rarity"]][2],
                     "species": rules_mod.species_name(e["species"]) if e["rarity"] == LEGENDARY else None} for e in eggs]
                for n, eggs in room.plays.eggs.items() if eggs}
