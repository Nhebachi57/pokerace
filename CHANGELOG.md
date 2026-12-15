# Changelog

## Unreleased

- **Event tiles and the region map on Black 2+ with only its ROM:** a relay given only the race ROM now knows
  Unova's ground (event tiles where one can walk) and draws the Town Map, as it does with Black 2's ROM.
- **Icons of every Pokémon on the pages, Black 2+:** the team, the gifts and the eggs of the sixth to ninth
  generations now show their icon on the player's and organiser's pages, drawn from the race ROM like the others.

- **Walking Pokémon on Black 2+:** the other players' first Pokémon now walk behind them with the hack's own
  sprites, every species up to the ninth generation and their forms (shiny ones too), and your own is no longer
  drawn twice (the hack already shows it).

- **Host your own PokeRace:** `python pokerace/host.py` starts the relay with a password and an
  organiser's key made at the first run (kept in `pokerace/hote.cfg`, never committed), and
  `python pokerace/host.py amis --game IRE` makes your friends' download with the same password.
  The step-by-step guide, from building the game to sending the zip, is the `README.md` (in French).

- **PokeRace on Black 2+ (Pokémon Boundless Black 2, a French Black 2 hack):** the next race. 24
  randomized ROMs ("Noir 2+ random 1" to "24"), everyone plays Black 2+, all from the same starting save at the
  Aspertia lookout before the starter choice. Up to the League, trainers and wild Pokémon have Black 2's levels and
  trainers Black 2's party sizes. Important trainers (Gym Leaders, Elite Four, Champion, rival, Team
  Plasma's leaders, not the grunts) get 6 Pokémon from the 6th badge, and from level 36 one of
  them always Mega Evolves. No one else has a Mega Stone. Wild shinies about 1 in 1000 (the hack alone
  gives ~1 in 512). Fixed-damage moves are banned, TMs and tutors are drawn from Black 2's moves, and
  random items include no Master Ball or Rare Candy. The hack's cheat menus are closed. The rules are on the players' guide.
  On Black 2+, eggs and the streak's legend can be Pokémon of generations 6 to 9 (94 legends and mythicals), and each
  badge won gives a Mega Stone to choose of three on the player page, first for your living Pokémon that can Mega Evolve
  and whose stone you don't have yet. (Restart the relay and update the game.)

- **PokeRace eggs with a full party:** an egg ready to hatch while you carry six Pokémon now waits on
  the relay, which says so in the game ("OEUF ... : EQUIPE PLEINE"), and hatches as soon as a slot
  is free. Before, it waited in the game alone and was lost if the game was closed. (Restart the relay.)

- **PokeRace in Black 2 and White 2: your first Pokémon walks behind you, and each player's behind
  them**, as in HeartGold and SoulSilver. A player you can't see hides with their Pokémon. The walking
  sprites come from a HeartGold or SoulSilver ROM in the same folder as your game (species 1 to 493,
  shiny colours too) and, for Unova's Pokémon, from a Black 2 or White 2 made with the "Following
  Black & White 2" patch (v1.0.0), put in a `followers` folder inside `roms`: only its sprites are
  used, you still play your own ROM. Or just `roms/followers/followers.bin`, those sprites alone
  (3 MB, made from the patched ROM by `tools/bw2/follower_pack.py`): the friends' download carries
  it, and it works with every race ROM, Black 2's and White 2's. (Needs the new game.)
- **PokeRace TM machine:** a new wheel bonus, kept in the inventory (it can be stolen like the
  others). From the player page, pick any TM of your own game, strongest moves first with their
  French names, and it lands in your Bag's TM pocket. Each randomized ROM has its own TMs; HMs are
  never offered. In every game of the race. (Needs the new game and relay.)
- **PokeRace duels at level 50 in Black, White, Black 2 and White 2:** whatever rule the players
  pick at the Wi-Fi Club, the battle is at level 50 (the "Flat" rule). In Platinum, HeartGold and
  SoulSilver, pick the Club's "Lv. 50" battle. (Needs the new game.)
- **PokeRace journals:** everyone sees the race's global lines (events, arrivals, auctions, the
  end), plus their own and their Soul-Link teammate's.
- **PokeRace ROMs v3:** 15 Black 2 and 15 White 2, with fully random starters, and catch rates one step
  below the easiest; trainers keep their levels. The fixed-damage moves (Sonic Boom, Dragon Rage,
  Seismic Toss, Night Shade, Psywave) are gone from every learnset, TM, tutor and trainer, each
  replaced by a move of its type.

- **PokeRace auction: 3 minutes, with no last-second sniping:** an auction lasts 3 minutes of the
  race; one won by a wheel in the pause starts with the next episode. A bid in the last 15 seconds
  puts the clock back to 15 seconds, and every game shows each bid, who and how much. An auction
  under way when the relay is updated keeps the time it had left. (Needs the new relay.)
- **PokeRace journals:** a player's page keeps everything that happened to them for the whole race
  (captures, deaths, Soul-Link links, shinies, the wheel, events…), not just the last few lines, and
  in a Soul-Link their teammate's lines too, marked "Allié". A "roue et événements" choice shows only
  what the wheel and the events gave. Players no longer receive anyone else's lines; the organiser's
  page has the whole race's journal, player by player.
- **PokeRace duels settle themselves in Black 2 / White 2:** the game sees who wins the battle at
  the Wi-Fi Club and the race gives the winner their prize at once; the organiser's "X wins" buttons
  then disappear. Saying "No" to the Club's connection loses the duel, and the player is back where
  they were. The buttons stay for a draw or a result the game did not see. (Needs the new game.)
- **PokeRace duels in Black 2 / White 2:** at a duel's start the game takes both duellists to the
  Wi-Fi Club by itself, and back where they were once they leave it. Their Pal Pads fill themselves
  with the other players' friend codes (once each game has been on Wi-Fi once), and a player's
  friend code stays the same with a new ROM on the same PC. The players' guides say so: one first
  Wi-Fi connection in the game, no friend code to send or type. (Needs the new game.)
- **PokeRace: the episode's duel before its recap:** when an episode ends, its duel is fought first:
  the duellists' games are never stopped, and once a duellist is back from the Wi-Fi Club the pause
  comes, with its recap and the duel's result in it.
- **PokeRace eggs:** a new wheel slot (also on event and catch-up tiles, and as a mission's prize)
  gives an egg: common, uncommon, rare (a starter) or epic (a pseudo-legend's first stage), rarer
  with more badges. It hatches after 300 to 1500 steps walked during the episodes, at the level of
  the player's best Pokémon, and the player page and a corner of the game show the steps left. In a
  Soul-Link the teammate gets an egg of the same rarity and the two Pokémon are linked. A streak of
  missions' legend now comes in a legendary egg (2500 steps).
- **PokeRace episode timelapse:** when an episode ends, the organiser's map plays it again in 20
  seconds, each player moving with their way behind them in their colour; a button plays it again
  during the pause. Only the organiser's page gets it.
- **PokeRace recap in the pause:** while the games wait for the next episode, they show what mattered
  in the one just over (Pokémon dead, missed catches, Pokémon back, runs started again, the
  Soul-Link's falls, duels won), then each player's bilan in yellow. (Needs the new game.)
- **PokeRace says who sent each effect:** under a bonus, malus or event, the games add a yellow line
  saying where it comes from: a rival's wheel, sabotage, revenge or won duel, the hot potato, a
  mirror, the end-of-episode wheel, the organiser, an event or catch-up tile, a chest, an auction, a
  mission, the Soul-Link, or a random event for everyone. (Needs the new game.)
- **PokeRace duels: rarer, at the episode's end, for a bonus or a malus:** one duel an episode at most,
  half as often on the wheel. A rival chosen while the episode runs is fought in the pause at its end,
  without stopping the race, and the next episode waits for it. No more money at stake: the winner
  takes one of the loser's kept bonuses, or, if they have none, picks the loser's malus out of three
  on their page.
- **PokeRace calmer defaults:** an event comes in 30 % of the episodes (50 % before). In a Nuzlocke
  the wheel's revive comes ten times more often (still one Rappel Max a spin). Coéquipiers invisibles
  is gone: the Soul-Link's leash keeps teammates together. (The events, the Mad and Bipolar episodes,
  the bets and the revenge are on again as before.)
- **PokeRace Soul-Link: legendaries in the grass:** on a randomised ROM, a legendary met in the grass,
  water or with a rod counts like any wild Pokémon: as the zone's first encounter it is the catch
  there, linked to the teammate's; in a zone already done it cannot be caught unless shiny. It is no
  longer a fixed Pokémon tied to nothing. (Needs the new game.)
- **PokeRace Soul-Link: an assigned shiny:** when a player meets a shiny (one a zone), their teammate's
  next wild Pokémon in the same zone is shiny too, and the two shinies are linked. It waits for a
  teammate away and survives a restarted game. Not for the wheel's Shiny, which already gives both a
  shiny: those two are now linked together, wherever they are met. Both games say whose shiny or
  egg Pokémon theirs goes with. (Needs the new game.)
- **PokeRace bingo:** « Reste à moins de 20 cases » now counts in Castelia City, on its bridges and in
  Join Avenue, which no longer count as buildings entered either. A new save during an episode keeps
  your grid and its progress: only the cells about your old game change, for ones the new one can do.

- **PokeRace Soul-Link: no time limit on a catch:** a teammate's first encounter is judged only once its
  battle is really over, never during it (the battle's first fade no longer counts as its end), so your
  linked Pokemon no longer dies while they are still catching theirs. A caught Pokemon is usable at
  once, even before its pair is caught or while it may be in the PC.
- **PokeRace teams follow who is there:** a player whose game disconnects leaves their team on the
  organiser's page and gets it back by themselves on their return (unless their place was taken
  meanwhile); the race's log says both.
- **PokeRace player page: your own name only:** on a PC where your game is connected, the page offers
  and accepts only your name, so nobody opens a friend's page (their secret mission, their items). A
  phone, with no game, can still sign in as anyone of the room.
- **PokeRace relay quiet when a friend's link drops:** a connection lost without closing (Windows' error
  121 when Tailscale cuts out) no longer prints an "Unhandled exception" in the relay's window; the
  player still leaves the room as before.
- **PokeRace friends' guide finds pokerace.cfg:** Windows hides the `.cfg`, so the guide now says to open the
  file shown as « pokerace » (near « settings »), and what to do with no such file (the update was sent
  instead of the full download).
- **One PokeRace update for every friend who already installed:** `pokerace-maj-windows.zip` now holds the
  whole download but `pokerace.cfg` (SDL2 and the race's guides too), so a friend who first raced on another
  game gets the current guides; their name, password, saves and ROMs stay.
- **PokeRace organiser's page on a phone:** the page no longer runs wider than the screen: long
  choices stay inside their box and the players' table scrolls sideways inside its card.
- **PokeRace log:** an episode's random event is now marked « Appliqué » once per player in the
  race's log, not twice.
- **PokeRace organiser's wheel:** the wheel on the organiser's page now leaves out the slots the
  race's rules turn off (Second chance outside a Nuzlocke, the sight slots when everyone sees
  everyone), as the spins already did, so it shows what « Tourner la roue » can land on.
- **GAME OVER in a PokeRace Nuzlocke:** when every Pokémon of a team (or of a player alone in 1v1)
  is dead, their games freeze under a big GAME OVER banner asking them to start again on another
  ROM. Starting a new save lifts it on its own and starts their Nuzlocke again from scratch (a rule
  the organiser can turn off). On the organiser's page, each team has two buttons: lift the GAME
  OVER (the dead stay dead) and reset the team for a new game. The pause banner's small line now
  fits inside its band too. (Needs the new game and a restarted relay.)
- **More objectives in the PokeRace bingo, from the game itself:** beat trainers, beat one without
  losing any HP or without using an item, beat wild Pokémon without your first one losing HP, throw
  Poké Balls (only where you may catch one, with the money to buy them), use no potion all episode,
  see new species in your Pokédex (a count, fair with randomised ROMs), and fish when you have
  fished lately. Only offered when every player of the grid has the new game. (Needs the new game
  and a restarted relay.)
- **PokeRace's secret missions are now a bingo:** each episode, a 4 × 4 grid of objectives on your
  player page, from up to nine themes, two cells of each at most (three for wild Pokémon): wild
  battles (in a given zone, with your weakest, strongest or a poisoned Pokémon first…), steps (on
  foot, by bike, surfing), levels, money spent and won, buildings and Pokémon Centers, a town far
  behind you (before Fly), meeting your teammate, six Pokémon in your team, no K.O. all episode,
  the story's progress and your next badge when it is due in about an episode at your pace. The
  counts are for a 20-minute episode, made to the room's, then follow your own average per
  episode. Make a row, a column or a diagonal before the episode ends. A restarted relay draws your grid from your Nuzlocke encounters or where
  you stand, within seconds. Every objective can be done: only places you have already been to, nothing on the
  adventure's path. In 2v2 both teammates have the same grid, each fills it in their own game and
  each makes a line, any one, not necessarily the same; each cell shows how far each of you is. It
  fits a phone and reads well with a screen reader. (Needs a restarted relay.)
- **Each PokeRace player's ping to the relay, small at the bottom right:** on the overworld, the
  game lists every player of the room with the time there and back to the relay (FLIP 41 MS), yours
  in yellow, 200 ms or more in red. Hidden in battles and menus, where that corner is the game's
  buttons. (Needs the new game and a restarted relay.)
- **The PokeRace player page on a phone, in four tabs:** Course, Stratégie, Carte (with the
  journal) and Équipe, chosen at the bottom of the screen, as the PC's columns; each nearly fits
  the screen. A red dot on a tab says something new came there (a duel, a strategy's play, a line
  of the journal), and the page opens on the tab you left. The team shows two Pokémon a row. On
  a PC's screen the page is as before, all on one screen.
- **A missed first encounter in a PokeRace Soul-Link leaves no pair:** if you run, knock it out
  or it flees, your teammate's Pokémon caught in that zone dies, and if they have not been there
  yet, their first encounter there cannot be caught. With a full team your catch may have gone to
  the PC: their Pokémon stays knocked out until you take it out. A catch sent to the PC whose
  linked Pokémon dies meanwhile now dies as it comes out (it used to come out alive). A
  Deuxième chance where you had missed your first encounter brings back your teammate's Pokémon
  that died of it: knocked out until your new catch, dead again if you miss that one. If your
  teammate's first encounter there was refused because of your miss, the zone reopens for them
  too, and your two new catches are linked.
  (Restart the relay.)
- **A Nuzlocke's wheel revive is one Rappel Max:** at every tier, never more than one, even
  doubled, in a chest or at an auction. In Soul-Link the linked teammate gets one Rappel Max too,
  for their Pokémon linked to the one brought back: the two choose the pair together on the player
  page's « Liens Soul-Link », which lists all their pairs, alive or dead. (Restart the relay.)
- **New wheel bonus in a PokeRace Nuzlocke, "Deuxième chance":** kept on your player page, it
  undoes your catch in the zone you are in so that you can catch there again. The Pokémon you had
  caught there dies for good (nothing dies if you had missed it); you choose your normal catch or
  your shiny. In a Soul-Link your teammate's linked Pokémon stays alive and links to your new
  catch; if you miss that catch, it dies. Keep a free slot in your team: a catch sent to the PC
  leaves it knocked out until you take it out. It does not work on a wild battle under way: that
  Pokémon still cannot be caught, your new catch is your next encounter there (the page says so).
  (Restart the relay.)
- **A PokeRace Nuzlocke counts a given Pokémon as its zone's encounter:** one a character gives
  you (or trades you) is your catch of the zone you are in, a town's buildings counting with their
  town. In a zone already done it is knocked out for good ("NUZLOCKE : DON INTERDIT"), unless it is
  shiny and the zone has had no shiny yet. Eggs stay free. (Restart the relay; the shiny needs
  this version of the game.)
- **A PokeRace Nuzlocke counts only the race's catches:** the Pokémon already in your team when a
  new race is made (or when your game first joins it) are knocked out for good, without counting
  as deaths ("NUZLOCKE : D AVANT LA COURSE"). Your starter stays, and so does a new game's only
  Pokémon. Start the race with a new game. (Restart the relay.)
- **A PokeRace name with accents works:** `name=Théo` in pokerace.cfg used to turn PokeRace off
  without a word on screen; the game now joins as THEO (accents dropped, other signs left out,
  12 characters at most). On joining, the game's status line shows the name the race knows, so a
  pokerace.cfg still at JOUEUR is seen at once. (Needs the new game.)
- **A PokeRace's speed holds when the clock stops:** at ×2 or ×3, the games no longer drop to
  normal speed when the organiser stops the clock (« Pause bug »). A duel at the Wi-Fi Club still
  runs at normal speed, for its link's sake. The anti-cheat counts that pause's play at the race's
  speed too: a player who plays through it is no longer shown as playing outside the race.
  (Needs the new game; restart the relay.)
- **What is under way no longer hides the game with the screens side by side:** when the two
  screens fill the window's width (or leave no room beside them), the list goes in the free space
  under them, on wider lines, instead of over the battle's text. (Needs the new game.)
- **Soul-Link links each route's catches again:** two teammates who each catch their first
  encounter of a route have those two linked, even when a save already played held older Pokémon
  met on that route (they no longer take the catch's place). (Needs a restarted relay.)
- **One friends' download for every game:** `pokerace/friends.py --game ALL` writes the guides of
  each pair of games (Platinum, HeartGold and SoulSilver, Black and White, Black 2 and White 2) into
  the same download, so one zip serves whichever game the race is on.
- **The other PokeRace players walk behind the scenery:** trees, tall grass, buildings and
  furniture now hide them, as they hide you (when the world is drawn by the graphics card, the
  default on a PC). On a bike or surfing they show their bike and Surf sprites. In HeartGold and
  SoulSilver, their first Pokémon follows them, as yours does. (Needs the new game and a
  restarted relay.)
- **PokeRace duels in Black, White, Black 2 and White 2:** the wheel's Duel and the Brothers' duel
  now come up in these games too. A Wi-Fi Club battle was played to the end on one PC (Black
  against White, Black 2 against White 2), and one between two distant PCs (Black 2
  against Black 2). To join the friend
  who calls, go up to your room's monitor: the friend appears two tiles to its left; step next to
  them, press A, then Connect and YES. The players' guide (GUIDE-DUELS.txt) says it step by step.
  (Needs the new game and a restarted relay.)
- **What is under way for a PokeRace player stays on screen:** at the bottom of the left margin,
  beside the game's picture so that it hides nothing, the game always lists what the countdowns at
  the top left do not show: the episode's event (Cursed wheel, Hardcore, Epidemic...), the shield
  or the Mirror ready, the hot potato, the mission, a bounty on you, your bet, the bonuses kept for
  later, a duel, a choice waiting on the player page. Green for a bonus, red for a malus, blue to
  know. A game that comes back after a lost connection, or started again, gets it all again, and
  its timed effects (the wheel's maluses, a turbo) for the time they had left. (Restart the relay.)
- **No more crackling sound effects when the game runs faster:** at a race's ×2 or ×3, or while
  fast forwarding, with the music at normal speed (FAST FORWARD MUSIC), steady sounds such as rain
  were cut by short silences many times a second, which made them crackle. They now carry on
  without gaps (about 30 ms of silence in 25 s of fast forward, against 6 s before).
- **In a Soul-Link, a pair split between a team and a box is said after a minute:** when one of
  your Pokémon is in your team and its linked one, caught and alive, stays in your teammate's box
  for a minute of the episode, both of you are told in game, with the two Pokémon and what to do
  ("SOUL-LINK : TIPLOUF DE OLGA N EST PAS DANS SON EQUIPE / OLGA DOIT LE PRENDRE AU PC, OU RANGE
  TON OUISTICRAM"), and "Mon équipe" on the player page shows it in red until it is put right.
  (Restart the relay.)
- **The PokeRace organiser who plays runs the race from the player page:** the start ("Lancer
  l'épisode", "Reprendre", "Lancer l'épisode suivant"), "Pause" and "Pause bug" buttons are under
  the clock there too, for the organiser only (the PC with the relay, or a browser signed in with
  the organiser key); anyone else neither sees them nor may use them. (Restart the relay.)
- **A Nuzlocke death is said once, with its name:** "NUZLOCKE : POKEMON MORT" no longer comes
  back each time a dead Pokémon is healed (a Pokémon Center, an event) and knocked out again: that
  is silent now. The death itself is said in its game when it happens ("NUZLOCKE : RATENTIF MORT"),
  and in a Soul-Link with the pair lost with it ("SA PAIRE CHACRIPAN DE OLGA EST PERDUE").
  (Restart the relay.)
- **In a Soul-Link, your teammate's team is beside yours on the player page:** "Mon équipe" shows
  each of your Pokémon next to the teammate's one linked to it (a link, or a skull when the pair is
  dead), and names the ones in a box or not caught yet. (Restart the relay.)
- **A PokeRace player who reached the Hall of Fame stays at 100 % of the game:** Black, White,
  Black 2 and White 2 count only a Hall of Fame entered since the game started, so a game restarted
  after the arrival said 82 % again (its 8 badges). (Restart the relay.)
- **A controller's buttons can be changed, as the keyboard's keys:** CONTROLLER BUTTONS in the
  pause menu gives each DS button the controller button you want (choose the DS button, then press
  its new button; Esc gives up, RESET TO DEFAULTS brings back A for A, B for B...). The menu goes
  by your A and B too. Guide stays the menu's. The pause menu also fits a 720-line window now
  (smaller letters), and FAST FORWARD MUSIC no longer runs into its value.
- **A « Pause bug » button on the PokeRace organiser's page:** it stops the episode's clock but
  leaves every game running, at the race's speed, and resets nothing: time to add each other as friends
  at the Wi-Fi Club or fix a problem without losing race time. The games show « PAUSE : CHRONO
  ARRETE - JEU LIBRE » in blue under the clock; « Pause » then freezes them, « Reprendre » starts
  the clock again. (Restart the relay; the friends' game needs the new build for the blue line.)
- **The PokeRace player's page fits one computer screen:** at 1920 × 1080 (and down to 1280 × 700),
  nothing to scroll. The race, the duels and the strategy on the left, the map in the middle as big
  as it fits with the journal under it, the team, the music and the wheel on the right. A narrower
  window stacks the cards as before.
- **The PokeRace maps zoom and move:** on the player's and the organiser's pages, a click zooms in
  (on the organiser's, a click still puts a tile), the + and − buttons and the wheel zoom, and a drag
  moves the map.
- **The organiser sees the catch-up bonus tiles:** they are now yellow with a dark ring and a +,
  where their gold was lost on the Town Map's orange routes, and a legend under the organiser's map
  counts each kind of tile. The race's journal moved to the organiser's page too.
- **No more spectators' page:** the relay's address opens the player's page (the organiser's page
  for the organiser who does not play), and the event tiles are sent to the organiser's page only,
  not to a player who signs out. (Restart the relay.)

- **No place on the PokeRace player's page while the other players are hidden:** « Place : 2e sur 4 »
  shows only while the player's game shows them every other side (everyone visible, or the « Voit
  l'équipe adverse » bonus); otherwise the page says the place is hidden. Once arrived, it says their
  arrival place, which the game has announced.

- **Two copies of the same game in the PC game list** (a randomized ROM beside the original, say):
  the one put in the roms folder first keeps the game's save, the other gets a save of its own, named
  after its file, and shows that name under its picture. Before, both shared one save.
- **The music plays at normal speed while the game runs faster** (fast forward, a PokeRace's speed rules):
  only the sound effects and cries speed up. FAST FORWARD MUSIC in the pause menu and the game list's
  settings (NORMAL SPEED, or FAST as before). A song already playing when fast forward starts carries on
  from where it was, and it keeps its pace when fast forward stops, until the game changes the music.
- **The music from the PokeRace player's page:** its "Musique de ton jeu" card is a small player for
  the player's own game: which music plays now (Route, Centre Pokémon, Combat contre un dresseur...,
  with the song's name in the game), whether there is any here or the game has paused it, for how
  long it has played, a play / pause button that turns the game's music off and on, its volume, and
  normal speed or faster; sound effects and cries stay as they are. When Windows' volume mixer has the
  game muted, the card says so and how to turn it back on (the game only looks, it never changes it). The same settings in the pause
  menu: FAST FORWARD MUSIC and the new MUSIC VOLUME (100, 75, 50, 25, off).
- **No bets or bounties in a 2v2 PokeRace.** With two teams, the next badge is one team's or the other's;
  the player page no longer offers them, and the relay refuses them. (Restart the relay.)
- **The other PokeRace players in Black and White no longer turn at every step**, and the encounters
  event (×3) gives about three times the battles in Black 2 and White 2 too, where it gave 1.6 times.
- **PokeRace's messages in the game no longer replace each other.** When several come at once (a bipolar
  episode's announcement and its events, a malus during an event), up to five now stay on screen together,
  one under the other, below the countdowns.
- **A PokeRace player's journal keeps their whole history**: everything the wheel, the tiles, auctions, bets, bounties, duels, chests and missions gave or cost them, with the episode, on their own page only. It used to show the room's last 15 lines.
- **The PokeRace organiser chooses each game's rare Pokemon**, those of the rare encounter and the Migration event (organiser page, Wheel section; only the organiser can change them). By default, the built-in ones and every generation's base starters the game has (Bulbasaur to Oshawott). The list is kept after a restart; a game older than this version keeps the built-in one.
- **PokeRace's secret missions no longer ask to level up, to win a badge or to go somewhere.** They are now, drawn with equal odds: hunting a rival down, a fortune to make, and, outside a Nuzlocke or a Soul-Link, a catch on a far route, a species no one else has, or a big catch.
- **The player page explains every event under way**, and the organiser can take back an event or a malus under way from the organiser page (« Retirer »).
- **A game's view on the PokeRace pages, with no game launched, no longer greys out the events that change the rules** (wild Pokemon, trainers, experience, prices, catch rate, weather): every game does them now.
- **No spectators' page for a signed-in PokeRace player, the organiser included.** A browser signed in
  on the Joueur page is sent back to it from the spectators' page, and the menu no longer offers it, even
  on the organiser's PC when they play too (their Organisation page stays). Signing out gives it back.
- **The other PokeRace players on a bike or surfing are drawn so**, with their game's own sprites (the
  Pokemon they surf on drawn as a back in the water), in the four games.
- **A PokeRace player's secret mission is theirs alone.** The relay sent every player's mission to every
  browser that asked; it now sends a player's page their own mission only, the spectators' page none, and the
  organiser's page all of them. (Restart the relay.)
- **A PokeRace player whose game is older than the organiser's is told so.** Each game says its version when
  it joins; an older one shows "JEU ANCIEN : DEMANDE LA MISE A JOUR" with its status, and the relay's window
  names the player. `pokerace/friends.py` now also writes `pokerace-maj-windows.zip`, the program alone, to
  unzip over the friend's folder: their save and settings stay.
- **The Pokemon's icons beside their names in PokeRace's race pages**, drawn by the relay from the organiser's
  own ROMs (`--roms`); without them the pages show the names alone.
- **A revive from PokeRace's wheel used in a battle stays used in a Nuzlocke.** In HeartGold and SoulSilver
  (and Platinum, which shares the code), the relay was sent the party from before the revive and fainted the
  Pokemon again; the game now sends its party once the revive has left the Bag, read from the battle while
  it runs.
- **PokeRace no longer offers Wi-Fi duels to Black, White, Black 2 and White 2 players.** Their games said
  they could, which the wheel believed; duels there are not tried yet.
- **In a 2v2 PokeRace, a team wins when all its players are in the Hall of Fame.** The first one in no longer
  wins for the team: their game tells them to wait for their teammate, the teammate's game tells them it is
  their turn, and the race is won by the first team complete. The race pages rank the teams the same way.
  (Restart the relay: the games need nothing new.)
- **Each PokeRace player keeps their colour for the whole game.** Their outline and name in the games and their
  dot on the race pages no longer change when they reconnect, at a new episode or when the relay restarts, and no
  two players of a room share one. The organiser can choose it beside the player's icon; a new game frees the
  colours of those who are not there. (Restart the relay too: with an older one the games colour the players as
  before.)
- **The other PokeRace players walk smoothly.** They no longer move in jolts: each game stamps its positions
  with its own clock, and the others draw it a little late, on a straight line from one to the next, whatever
  the network's delays, the race's speed or fast forward. (Restart the relay too: an older one drops the stamps,
  and the games then keep the beat they are sent on.)
- **The upside-down screen turns the other players round too.** With the wheel's malus, the other players stood
  the right way up, and in the wrong place away from the screen's middle; they are now turned with the game,
  their names still readable, and so are the compass's arrows.
- **PokeRace's random events, retuned.** Double EXP becomes "Bonus d'EXP", 1.4 times the experience. The
  closed pharmacy refuses the Bag's potions, berries and revives in battles only, and the healing berries the
  player's Pokemon hold are not eaten (never in a duel between players). No encounters never comes in
  a Nuzlocke or a Soul-Link, as no catches did already. An event whose countdown is on screen is no longer
  announced a second time below it.
- **A Master Ball on PokeRace's wheel**, its rarest slot, from 6 badges (8 of 16 in HeartGold and SoulSilver).
- **PokeRace's catch rate events work in Platinum, HeartGold and SoulSilver.** They never changed a catch
  there: the species' catch rate is read from the cartridge a frame or two after the throw. The trainers'
  levels and the shops' prices, read the same way, now wait for their data too.
- **PokeRace's messages in the game take less room.** The effects running and what an event or the wheel just
  did are in one small column at the top left, under the episode's time, instead of a large banner over them.
- **PokeRace's pages have a new look.** Quiet cream (or graphite at night) pages with one Poké Ball red, the
  clocks and the wheel's results in a pixel font, the episode's time and each Pokemon's HP drawn as the games'
  HP bars, a Poké Ball at the wheel's centre and its slices in the Pokemon types' colours, and line icons in
  place of emoji.
- **PokeRace's Brothers' duel event.** While it lasts, when two rivals duel, their two teammates must duel too
  (two teams of two); with three sides or more, duels are drawn between all the players. The organiser page shows
  these duels with their rival chosen, to start one after the other.
- **PokeRace's Shiny in Black and White.** The wheel's Shiny and the shiny season event now work there too: the
  wild Pokemon is made shiny as the game creates it. The wheel's rare encounter and the events that change wild
  Pokemon (their level, their species) did nothing in Black and White before; they work now.
- **PokeRace's Soul-Link keeps teammates together.** Further apart than the organiser's leash (96 tiles, about
  three maps, by default), the more advanced one is frozen until the other comes, even if they do not see each
  other; both are told as they near it.
- **PokeRace's player page has a compass:** an arrow and the distance to each player the game shows, and to the
  Soul-Link teammate.
- **PokeRace's secret missions are detours.** To go to a town or a route within reach, to train the team's weakest
  Pokemon, to catch a Pokemon on a route nearby (not in a Nuzlocke): drawn so that they can be done in the
  episode, not on the way.
- **A legend to choose.** At the end of a streak of missions (4 by default, set in the mutator), and only then, a
  player chooses a legendary Pokemon of three, at their best Pokemon's level. In a
  Soul-Link it is usable once the teammate has theirs too. The game gives it to the party as its own gift scripts
  do, from the player's next free moment; with a full party it waits for a place. A game that cannot give one
  gets a big bonus instead.
- **PokeRace's missions: their bonuses set by the organiser, and streaks.** The organiser page sets the weights
  of the bonuses a mission done can give. Missions done several episodes in a row make a streak: the 2nd gives a
  prize a tier up, the 3rd two tiers up, the 4th and on two tiers up and doubled; a missed mission starts it again.
  The player page shows the streak and what the next mission gives.
- **PokeRace has no Soul-Link without the Nuzlocke.** The organiser page offers Classique, Nuzlocke and Nuzlocke
  Soul-Link; a room set to Soul-Link alone before plays Nuzlocke Soul-Link. The Hardcore random event never comes
  in either Nuzlocke, where a knock-out is a death already.
- **PokeRace's speed effects are gone, and the game can run at ×3.** The wheel's Turbo and the rivals' Turbo no
  longer come out (wheel, event tiles, chests...), and the Hyperactivity event is gone; the organiser page's game
  speed offers ×1, ×2 or ×3 for everyone. The effects' and events' times count seconds of play, at any speed.
- **PokeRace's random events: their chances shown, one started at will.** The organiser page shows each event's
  chance, and a "Déclencher" button starts one at once in the episode under way. Events that undo each other never
  come together any more (the Blessed wheel and the Minefield, Regeneration and Epidemic, no catching and the catch
  events).
- **PokeRace's event tiles have their own odds.** The organiser page's event tiles section shows each surprise's
  chance and lets the organiser weigh them apart from the wheel's. On the wheel, the tiles and the random events,
  what the room's games or rules cannot do is greyed out, with why, and its weight cannot be set.
- **PokeRace's Nuzlocke lets one shiny a zone be caught.** The shiny clause still allows a shiny where the zone's
  first encounter is past, but only one a zone: the next shiny there is refused, as a second encounter is.
- **PokeRace's random events.** At each episode's start, a 50 % chance (set on the organiser page) of an event
  for every player, for the whole episode: no Pokemon Center healing, healing or poison every 5 minutes, endless
  night, no running, Hardcore (a knock-out is a death for good), everyone or no one seen,
  a wheel of bonuses or of maluses only, a minefield of malus tiles... Each event has its own weight, and one that
  has come comes again only once all the others have. The Mad episode (10 %) draws a new event every 2 minutes
  in place of the last, and says what it is only from its second; the Bipolar episode (10 %) has 4 events at
  once; both together, 4 events changing every 2 minutes. The race pages show the episode's events. The games
  now do those that change their rules too: the wild Pokemon's levels, species (Monotype, Migration, any) and
  encounters, more shinies, the trainers' levels, double experience, the trainers' money, the shops' prices, the
  catch rate, the battles' weather, no catching (never in a Nuzlocke, where each zone's catch is the rule), no
  healing items. Each is drawn only if every game of the room does it.
- **PokeRace can scatter event tiles for everyone at each episode's start.** The organiser page's new "Cases à
  chaque épisode" sets how many tiles each player gets within their reach when an episode starts (after the
  catch-up's bonus tiles), bonuses and maluses alike; 0, the default, leaves it to the organiser as before.
- **Black and White join PokeRace.** Their players now race like Black 2 and White 2's: the race pages show where
  they are, their badges, money, play time, party and wild battles (the Nuzlocke and the Soul-Link), the other
  players walk on their overworld as the game's own hero and heroine, the wheel's effects work on their save, and
  finishing the story is the finish line. The Teleport malus warps them as the game's Teleport does. Not yet: the
  duels, and the wheel's shiny.
- **PokeRace shows Black and White's own Town Map.** With their ROM given to the server (`--roms`), the race pages
  draw their Unova as the game's map does, with the players and the event tiles on its routes and towns; the
  names of their places come from a table made once from the ROM (`tools/bw1/maps_table.py`).
- **More of PokeRace on Black 2 and White 2.** The other players walk as the game's hero and heroine instead of
  coloured figures; the Teleport malus warps the player as the game's Teleport does, where Fly would be allowed;
  only the wheel's Revives can bring a Pokemon back, on the party screen and in battles; the Nuzlocke's Balls are
  refused in battle against a Pokemon it forbids catching; the Hall of Fame is the finish line, and the wheel leans
  on how far the story is.
- **PokeRace counts only the revives the wheel gave.** A game that says a revive was used gets no more back than
  the wheel's Revives it was given, each one counting for its own minute.
- **PokeRace's Unova map follows the players into Castelia, onto the bridges and into the caves.** On the game's
  map, the places with their own grid get their names, and a player there shows at that place (faded in one of
  its buildings), side by side with the others there.
- **PokeRace shows Black 2 and White 2's own Town Map.** With their ROM given to the server (`--roms`), the race
  pages draw Unova as the game's map does, with the players and the event tiles on its routes and towns.
- **PokeRace's event tiles on Black 2 and White 2 land where players can walk.** With their ROM given to the
  server (`--roms`), the tiles avoid walls and water, and the race pages show Unova's map before anyone has gone
  outside.
- **PokeRace's pages per game.** A row of games under the pages' menu (Platinum, HeartGold / SoulSilver, Black /
  White, Black 2 / White 2) shows the spectator, player and organiser pages as they are with that game: its rooms,
  or with none launched, a preview of one (its map, the wheel's slots its game can do, the options it offers), and a
  link back to all the games. When a game connects, a note on the pages offers to open that game's page.
- **PokeRace keeps the game going across server restarts.** Every room (its race, the players' wheel inventories,
  Nuzlocke deaths, log, event tiles, missions...) is saved every few seconds and comes back when the server starts
  again, its episode paused until the organiser starts it. The organiser page's new "Finir la partie" button clears a
  room for the next game, keeping its rules.
- **PokeRace's Joker is easier to play.** While a player's wheel turns towards a malus and they hold a Joker, their
  game says so under the wheel ("JOKER : JOUE-LE SUR TA PAGE JOUEUR"), the organiser's click no longer stops that
  wheel early, and the player page says when and where the Joker is played.
- **PokeRace keeps each room's mutator across server restarts.** The rules the organiser saves for a room (mode,
  format and teams, speed, the wheel's lean, the switches) are kept beside the wheel's odds, and the room gets them
  back when it is made again with the same code.
- **PokeRace's player page map follows who sees whom.** It now shows only the players the player's own game shows
  (teammates, or rivals with the wheel's "sees the other team" bonus), not everyone.
- **PokeRace's Pokemon invasion, a new malus.** For a minute and a half of play, Pokemon taken at random from the
  player's own game cross their screen, hopping and moving as their battle sprite does, and hide what is behind them,
  in battles and menus too. In Platinum, HeartGold, SoulSilver, Black, White, Black 2 and White 2.
- **PokeRace's first steps on Black 2 and White 2.** Their players now join the race: the race pages show where
  they are, their badges, their money, their play time and their team, and the Nuzlocke and Soul-Link modes are
  offered for them. The wheel's money, items and team effects work in their games, and so do Rare encounter, Shiny
  and No healing. Their games now show the other players too, as coloured figures for now, and the race pages
  show Unova's map with the players on it and every place's French name. The wheel's Teleport comes next.
- **PokeRace across the versions of a pair, and pages that offer only what the games can do.** HeartGold and
  SoulSilver players race together, as do Black and White, and Black 2 and White 2 (Platinum stays on its own).
  Each game now tells the server what it can do (show the other players, the map, its badges, money and team, its
  wild encounters, the Wi-Fi Club's duels), and the organiser's, players' and spectators' pages leave out what the
  room's games cannot: the Nuzlocke and Soul-Link modes, the map and its event tiles, the wheel's lean, the duels,
  the bets, and the wheel's slots no game in the room can do. HeartGold and SoulSilver race to Red at the top of
  Mt. Silver, through Kanto's badges: 16 badges, and the wheel's prizes follow them. The fifth generation's
  Pokemon have their French names on the pages.
- **PokeRace's revives in a Nuzlocke.** The wheel's revive slot comes back in a Nuzlocke, as rare as the shiny,
  with one revive at most (doubled, in a chest or at the auction too): the only way a dead Pokemon lives again,
  and in a Soul-Link the linked teammate gets one too. HeartGold and SoulSilver now have the race's rule that
  only the wheel's revives work, as Platinum has.
- **PokeRace on HeartGold and SoulSilver.** Their players are seen in each other's games, their map is on the race
  pages as Platinum's is (the Pokegear's map from the organiser's ROM, with a Johto / Kanto switch, the towns in
  French, the event tiles), and the race reads their badges, money, play time, team and how far the story is, up
  to Red; the wheel's effects on money, items and the team work there too. Their wild encounters follow the
  Nuzlocke's rules, with their zones' French names in the race's log, and the Rare encounter, Shiny, Teleport and
  No healing slots work there as in Platinum; `friends.py --game IPK` writes the friends' guides for them.
- **PokeRace: strategy on the player page.** A new "Stratégie" card makes the player page part of the race:
  - an inventory: Shield, Mirror, Blizzard and Turbo can be kept and used when the player chooses;
  - new wheel slots: Joker (turns a wheel that is about to stop on a malus again), Sabotage (a malus for the rival
    you choose), Wheel swap (your result for a rival's while the wheels turn), Spy (a rival's team, money and place for
    an episode), Three chests (a big bonus, a small one or a malus), an Auction for everyone (bid with your game's
    money), and the Hot potato malus (pass it to a rival before it goes off);
  - with the mutator: a secret mission each episode, the last player's revenge on the first at each episode's end,
    bets on the next badge and bounties on a rival.
  It is all the relay's own, so it works the same for every DS game.
- **PokeRace's Shiny bonus**, the rarest slot on the wheel: the next random wild Pokemon is shiny (so it may be caught
  in a Nuzlocke even where the zone's catch is done), and in a Soul-Link the linked teammate gets the same bonus.
- **PokeRace's Soul-Link says which Pokemon fell.** When a teammate's Pokemon falls, the game names the player's
  Pokemon it takes down and the one it fell with ("LIEN D AME : ETOURMI K.O."), and in a Nuzlocke Soul-Link that
  message is no longer replaced by "NUZLOCKE : POKEMON MORT" when the knock-out waited for a battle's end.
- **PokeRace no longer drops a game right after some battles.** The team was sometimes read from the battle's
  memory as the battle ended, the server refused it and cut the game off for ten seconds, and what it sent
  meanwhile (a Soul-Link knock-out, a wheel's effect) was lost. Such a team is no longer sent.
- **PokeRace's rare encounter waits for a Pokemon the player can catch**, and the wheel's odds and slot details are on
  the player page too, to read only.
- **PokeRace's wheel, on the organiser's page.** The mutator sets how strongly the wheel leans on how far ahead or
  behind each player is: off, gentle, normal (as before), strong or very strong. The slots are listed bonuses
  first, then maluses, there and on every wheel, the pages' and the game's. Each slot has an "i" button that
  shows what it does in full: its prize at each tier of badges, its chance, when the wheel leaves it out, what
  stops it, and which games can do it. A page left open while the server was started again with new slots now
  shows them without being reloaded. The player page lists the same slots, to read only, with the player's own
  chances (their slots of the moment, leant by their gap in the story) and the same details.
- **PokeRace: eight new wheel slots.**
  - Maluses: **Drunk walk**, where the player now and then walks off in a random direction. **Lag**, where the keys
    come half a second late. **Upside-down screen**. **Eternal night**, where the DS clock stays at night for an
    episode, with other wild Pokemon and evolutions. **No healing at the Pokemon Center** for 10 minutes: the
    nurse (and the player's mother) talk as ever but do not heal; after a whole party's knock-out the game still heals.
  - Bonuses: **Rare encounter**, where the next random wild Pokemon the player can catch is a rare one (Eevee, Riolu,
    Gible…) at its level: it waits for a Poke Ball, a single battle and, in a Nuzlocke, a zone whose catch is still
    to make; scripted battles are never touched. **Double or nothing**, where the wheel turns again, a bonus is
    doubled and a malus called off. **Mirror**, where the next malus aimed at the player goes back to whoever
    sent it, or to a random rival.
- **PokeRace: each game says what it can do.** On connecting, the game tells the relay which of the wheel's effects it
  knows how to apply. The wheel and the event tiles only offer a player those, so the relay and the pages work the
  same for every DS game: a game added later starts with the emulator's and the relay's own effects, and gets the
  others as its table fills up.
- **PokeRace's wheels, all at once and in the game:** at the end of an episode every player's
  wheel turns together, each with its own draw, side by side on the race pages, and their results
  pop up together. Each player also sees their own wheel turn in the middle of their game, the
  prize under the pointer, then the one it gives. A left click (or Enter) on a turning wheel stops
  it on its result at once; from the organiser, the player's game gets the effect right away and
  its wheel stops too.
- **PokeRace: no Revives but the wheel's (Platinum).** During a race, a Revive, Max Revive,
  Revival Herb or Sacred Ash only works if it came from the wheel or the organiser. The save keeps
  count. Others stay in the Bag: the game says they would have no effect, and they can still be
  sold. The Nuzlocke modes' wheel gives no Revives at all.
- **PokeRace: the wheel leans on how far ahead you are.** Each game sends how far its player is
  in the story, from 0 to 100% (the Hall of Fame). It is the furthest milestone reached (badges,
  towns, Team Galactic, the lakes, Spear Pillar, the League...), so going back somewhere as the
  story asks loses nothing. A player ahead of the room's average gets more maluses, one behind
  more bonuses, by the size of the gap rather than the ranking: 20 points ahead takes 25 points
  off their chance of a bonus. The event tiles follow suit. The pages show each player's
  progress, and the organiser's and player's pages their chance of a bonus.
- **PokeRace's Teleport malus (Platinum):** a new slot on the wheel sends the player back to the
  door of the last Pokemon Center they went in, by the game's own Teleport (its sound, its spin,
  its fade to black). The wheel only gives it where the game would let the player fly away: never
  in a building, a cave, the Great Marsh, Spear Pillar, the Distortion World or the Underground,
  nor with a partner along. In a talk, a menu or a battle it waits until the player is free. The
  organiser's saved wheel odds still apply, the new slot at its usual weight.
- **PokeRace Soul-Link on the player page:** each player sees their Pokemon next to the teammate's
  linked one, where they were caught, which are still waiting for their link and which are dead
  for good.
- **PokeRace's game speed:** the mutator sets how fast every game runs, x2 by default (the Turbo
  bonus doubles it again); a duel at the Wi-Fi Club runs at normal speed.
- **Your own keyboard keys:** KEYBOARD KEYS in the pause menu (Esc) gives each DS button the key
  you want: choose the button, then press its new key (Esc gives up). Your keys are kept with your
  settings, the pause menu follows them too, and RESET TO DEFAULTS brings back the usual ones. The
  keys the game keeps for itself (Esc, Tab, F1, F2, F5, F8, F11, Left Shift) can't be taken.
  Controllers work as before.

- **PokeRace trades between teammates:** in 2v2, teammates can trade Pokemon at the Wi-Fi Club
  (Platinum's own trades) whenever they like during an episode. A traded Pokemon keeps its
  Nuzlocke death and its Soul-Link wherever it goes (one traded knocked out does not die again),
  the room's log says who gave whom, and a trade with a rival is noted as against the rules for
  the organiser. In Soul-Link a Pokemon is traded only for the one linked to it: one received
  otherwise (no link yet, its linked one kept, or from a rival) is knocked out for good, like a
  forbidden catch, without counting as a death. The duels guide in the friends' download explains
  how.
- **PokeRace Nuzlocke, one catch per zone:** only a zone's first wild Pokemon may be caught. In a
  zone already done the battle's Bag refuses the Poke Balls (the Ball is kept), and the game says
  why. Trainer battles, the catching tutorial, double battles and anything before the first Poke
  Ball do not count; a shiny or a fixed Pokemon (legendaries, roamers, Rotom, Spiritomb, Drifloon)
  may always be caught. A zone's floors and halves count as one zone.
- **PokeRace duels at level 50:** the duellists battle with the Wi-Fi Club's own "Level 50" rule,
  which puts every Pokemon of both teams at level 50 for the battle, instead of a level cap: nothing
  to leave at the PC. The friends' download has a step-by-step duels guide (GUIDE-DUELS.txt), and
  the Wi-Fi Club is where it is in Platinum, in the Pokemon Centers' basement.

- **PokeRace's wheel only gives what a player can use:** no team effects before their game has
  sent a Pokemon (no shuffle with one), nothing against rivals when they are alone, and a duel from
  the first badge, against a rival who has one too (before it, no Wi-Fi Club yet).
- **PokeRace map:** the routes' names (smaller) and the special places (lakes, Eterna Forest, Iron
  Island...) join the towns on the game's Town Map, and the organiser's page has the map, its names
  and its tiles before any game joins. A failed random draw of tiles says why beside its button.
- **PokeRace's finish line:** the first player into the Hall of Fame wins the race (their team in
  2v2). Every game is told, the pages show the winner and rank those who arrived first, in order,
  then the others by badges and levels, and each episode can end with every player's recap in
  the log (a mutator switch: badges, best level and deaths, never where they are).
- **PokeRace's same time for all** (a mutator switch, on by default): every game's clock is the
  organiser's, so day and night, and with them the wild Pokemon and some evolutions, are the same
  for players in different time zones.
- **PokeRace anti-cheat** (a mutator switch, on by default): during a race, no fast forward and no
  save states; a game that loses the server freezes until it is back; the game saves itself every
  10 seconds (without stopping) and after each bonus or malus, and started again it goes on from there; and the
  organiser's page shows a player who played outside the race or went back to an older save.

- **PokeRace's bonuses and maluses explained:** each one says what it does, in a line under its
  message in the game, under the wheel's result and in the log on the pages, and beside its odds on
  the organiser's page. Players pick their name from the room's list on their page, and once signed
  in there they no longer get the spectators' page.
- **PokeRace duels:** a wheel slot lets its player challenge the rival of their choice. The stake is
  drawn between 100 P$ and half the poorer one's money, both may only bring Pokemon up to the weaker
  team's best level, they battle at the Wi-Fi Club and the organiser says who won. In battle mode
  (on by default in the mutator) the clock stops and only the two duellists' games run; their
  knock-outs count for neither Nuzlocke nor Soul-Link.
- **PokeRace's three pages:** spectator (the race), player (each player signed in with the race's
  password: their race, their duel, their team, the map without the secret tiles) and organiser,
  its tools grouped by section, with a menu between them.
- **PokeRace's new bonuses and maluses:** a shield against the next malus, a blizzard that freezes
  every rival, a pickpocket that steals from the leader, a turbo handed to the rivals, a broken A
  button, no running, a fog that hides all but a circle round the player, a shuffled team and a
  lullaby for the first Pokemon. The race page's map explains its tiles' colours, the catch-up
  ones included.
- **PokeRace mutator:** the organiser's page sets the race's rules, at any time, even in the middle
  of an episode: Classic, Nuzlocke, Soul-Link or Nuzlocke Soul-Link, in 1v1 or 2v2 (teams A and
  B); who sees whom in the game (teammates only, or everyone); and the end-of-episode wheel and the
  event tiles switched on or off. With teams only, the wheel has a bonus to see the rival team and
  a forfeit hiding teammates from each other, each for an episode of play. The relay follows
  them from what the games send and enforces them in the games: a fainted Pokemon is dead and is
  knocked out again if healed; in Soul-Link the teammate's Pokemon caught at the same place is
  knocked out too. The race page shows the mode, the teams (ranked by team in 2v2), each player's
  deaths and the dead Pokemon greyed out. Catch-up: at each episode's start, bonus-only event
  tiles (gold on the map) appear within reach of the player or team furthest behind.
- **PokeRace map kept:** the relay keeps the game's map grid (from the ROM given with `--roms`, or
  from the first game outdoors), so after a restart the map, its calibration and the event tiles
  work at once; the organiser's page says when the official map is saved and calibrated.
- **PokeRace Town Map:** given your ROM (`--roms`), the race pages show the game's own Town Map,
  read from the ROM and placed by itself: no image to send and nothing to calibrate. Your own
  image, calibrated by hand, stays one tick away on the organiser's page. Each town has a dot and
  its French name on it.
- **PokeRace organiser's page locked:** `/admin` opens on the relay's PC only; elsewhere it says
  it is the organiser's. With an organiser key (`POKERACE_ADMIN_KEY`) it asks for the key once per
  device instead, and an address that gets it wrong five times waits 15 minutes.
- **PokeRace, the whole race:** an organiser's page on the relay (`/admin`) runs timed episodes
  (start, pause, reset; the games freeze while paused and when an episode is over, with the time on
  each player's screen), shows every player on a map of Sinnoh drawn from the game's own grid,
  places event tiles (at random or by a click; seen by spectators only) that give a bonus or a malus
  to whoever steps on them, and spins an end-of-episode wheel per player. The effects go straight
  into the game: money, items, the party's health, a speed boost, swapped controls, a black screen
  or a freeze.
- **PokeRace wheel:** the end-of-episode spin turns a real wheel, bonuses and maluses together,
  on the race and organiser's pages, each slot's slice as wide as its chance, with your own sound
  (`pokerace/web/sounds/wheel.mp3`); the result then shows large. The game sends the player's
  badges, and the prizes grow with them (more money, Potions up to Full Restores, Poke Balls up
  to Ultra Balls). The organiser sets each slot's weight; the game gets the effect when the
  wheel stops.
- **PokeRace ranking and automatic wheel:** the race page ranks the players by badges (then by
  their team's levels), and when an episode ends the wheel turns for each player in turn.
- **PokeRace teams:** the race page shows each player's party as their game reads it: each
  Pokemon's French name, level, HP with a bar, status, KOs and eggs.
- **PokeRace players as trainers:** the other players nearby are drawn with Lucas's or Dawn's own
  overworld sprite (read from your ROM when the game starts), walking and facing their way, with
  an outline, a shadow and a name tag in their colour so they stand out from your own character.
- **PokeRace timed effects:** a turbo, swapped controls, a black screen or a freeze shows its
  countdown on the player's screen, and its time only goes by while the game is played (not in
  a pause, between episodes or in the pause menu).
- **PokeRace event tiles within reach:** tiles drawn at random are shared out among the players,
  each one where a player can walk to before the episode ends. Given your ROM (`--roms`), the relay
  reads Platinum's terrain and counts the real shortest walk round walls, trees and water.
- **PokeRace with friends over Tailscale:** `pokerace/friends.py` makes the download to send them
  (the game without any ROM or save, a `pokerace.cfg` filled in, a guide in French), and the relay
  can listen on this PC and its Tailscale address only (`--host tailscale`), saying the address to
  give.
- **PokeRace, put the race back:** the organiser's page can set the episode number and the time
  left (after restarting the relay, say); a running episode runs on from there, any other waits.
- The window is named after the game being played, also when its ROM is given on the command
  line (it said "Pokemon SoulSilver" whatever the game).

- **PokeRace (first step, Platinum):** with a `pokerace.cfg` beside the settings (`server=`, `room=`,
  `name=`), the game joins a room on a PokeRace relay (`python3 pokerace/server.py`) and shows the
  other players of the room where they stand on the same map, with their names; a race page for
  spectators is on the relay's web port. On the internet, `POKERACE_PASSWORD` on the relay and
  `password=` in each player's `pokerace.cfg` keep the rooms to the invited.
- **The DS's Wi-Fi (with a `pokerace.cfg`):** the games reach Nintendo WFC through a revival
  service (Kaeru WFC's DNS, then Wiimmfi), for Platinum's Wi-Fi Club battles between friends, with
  an unmodified ROM and no administrator rights. Each console keeps its own firmware
  (`saves/firmware.bin`: a MAC address of its own and the Nintendo WFC settings the friend code
  depends on); `wifi=off` turns it off, `wfc_dns=` picks another service.
- **Mac: Pokemon DS Widescreen.app** for Apple silicon and Intel Macs (macOS 11 or newer), built on
  GitHub's Macs (`tools/mac/build_all.sh`, `.github/workflows/mac.yml`). Its ROMs, saves and
  settings go in `~/Library/Application Support/Pokemon DS Widescreen`; the world is drawn by the
  processor (a Mac's OpenGL stops at 4.1), at 720P to start. Not notarised: right click > Open the
  first time.
- **Linux: an AppImage** (`pokemon-ds-wide-pc-linux-x86_64.AppImage`), the program as one file, for
  Gear Lever and other AppImage managers, which also update it from the release. Its ROMs, saves
  and settings go in `~/.local/share/pokemon-ds-wide` (O in the game list opens its roms folder);
  its desktop shortcuts start the AppImage.
- **Switch: HOME MENU ICONS could fail with THIS BUILD HAS NO FORWARDER** when the game list had no
  game that needed the program's built-in tables (only SoulSilver and HeartGold, or games with their
  own funcs.txt). Fixed.
- **LOWER DETAIL WHEN BUSY (LOWER RES WHEN BUSY on a PC or phone) is off to start**, on every
  platform, also for players who had it on from before; turn it on in the settings if you want it.
- **Android: the first public release** (`pokemon-ds-wide-android.apk`), all seven games in one
  app, with on-screen controls and controller support. README: an Android section.
- **START opens the pause menu** (+ on the Switch, a controller's START on a PC or phone). The
  games hardly use the DS's START; START BUTTON in the settings puts it back (then + and − together,
  or START and SELECT, open the menu as before).
- **Android: a proper app icon** that fills the launcher's circle, instead of a square picture
  inside a white circle.
- **README: Use your own save**, near the top: where each platform keeps the saves, each game's
  save name, and which save files work.
- **One download per platform:** the all-in-one for the Switch and the PC download, each with all
  seven games. The one-game Switch downloads are no longer published; their folders keep working
  from the all-in-one's list.
- **Switch: the touch screen works** in handheld mode. Taps did not reach the game, so
  questions answered only by touch (Platinum's first YES / NO with Professor Rowan) could not be
  answered. Docked (or handheld), the right stick moves a cursor and ZL touches; pressing the
  right stick in shows the other screen.
- **Platinum: the introduction on one screen.** Professor Rowan's screen fills the view; for his
  two questions that take a touch, the YES / NO buttons or the Poke Ball stand at the right edge
  (touchable). A and B answer them too (A for YES, B for NO, A presses the Poke Ball's button),
  which the game itself only takes as a touch.
- **Switch: HOME MENU ICONS** in the all-in-one's settings (Y in the list): an icon on the HOME
  Menu for each game, with its box art, that starts the game straight away. Made on the console
  (no PC or keys file); like any forwarder they need sigpatches. The list shows box art for every
  game too.
- **PC: desktop shortcuts for each game**: DESKTOP SHORTCUTS on the game list's settings page
  makes them, with the box art as their icons; each starts its game without the list
  (`--game IREO` on a command line does the same).
- **PC: FAST FORWARD LOW RES**, a new setting, off to start: your 3D resolution now stays while
  you fast forward; turn it on for more FPS in fast forward (the world at 360P while it is held).
- **PC: box art in the game list**, built into the program, as on the Switch (your own pictures in
  `icons/` still take its place).
- **Android: one app for all seven games** with the game list,
  built by `tools/android/build_all.sh`. The first time, tap the screen, allow access to files
  and pick the folder with your ROMs (saves go in a `saves` folder inside it). On touch screens
  the game list, its settings page and the pause menu take taps (drag to scroll the settings), and
  the on-screen D-pad has a dark edge so that it shows on light scenery.
- **Settings in the game list**: press Y (on a PC also H or F1) to set the pause menu's options
  before you play, each with what it does written under it.
- **Switch: a shorter pause menu.** WORLD ON GPU and STICK TOUCH CURSOR are gone from it: the
  world is always drawn by the graphics chip (if it ever fails to keep going, the processor
  draws it for that start only), and the Switch has its touch screen.
- **PC: the Linux download brings its own SDL2**, so nothing needs installing first, and it
  runs on the Steam Deck (SteamOS): see the Steam Deck steps in the README.
- **PC: a first start in borderless fullscreen at 1080P with 60 FPS on** (F11 or the settings
  for a window; LOWER RES WHEN BUSY brings the 3D resolution down on a PC that cannot keep up).
- **PC: the Windows program is now `Pokemon DS Launcher.exe`**, with its own icon, and the
  menu's FULLSCREEN is called BORDERLESS FULLSCREEN (which is what it always was) and WORLD DETAIL
  is 3D RESOLUTION, shown as 720P, 1080P, 1440P (2K) or 2160P (4K). The game list
  can show your own pictures of the games: see `icons/` in the PC README.
- **Fast forward is on the right trigger in every game** (ZR on the Switch, RT on a PC
  controller): hold it for up to 4x speed. It was the left trigger. With STICK TOUCH CURSOR on (PC),
  the left trigger now presses the touch screen instead of the right.
- **Fast forward goes faster and looks smoother.** Of the frames it runs at once only the last
  is shown, so the others are no longer drawn (their 2D and widescreen world); the 60 FPS
  in-between frames pause and the widescreen world is drawn at 360 lines while it is held (back
  to your WORLD DETAIL as soon as you let go); and where the console cannot run 4 frames at once
  any faster than 3 (the Switch), it runs 3 and shows more of them.
- **Switch: fixed a crash when LOWER DETAIL WHEN BUSY brought the world down to 423 lines**
  (in heavy scenes, and nearly always while fast forwarding): at that size the world is now
  drawn the way it is at the other sizes the detail goes through.
- **Switch: smoother in heavy scenes.** The game now runs one frame ahead of what is on screen
  and shows each frame at an even time, so a frame that takes a little too long no longer
  makes its picture late when the frames around it are quick. At a 1581 MHz CPU clock, frames
  shown unevenly (over 17.5 ms after the last): White 2's Aspertia City from 39% to 17%, a
  Black 2 battle from 29% to 19%, Platinum's Snowpoint City from 30% to 10%, a HeartGold route from 19% to 2%. The cost is one
  more frame (17 ms) between pressing a button and seeing it, which in these turn-based games
  is hard to notice.
- **Switch: fewer late frames in towns and battles.** Preparing the 3D pictures for the
  graphics chip, sending them and collecting them now happens on the Switch's spare cores
  instead of between the game's own work, about 1 ms less a frame. Measured from save states,
  frames running late: White 2's Aspertia City from 4.5% to 0.9%, Black 2's Castelia City from
  1.6% to 0.1%, a Black 2 battle from 6% to 2.5%, Platinum's Snowpoint City from 4.8% to 1.7%.
  The picture is the same as before.
- **Switch: a game picked from the game list runs as smoothly as one started on its own.** The
  list left the Switch's graphics slower for the game played after it (HeartGold took 12 ms a
  frame to put its picture together instead of 4, and one frame in ten ran late). The program
  now starts itself again for the game you pick (a second of black screen, as QUIT already
  has), and the game runs at full speed.
- **Switch: smoother in towns, 60 FPS where it dropped to the mid-50s** (White 2's Aspertia City,
  Black 2's Castelia City). Where a game draws its 3D every other frame, each new 3D frame
  meant building the wide view's polygon lists and the 60 FPS in-between frames, about 8 ms of
  emulation every second frame. That work now runs on a spare core of the Switch, and the
  in-between frame's matching of polygons is worked out once instead of twice. Measured from
  save states: Aspertia from 56 to 60 FPS (frames running late from half to 4%), Castelia
  walking from 35% to under 2% late. The picture is the same as before.
- **Switch: fixed a rare freeze a few seconds into a game** (black screen, only holding POWER
  got out of it). The game asked the console for its clock speeds and temperatures for its log,
  and with sys-clk installed that could crash the console's power service. A player's log now
  goes without them.
- **Switch: smoother battles while you choose a command** (SoulSilver, HeartGold, Platinum):
  the buttons beside the battle are only sent to the graphics chip when they change, instead of
  every frame; and the chosen button has its white outline on the Switch too.
- **SoulSilver, HeartGold and Platinum battles:** the message box beside the buttons ends
  cleanly again on the Switch (its closing edge was drawn the wrong way round, a dark line
  beside the text); the party's Poke Balls sit in two straight rows with room between them,
  without the grey ring around each.
- **A new look for the game list** (Switch and PC): black with white text and red details, and
  four games across when there are more than six, so all seven fit on one screen.
- **PC all-games download (new, Windows and Linux):** unpack it, put your ROMs in its roms
  folder and pick a game from the list (keyboard, controller or mouse); QUIT in the menu goes
  back to the list. Saves go in its saves folder, one per game.
- **PC: the world on the graphics card, up to 4K.** WORLD ON GPU (on by default in the PC
  download) draws the widescreen world with the graphics card instead of the processor, and
  WORLD DETAIL now goes up to 2160 lines (4K).
- **Platinum battles:** "Use next Pokemon?" after a faint shows its two buttons (Use next
  Pokemon and Flee) instead of a cut-off red bar.
- **Black, White, Black 2 and White 2 (playtest notes):** no more trees drawn as thin slivers at
  the edge of the wide view (Castelia City's plaza); calm side bars instead of streaks while
  a door's zoom, a key item's cut-in or Fly covers the world; Black and White's start menu
  with no saved game shows its list properly; the X menu no longer opens as a grid of black
  boxes; going back from the Bag to the X menu goes straight to the wide view.
- **SoulSilver and HeartGold menus:** the Bag shows the chosen item's description above the
  items; no black box where the X menu was while it closes into the save or a menu; the
  Pokemon summary no longer flashes empty frames while it fades; a fade to white (choosing
  your starter, whiting out) fills the whole view instead of a white square with black bars.
- **SoulSilver and HeartGold: smoother while a battle waits for your command.** The battle
  buttons were drawn from hundreds of small pieces, each sent to the Switch's graphics chip
  every frame; each button is now a few pieces.
- **No more stretched trees at the edges of the wide view:** a tree, house or flower bed that
  ended just short of the screen's edge was sometimes stretched out to it (SoulSilver and
  HeartGold by New Bark Town, Black 2). It now stays its own size, and SoulSilver, HeartGold and
  Platinum no longer have anything continued to the edges at all (only the Black games' skies
  and lookouts need it).
- **No more dotted black lines in the wide world (WORLD ON GPU):** pixels the graphics chip left
  out where two polygons meet (along the ground's seams in SoulSilver and HeartGold) are filled
  from beside them.
- **Switch: the log of the game you just played is kept.** QUIT back to the game list used to
  replace `game.log` with the list's few lines; the previous one is now kept as
  `game-previous.log`.
- **Battle buttons are easier to read:** the chosen command or move has a thick white
  outline and the others are shaded, so you can always see what A will press (the red outline
  was lost around the red FIGHT button).
- **One program for all six games (Switch):** the all-games download
  (`pokemon-ds-wide-all-switch.zip`) is now a single program that shows a grid of your games when it starts, each with the icon from its ROM (or
  your own picture in `icons/`, or the HOME Menu icon of a one-game program beside it), and
  **QUIT** in the pause menu goes back to it. It also lists the games in the other
  `/switch/` folders (the one-game downloads), each played with the save in its folder, so
  nothing needs moving. The download comes with an empty `roms` folder for your ROMs. The one-game downloads stay as they are.
- **Black and White battles: catching and levelling up.** A thrown Poke Ball is shown whole
  as it lands and shakes (it was cut in two, its other half at the view's right edge: it lands
  where the player's HP box is, whose place was still being moved while the box was put away),
  and the level-up window with the new stats moves with the player's box as one piece instead
  of being cut through (Black 2 already did this; Black's own box places overrode it).
- **Black and White: the wide view's edges in towns and on routes** (trees popping in and
  stretching at the sides, as in Nuvema Town) load the wider map as Black 2 and White 2 do:
  the map's pieces are loaded further out, with the extra memory of the DSi mode
  (`bw2map.h` now knows Black's and White's addresses). Save states made before this need
  `SSR_B2_MAP=0`.
- **Black and White's bag with an empty pocket** is shown as the bag screen alone, without an
  empty card beside it ("It's empty." with nothing to describe).
- **WIDE MAP LOADING (pause menu, Black, White, Black 2, White 2):** ON (the default) loads
  more of the map around the player so the wide view's sides are not empty; OFF leaves the
  game's own map loading alone, if it ever causes trouble. The game sets its memory up for it
  as it starts, so a change takes effect on the next start (the menu says "NEXT START" until
  then). Kept in the settings as `wide_map`.
- **Pause menu:** no game name at the top (it said "POKEMON SOULSILVER" in every game).
- **Trainer battles' start (Black 2, White 2, Black, White): the bars of Poke Balls** that slide
  in for each side's party are shown whole: the HP boxes' places stay put while they are up,
  instead of the bars being cut where the boxes' pieces are moved to the view's edges.
- **Start menus redone for the wide screen.** Black 2, White 2, Black and White: the list and
  the saved game's cards side by side across the whole view on the menu's dark grey, the
  buttons and cards without the Poke Ball picture behind them (it showed cut up and blended
  into them), the lower card closed off cleanly, and the whole list always shown with the
  highlight moving down it (Black's list scrolled the card away). SoulSilver and HeartGold:
  the touch screen's menu at full height with its blue carried to the edges instead of black
  bars. The screens are drawn again from the game's backgrounds for this
  (`belowscreen.h`, `Scene::redrawSkip`, `Scene::redrawUnscroll`).
- **The opening movie of Black and White (and Black 2 and White 2) has plain black bars** beside
  it instead of streaks of its edge colours.
- **Black and White's Pokédex list:** the SEEN / OBTAINED counts above the list, large,
  instead of both screens as a thin column.
- **SoulSilver and HeartGold: SAVE** shows its screen whole from the start (for a second or
  two it was cut to the start menu's panel at the right edge).
- **Switch: new names, without "ssrecomp".** The games' folders and programs are now
  `/switch/pokemon-<game>-wide/pokemon-<game>-wide.nro` (black2, white2, black, white,
  soulsilver, heartgold) and the downloads `pokemon-…-wide-switch.zip`. The settings file beside
  the game is `settings.cfg` (an old `ssrecomp.cfg` there is renamed to it), and the program's
  messages say "Pokemon DS widescreen" and mention starting it from a forwarder.
- **Pokémon White (English, US/Europe).** The same program and layouts as Black: White is the
  same game with its code a few bytes apart, so its function table is Black's at White's
  addresses (`tools/bw1/white_shifts.txt`, found by `tools/bw1/match_white.py`;
  `tools/bw1/funcmap.py --white` makes the table). On the Switch it gets `white.sav`, and the
  messages for a missing or unknown game list it.
- **Black: double, triple and rotation battles laid out for the wide view.** The foes' HP boxes
  stay down the left edge of the view and yours down the right edge, where Black draws them
  (they were cut by the single battle's places), and the battle buttons sit in the message
  box's band so they don't cover your boxes. Choosing a move's target shows the target buttons
  there too (it showed none). Black's table now also knows the target menu, the level-up
  window and the evolution scene by Black 2's names. Headless tests: `--state-at` counts from
  the loaded state under `--relative`, like the other frame options.
- **SoulSilver and HeartGold (English, US) as a download, on the fast JIT.** The program holds
  none of the games' code: its tables have addresses only, and the overlay code the game
  watch compares is read from your ROM when the game starts. HeartGold is told apart by its
  game code; its few moved functions come from `tools/soulsilver/heartgold-us.json`. All of
  SoulSilver's layouts work without the recompiled code, about 1.7 times as fast. The new
  game's first menu is skipped again (also in HeartGold). Battles' widened picture is made
  beside the next frame's emulation. A bot for long test runs: `tools/soulsilver/bot/`.
  On the Switch, HeartGold gets `heartgold.sav` and the JIT like SoulSilver, and the message
  for a game the program doesn't know lists both.
- **The bars beside an evolution or a battle take the screen's outermost colour that isn't
  black** (from its last four columns), so a scene that leaves a black column at the screen's
  edge (SoulSilver's evolution) no longer gets a black bar on that side.
- **3D drawing commands are no longer lost (Black 2, White 2 and the other games on the fast
  JIT).** When the console's 3D command queue was full, a burst of commands from the fast JIT
  could overflow the small overflow store melonDS keeps, and from then on every command read
  its neighbour's numbers. Fixed: White 2's overworld not drawn after a trainer battle (so
  White 2 now has the wider map too), triple and double battles' backgrounds going black for
  a few seconds after a Pokémon faints, and the summary screen's Pokémon sometimes missing.
  Save states made before keep working and fall back in step at once.
- **Black 2 and White 2: double, triple and rotation battles' HP boxes against the edges of the
  wide view,** the foes' in the upper left and yours in the lower right, as in single battles
  (they kept the DS's places in the middle). The boxes stay put while the screen goes black
  into an evolution, instead of the next scene showing through where they were.
- **Switch: a shorter pause menu.** The game always shows the one wide screen, so SCREEN LAYOUT
  and LARGE SCREEN are gone (an older saved layout is ignored). CPU BOOST is gone: the system
  kept taking its boost mode away and the game dropped frames; sys-clk sets the clocks
  instead (see README). EMULATION is gone: FAST JIT always, still falling back by itself for
  one start if a start with it fails, and the interpreter while L is held. BUTTONS, which
  had nothing to choose on the Switch, is gone too.
- **Pokemon White 2 (US/Europe, English):** plays like Black 2, with the same layouts, wide
  view and battle screens (its function table comes from the pokebw2 decompilation's White 2
  symbols), and the wider map.
- **Switch, Black, Black 2 and White 2 start at WORLD DETAIL 720 with 60 FPS on** (with WORLD
  ON GPU, about 16 ms a frame), instead of 288 lines and 60 FPS off, which suited the world
  drawn by the processor. Settings you have already changed are kept.
- **Switch, Black 2 and White 2 without building:** the program can carry the function tables
  for Black 2, White 2 and Black itself and read the few bytes it needs from your ROM when
  the game starts, so one ready-made `.nro` plays any English copy of those games
  (`tools/switch/build_game.sh bw`). A ROM it doesn't know (another language) gets a message
  saying which versions it plays.
- **Switch: one command per game.** `tools/switch/build_game.sh soulsilver|black2|black
  your-rom.nds` does every step once the tools are installed: the function tables, the
  build (with devkitPro's Docker image when devkitPro is not installed) and a folder laid out
  like the SD card (see README, "Nintendo Switch").
- **SoulSilver on the Switch's JIT:** built without the recompiled code
  (`tools/soulsilver/tables_only.py`), it runs on melonDS's JIT, about 1.7 times as fast on
  the Switch, and builds in minutes; its layouts learn which functions and overlays run from
  the emulator instead. In a wide battle the bottom band shows the message box on its left
  and the touch screen's buttons on its right.

- **Nintendo Switch (experimental):** a homebrew `.nro` for consoles with custom
  firmware, built on the PC from your ROM with `tools/switch/build.sh` (see README,
  "Nintendo Switch"). The pause menu's FULLSCREEN is CPU BOOST there, the
  widescreen world starts at 1.5 times the DS's sharpness (WORLD DETAIL 288) and
  60 FPS starts off. The buttons follow the Switch's own labels (A is the right
  button). Quitting saves and closes cleanly (each step is written to `game.log`).
  CPU BOOST now sets the speeds itself, as sys-clk does, instead of asking for the
  system's boost mode (which the system took away for 10-20 seconds every minute or
  so): processor 1785 MHz, memory 1600 MHz (its docked speed), checked five times a
  second, and put back to normal when it is turned off or the game ends.
  Games without recompiled code (the experimental Black 2 build) run on melonDS's
  JIT on the Switch (EMULATION in the pause menu; hold L while starting for the
  interpreter, which is also used by itself after a start where the JIT failed).

- **WORLD ON GPU (Switch, pause menu):** the widescreen world drawn by the Switch's
  graphics chip through deko3D, its own graphics API, instead of the processor, into the
  same picture. On the Skyarrow Bridge at WORLD DETAIL 720 a frame went from about 34 ms
  (30 fps) to about 16 ms (60 fps). On by default; if the game does not get 600 frames
  into it, it is off at the next start. With it, the DS's own 3D picture is drawn by the graphics chip
  too (`ds3d_gpu=0` keeps that on the processor), and the texture memory is only sent to
  the graphics chip when it has changed. On a PC the same
  drawing runs through OpenGL in headless tests (`--wide-gpu`), to compare with the
  processor's picture: they differ only along the edges of polygons.
  LOWER DETAIL WHEN BUSY works with it too: where the graphics chip spends more than 11 ms
  of each frame on the world (a battle at 720 lines), the world is drawn with fewer lines
  until it fits, and back up when there is room.
  Where the game draws its world every other frame (Black 2's cities) and the graphics
  chip has not finished a picture in time, the last one stays on show for a frame instead
  of the game waiting for it; and the graphics chip shades fewer hidden pixels.
  The graphics chip now keeps its pictures compressed and draws the world straight into
  the frame it shows, and each DS texture is decoded once (when the game changes it)
  rather than again for every pixel (that decoding was over half of its drawing time).
- SoulSilver: a new game's first menu, which is on the touch screen alone ("Please touch any
  topic you'd like to know more about"), is answered NO INFO NEEDED by itself as it comes up;
  pressing A had chosen the controls explanation again and again.
- Black 2 battles: the level-up window (the list of stats) moves with your HP box instead of
  being cut through by it; in double, triple and rotation battles the buttons sit in the
  message box's band (as BATTLE BUTTONS' PANEL), below all your HP boxes instead of over the
  lowest one, and choosing a move's target, which was not shown at all, is.
- Black 2: with the widescreen world on, the game loads more of its map beside you (3 of its
  32-tile chunks across instead of 2), so the wide view no longer comes to the end of the
  land where the DS's own screen could not see (beside the cliff at Aspertia's lookout). The
  DS has no room for that in its 4 MB, so Black 2 now gets 8 MB, as the DS's development units
  have, with the game's memory moved into the upper half (as it is given more on a DSi). Save
  states made before keep the game's own map until the game is next started.
- Black 2: where a sky or a distant layer of the view (Castelia zoomed out; the sky,
  mountains, haze and far trees from a lookout) ends a little short of the wide view's edge
  with nothing beside it, it is continued to the edge, its picture carried on, instead of
  leaving a strip of flat colour. The start menu's grey
  circle no longer runs on below the screen as a straight band.

- Switch: quitting no longer hangs when closing the sound never returns (seen at
  "[exit] audio"): after three seconds the program ends without it.
- Black 2: the world no longer flashes up for a frame between CONTINUE and the season's
  screen (the widescreen world is left out while the game shows no 3D). The start menu is
  drawn with sharp pixels and fills the height of a wide view: its list and the saved
  game's card go on below the screens, drawn from what the game has ready there, so the
  last entry is no longer cut in half.
- **Pokemon Black (experimental):** the same program runs Black (US/Europe) like Black 2, from
  a function table made from the aletheia decompilation (`tools/bw1/`), with Black's own
  layouts where its screens differ (`frontend/bw1.h`): the start menu (the saved game's card
  beside the whole list, drawn on below the screen), the X menu, single battles' HP boxes, the
  Badge Case, the Pokedex registration after a catch and the save screen (as Black 2's).
- Black 2: in a single battle on the wide view the HP boxes are back where the game has them,
  the opponent's in the upper left and yours in the lower right (just above the battle's
  buttons), each against the edge of the view, instead of both along the top.
- **BATTLE BUTTONS (pause menu, Black and Black 2):** how a battle's touch-screen buttons are
  shown beside the wide view: CORNER (the panel in the lower right corner, as before; Black 2's
  default), PANEL (the touch screen's panel as tall as the message box) or, in Black, STRIP
  (its default: the buttons large in the message box's band, the one the cursor is on framed).
- Black 2: saving from the X menu has a layout of its own. The question, YES / NO and the
  messages that follow are in a message box along the bottom of the overworld, and the
  saved game's card (with the progress of the save) is a panel in the upper right corner.
  Before, all of that was on the hidden touch screen, and while the save was being
  written both screens popped up side by side for a second or two.
- **Test runs on the Switch:** a `test.txt` in the game's folder lists runs (a snapshot to
  start from, how many frames, which frames to take pictures of, an input script, settings
  for the run only). Each start of the game does the next run, writes the pictures (BMP), a
  line of timings per frame (`timing.csv`) and its `game.log` to `test-results/<run>/`, and
  quits; it then starts again by itself for the next one. The save and the settings are left
  alone. When all are done, `test.txt` becomes `test-done.txt`. On the PC the same options
  exist: `--relative`, `--timing <file.csv>`, `--set key=value`, `--keep-settings`. See
  `frontend/testrun.h` for the format.

- **3D ON GPU** (pause menu, Linux; "3D ON GPU (TEST)" on the Switch): the 3D scene, the
  widescreen world included, is drawn by the graphics chip through OpenGL instead of the
  processor, on the thread that shows the frames. Off by default. If it was on and the game did
  not get 600 frames into it (it hung a Switch once), it is off at the next start.
- When the game runs slower than a DS (a slow device), the sound is stretched to fill the
  time, at its own pitch, instead of breaking up into crackles. At full speed it plays
  exactly as before.
- Fixed: a zoomed or rotated background could drift and smear into streaks when parts
  of it stayed the same from one frame to the next.
- The setup program for macOS can now check for updates and update itself from
  the setup window and with `--update`, matching Linux and Windows.
- A single-screen build of the decompilation (the one-screen game) is recognised when it
  starts and shown as the screen the game itself has chosen, with no merging or
  widescreen changes. The choice is not saved in the settings.

## v0.4.2 — Faster widescreen

**Downloads:** the same setup programs as before; update from the setup window
and run the setup again to rebuild the game (your save is kept). Android
players: press **Build for Android** again and install the new app over the old
one.

- **The widescreen 3D picture takes about half the processor time it did.** It is
  drawn several pixels at a time (SIMD: AVX2 or SSE on PCs, NEON on phones), and
  its working memory now stays in the processor's cache. On PCs it also uses fewer
  threads (about one per core), which leaves more room for the game itself. The
  picture is the same, apart from the odd pixel along the edge of a polygon.
- The widescreen battle view looks for the stats window in one pass instead of four.

## v0.4.1 — Android controllers and update notice

**Downloads:** the same setup programs as before; update from the setup window
and run the setup again to rebuild the game (your save is kept). Android
players: press **Build for Android** again and install the new app over the old
one.

- **Android: controllers such as the Backbone One work.** SDL's own USB drivers
  took over some pads (the Backbone One, PlayStation pads) from Android's
  input, and lost them when they could not open them themselves. All controllers
  now come through Android, which knows them.
- **Android: the app says when there is a new version.** At start it asks
  GitHub for the newest release; when that is newer, a message at the top of the
  screen says to build the app again on the PC (the app holds your own game, so
  it cannot download itself). It is the only thing the app uses the internet for.
- **Lower world detail for slower devices.** WORLD DETAIL in the pause menu now
  also offers 384, 288 and 192 (the DS's own sharpness) as well as 540 to 1440;
  fewer lines draw faster. Left and right go down and up through the choices.
- **FPS counter.** FPS COUNTER in the pause menu shows the frames shown per
  second in the top right corner.

## v0.4.0 — Faster again, cleaner menus

**Downloads:** the setup programs for Linux (x86_64 and arm64), Windows and now
macOS (Apple Silicon and Intel; the Mac app is unsigned, so open it with
right-click → Open the first time). Use the setup window's update button or
download the new one, then run the setup again to rebuild the game (your save
is kept).

- **The bag shows just the bag.** The item description box from the other
  screen is no longer drawn below it.
- **A tidier Pokémon summary.** The Pokémon's name, item and markings sit in
  their own column and the information from both screens is shown side by side, each
  in a rounded card with its contents centred, and no borders cut off.
- **Menus stay on one layout.** Opening the bag, party, Pokégear and the other
  menus from the start menu no longer shows the top screen and then both screens
  before the menu's own view, and closing them no longer falls back to the plain
  bottom screen while they fade out. The view now follows each menu from the
  moment the game starts loading it until it has closed (the game's start and
  end functions of each menu are watched as well as its main one).
- **Faster again: about 30% in the overworld and 20% in battles** (measured
  headless on a 6-core desktop; slower machines such as the Steam Deck and
  phones gain the most). The bottom screen and anything that does not move are
  no longer redrawn every frame, the CPUs switch less often, waits for the game
  card and the touch screen are skipped, and more instructions are recompiled.
  Nothing else changes: in testing, pictures, sound and memory came out the
  same, apart from a one-line difference in a few frames of battle transitions.
- `run.sh` writes `game.log` next to it, as the setup window's Play button does.
- The log lists every controller SDL sees (name, USB IDs, whether its layout is
  known), the SDL version, and the Steam and container settings that can hide a
  controller, for reports like #8.

## v0.3.0 — Faster, updates, logs

**Downloads:** the same three setup programs; use these instead of the earlier
ones and run the setup again to rebuild the game (your save is kept). From this
version on, the setup window can update itself.

### Faster

- **The recompiled game code is about 6–9% faster than melonDS's interpreter**
  (before it was about 16% slower). The common instructions are now plain C++
  instead of calls into the interpreter, and memory accesses and jumps take a
  shorter path. Every instruction was checked against the interpreter
  (`--lockstep`) over 16,000 frames of booting, walking and battling.

### Fixed

- **White strips beside the screen as a battle opens.** The widescreen view showed
  the half of the opening's background, and the 3D pieces, that the game keeps off
  the screen; a row the screen shows in one colour is now that colour beside it.
- **The trainer's legs over the black bar** as he slides out after throwing the
  Poké Ball: beside the screen he is now behind the message box, as on the screen.
- **Fades at the start and end of a battle** reached the sides of the view a frame
  before the screen, so the picture faded unevenly. The sides now use the palettes
  and brightness the screen was drawn with.
- **The stats after a level up** were cut in two, the top half moved to the right
  with the wild Pokémon's side. Windows like it now stay where the game puts them.

### Added

- **Logs for bug reports.** Started from the setup window, the game's messages now
  go to `game.log` (new each time) and a build's output to `build.log`; **Open logs
  folder** opens the folder with both. On Android `log.txt` moved to
  `Android/data/io.github.clickingmaster.ssrecomp/files`, where a file manager or a
  PC can reach it. The renderer in use is now always in the log.

- **Updates from the setup window.** At start it checks for a newer release (shown
  next to the version number); **Update** downloads the setup program for your
  system, checks it against the release's `SHA256SUMS.txt`, puts it in place of
  the old one and restarts. Then press **Build** once to update the game; the
  save and settings are kept. (This version still has to be downloaded by hand.)
- **Issue forms** on GitHub ask for the version, system and log.

- **Portable mode** (#10): with a file `portable.txt` next to the setup program,
  everything is kept in a folder `ssrecomp-data` beside it instead of
  `%LOCALAPPDATA%` (Windows) or `~/.local/share` (Linux). The ROM's location is
  remembered relative to that folder, so it still works on another PC or drive
  letter.

## v0.2.6 — Controller fixes (prerelease)

**Downloads:** the same three setup programs; use these instead of the earlier
ones and run the setup again to rebuild the game.

### Fixed

- **Controllers not working** (#8). Only the first controller found was used;
  on Windows that is often a virtual or idle device (from Steam, DS4Windows,
  vJoy, a racing wheel...), and then nothing pressed on any controller worked.
  Every connected controller now works at once.
- **Generic USB pads** that SDL does not know the layout of were ignored. They
  are now read with the usual layout: the first buttons as A, B, X, Y, then L,
  R, Select, Start, with the D-pad and the left stick. A device whose stick
  rests at one end (some keyboards and mice report themselves as joysticks) has
  its stick ignored, so the player does not walk on their own.
- The controller now also works while the game window is not focused, as when
  it was started from the setup window.

### Tested

- On Linux with a real Xbox Series controller and virtual ones (an Xbox 360
  pad, a generic USB pad, one with a stuck stick). Compiled for Windows, not yet
  tried with a controller there.

## v0.2.5 — Widescreen battles

**Downloads:** the same three setup programs; use these instead of the earlier
ones and run the setup again to rebuild the game (and the APK, on Android).

### New

- **Battles fill the wide screen** instead of having stretched sides. The
  battle scene is drawn wider than the DS screen: the background and the
  platforms continue past its edges, the HP boxes move out to the sides of the
  view, and the wild Pokémon slides over to the right as your own Pokémon is on
  the left. The trainer throwing the Poké Ball walks all the way off screen.
- Move effects stay with the Pokémon they belong to, and the message box is
  left where it is.

### Fixed

- **The battle strip vanished for a moment** between choosing FIGHT and the
  moves appearing, showing the message box under it.

### Known limitations

- Tried on 16:9 only; wider phone screens (20:9) are untested in battles.
- A move effect crossing the gap between the two Pokémon can look stretched
  there for a moment.

## v0.2.4 — Colour fixes

### Fixed

- **Washed-out colours on Windows** (#5): the game asked SDL for its OpenGL ES
  renderer, which on Windows (seen with AMD graphics) can convert every pixel
  as if it were linear light, so the whole picture looked pale. Windows now uses
  SDL's default, Direct3D.
- **The game was always at night.** The DS clock started at midnight on
  1 January 2000 on every launch, so the overworld always had night lighting.
  It now follows the computer's clock, as on a real DS, including after loading
  a quick save.

## v0.2.3 — Android (experimental)

**Downloads:** the same three setup programs; use these instead of the earlier
ones. There is no APK to download: the Android version contains the game's code,
so it is built from your own ROM on your PC, like the PC version.

### New

- **Build for Android** in the setup program (`--android` without a window).
  It downloads Google's Android NDK and SDL2 (once, checked against their
  published checksums), compiles the game for 64-bit ARM Android 7.0+, and makes
  a signed APK to copy to the phone or handheld and install. No Java or Android
  Studio is needed: the APK is packed and signed by `tools/android/apk.py`.
- **On Android:** full screen in landscape; on-screen buttons (D-pad, A/B/X/Y,
  L/R, Start, Select, Menu), hidden while a controller is being used and back at
  a touch; fingers on the picture touch the game's touch screen, several at
  once; Back opens the pause menu; the save is written when the app goes to the
  background; messages and frame timings go to `log.txt` in the app's storage.
- **Tested in Google's Android emulator** (Android 14): installs, updates over
  itself, loads a save, plays with the on-screen buttons and touch, pause menu.
  **Not yet tried on a real phone or handheld**: reports welcome, with
  `log.txt` if something is wrong.

## v0.2.2 — Windows fixes

**Downloads:** the same three setup programs as before; use these instead of the
earlier ones. Already built? Start the new setup program and press **Build**
once: only the changed files are recompiled and your save is kept.

### Fixed

- **Windows: progress was not saved** (#2). Only the first save ever reached
  `soulsilver.sav`; later ones were left in `soulsilver.sav.tmp`, because
  Windows does not let a file be renamed over an existing one. Saves now replace
  the file. If you lost progress this way, see the note below.
- **Windows: the build stopped with "junk at end of line"** in `rc_images.S`
  (#3). The generated assembly ended with a Linux-only line.
- **Windows: "Could not find a package configuration file provided by SDL2"**
  (#3). The setup program now uses MSYS2's CMake ahead of any other copy on the
  PATH, tells CMake where MSYS2's libraries are, and says when SDL2, libpng or
  zlib are missing.
- **Screen jumping around while saving** (#1). During "Saving a lot of
  data…" the layout fell back to the X menu's (the save card beside the
  overworld) and the picture flipped between widescreen and 4:3, because the
  game hardly runs anything else while it writes. The save screen now stays as
  it is until the save is written.
- **Clearer install instructions** in the setup program (#4): it says to open a
  terminal, has a button to copy the commands, and on SteamOS (Steam Deck)
  gives the container steps, as there programs cannot be installed directly.

### Getting back lost progress on Windows (#2)

Close the game, open `%LOCALAPPDATA%\ssrecomp`, rename `soulsilver.sav` to
`soulsilver.sav.old`, then rename `soulsilver.sav.tmp` to `soulsilver.sav`. The
`.tmp` file holds your latest save.

### Tested

- The whole game cross-compiled for Windows with MinGW and run under Wine:
  identical to the Linux build frame for frame, and saving in the game replaces
  the save file. Still not tried on a real Windows PC.

## v0.2.1 — 64-bit ARM Linux

**Downloads:** `ssrecomp-setup-linux-x86_64`,
`ssrecomp-setup-linux-aarch64.AppImage` (64-bit ARM Linux: Raspberry Pi 4/5
with a 64-bit OS, other arm64 boards and laptops) and
`ssrecomp-setup-windows-x86_64.exe` are setup programs, not the game: start
one, choose your own Pokémon SoulSilver (US) ROM, press Build, then Play. Use
these instead of the v0.2.0 ones.

### New

- **Setup program for 64-bit ARM Linux**, as an AppImage
  (`tools/make_appimage.sh`). The game compiles for arm64; cross-compiled and
  run under emulation it is identical to the x86 build frame for frame. Not yet
  tried on real ARM hardware.

### Fixed

- **The game would not compile on ARM, and would crash on older x86 CPUs**: the
  widescreen renderer was always built with AVX2 instructions. They are now
  used only on x86 CPUs that have them; nothing changes on those.
- The recompiler failed when its output folder was on another drive.

### Known limitations

- Windows and ARM builds not yet tried on real hardware (Windows under Wine,
  ARM under emulation).
- See v0.2.0 and v0.1.0 for the rest.

## v0.2.0 — build from your own ROM

**Downloads:** `ssrecomp-setup-linux-x86_64` and
`ssrecomp-setup-windows-x86_64.exe` are setup programs, not the game: start
one, choose your own Pokémon SoulSilver (US) ROM, press Build, then Play. A
compiler and a few libraries are needed; the program says which and how to get
them. A ready-built game cannot be offered, as it would contain the game's code.

### New

- **Setup programs for Linux and Windows**: one file each, made from this
  release's source (`tools/package_setup.py`). They carry the project's source
  and build the game in a folder of their own.
- **Setup window** (`ssrecomp_setup.py`): pick your ROM, press Build, press
  Play. It checks the ROM is the right game, says what is missing to compile
  and how to install it, picks the number of compile jobs from your memory, and
  shows the progress. `python3 ssrecomp_setup.py --rom <file>` does the same
  without a window.
- **No decompilation needed to play.** The code is recompiled straight from
  your ROM (`tools/ndsrom.py` reads and decompresses it); what the
  decompilation used to add comes from `layouts/soulsilver-us.json`, which holds
  addresses and checksums only. The result is identical to building from the
  decompilation. `setup.sh` remains for working on the game's source.
- **Windows (untested):** the code compiles with MinGW, and the setup window
  supports MSYS2 and copies the needed DLLs next to the game. Not yet tried on
  a Windows machine.

### Known limitations

- Tested on Linux only (Ubuntu 24.04 in a container on Bazzite).
- Only Pokémon SoulSilver (US).
- See v0.1.0 for the rest.

## v0.1.0 — first preview

The first public version. Playable from the start of a new game through the
early routes, towns and gyms; the rest of the game has not been played through
with it yet.

**No ready-made download.** A built program would contain the game's code, so
releases are source only: run `./setup.sh` with your own copy of Pokémon
SoulSilver (US) as described in the README.

### What's in it

- **Static recompilation** of the game's ARM9 code from pret/pokeheartgold's
  build output, running on the melonDS core. Checked against melonDS's
  interpreter instruction by instruction (`--lockstep`).
- **One screen, no switching.** Each situation has its own layout that takes the
  useful parts of both DS screens: the overworld with dialogue, the X menu beside
  the overworld, the bag, party, Pokédex, Pokégear, PC, shops, the intro and the
  starter choice.
- **Widescreen overworld:** the 3D world is drawn across the whole 16:9 view at
  a higher resolution (540–1440 lines, "WORLD DETAIL" in the pause menu); trees
  and buildings at the sides are drawn instead of popping in.
- **Battles across the whole screen**, with the touch-screen buttons as a strip
  along the bottom: FIGHT / BAG / POKéMON / RUN and the four moves, chosen with
  left and right, A to pick, B to go back.
- **60 fps:** in-between frames for the 3D scene, which the game updates 30
  times a second.
- **Controller first:** everything is reachable with buttons; a pause menu (Guide
  button or Esc) holds the settings, save states and fast forward.
- **Runs well:** about 9 ms of a 16.7 ms frame at 2560×1440 on a 6-core desktop
  CPU; the picture is composed on the graphics card.
- **`setup.sh`** installs what is missing, builds the game with the
  decompilation, checks it against the retail ROM's SHA-1 and compiles
  everything in one step.

### Known limitations

- Linux only so far (tested on Ubuntu 24.04 in a container on Bazzite).
  Windows, macOS and Android builds do not exist yet.
- Only Pokémon SoulSilver (US). HeartGold and other regions are not supported.
- Later parts of the game, and some screens (radio, contests, the Pokéathlon,
  wireless features), have not been checked and may show a generic two-screen
  layout.
- The widescreen picture has no edge-marking outlines; battles, menus and the
  intro stay 4:3 apart from the battle sides.
- The recompiled code is not yet faster than melonDS's own interpreter; making
  it so is future work.
