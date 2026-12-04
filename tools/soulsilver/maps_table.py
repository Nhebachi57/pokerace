#!/usr/bin/env python3
"""Makes HeartGold and SoulSilver's maps' table for the race pages (pokerace/web/hgss_maps.json),
as pokerace/web/platinum_maps.json is Platinum's: each map header's readable name, whether it is a
town, a route or another place, and the town or route a building is in. From the pret/pokeheartgold
decompilation's names (include/constants/maps.h, src/data/map_headers.h): names and numbers only, nothing of the game itself.

    python3 tools/soulsilver/maps_table.py <pokeheartgold> pokerace/web/hgss_maps.json
"""
import json
import re
import sys
from pathlib import Path

# Words written as the race pages' French names expect them (pokerace/web/map.js, BUILDINGS).
WORDS = {"POKECENTER": "Pokémon Center", "POKEMART": "Mart", "MT": "Mt", "SS": "S.S."}
# The towns' and places' names in French (map.js uses them, with Platinum's).
FRENCH = {
    "New Bark Town": "Bourg Geon", "Cherrygrove City": "Ville Griotte", "Violet City": "Mauville",
    "Azalea Town": "Écorcia", "Goldenrod City": "Doublonville", "Ecruteak City": "Rosalia",
    "Olivine City": "Oliville", "Cianwood City": "Irisia", "Mahogany Town": "Acajou",
    "Blackthorn City": "Ébènelle", "Lake Of Rage": "Lac Colère", "Mt Silver": "Mont Argenté",
    "Ruins Of Alph": "Ruines d'Alpha", "National Park": "Parc Naturel", "Sprout Tower": "Tour Chétiflor",
    "Bell Tower": "Tour Carillon", "Burned Tower": "Tour Cendrée", "Union Cave": "Caves Jumelles",
    "Slowpoke Well": "Puits Ramoloss", "Ilex Forest": "Bois aux Chênes", "Mount Mortar": "Mont Creuset",
    "Ice Path": "Route de Glace", "Whirl Islands": "Tourb'Îles", "Dark Cave": "Antre Noir",
    "Dragons Den": "Antre du Dragon", "Tohjo Falls": "Chutes Tohjo", "Battle Frontier": "Zone de Combat",
    "Safari Zone": "Parc Safari", "Indigo Plateau": "Plateau Indigo", "Pallet Town": "Bourg Palette",
    "Viridian City": "Jadielle", "Pewter City": "Argenta", "Cerulean City": "Azuria",
    "Lavender Town": "Lavanville", "Vermilion City": "Carmin sur Mer", "Celadon City": "Céladopole",
    "Fuchsia City": "Parmanie", "Cinnabar Island": "Cramois'Île", "Saffron City": "Safrania",
    "Mount Moon": "Mont Sélénite", "Diglett Cave": "Grotte Taupiqueur", "Cerulean Cave": "Caverne Azurée",
    "Power Plant": "Centrale", "Seafoam Islands": "Îles Écume", "Viridian Forest": "Forêt de Jade",
    "Rock Tunnel": "Grotte", "Victory Road": "Route Victoire", "Pokemon League": "Ligue Pokémon",
    "Safari Zone Gate": "Entrée du Parc Safari", "Mount Silver Cave": "Grotte du Mont Argenté",
    "Olivine Lighthouse": "Phare d'Oliville", "Goldenrod Radio Tower": "Tour Radio", "Cliff Cave": "Grotte Falaise",
}
# The race pages' regions: their blocks of the outdoors' grid across (Johto west of New Bark Town's
# column 21, Kanto east of it, as the Pokegear's own map has them), with a block either side.
REGIONS = [{"name": "Johto", "x": [0, 27]}, {"name": "Kanto", "x": [21, 47]}]
OUTDOORS = "NARC_map_matrix_map_matrix_0000_EVERYWHERE_bin"  # (matrix 0: the outdoors' grid)


def readable(const: str) -> str:
    return " ".join(WORDS.get(w, w if re.match(r"^B?\d+F$|^\d+$", w) else w.capitalize()) for w in const.split("_"))


def main(decomp: Path, out: Path) -> None:
    headers = {}
    for const, body in re.findall(r"\[MAP_(\w+)\]\s*=\s*\{(.*?)\n\s*\},", (decomp / "src/data/map_headers.h").read_text(), re.S):
        field = lambda key: (re.search(r"\.%s\s*=\s*(\w+)" % key, body) or [None, ""])[1]
        headers[const] = {"sec": field("mapsec").replace("MAPSEC_", ""), "type": field("mapType").replace("MAP_TYPE_", ""),
                          "outdoors": field("matrixId") == OUTDOORS}
    # (The maps that have a header: maps.h also counts them, MAP_ID_MAX.)
    maps = {int(n): c for c, n in re.findall(r"#define MAP_(\w+)\s+(\d+)", (decomp / "include/constants/maps.h").read_text())
            if c in headers}
    count = max(maps) + 1
    assert sorted(maps) == list(range(count)) and len(headers) == count, (count, len(headers))
    # Each map section's own outdoor map: its town or route (the first such), whose name it takes.
    home = {}
    for i in range(count):
        h = headers[maps[i]]
        if h["type"] in ("CITY_TOWN", "ROUTE") and h["outdoors"]:
            home.setdefault(h["sec"], i)
    names, kinds, parent, spots = [], [], [], []
    for i in range(count):
        const, h = maps[i], headers[maps[i]]
        sec = readable(h["sec"])
        base = home.get(h["sec"])
        if i < 2:
            name = readable(const)  # (Everywhere, the outdoors' filler blocks, and Nothing: no place)
        elif base == i:
            name = sec
        elif base is not None and const.startswith(maps[base] + "_"):
            name = sec + " " + readable(const[len(maps[base]) + 1:])  # (a building or half of its town or route)
        else:
            name = readable(const)
        names.append(name)
        kinds.append({"CITY_TOWN": "town", "ROUTE": "route"}.get(h["type"], "other") if h["outdoors"] and i >= 2 else "other")
        parent.append(base if base is not None and base != i and h["type"] == "INTERIOR" else None)
        # (The outdoors' other places worth a name on the map: those the game counts as routes
        # without being one, as the Lake of Rage, and its own places that are no town or route.)
        if i < 2:  # (Everywhere and Nothing: no place)
            pass
        elif h["outdoors"] and base == i and kinds[-1] == "route" and not name.startswith("Route "):
            spots.append(name)
        elif h["outdoors"] and kinds[-1] == "other" and h["type"] not in ("INVALID", "UNDERGROUND") and "Unused" not in name:
            spots.append(name)
    table = {"source": "pret/pokeheartgold include/constants/maps.h and src/data/map_headers.h, names made readable",
             "names": names, "kinds": kinds, "parent": parent, "french": FRENCH,
             "town_like": ["Indigo Plateau"], "spots": sorted(set(spots) - {"Indigo Plateau"}), "regions": REGIONS}
    out.write_text(json.dumps(table, ensure_ascii=False), encoding="utf-8")
    print("%d maps: %d towns, %d routes, %d spots" % (count, kinds.count("town"), kinds.count("route"), len(set(spots))))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
