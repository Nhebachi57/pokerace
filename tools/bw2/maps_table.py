#!/usr/bin/env python3
"""Makes Black 2 and White 2's maps' table for the race pages (pokerace/web/bw2_maps.json), as
pokerace/web/hgss_maps.json is HeartGold and SoulSilver's: each zone's readable name, whether it is a
town, a route or another place, and the town or route a building is in. From the
fuddlesworth/pokebw2 decompilation's zones (generated/zones.txt, res/field/zones/*.json): names and
numbers only, nothing of the game itself.

    python3 tools/bw2/maps_table.py <pokebw2> pokerace/web/bw2_maps.json

A zone is a town or a route when the overworld's grid (MAP_MATRIX_OVERWORLD, the game's matrix 0)
holds it; the others (Castelia City, the bridges, Black City...) have grids of their own and show
on the race pages by name only. A building of the same place the decompilation numbers (Aspertia
City 2: a house, a room...) is named "Inside" its town or route.
"""
import json
import re
import sys
from pathlib import Path

# Words written as the race pages' names expect them (pokerace/web/map.js, BUILDINGS).
WORDS = {"POKEMON": "Pokémon", "PWT": "PWT", "P2": "P2", "NS": "N's"}
# Unova's places in French, as Poképédia names them (map.js and the room's log use them).
FRENCH = {
    "Abundant Shrine": "Autel Abondance", "Abyssal Ruins": "Ruines des Abysses", "Accumula Town": "Arabelle",
    "Anville Town": "Rotombourg", "Aspertia City": "Pavonnay", "Battle Subway": "Métro de Combat",
    "Black City": "Ville Noire", "Black Tower": "Gratte-Ciel Noir", "Castelia City": "Volucité",
    "Castelia Sewers": "Égouts de Volucité", "Celestial Tower": "Tour des Cieux", "Challengers Cave": "Antre d'Entraînement",
    "Chargestone Cave": "Grotte Électrolithe", "Clay Tunnel": "Route Bardane", "Cold Storage": "Hangar Frigorifique",
    "Desert Resort": "Désert Délassant", "Dragonspiral Tower": "Tour Dragospire", "Dreamyard": "Vestiges du Rêve",
    "Driftveil City": "Port Yoneuve", "Driftveil Drawbridge": "Pont Yoneuve", "Entralink": "Heylink",
    "Floccesy Ranch": "Ranch d'Amaillide", "Floccesy Town": "Amaillide", "Giant Chasm": "Grotte Cyclopéenne",
    "Humilau City": "Papeloa", "Icirrus City": "Flocombe", "Join Avenue": "Galerie Concorde",
    "Lacunosa Town": "Entrelasque", "Lentimas Town": "Arpentières", "Liberty Garden": "Île Liberté",
    "Lostlorn Forest": "Bois des Illusions", "Marine Tube": "Aquatube", "Marvelous Bridge": "Pont de l'Inconnu",
    "Mistralton Cave": "Grotte Parsemille", "Mistralton City": "Parsemille", "Moor Of Icirrus": "Tourbière Flocombe",
    "N's Castle": "Palais de N", "Nacrene City": "Maillard", "Nature Preserve": "Réserve Naturelle",
    "Nimbasa City": "Méanville", "Nuvema Town": "Renouet", "Opelucid City": "Janusia", "P2 Laboratory": "Labo P2",
    "Pinwheel Forest": "Forêt d'Empoigne", "Plasma Frigate": "Frégate Plasma", "Pokémon League": "Ligue Pokémon",
    "Musical Theater": "Music-Hall", "Poke Transfer Lab": "Laboratoire Fret", "PWT": "Pokémon World Tournament",
    "Pokestar Studios": "Pokéwood", "Relic Castle": "Château Enfoui", "Relic Passage": "Chemin Enfoui",
    "Reversal Mountain": "Mont Renenvers", "Royal Unova": "L'Étoile d'Unys", "Seaside Cave": "Grotte Littorale",
    "Shopping Mall": "Centre Commercial R9", "Skyarrow Bridge": "Pont Sagiciel", "Strange House": "Manoir de l'Étrange",
    "Striaton City": "Ogoesse", "Tubeline Bridge": "Pont Ferroviaire", "Twist Mountain": "Mont Foré",
    "Undella Bay": "Baie Vaguelone", "Undella Town": "Vaguelone", "Underground Ruins": "Ruines Enfouies",
    "Unity Tower": "Tour Union", "Victory Road": "Route Victoire", "Village Bridge": "Pont du Hameau",
    "Virbank City": "Ondes-sur-Mer", "Virbank Complex": "Z.I. d'Ondes-sur-Mer", "Wellspring Cave": "Veine Souterraine",
    "White Forest": "Forêt Blanche", "White Treehollow": "Arbre Creux Blanc",
    # (Routes 17 and 21 are at sea: "Chenal".)
    "Route 17": "Chenal 17", "Route 21": "Chenal 21",
}
OVERWORLD = "MAP_MATRIX_OVERWORLD"


def readable(const: str) -> str:
    words = " ".join(WORDS.get(w, w if w.isdigit() else w.capitalize()) for w in const.split("_"))
    return re.sub(r"\b(\w+) \1$", r"\1", words)  # (the gate of Nimbasa Gate: not "Nimbasa Gate Gate")


def zone_list(decomp: Path) -> list:
    consts, n = [], 0
    for line in (decomp / "generated/zones.txt").read_text().splitlines():
        m = re.match(r"(ZONE_\w+)(?:\s*=\s*(\d+))?\s*$", line)
        if m:
            n = int(m[2]) if m[2] else n
            consts.append((n, m[1]))
            n += 1
    assert [i for i, _ in consts] == list(range(len(consts))), "zones.txt is not numbered from 0 without gaps"
    return [c for _, c in consts]


def main(decomp: Path, out: Path) -> None:
    consts = zone_list(decomp)
    index = {c: i for i, c in enumerate(consts)}
    zones = [json.loads((decomp / "res/field/zones" / (c[5:].lower() + ".json")).read_text()) for c in consts]
    parent = [index[z["parent"]] if z["parent"] in index and z["parent"] != c else None for c, z in zip(consts, zones)]
    # Each zone's own name: its constant's, less the number of a place that repeats (Aspertia City 2,
    # Route 4 16) but not a route's own (Route 11).
    unnumbered = [re.sub(r"_\d+$", "", c) for c in consts]
    own = [readable((u if u in index else c)[5:]) for c, u in zip(consts, unnumbered)]
    names, kinds, spots = [], [], []
    for i, (c, z) in enumerate(zip(consts, zones)):
        base = parent[i]
        # (A building has its town's name in front, as Aspertia City Pokémon Center does; a room of
        # the same place, numbered, is "Inside" it.)
        name = own[i] if base is None or own[i] != own[base] else own[base] + " Inside"
        names.append(name)
        outdoors = z["matrix"] == OVERWORLD and base is None
        kind = "route" if outdoors and name.startswith("Route ") else \
            "town" if outdoors and re.search(r" (City|Town)$", name) else "other"
        kinds.append(kind)
        if outdoors and kind == "other":
            spots.append(name)
    table = {"source": "fuddlesworth/pokebw2 generated/zones.txt and res/field/zones, names made readable",
             "names": names, "kinds": kinds, "parent": parent, "french": FRENCH, "spots": sorted(set(spots))}
    out.write_text(json.dumps(table, ensure_ascii=False), encoding="utf-8")
    print("%d zones: %d towns, %d routes, %d spots" % (len(names), kinds.count("town"), kinds.count("route"), len(set(spots))))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
