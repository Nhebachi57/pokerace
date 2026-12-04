#!/usr/bin/env python3
"""Getting friends into the race over Tailscale: this PC's Tailscale address, and the download to
send them (the game as built for Windows, a pokerace.cfg filled in, and a guide in French).

    $env:POKERACE_PASSWORD="..."; python pokerace/friends.py    (--game IPK, IRB, IRE: the race's game; ALL: every game)

The download holds the program, SDL2, the function tables, the licences and an empty roms folder
(but for Black 2 and White 2's walking Pokemon, roms/followers/followers.bin, when made), never a
ROM, a save or a log (each friend brings their own ROM), plus the room's password: send it
to them privately. It lands in build-pc-dist/, which is never committed.
"""
from __future__ import annotations

import argparse
import ipaddress
import os
import re
import shutil
import socket
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DIST = REPO / "build-pc-dist" / "windows" / "pokemon-ds-wide"
OUT = REPO / "build-pc-dist" / "pokerace-amis-windows.zip"
UPDATE = REPO / "build-pc-dist" / "pokerace-maj-windows.zip"
TOP = "pokemon-ds-wide"
TAILNET = ipaddress.ip_network("100.64.0.0/10")  # the addresses Tailscale gives its machines
TAILSCALE_EXE = r"C:\Program Files\Tailscale\tailscale.exe"  # where its installer puts it on Windows
GAME_PORT = 4747
PROGRAM = "Pokemon DS Launcher.exe"
# What the download may take from the game's folder (as tools/pc/build_all.sh's check_contents).
FILES = (PROGRAM, "SDL2.dll", "LICENSE.txt", "LICENSE-SDL2.txt", "README.txt")
# Black 2 and White 2's walking Pokemon, when made (tools/bw2/follower_pack.py): one file for every
# race ROM, in place of the patched ROM (never sent).
FOLLOWERS = "roms/followers/followers.bin"
FUNCS = re.compile(r"^(IREO|IRDO|IRBO|IRAO|CPUE|IPKE|IPGE)\.txt$")
ROOM_RE = re.compile(r"^[A-Z0-9]{3,12}$")  # as the relay wants them
# What the guides say of the race's game (--game: its pair, games.FAMILIES): its ROMs, the finish,
# where its Pokemon Centers' Wi-Fi Club is and from when, and how two players meet in it.
# (HeartGold and SoulSilver give the Pal Pad on the Club's floor: pokeheartgold's scr_seq_0164. The
# fifth generation's words are their ROMs' own, a/0/0/2 and a/0/0/3: the Club on the Centers' 2F,
# "Sorry, we're getting things ready" till the C-Gear, a room where friends meet, "Flat Battle".)
GEN4_CALL = ("Attendez qu'il apparaisse dans la liste de l'écran du bas\n"
             "      (jusqu'à une minute la première fois). Puis UN SEUL lance l'appel : combat, « Single » (en\n"
             "      simple), règle de niveau « Level 50 » ; il attend sur « Seeking participants... ». L'autre ne\n"
             "      lance rien : sur son écran du bas, il touche le nom de celui qui appelle et le rejoint. Celui\n"
             "      qui appelle accepte, et c'est parti. (Si les deux lancent un appel, personne n'est invité.)")
# (HeartGold and SoulSilver: tried on one PC on 6 November 2026, docs/multiplayer.md.)
HGSS_CALL = ("Chacun arrive dans sa propre salle. Puis UN SEUL lance\n"
             "      l'appel, à la borne du fond : « Single Battle », règle de niveau 50 ; il attend sur « Seeking\n"
             "      participants... ». L'autre ne lance rien : celui qui appelle apparaît dans sa salle, deux\n"
             "      cases à gauche de la borne (jusqu'à une minute) ; il va à côté de lui, appuie sur A\n"
             "      (« ... is seeking someone to battle »), puis « APPLY ». Toucher son nom sur l'écran du bas\n"
             "      n'ouvre que sa fiche. (Si les deux lancent un appel, personne n'est invité.)")
# (The fifth generation's: Black against White and Black 2 against White 2 on one PC, 6 November 2026.)
GEN5_CALL = ("Vous arrivez dans la salle du club, où\n"
             "      chacun voit l'autre (jusqu'à une minute la première fois). Puis UN SEUL choisit, au moniteur\n"
             "      du fond de la salle : « Battle », « Battle Rule » sur « Flat Battle », puis « Confirm » ; il\n"
             "      attend là. L'autre ne choisit rien : il monte au moniteur, où celui qui appelle se tient deux\n"
             "      cases à gauche ; il fait un pas vers lui, appuie sur A (« ... is seeking someone to battle »),\n"
             "      choisit « Connect » et accepte (« Will you have a Single Battle ...? » : YES). Puis chacun\n"
             "      choisit son équipe : A sur un Pokémon, « ENTER », puis « CONFIRM » (B referme le menu d'un\n"
             "      Pokémon). (Si les deux choisissent au moniteur, personne n'est invité.)")
GEN4_TRADE = ("Quand l'autre apparaît dans le club, l'un invite l'autre à un échange (« Trade »),\n"
              "      l'autre accepte, et chacun choisit le Pokémon qu'il donne.")
GEN5_TRADE = ("Dans la salle, l'un choisit l'échange (« Trade ») au moniteur, l'autre va près de\n"
              "      lui et appuie sur A, et chacun choisit le Pokémon qu'il donne.")
# The duels' guide where the games differ: friend codes typed in by the players, or (a game with
# "auto": Black 2, White 2) one first connection, the relay filling the Pal Pads (palpad.py), and
# the duel's trip to the Club and back (server.py's "club"). Formatted with the game's words.
BY_HAND = {
    "codes": "   b. Dans un Centre Pokémon, {stairs}. {pal_pad}, poche « Key Items ».\n"
             "   c. Parle à la réceptionniste du Club Wi-Fi, {at} (« Welcome to the Pokémon Wi-Fi Club »).\n"
             "      Ton Pal Pad est encore vide, alors elle te propose d'obtenir au moins ton code ami (« Friend\n"
             "      Code »). Réponds oui : le jeu se connecte et te donne ton code ami, 12 chiffres. Sauvegarde\n"
             "      quand il le demande.\n"
             "   d. Ouvre le Pal Pad (sac, « Key Items ») : ton code ami y est. Envoie-le dans le groupe.\n"
             "   e. Pour chaque autre joueur, enregistre dans ton Pal Pad un ami avec son nom et son code ami.\n"
             "      Lui doit faire pareil avec le tien : tant que ce n'est pas fait des deux côtés, vous ne vous\n"
             "      verrez pas au Club Wi-Fi.",
    "go": "VA AU CLUB WI-FI", "then": "",
    "come": "Tous les deux : {floor} d'un Centre Pokémon, réceptionniste du Club Wi-Fi, « GO TO WI-FI\n"
            "      CLUB », puis oui pour te connecter.",
    "leave": "Après le combat, quittez le Club Wi-Fi et dites à l'organisateur qui a gagné : il clique sur\n"
             "      le gagnant.",
    "walk": "",
    "empty": "enregistre au moins un\n     ami (étape 1e).",
    "unseen": "vérifiez que chacun a bien enregistré le code de l'autre, sans\n"
              "     erreur (chacun lit son propre code dans son Pal Pad), que chacun joue sa propre sauvegarde, et\n"
              "     que vous êtes connectés en même temps ; attendez une minute, ou ressortez et rentrez.",
}
BY_GAME = {
    "codes": "   b. Dans un Centre Pokémon, {stairs} et parle à la réceptionniste du Club Wi-Fi, celle du\n"
             "      milieu (« Pokémon Wi-Fi Club »). Connecte-toi une fois : si ton Pal Pad est vide, elle te\n"
             "      propose d'obtenir ton code ami (« Friend Code ») ; sinon, choisis « GO TO WI-FI CLUB ».\n"
             "      Réponds oui, sauvegarde quand le jeu le demande, puis tu peux ressortir.\n"
             "   c. C'est tout : ton jeu envoie ton code ami au serveur de la course, qui le donne aux autres\n"
             "      joueurs, et leurs codes s'écrivent tout seuls dans ton Pal Pad (sac, « Key Items »), à leur\n"
             "      nom. Rien à noter ni à taper. Ton code ne change pas avec une nouvelle ROM sur ton PC :\n"
             "      après un GAME OVER, rien à refaire.\n"
             "   d. Le mieux : allez tous au Club en même temps, une fois, avant le premier duel (pendant une\n"
             "      « Pause bug » de l'organisateur). La toute première fois, deux jeux peuvent ne pas se voir ;\n"
             "      la fois suivante, si.",
    "go": "AU CLUB WI-FI", "then": ", PUIS SORS DU CLUB",
    "come": "Où que vous soyez, vos deux jeux vous amènent tout seuls au Club Wi-Fi : réponds oui pour\n"
            "      te connecter. Répondre non, c'est perdre le duel : tu retrouves l'endroit où tu étais.",
    "leave": "Après le combat, descendez de l'estrade et acceptez de vous déconnecter : chacun retrouve\n"
             "      l'endroit où il était. Le jeu voit qui a gagné et le dit à la course : rien à faire. Un\n"
             "      match nul : dites à l'organisateur qui a gagné, il clique sur le gagnant.",
    "walk": " Pour un échange, le jeu ne vous y amène pas.",
    "empty": "le Pal Pad\n"
             "     est encore vide. Pour ta première connexion, choisis « Friend Code » (étape 1b). Les codes\n"
             "     des autres arrivent quand ils ont fait la leur, ton jeu connecté à la course.",
    "unseen": "vérifiez que chacun a fait sa première connexion (partie 1),\n"
              "     que le nom de l'autre est dans ton Pal Pad et que chacun joue sa propre sauvegarde ;\n"
              "     attendez une minute. La toute première fois, ressortez et rentrez par l'étage d'un Centre\n"
              "     Pokémon.",
}
GAMES = {
    "CPU": {"rom": "Pokémon Platine", "pick": "Pokémon Platine",
            "goal": "être le premier à entrer au Panthéon (battre le Maître de la Ligue)",
            "floor": "sous-sol", "at": "au sous-sol", "stairs": "prends l'escalier qui descend au sous-sol", "when": "dès Charbourg", "soon": "Dès que tu arrives à Charbourg",
            "open": "il faut d'abord être arrivé à Charbourg",
            "pal_pad": "La première fois, la réceptionniste (Teala) te donne le « Pal Pad » : il va dans ton\n"
                       "      sac",
            "rule": "Level 50", "free": "Free", "call": GEN4_CALL, "trade": GEN4_TRADE,
            "tried": "Un combat entre deux PC a été essayé et marche (Level 50, Single). Faites quand même un\n"
                     "     essai ensemble avant la course, dès que deux d'entre vous ont passé Charbourg."},
    "IPK": {"rom": "Pokémon Or HeartGold ou Argent SoulSilver", "pick": "le tien, HeartGold ou SoulSilver",
            "goal": "être le premier à battre Red au sommet du Mont Argenté, après les 16 badges de Johto\n"
                    "     et de Kanto",
            "floor": "étage", "at": "à l'étage", "stairs": "monte à l'étage", "when": "dès ton 1er badge", "soon": "Dès ton 1er badge",
            "open": "avance encore un peu dans l'histoire",
            "pal_pad": "La première fois, on te donne le « Pal Pad » : il va dans ton\n"
                       "      sac",
            "rule": "Level 50", "free": "Free", "call": HGSS_CALL, "trade": GEN4_TRADE,
            "tried": "Un duel entre deux PC a été fait (deux HeartGold, fin octobre 2026). Faites quand même un\n"
                     "     essai ensemble avant la course, dès que deux d'entre vous ont un badge."},
    "IRB": {"rom": "Pokémon Noir ou Blanc", "pick": "le tien, Noir ou Blanc",
            "goal": "être le premier à finir l'histoire : battre Ghetis, après la Ligue",
            "floor": "étage", "at": "à l'étage", "stairs": "monte à l'étage", "when": "dès le C-Gear",
            "soon": "Dès que tu as le C-Gear (à Ogoesse)",
            "open": "il faut d'abord le C-Gear (Oryse, à Ogoesse, après le 1er badge)",
            "pal_pad": "Le « Pal Pad » t'a été donné à\n"
                       "      Ogoesse par l'assistante d'Oryse, juste après le C-Gear : il est dans ton\n"
                       "      sac",
            "rule": "Flat Battle", "free": "No Restrictions", "call": GEN5_CALL, "trade": GEN5_TRADE,
            "tried": "Un combat a été joué jusqu'au bout sur un même PC (Noir contre Blanc), pas encore entre\n"
                     "     deux PC : faites un essai ensemble avant la course, dès que deux d'entre vous ont le C-Gear."},
    "IRE": {"rom": "Pokémon Noir 2 ou Blanc 2", "pick": "le tien, Noir 2 ou Blanc 2",
            "goal": "être le premier à entrer au Panthéon (battre le Maître de la Ligue)",
            "floor": "étage", "at": "à l'étage", "stairs": "monte à l'étage", "when": "dès le C-Gear",
            "soon": "Dès que tu as le C-Gear (à Pavonnay)",
            "open": "il faut d'abord le C-Gear (Bianca, à Pavonnay)",
            "pal_pad": "Ton « Pal Pad » est dans ton sac",
            "rule": "Flat Battle", "free": "No Restrictions", "call": GEN5_CALL, "trade": GEN5_TRADE,
            # (The game fills the Pal Pad and takes the duellists to the Club: mp_palpad.h, mp_give.h.)
            "auto": True,
            "tried": "Un combat a été joué entre deux PC très éloignés (Noir 2, novembre\n"
                     "     2026)."},
}


# --game ALL: one download for every game, with each pair's two guides, named after it.
ALL = "ALL"
GUIDE_TAGS = {"CPU": "PLATINE", "IPK": "HGSS", "IRB": "NOIR-BLANC", "IRE": "NOIR2-BLANC2"}


def tailscale_addresses() -> list[str]:
    """This PC's Tailscale addresses (none when it is not on a tailnet): from its network cards, or
    else from Tailscale's own command (Windows does not always list its card's address)."""
    try:
        found = {info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        found = set()
    if not any(ipaddress.ip_address(a) in TAILNET for a in found):
        for command in (shutil.which("tailscale"), TAILSCALE_EXE):
            if not command or not Path(command).is_file():
                continue
            try:
                found |= set(subprocess.run([command, "ip", "-4"], capture_output=True, text=True, timeout=5).stdout.split())
            except (OSError, subprocess.SubprocessError):
                continue
            break
    return sorted(a for a in found if _is_tailnet(a))


def _is_tailnet(address: str) -> bool:
    try:
        return ipaddress.ip_address(address) in TAILNET
    except ValueError:
        return False


def player_config(server: str, room: str, password: str) -> str:
    return (
        "# PokéRace : où est la course. Change seulement name= (ton nom dans la course :\n"
        "# 12 caractères au plus, lettres sans accents, chiffres, espaces, - ou _).\n"
        f"server={server}\n"
        f"room={room}\n"
        "name=JOUEUR\n"
        f"password={password}\n"
    )


def guide(server: str, room: str, game: str = "CPU", duels: str = "GUIDE-DUELS.txt", invite: str = "") -> str:
    host, g = server.rsplit(":", 1)[0], GAMES[game]
    link = f"ce lien d'invitation :\n     {invite}\n    " if invite else "le lien de partage que l'organisateur t'a envoyé"
    return f"""POKÉRACE : JOUER AVEC NOUS
==========================

Tu vas jouer à {g['rom']} sur ton PC, dans la même course que les autres : chacun voit les
autres joueurs dans son jeu, et l'organisateur pilote les épisodes, les cases surprises et la roue
de fin d'épisode.

Il te faut : un PC Windows, ta propre ROM de {g['rom']} VERSION US (USA, en anglais : c'est
la seule que le programme sait suivre), et l'application Tailscale (gratuite).


1. TAILSCALE (une seule fois)
   - Télécharge Tailscale sur https://tailscale.com/download et installe-le.
   - Ouvre-le et crée un compte (Google, Microsoft, GitHub... au choix).
   - Ouvre {link} et accepte : le PC de l'organisateur apparaît alors
     dans ta liste de machines Tailscale.
   - Tailscale doit être connecté (« Connected ») chaque fois que tu joues.

2. LE JEU
   - Dézippe ce dossier où tu veux (pas dans « Program Files »).
   - Mets ta ROM de {g['rom']} US (fichier .nds) dans le dossier « roms ».
   - Ouvre le fichier « pokerace » du dossier du jeu avec le Bloc-notes (clic droit, « Ouvrir
     avec », « Bloc-notes »). Son vrai nom est pokerace.cfg, mais Windows cache souvent la fin
     .cfg : il s'affiche « pokerace », près de « settings ». Remplace JOUEUR par ton nom après
     name= (12 caractères au plus, lettres sans accents, chiffres, espaces, - ou _). Chacun le
     sien. Ne touche pas aux autres lignes. Enregistre.
   - Pas de fichier « pokerace » du tout : tu as reçu la mise à jour au lieu du paquet complet.
     Demande pokerace.cfg à l'organisateur et mets-le dans le dossier du jeu.

3. JOUER
   - Le but : {g['goal']}. En 2v2,
     c'est une course d'équipe : la première équipe dont tous les joueurs y sont arrivés gagne.
     Ton jeu te prévient quand quelqu'un y arrive, et les pages montrent le classement.
   - Lance « Pokemon DS Launcher.exe » et choisis {g['pick']}.
   - « POKERACE  {room}  3 PLAYERS » apparaît quelques secondes en bas à gauche (et dans le menu
     Échap) : tu es dans la course, et vous êtes 3. Les autres apparaissent quand ils sont sur la
     même carte que toi : un dresseur avec un contour et une étiquette à son nom dans sa couleur.
   - En haut au milieu : le numéro d'épisode et le temps qui reste.
   - Quand l'organisateur met en pause, ou à la fin d'un épisode, ton jeu se fige (« PAUSE »,
     « EPISODE 2 TERMINE ») jusqu'à ce qu'il relance. C'est normal. À la fin d'un épisode, il
     montre aussi ce qui s'y est passé (Pokémon morts, captures ratées, duels gagnés...), puis le
     bilan de chacun, en jaune.
   - À la fin de chaque épisode, ta roue tourne au milieu de ton écran (celles des autres en même
     temps) : le gain sous la flèche défile, puis celui qu'elle te donne s'encadre de jaune.
   - Bonus et malus (cases surprises, roue) s'appliquent tout seuls dans ton jeu, avec un message
     vert ou rouge : argent, objets, équipe soignée ou empoisonnée, commandes inversées... Une
     ligne jaune en dessous dit d'où il vient : la roue d'un rival, un sabotage, une case, un
     coffre, l'organisateur...
   - Échap ouvre le menu du programme (commandes, affichage, quitter).
   - Le jeu tourne plus vite pour tout le monde (x2 ou x3, réglé par l'organisateur), même
     quand le chrono est arrêté. Un duel au Club Wi-Fi se joue à vitesse normale.
   - Les Rappels (Rappel, Rappel Max...) ne marchent pas pendant la course, sauf ceux gagnés à la
     roue ou à l'enchère. Ceux que tu trouves ou achètes restent dans ton sac (tu peux les vendre).
   - Garde ta page Joueur ouverte : la carte « Stratégie » sert pendant toute la course. Ton
     inventaire (Joker, Sabotage, Espion, Bouclier…), la patate chaude à passer vite, les coffres à
     ouvrir, les enchères, ta mission secrète, et, si l'organisateur les active, les paris sur le
     prochain badge et les primes sur un adversaire. Tu y vois aussi tes chances à la roue et le
     détail de chaque case.
   - Le Joker se joue sur ta page Joueur, pendant les 13 s où ta roue (n'importe laquelle) tourne
     vers un malus : ton jeu écrit alors « JOKER : JOUE-LE SUR TA PAGE JOUEUR » sous la roue, et un
     bouton apparaît en haut de la carte « Stratégie ». Il ne sert pas contre les autres malus
     (cases surprises, Sabotage, Vengeance...).
   - La roue suit ton avancée dans l'histoire : plus tu es devant les autres, plus elle te donne de
     malus ; plus tu es derrière, plus elle te donne de bonus. Ta page Joueur montre tes chances.
   - Nouveautés de la roue : Marche ivre, Lag, Écran à l'envers, Nuit éternelle, Pas de soins
     au Centre Pokémon (10 min : l'infirmière ne soigne plus), Rencontre rare, Double ou rien,
     Miroir, et Shiny, une des deux cases les plus rares avec la Master Ball (ton prochain Pokémon
     sauvage est chromatique ; en Soul-Link ton coéquipier aussi). Et l'Œuf : il éclot après 300 à
     1500 pas faits pendant les épisodes, au niveau de ton meilleur Pokémon (en Soul-Link, ton
     coéquipier en reçoit un aussi, et les deux Pokémon sont liés).
   - Invasion de Pokémon : pendant 1 min 30, des Pokémon au hasard traversent ton écran et te
     cachent la vue. Continue à jouer entre eux !
   - Au Soul-Link, quand le Pokémon lié à un des tiens tombe chez ton coéquipier, le tien est mis
     K.O. aussi, et ton jeu te dit lequel (« LIEN D AME : ... K.O. »). En combat, à la fin du combat.
   - Au Soul-Link, quand ton coéquipier croise un chromatique (un par zone), tu en as un attitré
     dans la même zone : ton prochain sauvage là-bas est chromatique (« SOUL-LINK : SHINY
     ATTITRE »), et les deux sont liés ; pas pour le Shiny de la roue, dont vos deux chromatiques
     sont liés entre eux. Ton jeu te dit à quel Pokémon du coéquipier le tien (chromatique ou
     œuf) est lié. Un légendaire croisé dans les herbes compte comme un
     sauvage : zone déjà faite, pas de capture, sauf s'il est chromatique.
   - Pendant la course, pas d'avance rapide ni de sauvegarde d'état (F5, F8 : « BLOQUE PENDANT LA
     COURSE »). Le jeu se sauvegarde tout seul toutes les 10 secondes : s'il plante, relance-le, il
     reprend là où tu en étais. Sauvegarde quand même dans le jeu à la fin de la soirée.
   - Si ta connexion coupe, ton jeu se fige sur « CONNEXION PERDUE » et repart tout seul quand
     elle revient.
   - L'heure du jeu (le jour, la nuit) est celle de l'organisateur, la même pour tout le monde.
   - Ta page : http://{host}:8080/joueur dans ton navigateur (Tailscale connecté). Choisis ton nom
     et entre le mot de passe de la course (celui après password= dans pokerace.cfg) : ta place,
     ton équipe, tes duels et ton journal.

4. SE BATTRE ET ÉCHANGER ENTRE NOUS (le Club Wi-Fi)
   - La roue a une case « Duel » : un combat contre l'adversaire de ton choix au Club Wi-Fi du jeu,
     à la pause de fin d'épisode, pour un bonus ou un malus. À partir du 1er badge, un par épisode
     au plus.
   - En 2 contre 2, tu peux aussi échanger des Pokémon avec ton coéquipier au Club Wi-Fi, quand vous
     voulez pendant un épisode.
   - Tout est expliqué pas à pas dans « {duels} », à côté de ce fichier. {g['soon']},
     fais-en la partie 1 (une seule fois) : le jour où tu tires un duel, tu seras prêt.

SI ÇA NE MARCHE PAS
   - « POKERACE: NO ANSWER FROM ... » ou « DISCONNECTED, TRYING AGAIN » : vérifie que Tailscale est
     connecté et que l'organisateur a lancé son serveur. Le jeu réessaie tout seul.
   - « WRONG PASSWORD » : ne change rien à password= ; redemande le paquet à l'organisateur.
   - « NAME TAKEN » ou « BAD NAME » : choisis un autre nom après name=, sans accents.
   - « THIS ROOM PLAYS ... » : ta ROM n'est pas {g['rom']} US.
   - Envoie à l'organisateur le fichier « game.log » du dossier du jeu : il dit ce qui s'est passé.
"""


def duel_guide(server: str, game: str = "CPU") -> str:
    host, g = server.rsplit(":", 1)[0], GAMES[game]
    t = {k: v.format(**g) for k, v in (BY_GAME if g.get("auto") else BY_HAND).items()}
    return f"""POKÉRACE : LES DUELS
====================

Un duel, c'est un combat entre deux joueurs de la course, au Club Wi-Fi du jeu, à la pause de fin
d'épisode : le gagnant prend au perdant un de ses bonus gardés, ou choisit son malus s'il n'en a
pas. Il vient de la roue (la case « Duel », un bonus) : celui qui la tire choisit son adversaire.
Un seul duel par épisode au plus.

Quand : à partir du 1er badge, pour les deux duellistes. Le Club Wi-Fi est {g['at']} des
Centres Pokémon. La roue ne donne donc un duel qu'à un joueur qui a un
badge, et seulement si un adversaire en a un aussi.

Le jeu est en anglais : les noms entre « » sont ceux que tu verras à l'écran.


1. À FAIRE UNE SEULE FOIS, {g['when'].upper()} (pour être prêt le jour du duel)
   a. Le Wi-Fi du jeu est déjà réglé par le programme (il passe par Wiimmfi) : ne touche pas à
      « Nintendo WFC Settings ». Ne supprime jamais le dossier saves ni le fichier
      saves\\firmware.bin : ton code ami en dépend. Sans lui, ta console change, et ton code aussi.
{t['codes']}


2. LE DUEL, ÉTAPE PAR ÉTAPE
   a. La roue tombe sur « Duel » : ton jeu affiche « BONUS : DUEL ! DIS QUI TU DEFIES ».
   b. Ouvre ta page joueur (http://{host}:8080/joueur, Tailscale connecté) et clique sur
      l'adversaire de ton choix. Seuls ceux qui ont au moins un badge sont proposés. Tu peux aussi
      dire ton choix à l'organisateur, qui lance le duel pour toi.
   c. Le duel attend la fin de l'épisode : la course ne s'arrête pas pour lui. Vos deux jeux
      l'affichent, par exemple « DUEL CONTRE OLGA A LA PAUSE », avec en dessous « LE GAGNANT PREND
      UN BONUS OU UN MALUS ». Continuez à jouer d'ici là.
   d. À la pause de fin d'épisode, le duel commence tout seul : « DUEL CONTRE OLGA : {t['go']} »,
      avec en dessous « SINGLE, REGLE LEVEL 50{t['then']} ». Seuls vos deux jeux tournent
      (« DUEL ... CHRONO ARRETE ») ; les autres attendent sous « DUEL EN COURS ».
   e. {t['come']} {g['call']}
   f. Avec « {g['rule']} », le jeu met tous les Pokémon des deux équipes au niveau 50 le temps du
      combat (ils retrouvent leur niveau après) : rien à déposer au PC, et une équipe attrapée en
      retard n'est pas écrasée par une équipe plus montée. Surtout pas « {g['free']} » : là, les
      niveaux restent tels quels.
   g. {t['leave']} Il prend au perdant un de ses bonus gardés (« DUEL GAGNE : BONUS PRIS A OLGA ») ;
      si le perdant n'en a aucun, le gagnant choisit son malus parmi 3 sur sa page Joueur (« DUEL
      GAGNE CONTRE OLGA »). Puis l'épisode suivant peut partir.

   Bon à savoir :
   - Les K.O. du duel ne comptent ni pour le Nuzlocke ni pour le Soul-Link : un combat entre joueurs
     rend les Pokémon tels qu'ils étaient.
   - Un seul duel à la fois. L'organisateur peut aussi annuler un duel : rien ne change de main.


3. LES ÉCHANGES ENTRE COÉQUIPIERS
   a. En 2 contre 2, les deux joueurs d'une équipe peuvent s'échanger des Pokémon quand ils veulent
      pendant un épisode, sans passer par la roue. Il faut avoir fait la partie 1 tous les deux.
   b. Tous les deux : {g['floor']} d'un Centre Pokémon, réceptionniste du Club Wi-Fi, « GO TO WI-FI
      CLUB ».{t['walk']} {g['trade']}
   c. Le journal de la course note chaque échange. Un échange avec un rival (en 1 contre 1, tout le
      monde est rival) est contraire aux règles : la page d'organisation le montre en mode admin,
      et l'organisateur décide.
   d. Au Soul-Link, un Pokémon s'échange seulement contre celui qui lui est lié chez ton coéquipier
      (votre page joueur montre vos paires). Sinon, celui que tu reçois est mis K.O. pour de bon
      (« SOUL-LINK : ECHANGE INTERDIT »), et aussi s'il vient d'un rival.

   Bon à savoir :
   - Au Nuzlocke, un Pokémon mort reste mort chez celui qui le reçoit. Au Soul-Link, il garde son
     lien : s'il tombe, le Pokémon qui lui est lié tombe aussi, chez qui qu'il soit.
   - Un Pokémon qui évolue par échange (Kadabra, Machopeur, Gravalanch, Spectrum...) évolue ici
     aussi.
   - Un Pokémon reçu peut désobéir si son niveau est trop haut pour tes badges.


SI ÇA BLOQUE
   - « Sorry, we're getting things ready » {g['at']} : {g['open']}.
   - « The Wi-Fi Club cannot be used if no friends are in your Pal Pad » : {t['empty']}
   - Vous ne vous voyez pas au club : {t['unseen']}
   - Bloqué sur « Communicating... », ou erreur 86420 : la connexion directe entre vos deux PC ne
     passe pas. Redémarrez la box, ou activez l'UPnP dans ses réglages, puis réessayez. Si rien n'y
     fait, l'organisateur annule le duel.
   - Un autre code d'erreur : note-le, et envoie le fichier « game.log » du dossier du jeu à
     l'organisateur.
   - {g['tried']}
"""


def _funcs(dist: Path) -> list[str]:
    if not (dist / PROGRAM).is_file():
        raise SystemExit(f"[pokerace] no game in {dist}: unzip the release's pokemon-ds-wide-pc-windows-x86_64.zip "
                         f"into build-pc-dist/windows/, or build it (tools/pc/build_all.sh windows)")
    return sorted(p.name for p in (dist / "data" / "funcs").glob("*.txt") if FUNCS.match(p.name))


def _zip(out: Path, fill) -> list[str]:
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".new")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        fill(z)
    tmp.replace(out)
    with zipfile.ZipFile(out) as z:
        return z.namelist()


def build(dist: Path, out: Path, server: str, room: str, password: str, game: str = "CPU",
          invite: str = "") -> list[str]:
    """The friends' download at `out`; returns the paths in it. `invite`: the organiser's Tailscale
    invite link, written in the guides (never in the code: it lets anyone into their network)."""
    fill_game = _game_files(dist, server, room, game, invite)

    def fill(z: zipfile.ZipFile) -> None:
        for folder in ("", "/roms", "/data", "/data/funcs"):
            info = zipfile.ZipInfo(f"{TOP}{folder}/")
            info.external_attr = (0o40755 << 16) | 0x10  # a folder, for Unix and Windows unzippers
            z.writestr(info, "")
        fill_game(z)
        z.writestr(f"{TOP}/pokerace.cfg", player_config(server, room, password))
    return _zip(out, fill)


def build_update(dist: Path, out: Path, server: str, room: str, game: str = "CPU", invite: str = "") -> list[str]:
    """The update for a friend whose game is older, whatever game they first raced on: the whole
    download but pokerace.cfg (their name and password stay), unzipped over their folder; their
    saves and ROMs stay as they are. Returns the paths in it."""
    return _zip(out, _game_files(dist, server, room, game, invite))


def _game_files(dist: Path, server: str, room: str, game: str, invite: str):
    """What the download and the update share: the program and its files, the function tables (a
    new program may watch new functions) and the race's guides."""
    funcs = _funcs(dist)
    names = [name for name in FILES + (FOLLOWERS,) if (dist / name).is_file()]

    def fill(z: zipfile.ZipFile) -> None:
        for name in names:
            z.write(dist / name, f"{TOP}/{name}")
        for name in funcs:
            z.write(dist / "data" / "funcs" / name, f"{TOP}/data/funcs/{name}")
        for each in (GUIDE_TAGS if game == ALL else (game,)):
            tag = f"-{GUIDE_TAGS[each]}" if game == ALL else ""
            z.writestr(f"{TOP}/LISEZ-MOI-POKERACE{tag}.txt", guide(server, room, each, f"GUIDE-DUELS{tag}.txt", invite))
            z.writestr(f"{TOP}/GUIDE-DUELS{tag}.txt", duel_guide(server, each))
    return fill


def main() -> None:
    ap = argparse.ArgumentParser(description="The download to send to friends who join the race over Tailscale")
    ap.add_argument("--server", help="where their games connect (default: this PC's Tailscale address, port 4747)")
    ap.add_argument("--room", default="RACE1", help="the race's room (default RACE1)")
    ap.add_argument("--game", default="CPU", choices=sorted(GAMES) + [ALL],
                    help="the race's game, for the guides: CPU Platinum (default), IPK HeartGold and SoulSilver, "
                         "IRB Black and White, IRE Black 2 and White 2, ALL every game (each pair's guides)")
    ap.add_argument("--dist", type=Path, default=DIST, help="the game's folder, as built for Windows")
    ap.add_argument("--out", type=Path, default=OUT, help="the download to write")
    ap.add_argument("--update", type=Path, default=UPDATE, help="the update to write (all but pokerace.cfg)")
    ap.add_argument("--invite", default=os.environ.get("POKERACE_TAILSCALE_INVITE", ""),
                    help="your Tailscale invite link, written in the guides (default $env:POKERACE_TAILSCALE_INVITE)")
    args = ap.parse_args()
    password = os.environ.get("POKERACE_PASSWORD", "")
    if not password:
        raise SystemExit('[pokerace] set the room\'s password first, as for the relay: $env:POKERACE_PASSWORD="..."')
    server = args.server
    if not server:
        found = tailscale_addresses()
        if not found:
            raise SystemExit("[pokerace] this PC has no Tailscale address: start Tailscale, or give --server")
        server = f"{found[0]}:{GAME_PORT}"
    room = args.room.strip().upper()
    if not ROOM_RE.match(room):
        raise SystemExit("[pokerace] a room is 3 to 12 letters or digits")
    names = build(args.dist, args.out, server, room, password, args.game, args.invite.strip())
    print(f"[pokerace] {args.out}: {len(names)} entries, server={server}, room={room}")
    print("[pokerace] it holds the password and the Tailscale invite: send it privately" if args.invite.strip() else
          "[pokerace] it holds the password: send it privately, with the Tailscale share link")
    build_update(args.dist, args.update, server, room, args.game, args.invite.strip())
    print(f"[pokerace] {args.update}: all but pokerace.cfg, for a friend whose game is older (unzipped over their folder)")


if __name__ == "__main__":
    sys.exit(main())
