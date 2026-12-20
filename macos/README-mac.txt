Jupiter Ace emulator for macOS
==============================

JupiterAce.app runs the Jupiter Ace emulator with SYNTON, the project's
own replacement ROM, and a 32 KB RAM pack. Double-click it and you get
the Ace's Forth prompt. Type  2 3 + .  and press Return.

First launch
------------
The app is not signed with an Apple developer certificate, so macOS
will refuse to open it the first time. Either:

  * right-click (or Control-click) JupiterAce.app, choose Open, then
    Open again in the dialog; or
  * in Terminal:  xattr -dr com.apple.quarantine "JupiterAce.app"

After that it opens normally. You can drag it into Applications.

ROMs
----
The app boots SYNTON (8 KB). The ROMs folder next to this file holds
the same image, synthetic.rom, and SYNTON+ (16 KB banked, with a
monitor, floating point, BSAVE/BLOAD and TZX support),
synthetic-16k.rom. Copies of both are inside the app too: File > Open
ROM... opens there, so you can switch to SYNTON+ without leaving the
app. Opening a ROM cold-resets the machine.

Playing a game
--------------
Programs > Program library... (Cmd+L) lists every game, demo and tool
on the bundled tapes, with its keys. Load and run fits the RAM pack it
needs, resets the Ace and types LOAD and RUN for you. Every program is
also one click away in the Programs menu.

Edit > Paste (Cmd+V) types the clipboard into the Ace a line at a time.
Help > Getting started and Help > Keyboard explain the rest. The app
remembers its scale, RAM pack, ROM and recent tapes.

Loading a tape
--------------
Tape > Insert tape... opens in the tapes bundled inside the app. The
same tapes are in the Tapes folder next to this file. Pick one, then
type LOAD and the program's name:

  demos.tap        LOAD BASES, then BASES (also SPIRO, QUILT, RAIN, CHIMES)
  games/*.tap      LOAD CARD, CARD, FORGET CARD, LOAD COILS, RUN  (and so on)
  rogace.tap       LOAD ROGACE, then ROGACE
  diagnostics.tap  LOAD DIAG, then DIAG
  farhaul.tap      LOAD FARHAUL, then FARHAUL
  fhspike.tap      LOAD FHSPIKE, then FHSPIKE

Keys: Backspace deletes, arrows move the cursor, Escape is BREAK.
Tape > Fast loading (on at first) runs the Ace flat out while a tape plays.
Machine > RAM pack changes the memory (applied on the next cold reset).

Everything here is original MIT-licensed work from
https://github.com/telperion2025/jupiter_ace
No original Jupiter Ace ROM or period software is included.
