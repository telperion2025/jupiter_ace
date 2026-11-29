; SYNTON M6 physical pins (hybrid contract policy).
;
; Most of the stock contract is relocated at LOAD time (src/fixups.asm).  A
; contract address whose cell falls in free ROM can be pinned here instead:
; the two-byte code field lives at the stock address and points at our code.
; build_rom.py refuses a pin that overlaps any emitted byte, and
; tools/make_fixups.py omits pinned addresses from the relocation table.
;
; The M6 dictionary currently fills the ROM up to the font at $1C00, so the
; only named contract address above the dictionary, F+ at $1BB1, falls
; inside a word body.  The pin is therefore inactive; the mechanism is kept
; for a layout pass that reserves a hole at a word boundary.
;
; PIN $1BB1, P_FPLUS        ; F+
