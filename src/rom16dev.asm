; SYNTON+ development bank 0: the release kernel plus dev-only words.
; The release image is built from rom16.asm and stays byte-identical;
; this entry point is only used by tools/build_16k.py --dev.
        SYNTON16 EQU 1
        SYNTON16_DEV EQU 1
        SYNTON_DEV EQU 1
        INCLUDE "rom.asm"
