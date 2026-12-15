# PokéRace : le multijoueur

Plusieurs joueurs sur le même jeu officiel (leur propre ROM), chacun sur son PC, qui se voient sur
la carte. Les combats 1v1 et 2v2 entre joueurs viendront ensuite. Premier jeu : **Pokémon Platine (US, CPUE)**. Le reste est prévu
pour s'étendre à tous les jeux DS, de Diamant/Perle à Noir 2/Blanc 2.

## Comment ça marche

```
 PC de Sacha                          serveur PokéRace                     PC d'Olga
 ┌──────────────────────┐   TCP      ┌──────────────────┐     TCP    ┌──────────────────────┐
 │ jeu (melonDS)        │ ─────────▶ │ pokerace/        │ ◀───────── │ jeu (melonDS)        │
 │  mp_game.h lit la    │  position  │ server.py        │  position  │                      │
 │  carte, la case, la  │ ◀───────── │ salles de 4 max  │ ─────────▶ │ multiplayer.h dessine│
 │  caméra en mémoire   │ les autres │ pages web        │ les autres │ Sacha à sa place     │
 └──────────────────────┘            └──────────────────┘            └──────────────────────┘
                                             │ http://serveur:8080/
                                             ▼
                                      page « PokéRace en direct »
```

- **`frontend/mp_game.h`** lit la position du joueur dans la mémoire du jeu, sans rien modifier.
  Pour Platine, on se branche sur `FieldSystem_UpdateLocationToPlayerPosition`, que le jeu appelle
  à chaque image sur la carte : son premier argument est le `FieldSystem`. On y lit ensuite :
  - la carte (`Location`) ;
  - la case et la position fine (`PlayerAvatar` → `MapObject`) ;
  - la caméra (`Camera`).

  Les décalages viennent de la décompilation pret/pokeplatinum et sont commentés dans le fichier.
- **`frontend/mp_net.cpp`** est la connexion au serveur. Elle tourne sur son propre thread, pour
  qu'une coupure réseau ne bloque jamais le jeu. Elle se reconnecte toute seule.
- **`frontend/multiplayer.h`** :
  - envoie la position 15 fois par seconde ;
  - reçoit celle des autres ;
  - les dessine par-dessus l'image, au bon endroit, avec la caméra du jeu (même projection que
    `NNS_G3dGlbPerspective`, y compris sur les côtés de la vue large) ;
  - les cache derrière le décor avec la profondeur du monde quand la carte graphique le dessine ;
  - lisse leurs déplacements.
- **`pokerace/server.py`** est le relais. Il est en Python sans dépendance et gère des salles de
  4 joueurs maximum. Il refuse les autres jeux, les noms en double et les messages invalides, et
  limite le débit. Les deux versions d'une paire jouent ensemble (HeartGold et SoulSilver, Noir et
  Blanc, Noir 2 et Blanc 2 ; Platine seule) : `pokerace/games.py` dit les paires et ce qui change
  de l'une à l'autre (badges jusqu'à l'arrivée, régions, espèces, table des cartes). Les pages sont dans `pokerace/web/` : `player.html` (les joueurs) et `admin.html` (l'organisation).

## Essayer

1. Sur un PC, lancer le serveur : `python pokerace/server.py`. Ports : 4747 pour les jeux, 8080 pour
   les pages (joueurs et organisation). Sur Internet, donne-lui un mot de passe : sous PowerShell,
   `$env:POKERACE_PASSWORD="ton-mot-de-passe"` avant de le lancer.
2. À côté du `settings.cfg` du jeu, créer un fichier `pokerace.cfg` :
   ```
   server=192.168.1.20:4747
   room=RACE1
   name=SACHA
   password=ton-mot-de-passe
   ```
   Sans ce fichier, le jeu fonctionne exactement comme avant. Il active aussi le Wi-Fi du jeu pour
   les combats (voir plus bas) : `wifi=off` pour le couper, `wfc_dns=` pour un autre service.
3. Lancer Platine. En bas à gauche apparaît « POKERACE RACE1 2 PLAYERS ». Les autres joueurs
   de la salle qui sont sur la même carte apparaissent avec le sprite de Lucas ou d'Aurore, lu
   dans ta ROM au lancement. Ils marchent et regardent dans leur direction. Pour les distinguer
   de ton propre personnage, chacun a un contour, une ombre et une étiquette à son nom dans sa
   couleur de joueur. Sans les sprites (ROM illisible, autre jeu), ce sont des silhouettes de
   couleur. Cette couleur est la même sur les pages et dans les jeux, et chacun garde la sienne
   toute la partie (reconnexions, épisodes, redémarrage du relais compris) ; l'organisateur peut
   la changer à côté de l'icône du joueur. Une nouvelle partie (« Remise à zéro », « Finir la partie ») libère
   celles des absents.
4. Pour essayer seul : `python pokerace/fake_player.py --map <carte> --x <x> --z <z> --fy <hauteur>`.
   Copier les valeurs de ta propre ligne dans `/state` (`map`, `x`, `z`, `fy`) : un faux joueur tourne
   alors autour de toi.

Tests du serveur : `python -m unittest discover pokerace` (15 tests).

## Jouer en ligne, de loin

Seules des positions circulent, 15 fois par seconde et par joueur. Avec ~250 ms de délai (un ami à
l'autre bout du monde), les autres apparaissent avec un quart de seconde de retard, et le lissage masque les à-coups.

Essayé le 6 novembre 2026 : deux parties de Blanc sur un même PC, l'une branchée au relais, l'autre
à travers un relais de délai (265 ms aller-retour, un ami à l'autre bout du monde). Le joueur
« proche » vu du « lointain » marche aussi régulièrement que sans délai (mêmes pas, pas d'à-coups), le
temps de l'épisode s'affiche, la roue tourne et donne son lot, et le temps de jeu ne déclenche
aucune alerte. Sur une connexion qui perd des paquets (400 ms, coupures de 500 ms), l'autre joueur
s'arrête parfois une demi-seconde puis rattrape. Le jeu lui-même ne ralentit jamais (58 images par
seconde dans tous les cas).

Les duels du Club Wi-Fi passent par Wiimmfi et vont d'une console à l'autre, pas par le relais.
Essayés le 6 novembre 2026 entre HeartGold et SoulSilver sur un même PC, avec le programme de test
(voir « Les combats entre joueurs ») : SoulSilver lance l'appel, HeartGold le rejoint, avec un
délai ajouté à ce qu'envoie et reçoit HeartGold.

| Délai de HeartGold (aller-retour) | Amitié déjà confirmée | Arrivée au Wi-Fi | Résultat |
|---|---|---|---|
| aucun | non | ensemble | combat jusqu'au K.O. |
| 80 ms | non | ensemble | combat jusqu'au K.O. |
| 160 ms, vers SoulSilver seulement | non | ensemble | combat jusqu'au K.O. |
| 160 ms, vers les serveurs seulement | non | HeartGold 3 s après | refusé à chaque demande (3 parties) |
| 160 ms, vers les serveurs seulement | non | ensemble | le combat se lance |
| 160 ms | non | HeartGold 5 s avant | HeartGold ne voit pas l'appel |
| 160 ms | oui | HeartGold 3 s après | les tours du combat se jouent |
| 265 ms (l'autre bout du monde) | non | ensemble | combat jusqu'au K.O. |
| aucun | non | HeartGold 21 s après | refusé à chaque demande |
| aucun | oui | HeartGold 20 s après | le combat se lance |

Le délai n'y est pour rien : à 265 ms, le combat se joue jusqu'au K.O. Ce qui compte, c'est
l'amitié. Deux codes ami enregistrés ne suffisent pas : en se connectant au Wi-Fi, chaque console
confirme l'autre si l'autre est déjà en ligne. Celle qui arrive seule ne la
confirme pas de toute la session, et le Club la sert mal :
- si c'est celle qui appelle, la demande arrive (« <nom> wants to join you! »), puis elle coupe au
  dernier moment (« failed to respond ») : avant de garder le joueur, le jeu vérifie que son état
  (« il postule ») va avec le sien, et il n'a aucun état pour un ami non confirmé ;
- si c'est celle qui rejoint, elle ne voit pas l'appel.

Dans les sauvegardes de test, aucune amitié n'était confirmée, et le délai retardait l'arrivée de
HeartGold de 3 secondes : SoulSilver arrivait seul. Une fois l'amitié confirmée, l'ordre d'arrivée
ne compte plus (essayé avec 20 secondes d'écart). Le jeu sauvegarde à chaque entrée au Club : une
amitié confirmée l'est encore la fois suivante, si le jeu n'a pas été quitté sans sauvegarder.

Pour les joueurs, la première fois avec un nouvel ami : entrer au Club en même temps. Si le duel
échoue au dernier moment, ou si l'un ne voit pas l'appel de l'autre, celui qui est arrivé le
premier ressort du Club et revient pendant que l'autre y est encore (déduit des essais, pas
essayé tel quel). En Noir 2 / Blanc 2, le duel amène les deux joueurs au Club en même temps (voir
« Duels »).

Pour héberger une course pas à pas (une commande, le mot de passe et la clé faits tout seuls), voir
[`README.md`](../README.md). Le détail :

Le serveur doit être joignable par tous. Trois façons, de la plus simple à la plus solide :

| Où | Ce qu'il faut faire | Pour |
|---|---|---|
| Chez toi | ouvrir le port TCP 4747 vers ton PC dans ta box ; les autres mettent ton IP publique dans `server=` | gratuit, mais ton PC doit rester allumé |
| Tailscale | chacun installe Tailscale ; tu partages ton PC avec eux ; `server=` prend l'adresse Tailscale (100.x.x.x) | rien à ouvrir, trafic chiffré |
| Petit serveur loué (VPS, quelques €/mois, en Europe) | y lancer `python3 pokerace/server.py` avec `POKERACE_PASSWORD` | toujours allumé, rien chez toi |

Le mot de passe empêche un inconnu de rejoindre la salle. Après 5 erreurs en une minute, une
adresse doit attendre. Le trafic n'est pas chiffré : pour un chiffrement, passer par Tailscale.

Chaque joueur a besoin de :
- un PC Windows ;
- sa propre ROM de **Pokémon Platine US** (CPUE), la seule que le projet de base gère ;
- ce programme (`build-pc-dist/pokemon-ds-wide-pc-windows-x86_64.zip`, avec la ROM dans `roms/`) ;
- son `pokerace.cfg`.

### Avec Tailscale, pas à pas (côté organisateur)

1. **Tailscale sur ton PC :** installe-le depuis https://tailscale.com/download et connecte-toi.
   Ton PC reçoit une adresse en 100.x.x.x.
2. **Le serveur, réservé à toi et à Tailscale :** dans PowerShell, depuis le dossier du jeu
   (`build-pc-dist\windows\pokemon-ds-wide`) :
   ```
   $env:POKERACE_PASSWORD="un-mot-de-passe"
   python "<le projet>\pokerace\server.py" --host tailscale --roms roms
   ```
   Il affiche l'adresse à donner (`server=100.x.x.x:4747`). Avec `--host tailscale`, il n'écoute
   que sur ton PC et sur Tailscale : personne d'autre sur ton réseau (une box, un Wi-Fi public)
   ne le voit.
3. **Le pare-feu :** à son premier lancement, Windows demande s'il faut laisser Python accepter
   des connexions. Accepte, réseaux privés et publics : Windows range souvent la carte réseau de
   Tailscale dans les réseaux publics. Si tu as refusé, va dans « Autoriser une application via le
   Pare-feu Windows » et coche les deux cases de Python.
4. **Vérifier de l'extérieur :** sur ton téléphone, Wi-Fi coupé, installe Tailscale avec ton compte
   et ouvre `http://100.x.x.x:8080/`. Si la page de la course s'affiche, tes amis pourront entrer.
5. **Partager ton PC :** dans la console Tailscale (https://login.tailscale.com/admin/machines),
   menu « … » de ton PC, « Share… », puis copie le lien d'invitation. Le partage est gratuit et ne
   donne accès qu'à ce PC, à rien d'autre de ton réseau.
6. **Le paquet pour tes amis :** avec le même mot de passe dans `$env:POKERACE_PASSWORD`, lance
   `python "<le projet>\pokerace\friends.py"` (ajoute `--game IPK` pour une course sur HeartGold et
   SoulSilver : les guides parlent alors de leur ROM, de Red et de leur Club Wi-Fi, à l'étage ;
   `--game ALL` met les deux guides de chaque paire de jeux, `LISEZ-MOI-POKERACE-HGSS.txt`,
   `GUIDE-DUELS-NOIR2-BLANC2.txt`..., pour un paquet qui sert à tous les jeux). Il
   écrit `build-pc-dist\pokerace-amis-windows.zip`, qui contient :
   - le jeu, sans ROM ni sauvegarde ;
   - un `pokerace.cfg` déjà rempli : ton adresse Tailscale, la salle et le mot de passe ;
     chacun n'y change que son nom ;
   - un guide en français, `LISEZ-MOI-POKERACE.txt` : Tailscale, la ROM, le nom, les combats
     au Wi-Fi Club.

   `--room` donne une autre salle, `--server` une autre adresse, `--invite <lien>` (ou
   `$env:POKERACE_TAILSCALE_INVITE`) ton lien d'invitation Tailscale réutilisable, écrit dans les
   guides. Ce lien fait entrer dans ton réseau : il ne va ni dans le dépôt ni sur le site public.
7. **Envoie-leur** le zip en privé (il contient le mot de passe, et le lien Tailscale si tu l'as
   donné ; sinon envoie le lien à part).
   Chacun met sa propre ROM de Platine US dans `roms/`.
8. **Après chaque nouvelle compilation du jeu**, relance `friends.py` : il écrit aussi
   `build-pc-dist\pokerace-maj-windows.zip`, tout le paquet sauf `pokerace.cfg` (programme, SDL2,
   tables de fonctions, guides du jeu de la course), à décompresser par-dessus le dossier d'un ami,
   quel que soit le jeu de sa première course ; sa sauvegarde, ses ROM et ses réglages restent. Chaque jeu
   dit sa version au relais en se connectant (l'heure de son plus récent fichier source, posée par
   `tools/pc/build_all.sh`). Le relais retient la plus récente vue, celle de l'organisateur, et le
   jeu d'un ami plus ancien affiche « JEU ANCIEN : DEMANDE LA MISE A JOUR » dans sa barre d'état ;
   la fenêtre du relais le nomme. Sans cette relance, les deux zips gardent l'ancien jeu, et tes
   amis seraient prévenus même après la mise à jour. Un jeu qui ne dit pas sa version (compilé avant
   le 5 novembre 2026) n'est jamais prévenu. Vérifié le 8 novembre 2026 sans fenêtre : le lanceur
   du jour, sur un relais de test qui avait déjà vu un jeu plus récent, affiche le message en bas
   de l'écran.

Pendant la course, pilote tout depuis `http://localhost:8080/admin` sur ton PC. Tes amis ouvrent
leur page Joueur sur `http://100.x.x.x:8080/` (l'adresse y renvoie). La page d'organisation leur est fermée
sans la clé d'organisation.

## La PokéRace complète : épisodes, carte, cases, roue

**Deux pages**, un menu en haut de chacune pour passer de l'une à l'autre (`pokerace/web/race.js`
pour ce qu'elles partagent). Il n'y a plus de page des spectateurs : `http://<serveur>:8080/` renvoie
sur la page Joueur, ou sur celle d'organisation pour l'organisateur qui ne joue pas (`?jeu=` suit).
Les cases événements ne sont envoyées qu'à l'organisation : `/state` les vide (`events_hidden`) pour
tout autre navigateur, celui d'un joueur déconnecté compris.
- **Joueur** (`/joueur`) : chacun entre avec sa salle, son nom et le mot de passe de la course (ceux
  de son `pokerace.cfg`, son jeu lancé). Depuis un appareil où un jeu est connecté (même adresse,
  celle de Tailscale chez un ami), la page ne propose et n'accepte que ce nom-là (« not your game »
  sinon : `RelayServer._here`), pour qu'un ami n'ouvre pas la page d'un autre (sa mission, ses
  objets) ; un appareil sans jeu, un téléphone, entre au nom de n'importe qui de la salle. Vérifié le
  21 novembre 2026 sur un relais d'essai, deux faux jeux venus de 127.0.0.1 et de 100.64.0.7. Il y voit sa partie (chrono, badges, argent, ses règles, ses
  effets en cours), son duel, son équipe, la carte sans les cases surprises et son journal ; sur
  cette carte, seulement les joueurs que son jeu affiche (« qui voit qui » du mutateur). Son journal
  garde tout ce qui lui est arrivé depuis le début, avec l'épisode : toutes les lignes du journal de
  la salle faites par lui, qui le nomment ou pour tous (`Room.note`, `Room.history`,
  `HISTORY_LENGTH` lignes au plus, gardées dans `rooms.json`, 22 novembre 2026). Sa page reçoit le
  sien et, en Soul-Link 2v2, celui de son coéquipier (`RelayServer._journal_of`), montré à part
  (« Allié », bord doré) ; jamais celui d'un adversaire, ni les lignes de la salle (`log` vide dans
  son `/state`). « Voir : roue et événements » ne garde que les sortes « wheel » et « event »
  (`journalShown`, race.js). Vérifié sur un relais d'essai le 22 novembre 2026. La carte « Musique de ton jeu » est un petit
  lecteur : la musique que son jeu joue (« Route », « Centre Pokémon »... d'après le nom du morceau
  dans les sons de la ROM, affiché dessous), en lecture, en pause dans le jeu (une fanfare) ou pas
  de musique ici, depuis combien de temps, un bouton lecture / pause qui coupe et remet la musique
  du jeu, son volume, et à vitesse normale quand le jeu accélère (les bruitages et les cris ne
  changent pas ; validée par le joueur sur de vraies enceintes, confirmé le 6 novembre 2026). Ce
  sont les réglages du jeu lui-même (FAST FORWARD MUSIC et MUSIC VOLUME du menu
  Échap, gardés dans sa configuration) : le jeu les dit au relais à chaque changement, avec le
  morceau (`{"t":"music","normal":0|1,"off":0|1,"volume":0-100,"song":"SEQ_ROAD_D_D","state":"playing"|"paused"|"none","system_mute":0|1}`,
  `Multiplayer::SyncMusic`, le morceau suivi par `Music::Mirror::Now` même sans la musique à vitesse
  normale ; `system_mute` : le mélangeur de volume de Windows coupe le jeu, lu toutes les 2 secondes
  sans jamais le changer, `frontend/win_mixer.cpp`, et la page dit comment le remettre ;
  `check_song`), la page demande les siens (`POST /player/music`, le même message sans le
  morceau renvoyé au jeu) et montre ce que le jeu dit ensuite (`/player/me`, avec `elapsed` en
  secondes depuis que le morceau a commencé, à l'horloge du relais). Sur un écran d'ordinateur
  (1280 × 700 et plus, 1920 × 1080 en tête), tout tient sur un écran sans faire défiler la page :
  la course, les duels et la stratégie à gauche (sur deux colonnes à partir de 1700 de large, la
  seconde prenant ce que la première ne tient pas), la carte au milieu, aussi grande qu'elle tient
  (`canvas.fit`, `map.js`), avec le journal dessous, puis l'équipe, la musique et la roue ; une
  colonne ne défile seule que si elle a plus que l'écran. Plus étroite, la page empile ses cartes ;
- **Organisation** (`/admin`), par sections : Course, Joueurs & duels (avec le journal de la course :
  toute la course, `LOG_LENGTH` lignes, lu par `/journal?room=` quand `log_key` change, avec un choix
  du joueur et de « roue et événements » ; `/journal` refuse tout autre navigateur),
  Mutateur, Roue, Cases & carte. Sa carte montre les cases : violettes (événement, bonus ou malus),
  jaunes avec un + (bonus du rattrapage, pas dorées : elles se perdaient sur les routes orange de la
  Carte du jeu), grises (déjà prises), comptées dans une légende dessous. Son lien n'apparaît dans le
  menu qu'à qui peut l'ouvrir (toi).
  Un joueur dont le jeu se déconnecte sort de son équipe (« Joueurs & duels » ne montre en équipe
  que ceux qui sont là ; ses liens Soul-Link, la laisse et le GAME OVER de son camp attendent) et la
  retrouve tout seul à son retour, sauf si sa place a été prise entre-temps : le journal le dit
  (`Hub._team_away`, `Hub._team_back`, `Room.away` gardé dans `rooms.json`). Les règles enregistrées
  par l'organisateur gardent ses équipes : une salle vidée avant sa course et refaite les reprend.

**Une page par jeu.** Sous le menu, « Jeu : » liste les jeux (Platine, Or HeartGold / Argent
SoulSilver, Noir / Blanc, Noir 2 / Blanc 2). En choisir un (`?jeu=CPU`, `IPK`, `IRB`, `IRE` dans
l'adresse) montre les deux pages telles qu'elles sont avec ce jeu : ses salles s'il y en a, sinon un
aperçu, même sans aucun jeu lancé. L'aperçu est une salle « APERÇU » avec un joueur, « TOI », dont le
jeu fait ce que sa version actuelle sait faire (`pokerace/games.py`, `has` et `kinds` de chaque
paire ; `server.py`, `Hub.preview`). Il montre la carte du jeu, les cases de la roue que ce jeu sait
faire et les options qu'il permet. Rien de ce qu'on y fait n'est envoyé : sa salle n'a pas de code
valide, et sur la page Joueur les duels et la stratégie y sont affichés sans être jouables. « ←
Revenir à tous les jeux », ou le retour du navigateur, ramène aux pages de toutes les salles. Quand
un jeu se connecte, une notification sur les pages propose d'aller sur la page de ce jeu. Elle reste
d'une page à l'autre jusqu'à « Y aller » ou « Non merci », et ne revient pas pour ce joueur dans cet
onglet. Elle ne s'affiche pas quand la page de ce jeu est déjà ouverte.

**La page d'organisation** se trouve à `http://localhost:8080/admin`. Elle est à toi seul
(`pokerace/organiser.py`) :
- sur le PC du serveur, elle s'ouvre et marche sans clé ;
- d'ailleurs (un ami sur Tailscale, ton téléphone), elle ne s'ouvre pas : « Page réservée à
  l'organisateur » ;
- pour la piloter de ton téléphone, lance le serveur avec `$env:POKERACE_ADMIN_KEY="..."` : la
  page demande alors la clé, une fois par appareil (un cookie de session, gardé une semaine, que
  le redémarrage du serveur efface). Après 5 clés fausses, une adresse attend 15 minutes ;
- une page d'un autre site ne peut pas piloter la course à travers ton navigateur.

- **Épisodes :**
  - réglages : Lancer, Pause, Reprendre, Remise à zéro, et la durée (20 min par défaut,
    `--minutes`) ;
  - le serveur garde la partie même éteint. Chaque salon (sa course, les inventaires, les morts,
    le journal, les cases, les missions…) est écrit dans `pokerace/rooms.json` toutes les
    5 secondes et après chaque action des pages. Relancé, le serveur reprend la partie telle
    quelle, l'épisode en pause : relance-le quand tout le monde est revenu. Les coffres, enchères,
    revanches et la patate chaude attendent aussi le retour des joueurs. Seules les roues qui
    tournaient sont perdues, et chacun se reconnecte sur sa page Joueur. Un fichier illisible est
    mis de côté (`rooms.bad1.json`, puis `bad2`…), et ces salons repartent de zéro ;
  - « Finir la partie » efface le salon : la course, les inventaires, les morts, le journal, les
    roues et les cases. Ses règles, la durée d'un épisode et les icônes restent pour la partie
    suivante ;
  - « Mettre la course ici » : un numéro d'épisode et un temps restant (`12:34`), pour corriger le
    chrono. Un épisode en cours continue depuis là ; sinon la course attend en pause que tu la
    relances ;
  - à l'écran des joueurs : le chrono en haut, rouge pendant la dernière minute ;
  - en pause et à la fin d'un épisode, tous les jeux se figent (« PAUSE », « EPISODE 2 TERMINE »)
    jusqu'à ce que tu relances ;
  - « Pause bug » arrête le chrono sans figer les jeux ni rien remettre à zéro : tout le monde
    joue librement, à la vitesse de la course (×2 ou ×3 si elle est réglée ainsi), pour
    s'ajouter en ami au Club Wi-Fi ou régler un souci, avec
    « PAUSE : CHRONO ARRETE - JEU LIBRE » en bleu sous le chrono. Les cases, la laisse et la
    patate chaude attendent, et ce temps de jeu ne compte pas comme « joué hors de la course ».
    « Pause » fige ensuite les jeux, « Reprendre » relance le chrono. Relancé, le serveur la
    remet en pause ordinaire (jeux figés). Comme pendant un duel, « Désert médical » laisse les
    objets de soin pendant ce temps. Vérifié le 6 novembre sur Blanc sans fenêtre : chrono
    arrêté 80 s, combat qui continue, ligne bleue ;
  - si tu joues aussi : ta page Joueur a les mêmes boutons sous le chrono (« Lancer l'épisode » /
    « Reprendre » / « Lancer l'épisode suivant », « Pause », « Pause bug »), pour toi seul. Ils
    n'apparaissent que là où la page Organisation s'ouvre (ce PC, ou un navigateur connecté avec
    la clé), et le serveur refuse les autres (« organiser key needed »). Vérifié le 6 novembre
    sur un relais de test : lancer, pause bug, pause, reprise, épisode suivant ; refusé à un autre
    PC ;
  - une course commencée survit au départ des joueurs : ceux qui se reconnectent retrouvent le même
    épisode.
- **Classement :** la place de la page Joueur range les joueurs par badges, puis par la somme des
  niveaux de leur équipe (🥇, 🥈, 🥉, puis 4e…).
- **Équipes :** sur la page Joueur, l'équipe du joueur (pendant un duel, sur la page d'organisation,
  celles des deux duellistes), telle que
  son jeu la lit dans sa sauvegarde en mémoire : nom du Pokémon (en français), niveau, PV avec
  une barre verte, orange ou rouge, statut (SOM, PSN, BRL, GEL, PAR, TOX), K.O. grisé, œufs.
  Pendant un combat, elle suit la copie de l'équipe que le combat tient à jour à chaque coup :
  les PV et les K.O. changent sur la page au fil des tours (deux fois par seconde au plus).
- **Carte :** les pages Joueur et d'organisation dessinent l'extérieur de Sinnoh, avec les routes,
  les villes et leurs noms. On y zoome d'un clic (sur la page d'organisation, un clic pose une
  case), avec les boutons + et − ou la molette (la carte entière montrée, la molette fait défiler
  une page qui défile), et on la déplace en glissant (`makeZoomable`, `map.js`). La grille vient de la ROM (`--roms`), sinon du premier jeu qui sort dehors, et elle
  est gardée (`pokerace/web/maps/CPU.grid.json`) : après un redémarrage du serveur, la carte, son
  calage et les cases marchent tout de suite. Le fond de la carte :
  - avec la ROM (`--roms`) : la Carte du jeu elle-même, lue dans la ROM au démarrage
    (`pokerace/townmap.py`, gardée en `web/maps/CPU.rom.png`, jamais dans le dépôt) et calée toute
    seule. Le jeu place la carte (x, z) de sa grille à 7 pixels par carte (`TOWN_MAP_GRID_X/Y`
    dans la décompilation) ; vérifié : les 107 cartes de routes et de villes tombent sur les
    chemins orange de l'image. Chaque ville y a son point et son nom en français (aussi l'Aire de
    Combat, de Survie, de Détente et la Ligue Pokémon), placés pour ne pas se chevaucher ; puis,
    en plus petit, les routes et, en italique, les lieux (lacs, Forêt Vestigion, Île de Fer, Mont
    Abrupt…), chacun là où il ne cache pas un autre nom. Une salle créée depuis la page
    d'organisation, avant tout jeu, prend la seule partie que le serveur sait dessiner (Platine) :
    carte, calage et cases sont là avant que les joueurs se connectent ;
  - avec la ROM de Noir 2 ou Blanc 2 : la Carte d'Unys du jeu (`render_bw2` dans
    `pokerace/townmap.py`, gardée en `web/maps/IRE.rom.png`). Elle n'est pas à l'échelle de la
    grille : chaque lieu y est une ligne (gardée en `web/maps/IRE.rom.json`), et un joueur ou une
    case se place sur la ligne de sa zone, aussi loin qu'il est sur les cartes de la zone, comme le
    jeu met son propre joueur au lieu de sa zone. Seule la Route 10, sans lieu sur la carte du
    jeu, se place à l'échelle moyenne des lieux. Un clic de l'organisateur pose la case sur la
    ligne la plus proche. Les lieux qui ont leur propre grille (Volucité, les ponts, la Ville
    Noire ou la Forêt Blanche selon la version, Rotombourg, la Ligue, les grottes…) y ont leur
    nom, et un joueur qui y est se montre à leur place, pâli dans un de leurs bâtiments ; plusieurs
    joueurs au même endroit se mettent côte à côte ;
  - ou ta propre image, envoyée et calée à la main une fois (`web/maps/calibration.json`) : la
    case « Utiliser ma propre image » de la page d'organisation passe de l'une à l'autre, et
    envoyer une nouvelle image la choisit.

  Chaque joueur y apparaît :
  - point plein quand il est dehors ;
  - cercle à sa dernière position dehors quand il est dans un bâtiment, dont le nom est aussi écrit.
- **Cases événements :**
  - pose : tirées au hasard sur les routes et les villes, ou posées d'un clic sur la carte de la
    page d'organisation ;
  - tirage : les cases sont partagées entre les joueurs. Chacune tombe là où l'un d'eux peut aller
    avant la fin de l'épisode, à environ 15 pas par minute qui reste (un épisode entier s'il n'a
    pas encore commencé), en partant de sa position ou de l'endroit où il est entré dans un
    bâtiment. Il faut qu'il soit sorti dehors au moins une fois ;
  - avec la ROM : lance le serveur avec `--roms <ta ROM ou son dossier>`. Le serveur y lit le
    terrain de Platine (murs, arbres, eau) et compte les pas par le vrai chemin le plus court.
    Les cases tombent alors toujours sur une case où l'on peut marcher. Rien de la ROM n'est
    gardé ni envoyé. Les obstacles de l'histoire et des capacités (arbres à Coupe, rochers,
    personnages qui barrent la route) n'y figurent pas ;
  - avec la ROM de Noir 2 ou Blanc 2 : le serveur y lit aussi le terrain d'Unys (murs, eau,
    ponts) et la grille de la carte, montrée avant que quelqu'un sorte. Les cases tombent sur une
    case où l'on peut marcher, jamais dans un petit coin fermé (moins de 32 cases). Mais ce
    terrain coupe les chemins aux escaliers et aux pentes (ceux de la Route 19 vers Pavonnay y
    sont des murs) : la portée s'y compte donc en cartes entières, comme sans la ROM ;
  - sans la ROM : la portée se compte en cartes entières, et une case peut tomber sur un arbre
    ou dans l'eau ;
  - visibilité : par l'organisation seulement (sa page), jamais dans le jeu ni sur la page Joueur ;
  - déclenchement : une seule fois chacune, seulement pendant un épisode, quand un joueur passe à
    2 cases ou moins ;
  - effet : une case de la roue, tirée au hasard, avec les gains des badges de ce joueur.
- **Roue :** à la fin de chaque épisode, celles de tous les joueurs tournent en même temps, chacune
  avec son propre tirage : les pages les montrent côte à côte, et leurs résultats s'affichent en
  grand ensemble. Un bouton par joueur, sur la page d'organisation, la fait aussi tourner à la
  main. Une seule roue, bonus (en vert) et malus (en rouge) ensemble :
  - gains selon les badges : le jeu envoie le nombre de badges de chaque joueur (colonne
    « Badges » des deux pages). Les gains grandissent par paliers (0-1, 2-3, 4-5, 6-7 et
    8 badges) : de 1 000 à 10 000 P$ ; de la Potion à la Guérison ; de la Poké Ball à la Hyper
    Ball, plus nombreuses ; de 1 à 5 Super Bonbons ; du Rappel au Rappel Max. Les malus suivent
    aussi : argent perdu plus grand, objets perdus du même palier ; une Master Ball, la case la plus
    rare (poids 0,1), seulement à partir de 6 badges (8 sur 16 dans HeartGold et SoulSilver) ;
  - seulement ce que le joueur peut utiliser (roue et cases surprises) : pas d'effet sur l'équipe
    tant que son jeu n'a pas envoyé de Pokémon (ni de mélange avec un seul), rien contre les
    adversaires s'il est seul dans la salle, un duel à partir du 1er badge, s'il a un adversaire
    qui en a un aussi, et le Téléport seulement là où son jeu dit qu'il peut partir (ci-dessous) ;
    en Nuzlocke, la case Rappel ne dépasse pas le poids 0,1 (la plus rare, comme le Shiny) et
    ne donne qu'un Rappel Max, à tous les paliers, jamais plus, même doublé, en coffre ou à
    l'enchère (`effects.one_revive`) ; en Soul-Link, le coéquipier lié en reçoit un aussi, pour
    son Pokémon lié : les deux choisissent ensemble la paire à ranimer, sur la carte « Liens
    Soul-Link » de leur page Joueur, qui liste toutes leurs paires, vivantes ou mortes ;
  - selon l'avancée : le jeu envoie où en est son joueur dans l'histoire, de 0 à 100 % (le
    Panthéon). C'est la plus loin des étapes atteintes : badges, et des drapeaux que le jeu pose une
    fois pour toutes (première arrivée dans une ville, Pokédex, Bâtiment Galaxie, lacs, QG Galaxie,
    Colonnes Lances, Monde Distorsion, Ligue, chaque membre du Conseil 4), chacune avec une part
    estimée du jeu (`PlatinumStory` dans `frontend/mp_game.h`). Un retour en arrière demandé par
    l'histoire ne fait donc rien perdre. La roue penche selon l'écart avec la moyenne de la salle,
    pas selon le classement : 20 points d'avance, c'est 25 points de chances de bonus en moins
    (1,25 par point), 20 points de retard autant en plus, entre 10 % et 90 % de bonus. Trois
    joueurs au coude-à-coude gardent des chances proches, celui loin derrière a surtout des
    bonus ; un joueur loin devant a surtout des malus. Les cases surprises penchent de même.
    L'avancée s'affiche sur les deux pages, et la chance de bonus de chacun
    sur la page d'organisation et sur la page Joueur. La force se règle dans le mutateur
    (« Roue selon l'avance et le retard ») : coupée, douce (0,5 point de bonus par point
    d'écart), normale (1,25, le réglage de départ), forte (2) ou très forte (3) ;
  - affichage : sur les deux pages, chaque case est d'autant plus large qu'elle a de chances de
    sortir, avec les gains du joueur qui tourne. Les bonus viennent d'abord, puis les malus, sur la roue des pages,
    celle du jeu et dans le tableau des chances (le serveur garde son ordre à lui, celui des
    chances enregistrées) ;
  - détail de chaque case : le bouton « i » de chaque ligne du tableau ouvre une fiche (driver.js,
    chargé depuis jsdelivr) : ce que fait la case, ses gains à chaque palier de badges, sa
    chance, quand la roue ne la propose pas, ce qui l'arrête (Bouclier, Miroir, Double ou rien) et
    sur quels jeux elle marche. Sans internet, la même fiche s'ouvre en simple fenêtre. La page
    Joueur a la même liste, à lire seulement (« La roue · tes chances ») : les chances du joueur
    lui-même (ses cases du moment, penchées selon son avance ou son retard) et les mêmes fiches ;
  - chances : le tableau « Chances de la roue » donne un poids à chaque case (0 la retire). Le
    menu « Gains pour » montre ce qu'elle donne à chaque palier. Le pourcentage et la roue se
    mettent à jour pendant qu'on tape ; « Enregistrer les chances » les garde dans
    `pokerace/wheel_odds.json`, même après un redémarrage (une case ajoutée depuis y prend son
    poids de départ). Les cases événements tirent leurs surprises parmi les mêmes cases, avec leurs
    propres poids (« Chances des surprises des cases », dans Cases événements : `Hub.tile_odds`,
    gardés dans le même fichier). Une case que les jeux ou les règles de la salle ne permettent pas
    est grisée, sa raison écrite dessous, son poids bloqué et hors des pourcentages ; de même pour
    les événements aléatoires (`events_off`). La roue de la page la laisse de côté aussi, comme
    tout tirage (fin d'épisode ou « Tourner la roue » : `Hub._odds`). Jusqu'au 12 novembre, elle
    montrait encore les cases que le Mutateur retire (Deuxième chance hors Nuzlocke, Aveugle hors
    2v2, les cases de vue quand tout le monde se voit), alors que le tirage les sautait déjà
    (vérifié sur un relais de test : 39 cases avant, 36 après, aucune de ces cases dans un tirage
    forcé). Ce qui dépend du joueur (l'avance et le retard, ce qu'il ne peut pas utiliser) ne se
    voit que sur la roue de son tirage ;
  - son : la roue tourne pendant 13 s, au son de `pokerace/web/sounds/wheel.mp3` (ton propre
    fichier, jamais dans le dépôt). Le bouton « Son de la roue » le coupe. Un navigateur ne joue
    un son qu'après un clic sur la page ;
  - dans le jeu : la roue du joueur tourne aussi à son écran, au milieu, en même temps que sur
    les pages (message `wheel` du serveur : ses cases avec leur part de la roue, celle où elle
    s'arrête, la durée). Sous la roue, le gain sous le pointeur, puis celui qu'elle donne, encadré
    de jaune ; elle reste 6 s après son arrêt. Le jeu reste figé ou continue comme la course le
    dit : en fin d'épisode il est figé, une roue lancée à la main pendant un épisode tourne
    par-dessus le jeu qui continue ;
  - arrêter une roue : un clic gauche (ou Entrée) sur une roue qui tourne l'arrête tout de suite
    sur son résultat. Sur la page d'organisation, le jeu du joueur reçoit alors son effet
    sur-le-champ et sa roue s'arrête aussi (`/api/wheelstop`, `{room, player}`) ;
  - effet : le jeu du joueur ne le reçoit qu'à l'arrêt de la roue, avec un message vert ou rouge
    à son écran, et le résultat s'affiche alors en grand sur les pages. Le journal ne le dévoile
    pas avant non plus.

  `/api/effect` (`{room, player, index}`) donne une case précise à la main, sur-le-champ.
- **Rappels** (Rappel, Rappel Max, Herbe Rappel, Cendre Sacrée) : pendant la course, seuls ceux
  de la roue (ou donnés par l'organisation) marchent. Le jeu compte combien il en a reçu dans une
  variable que Platine n'utilise pas (`VAR_UNUSED_0x411C`) : le compte suit la sauvegarde. Un
  Rappel trouvé, acheté ou au-delà de ce compte reste dans le sac, et le jeu dit qu'il n'aurait
  aucun effet (« RAPPELS INTERDITS PENDANT LA COURSE » en haut de l'écran). Il peut toujours être
  vendu. Sur l'écran d'équipe, c'est `Pokemon_CheckItemEffects` (l'objet changé en « rien » à son
  entrée). En combat, c'est `BattleSystem_UseBagItem`. Un Rappel accepté est décompté quand il
  sort du sac juste après (`Bag_TryRemoveItem`), et non quand on le vend.
- **Les effets** (`pokerace/effects.py` côté serveur, `frontend/mp_effects.h` côté jeu) :
  - argent ± ;
  - objets donnés ou pris : soins, Poké Balls, Super Bonbons, Rappels, selon le palier ;
  - équipe soignée, PV divisés par 2, équipe empoisonnée ;
  - commandes inversées 1 min, écran noir 15 s, gel 30 s (le turbo ×2 et le « Turbo pour les
    autres » sont retirés : `effects.RETIRED_KINDS`, gardés à leur place avec un poids 0 pour que
    les chances enregistrées tombent toujours juste) ;
  - bonus qui touchent les autres : **Bouclier** (le prochain malus, même envoyé par un
    adversaire, est bloqué), **Blizzard** (tous tes adversaires gelés 20 s), **Pickpocket** (vole
    de l'argent à l'adversaire le plus avancé, plus avec les badges du voleur) ;
  - malus originaux : **Bouton A en panne** 45 s, **Interdit de courir** (B bloqué) 1 min 30, **Brouillard** 1 min (tout est
    noir sauf un cercle autour du joueur), **Équipe mélangée** (l'ordre de l'équipe au hasard),
    **Berceuse** (le 1er Pokémon s'endort) ;
  - **Téléport** (Platinum) : le jeu fait lui-même son Téléport (son, tourbillon, fondu au noir) et
    ramène le joueur devant le dernier Centre Pokémon où il est entré (sa maison avant le premier),
    là où il se réveillerait après un K.O. de toute l'équipe. Seulement là où le jeu laisserait
    s'envoler avec Vol : ni dans un bâtiment, une grotte, le Grand Marais, le Parc des Amis, la
    Colonne Lance, le Monde Distorsion ou le Souterrain, ni avec un partenaire qui accompagne (Flo
    dans la Forêt de Vestigion…). Le jeu envoie cet état au serveur (`tp`), qui ne tire pas la case
    ailleurs, et le vérifie encore en l'appliquant : un joueur qui est entre-temps rentré quelque
    part ne part pas (« Pas appliqué » au journal). Une discussion, un menu, un combat ou un pas en
    cours le font seulement attendre la première image où le joueur est libre, comme pour ouvrir le
    menu. Vélo et Surf sont rangés à l'arrivée par le jeu, comme après un vrai Téléport. Le
    Téléport du jeu refuse aussi les villes, seulement parce qu'y marcher est aussi rapide : ici
    elles sont permises ;
  - chaos aux commandes et à l'écran (tout jeu DS, l'émulateur s'en charge) : **Marche ivre**
    1 min (de temps en temps, le temps d'un pas, le joueur part dans une direction au hasard),
    **Lag** 1 min (les touches arrivent une demi-seconde en retard), **Écran à l'envers** 1 min
    (l'image du jeu tourne de 180° ; les messages du programme restent droits, la souris touche ce
    qu'elle montre), **Nuit éternelle** pendant 1 épisode de jeu (l'horloge de la DS est gardée la
    nuit, entre 20 h et 4 h : autres Pokémon sauvages, autres évolutions ; l'heure de la course ou
    du PC revient ensuite) ;
  - **Pas de soins au Centre Pokémon** (Platinum) pendant 10 min de jeu : les soins que le jeu
    fait par ses scripts (l'infirmière, la mère du joueur, l'entrée du Club Wi-Fi) ne soignent plus.
    Le script continue et ses paroles sont dites, mais l'équipe reste comme elle est, avec « MALUS :
    PAS DE SOINS AU CENTRE » en haut de l'écran (`ScrCmd_HealParty`, qui revient aussitôt). Après un
    K.O. de toute l'équipe, le jeu soigne quand même : personne ne reste bloqué ;
  - **Invasion de Pokémon** (Platinum, HeartGold, SoulSilver, Noir, Blanc, Noir 2, Blanc 2)
    pendant 1 min 30 de jeu : des Pokémon tirés au hasard traversent
    l'écran par-dessus le jeu en sautillant, animés comme en combat, en combat et dans les menus
    aussi. Les sprites viennent de la ROM du joueur, lus quand le malus arrive
    (`frontend/mp_parade.h`), 12 espèces différentes à chaque fois : en 4e génération les deux poses
    du sprite de combat, déchiffrées comme le jeu le fait ; en 5e génération le Pokémon monté pièce
    par pièce comme le jeu l'anime (ses parties bougent, sans leurs rotations). Un jeu qui ne sait
    pas les lire ne l'annonce pas, et la roue ne le lui propose pas ;
  - **Rencontre rare** (Platinum) : le prochain Pokémon sauvage croisé au hasard (herbe, eau,
    canne) que le joueur peut capturer est un Pokémon rare à son niveau, tiré dans la liste de son
    jeu. Au départ : Évoli, Riolu, Griknot, Embrylex, Minidraco, Draby, Terhal, Goinfrex, Togepi,
    Insécateur, Lokhlass, Tarsal et les starters de base de chaque génération du jeu, de Bulbizarre,
    Salamèche et Carapuce à Tortipouss, Ouisticram et Tiplouf, plus Vipélierre, Gruikui et Moustillon
    en 5e génération (`games.default_rares`). L'organisateur, et lui seul, change la liste de chaque jeu
    (« Pokémon rares », section Roue de sa page : de 1 à 64 espèces du jeu, par nom ou par numéro ;
    `Hub.set_rares`, `/api/rares`). Elle sert aussi à l'événement Migration, reste dans
    `pokerace/wheel_odds.json` après un redémarrage et part avec chaque effet qui fait un rare
    (`rares` : les numéros séparés par `|`) ; un jeu d'avant cette version garde la liste de
    départ. Le rare attend une rencontre où la capture est possible : une Poké Ball dans le sac, pas un combat
    contre deux Pokémon sauvages, et en Nuzlocke une zone dont la capture n'est pas encore faite
    (le serveur dit au jeu, à chaque changement de zone, si la capture y est possible : message
    `catch`). Un combat scénarisé (légendaire,
    combat imposé) n'est jamais remplacé : seul compte un Pokémon tiré au hasard
    (`TryGenerateWildMon` puis `CreateWildMon`). En Nuzlocke, il compte comme la rencontre de la
    zone ;
  - **Shiny** (Platinum), la case la plus rare (poids 0,1) : le prochain Pokémon sauvage croisé au
    hasard est chromatique, quand le joueur a une Poké Ball et hors combat contre deux Pokémon. En
    Nuzlocke, un shiny se capture même dans une zone déjà faite. En Soul-Link, le coéquipier lié a
    le même bonus. Le jeu choisit la personnalité du Pokémon (`Pokemon_InitWith`) pour qu'il soit
    chromatique avec les numéros du joueur, en gardant sa nature ;
  - **Double ou rien** : la roue retourne aussitôt pour le même joueur (jamais sur Double ou rien) ;
    un bonus est doublé (argent, objets, durée), un malus est annulé ;
  - **Miroir** : le prochain malus qui vise le joueur repart vers celui qui l'a envoyé (Blizzard,
    Pickpocket) ou, pour un malus de la roue, vers un adversaire au hasard ;
    une seule fois (un malus renvoyé ne rebondit pas sur un autre Miroir) ;
  - « adversaires » : l'autre équipe en 2v2, tous les autres en 1v1.

  **La stratégie sur la page Joueur** (`pokerace/strategy.py`, carte « 🎲 Stratégie ») : tout se
  passe entre le serveur et la page, donc pareil pour tous les jeux DS.
  - **Inventaire** (mutateur « Inventaire ») : Bouclier, Miroir et Blizzard gagnés n'agissent
    plus tout de suite, ils vont sur la page Joueur et le joueur choisit quand les utiliser
    (6 objets au plus). Joker, Sabotage, Échange, Espion et Deuxième chance y vont toujours ;
  - **Joker** (case de la roue) : quand la roue du joueur va s'arrêter sur un malus, la page le
    propose ; joué, la roue tourne à nouveau. Le jeu le dit sous sa roue (« JOKER : JOUE-LE SUR TA
    PAGE JOUEUR »), et un clic de l'organisateur n'arrête pas cette roue : elle tourne ses 13 s,
    le temps de le jouer ;
  - **Sabotage** : le joueur choisit un adversaire, qui prend un malus de la roue au hasard (le
    Bouclier et le Miroir de la cible jouent) ;
  - **Échange de roue** : pendant que les roues tournent, le joueur prend le résultat d'un
    adversaire et lui donne le sien ;
  - **Espion** : pendant 1 épisode, la page montre la fiche d'un adversaire (équipe, argent, badges,
    avancée, lieu) ;
  - **Deuxième chance** (Nuzlocke seulement, poids 1) : depuis la page, la capture de la zone où est
    le jeu du joueur est annulée et une autre y est permise (`Strategy._second_chance`,
    `Tracker.second_chance`). Pas sur la rencontre en cours : utilisée pendant un combat sauvage,
    ce Pokémon-là ne se capture pas ; la nouvelle capture est la rencontre suivante de la zone (la
    page le dit). La page dit avant quel Pokémon mourra, et le redemande. Le Pokémon
    capturé là est mis K.O. pour de bon (« DEUXIEME CHANCE : … K.O. », hors-jeu « second », pas une
    mort : aucun lien ne tombe avec lui) ; rien ne meurt si la capture était ratée (ou le Pokémon
    déjà mort). Au choix : la 1re rencontre de la zone ou son chromatique (une 1re rencontre
    chromatique est les deux). En Soul-Link, le Pokémon lié du coéquipier reste en vie et se lie à
    la nouvelle capture de la zone (le lien va par zone). Si elle est ratée, il meurt, comme pour
    toute 1re rencontre ratée au Soul-Link (plus bas). Quand la 1re rencontre de la zone était
    déjà ratée et que le Pokémon lié du coéquipier en est mort (`Mon.orphan`), il revient, K.O. en
    attente de la nouvelle capture (`Tracker.unorphan`, « SOUL-LINK : … REVIENT » ; la page le
    dit avant) ; un Pokémon mort en combat ne revient jamais. Si la 1re rencontre du coéquipier
    là avait été refusée pour ce raté, la zone se rouvre pour lui aussi (`Tracker.reopen`,
    « SOUL-LINK : ZONE ROUVERTE ») : les deux nouvelles captures se lient ; le Pokémon refusé reste
    interdit. Demandé le 8 novembre 2026. Équipe pleine, elle a pu partir au
    PC : rien ne meurt et rien n'attend (demandé le 21 novembre 2026). Pour le chromatique, rien de
    tel (sa paire va par rang au même lieu). Dans un bâtiment de ville où rien n'a été
    fait, c'est la ville (un Pokémon donné là y compte). Demandé le 8 novembre 2026 ;
  - **3 coffres** : un gros bonus (doublé), un petit bonus et un malus, mélangés ; 2 min pour
    choisir, sinon le serveur ouvre un coffre au hasard ;
  - **Enchère pour tous** : un gros lot (Master Ball, 5 Super Bonbons, 2 Rappels Max, un Joker, une
    Rencontre rare) mis aux enchères sur toutes les pages pendant 3 min de course (le temps joué,
    `race.elapsed()`) : tirée à la pause de fin d'épisode, elle commence au début de l'épisode
    suivant (pas de mise avant). Une mise dans les 15 dernières secondes remet le chrono à 15 s
    (`AUCTION_LAST`). Chaque mise s'affiche dans tous les jeux, qui et combien (« ENCHERE : X MISE N »,
    « X MONTE A N », « CHRONO REMIS A 15 S »), et le début d'une enchère venue de la pause aussi
    (« ENCHERE OUVERTE : 3 MIN ») ; demandé le 25 novembre 2026. Le plus offrant paie avec l'argent
    de son jeu ; sans mise, le lot va à celui qui a tiré la case. Une enchère sauvegardée avant ce
    changement (sa fin à l'horloge du relais) garde ce qui lui restait, compté en temps de course
    (`_tick_plays`) ; une salle vide ne la repousse plus (`_hold_plays`) : le temps de course
    s'arrête déjà au redémarrage du relais ;
  - **Patate chaude** (malus) : une bombe sur la page du joueur, qu'il passe d'un clic à un
    adversaire (3 s entre deux passes) ; elle compte 1 min de course, et celui qui la tient à zéro
    prend un malus de la roue doublé (jamais une autre patate) ; sans adversaire dans la salle, la
    roue ne la tire pas ;
  - **Missions secrètes : le bingo** (mutateur « Missions ») : à chaque épisode, une grille de
    4 × 4 objectifs sur la page de chacun (`bingo.py`, `strategy._draw_mission`), réussie quand une
    ligne, une colonne ou une diagonale est faite avant la fin de l'épisode. En 2v2, les deux
    coéquipiers ont la même grille, chacun la remplit dans son jeu, et chacun doit y faire une
    ligne, n'importe laquelle, pas forcément la même que l'autre (`bingo.line`) ; chaque case dit
    où en est chacun (« SACHA 1/2 », « ALEX 2/2 »). La
    grille change à chaque épisode et ne demande que ce que le relais a vu le joueur faire : elle
    est toujours faisable, sans rien sur le chemin de l'aventure ni sur une espèce (les duos jouent
    les deux versions d'une paire, randomisées : leurs Pokémon diffèrent). Une nouvelle partie en
    cours d'épisode garde la grille et ses compteurs ; seules ses cases sur l'ancienne partie (le
    plus faible, le plus fort, le PC, la zone de départ, les lieux, les villes) changent pour d'autres
    que la nouvelle peut faire, chez le coéquipier aussi (`Strategy._bingo_again`). Les objectifs, par
    thème (`bingo.THEMES`) :
    - sauvages : affronter N Pokémon sauvages ; dans N zones différentes ; avec en tête le plus
      faible ou le plus fort de l'équipe, un Pokémon sorti du PC, ou un empoisonné ou paralysé (si
      l'équipe en a un) ; là où le Pokémon de tête a été capturé ; N sauvages dans une zone donnée :
      une zone où le joueur a déjà combattu à pied ou à vélo (pas en surfant : son Pokémon qui surfe
      peut être mort), ou sa 1re rencontre du Nuzlocke (gardée quand le relais redémarre), à portée
      dans l'épisode, sur le chemin de l'histoire, jamais fermée ni derrière une capacité
      (`bingo.SAFE`, par jeu) ; la zone où il est compte aussi pour les sauvages s'il y a déjà
      combattu ou si elle est dans `SAFE` ; pêcher N Pokémon, s'il a pêché dans les 2 derniers
      épisodes (`SURF_RECENT`) ;
    - pas : N pas (n'importe comment) ; à vélo, si le joueur en a déjà fait ; en surfant, s'il a
      surfé dans les 2 derniers épisodes (`SURF_RECENT`) ; un saut de plus de 16 cases ne compte pas ;
    - entraînement : N niveaux gagnés par l'équipe ; par son plus faible ;
    - argent : dépenser N P$ (la moitié de l'argent du plus pauvre au plus) ; gagner N P$
      (dresseurs, ventes) ; l'argent que donne ou prend le relais (roue, mission, duel, pari,
      enchère) ne compte pas ;
    - exploration : entrer dans N bâtiments différents ; passer au Centre Pokémon de N villes (s'il
      y en a assez à portée ; pas en Noir / Blanc, dont les cartes ne disent pas où est le Centre) ; retourner dans une ville déjà visitée, à 40 cases ou plus
      (`FAR_TILES`), seulement avant Vol (`FLY_BADGES` : 4 badges en Platine, 5 en HGSS, 6 en
      Noir / Blanc et Noir 2 / Blanc 2) ;
    - coéquipier, en 2v2 : échanger un Pokémon au Club Wi-Fi (en Soul-Link, une paire liée), quand
      les deux ont leur premier badge ; se retrouver dans la même zone ; rester à 20 cases ou moins
      l'un de l'autre, 1 min d'affilée, dehors ou sur une même carte d'une autre grille (Volucité, ses
      ponts, l'Avenue Jonction, une maison ont chacun la leur : la course du 21 novembre 2026 ne la
      cochait jamais là, `Strategy._near`) (les deux après avoir été dans deux zones différentes :
      pas de case gratuite pour un duo parti de la même ville) (ces deux-là quand les deux jouent la même région) ;
    - équipe : avoir 6 Pokémon dans l'équipe (s'il en a 6 en comptant le PC) ;
    - sang-froid : aucun K.O. de tout l'épisode, cochée à sa fin ;
    - histoire : avancer l'histoire de N % (une fois son rythme mesuré, jamais plus que ce qu'il en reste) ; gagner son prochain badge,
      sans aucun K.O., ou avec 3 Pokémon au plus : seulement s'il tombe dans 0,6 à 1,1 épisode au
      rythme du joueur dans cette course (`BADGE_DUE`, d'après les badges qu'il y a gagnés), pas
      quand il est déjà devant le champion ;
    - combats : battre N dresseurs ; un dresseur sans perdre de PV (aucun Pokémon de l'équipe) ; un
      dresseur sans utiliser d'objet ; battre N sauvages (mis K.O., pas capturés) sans que le Pokémon
      de tête perde de PV (ses PV comparés avant et après le combat) ;
    - sac : lancer N Poké Balls (pas pendant « Captures interdites » ; en Nuzlocke, une par zone à
      portée dont la 1re capture reste à faire, les autres les refusent ; assez d'argent pour les
      acheter, 200 P$ chacune) ; n'utiliser aucune potion de l'épisode (un objet de soin, en combat
      ou sur le terrain), cochée à sa fin ;
    - Pokédex : voir N espèces nouvelles (le nombre d'espèces vues du Pokédex : juste aussi avec des
      ROM randomisées, sans rien demander d'une espèce).

    Ces trois derniers thèmes et la pêche ne viennent qu'avec un jeu qui dit les savoir, dans
    le « has » de ses caps (`games.BINGO` : `trainers`, `beaten`, `items`, `balls`, `dex`,
    `fishing`), et seulement si tous les joueurs de la grille l'ont : le jeu d'avant ne les a pas. Le
    jeu les dit au relais ainsi (`frontend/multiplayer.h`, `FollowBattle`) : à la fin d'un combat
    (le terrain revenu après 90 images au moins sans lui : le premier fondu d'un combat sauvage le
    quitte un instant), `{"t":"battle","trainer":0|1,"won":0|1,"hurt":0|1,"lead":0|1,"item":0|1,"balls":0-99}`
    (gagné : la récompense d'un dresseur payée, de l'expérience pour un sauvage ; « hurt » : un
    Pokémon de l'équipe a plus de dégâts qu'au début, par personnalité ; « lead » : le premier en
    état de se battre au début ; une Ball comptée une fois par lancer, `MpRules::Thrown`) ;
    `{"t":"potion"}` quand un objet de soin sert (en combat, ou un sur le terrain : la vérification
    de l'objet puis son retrait du Sac dans les 10 s) ; le champ `dex` de l'état (les espèces vues :
    le Pokédex de la sauvegarde, `0xBEEFCAFE` en tête, à +0x133C en Platine et +0x12C8 en HGSS
    depuis le début des données, à +0x21600 en Noir / Blanc et +0x21400 en Noir 2 / Blanc 2) ; et
    `"fish":1` dans la rencontre qu'une canne amène (la tâche de la pêche lancée dans les 300 images
    d'avant ; HGSS : `Task_OverworldFish`, ajoutée à `tools/soulsilver/race_funcs.txt`). Essayé le
    8 novembre 2026 sans fenêtre : en Blanc, trois combats sauvages gagnés, PV perdus ou non, et une
    Poké Ball lancée (comptée aussi comme objet : sans effet, un dresseur refuse les Balls) ; en
    SoulSilver, une Potion en combat (« potion ») et une Ball lancée, comptée une (avant `Thrown`,
    deux à l'écran en comptaient trois) ; le Pokédex lu en Blanc (5), Platine (17), SoulSilver (1 puis
    2 après une capture), Noir 2 (0 dans sa chambre). Pas encore essayés en jeu : un combat de
    dresseur, la pêche, une potion sur le terrain.

    Une grille prend au plus 2 cases d'un thème (3 pour les sauvages, `bingo.CAPS`), et les sortes
    d'un thème avant la même deux fois ; il lui faut 6 thèmes au moins (`MIN_THEMES`), sinon pas de
    mission pour l'instant (au tout début, avant le premier combat sauvage, ou en ville loin de
    tout) : le relais réessaie toutes les 10 s (`BINGO_RETRY`, la portée se calcule case par case).
    Quand les thèmes ne suffisent pas à remplir 16 cases sous ces plafonds (seul, il y en a 15 au
    plus), un thème en prend une de plus. Les nombres sont ceux d'un épisode de 20 min, en proportion
    de sa durée (`_scaled`) ; dès que 5 min de jeu du joueur sont mesurées (`Plays.pace`), ils suivent
    sa moyenne par épisode, ×1 et ×1,5 (`bingo.PACE`), jamais moins de la moitié des nombres
    habituels. La page Joueur montre la grille dans une carte à elle, sous
    la carte du jeu et au-dessus du journal sur un PC (onglet Stratégie au téléphone), lisible au téléphone et au lecteur d'écran (les comptes en mots, « fait » sans la couleur
    seule) ; le coin de l'écran du jeu dit « BINGO : 5/16 CASES ». Réussie, un bonus de la roue, tiré avec les
    poids de l'organisateur pour les missions (« Bonus d'une mission réussie », section Roue :
    `Hub.mission_odds`, les bonus seulement, gardés dans `wheel_odds.json`). Une série de missions
    réussies d'affilée (une par épisode, `Plays.streaks`) rend le bonus meilleur : la 2e aux gains
    d'un palier au-dessus, la 3e de deux, la 4e et les suivantes de deux et doublés
    (`strategy.STREAK_TIERS`, `STREAK_DOUBLED`) ; une mission ratée, ou un épisode sans mission,
    remet la série à zéro. La page Joueur dit la série et ce que donnera la prochaine ;
  - **Vengeance du dernier** (mutateur « Vengeance », décoché par défaut depuis le 21 novembre 2026) : à chaque fin d'épisode, le moins avancé
    choisit sur sa page le malus du plus avancé, parmi 3 (2 min, sinon au hasard) ;
  - **Paris et primes** (mutateur « Paris et primes », décoché par défaut depuis le 21 novembre 2026) : parier de 100 à 20 000 P$ de son jeu sur
    qui gagnera le prochain badge (la cagnotte est partagée entre ceux qui avaient raison, au
    prorata des mises, et perdue si personne) ; mettre une prime sur un adversaire, qui rapporte le
    double s'il prend un malus ou perd un duel avant la fin de l'épisode, et se perd sinon. Ni pari
    ni prime à deux camps (2v2, ou deux joueurs en 1v1), la page Joueur les cache alors : le
    prochain badge est à un camp ou à l'autre, et un camp n'aurait qu'à envoyer ses propres malus ;
    et un malus envoyé par le camp de la prime (Sabotage, Vengeance, Patate chaude passée,
    malus pour les rivaux, duel gagné) ne la paie pas.

  **Chaque jeu dit ce qu'il sait faire.** En se connectant, le jeu envoie au serveur la liste des
  effets qu'il sait appliquer (`caps`) : ceux de l'émulateur pour tout jeu DS, ceux sur les
  données du jeu ou son code seulement là où sa table (`frontend/mp_game.h`) sait où ils sont.
  La roue et les cases surprises ne proposent à un joueur que ceux-là. Avec eux, le jeu dit ce qu'il
  sait faire d'autre (`has` : montrer les autres joueurs, la carte, ses badges, son argent, son temps
  de jeu, l'arrivée, l'avancée de l'histoire, son équipe, ses rencontres sauvages, les duels au Club
  Wi-Fi). Les pages n'offrent que ce que tous les jeux de la salle savent faire (`can` et `cant` dans
  `/state`, d'après `OPTIONS` et `KIND_NEEDS` de `pokerace/games.py`) : un mode, un réglage ou une
  case de la roue impossible n'apparaît pas. Avant qu'un jeu se connecte, c'est ce que sait faire la
  version actuelle de sa paire (`Family.has`). Un jeu ajouté plus tard
  (HeartGold, SoulSilver, Noir, Blanc, Noir 2, Blanc 2) se joue donc tout de suite avec les effets
  de l'émulateur et ceux du serveur, et gagne les autres à mesure que sa table se remplit. Un jeu
  d'avant cette liste reçoit les effets de son temps.

  Ceux qui touchent aux données du jeu attendent que le joueur soit sur la carte, hors combat et
  hors menu. Ceux qui durent ont un compte à rebours en haut à gauche de l'écran, vert pour un
  bonus et rouge pour un malus. Ils ne commencent qu'une fois le jeu reparti s'il était en
  pause, et leur temps ne s'écoule que pendant que l'on joue : ni pendant une pause de la
  course, ni entre deux épisodes, ni menu Échap ouvert (sauf le gel, qui s'écoule pendant
  qu'il fige le jeu).

  Ce que le jeu ne compte pas lui-même reste écrit en bas de la marge gauche, à côté de l'image
  du jeu, tant que ça dure (`pokerace/underway.py`, `Multiplayer::DrawNow`) :
  - les événements de l'épisode propres au serveur ou répétés (Roue maudite, Hardcore,
    Épidémie...), et l'épisode fou une fois annoncé ;
  - le bouclier et le miroir prêts, la vision (adversaires vus, coéquipier invisible) ;
  - la patate chaude, la mission, une prime sur soi ou posée, son pari, l'espion, les bonus en
    réserve, un duel, un choix qui attend sur la page Joueur.

  Vert pour un bonus, rouge pour un malus, bleu à savoir. Le serveur envoie la liste
  (`{"t": "now"}`) quand elle change, aux jeux qui l'annoncent (leur « caps » `now`). Les mots
  sont coupés à la largeur de la marge, 12 caractères au moins. Vérifié sans fenêtre sur
  SoulSilver, sur la carte, en combat et menu ouvert, en 640x360 et 1280x720.

  Un joueur qui revient (connexion coupée, ou jeu relancé) reçoit à nouveau ses effets à durée
  encore en cours, pour le temps qui leur reste (`Room.timed`, `underway.resume`), comme les
  événements de l'épisode. Il reçoit aussi sa liste. Un malus retiré par l'organisation, ou
  effacé par une remise à zéro, ne revient pas. Vérifié sans fenêtre : connexion fermée par le
  serveur, puis jeu relancé deux fois.

  Le ping de chaque joueur vers le serveur, en petit en bas à droite, sur la carte seulement (en
  combat et dans les menus, ce coin est aux boutons de l'écran tactile ; il cachait POKéMON).
  Le serveur l'envoie toutes les 2 s (`{"t": "ping", "n": ms}`, `Hub._pings`) aux jeux qui
  l'annoncent (« caps » `ping`) ; le jeu répond aussitôt (`pong`), le serveur en tire l'aller-retour
  (`Hub.pong`, au-delà de 30 s pas compté) et renvoie la liste de la salle (`{"t": "pings"}`,
  « id:NOM:ms »). Le sien en jaune, 200 ms ou plus en rouge ; rien tant que la connexion est
  perdue. Vérifié sans fenêtre sur SoulSilver, en 640x360 et 1280x720, avec deux faux joueurs.
- **Mutateur** (carte « Mutateur » de la page d'organisation, `pokerace/rules.py`) : les règles
  de la course, modifiables à tout moment, même en pleine partie (un changement compte tout de
  suite ; les morts déjà comptées restent jusqu'à la remise à zéro de la course) :
  - modes :
    - Classique : pas de règle ;
    - Nuzlocke : un Pokémon K.O. est mort ; s'il est soigné (Centre Pokémon, Rappel trouvé), le
      relais le fait remettre K.O. dans le jeu. Seul un Rappel de la roue le ramène : le jeu dit au
      relais qu'il en utilise un (`{"t":"revived"}`, avant l'équipe qu'il soigne), et le mort qui
      reprend des PV dans la minute revit (`Hub.revived`, `Tracker.revives`). Et seul le **premier Pokémon sauvage de chaque zone**
      peut être capturé (`rules.py`, `Tracker.encounter`) :
      - le jeu dit au relais chaque combat sauvage (espèce, personnalité, carte, chromatique ou
        non, Poké Ball dans le sac ou non) ; le relais répond, et le jeu l'affiche en combat
        (« NUZLOCKE : 1RE RENCONTRE ICI », ou « PAS DE CAPTURE ICI ») ;
      - dans une zone déjà faite, le Sac de combat refuse les Poké Balls (le jeu dit le Pokémon
        hors de vue, la Ball n'est pas perdue : `MpGame::EnteredBag`) ;
      - ne comptent pas : les combats de dresseurs, le tutoriel de capture, les doubles sauvages,
        le Parc des Amis, et toute rencontre tant que le joueur n'a pas de Poké Ball (le premier
        combat du starter, la Route 201 avant le tutoriel) ;
      - toujours capturables : les Pokémon fixes (légendaires, rôdeurs, Motisma, Spiritomb,
        Baudrey) ; pas un légendaire tiré par les herbes, l'eau ou une canne d'une ROM randomisée :
        le jeu dit qu'une rencontre vient du terrain (`rolled`), et c'est alors un sauvage comme un
        autre : la 1re rencontre de la zone, liée au Soul-Link, ou, zone faite, pas de capture sauf
        chromatique (`Tracker.encounter`, 21 novembre 2026) ; et un chromatique, un seul par zone (le
        suivant y est refusé comme une 2e rencontre ; une 1re rencontre chromatique est celui de sa
        zone : `Tracker.shinies`) ;
      - en Soul-Link, le chromatique d'une zone en doit un au coéquipier dans la même zone
        (22 novembre 2026, `Hub._owe_shiny`) : son jeu reçoit l'effet « shiny » avec les cartes de la
        zone (`maps`, `MpGame::OweShiny`), et son prochain sauvage tiré sur l'une d'elles est
        chromatique (« SOUL-LINK : SHINY ATTITRE »). Une fois par zone, pas si le coéquipier y a déjà
        eu le sien, et seulement pour un jeu qui le dit (`zoneshiny` dans ses caps ; sinon le journal
        le note). Les deux chromatiques sont liés entre eux (`Tracker.link`), même si l'un est la
        1re rencontre de sa zone ; la 1re rencontre du coéquipier là, si ce n'est pas son
        chromatique, reste alors sans paire. Le relais le garde (`Tracker.owed`) jusqu'à la
        rencontre : un coéquipier absent (`Hub._away_mate`) ou un jeu redémarré le reçoit à sa
        connexion (`Hub.owed_shinies`, au message « caps », sans mots). Le jeu en garde un par zone
        et sert d'abord celui de la zone où il est, puis le Shiny de la roue (`MpGame::ShinyTaken`).
        Les deux jeux disent à qui il est lié (« SOUL-LINK : TON SHINY ATTITRE », « SHINY ATTITRE
        TROUVE »). Limite : un relais redémarré oublie ceux pas encore croisés ;
      - le Shiny de la roue en Soul-Link en donne déjà un au coéquipier : ces deux-là ne doivent
        rien de plus. Chaque tour de roue a sa clé (`Tracker.wheel`), prise par le prochain
        chromatique de chacun ; les deux sont liés entre eux où qu'ils soient croisés
        (`Tracker.keyed`, `Hub._spun_shiny`, « SOUL-LINK : SHINY LIE »). Limite : un chromatique
        naturel croisé avant celui de la roue prend sa clé ;
      - les œufs d'une paire (`eggs.py`, clé `eggN`) : chaque jeu dit, à la ponte puis à
        l'éclosion, à quel œuf du coéquipier le sien est lié, et le premier éclos apprend l'espèce de
        l'autre quand il sort (« SOUL-LINK : OEUFS LIES ») ;
      - une zone : la carte sans ses étages, salles ou moitiés (tout le Mont Couronné, la Route
        204 nord et sud, les 6 parties du Grand Marais) ;
      - filet de sécurité : une capture interdite qui passe quand même (les Safari Balls du Grand
        Marais ne passent pas par le Sac, un jeu loin du relais) est mise K.O. pour de bon, sans
        compter comme une mort ;
      - seules les captures de la course comptent : la 1re équipe qu'un jeu montre au relais dans
        une course (à sa création, ou quand le jeu s'y connecte) était là avant elle, et ses
        Pokémon sont mis K.O. pour de bon, sans compter comme une mort (`Mon.before`, « NUZLOCKE : D
        AVANT LA COURSE »). Restent : le Pokémon seul d'une partie neuve (son starter, même
        randomisé), les starters et leurs évolutions, et ceux qu'un autre jeu de la salle a déjà
        (la même sauvegarde sous un autre nom). Demandé le 8 novembre 2026 : un Chacripan gardé
        d'une course à la suivante y restait utilisable. Limite : un vieux Pokémon sorti plus tard
        d'une boîte passe encore ;
      - un Pokémon donné (par un personnage, ou échangé avec lui : tout nouveau Pokémon de l'équipe
        sans combat sauvage ni œuf, starter à part) compte comme une rencontre de la zone où le
        joueur le reçoit, un bâtiment de ville comptant avec sa ville (`rules.town_zone` ; et la
        Grotte du Dragon avec son sanctuaire) : zone pas encore faite, il est sa capture ; zone
        faite, il est mis K.O. pour de bon (« NUZLOCKE : DON INTERDIT »), sauf chromatique et pas
        encore de chromatique dans la zone (le jeu envoie la couleur avec l'équipe, 9e champ ; un
        jeu plus ancien n'en dit rien : jamais chromatique). Demandé le 8 novembre 2026. Limite :
        un don reçu avec une équipe pleine compte là où il sort de la boîte ;
    - Nuzlocke Soul-Link (2v2 seulement ; pas de Soul-Link sans Nuzlocke : une salle réglée
      autrefois en « Soul-Link » seul joue celui-ci, `rules.OLD_MODES`) : un Nuzlocke où les Pokémon
      des deux coéquipiers capturés au même lieu sont liés : la 1re rencontre d'une zone (celle
      que le jeu a dite au relais) avec celle du coéquipier dans la même zone, les autres (starter,
      dons, Pokémon fixes) par lieu de rencontre, dans l'ordre de capture. (Par la zone et non par
      le lieu inscrit dans le Pokémon : avec une sauvegarde déjà jouée, un vieux Pokémon sorti d'une
      boîte, rencontré jadis sur la même route, prenait la place de la capture. Vu le 8 novembre
      2026 : deux Chacripan de la Route 19 non liés, celui d'un joueur lié à un vieux Miradar.) Quand l'un
      meurt, le jeu du coéquipier met l'autre K.O. pour de bon (sur la carte : en combat, à la fin du
      combat) et dit lequel, avec qui (« LIEN D AME : ETOURMI K.O. », « KEUNOTOR DE SACHA EST
      TOMBE ») ; l'événement Hardcore n'y sort jamais (un K.O. y est déjà une mort) ;
      la page Joueur montre les paires de l'équipe (`Tracker.pairs`) : liées, en attente du
      Pokémon du coéquipier, ou mortes pour de bon ;
      une 1re rencontre ratée (fuite, K.O., Pokémon enfui) ne laisse pas de paire possible : 12 s
      après la fin de son combat (`field` repassé à 1 et resté à 1 : le premier fondu d'un combat
      sauvage quitte la carte une image ou deux, un `field` à 0 annule l'attente ; un jeu retient
      son équipe jusqu'à 10 s après un Rappel de la roue ; aucune limite de temps pour capturer,
      demandé le 21 novembre 2026), le relais la cherche dans l'équipe (`Tracker.redo`, `redo_end`,
      `Strategy._redo_ends`). Pas vue, le Pokémon lié du coéquipier dans la zone meurt
      (« SOUL-LINK : … MORT », « … A RATE SA CAPTURE ») ; s'il n'y est pas encore passé, sa 1re
      rencontre là ne se capture pas (« SOUL-LINK : PAS DE CAPTURE ICI », Balls refusées ; prise
      quand même ou rencontrée avant, elle est mise K.O. pour de bon, hors-jeu « lost »). Un
      Pokémon capturé est utilisable dès sa capture, même sans paire encore : coéquipier encore en
      combat, ou équipe pleine (la capture a pu partir au PC), rien n'est mis K.O. en attente
      (demandé le 21 novembre 2026). Un chromatique n'est jamais refusé. Demandé le 8 novembre 2026 ;
      le relais ne voit pas le PC : une capture partie au PC dont le lié meurt entre-temps meurt dès
      qu'elle apparaît dans une équipe (« LIEN D AME : … K.O. », `Tracker.update`). Trouvé en jeu le
      8 novembre 2026 : elle en sortait vivante ;
  - format : 1v1 (chacun pour soi) ou 2v2 (l'organisateur range les joueurs en équipes A et B) ;
    en 2v2 le classement se fait par équipe (moyenne des badges, puis niveaux) ;
  - rattrapage : au lancement de chaque épisode, N cases bonus (que des bonus, en or sur la carte)
    par joueur, à portée du joueur ou de l'équipe la moins avancée (badges, puis niveaux) ; 0 le
    coupe ;
  - cases à chaque épisode : au lancement de chaque épisode, après le rattrapage, N cases
    événements (bonus ou malus) par joueur, chacune à portée d'un joueur, à tour de rôle
    (`Hub._episode_tiles`) ; 0 (par défaut) le coupe. Il faut la carte du jeu (un joueur déjà sorti
    dehors), sinon le journal dit pourquoi il n'y en a pas ;
  - laisse du Soul-Link (« leash », 96 cases par défaut, environ 3 cartes ; 0 la coupe) : deux
    coéquipiers plus éloignés (depuis leur dernière case dehors), le plus avancé des deux (à
    égalité, celui qui a bougé le dernier) est gelé 6 s à la fois, vérifié toutes les 5 s, jusqu'au
    retour de l'autre, même s'ils ne se voient pas ; les deux sont prévenus dès 80 % (`Hub._leash`).
    La page Joueur a une boussole : flèche (nord en haut) et distance vers chaque joueur que son
    jeu montre, et vers le coéquipier en Soul-Link, avec la laisse ;
  - paire du Soul-Link séparée : un Pokémon dans l'équipe d'un joueur dont le lié, capturé et
    vivant, reste au PC du coéquipier (ni œuf, ni paire perdue, ni les deux au PC) pendant une
    minute d'épisode (`UNPAIRED_SECONDS`, la pause ne compte pas) : les deux sont prévenus une
    fois dans leur jeu, avec les deux Pokémon et quoi faire (« SOUL-LINK : TIPLOUF DE OLGA N EST
    PAS DANS SON EQUIPE / OLGA DOIT LE PRENDRE AU PC, OU RANGE TON OUISTICRAM »), le journal le
    dit, et « Mon équipe » de la page Joueur le montre en rouge jusqu'à ce que ce soit réparé
    (`Tracker.unpaired`, `Hub._unpaired`). Seulement quand les deux coéquipiers sont connectés.
    Vérifié le 6 novembre 2026 sur un relais de test avec deux faux jeux (rien à 55 s, les deux
    prévenus à 60 s) et sur la page Joueur ;
  - événements aléatoires (`pokerace/episodes.py`) : à chaque lancement d'épisode, X % de chances
    (30 par défaut ; 50 avant le 21 novembre 2026) d'un événement pour tous, tiré parmi ceux que tous les jeux de la salle savent faire,
    chacun avec son poids (0 : jamais). Un événement sorti ne revient qu'une fois tous les autres
    sortis (dans la partie, jusqu'à « Remise à zéro » ou « Finir la partie »). L'épisode fou (0 % par défaut, 10 % avant le 21 novembre 2026)
    en tire un nouveau toutes les X minutes (2 par défaut) à la place du précédent et ne s'annonce
    qu'à son deuxième ; l'épisode bipolaire (0 % par défaut, 10 % avant) en a 4 en même temps, jamais deux qui s'annulent
    ni deux du même genre ; les deux ensemble : 4 qui changent. Les effets temporisés durent tout
    l'épisode (renvoyés toutes les 5 min, les jeux les gardant 10 min au plus) ou jusqu'au prochain
    changement. Les événements qui changent les règles du jeu (niveau, espèce, taux et chromatiques
    des sauvages, niveau des dresseurs, expérience, argent des dresseurs, prix des boutiques, taux
    de capture, météo des combats) sont des accroches sur les fonctions du jeu (`frontend/mp_rules.h`) ;
    chaque jeu annonce ceux qu'il sait faire (« the random events' rules here » dans `game.log`).
    Essayés en jeu sur SoulSilver : niveau ×1,3, expérience (×2 alors, ×1,4 depuis), météo (soleil),
    espèces au hasard, taux de capture (÷2 : 128 au lieu de 255) ; et le 5 novembre 2026, contre le
    Gamin de la Route 30 : niveau des dresseurs ×1,2 (son Rattata niveau 5 au lieu de 4), argent des
    dresseurs ×2 (128 au lieu de 64), et les prix ×2 à la boutique de Ville Griotte (Potion 600 au
    lieu de 300). En 4e génération, la réponse à une
    question (le taux de capture de l'espèce, le prix d'un objet, l'équipe d'un dresseur) arrive une
    ou deux images après elle, le temps de lire la cartouche : les accroches l'attendent 30 images
    (`MpRules::Recent`). « Captures interdites » et « Herbes calmes » (aucune rencontre) ne sortent
    jamais en Nuzlocke (Soul-Link compris), ni « Disette » (retirée). « Pharmacie fermée » ne bloque
    les soins du sac (potions, baies, Rappels) qu'en combat, et les baies de soin que tiennent les
    Pokémon du joueur n'y sont pas mangées (4e génération : l'effet de l'objet tenu demandé,
    `Battler_HeldItemEffect` / `GetBattlerHeldItemEffect`, devient celui d'aucun objet ; 5e : la
    baie n'a pas ses gestionnaires à l'entrée du Pokémon, `HAND_ITEM_AddFactor` /
    `ItemEvent_AddItemCore`), jamais pendant un duel entre joueurs. Essayé en combat sur SoulSilver,
    Platine (le 5 novembre 2026, une Baie Oran donnée à Étourmi dans une copie de sauvegarde,
    dans Oreburgh Gate : 8 PV sur 19 puis 18 sans l'événement, de 9 à 3 sur 17 sans baie avec, et
    « held item 155 ignored » dans `game.log`) et Blanc : une Baie Oran tenue sous la moitié des PV n'est pas mangée, mangée sans l'événement ;
    sur SoulSilver, une Potion du sac de combat est refusée (« It won't have any effect »), elle
    soigne sans l'événement.
    Essayés aussi le 5 novembre 2026, sans fenêtre avec un relais local, sur SoulSilver et Blanc : les
    événements faits avec les effets des jeux (Désert médical refusé au Centre de Ville Griotte,
    Régénération, Épidémie, Nuit éternelle, Défense de courir, Hardcore remis K.O. à l'épisode
    suivant, Grand jour, Nuit noire, Roues bénie et maudite, Champ de mines), leur renvoi toutes les
    5 min sans message, les épisodes fou et bipolaire (la Nuit éternelle d'un épisode fou finit au
    changement, le jour revient avec le nouvel événement), « Rencontres ×3 » (Route 29 de
    SoulSilver : 6 combats contre 2 pour la même marche), la Migration avec la liste de l'organisateur
    (Blanc : 2 sauvages sur 10 de l'espèce de la liste) ; et sur Platine, depuis une copie de la
    sauvegarde de course du joueur (Route 207) : niveau ×1,3, soleil, expérience ×1,4, rencontres ×3,
    Chaos sauvage (6 sauvages sur 7 d'une autre espèce) et Saison chromatique (réglée à « tous » sur
    le relais de test : tous chromatiques). Le 6 novembre 2026, depuis les sauvegardes terminées du
    joueur : sur Platine, les prix ×2 et ×0,5, le taux de capture ÷2 (128 au lieu de 255 pour un
    Keunotor ; ×2 le laisse à 255, le plafond) et « Champions en colère » contre Aaron du Conseil 4
    (classe 65 : son Yanmega niveau 85 au lieu de 65) ; sur Noir, « Champions en colère » (Conseil 4,
    niveau 92) ; sur Noir 2, Nurserie (niveaux ×0,7), Migration, Saison chromatique (un effet de test
    à 1 sur 1 : 4 chromatiques sur 4), Balls rouillées (42,5 au lieu de 85), Inflation (Poké Ball 400
    au lieu de 200) et « Dresseurs survoltés » (Percila du Conseil 4 : Mushana niveau 86 au lieu de 72).
    « Rencontres ×3 » en 5e génération : le taux de Noir 2 / Blanc 2 monte par paliers avec les pas,
    l'accroche avance ces paliers comme le jeu (`MpRules::RampRate`), mesuré 2,3 fois plus de combats
    sur Noir 2 et 1,9 sur Blanc pour la même marche. L'argent des dresseurs sur Noir 2, « Prime de
    victoire » : 17 760 au lieu de 8 880 (« random event: prize money » dans `game.log`). Le même
    jour, avec deux vrais jeux (deux Noir dans une salle) : l'épisode fou (un changement par minute
    sur le relais de test, les effets d'avant finis au changement) et l'épisode bipolaire avec
    l'épisode fou (4 événements, puis 4 autres) ; le 2e jeu, arrivé en cours d'épisode, reçoit les
    effets en cours. Le Duel fraternel, sur Platine sans fenêtre avec trois faux joueurs qui envoient
    badges et argent : en 2v2, le duel de son coéquipier contre un rival amène le sien (« DUEL
    FRATERNEL CONTRE F3 », « APRES CELUI DE TON COEQUIPIER »), puis sa mise et son gain (+6 700 P$
    dans le jeu) ; en 1v1 à quatre, le tirage des paires (« F2 contre F3, F1 contre BOT »). Il ne
    sort que si tous les jeux de la salle annoncent le Wi-Fi : tous les jeux tant que `wifi=off`
    n'est pas dans `pokerace.cfg` (la 5e génération depuis le 6 novembre 2026).
    Un événement qui a son compte à rebours
    à l'écran ne s'annonce pas en plus. Les messages du jeu s'empilent sous les comptes à rebours,
    5 au plus (`Multiplayer::Say`, `frontend/multiplayer.h`) : quand chacun remplaçait le précédent, l'annonce d'un épisode
    bipolaire et ses événements ne restaient qu'un instant. La page Joueur explique chaque événement en cours, son nom
    et ce qu'il fait (`eventExplained`, `race.js`). La page d'organisation liste sous l'événement
    tout ce qui est en cours, événements et malus temporisés des joueurs, chacun avec « Retirer »
    (`/api/stop`, `Hub.stop`, `Episodes.stop_event`) : le relais renvoie le même effet pour 1 s
    sans message (le jeu remplace l'effet d'un même genre), ou retire de lui-même ce qu'il fait
    (qui voit qui) ; un autre événement du même genre encore en cours est renvoyé ; un jeu
    déconnecté à ce moment garde l'effet jusqu'à sa fin ;
  - légendaire de fin de série (`frontend/mp_give.h`) : le jeu appelle, depuis le prochain moment
    libre du joueur, la fonction des scripts qui donnent un Pokémon (`Pokemon_GiveMonFromScript`,
    `GiveMon`, `SCRCMD_PROC_AddMonToParty`, `addPkmToParty`), puis reprend où il en était ; équipe
    pleine, il attend une place. Seul moyen d'avoir un légendaire : la série de missions (4 par
    défaut, Mutateur), dans un œuf légendaire depuis le 21 novembre 2026 (voir « Œufs »). Essayé en jeu sur SoulSilver, Noir 2, Blanc et Platine (le Pokémon arrive
    dans l'équipe, PV au max, le jeu continue) ; équipe pleine, sur SoulSilver le 5 novembre 2026 :
    le 7e attend, puis arrive dès qu'un Pokémon est déposé au PC et le menu refermé ;
  - Noir 2+ (le hack, 3 décembre 2026) : le jeu dit `"species":1025` dans ses caps (`server.check_species`) ;
    œufs et légendaires sont alors tirés jusqu'à la 9e génération (`games.top_species`), et le
    givemon reçoit le numéro national, converti par le jeu (`HackSpecies`, `basegame.h`). À chaque
    badge, une Méga-Gemme au choix parmi 3 (`megas.py`, `Strategy._offer_stone`, action `stone`),
    d'abord pour les Pokémon en vie de l'équipe qui méga-évoluent ; elle va dans la poche Objets
    (objets 639 à 730, `MpEffects::Pocket`). Couvert par les tests du relais, pas encore vu en jeu ;
  - qui voit qui dans le jeu :
    - par équipe (par défaut) : les coéquipiers se voient toujours, les adversaires jamais (en
      1v1, personne ne voit personne). Une case de la roue (et des cases événements) change
      ça pour un épisode de jeu : « Voit l'équipe adverse » (bonus : ce joueur voit les autres
      équipes, eux ne le voient pas). « Coéquipiers invisibles » (gage : lui et son coéquipier ne se
      voyaient plus) est retirée de la roue depuis le 21 novembre 2026 : la laisse du Soul-Link garde
      déjà le duo ensemble. Gagnées à la fin d'un épisode, elles durent tout l'épisode suivant ; une
      pause ne les use pas. La carte de la page Joueur suit la même
      règle (`sees` dans `/state`) ; celle de l'organisation montre tout le monde ;
    - tout le monde se voit : comme avant ; ces deux cases sont alors retirées de la roue (et le
      gage en 1v1, faute de coéquipier) ;
  - roue en fin d'épisode : décochée, elle ne tourne plus d'elle-même (le bouton de chaque joueur
    reste) ;
  - cases événements : décochées, elles ne se déclenchent plus, « Tirer au hasard » est refusé et
    il n'y a pas de rattrapage ;
  - sur la page Joueur : son équipe, les Pokémon morts grisés et barrés ; chaque mort ou lien
    dans le journal de la course (page d'organisation).

  Le jeu envoie, pour chaque Pokémon, sa personnalité (qui il est) et son lieu de capture (bloc D
  de la structure, ou bloc B pour les lieux propres à Platine). Le suivi ne voit que l'équipe : un
  Pokémon capturé et envoyé droit au PC n'est connu qu'une fois dans l'équipe, et un Pokémon lié
  qui est au PC au moment de la mort est remis K.O. dès qu'il revient dans l'équipe. Les règles de
  chaque salon sont gardées dans `pokerace/room_rules.json` à chaque enregistrement : après un
  redémarrage du serveur (ou un salon vidé avant la course), le salon refait avec le même code les
  retrouve, équipes comprises, même avec des joueurs pas encore là (un fichier abîmé ou des règles
  qui ne passent plus : celles par défaut, dit dans la fenêtre du relais). Le suivi (Pokémon, morts,
  liens) est gardé avec le reste du salon dans `pokerace/rooms.json`, jusqu'à « Finir la partie ».
- **Duels** (case « Duel » de la roue, `pokerace/duels.py`) :
  - à partir du 1er badge, pour les deux duellistes : avant, on n'a pas encore atteint de Centre
    Pokémon (et son Club Wi-Fi), ni d'équipe à amener. La roue ne donne un duel qu'à un joueur qui
    a un badge et un adversaire qui en a un aussi ;
  - le joueur qui la tire choisit son adversaire sur sa page Joueur (ou te le dit, et tu le lances
    dans « Joueurs & duels ») ;
  - un duel par épisode au plus (`Room.duel_ep`), et la case deux fois moins souvent qu'avant le
    21 novembre 2026 : ils cassaient le rythme de la course ;
  - en mode combat, un adversaire choisi pendant l'épisode se bat à la pause de sa fin, tout seul :
    la course ne s'arrête pas pour lui, et l'épisode suivant l'attend (`Hub._duel_at_pause` ; le
    Duel fraternel vient après, à la même pause). Les pages et les jeux le disent (« DUEL CONTRE X A
    LA PAUSE ») ;
  - à cette pause, le duel passe avant le récap (22 novembre 2026, demande du joueur) : ses deux jeux
    ne sont jamais arrêtés, ils partent tout de suite au Club. Si un duelliste y est encore quand tu
    cliques sur le gagnant, il continue de jouer (« DUEL FINI : CHRONO ARRETE ») jusqu'à son retour
    sur la carte, plus 2 s pour le fondu (`DUEL_BACK_SECONDS`, `Room.leaving`,
    `Hub._back_from_duels`) : la pause l'aurait figé dans le Club, sur l'écran noir d'avant le fondu.
    Puis la pause et son récap, le résultat du duel dedans (« X BAT Y … »). Essayé sans fenêtre sur
    Noir 2 et Blanc 2 avec un relais de test et un faux adversaire : Club, gagnant annoncé, « Non »,
    retour au même endroit de la chambre, récap 2 s après par-dessus la chambre ;
  - au niveau 50 : la règle « Level 50 » du Club Wi-Fi met tous les Pokémon des deux joueurs au
    niveau 50 le temps du combat (texte du jeu : « the levels of all participating Pokémon will be
    temporarily changed to the set level »). Rien à déposer au PC, et une équipe attrapée en retard
    n'est pas écrasée par une plus montée. Les jeux le rappellent sous l'annonce du duel. En
    Noir 2 / Blanc 2, le jeu impose le niveau 50 quelle que soit la règle choisie au Club (25 novembre
    2026) : au chargement du règlement (`WifiP2PMatch_LoadRegulation`, overlay 173), la table des
    règlements (`sWifiP2PMatchRegulationFiles` de la décompilation : 5, 6, 7, 8 pour « Free »,
    0x18 à 0x1B pour « Flat », niveau 50) a ses quatre premières entrées remplacées par celles de
    « Flat » (`frontend/mp_give.h`, `EnteredRuleLoad`) ; `game.log` dit « club: battles at level 50 ».
    Noir et Blanc ont la même table dans leur overlay 99 (lue dans la ROM le 25 novembre : 5, 6, 7, 8,
    0x18 à 0x1B), lue par `WIFICLUB_LoadPickedRegulation` : même crochet. En Platine et HeartGold /
    SoulSilver, le Club propose lui-même un combat « Niv. 50 » (les niveaux montés ou baissés à 50) :
    les joueurs le choisissent, leur Club n'a pas de nom de fonction dans nos tables ;
  - en Noir 2 / Blanc 2, le jeu amène lui-même les deux duellistes au Club Wi-Fi au début du duel
    (« DUEL CONTRE X : AU CLUB WI-FI ») : il lance l'événement du comptoir du Centre Pokémon
    (`EventWifiClub_CreateFromArgs`, overlay 8) depuis une frame libre, comme le malus Téléportation
    (`frontend/mp_give.h`), et en sortant du Club le joueur retrouve l'endroit d'avant, avec le fondu
    de la carte. Essayé sans fenêtre le 21 novembre 2026 sur Noir 2 : de la chambre au Club et
    retour, « Non » puis « Oui » à la connexion (sans réseau, l'erreur 52000 attendue) ; le 22 sur
    Blanc 2 aussi, même carte et même case au retour. Les joueurs
    des autres jeux y vont à pied (« VA AU CLUB WI-FI ») ;
  - en Noir 2 / Blanc 2 toujours, la liste d'amis (Pal Pad) se remplit seule (`frontend/mp_palpad.h`,
    `pokerace/palpad.py`) : chaque jeu envoie au relais son profil Wi-Fi, connu après sa 1re
    connexion ; le relais en fait le code ami (le calcul vérifié sur le Pal Pad d'une partie de la
    course du 21 novembre), le garde par nom de joueur dans le salon, le note dans le journal
    (« Code ami de X ») et l'envoie aux autres jeux, qui l'écrivent dans leur Pal Pad comme un code
    tapé à la main, avec le nom du joueur (7 lettres). L'amitié se confirme la première fois que les
    deux jeux sont en ligne ensemble : au Club, où le duel les amène en même temps ;
  - le code ami ne change pas avec une nouvelle ROM : le profil Wi-Fi d'une sauvegarde est gardé à
    côté du firmware de la console, dans `saves/` (`wfc-profile-IREO.bin` pour Noir 2), et redonné à
    une sauvegarde qui n'en a pas encore (une nouvelle partie). Le profil d'une sauvegarde qui en a
    un n'est jamais remplacé. Il ne vaut que sur le même PC, le firmware allant avec. Essayé sans
    fenêtre le 21 novembre 2026 sur Noir 2 avec un relais de test, un faux joueur et un faux profil :
    le profil redonné puis gardé, le code envoyé au relais, la fiche du faux joueur écrite (les mêmes
    octets qu'un code tapé dans le jeu) et pas écrite deux fois. Le duel en ligne lui-même entre deux
    PC est validé depuis fin octobre (au Club Wi-Fi avec un ami ; sur un même PC, deux jeux ne se
    trouvent jamais au Club) ;
  - en Noir 2 / Blanc 2, le résultat se voit tout seul (`MpGive::TakeNews`, `Hub.club_report`) :
    - un « Non » à la connexion du Club perd le duel. Le jeu regarde la connexion du Club
      (`WifiLoginProc_Init`, le service du Club, 10, et la 1re connexion, pas une reprise après une
      erreur) : quittée à sa question (`WifiLogin_StateRunCallback`) sans que la connexion ait
      commencé (`WifiLogin_StateStartNet`), c'est un « Non ». Une erreur de réseau après « Oui » n'en
      est pas un. Le Club se ferme et le joueur retrouve l'endroit où il était ; l'autre duelliste
      gagne (« X A DIT NON AU CLUB », « DUEL GAGNE : SORS DU CLUB ») ;
    - un combat fini au Club : le jeu l'ajoute à la fiche de l'ami (`WifiList_AddFriendRecord`,
      une victoire ou une défaite ; un abandon est une défaite, un match nul n'ajoute rien) et le dit
      au relais. Le 1er des deux jeux qui le dit règle le duel, comme le bouton « X gagne » ; l'autre
      ne trouve plus de duel. Un résultat moins de 30 s après le début du duel est celui du duel
      d'avant, arrivé en retard (`DUEL_SHORTEST_SECONDS`), et il est ignoré. Le journal le dit
      (« résultat vu au Club Wi-Fi par le jeu de X ») ;
    - les boutons « X gagne » de la page restent pour un match nul, un autre jeu ou un résultat pas
      vu ; un duel réglé tout seul n'est plus sur la page, donc ses boutons disparaissent.
    Couvert par les tests du relais (`test_duels.py`). Pas encore vu dans un vrai combat entre deux
    PC : sur un même PC, deux jeux ne se trouvent jamais au Club ;
  - le combat se fait au Club Wi-Fi, puis le gagnant est vu par le jeu, ou tu cliques sur lui : il
    prend au perdant un de ses bonus gardés, au hasard (perdu si son inventaire à lui est plein) ; si le perdant n'en a aucun, le
    gagnant choisit son malus parmi 3 sur sa page Joueur (« Duel gagné contre X », 2 min, sinon au
    hasard ; `Strategy._duel_prize`). Plus d'argent en jeu depuis le 21 novembre 2026 ;
  - mode combat (mutateur, activé par défaut) : pendant le duel, le chrono s'arrête et seuls les deux
    duellistes jouent (« DUEL … CHRONO ARRETE » chez eux) ; les autres jeux attendent sous « DUEL EN
    COURS ». La course repart d'elle-même à la fin du duel ;
  - les K.O. d'un duelliste pendant son duel ne comptent ni pour le Nuzlocke ni pour le Soul-Link :
    un combat entre joueurs rend les Pokémon tels qu'ils étaient.
- **Échanges** (ceux du Club Wi-Fi ; `Tracker.update`) : entre coéquipiers, quand ils veulent pendant
  un épisode. Le relais les reconnaît à la personnalité : un Pokémon reçu reste celui de qui l'a
  capturé (sa mort au Nuzlocke, son lien au Soul-Link, et ce n'est pas une capture du receveur ;
  reçu K.O., il ne meurt pas une deuxième fois). Le journal note qui donne quoi à qui, et un échange
  avec un rival (tout le monde en 1v1) comme contraire aux règles, pour l'organisateur.
  - Soul-Link : un Pokémon s'échange seulement contre celui qui lui est lié. Celui reçu autrement
    (encore sans lien, son lié gardé dans l'équipe, ou d'un rival) est mis K.O. pour de bon, comme
    une capture interdite (« SOUL-LINK : ECHANGE INTERDIT » dans le jeu), sans compter comme une
    mort ni emporter son lien. Le suivi ne voyant que l'équipe, un lié gardé au PC passe inaperçu ;
  - la première équipe qu'un jeu envoie est toute à lui : deux jeux partis d'une même sauvegarde
    ont les mêmes personnalités, sans que ce soient des échanges.
- **Ligne d'arrivée** : le premier à entrer au Panthéon (Champion battu) gagne la course. En 2v2,
  une équipe gagne quand **tous** ses joueurs sont entrés au Panthéon : la première au complet
  gagne, le premier arrivé n'a rien gagné tant que son coéquipier n'est pas là. Le jeu envoie
  l'indicateur « histoire terminée » de la sauvegarde (`TrainerInfo.isMainStoryCleared`, mis dès le
  début du Panthéon) ; seul son passage de 0 à 1 pendant une course compte, donc une sauvegarde
  déjà terminée n'arrive pas. Chaque jeu reçoit la nouvelle : en 1v1, « BONUS : PANTHEON ! 1ER DE
  LA COURSE » pour le gagnant, « COURSE : X 1ER AU PANTHEON » pour les autres ; en 2v2, « BONUS :
  PANTHEON ! ATTENDS TON EQUIPE » pour le premier d'une équipe, « COURSE : X AU PANTHEON, A TOI ! »
  pour son coéquipier, puis « BONUS : TON EQUIPE GAGNE LA COURSE ! » pour l'équipe au complet et
  « COURSE : EQUIPE A 1ER AU PANTHEON » pour l'autre. La course continue pour les places suivantes,
  à toi de la mettre en pause ou de la finir. Les deux pages montrent le vainqueur et le
  classement : les arrivés d'abord, dans l'ordre (une équipe à l'arrivée de son dernier joueur),
  puis les badges et les niveaux (page Joueur : « Place : 2e sur 4 », seulement quand son jeu lui
  montre tous les autres camps, le `sees` du relais ; sinon « Place : cachée tant que tu ne vois
  pas les autres joueurs », et « Arrivé, 2e sur 4 » une fois arrivé, ce que le jeu a annoncé).
- **Bilan d'épisode** (mutateur, activé par défaut) : à la fin de chaque épisode, une ligne par
  joueur dans le journal (badges, niveau max, morts de l'épisode ; jamais sa position sur la carte).
  Sur sa page, un joueur ne voit que son propre bilan. Les jeux montrent aussi, pendant la pause
  qui suit l'épisode et sous « EPISODE N TERMINE », ce qui y a compté : Pokémon morts, captures
  ratées, Pokémon revenus, parties recommencées, chutes du Soul-Link, duels gagnés (les lignes du
  journal marquées 💀 💔 💖 🔄 🔗, et « X bat Y »), puis le bilan de chacun, en jaune ; 14 lignes au
  plus, la suite dans l'historique de la page Joueur (`Hub._recap_for`, clé `recap` du message
  `race` ; `RecapBanner` dans `frontend/multiplayer.h`). Il part au lancement de l'épisode suivant.
- **D'où vient chaque effet** (21 novembre 2026) : sous les mots d'un bonus, d'un malus ou d'un
  événement, les jeux écrivent en jaune d'où il vient (`src` du message `effect`, `MpEffect::src`) :
  « DE LA PART DE X », « ROUE DE X », « SABOTAGE DE X », « VENGEANCE DE X », « DUEL GAGNE PAR X »,
  « PATATE CHAUDE DE X », « RENVOYE PAR LE MIROIR DE X », « ROUE DE FIN D EPISODE », « DONNE PAR L
  ORGANISATION », « CASE EVENEMENT », « CASE RATTRAPAGE (TU ES DERRIERE) », « COFFRE 2 », « ENCHERE
  GAGNEE », « MISSION REUSSIE (BINGO) », « SOUL-LINK », « EVENEMENT AU HASARD, POUR TOUS ».
- **Timelapse de l'épisode** (21 novembre 2026) : pendant un épisode, le relais garde toutes les
  5 secondes la case dehors de chaque joueur (la dernière dehors s'il est dedans ; `Hub._trail`,
  `Room.trail`, gardé dans `rooms.json`). L'épisode fini, la page d'organisation le reçoit (clé
  `trail` de `/state`, jamais envoyée à une autre page) et sa carte le rejoue en 20 secondes, le
  chemin de chacun derrière lui dans sa couleur (`playLapse` dans `admin.html`, `room.paths` dans
  `map.js`), une fois tout seul puis avec « Revoir le timelapse de l'épisode ». L'épisode suivant
  repart de zéro.
- **Œufs** (21 novembre 2026, `pokerace/eggs.py`) : une case « Œuf » de la roue (poids 2, en
  dernier : les cotes gardées s'allongent), tirée aussi par les cases événements et de rattrapage
  et par les missions, qui prennent les cases de la roue. Sa rareté se tire au palier du joueur
  (`eggs.ODDS`, plus rare avec les badges ; une série de missions monte le palier) : commun
  (300 pas), peu commun (600), rare (un starter, 1000), épique (Minidraco, Embrylex, Draby, Terhal,
  Griknot, Solochi, 1500) ; doublée, deux œufs. Le Pokémon se tire tout de suite dans le Pokédex
  du jeu (`eggs.POOLS`) mais ne se dit qu'à l'éclosion. Le relais compte les pas
  (`Strategy._bingo_moved`, pendant un épisode en cours, pas les sauts d'une téléportation) et,
  les pas faits, donne le Pokémon au jeu comme le légendaire (`givemon`, `Eggs._hatch`) au niveau
  du meilleur Pokémon de l'équipe à ce moment ; un jeu qui ne sait pas donner de Pokémon n'a
  jamais la case, et un œuf déjà là l'attend. En Soul-Link 2v2, le coéquipier reçoit un œuf de la
  même rareté (même absent), et les deux Pokémon sont liés entre eux (`Mon.gift` = la clé de la
  paire, `rules.Tracker.link`), chacun K.O. jusqu'à ce que l'autre éclose (« SOUL-LINK : OEUF EN
  ATTENTE ») ; ni capture ni rencontre de zone en Nuzlocke. Le légendaire de la série de missions
  vient dans un œuf légendaire (2500 pas), son espèce choisie et dite sur la page Joueur, lié au
  légendaire du coéquipier comme avant. Gardés dans `rooms.json` (`Plays.eggs`) ; la page Joueur
  les montre (« Tes œufs », rareté et pas restants), le coin du jeu aussi (« OEUF RARE : ECLOT DANS
  230 PAS »). Vu sur la page Joueur avec un relais de test.
  Essayés en jeu sans fenêtre le 30 novembre 2026 (relais de test `egg_relay.py` / `soul_relay.py`
  dans le scratchpad de la session) :
  - Noir 2 (chambre, 0 Pokémon) : un œuf qui éclot après 5 pas faits en marchant ; Salamèche niveau 5
    dans l'équipe, qui suit le joueur ;
  - les 7 jeux (Platine, HeartGold, SoulSilver, Noir, Blanc, Noir 2, Blanc 2) : le Pokémon dans
    l'équipe, au niveau du meilleur (« givemon: … in the party ») ;
  - une ROM v3 (« Noir 2 v3 random 1 », nouvelle partie) : pareil. Un état de la ROM d'origine chargé
    avec une ROM v3 se fige au don : l'état garde la table des fichiers de l'autre ROM. Toujours
    tester une ROM randomisée depuis son propre démarrage ;
  - le Soul-Link à deux jeux (Noir 2 et Blanc 2 sur le même relais) : le Pokémon du premier éclos
    K.O. en attendant, puis lié à celui du coéquipier, et les deux jeux le disent ;
  - équipe pleine (6 Pokémon, ROM v3) : le jeu n'appelle pas le don. Depuis le 30 novembre, l'œuf
    prêt reste au relais (gardé dans `rooms.json`, plus perdu si le jeu se ferme) avec « OEUF RARE
    PRET : EQUIPE PLEINE » une fois et « OEUF RARE : EQUIPE PLEINE » dans le coin, et il éclot dès
    qu'une place se libère.
  Tests du relais (`test_eggs.py`) : œuf doublé (deux paires), gardé au redémarrage du relais, les
  deux Pokémon liés morts ensemble, pas la rencontre de la zone en Nuzlocke, niveau 5 sans Pokémon,
  équipe pleine.
- **Vitesse du jeu** (mutateur, ×2 par défaut, ou ×1, ou ×3) : chaque jeu tourne autant de fois plus
  vite. Les durées des effets et des événements ne dépendent pas de la vitesse : elles se comptent en
  secondes jouées, comme un joueur les sent (`mp_effects.h`, StartConsole). Elle vaut aussi pendant
  la pause bug. Seul un duelliste en mode combat repasse à ×1 : le lien du Club Wi-Fi et ses délais
  vont au rythme de l'horloge réelle, et le joueur ne veut pas risquer un duel accéléré jamais
  essayé (novembre 2026). Le temps de jeu de l'anti-triche est
  compté à cette vitesse, et l'horloge du jeu n'est recalée qu'au-delà de 5 minutes d'écart.
- **Même heure pour tous** (mutateur, activé par défaut) : l'horloge de chaque jeu est celle du PC
  du serveur, chez tout le monde, même à l'autre bout du monde. Le jour et la nuit changent les Pokémon sauvages
  et certaines évolutions (Riolu le jour, Korillon la nuit) : sans ça, un joueur en avance de 8 h
  ne joue pas la même partie. Le relais envoie son heure avec la course ; le jeu remet son horloge
  dessus quand elles s'écartent de plus de 2 minutes (au démarrage, et après un gel ou une pause,
  où l'horloge du jeu s'arrête). Le temps de jeu n'en dépend pas (Platine le compte sur un autre
  minuteur), donc l'anti-triche n'est pas faussé.
- **Anti-triche** (mutateur, activé par défaut ; `multiplayer.h`, `pokerace/playtime.py`), dès que
  la course a démarré :
  - pas d'avance rapide, de sauvegarde d'état ni de « RESET GAME » (F5, F8 et le menu disent
    « BLOQUE PENDANT LA COURSE ») : seule la vitesse du mutateur fait aller plus vite ;
  - un jeu qui n'entend plus le serveur pendant 15 s se fige sur « CONNEXION PERDUE » jusqu'au
    retour de la connexion ;
  - sauvegarde auto : toutes les 10 secondes et juste après chaque bonus ou malus, le jeu prend tout
    seul une sauvegarde d'état (`<sauvegarde>.race.state`, sans ouvrir de menu ; ses 20 Mo s'écrivent
    sur un fil à part, le jeu ne s'arrête pas). Relancé pendant la
    même course (un plantage, ou fermé pour annuler un malus), il repart de là tout seul. Une
    autre course (nouveau numéro après une remise à zéro) ne la recharge pas ;
  - chaque jeu envoie son temps de jeu (le compteur de la sauvegarde). Le relais le compare au
    temps que la course a laissé jouer (épisodes en cours, duels en mode combat, le surplus du
    Turbo). La page d'organisation, et elle seule, signale en rouge un joueur qui a joué plus de
    2 minutes hors course, ou qui est revenu en arrière de plus de 30 s (jeu relancé, ou vieille
    sauvegarde). Le temps donné et non joué (menu pause, gel) n'est pas mis de côté.

  Ce qui reste possible : un éditeur de mémoire ou un jeu modifié ; relancer le jeu efface un malus
  de console en cours (gel, commandes inversées…), mais relancer coûte à peu près le même temps.

**Vérifié en jeu** (Platine US, dans la chambre de départ) :
- gel et reprise, avec le chrono ;
- +1000 P$ : la carte de dresseur passe de 3000 à 4000 ;
- +5 Potions ;
- écran noir et turbo reçus pendant une pause : ils ne démarrent qu'à la reprise, leur compte à
  rebours s'arrête pendant la pause suivante, puis l'écran noir finit à l'heure prévue ;
- le nombre de badges envoyé par le jeu (0 dans la chambre de départ) ;
- mutateur : le jeu envoie la personnalité et le lieu de capture (Ouisticram, Route 201), et un
  K.O. imposé par le relais met bien le Pokémon à 0 PV (sauvegarde de test avec le starter) ;
- brouillard (centré sur le joueur), bouton A en panne avec leur compte à rebours, et la
  berceuse (le starter endormi). L'équipe mélangée n'est pas encore essayée en jeu : la sauvegarde
  de test n'a qu'un Pokémon.

**Vérifié en jeu le 15 décembre 2026**, sans fenêtre, sur la sauvegarde terminée (`test/rocs/platinum.sav`,
dehors en (690, 800), carte 373) avec un relais de test :
- les badges d'une partie qui en a déjà : le jeu en envoie 8 ;
- les commandes inversées : DROITE fait aller le joueur à gauche (x de 690 à 685) ;
- l'équipe mélangée : l'ordre des six Pokémon change ;
- les objets du palier le plus haut, comptés dans la mémoire du jeu avant et après : Hyper Potion
  3 → 6, Hyper Ball 622 → 632, Rappel Max 3 → 5, Guérison 7 → 9 ;
- une case événement, course lancée, déclenchée en marchant dessus (« Case événement : écran noir
  15 s », appliqué par le jeu). Sans course lancée, les cases ne font rien : c'est voulu.

## Ce qui est fait, ce qui reste

| Étape | État |
|---|---|
| Serveur, salles, mot de passe, pages web, faux joueur | fait, testé (15 tests) |
| Platine : position, carte, caméra, dessin des autres joueurs | fait, compilé, testé en jeu (chambre du héros, un faux joueur qui marche autour) |
| Vrais sprites de dresseur (Lucas, Aurore) au lieu des silhouettes de couleur | fait (Platine), vérifié dans la chambre de départ avec deux faux joueurs |
| Joueurs cachés derrière les arbres et les meubles, sprites à vélo ou en Surf | fait (7 novembre 2026), avec le monde dessiné par la carte graphique (`--wide-gpu`). Voir le détail ci-dessous |
| Le premier Pokémon des autres joueurs les suit (HeartGold / SoulSilver) | fait (7 novembre 2026), essayé sur la Route 29 avec Germignon et Pikachu. Voir le détail ci-dessous |
| Wi-Fi du jeu (Nintendo WFC via Kaeru et Wiimmfi) | fait : le test de connexion des réglages WFC de Platine réussit |
| Combats 1v1 au Club Wi-Fi | fait : un combat entre deux PC essayé le 31 octobre 2026 ; en 5e génération, Noir 2 entre deux PC très éloignés le 8 novembre 2026 (voir plus bas) |
| Combats 2v2 à quatre | impossibles en ligne sur Platine (voir plus bas) |
| HeartGold, SoulSilver | fait (une seule table pour les deux, `MpGame::HeartGoldSoulSilver`) : position, caméra et autres joueurs dessinés (leurs sprites de dresseur, tirés de la ROM), grille de Johto et Kanto, badges (16), argent, temps de jeu, équipe, avancée jusqu'à Red (l'arrivée), effets sur la sauvegarde, Téléport (la Corde Sortie du jeu envoyée au dernier Centre Pokémon), la règle des Rappels, les rencontres sauvages du Nuzlocke (zones en français), Rencontre rare et Shiny ; vérifié sans fenêtre sur une partie neuve de SoulSilver (argent, Poké Balls, PV / 2, Téléport depuis la Route 29, un Tarsal rare et un Hoot-hoot chromatique sur la Route 29, capture refusée après la 1re rencontre). Le jeu les voit par ses quelques fonctions de course (`tools/soulsilver/race_funcs.txt`, regardées à côté des sondes du recompilateur : `FuncWatch::AttachAfter`). Essayés le 5 novembre 2026 sur SoulSilver : « pas de soins » au Centre Pokémon de Ville Griotte (même commande de script que Platine, `ScrCmd_HealParty` : bandeau « PAS DE SOINS AU CENTRE », l'équipe garde ses PV ; soignée sans l'effet), le Rappel de la roue depuis le Sac hors combat et en combat (le Pokémon revient à la vie, sans K.O. imposé en Nuzlocke : en combat, le jeu lit l'équipe du combat tant que son crochet tourne après celui du terrain, `MpGame::Battle`, et n'envoie son équipe qu'une fois le Rappel sorti du Sac, `RevivePending` ; avant, le relais recevait les PV d'avant le Rappel et remettait le Pokémon K.O.). L'arrivée essayée le même jour sans monter jusqu'à Red : la variable de Red battu (0x40FD, mise à 1 par son script, `scr_seq_0107_D41R0108` de pokeheartgold) écrite dans une copie de la sauvegarde de test de HeartGold, le jeu envoie l'arrivée (histoire à 100 %) et le relais écrit « entre au Panthéon : vainqueur de la course » ; la sauvegarde telle quelle, juste avant sur le même relais : 3 %, pas d'arrivée. Le Club Wi-Fi : un duel entre deux PC fait par le joueur et un ami fin octobre 2026 (deux HeartGold) ; sur un même PC, le combat ne se lance qu'avec le programme de test (essayé le 6 novembre 2026, voir « Les combats entre joueurs ») |
| Diamant, Perle | hors du projet |
| Noir 2, Blanc 2 | commencé (`frontend/mp_gen5.h`, `MpGen5`, l'autre moteur) : position, zone, argent, badges, temps de jeu, lus depuis le `GameSystem` du jeu (pointeur global `g_GameSystem`, structures de la décompilation pokebw2) ; la page de la course les montre. L'équipe aussi (le `PokeParty` du `GameData`, ses Pokémon rangés et chiffrés comme en Gen 4 mais de 0xDC octets), et les combats sauvages sont signalés au relais (le Pokémon que reçoit `BtlSetup_SetWildNormal`) : le Nuzlocke et le Soul-Link sont proposés. Les effets de la roue sur les données marchent comme en Gen 4 : argent (le bloc `TrainerGameInfoSave`), objets (le `BagSave` : les Balls, le Repousse et la Corde Sortie dans la poche Objets, les soins, Rappels et Super Bonbon dans la poche Médicaments en +0x7D8), et soins, PV / 2, poison, sommeil, K.O. et équipe mélangée (la partie « équipe » d'un Pokémon n'y fait que 0x54 octets). Vérifié sans fenêtre sur une partie neuve de Noir 2 et de Blanc 2 (position, argent, badges, temps de jeu ; l'équipe trouvée, vide avant le starter ; argent +1000, 5 Poké Balls et un Rappel vus dans le sac). Rencontre rare et Shiny aussi : le Pokémon sauvage que fait `FieldEncount_CreateWildPkm`, son espèce changée dans ses paramètres, ou son verrou mis à `WILD_SHINY_FORCED` (le jeu tire alors lui-même une personnalité chromatique) ; et Pas de soins, la commande de script du Centre Pokémon (`s0104_PokePartyRecoverAll`, le même crochet qu'en Gen 4). Essayés le 6 novembre 2026 sur la sauvegarde terminée de Noir 2 (`test/rocs`, Route 19) : un combat sauvage, Rencontre rare (un Togepi à la place d'un Chacripan), Shiny (un Ratentif chromatique), Pas de soins et les effets sur l'équipe (PV / 2, poison, K.O., équipe mélangée, soins). Les autres joueurs sont dessinés avec les sprites du héros et de l'héroïne du jeu (lus dans la ROM : leurs codes d'objet 0xE7 et 0xF0, leur fichier dans la table des modèles `a/0/4/7`, leurs 24 images dans `a/0/4/8`, `MpSprites::LoadGen5`), placés par la caméra du jeu : son `G3DCamera` (`GameSystem` +0x20 le Field, +0x10 sa `FieldCamera`, +0xC son `G3DCamera` ; sinus, cosinus et rapport de la projection en +0x4 / +0x8 / +0xC, œil, haut et cible en +0x20 / +0x2C / +0x38) ; vérifié sans fenêtre, un faux joueur une case à droite du joueur, dans la chambre et en marchant dans Pavonnay (`test/bw/peers_relay.py`). La carte des pages : la grille d'Unys (le `MapMatrix` du `GameData`, la zone de chaque carré de 32 × 32 cases, `MpGen5::ReadMatrix` ; le jeu dit la matrice 0 dehors, une autre dans une maison, un portail ou Volucité) et le nom de chaque zone en français (`pokerace/web/bw2_maps.json`, fait par `tools/bw2/maps_table.py` depuis les zones de la décompilation pokebw2, les noms français pris sur Poképédia) ; vérifié sans fenêtre (la grille de 29 × 27 carrés, Pavonnay au bon endroit, la matrice 257 dans la chambre) et sur la page des spectateurs. Les cases événements s'y posent par cartes entières ; avec la ROM (`--roms`), seulement là où l'on peut marcher (le terrain d'Unys, `_gen5` dans `pokerace/terrain.py`, d'après `map_matrix_data.py`, `map_terrain_data.py` et `map_attr.c` de pokebw2 : la matrice 0 de `a/0/0/9`, le sol de chaque carte dans `a/0/0/8`, ses drapeaux mur 0x1 et eau 0x2) ; vérifié sur les ROM de Noir 2 et Blanc 2 (la grille lue est celle que le jeu envoie, les chemins se suivent d'une carte à l'autre) et sur la page des spectateurs (12 cases tirées autour de Méanville, Pavonnay et Vaguelone, toutes là où l'on marche). Avec la ROM, la page montre la Carte d'Unys du jeu (`a/0/8/4` : deux couches de 256 couleurs, chaque case de l'image avec l'une de 16 palettes ; et ses 85 lieux, `a/0/8/5`, d'après `townmap_grh.c` et `town_map_data.py` de pokebw2), chaque carte de la grille sur la ligne de sa zone ; vérifié sur la page des spectateurs (deux faux joueurs sur les cercles de Méanville et de Pavonnay, les cases sur les lignes des routes, un clic qui retombe dans sa zone) et sur les deux ROM (la même carte). Les lieux à grille propre (Volucité, les ponts, la Ville Noire, les grottes…) y sont nommés et leurs joueurs placés à leur lieu, d'après la zone du joueur ou celle de son bâtiment (`parent` de `bw2_maps.json`) ; vérifié sur la page (un joueur à Volucité, un dans son Centre Pokémon, pâli, à côté, un sur le Pont Sagiciel). Téléport : quand le joueur est libre (le jeu demande un événement à `CheckFunfestMissionEvent` seulement entre deux pas, sans bouton, sans fondu), le jeu part à la place dans `EventMapChangeTeleport_Create`, la Téléportation du jeu vers le dernier Centre Pokémon (devant la maison s'il n'en a vu aucun), là où sa zone permet le Vol (le bit 13 du drapeau +0x1E de son en-tête, `a/0/1/2`) et sans partenaire qui le suit (`FLAG_FOLLOWER` 0x966 : Matis au début) ; vérifié sans fenêtre dans Pavonnay. La règle des Rappels : l'écran d'équipe (`StatusRcv_CanUseItem`, `PokeList_SubFromBag`, comme en Gen 4) et le combat (`UseBagItem` : un Rappel refusé devient « aucun objet », sans effet, et reste dans le sac), le compte des Rappels de la roue gardé dans la sauvegarde (la variable 0x405A, qu'aucun script ni code des quatre jeux n'utilise). Les Balls refusées en combat contre un Pokémon interdit par le Nuzlocke (`IsPokeBallTargetHiding` répond qu'il se cache : le jeu refuse avec ses mots et garde la Ball). L'arrivée : la fin du jeu (`EventGameClear_Create`, le Maître battu) ; l'avancée de l'histoire d'après les badges. Essayés le 6 novembre 2026 sur la sauvegarde terminée de Noir 2 : le refus des Balls (une 2e rencontre de la Route 19 en Nuzlocke : le jeu refuse avec ses mots et garde la Ball) et le Rappel Max de la roue en combat (le jeu dit qu'il n'en reste aucun, le relais écrit une seule fois que le Pokémon revient à la vie). Pas encore l'arrivée : le même jour, trois membres du Conseil 4 battus sans fenêtre (Pieris, Kunz et Percila, leurs Pokémon au niveau 7 par un effet de test « niveau des dresseurs » à 10 %), puis Anis : sa salle devient noire quand on y entre (le jeu y allume un brouillard noir opaque pendant qu'elle lit un passage de son roman ; notre dessin 3D est celui de melonDS 1.1, au code près) et son combat commence après son texte, une case plus haut (vérifié sans fenêtre depuis `test/rocs/black2-ligue.sav`, puis en jeu par le joueur le 6 novembre). L'essai d'avant s'arrêtait une case trop tôt et appuyait sur A dans le vide : ce n'était pas un bug. Puis Iris et l'arrivée, en jeu par le joueur le 6 novembre sur un relais local : le Panthéon, la fin du jeu, et « votre équipe a gagné » |
| Noir, Blanc | fait, sur le même moteur (`MpGen5`) : les mêmes structures que Noir 2 sauf quelques décalages lus dans leur code (le pointeur global `GameSystem` 0x02146248 dans Noir, 0x02146268 dans Blanc ; le `MapMatrix` et le `PlayTime` du `GameData` en +0x18C et +0x6AC ; les drapeaux après 318 variables, en +0x27C de l'`EventWork`), et les fonctions que la course regarde trouvées par `tools/bw1/match_bw2.py` puis vérifiées à la main (mêmes arguments, mêmes décalages), avec leur nom de Noir 2 dans les tables (`tools/bw1/aliases.txt`) ; le moment libre de la Téléportation y est la vérification des Pouvoirs (`FIELD_EVENT_CHECK_CreateGPowerExpireEvent`, appelée seulement quand le joueur est libre). Les autres joueurs y sont le héros et l'héroïne de Noir et Blanc, leurs 32 images (`a/0/4/8` et `a/0/4/9`, codes 1 et 4). Vérifié sans fenêtre sur une partie neuve de Blanc : position, argent (3000 puis 4000), badges, temps de jeu, équipe, le starter choisi et les deux premiers combats, un faux joueur dessiné à côté du joueur, la Téléportation dans Renouet. Le Shiny de la roue et de la « Saison chromatique » : leur verrou de chromatique n'a pas de valeur « forcé », alors la personnalité que `FieldEncount_CreateWildPkm` passe à `POKE_TOOL_SetupPartyParamEx` (sur la pile, `[sp+8]`) est réécrite, sa moitié haute choisie pour que l'ID, l'ID secret et les deux moitiés donnent moins de 8 (la moitié basse et le talent gardés ; `MpGame::EnteredGen5Setup`). Leurs paramètres du sauvage et leur gestionnaire de rencontres sont sur la pile (la DTCM du processeur), pas en RAM principale : `MpGame::Ptr` lit les deux ; avant, Rencontre rare, Shiny et les événements sur les sauvages ne faisaient rien sur Noir et Blanc. Vérifié sans fenêtre sur Blanc, Route 1 : la « Saison chromatique » réglée à « tous », 3 sauvages sur 3 chromatiques (étincelles en combat, le jeu les lit lui-même chromatiques). Aussi sur Blanc, Route 1 : la Rencontre rare (un Goinfrex à la place d'un Ratentif), « Sauvages costauds » (niveau ×1,3), « Chaos sauvage » (espèce au hasard), et le refus des Balls : « Captures interdites », et le Nuzlocke contre une 2e rencontre de la Route 1 (le bandeau « PAS DE CAPTURE ICI », le jeu dit ne pas pouvoir viser et garde ses Poké Balls). La carte des pages : leur grille d'Unys, envoyée comme celle de Noir 2 (le `MapMatrix` a la même forme, `map_matrix.c` d'aletheia) ; avec la ROM (`--roms`), leur Carte d'Unys, la même que celle de Noir 2 une archive plus loin (`a/0/8/5`, ses lieux `a/0/8/6`, d'après `townmap_grh.c` et `townmap.c` d'aletheia), et leur terrain (les mêmes archives `a/0/0/9` et `a/0/0/8`) ; le nom de chaque zone vient de `pokerace/web/bw1_maps.json`, fait une fois depuis la ROM par `tools/bw1/maps_table.py` (l'en-tête de chaque zone, `a/0/1/2`, dit le numéro du nom de son lieu, nommé d'après les listes de PKHeX ; aletheia n'a pas les noms des zones). La carte d'Unys de Blanc s'affiche sur les pages avec sa ROM, ses villes et routes en français (un faux joueur à Renouet tombe sur Renouet) ; la droite d'ajustement de Noir 2 sert pour les zones sans lieu sur leur carte. Noir démarre depuis la sauvegarde d'un joueur, rejoint le relais et reçoit les effets. Les Rappels essayés sur Blanc le 5 novembre 2026 : le Rappel de la roue relève un Pokémon K.O. depuis le Sac (le compteur de la sauvegarde, la variable 0x405A, passe de 1 à 0 ; de 2 à 1 avec deux), un Rappel hors roue est refusé (« It won't have any effect », bandeau « RAPPELS INTERDITS PENDANT LA COURSE »). Le Wi-Fi : le test de connexion des réglages Nintendo WFC de Blanc réussit par Kaeru WFC. Les duels : un combat au Club Wi-Fi joué jusqu'au bout entre Noir et Blanc sur un même PC le 6 novembre 2026 (voir « Les combats entre joueurs »), pas encore entre deux PC ; pas essayée en jeu : l'arrivée (leur première fin, Ghetis battu), faute de partie à la Ligue (trop longue à faire, d'après le joueur) : `EventGameClear_Create` est dans les tables des quatre jeux de 5e génération, et le relais traite leur arrivée comme celle de HeartGold, essayée ; la même accroche a donné l'arrivée de Noir 2 le 6 novembre |

**Les ROM randomisées v3 (25 novembre 2026).** 15 Noir 2 et 15 Blanc 2 dans `ROM course v3/`
(« Noir 2 v3 random 1 » à 15, « Blanc 2 v3 random 1 » à 15), faites avec les réglages
`Settings randomisation Pokérace Noir 2 v3.rnqs` / `Blanc 2 v3.rnqs` (randomiseur UPR 1.7.2) :
ceux de la v2, sauf les starters tirés au hasard parmi tous les Pokémon (plus seulement ceux à
deux évolutions), et le taux de capture minimal au palier 3 sur 4 (juste avant le plus facile) ; les
dresseurs gardent leurs niveaux, comme en v2. Les attaques à PV fixes sont bannies partout (26 novembre) :
l'option « No Game-Breaking Moves » du randomiseur 1.7.2 ne retire que Sonic Boom et Draco-Rage des CT
et tuteurs qu'il tire, et la course garde les attaques apprises par niveau ; alors le programme qui
fait les ROM (`MakeRoms.java`, à côté des réglages dans `randomiseur/`) rouvre chaque ROM et remplace
Sonic Boom, Draco-Rage, Frappe Atlas, Ombre Nocturne et Vague Psy (49, 82, 69, 101, 149) dans les attaques
par niveau, les CT, les tuteurs et les équipes des dresseurs, par une attaque du même type
(Vive-Attaque, Ouragan, Balayette, Châtiment, Choc Mental, ou la suivante de sa liste si déjà là) ;
`VerifyBan.java` relit les 30 ROM : il n'en reste aucune. Pas les attaques des œufs (le randomiseur
1.7.2 ne les lit pas) : les œufs de la course éclosent avec les attaques par niveau. Des noms autres que ceux de la v2, pour que leurs sauvegardes ne se
mélangent pas.

**La machine à CT (25 novembre 2026).** Une case bonus de la roue, gardée dans l'inventaire (volable
comme les autres). Un jeu de 5e génération lit ses CT dans son propre code au lieu de la ROM
d'origine, chaque ROM randomisée ayant les siennes (`Game.ReadTmMoves`, `frontend/mp_game.h` : la
table de l'ARM9 après les mots 0x0387, 0x0388, 92 CT, 6 CS sautées, CT93 à 95), et les envoie une fois
par connexion (`{"t":"tms"}`, `game.log` : « tms: the ROM's 95 TM moves sent »). Platine, HeartGold
et SoulSilver (26 novembre) : 92 CT, après 0xD1 à 0xD4 en Platine (0x020F0BFC), après 0x1E, 0x32 en
HeartGold / SoulSilver (0x021000CC, dans leur ARM9 compressé), les 8 CS après elles reconnues à leurs
quatre premières (Coupe, Vol, Surf, Force, jamais changées par le randomiseur) ; leur poche CT dans
la sauvegarde en 0x9A0 (Platine, 100 cases) et 0x9B0 (HeartGold / SoulSilver, 101), vérifiée sur les
sauvegardes terminées. Jamais une CS. La
page Joueur les liste de la plus puissante à la plus faible, nom français, type et catégorie
(`pokerace/tms.py`, `web/moves_fr.json`, valeurs de Noir 2 / Blanc 2 tirées de PokéAPI), et la CT
choisie arrive dans la poche CT du sac. Seuls les jeux de 5e génération peuvent la tirer (ils
annoncent `tm` dans leurs capacités). Essayé sans fenêtre le 25 novembre avec un relais de test
qui donne la CT05 : Platine, HeartGold, SoulSilver (92 CT, CT01 Mitra-Poing), Blanc et Noir 2 (95,
CT01 Aiguisage), et « Noir 2 v3 random 1 » lancée depuis son écran titre (CT01 Exploforce : la table
randomisée) ; chaque fois « effect item: done ». Un état sauvegardé garde le code de la ROM d'où il
vient : pour lire les CT d'une ROM randomisée, la lancer depuis son écran titre.

**Les ROM randomisées.** Essayé le 6 novembre 2026 sur une ROM de Blanc 2 US randomisée par le
joueur avec Universal Pokémon Randomizer (évolutions, starters, dresseurs, Pokémon fixes et
sauvages, CT, tuteurs, échanges en jeu ; ni statistiques ni types). Le jeu la reconnaît (même code
IRDO ; melonDS prévient seulement que sa taille, 287 Mo, n'est pas celle d'une cartouche), retrouve
les 33 605 fonctions de sa table et rejoint le relais. Depuis la sauvegarde terminée de `test/rocs`,
sur la Route 19 : les combats sauvages arrivent au relais avec les espèces randomisées (12 combats,
7 espèces, toutes dans la liste de la Route 19 du journal du randomiseur), la 1re rencontre du
Nuzlocke aussi ; la Rencontre rare (un Gruikui à la place d'un Okéoké), le Shiny (un Cochignon
chromatique), « Chaos sauvage » et « Monotype » (tiré : Plante, que des Pokémon Plante) passent
par-dessus. Ces options ne changent que des données ; une option qui modifie le code du jeu (les
« Misc. Tweaks ») pourrait toucher une fonction que la course regarde : `game.log` le dit (`first
bytes of N of 33605 overlay functions` ; s'il en trouve moins, une fonction peut manquer). Le
lanceur nomme la sauvegarde d'après le jeu (`saves/white2.sav` pour Blanc 2). Une ROM randomisée
posée dans `roms` à côté de l'originale (même code de jeu) a sa propre sauvegarde, au nom de son
fichier (`saves/Blanc 2 US randomisé test Pokérace.sav`), et la liste écrit ce nom sous sa vignette ;
la ROM posée la première dans le dossier (date de création du fichier) garde `white2.sav`, et c'est
elle que lancent `--game IRDO` et le raccourci du bureau.

Essayé le 8 novembre 2026 sur les 20 ROM randomisées du joueur (10 de Noir 2, 10 de Blanc 2) :
mêmes codes de jeu ; leur code (ARM9 et overlays, comparés aux ROM originales) ne change aucune
des fonctions que la course regarde ; toutes démarrent une partie neuve jusqu'à la chambre, avec
33 605 fonctions sur 33 605. Sur « Noir 2 random 1 » : la sauvegarde terminée de Noir 2 s'y charge
et rejoint le relais ; `givemon` ajoute un Reshiram niveau 10 ; dans une partie neuve, le starter
randomisé (un Volcaropod niveau 5) arrive au relais ; le premier combat contre Matis, avec un
effet de test « niveau des dresseurs » à ×2 pour bien voir l'écart (celui de la course, « Dresseurs
survoltés », est à ×1,2) : son Luminéon passe du niveau 6 au niveau 12 (`random event: a trainer
of class 145, its levels changed` dans `game.log`). `--roms` ne lit que les ROM posées dans le dossier
même, pas dans ses sous-dossiers ; le relais n'y prend que les cartes et les icônes, donc le dossier
des ROM originales suffit.

Les réglages du randomiseur de la course (`Settings randomisation Pokérace Blanc 2.rnqs`, lu le 9
novembre 2026 : Universal Pokémon Randomizer 1.7.2, version 172, 36 octets ; les mêmes pour Noir 2) :
au hasard, les starters, les sauvages (sans restriction, saisons à part, objets tenus), les Pokémon
fixes (légendaire pour légendaire), les dresseurs (Pokémon, noms, catégories ; le rival garde son
starter ; dernier stade dès le niveau 35 ; niveaux +15 %, auxquels « Dresseurs survoltés » s'ajoute),
les attaques des CT (20 % d'offensives solides ; toutes les CS pour tous) et des tuteurs (attaques de
terrain gardées), les échanges en jeu, les objets au sol et les Hidden Grottos (ce dernier et le
texte le plus rapide sont ses deux « Misc. Tweaks » ; le code changé ne touche aucune fonction que
la course regarde, vu plus haut) ; pas changés : les statistiques, types, talents, évolutions,
attaques par niveau et attaques elles-mêmes. Le guide des joueurs les liste (« Les ROM randomisées »).

Les réglages refaits après la course du 21 novembre 2026 (`Settings randomisation Pokérace Noir 2
v2.rnqs` et `… Blanc 2 v2.rnqs`, à côté des premiers, hors du dépôt), changés octet par octet :
noms des dresseurs et de leurs catégories gardés ; starters au hasard parmi ceux à deux évolutions ;
niveaux des dresseurs inchangés (+15 % avant) ; taux de capture minimum au niveau 4, le plus facile ;
échanges en jeu : seulement le Pokémon donné ; objets au sol tirés au hasard, pas mélangés. Le reste
comme avant, demandé le 21 novembre : les légendaires sauvages possibles, une rencontre comme une
autre, et les Pokémon des dresseurs tout à fait au hasard, légendaires compris (dernier stade dès le
niveau 35).

Les ROM de la course suivante, faites le 22 novembre 2026 avec ces réglages : 15 de chaque jeu,
« Noir 2 v2 random 1 » à 15 et « Blanc 2 v2 random 1 » à 15, dans `ROM course v2/` (hors du dépôt),
chacune avec sa graine dans `seeds.txt` (mêmes réglages, même graine, même randomizer : la même
ROM). Toutes différentes, codes IREO et IRDO, 274 Mo comme la ROM de test du 6 novembre (le randomizer
enlève le remplissage de la cartouche), 30 trios de starters différents. Le randomizer 1.7.2 n'a pas de ligne
de commande : `tools/bw2/MakeRoms.java` appelle ses classes comme sa fenêtre (`Settings.read`, les
noms de son dossier, `Gen5RomHandler`, `Randomizer.randomize`), sous Java 8. Leurs noms ne sont pas
ceux de la v1 : la sauvegarde d'une ROM porte le nom de son fichier, et une ROM v2 nommée comme une
v1 reprendrait l'ancienne partie.

**Le GAME OVER d'un camp et la nouvelle partie** (`pokerace/camps.py`, 9 novembre 2026).
- Le camp : une équipe en 2v2, un joueur seul sinon.
- En Nuzlocke (Soul-Link compris), quand chaque joueur du camp a au moins un Pokémon connu et que tous sont morts ou interdits, sans Rappel de la roue en attente dans un sac, le relais garde le camp en GAME OVER (`room.over`, gardé dans `rooms.json`). Il l'écrit dans le journal et envoie `{"t":"gameover","on":1}` à leurs jeux.
- Le jeu affiche alors « GAME OVER / VEUILLEZ CHANGER DE ROM ET RECOMMENCER » et se fige comme pendant une pause, sans sauvegarde automatique (`MpRace.gameOver`, `RaceHolds`). Il le redit à un jeu qui revient, après son premier état.
- Une sauvegarde vierge (temps de jeu revenu d'au moins 30 s à 10 minutes ou moins, aucun badge ; la règle `new_save`, cochée par défaut) efface le Nuzlocke de son joueur (`Tracker.forget`), et celui de ses coéquipiers encore en GAME OVER, puis lève le GAME OVER (`on:0`).
- L'organisateur a sa section « Camps » sur sa page :
  - `/api/camp` `{room, camp: "A"|"B"|nom, action}` ;
  - `lift` relance les jeux sans ranimer personne ;
  - `reset` efface le Nuzlocke du camp et lève son GAME OVER ;
  - la remise à zéro de la course et « Finir la partie » les lèvent tous.
- Vérifié :
  - par les tests du relais (`test_camps.py`) ;
  - par un relais de test avec trois faux jeux (l'équipe A tombe, ses deux jeux reçoivent `on:1`, la page montre le camp, « Annuler » et « Remettre à zéro » renvoient `on:0` et écrivent le journal) ;
  - dans le jeu, sans fenêtre (Noir 2, la chambre, `test/bw/b2_i1.st`, un faux relais qui envoie `on:1` puis `on:0`). Le bandeau s'affiche et l'image reste la même sous lui, le temps de jeu envoyé au relais aussi. Après `on:0`, le bandeau part, le temps de jeu repart et le joueur remarche avec les touches.
- La bande du bandeau (celle de la pause aussi) contient maintenant sa petite ligne : elle débordait dessous.
- Limites :
  - une capture partie droit au PC sans passer par l'équipe n'est pas vue, d'où un faux GAME OVER possible (l'organisateur l'annule) ;
  - après un redémarrage du relais, la sauvegarde vierge n'est reconnue qu'une fois un premier temps de jeu revu ; avant, c'est le bouton ;
  - « Remettre à zéro » avec l'ancienne partie encore chargée : sa prochaine équipe est la première du relais, donc d'avant la course (mise K.O.), et le camp retombe en GAME OVER. C'est à faire une fois la nouvelle ROM lancée ; la page le dit ;
  - un joueur qui arrive en Nuzlocke avec une partie déjà avancée (plusieurs Pokémon, aucun de la lignée d'un starter) a tous ses Pokémon mis K.O. par cette même règle, donc un GAME OVER tout de suite ;
  - anti-triche coupé : quand le lien avec le relais coupe, le jeu oublie l'état de la course, GAME OVER compris, et se débloque jusqu'au retour du lien (`mp_net.cpp`).

**Les autres joueurs derrière le décor.** Essayé le 7 novembre 2026 sans fenêtre, avec un faux
joueur qui marche (Intel UHD 770, OpenGL 4.3) :
- SoulSilver Route 29 : les arbres le coupent ;
- Blanc Route 1 : les hautes herbes cachent ses jambes, et le joueur passe devant lui ;
- chambre de Noir 2 : le bureau et le PC le cachent.

Comment ça marche :
- Quand des joueurs sont à l'écran, `GPU3D_WideGpu_GL.cpp` relit aussi la profondeur du monde
  (`WideGpuDepthWanted`, `Wide.FrontDepth`).
- `multiplayer.h` la compare à la distance de chaque point du sprite, avec le near/far de la
  caméra du jeu : `Camera` +0x0C/+0x10 en 4e génération, `G3DCamera` +0x14/+0x18 en 5e.
- Les jeux dessinent leurs sprites à une profondeur fixe, plus près que les pieds : 17,4 sur la
  Route 29 (le compagnon aussi), 15,4 sur la Route 1 de Blanc, 9,3 dans la chambre de Noir 2.
  Le jeu mesure donc cet écart sur le sprite du joueur lui-même, au pixel de sa poitrine. Il ne
  cache rien tant que la mesure n'est pas plausible (entre −6 et 32), et cache un point quand le
  décor est plus près de plus de 4.
- Le nom reste par-dessus. L'ombre et la vague du Surf disparaissent quand les pieds sont cachés.

À vélo (état 1) et en Surf (état 2), les autres joueurs ont leurs sprites de vélo et de Surf, sans
compagnon. Avec le monde dessiné par le processeur (sans `--wide-gpu`), il n'y a pas de
profondeur : les autres joueurs restent par-dessus le décor. Platine n'a pas été essayé (pas d'état
sous la main), mais le contrôle sur le sprite du joueur le protège : sans mesure plausible, rien
n'est caché.

**Le Pokémon qui suit (HeartGold / SoulSilver).**
- Le premier Pokémon de chaque joueur part au relais dans `lead` : espèce, chromatique, femelle,
  forme ; 0 pour un œuf ou un Pokémon K.O.
- Les autres le voient marcher derrière lui, sur son chemin.
- Les sprites viennent de l'archive `a/0/8/1` de la ROM. Le membre vaut 297 + la somme, pour
  chaque espèce avant la sienne, de 1 + son nombre de formes + 1 si elle a un sprite femelle. Ce
  sont 8 images 4 bpp de 32 ou 64 pixels (haut, bas, gauche, droite, deux pas chacune) ; la palette
  1 est la chromatique.
- Pas de compagnon à vélo ni en Surf. Un compagnon juste derrière le dresseur est caché par lui,
  comme dans le jeu.

**Le test de toute l'appli (12 novembre 2026).** Sur un relais de test (127.0.0.1, sans mot de
passe ni clé), pas celui de la course :
- **Le relais, par un script** (2 058 vérifications) :
  - les pages et leurs droits : `/admin` et `/api` refusés (403) depuis un autre appareil ;
  - des requêtes absurdes (JSON cassé, types faux, NaN, infini, en-têtes faux) et des messages de
    jeu faux ou en rafale : aucune erreur 500, aucune connexion coupée, aucune trace d'erreur ;
  - une course entière dans chacune des 4 familles : règles, départ, pause, chaque case de la roue
    donnée, roue, événements, cases, duels, camps, fin d'épisode, fin ;
  - la vue `/state` d'un autre appareil ne montre pas ce qui est caché.
- **Les pages** : chaque commande de la page d'organisation et de la page Joueur, sans erreur.
  Sur un téléphone (375 px), la page d'organisation débordait de l'écran : corrigé.
- **Les vrais jeux, sans fenêtre**, rejoignant le relais :
  - les parties : Noir 2 et Blanc 2 ensemble (les sauvegardes terminées de `test/rocs`), Blanc
    (`w_c8.st`), SoulSilver (`ss_t.st`), Platine (`platinum.sav`) ;
  - chacun rejoint en 1 s ;
  - chaque effet donné par l'organisateur revient « Appliqué » : argent, objet, soin, commandes
    inversées, brouillard, gel, rencontre rare, nuit ;
  - la roue tourne dans le jeu ;
  - la roue de fin d'épisode tourne sous « EPISODE 1 TERMINE / EN ATTENTE DE L ORGANISATEUR » :
    son résultat attend dans le jeu et s'applique au départ de l'épisode suivant ;
  - en combat sauvage (Blanc), les effets sur l'équipe, le sac et l'argent attendent la fin du
    combat ; ceux sur l'écran et les commandes s'appliquent tout de suite.
- **Corrigé** : chaque événement d'épisode s'écrivait deux fois « Appliqué » par joueur dans le
  journal, une pour son annonce et une pour son effet. Il ne s'écrit plus qu'une fois.
- **Pour tester** : deux parties qui ont les mêmes Pokémon (les sauvegardes de Noir 2 et Blanc 2
  de `test/rocs`) déclenchent « ⚠ Échange entre rivaux » dès que l'équipe de l'une change. C'est
  normal : le relais reconnaît un Pokémon à sa valeur de personnalité.
- **Pas essayé** : les duels au Club Wi-Fi, Tailscale, plusieurs PC.

**Endurance, vitesse et baies (13 novembre 2026).** Sur le même genre de relais de test :
- **Le relais pendant 2 heures**, avec un script :
  - 8 faux joueurs de Noir 2 / Blanc 2 dans 2 salles : position deux fois par seconde, équipe,
    musique, réponse aux pings et aux effets ; chacun quitte la course toutes les 10 à 25 minutes
    et revient ;
  - des épisodes de 3 minutes enchaînés (48 par salle), un malus toutes les 20 s, une roue par
    minute, un événement toutes les 5 minutes, des cases toutes les 15 minutes ;
  - 3 pages qui lisent `/state` chaque seconde.

  Résultat : 58 départs et 58 retours, aucun refusé ; 2 470 effets « faits » ; aucun appel en
  échec ; mémoire du relais entre 12 et 36 Mo, sans montée ; `/state` (100 Ko) en 18 ms en
  moyenne, 53 ms au pire.
- **Une vraie partie pendant un épisode entier** : Blanc sur la Route 1 (`w_c8.st`), 20 minutes à
  marcher dans les herbes (29 combats sauvages), un malus toutes les 30 s et une roue toutes les
  3 minutes (45 en tout). Toujours dans la salle, aucun effet refusé, aucune erreur ; encore là
  une minute après la fin de l'épisode, en attente. Sa mémoire : de 556 à 585 Mo.
- **La vitesse avec les malus d'écran**, en 1920 × 1080 (une fenêtre plein écran), sur ce PC
  (Core i7-13700HX). Le temps d'une image, moyenne (95 % des images sous) :

  | Malus | ms |
  |---|---|
  | aucun | 5,6 (6,5) |
  | `fog` | 5,9 (7,1) |
  | `blackout` | 5,8 (6,8) |
  | `drunk` | 7,0 (8,3) |
  | `flip` | 5,9 (6,9) |
  | `lag` | 6,1 (7,2) |
  | `night` | 8,0 (11,6) |
  | une roue | 6,1 (7,5) |

  Pour 60 images par seconde, il faut moins de 16,7 ms : aucun ne ralentit le jeu ici. La nuit
  coûte le plus : sur un PC deux fois plus lent, elle pourrait le faire ramer.
- **Les baies tenues sous « Pharmacie fermée » sur Noir 2 / Blanc 2 : vues en combat le 15 décembre
  2026**, sans fenêtre, sur une ROM de la course Noir 2+ (même code que Noir 2) : Tomberro tient une
  Baie Oran, la moitié de ses PV en moins, trois combats sauvages sur la Route 19. Le jeu écrit
  « held item 155 ignored: the random event's closed pharmacy » à chaque combat ; Tomberro descend
  à 11 / 26 PV et finit K.O. sans manger la baie (`ItemEvent_AddItemCore`, overlay 167). Le chemin
  de Pavonnay à la Route 19 passe par le poste de garde (carte 438).
- **Pour tester** : un faux joueur en Python doit faire `shutdown` avant `close`. Sinon son fil de
  lecture garde la connexion ouverte et répond aux pings : le relais le garde dans la salle, et
  son retour est refusé (« room full »). Le relais n'y est pour rien : dès que le script s'arrête,
  ses joueurs partent. Un vrai jeu qui se ferme coupe bien sa connexion.

### Ce qui reste à faire

Dans `docs/a-faire.md`, la seule liste de ce qui reste.

### Pistes pour les autres jeux (relevées en ligne, à vérifier en jeu)

Ces adresses viennent de scripts Lua publics, recoupés entre eux :
- DevreeseJorik/Pokemon-Research ;
- kiwi515/Gen4RPC ;
- NDS-Ironmon-Tracker ;
- VampyreVK/DSiRPC ;
- PKHeX ;
- les décompilations pret et pokebw2.

`S` est le bloc de sauvegarde en mémoire ; il donne la case, que le jeu met à jour à chaque image.

| Jeu | Où trouver S (US / FR) | Carte | Case x / z |
|---|---|---|---|
| Diamant, Perle | `[0x02106FC0]` / `[0x02107140]` | S+0x144C | S+0x1454 / S+0x1458 |
| Platine | `[0x02101D40]` / `[0x02101F20]` | S+0x1294 | S+0x129C / S+0x12A0 |
| HeartGold, SoulSilver | `[0x02111880]` / `[0x021118A0]` | S+0x1244 | S+0x124C / S+0x1250 |
| Noir, Blanc | comme Noir 2 : `[[GameSystem]+0x1C]` +0x114 (`GameSystem` 0x02146248 Noir US, 0x02146268 Blanc US) | | x / z en virgule fixe, case = valeur >> 16 |
| Noir 2, Blanc 2 | `[[g_GameSystem]+0x1C]` (GameData) +0x114, le PlayerState du joueur : +0x0 zone, +0x4 / +0xC position, +0x18 angle (`g_GameSystem` 0x021410F4 Noir 2 US, 0x02141134 Blanc 2 US ; ses tas passent les 4 premiers Mo) | | idem |

Autres remarques :
- **Recoupement pour Platine US.** La même chaîne `FieldSystem` → +0x3C → `PlayerAvatar` → +0x30
  → `MapObject` part aussi d'une adresse fixe, 0x021C07DC. Ce sont les décalages utilisés ici.
- **Cartes voisines en Gen 4.** Les coordonnées sont communes à tout l'extérieur (la « matrice »
  de cartes). Deux joueurs sur deux routes voisines pourraient donc se voir à la frontière, alors
  que la version actuelle ne montre que les joueurs sur la même carte. Pour faire mieux, il faut
  lire dans la ROM quelle matrice utilise chaque carte.
- **Pointeurs recréés.** Le jeu recrée `PlayerAvatar` et `MapObject` à chaque changement de carte,
  il faut donc relire les pointeurs à chaque image (c'est ce que fait `mp_game.h`).

### Les combats entre joueurs : le Wi-Fi du jeu

`frontend/mp_wifi.cpp` branche le Wi-Fi de la DS (`Net_*`) sur le réseau en mode utilisateur de
melonDS (libslirp) : pas de droits administrateur, pas de pilote à installer. Il est actif dès
qu'un `pokerace.cfg` existe ; `wifi=off` le coupe.

**La console de chacun.** Elle garde son propre firmware dans `saves/firmware.bin` :
- une adresse MAC tirée au hasard au premier lancement (melonDS donne d'habitude la même à tout le
  monde, et le service les confondrait) ;
- les réglages Nintendo WFC que le jeu y écrit, dont dépend le code ami ;
- un DNS fixé à celui de **Kaeru WFC (178.62.43.212)**, qui renvoie vers **Wiimmfi**, le serveur
  qui gère les Pokémon de 4e génération. On peut le changer avec `wfc_dns=`.

**La ROM reste intacte.** Aucun correctif n'est nécessaire : les services contournent eux-mêmes
la vérification SSL de la DS.

**Ne pas effacer `firmware.bin`.** Sans lui, la console devient une autre console et le code ami
change.

Pour se battre :
1. Chacun va au Club Wi-Fi, au comptoir de la réceptionniste du **sous-sol** d'un Centre Pokémon
   (ouvert dès l'arrivée à Charbourg ; la première visite donne le Pal Pad). Pal Pad encore vide :
   elle propose d'obtenir au moins son **code ami**, ensuite affiché dans le Pal Pad. (L'étage, lui,
   a le Colisée en sans-fil local et le Club Union.) Le guide des joueurs : `GUIDE-DUELS.txt` du
   paquet des amis (`pokerace/friends.py`).
2. Chacun enregistre dans son Pal Pad le code des autres. L'enregistrement doit être réciproque.
   (En Noir 2 / Blanc 2, le relais le fait lui-même depuis le 21 novembre 2026, après la 1re
   connexion de chaque jeu : voir « Duels » ; les guides des joueurs le disent, `BY_GAME` de
   `pokerace/friends.py`.)
3. Les deux joueurs se retrouvent au Club Wi-Fi. Un seul lance l'appel (combat, simple ou double,
   règle de niveau) et attend sur « Seeking participants... » ; l'autre touche son nom sur l'écran
   du bas pour le rejoindre, et le premier accepte. Si les deux lancent un appel, personne n'est
   invité.

Vérifié le 31 octobre 2026 : un combat entre deux PC au Club Wi-Fi (Level 50, simple), par cette
connexion directe entre les deux consoles. Le « ? » du Pal Pad devant un ami disparaît une fois
que les deux jeux se sont trouvés. Si la négociation échoue (blocage sur « Communicating... »,
erreur 86420, signalés par des joueurs melonDS), la solution habituelle : activer l'UPnP de la
box, ouvrir les ports UDP vers le PC, ou passer l'un des deux sur le partage de connexion d'un
téléphone.

Le Club Wi-Fi de Platine n'accepte que des **combats à deux joueurs**, en simple ou en double.

**Noir, Blanc, Noir 2, Blanc 2.** Le test de connexion des réglages WFC passe aussi par Kaeru
(essayé sur Blanc le 5 novembre 2026). Leur Club Wi-Fi est au 1er étage des Centres Pokémon, chez la
réceptionniste du milieu, qui n'ouvre qu'une fois le C-Gear reçu (Noir / Blanc : d'Oryse à Ogoesse,
après le 1er badge ; Noir 2 / Blanc 2 : de Bianca à la sortie de l'arène de Pavonnay). Le Pal Pad est
dans les objets rares du Sac. Dans le Club, chacun arrive sur l'estrade de sa propre salle : X coupe
ou remet le Voice Chat, descendre de l'estrade propose de se déconnecter.
- **Lancer l'appel :** A devant le moniteur du fond ouvre « What would you like to seek? » (Voice
  Chat, Xtransceiver, Battle, Trade). Battle ouvre le format (Battle Format, Battle Rule : « Flat
  Battle » met tout au niveau 50, Confirm). Confirm lance l'appel (« Seeking participants... ») et
  les amis voient « Single » sur son nom en bas.
- **Rejoindre :** monter au moniteur de sa propre salle. L'ami qui appelle y apparaît (jusqu'à une
  minute), deux cases à gauche du moniteur : faire un pas vers lui, le regarder, A. « <nom> is
  seeking someone to battle. » : Connect, puis le tableau des règles et « Will you have a Single
  Battle with ...? » : YES. Chez celui qui appelle : « Awaiting your friend's decision ».
- **L'équipe :** chacun choisit ses Pokémon sur l'écran du bas (A sur un Pokémon, ENTER, puis
  CONFIRM ; B referme le menu d'un Pokémon), puis « Communicating. Please wait. » jusqu'au combat.
- A devant un ami qui n'appelle pas ouvre « What would you like to do with <nom>? » (Voice Chat,
  Xtransceiver, Battle, Trade). Toucher son nom en bas n'ouvre que sa fiche.

Essayé le 6 novembre 2026 avec deux consoles sur un même PC, le programme de test (voir plus bas)
et les sauvegardes terminées de `test/rocs` : un combat joué jusqu'au bout entre Noir et Blanc
(« You are challenged by RoC! », musiques de combat des deux côtés), puis entre Noir 2 et Blanc 2
(Majaspic contre Roitiflam jusqu'au K.O., puis la proposition d'enregistrer la vidéo du combat). Les
deux consoles s'échangent leurs paquets directement (environ 550 dans chaque sens pendant ce
combat). Le premier essai de Noir / Blanc concluait à tort qu'elles ne se retrouvent jamais :
personne n'était allé au moniteur. Sur Noir 2 / Blanc 2, la toute première session de deux codes
ami neufs (chacun envoie `addbuddy`) ne montre pas les avatars ; la session suivante, si. Les
attentes du réseau (« Communicating... ») varient d'un essai à l'autre : un A de trop tombe sur
l'écran d'équipe et ouvre le menu d'un Pokémon (B le referme). Entre deux PC, essayé le 8 novembre
2026 : Noir 2 contre Noir 2, deux PC très éloignés (le jeu des amis par Tailscale,
le Club par Wiimmfi, deux sauvegardes terminées différentes) ; le combat se lance et se joue
(Déflaisan contre Nostenfer). Noir / Blanc n'a pas été essayé entre deux PC.
Depuis, les pages et la roue proposent les duels dans ces jeux (`pokerace/games.py`), et ils
annoncent le Wi-Fi au relais (`Multiplayer::Capabilities`).

**HeartGold et SoulSilver.** Leur Club Wi-Fi est au 1er étage des Centres Pokémon, chez la
réceptionniste du milieu. La guide du Club (au comptoir de droite) donne le Pal Pad, rangé dans
les objets rares du Sac. Un Pichu Troizépi dans l'équipe empêche d'entrer : le déposer au PC
avant.

Avec un Pal Pad encore vide, la réceptionniste propose d'obtenir son code ami : le jeu sauvegarde,
puis Nintendo WFC demande d'associer la console et la cartouche (oui). Le code s'affiche ensuite
dans le Pal Pad, sous « <nom>'S FRIEND CODE ».

Dans le Club, chacun arrive dans sa propre salle :
- **Lancer l'appel :** A devant la borne du fond ouvre « What would you like to seek? » (Single
  Battle, Double Battle, Trade, Battle Frontier, Plaza Games), puis la règle (Free, Lv. 50,
  Lv. 100). Le joueur attend alors sur « Seeking participants... ».
- **Rejoindre :** l'ami en ligne apparaît dans la salle de l'autre, deux cases à gauche de la
  borne. A devant lui affiche « <nom> is seeking someone to battle », puis APPLY.
- **Accepter :** chez celui qui appelle, « <nom> wants to join you! » s'affiche et il n'y a rien à
  faire. Appuyer sur A pendant l'attente propose au contraire d'arrêter l'appel.
- Toucher le nom de l'ami sur l'écran du bas n'ouvre que sa fiche.

Essayé le 6 novembre 2026 avec deux consoles sur un même PC. Ce sont les sauvegardes terminées
de HeartGold et SoulSilver de `test/rocs`, avec des ID de dresseur et des codes ami différents.
- **Ce qui marche :** la connexion, les codes ami enregistrés dans les deux sens, chacun voit
  l'autre en ligne et son appel, et la demande arrive (« <nom> wants to join you! »).
- **Ce qui échoue :** au bout de 30 secondes, celui qui rejoint affiche « No response » (erreur
  80430).

Avec le programme de test (`tools/pc/wifi_test_bridge.patch`), le combat se lance et se joue
jusqu'au K.O. Ce programme met SoulSilver en 10.64.0.17 et passe à l'autre programme ce qu'une
console envoie à l'autre ; les deux consoles s'échangent alors leurs paquets directement.

Le jeu n'y est donc pour rien : sur un même PC, c'est l'adresse privée commune (10.64.0.16) qui
bloque. Entre deux PC, le joueur et un ami ont fait un duel au Club avec PokéRace fin octobre
2026, deux HeartGold avec des ID de dresseur différents.

Sur un même PC, il arrive (environ un essai sur trois) que l'un des deux ne voie pas l'autre dans
sa liste : c'est celui qui est arrivé seul au Wi-Fi, avant que l'amitié soit confirmée (voir
« Jouer en ligne »).

Pour refaire ces essais :
1. Appliquer le correctif : `git apply tools/pc/wifi_test_bridge.patch`, puis recompiler le
   programme. Ne pas le garder dans le jeu des joueurs.
2. Lancer les deux jeux, chacun avec ses variables :
   - le premier avec `SSR_WIFI_BRIDGE=47101:47102` ;
   - le second avec `SSR_WIFI_BRIDGE=47102:47101` et `SSR_WIFI_HOST=17`.
3. Pour simuler la distance, ajouter `SSR_WIFI_LAG=<ms>` (le délai dans chaque sens), ou
   `SSR_WIFI_LAG_PEER` / `SSR_WIFI_LAG_SERVER` pour ne retarder que ce qui va vers l'autre console
   ou vers le reste (les serveurs). `SSR_WIFI_TRACE=<n>` écrit les n premières trames dans
   `game.log`, avec l'heure (les deux jeux ont la même horloge). Tant que l'amitié n'est pas
   confirmée dans les sauvegardes, les deux doivent arriver au Wi-Fi ensemble (voir « Jouer en
   ligne »). `SSR_PEEK="ami=0x0221A680>0x100>0"` montre l'état de l'ami n° 1 (HeartGold et
   SoulSilver US) : `4096` non confirmé, `14336` confirmé.

Avec le même correctif, Noir contre Blanc et Noir 2 contre Blanc 2 se battent aussi (voir plus
haut).

L'autre piste, le **sans-fil local relayé**, reste pour le 2v2 : C'est le seul chemin vers le vrai combat Multi à 4 (le 2v2 officiel),
   au Colisée.
   - Le protocole sans-fil de la DS exige des réponses en quelques millisecondes.
   - melonDS déconseille même son LAN à travers Internet : à l'autre bout du monde, ce n'est pas jouable.
   - Pour un 2v2 entre amis, la solution réaliste est un « 2v2 par équipe » : deux duels 1v1 en
     même temps, avec des points d'équipe comptés par le serveur.

## Ce qui ne change pas

- Le code du projet d'origine reste intact. Le multijoueur s'ajoute à côté, et rien ne s'active
  sans `pokerace.cfg`.
- Aucun contenu des jeux dans le dépôt : chacun utilise sa propre ROM.
- Licence GPL v3, comme le projet de base. Si tu distribues ta version, son code source doit être
  publié aussi.
