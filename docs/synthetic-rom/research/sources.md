# Synthetic ROM — Research Sources

Compiled 2026-11-28. Credibility: 5/5 = primary/agrees with our verified emulator
work; lower = single secondary source.

| Source | Credibility | Last updated |
|---|---|---|
| [Jupiter Ace — Wikipedia](https://en.wikipedia.org/wiki/Jupiter_Ace) | 3/5 | - |
| [Jupiter Cantab — Wikipedia](https://en.wikipedia.org/wiki/Jupiter_Cantab) | 3/5 | - |
| [Forth (programming language) — Wikipedia](https://en.wikipedia.org/wiki/Forth_(programming_language)) | 3/5 | - |
| [Jupiter Ace ROM Listing (Geoff Wearmouth dZ80 disassembly) — jupiter-ace.co.uk](https://www.jupiter-ace.co.uk/romlisting.html) | 4/5 | 2002-11-02 |
| [Personal Computer News, Go FORTH Part 1 (1983-04-08), rehosted — jupiter-ace.co.uk](http://www.jupiter-ace.co.uk/Forth_general_PCN830408.html) | 3/5 | 1983 (scan) |
| [Assembly Listing of the Operating System of the Jupiter ACE — tablix.org](https://www.tablix.org/~avian/spectrum/rom/ace.htm) | 3/5 | 2002 (blocked to automated fetch; located via search snippet) |
| [Grant Searle's Jupiter Ace Hardware Page — searle.x10host.com](http://searle.x10host.com/JupiterAce/JupiterAce.html) | 4/5 | - |
| [pyz80 Z80 cross-assembler — github.com/simonowen/pyz80](https://github.com/simonowen/pyz80) | 4/5 | - |
| [SkoolKit — github.com/skoolkid/skoolkit](https://github.com/skoolkid/skoolkit) | 4/5 | - |
| [SkoolKit supported assemblers doc](https://skoolkid.github.io/skoolkit/assemblers.html) | 4/5 | - |

## Caveats

- The tablix listing page blocked automated reading; facts attributed to it come
  from its search-indexed snippet only.
- In-repo verified facts (tape law, keyboard matrix, RST $38 interrupt law,
  ROM md5, 25-byte header layout) are NOT re-sourced here; they carry [C] in the
  dossier and live in docs/jupiter-ace/ and resources/jupiter-ace.md.
- fig-Forth 8080 source and installation manual: obtained and kept in
  `docs/synthetic-rom/resources/fig-forth/` (public-domain FIG material with
  the credit notice); see `PROVENANCE.md` for the licence terms.
- No existing Jupiter Ace synthetic/replacement ROM project was found in a
  2026-11-28 web sweep (negative result, not a source).
