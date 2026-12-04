"""A Black 2 hack's Mega Stones (Pokemon Boundless Black 2, IMWE: items 639 to 730), and the badge's
gift: at each badge won, the choice of one of three on the player's page (strategy._offer_stone),
for the Pokemon alive in their party that can Mega Evolve and whose stone they were not given yet.
Read from the hack's ROM: each stone's Pokemon (arm9, after FORM_ITEMS_START), by its national
number, and its French name (a/0/0/2, file 64).
"""
from __future__ import annotations

FIRST, LAST = 639, 730
# (item, national species, French name)
STONES = (
(639, 94, 'Ectoplasmite'),
    (640, 282, 'Gardevoirite'),
    (641, 181, 'Pharampite'),
    (642, 3, 'Florizarrite'),
    (643, 6, 'Dracaufite X'),
    (644, 9, 'Tortankite'),
    (645, 150, 'Mewtwoïte X'),
    (646, 150, 'Mewtwoïte Y'),
    (647, 257, 'Braségalite'),
    (648, 308, 'Charminite'),
    (649, 229, 'Démolossite'),
    (650, 306, 'Galekingite'),
    (651, 354, 'Branettite'),
    (652, 248, 'Tyranocivite'),
    (653, 212, 'Cizayoxite'),
    (654, 127, 'Scarabruite'),
    (655, 142, 'Ptéraïte'),
    (656, 448, 'Lucarite'),
    (657, 460, 'Blizzarite'),
    (658, 115, 'Kangourexite'),
    (659, 130, 'Léviatorite'),
    (660, 359, 'Absolite'),
    (661, 6, 'Dracaufite Y'),
    (662, 65, 'Alakazamite'),
    (663, 214, 'Scarhinoïte'),
    (664, 303, 'Mysdibulite'),
    (665, 310, 'Élecsprintite'),
    (666, 445, 'Carchacrokite'),
    (667, 380, 'Latiasite'),
    (668, 381, 'Latiosite'),
    (669, 260, 'Laggronite'),
    (670, 254, 'Jungkite'),
    (671, 302, 'Ténéfixite'),
    (672, 334, 'Altarite'),
    (673, 475, 'Gallamite'),
    (674, 531, 'Nanméouïte'),
    (675, 376, 'Métalossite'),
    (676, 319, 'Sharpedite'),
    (677, 80, 'Flagadossite'),
    (678, 208, 'Steelixite'),
    (679, 18, 'Roucarnagite'),
    (680, 362, 'Oniglalite'),
    (681, 719, 'Diancite'),
    (682, 323, 'Caméruptite'),
    (683, 428, 'Lockpinite'),
    (684, 373, 'Drattakite'),
    (685, 15, 'Dardargnite'),
    (686, 36, 'Mélodelfite'),
    (687, 71, 'Empiflorite'),
    (688, 121, 'Starossite'),
    (689, 149, 'Dracolossite'),
    (690, 154, 'Méganiumite'),
    (691, 160, 'Aligatueurite'),
    (692, 227, 'Airmurite'),
    (693, 478, 'Momartikite'),
    (694, 485, 'Heatranite'),
    (695, 491, 'Darkraïte'),
    (696, 500, 'Roitiflamite'),
    (697, 530, 'Minotaupite'),
    (698, 545, 'Brutapodite'),
    (699, 560, 'Baggaïdite'),
    (700, 604, 'Ohmassacrite'),
    (701, 609, 'Lugulabrite'),
    (702, 652, 'Blindépiquite'),
    (703, 655, 'Goupelinite'),
    (704, 658, 'Amphinolite'),
    (705, 668, 'Néméliosite'),
    (706, 670, 'Floettite'),
    (707, 687, 'Sepiatrocite'),
    (708, 689, 'Golgopathite'),
    (709, 691, 'Kravarekite'),
    (710, 701, 'Brutalibrite'),
    (711, 718, 'Zygardite'),
    (712, 780, 'Draïeulite'),
    (713, 807, 'Zeraorite'),
    (714, 870, 'Hexadronite'),
    (715, 26, 'Raichuïte X'),
    (716, 26, 'Raichuïte Y'),
    (717, 358, 'Éokite'),
    (718, 359, 'Absolite Z'),
    (719, 398, 'Étouraptorite'),
    (720, 445, 'Carchacrokite Z'),
    (721, 448, 'Lucarite Z'),
    (722, 623, 'Golemastokite'),
    (723, 678, 'Mistigrixite'),
    (724, 740, 'Crabominablite'),
    (725, 768, 'Sarmuraïte'),
    (726, 801, 'Magearnite'),
    (727, 952, 'Scovilainite'),
    (728, 998, 'Glaivodite'),
    (729, 978, 'Nigirigonite'),
    (730, 970, 'Floréclatite')
)
NAMES = {item: name for item, _, name in STONES}
CHOICES = 3


def options(party_species, given, rng, count: int = CHOICES) -> list:
    """`count` stones not `given` yet: those of the party's species first (shuffled), then others at
    random to make up the count."""
    alive = set(party_species)
    left = [item for item, _, _ in STONES if item not in given]
    mine = [item for item, species, _ in STONES if species in alive and item not in given]
    rng.shuffle(mine)
    rest = [item for item in left if item not in mine]
    return mine[:count] + rng.sample(rest, min(len(rest), count - len(mine[:count])))
