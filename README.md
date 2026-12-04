# PokéRace

**Une course Pokémon en ligne entre amis**, sur les jeux DS (Platine, HeartGold / SoulSilver,
Noir / Blanc, Noir 2 / Blanc 2) en grand écran sur PC : jusqu'à 4 joueurs par salle, une roue
d'événements, des épisodes chronométrés, des missions, des duels au Club Wi-Fi, et en option le
Nuzlocke et le Soul-Link. Une page web pour les joueurs, une autre pour l'organisateur.

Aucune ROM n'est fournie : chacun joue avec la sienne.

## Tu es joueur

L'organisateur de la course t'envoie un zip. Décompresse-le, mets **ta ROM** du jeu de la course
dans le dossier `roms/` (en anglais ; Platine, HeartGold et SoulSilver en version US), écris ton
nom à la ligne `name=` de `pokerace.cfg`, puis lance `Pokemon DS Launcher.exe` (Windows). Le reste
est dans `LISEZ-MOI-POKERACE.txt`, dans le zip.

## Tu organises la course

La suite de ce guide est pour l'**organisateur** : celui qui fait tourner le serveur de la course
(le « relais ») sur son PC et prépare le jeu de ses amis.

Le relais est en Python, sans rien à installer en plus. Il gère des salles de 4 joueurs, avec un
mot de passe, les pages Joueur et Organisation dans le navigateur, la roue, les épisodes, le
Nuzlocke et le Soul-Link.

### Ce qu'il te faut

- **Un PC allumé pendant la course** (Windows ou Linux), avec [Python 3.10 ou plus](https://www.python.org/downloads/).
- **Le jeu pour Windows** (étape 1), un zip à télécharger, pour toi et tes amis.
- **De quoi te joindre depuis Internet** (étape 3). Le plus simple est [Tailscale](https://tailscale.com/download) : gratuit, rien à ouvrir sur ta box.
- Pour chaque joueur : un PC Windows et **sa propre ROM** du jeu de la course. Aucune ROM n'est
  fournie, ni ici ni dans le zip des amis.

Jeux de la course : Platine (`CPU`), HeartGold / SoulSilver (`IPK`), Noir / Blanc (`IRB`), Noir 2 /
Blanc 2 (`IRE`). Les deux versions d'une paire jouent ensemble.

**Les ROM doivent être anglaises :** Noir, Blanc, Noir 2 et Blanc 2 en anglais ; Platine, HeartGold
et SoulSilver en version US. Une ROM française, japonaise ou européenne de Platine / HGSS
n'apparaît pas dans la liste des jeux.

### 1. Le jeu pour Windows

Télécharge `pokemon-ds-wide-pc-windows-x86_64.zip` dans les
[Releases du dépôt](https://github.com/Nhebachi57/pokerace/releases/latest) et décompresse-le
dans le dossier `build-pc-dist/windows/` du dépôt (crée-le) : le jeu doit se trouver dans
`build-pc-dist/windows/pokemon-ds-wide/`, où l'étape 4 le prend pour le zip de tes amis. Il ne
contient que le programme, aucune ROM.

#### Ou le compiler toi-même

Seulement si tu changes le code. Sous Windows, dans WSL2 (Ubuntu 24.04), depuis le dossier du dépôt :

```
sudo apt install git cmake ninja-build python3 curl g++-mingw-w64-x86-64-posix
tools/pc/build_all.sh windows ta-rom-soulsilver-us.nds
```

La ROM de SoulSilver US (code `IPGE`) sert seulement à fabriquer les tables du programme : rien du
jeu n'entre dans ce qui est produit. Le jeu prêt à lancer arrive dans
`build-pc-dist/windows/pokemon-ds-wide/`, et le zip dans `build-pc-dist/`.

> **Attention :** chaque compilation **vide** `build-pc-dist/windows/pokemon-ds-wide/`, ROM et
> sauvegardes comprises. Si tu y joues toi-même, garde tes ROM et tes sauvegardes ailleurs et
> recopie-les après.

### 2. Lancer le relais

Depuis le dossier du dépôt :

```
python pokerace/host.py --host tailscale
```

Au premier lancement, il crée `pokerace/hote.cfg` avec :

- le **mot de passe des joueurs** ;
- la **clé d'organisation**, qui ouvre la page Organisation depuis un autre appareil que ce PC.

Ce fichier reste sur ton PC : git l'ignore, ne l'envoie à personne. Pour choisir ton propre mot de
passe, change la ligne `POKERACE_PASSWORD=` avant de faire le zip des amis.

Options utiles :

- `--host tailscale` : écoute seulement ce PC et Tailscale (conseillé). Sans cette option, il
  écoute partout : à choisir pour une box avec port ouvert ou pour un serveur loué.
- `--roms <dossier>` : tes ROM, pour la carte de la région et les icônes des Pokémon sur les
  pages (et, en Platine, des cases événement placées là où les joueurs peuvent aller).
- `--minutes 30` : la durée d'un épisode (20 par défaut).
- `--port` (4747, les jeux) et `--web-port` (8080, les pages).

La fenêtre affiche l'adresse à donner à tes amis. Ctrl+C arrête le relais. Les salles sont gardées
dans `pokerace/rooms.json` et reprennent au lancement suivant.

### 3. Te rendre joignable

| Façon | Ce qu'il faut faire | Pour qui |
|---|---|---|
| **Tailscale** (conseillé) | Installe Tailscale et connecte-toi. Dans la [console](https://login.tailscale.com/admin/machines), menu « … » de ton PC, **Share…** : envoie le lien à tes amis, qui installent Tailscale et l'acceptent. | Rien à ouvrir, trafic chiffré, seul ce PC est partagé |
| Ta box | Redirige le port TCP 4747 (et 8080 pour les pages) vers ton PC, et lance sans `--host tailscale`. Les amis utilisent ton IP publique. | Gratuit, mais le trafic n'est pas chiffré |
| Un serveur loué (VPS) | Copie le dépôt et lance `python3 pokerace/host.py` dessus. | Toujours allumé, rien chez toi |

Sous Windows, accepte quand le pare-feu demande si Python peut recevoir des connexions, sur les
réseaux privés **et** publics : Windows range souvent Tailscale dans les réseaux publics.

Pour vérifier : sur ton téléphone, Wi-Fi coupé et Tailscale connecté, ouvre
`http://<ton adresse Tailscale>:8080/`. Si la page de la course s'affiche, tes amis pourront entrer.

### 4. Le zip de tes amis

```
python pokerace/host.py amis --game IRE
```

Mets à `--game` le jeu de la course (`CPU`, `IPK`, `IRB`, `IRE`, ou `ALL` pour les guides de tous
les jeux). Ça écrit dans `build-pc-dist/` :

- `pokerace-amis-windows.zip` contient le jeu sans ROM, un `pokerace.cfg` déjà rempli (ton adresse,
  la salle, le mot de passe ; chacun n'y change que `name=`) et des guides en français ;
- `pokerace-maj-windows.zip` contient la même chose sans `pokerace.cfg` : c'est la mise à jour, à
  décompresser par-dessus le dossier d'un ami.

Autres options :

- `--room NOM` pour une autre salle (`RACE1` par défaut) ;
- `--server adresse:4747` si tu n'utilises pas Tailscale (ton IP publique, ou le nom de ton serveur) ;
- `--invite <lien>` pour ajouter ton lien de partage Tailscale dans les guides.

**Envoie le zip en privé** : il contient le mot de passe, et le lien Tailscale si tu l'as ajouté.
Chaque ami le décompresse, met sa ROM dans `roms/`, écrit son nom dans `pokerace.cfg` et lance
`Pokemon DS Launcher.exe`.

### 5. Pendant la course

- **Toi :** `http://localhost:8080/admin` sur le PC du relais. D'un autre appareil, la page
  demande la clé d'organisation de `pokerace/hote.cfg`.
- **Tes amis :** `http://<ton adresse>:8080/`, leur page Joueur, avec le mot de passe de la course.
- En bas à gauche du jeu, « POKERACE RACE1 2 PLAYERS » dit que le jeu est bien connecté.

### 6. Mettre à jour

1. Récupère la dernière version du dépôt : `git pull`.
2. Télécharge le nouveau zip des Releases et décompresse-le au même endroit, par-dessus (ou
   recompile, étape 1).
3. Relance `python pokerace/host.py amis --game ...` et envoie `pokerace-maj-windows.zip` à tes
   amis. Le jeu d'un ami pas à jour affiche « JEU ANCIEN : DEMANDE LA MISE A JOUR ».
4. Redémarre le relais.

### Problèmes fréquents

| Ce que tu vois | Quoi faire |
|---|---|
| `cannot listen on port 4747` | Un relais tourne déjà : ferme-le (Ctrl+C dans sa fenêtre) ou prends un autre `--port`. |
| `this PC has no Tailscale address` | Tailscale n'est pas lancé ou pas connecté. |
| `WRONG PASSWORD` chez un ami | Son `pokerace.cfg` ne vient pas du dernier zip : refais le zip (étape 4) après tout changement de mot de passe. |
| Le jeu ne voit personne | Vérifie la page depuis le téléphone (étape 3), puis le pare-feu de Windows. |

Le détail technique (protocole, règles, effets, tests) est dans [`docs/multiplayer.md`](docs/multiplayer.md).
Les tests du relais : `python -m unittest discover pokerace`.

## D'où ça vient

PokéRace est construit sur [Pokémon DS Widescreen](https://github.com/mamesj/pokemon-ds-widescreen)
de mamesj et de ses contributeurs (le jeu en un seul écran large, 60 images par seconde), lui-même
construit sur [melonDS](https://melonds.kuribo64.net/). Le README de ce projet de départ, en
anglais (manettes, sauvegardes, plateformes), est dans
[`docs/README-widescreen.md`](docs/README-widescreen.md). Licence : GPL-3.0 ([`LICENSE`](LICENSE)).
Pokémon est une marque de Nintendo, Creatures et GAME FREAK ; ce projet n'y est pas lié.
