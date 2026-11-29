# External software corpus

The project's original nine tapes are a small sample of the Jupiter Ace
software archive.  For development we additionally use the software index at
`jupiter-ace.co.uk`:

- `software_index*.html` (A–B, C–D, E–F, I–J, K–L, M–N, magazines)
- `prog_ace-forth-cross-compiler.html`
- `index_program_listings.html`

The archive is **not committed** (commercial tape images).  `tools/fetch_corpus.py`
crawls those pages and downloads the ZIPs into `../jupiter_ace-corpus/`
(configurable with `--dest`).

## What was downloaded (2026-11-29)

- 123 ZIPs, about 6 MB.
- 278 unique tapes: 150 `.tap`, 128 `.tzx` (100 TZX have a TAP twin;
  28 are TZX-only).
- 169 `.tap` dictionary files after expanding the ZIPs; 47 MB extracted.

## Audit

`probes/synthetic-rom/corpus_audit.py` loads every dictionary file on
SYNTON, walks it, and reports:

- load failures,
- header code values that are not ours,
- thread cells still holding stock code-field addresses (unrelocated),
- thread cells in the stock ROM range that are not in the relocation table
  (unknown stock words; inline literals are skipped, so these are calls).

```
python3 tools/fetch_corpus.py
python3 probes/synthetic-rom/corpus_audit.py ../jupiter_ace-corpus/catalog.json
```

## Results

| Run | Loads | Unknown headers | Unknown cells | Unrelocated |
| --- | --- | ---: | ---: | ---: |
| Before this pass | 128/169 | 53 | 208 | 0 |
| After the 8 KB pass | 128/169 | **8** | **180** | 0 |
| SYNTON+ 16 KB | 128/169 | **8** | **145** | 0 |

The 16 KB audit uses the banked image and its own tables:

```
python3 probes/synthetic-rom/corpus_audit.py \
    ../jupiter_ace-corpus/catalog.json \
    --rom build/synthetic-16k.rom --map build/synthetic-16k.sym \
    --fixups src/fixups16.asm
```

The extra words (`0>`, `VIS`, `IN`, `OUT`, `DNEGATE`, `I'`, `ASCII`,
`RETYPE`) removed 35 unknown cells.  The remaining named gaps are floating
point (`F*`/`F/`, `INT`/`UFLOAT`), `BSAVE`/`BLOAD`, and the compiler code
value `$1108`; the eight unknown headers are dictionaries whose newest word
is a `DOES>` stub (the single-word stock/ours test in FIX_DICT) plus
`2literal`.

The 41 load failures are largely tape-side: sampled failures (`AlienDefender`,
`Chess`, …) also fail on the stock ROM with `ERROR 10`, i.e. they are not
dictionary images our/its `LOAD` accepts.  They may need `BLOAD`, a TZX-only
form, or they are damaged conversions.

### Fixed in this pass

- **Constant dictionaries were not relocated.**  The newest word can be a
  constant (`$0FF5`); FIX_DICT's hard-coded stock-code whitelist did not
  recognise it, so the whole dictionary was treated as ours and no headers
  were rewritten.  FIX_DICT now calls `CODE_LOOKUP`, covering every code
  value in `CODE_TAB`.  This fixed 45 of the 53 unknown headers.
- Added stock mappings for `PAD` (`$0499` → `$2701`), `WORD` (`$05AB`),
  `PLOT` (`$0B4A`) and `SAVE` (`$1934`).
- **Hangman now loads and runs**: `LOAD hangman` → `GO` → `word?`.

### Remaining gaps

- Unknown named words still used by the corpus: `0>` (`$0C3A`), `VIS`
  (`$0818`), `ASCII` (`$1028`), `RETYPE` (`$0578`), `IN` (`$0BEB`), `OUT`
  (`$0BFD`), `DNEGATE` (`$0DBA`), `I'` (`$12F7`), `F*`/`F/` (`$1C4B`/`$1C7B`),
  `BSAVE`/`BLOAD` (`$1944`/`$1954`), `INT`/`UFLOAT`/`FNEGATE`.
- Eight unknown headers remain in dictionaries whose newest word is a
  `DOES>` stub (the code field is a RAM address, so FIX_DICT's single
  newest-word test still classifies them as ours).  A multi-word
  stock/ours test is needed.
- `$1108` (compiler/immediate code value, `2literal`) is not mapped.
- TZX-only programs need a TZX reader (standard data blocks first).
- The 8K image is full, so the remaining words need the planned banked 16K
  variant (see `synton-plus.md`).
