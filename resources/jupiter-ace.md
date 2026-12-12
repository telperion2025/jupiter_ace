# Jupiter Ace — Curated Documentation Archive (Stage 0)

Curated source collection for the Jupiter Ace emulator, house pattern
(matching `resources/trs80-model-3.md`). Every entry is annotated with what
it is evidence **for** (spec §, TBD ledger item). Legal note: ROM images and
commercial tape images must be user-supplied (the small acceptance set
under `resources/` is a development fixture and is omitted from the public
release — see `RELEASING.md`); this archive links to
documentation, freely-published technical material, and archives that host
preservation copies.

---

## 1. Official manuals and handbooks

* **Jupiter Ace Users Manual (1982, Jupiter Cantab)** — Internet Archive scan + full text:
  [download page](https://archive.org/details/Jupiter_Ace_Users_Manual_1982_Jupiter_Cantab),
  [full text](https://archive.org/stream/Jupiter_Ace_Users_Manual_1982_Jupiter_Cantab/Jupiter_Ace_Users_Manual_1982_Jupiter_Cantab_djvu.txt).
  Evidence for: FORTH vocabulary, screen/chunky-graphics words, cassette words (spec §1, §7).
* **Jupiter Ace 4000 Users Manual (1982)** — [Internet Archive](https://archive.org/details/Jupiter_Ace_4000_Users_Manual_1982_Jupiter_Cantab).
  The "4000" family book; useful for word-set variants.
* **Vickers, "Jupiter Ace 4000 Forth Programming"** —
  [Internet Archive full text](https://archive.org/stream/vickers_steven_jupiter_ace_4000_forth_programming/vickers_steven_jupiter_ace_4000_forth_programming_djvu.txt)
  and a mirrored [PDF](https://k1.spdns.de/Vintage/Sinclair/80/Jupiter%20Ace/Manual/Jupiter%20Ace%204000%20Forth%20Programming.pdf).
  Steve Vickers co-designed the Ace and wrote this; the deepest official
  description of Ace Forth semantics (spec §1, acceptance target 1).
* **Manuals index** — both the [resource-site PDF page](http://jupiter-ace.co.uk/usermanual.html)
  and the [mother archive](https://archive.org/details/jupiteracemanuals).

## 2. ROM listings and disassembly

* **Jupiter Ace Resource Site ROM listing** — [ROM listing page](https://www.jupiter-ace.co.uk/romlisting.html) (full annotated Z80 + Forth source of the 8 KB ROM; linked from the main resource site at [jupiter-ace.co.uk](http://jupiter-ace.co.uk/)).
* **Tablix HTML ROM listing** — [tablix.org/~avian/spectrum/rom/ace.htm](https://www.tablix.org/~avian/spectrum/rom/ace.htm)
  ("Assembly Listing of the Operating System of the Jupiter ACE").
* **k1.spdns.de mirror** — [ROM.txt](https://k1.spdns.de/Vintage/Sinclair/80/Jupiter%20Ace/ROMs/ROM.txt)
  and [memory.txt](https://k1.spdns.de/Vintage/Sinclair/80/Jupiter%20Ace/ROMs/memory.txt).
* Evidence for: settle TBDs #3 (keyboard matrix/ports), #4 (buzzer port),
  #5 (cassette block sequence), #6 (interrupt usage), #7 (font-copy routine),
  #8 (ROM fingerprint to md5 from a canonical dump). Also later:
  Ace Emulator resources at [jupiteraceemulator.com/resources](https://jupiteraceemulator.com/resources).

## 3. Hardware: schematics, reconstructions, port behaviour

* **Grant Searle's Jupiter Ace hardware page** —
  [searle.x10host.com/JupiterAce/JupiterAce.html](http://searle.x10host.com/JupiterAce/JupiterAce.html)
  (mirrors: [hostei copy](http://searle.hostei.com/grant/JupiterAce/JupiterAce.html),
  [k1.spdns "Howto" mirror](https://k1.spdns.de/Vintage/Sinclair/80/Jupiter%20Ace/Build%20your%20own/%22Howto%22%20by%20Grant%20Searle.html),
  [GitHub repo copy](https://github.com/GrantMeStrength/retro/blob/gh-pages/Ace/index.md)).
  Builds a working Ace from discrete parts; the practical reference for the
  keyboard matrix and buzzer drive. TBDs #3/#4.
* **Bodo Wenzel's re-engineered Jupiter Ace** —
  [bodo4all.fortunecity.ws/zx/jupiter.html](https://bodo4all.fortunecity.ws/zx/jupiter.html).
  Full reconstruction with redrawn schematics and timing analysis; the best
  modern source for the partial-decoding echo law (TBD #1) and video timing
  (TBD #9).
* **k1.spdns.de mirrors** — [circuit diagrams](https://k1.spdns.de/Vintage/Sinclair/80/Jupiter%20Ace/Circuit%20Diagrams/)
  and [build-your-own](https://k1.spdns.de/Vintage/Sinclair/80/Jupiter%20Ace/Build%20your%20own/)
  folders.
* **Paul Robson's Jupiter Ace FAQ (1997)** —
  [k1.spdns.de mirror](https://k1.spdns.de/Vintage/Sinclair/80/Jupiter%20Ace/Jupiter%20Ace%20FAQ%2011'97%20[Paul%20Robson].html).
  3 KB RAM breakdown (1 KB user program RAM), Program memory 0x3C00–0xFFFF,
  tape format "almost identical to the Sinclair Spectrum".
* **Wikipedia** — [Jupiter Ace](https://en.wikipedia.org/wiki/Jupiter_Ace),
  and the emulator-maintainer page [jupiteraceemulator.com/system-architecture](https://jupiteraceemulator.com/system-architecture).
  Evidence for: spec §2–§4 baseline (Z80A 3.25 MHz, no ULA, TTL video path,
  mirror map).

## 4. Memory map and system variables

* **Jupiter Ace Resource Site memory map** —
  [doc_memorymap.html](https://www.jupiter-ace.co.uk/doc_memorymap.html)
  (alt mirror path [prog_memorymap.html](https://jupiter-ace.co.uk/prog_memorymap.html)).
  Confirms TBD #1 substantially:
  - Top 1 KB (system variables 64 bytes at 0x3C00, dictionary growing up,
    12-byte safety gap, ascending data stack, descending return stack,
    ramtop) echoed at **0x3800 (1st), 0x3400 (2nd), 0x3000 (3rd)** — exact
    positions of the four 1 KB windows, matching the emulator's alias law.
  - Video RAM proper is the 0x2400-0x27FF window (768-byte screen map at
    0x2400-0x26FF, 254-byte pad RAM above, address 0x2700 reads as 0);
    the 0x2000-0x23FF window is the "fast access for CPU" echo. Same
    relationship for char RAM (0x2C00 vs 0x2800).
  - **Character set RAM is write-only from the CPU**; readable glyph data
    lives in the ROM font table (space at 0x1D7A, © at 0x1FFB).
    Refinement TODO for `ace/memory.py`: char-store reads should return
    ROM font bytes (or open-bus behaviour to be decided via Searle/Wenzel),
    not the write-only store contents.
* **System variables table** (CURRENT 0x3C31, CONTEXT 0x3C33, VOCLNK 0x3C35,
  STKBOT 0x3C37) — from the tape-format page, same site (see §5).

## 5. Cassette format and audio details

* **ACE tape format** — [jupiter-ace.co.uk/doc_AceTapeFormat.html](http://www.jupiter-ace.co.uk/doc_AceTapeFormat.html).
  25-byte header layout (dictionary vs raw-bytes file types, filename,
  length, start address 15441 for dictionaries, CURRENT/CONTEXT/VOCLNK/
  STKBOT system-variable values), plus measured tone behaviour: saving
  tone driven by ROM OUTs to **port 0x8FE (high) / 0xFE (low)**, INs have
  no effect, tone-shape decay measurements from real samples. Settles the
  data side of TBD #5 and the OUT side of TBD #4.
* **TAP file format FAQ** — [jupiter-ace.co.uk FAQ](https://www.jupiter-ace.co.uk/faq_ace_tap_format.html);
  **ACE snapshot format FAQ** — [zxsp file-format doc](https://k1.spdns.de/Develop/Projects/zxsp/Info/File%20Formats/ACE%20snapshot%20file%20format_.html)
  (useful when designing our own snapshot/snapshot-loader interop, Stage 7).
* Robson FAQ (§3 above) for the "near-Spectrum tape" claim.

## 6. Emulator references (conformance and behaviour checks; not wrappers)

House doctrine: our emulator is written from scratch; these are references
for golden behaviour and format interop, nothing else.

* **xAce** — [lawrencewoodman/xAce](https://github.com/lawrencewoodman/xAce)
  (site: [lawrencewoodman.github.io/xAce](https://lawrencewoodman.github.io/xAce/),
  original by [epatel/xAce](https://github.com/epatel/xAce)).
* **CanAce** — [lawrencewoodman/CanAce](https://github.com/lawrencewoodman/CanAce).
* **iACE (iOS)** — [epatel/iACE](https://github.com/epatel/iACE).
* **ace-st (Atari ST, 68000 asm)** — [kimchipenguin/ace-st](https://github.com/kimchipenguin/ace-st).
* **zxsp (Mac)** — file-format docs in §5; its Ace support informs conformance tests.

## 7. Software archives (acceptance-target material, user-supplied)

* **TOSEC set** — [Internet Archive: Jupiter_Cantab_Jupiter_Ace TOSEC 2012-04-23](http://archive.org/download/Jupiter_Cantab_Jupiter_Ace_TOSEC_2012_04_23/Jupiter_Cantab_Jupiter_Ace_TOSEC_2012_04_23.zip/)
  (tape images; legally user-supplied like ROMs.  The development tree keeps
  a small acceptance fixture set under `resources/`; the public release
  omits it).
* **Jupiter Ace Resource Site software indexes** —
  [A–B](http://www.jupiter-ace.co.uk/software_index_a_b.html),
  [A–C mirror](https://jupiter-ace.co.uk/software_index_a_c.html).
* **emulator-maintained archive** — [jupiterace.uk/archive](https://jupiterace.uk/archive/)
  and [jupiteraceemulator.com/resources](https://jupiteraceemulator.com/resources).
* **Boldfield bumper utilities manual** — [PDF](https://k1.spdns.de/Vintage/Sinclair/Software/Jupiter%20Ace%20Software/Utilities%20(Boldfield)/Manual%20[jupiter-ace.co.uk].pdf)

## 8. Magazines, fanzines and historical material

* **ACE User Magazine (fanzine) scans** — [Internet Archive collection](https://archive.org/details/aceusermagazine)
  and the resource-site [fanzines page](https://www.jupiter-ace.co.uk/aceusers.html).
* **Jupiter Ace Users Group Introduction (1984, Remsoft)** — [Internet Archive](https://archive.org/details/Jupiter_Ace_Users_Group_Introduction_1984_Remsoft_GB).
* **Boldfield Dis-Assembler manual text** — [Internet Archive](https://ia801905.us.archive.org/0/items/Jupiter_Ace_Dis-Assembler_1982_Boldfield/Jupiter_Ace_Dis-Assembler_1982_Boldfield_djvu.txt).
* **General history** — [Wikipedia: Jupiter Ace](https://en.wikipedia.org/wiki/Jupiter_Ace)
  (Jupiter Cantab story, Altwasser/Vickers, ~5,000 units, Boldfield, Andrews UK 2015);
  [Wikipedia: Jupiter Cantab](https://en.wikipedia.org/wiki/Jupiter_Cantab).

## 9. Cross-reference into the design spec

| TBD ledger item | Primary sources to close it |
| --- | --- |
| #1 echo/alias law | §4 memory map (echoes 0x3800/0x3400/0x3000 confirmed); Bodo Wenzel for decoder detail; write-only char RAM caveat |
| #2 stall/video-priority model | **Resolved 2026-12** from the Wenzel/nocash schematic (/WAIT gate Z19C/Z26A, counter chain) plus the ETI 1984 colour-board article; EightyOne does not model it |
| #3 keyboard matrix/ports | Grant Searle hardware page; ROM listing keyboard routine |
| #4 buzzer + tape tone ports | §5 tape page (OUT 0x8FE/0xFE confirmed); Searle page; ROM BEEP routine |
| #5 cassette block sequence | §5 tape format page (header layout confirmed); ROM listing; compare Spectrum standard save |
| #6 interrupt dependence | ROM listing (search for EI/IM); period software |
| #7 char-RAM upper bytes / write-only behaviour | §4 memory map (write-only confirmed); ROM font-copy routine |
| #8 ROM md5 | md5 over a dump agreed against the ROM listing (tablix / resource-site) |
| #9 video timing/border | Bodo Wenzel; Searle; real-hardware captures |

House TODO filed from this trawl: `ace/memory.py` char-store reads must
return ROM font bytes (write-only store), and the 0x2000 window being the
CPU "fast access" echo vs 0x2400 the live window needs modelling if the
distinction ever affects timing tests.

## Hardware index (jupiter-ace.co.uk/ace_hardware.html) — additions 2026-11

- **"Modifying a 50 Hz Jupiter Ace to 60Hz" (Edwin Blink, July 2005)** — [C] video frame facts: 50 Hz TV frame = 312 lines, display drawn on the first 192, vertical sync after line 248; 60 Hz frame would be 262 lines, VSYNC at 223. Basis for ace/machine.py FRAME_LINES / DISPLAY_LINES / VSYNC_LINE / LINE_T.
- **Schematics** — ACE User Issue 3 drawing (CN version, PDF on the page) and the Bodo Wenzel / Martin Korth (nocash) redraw: the authoritative gate-level source for the still-open mirror-priority/stall question (ledger #2) and exact port decode; the priority logic and video counter chain are on the drawing. Read before Stage 6/7.
- **"Ports Pin-out Details" (Edwin Blink)** — edge-connector pin-out images; relevant when expansion-bus peripherals (ledger Stage 6) are modelled.
- **"Overclocking the Jupiter Ace" (Edwin Blink)** — CPU clock is tapped from the video counter chain (Z9/Z10 A/B counters); confirms CPU and video timing derive from one crystal. The schematic's counter reset (416 dots) makes it 312 x 208 T = 64896 T per frame (corrected 2026-12; the earlier 65000 T figure assumed exactly 50 Hz).
- **RAM packs** — Jupiter Cantab 16K/48K, Pace 16K + daughter board = 32K, Boldfield CTG 48K (modified ZX81 pack), plus home builds: confirms our ram_pack_kb 0/16/32/48 model; no pack schematics published (MIA), so no finer decode laws available.
- **ACE ROMs page** — both ROMs are TI TMS 2532 EPROMs (not 2732-compatible); nothing emulator-relevant beyond the md5 fingerprint.
