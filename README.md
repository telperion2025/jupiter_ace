# Jupiter Ace emulator

[![CI](https://github.com/telperion2025/jupiter_ace/actions/workflows/ci.yml/badge.svg)](https://github.com/telperion2025/jupiter_ace/actions/workflows/ci.yml)

A from-scratch emulator of the Jupiter Ace (Jupiter Cantab, 1982) in
Python, with **SYNTON**, a clean-room replacement ROM that runs Ace Forth
and the Ace's own tapes. Everything the emulator needs is in this
repository and is original MIT-licensed work: you don't need the original
ROM or any period software to use it.

It emulates the standard machine: a Z80A at 3.25 MHz, 3 KB of RAM with its
mirrors, RAM packs of 16, 32 or 48 KB, the 32×24 display with redefinable
characters, the 40-key keyboard, the buzzer and the 1500-baud cassette.

## Quick start

You need Python 3 (CI uses 3.12). The core and the tkinter window use only the
standard library.

```
git clone https://github.com/telperion2025/jupiter_ace.git
cd jupiter_ace
python3 -m ace.tkfrontend
```

You get the Ace's Forth prompt (SYNTON with a 32 KB RAM pack). Type
`2 3 + .` and press Return.

**To play something**, choose **Programs → Program library…** (Ctrl+L, or
Cmd+L on a Mac). It lists every game, demo and tool on the bundled tapes
with its keys; **Load and run** fits the RAM pack it needs, resets the Ace
and types `LOAD` and `RUN` for you. The tape runs at full speed while it
loads (**Tape → Fast loading**).

Other conveniences:

- **Edit → Paste** (Ctrl+V) types the clipboard into the Ace a line at a
  time, waiting for each line to compile; **Edit → Type text…** opens a box
  to type Forth into. Press any key to stop.
- **Help → Getting started** and **Help → Keyboard** explain the rest. The
  host keys map onto the Ace's: Backspace deletes, the arrows move the
  cursor, Escape is BREAK.
- The window remembers its scale, RAM pack, ROM and recent tapes
  (**Tape → Recent tapes**). A ROM or `--ram`/`--scale` on the command line
  wins, e.g. `python3 -m ace.tkfrontend resources/ROM/ace.rom --ram 16`.

To load a tape by hand, choose **Tape → Insert tape…** (Ctrl+O), pick a
`.tap` file, then type `LOAD` and the program's name at the prompt. The
line under the screen says what is on the tape. It plays by itself when
the Ace starts listening, and stops when the Ace stops, keeping its place.

| Tape | Machine | Then type |
| --- | --- | --- |
| `build/demos/demos.tap` | any | `LOAD BASES`, then `BASES` (also SPIRO, QUILT, RAIN, CHIMES) |
| `build/games/coils.tap` (and 29 more) | 16K pack | `LOAD CARD`, `CARD`, `FORGET CARD`, `LOAD COILS`, `RUN` |
| `build/rogace.tap` | 16K pack | `LOAD ROGACE`, then `ROGACE` |
| `build/diagnostics.tap` | 16K pack | `LOAD DIAG`, then `DIAG` |
| `build/farhaul.tap` | 32K pack | `LOAD FARHAUL`, then `FARHAUL` (space trading, see [`farhaul/`](farhaul/README.md)) |
| `build/fhspike.tap` | 16K pack | `LOAD FHSPIKE`, then `FHSPIKE` (Farhaul engine test, see [`farhaul/`](farhaul/README.md)) |

The games are described in [`games/README.md`](games/README.md) and the
demos in [`demos/README.md`](demos/README.md).

There is also a pygame window (`python3 -m ace.frontend build/synthetic.rom`,
which needs `pip install pygame`) and a headless runner:

```
python3 scripts/run_headless.py build/synthetic.rom --frames 120 --screen
```

## Mac app

`JupiterAce.app` wraps the tkinter window for macOS, with SYNTON, a 32 KB
RAM pack, SYNTON+ and the in-house tapes bundled, so a double-click boots to the
Forth prompt; **Tape → Insert tape…** and **File → Open ROM…** open in
the bundled folder, so SYNTON+ is one menu away (the window now accepts
16 KB images too). The zip also has the ROMs and tapes in plain folders. CI
builds it for Intel and Apple silicon Macs
([`.github/workflows/macos-app.yml`](.github/workflows/macos-app.yml)):
download `JupiterAce-macOS-x86_64` or `-arm64` from the workflow run's
artifacts. To build it yourself on a Mac:

```
python3 -m pip install -r macos/requirements.txt
sh macos/build_app.sh        # dist/JupiterAce.app and a zip
```

CI also drives the real window, in the built app and under Xvfb
(`--gui-check`, see [`macos/gui_check.py`](macos/gui_check.py)): reset,
Open ROM for SYNTON and SYNTON+, typing through the key bindings, and
`LOAD FARHAUL` from the Tape menu. The app isn't signed with an Apple developer certificate, so the first
time right-click it and choose **Open**. See
[`macos/README-mac.txt`](macos/README-mac.txt). The icon is drawn from
SYNTON's own font by `macos/make_icon.py`.

## Tests

```
python3 -m unittest discover -s tests
```

The suite takes a few minutes, mostly for the ROGACE game and its tape
runs. CI also rebuilds both ROM images and checks their fingerprints,
compares SYNTON's screens with the stock ROM's, plays every game and demo
tape on SYNTON and audits tape relocation. See
[`.github/workflows/ci.yml`](.github/workflows/ci.yml).

## Building

The ROM images and tapes in `build/` are committed, so you only need to
rebuild them when you change their sources.

```
python3 tools/make_dict.py && python3 tools/make_fixups.py
python3 tools/build_rom.py src/rom.asm --out build/synthetic.rom \
        --size 8192 --pad --pins src/pins.asm \
        --pinmap build/synthetic.pins --map build/synthetic.map \
        --lst build/synthetic.lst --sym build/synthetic.sym \
        --split --check                  # 8 KB SYNTON
python3 tools/build_16k.py               # 16 KB banked SYNTON+
python3 tools/build_rogace_tape.py       # build/rogace.tap and .tzx
python3 games/build_games.py resources/ROM/ace.rom   # game tapes
python3 demos/build_demos.py resources/ROM/ace.rom   # demo tape
```

The game, demo and DIAG tapes are compiled by the stock ROM's own Forth,
so that they are exactly what a real Ace would save. Release fingerprints
and the release procedure are in [`RELEASING.md`](RELEASING.md).

## What's where

| Path | Contents |
| --- | --- |
| `ace/` | the machine: memory map, video, tape, audio, frontends |
| `z80/` | the Z80 core |
| `src/` | SYNTON and SYNTON+ assembly sources |
| `tools/` | Z80 assembler, ROM and tape builders, generators |
| `build/` | committed ROM images, symbol files and tapes |
| `games/`, `demos/` | in-house Forth games and demos, with build and play scripts |
| `rog/` | ROGACE, a Rogue-like in Z80 machine code |
| `tests/` | unit and integration tests |
| `probes/` | conformance, relocation and corpus audits, DIAG and the Forth probes |
| `macos/` | the Mac app: entry point, build script, icon |
| `scripts/` | headless runner, stage 5 acceptance and screenshot generators |
| `screenshots/` | SVG reference captures used by the conformance checks |
| `docs/` | design spec, SYNTON docs and the [development history](docs/history.md) |
| `resources/` | reference sources, plus period material (see below) |

The ROM images in `build/`:

- `synthetic.rom`: SYNTON, 8 KB, a drop-in for the stock ROM
  (`synthetic-a.rom` and `synthetic-b.rom` are its halves for the two 4 KB sockets);
- `synthetic-16k.rom`: SYNTON+, 16 KB banked, adding a monitor, floating
  point, `BSAVE`/`BLOAD` and TZX support;
- `synthetic-dev.rom` and `synthetic-16k-dev.rom`: development images with
  editor and monitor work in progress. They are not release images.

To burn SYNTON to EPROM, see
[`docs/synthetic-rom/hardware.md`](docs/synthetic-rom/hardware.md). The
design spec is [`docs/jupiter-ace/design-spec.md`](docs/jupiter-ace/design-spec.md)
and the SYNTON documents are in [`docs/synthetic-rom/`](docs/synthetic-rom/).

## Period material

The original Ace ROM (`resources/ROM/ace.rom`), a few period tapes in
`resources/` and screenshots of them are kept **for historical accuracy
only**. The emulator doesn't need them. They are used as a reference: the
stock ROM is the behavioural oracle SYNTON is checked against, and it
compiles the in-house tapes. Rights holders can ask for their removal; see
[`resources/NOTICE.md`](resources/NOTICE.md).

This is the development repository. A public release is exported from it,
and the `v1.x` tags here are development milestones, not releases
(see [`RELEASING.md`](RELEASING.md)).

## Licence

MIT, see [`LICENSE`](LICENSE). The emulator, tools, SYNTON and the in-house
software are original work. The stock ROM and the period tapes and
screenshots are not covered by this licence. SYNTON is a functional
reimplementation at the addresses the preserved software expects, not a
copy of the original code. There is no affiliation with, or endorsement
by, the Jupiter Ace brand owner.
