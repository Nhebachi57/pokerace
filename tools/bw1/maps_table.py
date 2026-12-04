#!/usr/bin/env python3
"""Makes Black and White's maps' table for the race pages (pokerace/web/bw1_maps.json), as
tools/bw2/maps_table.py makes Black 2 and White 2's: each zone's readable name, whether it is a town, a
route or another place, and the town or route a building is in. From the zones' headers of the
organiser's ROM of Black or White (one is enough: they have the same zones) and the place names below:
numbers and names only, nothing of the game itself goes in the table.

    python3 tools/bw1/maps_table.py <black-or-white.nds> pokerace/web/bw1_maps.json

The decompilation (aletheia, src/game/arm9/zonedata.c) has no names for the zones, but each zone's
header says its place's name: the zone headers are member 0 of a/0/1/2, 48 bytes a zone (427 in Black),
with the matrix at +0x04, the parent zone at +0x18 and the place name in the low 10 bits of +0x1A. The
place names are the fifth generation's (the same numbers in all four games: a Pokemon's met location),
in English and in French as PKHeX lists them (PKHeX.Core/Resources/text/locations/gen5, 0 to 116:
Black 2's new places come after). A zone is a town or a route when the overworld's grid (matrix 0)
holds it and it is in no other zone; a zone with its parent's place name is "Inside" it (a house, a
Pokemon Center).
"""
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pokerace"))
import games    # noqa: E402
import terrain  # noqa: E402

ZONES = "a/0/1/2"
# (Two u8s; area, matrix, scripts, init scripts, texts; four seasons' music; encounters, events, parent,
# place name, weather, effects, camera area, padding; the start position.)
HEADER = struct.Struct("<BB5H4H8H3i")
assert HEADER.size == 0x30
MATRIX, PARENT, PLACE = 3, 13, 14  # (HEADER's fields: matrixId, parentZoneId, the place name's u16)
PLACE_BITS = 0x3FF
OVERWORLD = 0

# The fifth generation's place names, English and French (PKHeX's text_bw2_00000_en/_fr, 0 to 116).
# (3 is a player's own place, "<name>'s <place>": no zone has it.)
PLACES = [
    ('', ''), ('Mystery Zone', 'Endroit Mystérieux'), ('Faraway place', 'Endroit Lointain'), ('', ''),
    ('Nuvema Town', 'Renouet'), ('Accumula Town', 'Arabelle'), ('Striaton City', 'Ogoesse'),
    ('Nacrene City', 'Maillard'), ('Castelia City', 'Volucité'), ('Nimbasa City', 'Méanville'),
    ('Driftveil City', 'Port Yoneuve'), ('Mistralton City', 'Parsemille'), ('Icirrus City', 'Flocombe'),
    ('Opelucid City', 'Janusia'), ('Route 1', 'Route 1'), ('Route 2', 'Route 2'), ('Route 3', 'Route 3'),
    ('Route 4', 'Route 4'), ('Route 5', 'Route 5'), ('Route 6', 'Route 6'), ('Route 7', 'Route 7'),
    ('Route 8', 'Route 8'), ('Route 9', 'Route 9'), ('Route 10', 'Route 10'), ('Route 11', 'Route 11'),
    ('Route 12', 'Route 12'), ('Route 13', 'Route 13'), ('Route 14', 'Route 14'), ('Route 15', 'Route 15'),
    ('Route 16', 'Route 16'), ('Route 17', 'Chenal 17'), ('Route 18', 'Route 18'), ('Dreamyard', 'Vestiges du Rêve'),
    ('Pinwheel Forest', "Forêt d'Empoigne"), ('Desert Resort', 'Désert Délassant'), ('Relic Castle', 'Château Enfoui'),
    ('PWT', 'PWT'), ('Chargestone Cave', 'Grotte Électrolithe'), ('Twist Mountain', 'Mont Foré'),
    ('Dragonspiral Tower', 'Tour Dragospire'), ('Victory Road', 'Route Victoire'), ('Lacunosa Town', 'Entrelasque'),
    ('Undella Town', 'Vaguelone'), ('Anville Town', 'Rotombourg'), ('Pokémon League', 'Ligue Pokémon'),
    ("N's Castle", 'Palais de N'), ('Royal Unova', "L'Étoile d'Unys"), ('Gear Station', 'Engrenage du Métro'),
    ('Battle Subway', 'Métro de Combat'), ('Musical Theater', 'Music-Hall'), ('Black City', 'Ville Noire'),
    ('White Forest', 'Forêt Blanche'), ('Unity Tower', 'Tour Union'), ('Wellspring Cave', 'Veine Souterraine'),
    ('Mistralton Cave', 'Grotte Parsemille'), ('Rumination Field', 'Clairière Réflexion'),
    ('Celestial Tower', 'Tour des Cieux'), ('Moor of Icirrus', 'Tourbière Flocombe'), ('Shopping Mall', 'Centre Commercial'),
    ("Challenger's Cave", "Antre d'Entraînement"), ('Poké Transfer Lab', 'Laboratoire Fret'),
    ('Giant Chasm', 'Grotte Cyclopéenne'), ('Liberty Garden', 'Île Liberté'), ('P2 Laboratory', 'Labo P2'),
    ('Skyarrow Bridge', 'Pont Sagiciel'), ('Driftveil Drawbridge', 'Pont Yoneuve'), ('Tubeline Bridge', 'Pont Ferroviaire'),
    ('Village Bridge', 'Pont du Hameau'), ('Marvelous Bridge', "Pont de l'Inconnu"), ('Entralink', 'Heylink'),
    ('Abundant Shrine', 'Autel Abondance'), ('Undella Bay', 'Baie Vaguelone'), ('Lostlorn Forest', 'Bois des Illusions'),
    ('Trial Chamber', 'Salle Épreuve'), ('Guidance Chamber', 'Espace Guide'), ('Entree Forest', 'Forêt du Heylink'),
    ('Nimbasa City', 'Méanville'), ('Driftveil City', 'Port Yoneuve'), ('Mistralton City', 'Parsemille'),
    ('Icirrus City', 'Flocombe'), ('Opelucid City', 'Janusia'), ('Nuvema Town', 'Renouet'), ('White Forest', 'Forêt Blanche'),
    ('Black City', 'Ville Noire'), ('Cold Storage', 'Hangar Frigorifique'), ('Chargestone Cave', 'Grotte Électrolithe'),
    ('Twist Mountain', 'Mont Foré'), ('Dragonspiral Tower', 'Tour Dragospire'), ('Giant Chasm', 'Grotte Cyclopéenne'),
    ('Driftveil Drawbridge', 'Pont Yoneuve'), ('Tubeline Bridge', 'Pont Ferroviaire'), ('Village Bridge', 'Pont du Hameau'),
    ('Marvelous Bridge', "Pont de l'Inconnu"), ('Route 5', 'Route 5'), ('Route 6', 'Route 6'), ('Route 7', 'Route 7'),
    ('Route 8', 'Route 8'), ('Route 9', 'Route 9'), ('Route 11', 'Route 11'), ('Route 12', 'Route 12'),
    ('Route 13', 'Route 13'), ('Route 14', 'Route 14'), ('Route 15', 'Route 15'), ('Route 16', 'Route 16'),
    ('Lacunosa Town', 'Entrelasque'), ('Undella Town', 'Vaguelone'), ('Accumula Gate', 'Porte Arabelle'),
    ('Undella Gate', 'Porte Vaguelone'), ('Nacrene Gate', 'Porte Maillard'), ('Castelia Gate', 'Porte Volucité'),
    ('Nimbasa Gate', 'Porte Méanville'), ('Opelucid Gate', 'Porte Janusia'), ('Black Gate', 'Porte Noire'),
    ('White Gate', 'Porte Blanche'), ('Bridge Gate', 'Porte de Pont'), ('Route Gate', 'Porte de Route'),
    ('Abyssal Ruins', 'Ruines des Abysses'),
]


def headers(path) -> list:
    """The ROM's zone headers, as HEADER's tuples."""
    with open(path, "rb") as f:
        code = terrain._read(f, 0x0C, 4).decode("latin-1")
        if games.family_key(code) != "IRB":
            raise SystemExit("%s is not Black or White (%s)" % (path, code))
        files = terrain.rom_files(f)
        if ZONES not in files:
            raise SystemExit("no zone headers in this ROM")
        start, end = terrain.narc_members(f, files[ZONES][0])[0]
        data = terrain._read(f, start, end - start)
    return list(HEADER.iter_unpack(data[:len(data) - len(data) % HEADER.size]))


def table(zones: list) -> dict:
    count = len(zones)
    place = [z[PLACE] & PLACE_BITS for z in zones]
    own = [PLACES[p][0] if p < len(PLACES) else "" for p in place]
    # (A zone of its own is its own parent, or one past the zones: none.)
    parent = [z[PARENT] if z[PARENT] != i and z[PARENT] < count else None for i, z in enumerate(zones)]
    names, kinds, spots = [], [], set()
    for i, z in enumerate(zones):
        base = parent[i]
        name = own[base] + " Inside" if base is not None and own[i] and own[i] == own[base] else own[i]
        names.append(name)
        outdoors = z[MATRIX] == OVERWORLD and base is None and bool(name)
        kind = "route" if outdoors and name.startswith("Route ") else \
            "town" if outdoors and name.endswith((" City", " Town")) else "other"
        kinds.append(kind)
        if outdoors and kind == "other":
            spots.add(name)
    french = {en: fr for en, fr in PLACES if en and en != fr}
    return {"source": "the zone headers of a Black or White ROM (a/0/1/2) and PKHeX's fifth generation place names",
            "names": names, "kinds": kinds, "parent": parent, "french": french, "spots": sorted(spots)}


def main(rom: Path, out: Path) -> None:
    t = table(headers(rom))
    out.write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
    print("%d zones: %d towns, %d routes, %d spots, %d inside another" % (
        len(t["names"]), t["kinds"].count("town"), t["kinds"].count("route"), len(t["spots"]),
        sum(p is not None for p in t["parent"])))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
