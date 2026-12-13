# In-house games

Eight original games for the Jupiter Ace, written from scratch in Ace Forth
for this project (MIT, see `../LICENSE`).  Each one covers the same kind of
game as one of the period tapes the development tree used to carry as
acceptance fixtures (CHIMPS replaces this tree's own earlier GORILLAS), so
the emulator and SYNTON can be tested on our own software instead.  They share genres and control schemes with those tapes,
but not names, characters, artwork, levels or code.

| Game | Kind of game | Keys | Speed prompt |
| --- | --- | --- | --- |
| SPRING | side-on jumper: hop the posts | any key jumps | no |
| COILS | snake in a walled room | Z/X left/right, K/M up/down | yes |
| TRAILS | light-trail duel against the Ace | Z/X left/right, K/M up/down | yes |
| SWERVE | twisting, narrowing night road | Z left, X right | yes |
| DEPTHS | submarine in a drifting minefield | Q/A up/down, P fire | yes |
| CROSSING | road-and-river crossing into nests | Z/X left/right, K forward, M back | yes |
| FLATTEN | city bomber that has to land | any key drops a bomb | yes |
| CHIMPS | rooftop banana duel, against a friend or the Ace | 0-9 and ENTER (angle, power) | players 1-2 |

## Genre games

Twenty-two more, one for each kind of game in the jupiter-ace.co.uk
catalogue that the eight above don't already cover.  Like those, they are
written from scratch: they share a genre with period software, never a
name, character, layout, level or line of code.  Each runs on a stock Ace
with the 16K pack and on SYNTON, from the same tape, and passes
`play_games.py` on both.

| Game | Kind of game | Keys | Speed prompt |
| --- | --- | --- | --- |
| SKYRAID | fixed shooter: marching raiders | Z/X left/right, P fire | yes |
| TUMBLE | rock field with a turning, thrusting ship | Z/X turn, K thrust, P fire | yes |
| MASONRY | bat and ball against a brick wall | Z/X bat left/right | yes |
| LARDER | maze chase: mouse, crumbs and cats | Z/X left/right, K/M up/down | yes |
| CREEPER | segmented creeper in a pebble field | Z/X left/right, K/M up/down, P fire | yes |
| GORGE | scrolling cave flight with fuel | K/M up/down, P fire, L bomb | yes |
| SCAFFOLD | ladders and girders, rolling drums | Z/X left/right, K/M ladders, P jump | yes |
| RUBBLE | dodge falling boulders, grab gems | Z/X left/right | yes |
| ROVER | side-on buggy over craters | K jump, P fire | yes |
| TAILGATE | top-down overtaking race against the clock | Z/X left/right, K faster, M slower | yes |
| ORCHARD | catch falling apples | Z/X left/right | yes |
| SIDESHOW | fairground shooting gallery | Z/X left/right, P fire | yes |
| BARRAGE | two-tank duel against the Ace | K/M up/down, Z/X left/right, P fire | yes |
| SCRAPYARD | turn-based robot chase | QWE/ASD/ZXC move (S waits), T teleport | no |
| TOUCHDOWN | lunar lander | K main engine, Z/X side jets | yes |
| LIGHTHOUSE | text adventure, eight rooms | N S E W U D move, T take, A apply | no |
| FLIPSIDE | Reversi-style board game against the Ace | letter A-H then 1-8 | no |
| PONTOON | card game against the dealer | 1-9 bet, H hit, S stick, Q quit | no |
| LOCKPICK | code breaker | digits 1-6 | no |
| SAPPER | minefield logic puzzle | Z/X/K/M move, P uncover, F flag | no |
| STACKUP | falling-block puzzle | Z/X left/right, K turn, M drop | yes |
| CATACOMB | first-person 3D maze | K forward, M back, Z/X turn, P map | no |

The turn-based games (SCRAPYARD, LIGHTHOUSE, FLIPSIDE, PONTOON, LOCKPICK,
SAPPER, CATACOMB) have no speed prompt; `play_games.py` checks them by
pressing keys and looking for a changed screen instead of steady motion.
None of the games uses `PICK`, `ROLL`, `R@` (the Ace has none), `+!`,
`2DUP`, `2DROP`, `*/` or `0>`; scratch variables do the same job and keep
the sources portable across ROM revisions.

All of them need the **16K RAM pack** (the compiled games are 1.4 to 4.2
KB; a stock 3K Ace has about 1 KB free).  They run on the **stock ROM** and
on **SYNTON** (the 8 KB clean-room ROM), from the same tape.

## On the tape

Each `build/games/<name>.tap` (and `.tzx`) holds two dictionaries, the way
the period tapes did: an instruction card, then the game.

```
LOAD CARD
CARD                (shows the instructions)
FORGET CARD
LOAD SPRING         (or COILS, TRAILS, ...)
RUN
```

Games with a speed prompt wait for a digit key, 1 (slow) to 9 (fast).
CHIMPS asks for 1 or 2 players instead; with one player the Ace throws
for chimp 2.  It aims at a random angle, then halves its power step each
time a throw goes past the other chimp, so it closes in over a few turns.
`RUN` sets `FAST` while it plays and `SLOW` when it ends.

## What the tapes exercise

The tapes are compiled by the stock ROM, so on SYNTON they go through the
loader's stock relocation like any period dictionary: colon words,
`VARIABLE`, `CONSTANT`, `CREATE`/`C,`/`ALLOT` tables, `DO`/`LOOP`/`LEAVE`,
`BEGIN`/`UNTIL`/`WHILE`/`REPEAT`, `."` strings, `AT`, `BEEP`, `INKEY`,
`FAST`/`SLOW`, and character-RAM glyphs.  SWERVE, DEPTHS and CROSSING also
define Z80 code words with the manual's `DEFINER CODE DOES> CALL ;` idiom
(row scrolls and rotates), which covers stock `DEFINER`/`DOES>` children and
`CALL`.  All dictionaries extend past `$4000` into the RAM pack.

Building them found five SYNTON bugs, all fixed in `src/kernel.asm`:
the relocation walk stopped at `$4000`, so 16K-pack dictionaries were left
with stock code values; a stock `DOES>` child skipped its action thread
(and leaked a return-stack cell), so the code words never ran; `ROT` gave
`( a c b )` instead of `( b c a )`; `.` did not print the stock
trailing space; and `PICK`/`ROLL` counted from 0 where the stock Ace
counts from 1 (`1 PICK` is `DUP`, `3 ROLL` is `ROT`).  `ROT`, like `OVER`, `J` and `SPACES`, has no name in the
8 KB dictionary and is reached only through relocated stock threads,
which is why nothing caught it before CHIMPS.

## Files

```
games/<name>.fth         game source (free-form; see below)
games/cards/<name>.fth   instruction cards (generated by make_cards.py)
games/make_cards.py      card generator
games/build_games.py     compile through a stock ROM, SAVE, write the tapes
games/play_games.py      acceptance run on any 8 KB ROM (stock or SYNTON)
games/devrun.py          development loop: compile, run, script keys, dump
build/games/<name>.tap   the tapes (our own code; in the public release)
```

The sources are free-form Forth.  The tools drop lines that start with a
backslash and `( ... )` comments, then pack the tokens into the Ace's
30-character input lines, keeping each `."` string whole and each defining
word next to its name.

## Commands

```
python3 games/build_games.py /path/to/ace.rom          # rebuild all tapes
python3 games/build_games.py /path/to/ace.rom swerve   # just one
python3 games/play_games.py                            # SYNTON (build/synthetic.rom)
python3 games/play_games.py /path/to/ace.rom           # stock ROM
python3 games/devrun.py /path/to/ace.rom games/coils.fth --entry RUN \
        --script "wait 20; key 5 8; wait 120; key K; wait 60; shot"
```

The stock ROM (md5 `db6efdfd82cebdfbb493d85b1a5efc3c`) is
`resources/ROM/ace.rom`, kept for historical accuracy
(`resources/NOTICE.md`).  `play_games.py` needs only the committed tapes
and a ROM, so CI runs it against SYNTON on every push.
