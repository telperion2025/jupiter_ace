# Synthetic ROM — Research Dossier

Compiled 2026-11-28 from public web sources (see sources.md), the repo's own
empirical hardware laws, and the established resources/jupiter-ace.md archive.
Confidence marks: [C] confirmed (primary/agrees with our emulator work), [S]
secondary/single-source, [TBD] open.

## 1. Kernel identity and lineage

- The Ace's Forth is **based mostly on Forth-79**, with differences: it adds syntax
  checking to control structures and definer constructions, adds BASIC-like sound/
  video/tape words (BEEP, PLOT, SAVE...), and omits less-used Forth words.
  [S: Wikipedia, Jupiter Ace article]
- The Forth Interest Group published **fig-Forth**: an installation manual plus
  public assembly-language model implementations for 8080/8086/6502/6809/68000; the
  8080 listing runs on Z80 machines. Linking fig-Forth to a host OS requires five
  machine-dependent primitives. A contemporary reviewer noted "the combination of
  Ace and Forth-79... doesn't come anywhere near ZX Basic for number crunching",
  and that the Ace ROM could be dumped to a Spectrum and disassembled there.
  [S: Personal Computer News, 1983-04-08 (rehosted on jupiter-ace.co.uk)]
- Design consequence [our inference]: fig-Forth 8080 source is a legitimate
  clean-room SEED for our kernel design (its provenance is the 1979 FIG public
  distribution), PROVIDED we implement our own Z80 code and our own Ace-specific
  outer layer, and do not transliterate the Ace ROM listing. The annotated listing
  (jupiter-ace.co.uk / monsonite) is used only as an address map, never as source.
  [Resolved: the 8080 source and installation manual are in
  `docs/synthetic-rom/resources/fig-forth/`; the FIG public-domain credit
  terms are recorded in `PROVENANCE.md`.]

## 2. ROM structure facts (for our design decisions)

From the Geoff Wearmouth disassembly (dZ80 1.50, 2002, hosted by
jupiter-ace.co.uk) [S, cross-checkable against our md5-verified ROM bytes [C]]:

- **RST vector map** at the bottom of ROM, at fixed addresses:
  - $0000 START restart: `DI; LD HL,$3C00; LD A,$FC` then a **RAM-probe loop** —
    walks 1 KB segments upward writing/testing A until RAM ends, and stores the
    result in RAMTOP at $3C18; SP is set from it. The stock machine therefore
    **auto-detects RAM packs at cold boot** rather than trusting a fixed size.
  - $0008 PRINT restart (tests FLAGS bit 3 for print destination).
  - $0010 push-DE / $0018 pop-DE restarts operating via sysvar SPARE at $3C3B.
  - $0020 ERROR restart: pops HL, stores ERR_NO at $3C3D.
  - $0038 interrupt restart: `JP $013A` (matches our emulator's IM1 law [C]).
- RAM copy of system variables' initial state is taken from ROM at $010D on boot.
- The dictionary in ROM is threaded with headerless "internal words" mixed with
  named words; first word of user RAM is "FORTH" which links back into the ROM
  dictionary. The 254-byte PAD is fixed in RAM at a constant location (on most
  Forths PAD floats; on the Ace it does not). [S: tablix-hosted Wearmouth-style
  listing annotations; our own tape-header work confirms CURRENT/CONTEXT/VOCLNK
  sysvar layout [C]]
- Design decision for the synthetic ROM [our inference]: our ROM does NOT need to
  copy this RST layout for T1. But the $20 error and $38 interrupt vectors are
  referenced by loaded tapes potentially via CALL — the M0 contract extractor must
  also collect CALL/JR targets into the $00-$38 restart block and the low ROM
  area, not just dictionary code fields.

## 3. The M0 contract-extraction method (risk-checked)

- Our key design claim — saved dictionaries reference ROM words by inline
  code-field addresses — is confirmed by the structure of the ROM dictionary and
  the tape header (start 15441 / $3C51 with CURRENT, CONTEXT, VOCLNK, STKBOT
  saved in the 25-byte header [C, our S4 session]). No name resolution occurs at
  LOAD. [C]
- Risk items for the extractor:
  - CODE words inside loaded tapes may `CALL` ROM routines directly, and may
    contain inline data that mimics ROM addresses (false positives) — scan
    conservatively, flag manual review. [TBD]
  - Tapes may reference ROM DATA: the ROM-resident font at $1D7A-$1FFB [C, our
    S0 archive] is a plausible target for code doing glyph maths. [TBD]
  - Header start value $3C51 (stock) vs our header layout at M5: any synthetic
    ROM keeping the same sysvar block layout ($3C00-$3C3F) reduces contract
    pressure; games hardcode sysvar addresses. **Recommendation: keep the
    stock sysvar block layout verbatim in T2 mode** (they are addresses, not
    code; laying out our own variables at the same addresses is not copying
    expression). [our inference, legal note TBD]

## 4. Toolchain options (M1)

- **In-repo Python assembler** (spec choice): prior art exists —
  - pyz80 (simonowen/pyz80): GPL Z80 cross-assembler in Python 3.8+,
    command-line; GPL licence makes wholesale inclusion awkward in our repo;
    use as behaviour reference only. [S]
  - SkoolKit: Python suite for annotated disassembly of Z80 binaries and
    can re-assemble to binary via external assemblers (sjasmplus, pasmo,
    z80asm...). Its z80.py opcode tables are a good cross-check for our
    assembler's encoding tables. [S]
  - Our own z80/core.py decode tables are the obvious symmetric seed for an
    encoder (same instruction metadata, inverted direction). [C, in-repo]
- External alternative if we relax "no external toolchain": sjasmplus or pasmo.
  Decided at M1: the in-repo assembler (`tools/asm.py`) was written instead.

## 5. Hardware flashing path (M8 / real hardware)

- Grant Searle's Ace hardware page documents a full re-engineered Ace
  (circuit diagram, PCB, parts list) and states the stock machine can be
  converted between ROM types; his own build uses a **single 8K ROM where the
  original used two 4K ROMs**, and the page documents a **small PCB
  modification for using 2732 EPROMs instead of the manufacturer-supplied
  ROMs**. So real-hardware flashing of a synthetic ROM is a known-modifiable
  path: original = 2x 4K ROM sockets (our 8K image split 0x0000-0x0FFF /
  0x1000-0x1FFF), or Searle-style single 8K (2764-class EPROM) after his
  modification. [S: searle.x10host.com]
- Consequence for the build: emit both a single 8K image (emulator + modified
  hardware) and a 2x4K split (stock sockets). [our inference]

## 6. Licensing / clean-room posture

- ROM distribution for emulators was cleared in 1998 by Boldfield (then brand
  owner) per the jupiter-ace.co.uk roms page [C, our S0 archive]; the brand
  was later sold to Andrews UK Limited (2015) [S: Wikipedia]. The 1998
  clearance predates the brand sale; **not legal advice, but the safest posture
  remains what the spec already sets: a from-scratch ROM with no copied code,
  released under our own licence.** [our inference]
- Clean-room discipline (spec section 6) is consistent with precedent practice
  in the retro community (functional reimplementation at fixed addresses, e.g.
  BIOS-compat projects). No claim of affiliation with the Jupiter Ace brand;
  do not use the name in a distributed binary's marketing.  [Resolved at M8:
  MIT — see `LICENSE`.]

## 7. What we did NOT find (negative results worth recording)

- No existing public "synthetic ROM" or replacement-ROM project for the Jupiter
  Ace was found: no clean-room reimplementation, no enhanced Forth ROM, no
  third-party ROM clones. Our sub-project would be first of its kind. [S: web
  sweep 2026-11-28]
- No public source-code release of the original ROM (assemblers of the listing
  are all disassembly-derived). [S]

## 8. Per-milestone reading list

- M0: monsonite/Jupiter-ACE annotated listing (address map); our tape laws [C].
- M1: our z80/core.py tables [C]; skoolkit z80.py opcode encodings [S].
- M2: Wearmouth disassembly boot sequence (section 2 above) for behavioural
  parity targets; our S1 memory-map laws [C].
- M3: fig-Forth 8080 installation manual + model source (public 1979 FIG
  distribution) [TBD obtain]; Forth-79 standard; Vickers Ace Forth book
  (already curated in resources/ [C]).
- M4: our S2/S5 frontend + speaker/BEEP laws [C].
- M5: our S4 tape law [C].
- M6/M7: our 43-stock-ROM SVG screenshots as oracles [C].
- M8: Grant Searle hardware page (ROM socket options) [S].

## 9. Open research questions

1. Does any preserved tape CALL the RST vectors or low-ROM utilities directly?
   (M0 audit mode will answer empirically.)
2. fig-Forth 8080 distribution: locate a canonical copy + terms; add to
   resources as kernel seed.
3. Are there Ace ROM variants (Ace 4000 / later issue ROMs) with different
   addresses? The contract must be pinned to the STANDARD ROM our tapes were
   saved against (md5 db6efdfd82cebdfbb493d85b1a5efc3c [C]).
4. Sysvar-block layout: adopt stock addresses wholesale in T2 (recommended,
   section 3) — confirm at M0 audit.
5. Does the $3C00 RAM probe matter for RAM-pack users (stock auto-detects)?
   Our synthetic boot should replicate the probe for hardware parity. [S]
