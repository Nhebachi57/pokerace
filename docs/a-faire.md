# PokéRace : à faire

La seule liste de ce qui reste à faire (6 novembre 2026). Elle remplace `PokeRace-a-faire.md` et
`docs/prochaine-session.md`. Claude la lit au début de chaque session (`CLAUDE.md` l'inclut). Une
chose faite sort de la liste ; ce qui a été vérifié va dans `docs/multiplayer.md` et, si les
joueurs le voient, dans `CHANGELOG.md`. La course se joue sur PC seulement : rien pour la Switch ici.

## Ce que toi seul peux essayer

Il faut un deuxième PC, des amis ou une partie que Claude n'a pas.

- [ ] Une première vraie course en ligne avec les amis, du début à la fin. (Le duel au Club Wi-Fi
      avec un ami est validé, fin octobre ; l'aller-retour au Club fait par le jeu, le duel avant le
      récap et le Pal Pad rempli par le relais, essayés sans fenêtre les 21 et 22 novembre sur
      Noir 2 et Blanc 2.)
- [ ] Le résultat du duel vu par le jeu (22 novembre), dans un vrai duel entre deux PC : le
      gagnant récompensé tout seul et les boutons de la page partis ; un « Non » à la connexion du
      Club qui perd le duel. Couverts par les tests du relais ; sur un même PC, deux jeux ne se
      trouvent jamais au Club. Si le jeu ne le voit pas, `game.log` dit « [pokerace] club: ».
- [ ] L'arrivée de Noir / Blanc (Ghetis battu) : aucune partie de test à la Ligue, et tu ne veux pas
      en faire une. Le jeu la voit par la même fonction que Noir 2 (`EventGameClear_Create`),
      essayée le 6 novembre, et le relais comme celle de HeartGold.
- [ ] Dans une vraie course avec le nouveau jeu : la ligne jaune « d'où vient l'effet » et le récap
      de la pause. Vus le 21 novembre sur Noir 2 sans fenêtre, avec un relais de test.
- [ ] Le chromatique attitré du Soul-Link (22 novembre) dans une vraie course : le chromatique de
      l'un, puis celui du coéquipier dans la même zone, liés. Essayé sans fenêtre sur Blanc (Route
      1 : chromatique sur la carte dite, rien ailleurs) et couvert par les tests du relais.
- [ ] Les œufs dans une vraie course : un œuf de la roue qui éclot en marchant, et en Soul-Link la
      paire d'œufs liée. Essayés sans fenêtre le 30 novembre sur les 7 jeux, une ROM v3, en
      Soul-Link à deux jeux et équipe pleine (`docs/multiplayer.md`, « Œufs ») ; reste à les voir
      dans une vraie course, à l'écran.
- [ ] Donner à chacun sa ROM de la prochaine course, sur Noir 2+ (Pokémon Boundless Black 2) :
      24 ROM dans `ROM course Noir 2+/` (« Noir 2+ random 1 » à 24), faites le 2 décembre avec le
      randomiseur de la course v1.1.0, plus la sauvegarde de départ `black2plus.sav`. Tout le monde
      joue Noir 2+. Le guide décrit ses règles (2 décembre).
- [ ] La machine à CT dans une vraie course (25 novembre) : la CT choisie sur la page Joueur,
      vue dans la poche CT du sac. Sans fenêtre, les 7 jeux envoient leurs CT (une ROM v3 aussi) et
      reçoivent la CT (« effect item: done ») ; pas encore vue dans le sac à l'écran.
- [ ] Le niveau 50 forcé au Club Wi-Fi (25 novembre) dans un vrai duel Noir 2 / Blanc 2 : choisir
      « Free » et voir les Pokémon au niveau 50 (Noir / Blanc aussi, même crochet). Si non,
      `game.log` dit « [pokerace] club: ».

- [ ] Sur Noir 2+ en vraie course (3 décembre) : la Méga-Gemme au choix à chaque badge, vue dans la
      poche Objets du sac, et un œuf ou un légendaire de la 6e à la 9e génération reçu au bon
      Pokémon (le jeu convertit le numéro national). Couverts par les tests du relais seulement.

## Ce que Claude peut essayer sans fenêtre

Avec les sauvegardes terminées de `test/rocs`.

- [ ] « Pharmacie fermée » (`nohealitems`) sur Noir 2 / Blanc 2 : les baies de soin tenues pas
      mangées. Essayé sur SoulSilver, Platine et Blanc. Sur Noir 2, le crochet est posé
      (`ItemEvent_AddItemCore`) mais aucun combat n'a pu commencer le 13 novembre (voir
      `docs/multiplayer.md`) : il faut d'abord un état devant des herbes, ou devant Anis à la Ligue.
- [ ] Jamais vérifiés en jeu sur Platine :
  - les commandes inversées ;
  - l'équipe mélangée ;
  - les badges sur une partie qui en a déjà ;
  - les objets des paliers supérieurs (Hyper Potion, Hyper Ball, Rappel Max) ajoutés au sac ;
  - une case événement déclenchée en marchant dessus (couverte par les tests du serveur).

## Dans le code

- [ ] `pokerace/server.py` dépasse 800 lignes : en sortir les pages HTTP ou l'organisation.
- [ ] Le duel lancé tout seul au Club Wi-Fi en Noir 2 / Blanc 2 : il faudrait des appuis simulés
      dans le Club, fragiles ; à voir après la première vraie course. Le reste des duels dans le jeu est
      fait (`docs/multiplayer.md`, « Duels »).
- [ ] La laisse du Soul-Link en HeartGold / SoulSilver (accord du 21 novembre, après la course de
      Noir 2 / Blanc 2) : après le 8e badge, le légendaire obligatoire avant la Ligue sépare le duo,
      Ho-Oh en haut de la Tour Carillon (Rosalia) et Lugia aux Îles Tourbillon (Route 41), à environ
      190 cases (160 à 256, mesuré sur la grille de la ROM HeartGold). Ne plus compter la laisse
      (`Hub._leash`) quand les deux coéquipiers ont 8 badges et sont encore à Johto ; elle revient
      au 9e badge ou dès que l'un est à Kanto. Les autres jeux n'en ont pas besoin.

## En attente

- [ ] L'écran resté noir après une fin d'épisode dans le sac : pas reproduit en 5 essais. S'il
      revient, garder le `game.log` de la partie.

## Pour tester

- Les sauvegardes terminées des 7 jeux sont dans `test/rocs` ; `black2-ligue.sav` est sur la place
  de la Ligue.
- HeartGold / SoulSilver, dans `test/hgss/` :
  - états : `ss_t.st` (Route 29), `ss_u.st` (hautes herbes), `ss_x.st` (labo d'Orme),
    `ss_rv1.st` / `ss_rv5.st` (avant et après un Rappel de la roue) ;
  - outils : `fx_relay.py`, `race.ps1`, `sheet.py`, `walk_to.py`.
- Noir / Blanc, Noir 2 / Blanc 2, dans `test/bw/` :
  - états : `b2_i1.st`, `w2_i1.st`, `w_i1.st` (chambres), `w_starter.st`, `w_town.st`, `w_c8.st`
    (Route 1, hautes herbes) ;
  - entrées depuis `w_c8.st` : `w_n3.txt`, `w_q2.txt`, `w_q3.txt` ;
  - outils : `race.ps1`, `walk.ps1`, `peers_relay.py`, `view_relay.py`.
- Les tests du relais : `cd pokerace && python -m unittest discover .`
- Pour compter les rencontres dans `game.log` : les lignes « wild battle ».

## Choix du joueur à garder

- Pas d'événement qui retire ou divise l'expérience, et pas d'effet de vitesse. La vitesse du jeu
  se règle pour tous (×1, ×2, ×3), pause bug comprise ; seul un duelliste repasse à ×1 (pas de
  risque sur le lien du Club Wi-Fi). Les durées des effets ne dépendent jamais d'elle.
- L'épisode fou ne s'annonce aux joueurs qu'au 2e événement de son propre épisode (l'organisateur
  le voit dès le 1er). Les épisodes fou et bipolaire peuvent tomber ensemble.
- Un événement déjà sorti ne revient qu'une fois tous les autres sortis.
- En Nuzlocke : un seul chromatique capturable par zone ; en Soul-Link, celui de l'un en donne un
  attitré au coéquipier dans la même zone (son prochain sauvage là-bas), et les deux sont liés
  (22 novembre). Un légendaire des herbes est un sauvage comme un autre (zone faite : pas de
  capture, sauf chromatique). « Captures interdites » n'y sort jamais,
  ni en Soul-Link. Un Pokémon donné compte comme la rencontre de la zone où on le reçoit (un
  bâtiment avec sa ville) : mis K.O. si elle est faite, sauf chromatique ; les œufs sont libres.
- Le légendaire ne vient que de la série de missions : au 4e succès d'affilée par défaut (réglable,
  0 : jamais), 3 au choix, dans un œuf légendaire (2500 pas) qui éclot au niveau du meilleur
  Pokémon du joueur. En Soul-Link, il n'est utilisable que quand le coéquipier a le sien.
- Les œufs (21 novembre) : commun 300 pas, peu commun 600, rare 1000 (un starter), épique 1500 (un
  pseudo-légendaire), plus rares avec les badges ; jamais légendaires par la roue. Ils viennent de
  la case « Œuf » de la roue, des cases et des missions, et éclosent au niveau du meilleur Pokémon.
  En Soul-Link, le coéquipier en reçoit un de la même rareté et les deux Pokémon sont liés. En
  Nuzlocke, un œuf n'est pas la rencontre de la zone.
- En Nuzlocke, la case Rappel donne UN SEUL Rappel Max, à tous les paliers, jamais plus (même
  doublé, en coffre, à l'enchère). En Soul-Link, le coéquipier en reçoit un aussi pour son Pokémon
  lié ; le duo choisit à deux la paire à ranimer (page Joueur, « Liens Soul-Link »).
- La laisse du Soul-Link : 96 cases par défaut, « jouable mais pas de solo run ».
- En Soul-Link, une 1re rencontre ratée tue le Pokémon lié du coéquipier dans la zone ; s'il n'y
  est pas encore passé, sa 1re rencontre là ne se capture pas. Aucune limite de temps pour capturer
  (jugé à la vraie fin du combat), et un Pokémon capturé est utilisable tout de suite, même sans
  paire encore (coéquipier en combat, équipe pleine) : 21 novembre. Une Deuxième chance ratée compte pareil. Une Deuxième chance là où la
  1re rencontre était ratée ranime le Pokémon du coéquipier mort de ce raté (K.O. jusqu'à la
  nouvelle capture) ; jamais un Pokémon mort en combat. Si le coéquipier y avait été refusé pour
  ce raté, la zone se rouvre pour lui aussi.
- Les missions : un détour, jamais sur le chemin de l'aventure, toujours faisable dans l'épisode.
- Le Duel fraternel :
  - à deux équipes, les coéquipiers des deux duellistes s'affrontent aussi ;
  - à trois camps ou plus, les duels sont tirés au sort entre tous ;
  - pas de paris en 2v2.
- Le joueur jouera avec des ROM randomisées. Les événements qui changent l'espèce passent
  par-dessus, et la liste des « rares » se choisit par jeu sur la page d'organisation.
- Les duels (21 novembre) : un par épisode au plus, joué à la pause de fin d'épisode pour ne pas
  casser le rythme. L'enjeu : un bonus gardé du perdant, ou son malus choisi par le gagnant ; plus
  d'argent.
- Le bingo reste tel quel (21 novembre). Une nouvelle partie garde la grille de l'épisode et sa
  progression ; seules ses cases locales changent.
- Tout doit être clair en jeu : chaque effet dit d'où il vient, et chaque pause de fin d'épisode
  montre ce qui s'est passé.
