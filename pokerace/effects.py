"""What a PokeRace can do to a player's game: the end-of-episode wheel and the event tiles hidden on
the overworld (whoever steps on one gets a surprise from the same wheel).

The wheel holds the bonuses and the maluses together, each a slot whose prize follows the player's
badges: 3000 P$ or 3 Potions mean a lot at the start and nothing by the League, so money grows and
items get better (Potion, Super Potion... Full Restore; Poke Ball, Great Ball, Ultra Ball) tier by
tier (TIER_BADGES). The organiser weighs the slots; a slot's weight is its share of the wheel.

An effect goes to the game as one flat JSON line, {"t":"effect","id":...,"kind":...}, which
frontend/mp_effects.h applies: money and items in the save data in memory, the party's state,
or the console itself (speed, controls, screen). `label` is for the race page, `hud` for the
game's own overlay, whose font has capitals, digits and a few signs only.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

# Item IDs (pokeplatinum: generated/items.txt; frontend/mp_effects.h knows each one's pocket).
MASTER_BALL, ULTRA_BALL, GREAT_BALL, POKE_BALL = 1, 2, 3, 4
POTION, FULL_RESTORE, MAX_POTION, HYPER_POTION, SUPER_POTION = 17, 23, 24, 25, 26
REVIVE, MAX_REVIVE, REVIVAL_HERB, SACRED_ASH, RARE_CANDY = 28, 29, 37, 44, 50
# (In a race only the wheel's revives may be used: frontend/mp_game.h, ReviveAllowed.)
REVIVE_ITEMS = (REVIVE, MAX_REVIVE, REVIVAL_HERB, SACRED_ASH)
# A Nuzlocke's wheel: its revives' slot no likelier than this (as outside a Nuzlocke: 0.1, the
# shiny's, was too rare, 21 November 2026), and one Rappel Max at most a spin (one_revive), the only
# way a dead Pokemon comes back.
NUZLOCKE_REVIVE_WEIGHT = 1
# The Master Ball's slot (the rarest, as the shiny): never before this many badges, by the badges on
# a game's way (HeartGold, SoulSilver: 16, Johto's 8 done; any other: 8): server.Hub._odds.
MASTER_BADGES = {8: 6, 16: 8}


def master_ready(badges, out_of: int = 8) -> bool:
    """Whether a player with this many badges (of `out_of`) may win the Master Ball."""
    if isinstance(badges, bool) or not isinstance(badges, int):
        return False
    return badges >= MASTER_BADGES.get(out_of, out_of * 3 // 4)

# A tier from this many badges: 0-1, 2-3, 4-5, 6-7, all 8.
TIER_BADGES = (0, 2, 4, 6, 8)
TIERS = len(TIER_BADGES)

# By tier: (item, its name on the race page, in the game's overlay).
HEALS = [(POTION, "Potion", "POTIONS"), (SUPER_POTION, "Super Potion", "SUPER POTIONS"),
         (HYPER_POTION, "Hyper Potion", "HYPER POTIONS"), (MAX_POTION, "Potion Max", "POTIONS MAX"),
         (FULL_RESTORE, "Guérison", "GUERISONS")]
BALLS = [(POKE_BALL, "Poké Ball", "POKE BALLS"), (GREAT_BALL, "Super Ball", "SUPER BALLS"),
         (ULTRA_BALL, "Hyper Ball", "HYPER BALLS"), (ULTRA_BALL, "Hyper Ball", "HYPER BALLS"),
         (ULTRA_BALL, "Hyper Ball", "HYPER BALLS")]
REVIVES = [(REVIVE, "Rappel", "RAPPELS"), (REVIVE, "Rappel", "RAPPELS"), (REVIVE, "Rappel", "RAPPELS"),
           (MAX_REVIVE, "Rappel Max", "RAPPELS MAX"), (MAX_REVIVE, "Rappel Max", "RAPPELS MAX")]
CANDY = (RARE_CANDY, "Super Bonbon", "SUPER BONBONS")


def tier(badges, out_of: int = TIER_BADGES[-1]) -> int:
    """The prizes' tier for a player with this many badges, of the `out_of` on their game's way to
    its finish (HeartGold, SoulSilver: 16, so two count as one of Platinum's); a game that does not
    say: the first."""
    if isinstance(badges, bool) or not isinstance(badges, int):
        return 0
    return sum(1 for b in TIER_BADGES[1:] if badges * TIER_BADGES[-1] >= b * out_of)


def money(amount: int) -> dict:
    word = "BONUS" if amount > 0 else "MALUS"
    return {"kind": "money", "amount": amount, "label": f"{amount:+d} P$", "hud": f"{word} {amount:+d} ARGENT"}


def item(what: tuple, count: int) -> dict:
    item_id, name, hud_name = what
    if count > 0:
        return {"kind": "item", "item": item_id, "count": count, "label": f"{count} × {name}", "hud": f"BONUS +{count} {hud_name}"}
    return {"kind": "item", "item": item_id, "count": count, "label": f"perd {-count} × {name}", "hud": f"MALUS {count} {hud_name}"}


def steal(amount: int) -> dict:
    return {"kind": "steal", "amount": amount, "label": f"Pickpocket : vole {amount} P$ au premier",
            "hud": f"BONUS +{amount} ARGENT VOLE"}


# The effects that reach the player's rivals (the other team, everyone else in 1v1): what each of
# them gets (on_rival), and the player's own game only says so.
RIVALS = ("rivals_freeze", "rivals_speed", "steal")


def on_rival(effect: dict, by: str) -> dict:
    """What a rival gets from a player's effect: a malus (the shield can block it), from `by`."""
    kind = effect["kind"]
    if kind == "rivals_freeze":
        return {"kind": "freeze", "secs": effect["secs"], "label": "Gelé 20 s par " + by, "hud": "MALUS : GELE PAR " + by, "bonus": False,
                "info": by + " a tiré Blizzard : tu es figé pendant 20 s.", "hint": "TU NE PEUX PLUS BOUGER 20 S"}
    if kind == "rivals_speed":
        return {"kind": "speed", "factor": 2, "secs": effect["secs"], "label": "Turbo ×2 offert par " + by,
                "hud": "BONUS TURBO X2 OFFERT PAR " + by, "bonus": True,
                "info": by + " a tiré « Turbo pour les autres » : ton jeu va deux fois plus vite pendant 1 min.", "hint": "TON JEU VA 2 FOIS PLUS VITE 1 MIN"}
    return {"kind": "money", "amount": -effect["amount"], "label": "%d P$ volés par %s" % (effect["amount"], by),
            "hud": "MALUS -%d ARGENT VOLE PAR %s" % (effect["amount"], by), "bonus": False,
            "info": by + " a tiré Pickpocket : cet argent t'est pris et lui est donné.", "hint": "UN ADVERSAIRE T A FAIT LES POCHES"}


def one_revive(effect: dict) -> dict:
    """A revive as a Nuzlocke gives it: one Rappel Max, never more, whatever the tier, a doubling
    or an auction's prize (the player's choice: it brings a dead one back)."""
    if effect.get("kind") != "item" or effect.get("item") not in REVIVE_ITEMS or effect.get("count", 0) <= 0 \
            or (effect["item"] == MAX_REVIVE and effect["count"] == 1):  # (already: its words kept, the teammate's)
        return effect
    return {**effect, "item": MAX_REVIVE, "count": 1, "label": "1 × Rappel Max", "hud": "BONUS +1 RAPPEL MAX"}


def doubled(effect: dict) -> dict:
    """A bonus won at Double or nothing: twice the money, the items, the time."""
    more = {k: v * 2 for k, v in effect.items() if k in ("amount", "count", "secs") and isinstance(v, int)}
    hud = effect["hud"] + " X2"
    return {**effect, **more, "label": effect["label"] + " (×2)", "hud": hud if len(hud) <= 40 else effect["hud"]}


def explained(make, info: str, hint: str):
    """A slot's prize with what it does: `info` in a sentence for the pages (the log, the wheel's
    result), `hint` in a line under the game's message (its font: capitals without accents, 40 at
    most)."""
    return lambda t: {**make(t), "info": info, "hint": hint}


def same(effect: dict):
    """A slot whose prize is the same at every tier."""
    return lambda t: dict(effect)


# The wheel's slots, in the order of its slices: (bonus or not, weight as it comes, the prize at a
# tier, with what it does: explained).
SLOTS = [
    (True, 3, explained(lambda t: money((1000, 2000, 4000, 7000, 10000)[t]), "Ajoutés tout de suite à ton argent.", "AJOUTES TOUT DE SUITE A TON ARGENT")),
    (True, 1, explained(lambda t: money((3000, 6000, 10000, 15000, 25000)[t]), "Ajoutés tout de suite à ton argent.", "AJOUTES TOUT DE SUITE A TON ARGENT")),
    (True, 3, explained(lambda t: item(HEALS[t], (5, 4, 3, 3, 2)[t]), "Des soins glissés dans ton sac (poche Soins), pour remettre des PV à tes Pokémon.", "DANS TON SAC : POCHE SOINS")),
    (True, 3, explained(lambda t: item(BALLS[t], (5, 5, 5, 8, 10)[t]), "Des Poké Balls glissées dans ton sac, pour attraper des Pokémon.", "DANS TON SAC : POCHE BALLS")),
    (True, 1, explained(lambda t: item(CANDY, (1, 2, 3, 4, 5)[t]), "Des Super Bonbons dans ton sac : chacun fait monter un Pokémon d'un niveau.", "+1 NIVEAU PAR SUPER BONBON")),
    (True, 1, explained(lambda t: item(REVIVES[t], (1, 2, 3, 1, 2)[t]), "Des Rappels dans ton sac, pour ranimer un Pokémon K.O.", "POUR RANIMER UN POKEMON K.O.")),
    (True, 2, explained(same({"kind": "heal", "label": "Équipe soignée", "hud": "BONUS EQUIPE SOIGNEE"}),
                        "Tous tes Pokémon retrouvent leurs PV au maximum et perdent leurs statuts (poison, sommeil…).", "PV AU MAX ET STATUTS SOIGNES")),
    # (Retired, as the rivals' Turbo: RETIRED_KINDS. Kept in their place, weight 0, so that the organiser's
    # saved odds still fit the slots.)
    (True, 0, explained(same({"kind": "speed", "factor": 2, "secs": 120, "label": "Turbo ×2 pendant 2 min", "hud": "BONUS TURBO X2 2 MIN"}),
                        "Ton jeu tourne deux fois plus vite pendant 2 min de jeu : marche, combats, tout.", "TON JEU VA 2 FOIS PLUS VITE")),
    # (Who sees whom on the overworld, for an episode: the relay's own, rules.sees.)
    (True, 2, explained(same({"kind": "scout", "label": "Voit l'équipe adverse pendant 1 épisode", "hud": "BONUS : TU VOIS LES ADVERSAIRES"}),
                        "Pendant 1 épisode, tu vois les joueurs des autres équipes dans ton jeu ; eux ne te voient pas.", "TU LES VOIS : EUX NE TE VOIENT PAS")),
    # (The relay's own too: the next malus blocked; and those that reach the rivals, on_rival.)
    (True, 2, explained(same({"kind": "shield", "label": "Bouclier : bloque ton prochain malus", "hud": "BONUS : BOUCLIER"}),
                        "Le prochain malus qui te vise est annulé, même un malus envoyé par un adversaire.", "TON PROCHAIN MALUS SERA ANNULE")),
    (True, 2, explained(same({"kind": "rivals_freeze", "secs": 20, "label": "Blizzard : tes adversaires gelés 20 s", "hud": "BONUS : ADVERSAIRES GELES"}),
                        "Tous tes adversaires sont figés pendant 20 s : ils ne peuvent plus rien faire.", "TES ADVERSAIRES SONT FIGES 20 S")),
    (True, 2, explained(lambda t: steal((1000, 2000, 3000, 5000, 8000)[t]),
                        "L'argent est pris à l'adversaire le plus avancé et ajouté au tien.", "PRIS AU PREMIER ET AJOUTE AU TIEN")),
    # (A duel against the rival of the player's choice, rare: duels.py.)
    (True, 0.5, explained(same({"kind": "duel", "label": "Duel : défie le joueur de ton choix", "hud": "BONUS : DUEL ! DIS QUI TU DEFIES"}),
                          "Choisis un adversaire sur ta page Joueur : combat au Club Wi-Fi à la pause de fin d'épisode, tous au niveau 50 ; "
                          "le gagnant prend un bonus gardé du perdant, ou choisit son malus s'il n'en a pas.", "CHOISIS TON ADVERSAIRE PAGE JOUEUR")),
    (False, 3, explained(lambda t: money(-(1000, 2000, 4000, 7000, 10000)[t]), "Retirés tout de suite de ton argent.", "RETIRES TOUT DE SUITE DE TON ARGENT")),
    (False, 1, explained(lambda t: money(-(3000, 6000, 10000, 15000, 25000)[t]), "Retirés tout de suite de ton argent.", "RETIRES TOUT DE SUITE DE TON ARGENT")),
    (False, 2, explained(lambda t: item(HEALS[t], -3), "Retirés de ton sac, s'il t'en reste.", "RETIRES DE TON SAC (SI TU EN AS)")),
    (False, 1, explained(lambda t: item(BALLS[t], -3), "Retirées de ton sac, s'il t'en reste.", "RETIREES DE TON SAC (SI TU EN AS)")),
    (False, 2, explained(same({"kind": "halfhp", "label": "PV de l'équipe divisés par 2", "hud": "MALUS PV DIVISES PAR 2"}),
                         "Chaque Pokémon de ton équipe perd la moitié de ses PV.", "CHAQUE POKEMON PERD LA MOITIE DE SES PV")),
    (False, 2, explained(same({"kind": "poison", "label": "Équipe empoisonnée", "hud": "MALUS EQUIPE EMPOISONNEE"}),
                         "Tes Pokémon sans statut sont empoisonnés : ils perdent des PV en marchant et en combat.", "ILS PERDENT DES PV EN MARCHANT")),
    (False, 2, explained(same({"kind": "invert", "secs": 60, "label": "Commandes inversées 1 min", "hud": "MALUS COMMANDES INVERSEES"}),
                         "Haut et bas, gauche et droite sont inversés pendant 1 min de jeu.", "HAUT/BAS ET GAUCHE/DROITE INVERSES")),
    (False, 2, explained(same({"kind": "blackout", "secs": 15, "label": "Écran noir 15 s", "hud": "MALUS ECRAN NOIR"}),
                         "Ton écran devient tout noir pendant 15 s de jeu : tu joues à l'aveugle.", "TU NE VOIS PLUS RIEN 15 S")),
    (False, 2, explained(same({"kind": "freeze", "secs": 30, "label": "Gelé 30 s", "hud": "MALUS GELE 30 S"}),
                         "Ton jeu est figé pendant 30 s : tu ne peux plus rien faire.", "TON JEU EST FIGE 30 S")),
    # (Retired, the Soul-Link's leash keeping the teammates together: 21 November 2026. Weight 0, kept in its place.)
    (False, 0, explained(same({"kind": "blind", "label": "Coéquipiers invisibles pendant 1 épisode", "hud": "MALUS : COEQUIPIER INVISIBLE"}),
                         "Pendant 1 épisode, toi et ton coéquipier ne vous voyez plus dans le jeu.", "TOI ET TON COEQUIPIER : INVISIBLES")),
    (False, 0, explained(same({"kind": "rivals_speed", "secs": 60, "label": "Turbo ×2 pour tes adversaires 1 min", "hud": "MALUS : TURBO POUR LES AUTRES"}),
                         "Tous tes adversaires jouent deux fois plus vite pendant 1 min.", "TES ADVERSAIRES VONT 2 FOIS PLUS VITE")),
    # (The DS's keys: 1 is A, 2 is B, which runs.)
    (False, 2, explained(same({"kind": "lock", "keys": 1, "secs": 45, "label": "Bouton A en panne 45 s", "hud": "MALUS BOUTON A EN PANNE"}),
                         "Le bouton A ne répond plus pendant 45 s : impossible de parler, de valider ou de ramasser.", "IMPOSSIBLE DE PARLER OU DE VALIDER")),
    (False, 2, explained(same({"kind": "lock", "keys": 2, "secs": 90, "label": "Interdit de courir 1 min 30", "hud": "MALUS INTERDIT DE COURIR"}),
                         "Le bouton B ne répond plus pendant 1 min 30 : impossible de courir (ni d'annuler).", "B NE MARCHE PLUS : PAS DE COURSE")),
    (False, 2, explained(same({"kind": "fog", "secs": 60, "label": "Brouillard 1 min", "hud": "MALUS BROUILLARD"}),
                         "Pendant 1 min de jeu, tout l'écran est noir sauf un cercle autour de toi.", "TU NE VOIS QU AUTOUR DE TOI 1 MIN")),
    (False, 2, explained(same({"kind": "shuffle", "label": "Équipe mélangée", "hud": "MALUS EQUIPE MELANGEE"}),
                         "Tes Pokémon changent de place dans ton équipe, au hasard : ton premier n'est plus le même.", "TES POKEMON CHANGENT DE PLACE")),
    (False, 2, explained(same({"kind": "sleep", "label": "Berceuse : ton 1er Pokémon s'endort", "hud": "MALUS POKEMON ENDORMI"}),
                         "Le premier Pokémon de ton équipe en état de se battre s'endort (3 tours en combat).", "TON 1ER POKEMON S ENDORT 3 TOURS")),
    # (The game's own Teleport: only where the game would let the player fly away, its "tp" state.
    # New slots go last, so the organiser's saved odds still fit: server.py, load_odds.)
    (False, 1, explained(same({"kind": "teleport", "label": "Téléporté au dernier Centre Pokémon", "hud": "MALUS TELEPORTE AU CENTRE"}),
                         "Tu es renvoyé devant le dernier Centre Pokémon où tu es entré, comme avec Téléport.", "RETOUR AU DERNIER CENTRE POKEMON")),
    # (Chaos on the controls and the screen, and the night: frontend/mp_effects.h.)
    (False, 2, explained(same({"kind": "drunk", "secs": 60, "label": "Marche ivre 1 min", "hud": "MALUS MARCHE IVRE"}),
                         "Pendant 1 min de jeu, ton personnage part de temps en temps dans une direction au hasard.", "TU PARS DANS TOUS LES SENS 1 MIN")),
    (False, 2, explained(same({"kind": "lag", "secs": 60, "label": "Lag : touches en retard 1 min", "hud": "MALUS LAG"}),
                         "Pendant 1 min de jeu, tes touches arrivent une demi-seconde en retard.", "TES TOUCHES ARRIVENT EN RETARD")),
    (False, 2, explained(same({"kind": "flip", "secs": 60, "label": "Écran à l'envers 1 min", "hud": "MALUS ECRAN A L ENVERS"}),
                         "Pendant 1 min de jeu, ton écran est retourné, la tête en bas (les commandes, elles, ne changent pas).", "TON ECRAN EST LA TETE EN BAS 1 MIN")),
    # (Its length is the episode's: server.py, Hub._effects.)
    (False, 1, explained(same({"kind": "night", "secs": 0, "label": "Nuit éternelle pendant 1 épisode", "hud": "MALUS NUIT ETERNELLE"}),
                         "Pendant 1 épisode de jeu, il fait nuit dans ton jeu : d'autres Pokémon sauvages, d'autres évolutions.", "IL FAIT NUIT PENDANT 1 EPISODE")),
    # (The game's scripted healing refused, the nurse's: frontend/mp_game.h, EnteredScriptHeal.)
    (False, 2, explained(same({"kind": "noheal", "secs": 600, "label": "Pas de soins au Centre Pokémon pendant 10 min", "hud": "MALUS PAS DE SOINS AU CENTRE"}),
                         "Pendant 10 min de jeu, l'infirmière du Centre Pokémon (et ta mère à la maison) ne soigne plus ton équipe : potions et baies seulement.", "L INFIRMIERE NE TE SOIGNE PLUS 10 MIN")),
    (True, 2, explained(same({"kind": "rare", "label": "Rencontre rare", "hud": "BONUS RENCONTRE RARE"}),
                        "Le prochain Pokémon sauvage que tu peux capturer est un Pokémon rare de la liste de l'organisateur (au départ Évoli, Riolu, Griknot… et les starters), à son niveau.", "TON PROCHAIN POKEMON SAUVAGE EST RARE")),
    # (The relay's own too: the wheel again, Hub.wheel; the next malus sent back, Hub._effects.)
    (True, 2, explained(same({"kind": "double", "label": "Double ou rien", "hud": "BONUS DOUBLE OU RIEN"}),
                        "La roue retourne aussitôt : si c'est un bonus, il est doublé ; si c'est un malus, il est annulé.", "LA ROUE RETOURNE : BONUS X2 OU RIEN")),
    (True, 2, explained(same({"kind": "mirror", "label": "Miroir : renvoie ton prochain malus", "hud": "BONUS MIROIR"}),
                        "Le prochain malus qui te vise repart vers celui qui te l'a envoyé, ou vers un adversaire au hasard.", "TON PROCHAIN MALUS SERA RENVOYE")),
    # (The player page's strategy: strategy.py. Tokens kept in the inventory, used from the page.)
    (True, 2, explained(same({"kind": "joker", "label": "Joker : relance une roue qui va tomber sur un malus", "hud": "BONUS : UN JOKER"}),
                        "Un Joker dans ton inventaire (page Joueur) : quand ta roue va s'arrêter sur un malus, joue-le pour qu'elle tourne à nouveau.", "UN JOKER SUR TA PAGE JOUEUR")),
    (True, 2, explained(same({"kind": "sabotage", "label": "Sabotage : un malus pour le rival de ton choix", "hud": "BONUS : SABOTAGE"}),
                        "Dans ton inventaire (page Joueur) : choisis un adversaire quand tu veux, il prend un malus de la roue au hasard.", "CHOISIS TA CIBLE SUR TA PAGE")),
    (True, 1, explained(same({"kind": "swap", "label": "Échange de roue avec un rival", "hud": "BONUS : ECHANGE DE ROUE"}),
                        "Dans ton inventaire : pendant que les roues tournent, échange ton résultat avec celui d'un adversaire.", "ECHANGE TA ROUE SUR TA PAGE")),
    (True, 2, explained(same({"kind": "spy", "label": "Espion : la fiche complète d'un rival", "hud": "BONUS : ESPION"}),
                        "Dans ton inventaire : choisis un adversaire, ta page montre son équipe, son argent et où il est pendant 1 épisode.", "ESPIONNE UN RIVAL SUR TA PAGE")),
    (True, 2, explained(same({"kind": "chests", "label": "3 coffres à ouvrir", "hud": "BONUS : 3 COFFRES"}),
                        "Sur ta page Joueur, ouvre un des 3 coffres : un gros bonus (doublé), un petit bonus ou un malus. 2 min pour choisir.", "OUVRE UN COFFRE SUR TA PAGE")),
    (True, 1, explained(same({"kind": "auction", "label": "Enchère pour tous", "hud": "BONUS : ENCHERE OUVERTE"}),
                        "Un gros lot est mis aux enchères sur toutes les pages Joueur pendant 3 min de course (dès le début de l'épisode suivant si la roue tourne à la pause), "
                        "avec l'argent du jeu : chaque mise s'affiche dans tous les jeux, une mise dans les 15 dernières secondes remet le chrono à 15 s ; "
                        "le plus offrant paie et l'emporte, sans mise le lot est à toi.", "ENCHERE SUR LES PAGES JOUEUR")),
    (False, 2, explained(same({"kind": "potato", "label": "Patate chaude", "hud": "MALUS : PATATE CHAUDE"}),
                         "Une bombe sur ta page Joueur : passe-la vite à un adversaire ! Celui qui la tient au bout d'1 min de course prend un malus doublé.", "PASSE-LA VITE SUR TA PAGE")),
    # (The next random wild Pokemon shiny, its personality chosen so: frontend/mp_game.h, EnteredMonInit.
    # The smallest weight: the rarest slot. In a Soul-Link the linked teammate's too: server.py.)
    (True, 0.1, explained(same({"kind": "shiny", "label": "Shiny : ton prochain Pokémon sauvage est chromatique", "hud": "BONUS SHINY !"}),
                          "Le prochain Pokémon sauvage que tu croises est chromatique (shiny) : en Nuzlocke, sa capture est permise même dans une zone déjà faite (un chromatique par zone). En Soul-Link, ton coéquipier lié a le même bonus.", "TON PROCHAIN POKEMON SAUVAGE EST SHINY")),
    # (Pokemon from the player's own ROM across the screen: frontend/mp_parade.h.)
    (False, 2, explained(same({"kind": "parade", "secs": 90, "label": "Invasion de Pokémon 1 min 30", "hud": "MALUS INVASION DE POKEMON"}),
                         "Pendant 1 min 30 de jeu, des Pokémon pris au hasard traversent ton écran en gigotant et te cachent la vue.", "DES POKEMON TE CACHENT LA VUE")),
    # (Only from MASTER_BADGES, the same at every tier.)
    (True, 0.1, explained(same(item((MASTER_BALL, "Master Ball", "MASTER BALL"), 1)),
                          "Une Master Ball dans ton sac : elle attrape à coup sûr n'importe quel Pokémon sauvage. Seulement à partir de 6 badges (8 sur HeartGold et SoulSilver).",
                          "ELLE ATTRAPE A COUP SUR")),
    # (A Nuzlocke's own, kept in the inventory: the catch of the zone the player is in undone, from
    # their page: strategy.py, Strategy._second_chance.)
    (True, 1, explained(same({"kind": "second", "label": "Deuxième chance : refais ta capture d'une zone", "hud": "BONUS : DEUXIEME CHANCE"}),
                        "Nuzlocke : dans ton inventaire (page Joueur), à utiliser dans la zone de ton choix. Ta capture de cette zone est annulée "
                        "et tu peux en refaire une : le Pokémon que tu y avais capturé meurt (rien ne meurt si tu l'avais raté). Au choix, ta "
                        "capture normale ou ton chromatique. En Soul-Link, le Pokémon lié de ton coéquipier reste en vie : il se lie à ta "
                        "nouvelle capture, et meurt si tu la rates. Garde une place dans ton équipe : une capture partie au PC le "
                        "laisse K.O. jusqu'à ce que tu l'en sortes.", "REFAIS UNE CAPTURE SUR TA PAGE")),
    # (The relay's: its rarity drawn at the tier, its steps counted, its Pokemon given to the game
    # when they are walked: eggs.py.)
    (True, 2, explained(lambda t: {"kind": "egg", "tier": t, "count": 1, "label": "Un œuf à faire éclore", "hud": "BONUS : UN OEUF"},
                        "Un œuf : commun, peu commun, rare (un starter) ou épique (un pseudo-légendaire), plus rare avec tes badges. "
                        "Il éclot en marchant (300 à 1500 pas) au niveau de ton meilleur Pokémon. En Soul-Link, ton coéquipier en "
                        "reçoit un de la même rareté et les deux Pokémon sont liés.", "IL ECLOT EN MARCHANT")),
    # (Kept in the inventory, used from the page: the TM of the player's choice among their game's,
    # never an HM (tms.py). Gen 5 games only: their caps' "tm".)
    (True, 2, explained(same({"kind": "tm", "label": "Machine à CT : la CT de ton choix", "hud": "BONUS : MACHINE A CT"}),
                        "Dans ton inventaire (page Joueur) : choisis une CT parmi toutes celles de ton jeu (rangées par puissance), "
                        "elle arrive dans ton sac (poche CT). Utilisable tout de suite ; un duel perdu peut te la faire perdre.",
                        "CHOISIS TA CT SUR TA PAGE JOUEUR")),
]

# The slots the relay does itself (any game), and those a player's game must do: each game says
# which it can (its "caps", server.py); one that says nothing (from before) can do LEGACY_KINDS.
RELAY_KINDS = {"shield", "mirror", "double", "duel", "scout", "blind", "rivals_freeze", "rivals_speed", "steal",
               "joker", "sabotage", "swap", "spy", "chests", "auction", "potato", "second", "egg"}
GAME_KINDS = {make(0)["kind"] for _, _, make in SLOTS} - RELAY_KINDS
# The slots taken out of the race (the games' speed changed by an effect: the Turbo, the rivals'
# Turbo): never drawn, whatever their saved weight (server.Hub._odds), nor shown on the pages.
RETIRED_KINDS = {"speed", "rivals_speed"}
LEGACY_KINDS = {"money", "item", "heal", "halfhp", "poison", "speed", "invert", "blackout", "freeze", "lock", "fog",
                "shuffle", "sleep", "teleport"}

EVENT_RADIUS = 2           # tiles around an event's own: a 5 by 5 square, as tiles can be walls
MAX_EVENTS = 60
EMPTY_CHUNK = 0xFFFF       # a cell of the matrix with no land (the game sends it so)
# How far a player gets in a minute of an episode, in steps: a fair way less than running for it,
# for the battles, the menus and the buildings on the way.
STEPS_PER_MINUTE = 15
SPOT_TRIES = 50            # random picks before a player's reach is taken to be full of tiles

MAX_WEIGHT = 1000


def effect(index: int, badges, out_of: int = TIER_BADGES[-1]) -> dict:
    """Slot `index`'s prize for a player with this many badges (of `out_of`: tier)."""
    bonus, _, make = SLOTS[index]
    return {**make(tier(badges, out_of)), "bonus": bonus}


def default_odds() -> list:
    """The wheel's odds as they come: each slot's weight, in the order of the slices."""
    return [w for _, w, _ in SLOTS]


def default_mission_odds() -> list:
    """A mission's prize as it comes: the wheel's bonuses at their weights, no malus."""
    return [w if bonus else 0 for bonus, w, _ in SLOTS]


def check_mission_weights(weights) -> list:
    """The organiser's weights for a mission's prize: the wheel's (check_weights), a bonus at least,
    the maluses 0 whatever is sent (a mission gives a bonus)."""
    weights = check_weights(weights)
    weights = [w if SLOTS[i][0] else 0 for i, w in enumerate(weights)]
    if not any(weights):
        raise ValueError("at least one bonus needs a chance")
    return weights


def check_weights(weights) -> list:
    """The organiser's weights: one per slot, from 0 (never) to MAX_WEIGHT, not all 0."""
    if not isinstance(weights, list) or len(weights) != len(SLOTS):
        raise ValueError("one weight for each of the wheel's %d slots" % len(SLOTS))
    if not all(isinstance(w, (int, float)) and not isinstance(w, bool) and 0 <= w <= MAX_WEIGHT for w in weights):
        raise ValueError("weights go from 0 to %d" % MAX_WEIGHT)
    if not any(weights):
        raise ValueError("at least one slot needs a chance")
    return list(weights)


def wheel_info() -> dict:
    """What the race pages draw: each slot a bonus or not, and its prize's label at each tier."""
    return {"bonus": [b for b, _, _ in SLOTS], "tiers": list(TIER_BADGES),
            "labels": [[make(t)["label"] for _, _, make in SLOTS] for t in range(TIERS)],
            "info": [make(0)["info"] for _, _, make in SLOTS],
            "kinds": [make(0)["kind"] for _, _, make in SLOTS],
            "retired": sorted(RETIRED_KINDS)}


def pick_index(weights: list, rng: random.Random) -> int:
    """A slot's index, each as likely as its weight (so its share of the wheel)."""
    n = rng.uniform(0, sum(weights))
    for i, w in enumerate(weights):
        n -= w
        if n <= 0 and w > 0:
            return i
    return max(i for i, w in enumerate(weights) if w > 0)


# The wheel's lean (server.py, Hub._odds): a player ahead of the room's mean in the story (the
# games' progress, 0 to 100) has fewer bonuses, this much of the wheel a point; one behind as many
# more; never past these shares of the wheel.
TILT_PER_POINT = 0.0125
TILT_SHARES = (0.1, 0.9)


def tilt(odds: list, gap: float, per_point: float = TILT_PER_POINT) -> list:
    """The odds leant by a player's gap in the story (their progress minus the room's mean, in
    points): the bonuses' share of the wheel is `per_point` less a point ahead (20 points ahead at
    1.25%: 25 points less), as much more a point behind; the slots of each side keep their weights
    between them."""
    bonus = sum(w for i, w in enumerate(odds) if SLOTS[i][0])
    total = sum(odds)
    if not gap or not per_point or not 0 < bonus < total:
        return list(odds)
    share = bonus / total
    lo, hi = TILT_SHARES
    # (Past the bounds only as the organiser's own odds are: a lean never goes the wrong way.)
    want = share - gap * per_point
    want = max(want, min(lo, share)) if gap > 0 else min(want, max(hi, share))
    return [round(w * (want / share if SLOTS[i][0] else (1 - want) / (1 - share)), 3) for i, w in enumerate(odds)]


def spin(rng: random.Random, odds: list | None = None) -> int:
    """The wheel: the slot it stops on."""
    return pick_index(odds or default_odds(), rng)


def surprise(rng: random.Random, odds: list | None = None, badges=None, bonus_only: bool = False,
             out_of: int = TIER_BADGES[-1]) -> dict:
    """An event tile's effect: the wheel's, for the player who stepped on it (only its bonuses, at
    the odds they have there, for a catch-up tile)."""
    odds = odds or default_odds()
    if bonus_only:
        odds = [w if SLOTS[i][0] else 0 for i, w in enumerate(odds)]
        odds = odds if any(odds) else [w if bonus else 0 for bonus, w, _ in SLOTS]
    return effect(spin(rng, odds), badges, out_of)


@dataclass
class EventTile:
    id: int
    x: int
    z: int
    r: int = EVENT_RADIUS
    used_by: str | None = None
    effect: dict | None = None  # what it gave, once used
    bonus: bool = False         # a catch-up tile: bonuses only

    def covers(self, x: int, z: int) -> bool:
        return abs(x - self.x) <= self.r and abs(z - self.z) <= self.r

    def public(self) -> dict:
        return {"id": self.id, "x": self.x, "z": self.z, "r": self.r, "used_by": self.used_by, "bonus": self.bonus,
                "label": self.effect["label"] if self.effect else None}


@dataclass
class Events:
    """A room's event tiles, all on the overworld (matrix 0, whose tile coordinates are global)."""
    tiles: list = field(default_factory=list)
    next_id: int = 1

    def add(self, x: int, z: int) -> EventTile:
        if len(self.tiles) >= MAX_EVENTS:
            raise ValueError("too many event tiles")
        t = EventTile(self.next_id, x, z)
        self.next_id += 1
        self.tiles.append(t)
        return t

    def remove(self, tile_id: int) -> bool:
        before = len(self.tiles)
        self.tiles = [t for t in self.tiles if t.id != tile_id]
        return len(self.tiles) != before

    def scatter(self, count: int, spots: list, rng: random.Random, bonus: bool = False) -> int:
        """`count` new tiles (catch-up ones, bonuses only, with `bonus`), the players taking turns:
        each at one of the spots where the player whose turn it is can get to (`spots`, one list of
        (x, z) a player), clear of the tiles already there. Returns how many were placed."""
        pools = [pool for pool in spots if pool]
        placed = turn = 0
        while placed < count and pools and len(self.tiles) < MAX_EVENTS:
            pool = pools[turn % len(pools)]
            spot = self._clear_spot(pool, rng)
            if spot is None:
                pools.remove(pool)  # (that player's reach is full of tiles)
                continue
            self.add(*spot).bonus = bonus
            placed += 1
            turn += 1
        return placed

    def _clear_spot(self, pool: list, rng: random.Random) -> tuple | None:
        for _ in range(SPOT_TRIES):
            x, z = rng.choice(pool)
            if all(max(abs(x - t.x), abs(z - t.z)) > t.r + EVENT_RADIUS for t in self.tiles):
                return x, z
        return None

    def step(self, x: int, z: int, player: str, rng: random.Random, odds: list | None = None,
             badges=None, out_of: int = TIER_BADGES[-1]) -> EventTile | None:
        """The tile a player at (x, z) with this many badges (of `out_of`: tier) sets off, if any
        (each one only once)."""
        for t in self.tiles:
            if t.used_by is None and t.covers(x, z):
                t.used_by, t.effect = player, surprise(rng, odds, badges, t.bonus, out_of)
                return t
        return None
