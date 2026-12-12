# In-house demos

Five short demonstration programs for the Jupiter Ace, written from scratch
in Ace Forth for this project (MIT, see `../LICENSE`).  They are our own
counterparts to the five programs on the period demonstration tape
(`resources/AceDemo-001/`, kept for historical accuracy), so the fixtures
do not depend on it: like it, they are small programs that each show off
one side of the machine, one after another on a single tape, but they
share no names, designs or code with it.

| Program | What it shows | Keys | Size |
| --- | --- | --- | --- |
| BASES | 0-15 in decimal, hex and binary, then a counter running in all three (`BASE`, `<# # #>`) | any key stops | 0.5 KB |
| SPIRO | rolling-circle figures drawn with `PLOT`, stepped by integer shear rotations | any key stops | 0.5 KB |
| QUILT | a patchwork of four new characters that shimmers by rewriting character RAM while no screen cell changes | any key stops | 0.5 KB |
| RAIN | eight raindrops falling at their own speeds into a pond, with splashes, drips and a tally | any key stops | 0.7 KB |
| CHIMES | eight tubular chimes in a C major scale: an original phrase first (each chime lights in inverse video), then the keys play them (`BEEP`) | 1-8 play, Q stops | 0.6 KB |

All five run on a **stock 3K Ace** with no RAM pack (and with one), on the
**stock ROM** and on **SYNTON** (the 8 KB clean-room ROM), from the same
tape.  Each waits for ENTER to be let go before it starts, so the key that
started it does not stop it.

## On the tape

`build/demos/demos.tap` (and `.tzx`) holds the five dictionaries in the
order above.  Each was compiled on a fresh Ace and saved on its own, so
they all load at the same address: load one, run it, then load the next
in its place.

```
LOAD SPIRO          (the Ace skips the files before it)
SPIRO
```

## Building and testing

```
python3 demos/build_demos.py resources/ROM/ace.rom   # compile + SAVE
python3 demos/play_demos.py [rom.bin]      # acceptance run (default SYNTON)
python3 games/devrun.py <rom.bin> demos/rain.fth --ram 0 --entry RAIN \
        --script "wait 100; shot"           # development loop
```

`build_demos.py` needs the stock ROM (md5
`db6efdfd82cebdfbb493d85b1a5efc3c`, kept at `resources/ROM/ace.rom`) and refuses a demo
over 800 bytes, so each keeps room on a 3K Ace.  `play_demos.py` is
ROM-independent: for each demo it LOADs from the tape on a cold 3K Ace,
runs it, checks its text and glyphs and that it keeps moving (QUILT: that
character RAM changes while the screen cells do not; CHIMES: that a chime
lights during the phrase and on key 5), stops it and checks Forth answers
again.  The demos are also in the M6 relocation audit and the screen
conformance check (`docs/synthetic-rom/conformance.md`).
