# fig-Forth reference material — provenance and licence

Fetched 2026-11-28 for the Synthetic ROM (SYNTON) sub-project as the clean-room
kernel seed, per the research dossier (dossier.md section 1 and section 8).

## Files

- `8080-fig-forth.asm` — **FIG-FORTH Release 1.1 for the 8080** (kernel seed).
  Implementation by John Cassady for the Forth Implementation Team (FIT), March
  1979; modified for CP/M by Kim Harris, FIT librarian, Sept 1979. Carries its own
  notice: "ALL PUBLICATIONS OF THE FORTH INTEREST GROUP ARE PUBLIC DOMAIN. THEY
  MAY BE FURTHER DISTRIBUTED BY THE INCLUSION OF THIS CREDIT NOTICE" (the notice
  is retained verbatim at the top of the file). **Public domain** with
  attribution requirement. Retrieved from a public gist transcription
  (tschak909/8080-fig-forth.asm) of the installation-manual listing; canonical
  PDF at https://www.forth.org/fig-forth/fig-forth_8080_ver_11.pdf
- `FIGINST.TXT` — **fig-FORTH Installation Manual** (William Ragsdale, FORTH
  INTEREST GROUP, 1980), text transcription from the dimitrit/figforth repo.
  A FIG publication: same public-domain-with-credit terms as above.
- `figforth-z80.asm` + `dimitrit-figforth-README.md` — a modern **Z80 port of
  fig-Forth** (github.com/dimitrit/figforth, commit 10c9dd1, Aug 2023). Its repo
  is GPL-licensed; included here as reference reading only, NOT as clean-room
  seed. Do not copy code from figforth-z80.asm into the synthetic ROM unless we
  decide to GPL our ROM; study it for Z80 NEXT/inner-interpreter idioms only.
  Its README credits C. H. Ting, "Systems Guide to figForth" (3rd ed. 2013) and
  the Ragsdale installation manual.

## Clean-room usage rules (binding for this project)

1. The 8080 listing and installation manual are the SEED and SPEC: implement our
   own Z80 code from the Forth semantics they define; never transliterate the
   Ace ROM listing (monsonite/jupiter-ace.co.uk) — that is an address map only.
2. Keep the FIG credit notice in any file derived from FIG material.
3. The dimitrit GPL port is reference-only (see above).
4. At M8, choose the ROM's own licence (dossier section 6, item TBD).
