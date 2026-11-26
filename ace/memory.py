"""Jupiter Ace memory controller (Stage 1).

Implements the partially-decoded 16 KB map of the standard machine, per
docs/jupiter-ace/design-spec.md §3:

    0x0000-0x1FFF  8 KB ROM (Ace Forth)                     [C]
    0x2000-0x23FF  Screen RAM, CPU-priority mirror          [C]
    0x2400-0x27FF  Screen RAM, video-priority mirror        [C]
    0x2800-0x2BFF  Character generator RAM, CPU-priority   [C]
    0x2C00-0x2FFF  Character RAM, video-priority mirror    [C]
    0x3000-0x3BBF  Echoes of the partial decoder            [S]
    0x3C00-0x3FFF  User RAM (1 KB canonical window)         [C]
    0x4000-0xFFFF  Expansion RAM (16K/32K/48K packs)        [C]

Design choices flagged against the spec's TBD ledger:

* Mirror model: each 1 KB physical store (screen, char) is addressed
  through TWO 1 KB windows (CPU-priority / video-priority).  Writes
  through either window hit the same bytes.  Accesses through the
  *video-priority* window (0x2400+ bit / 0x2C00+ bit, i.e. address bit
  10 set) are counted in `video_priority_hits` and may be charged a
  stall penalty by the machine (TBD #2); CPU-priority accesses are
  counted in `cpu_priority_hits` and may show snow (TBD #3, cosmetic,
  Stage 7).
* Echo law (TBD #1): the stock decoder only fully decodes down to 1 KB
  within 0x2000-0x3FFF; we model 0x2000-0x3FFF as fully decoded 4-page
  behaviour per the documented map, and 0x3000-0x3BBF as an *alias of
  user RAM* (same 1 KB store, window indexable by bits 0-9).  This is
  the most common reconstruction; a `strict_echoes=False` config flag
  flips 0x3000-0x3BBF to behave as open bus (reads 0xFF, writes
  discarded) if golden testing proves the decoder is narrower.
* Expansion (Stage 6): `ram_pack` size in bytes mounts RAM at
  0x4000 (16K -> 0x4000-0x7FFF, 32K -> 0x4000-0xBFFF, 48K ->
  0x4000-0xFFFF).  With no pack, 0x4000+ reads open bus (0xFF).

No Z80 knowledge lives here: the CPU core calls read/write/port_in/
port_out and nothing else, so this file doubles as the machine's I/O
plumbing point.
"""

from typing import Optional

ROM_SIZE = 0x2000          # 8 KB
SCREEN_SIZE = 0x400         # 1 KB window (768 visible bytes + workspace)
CHAR_SIZE = 0x400           # 1 KB: 128 glyphs x 8 bytes
USER_SIZE = 0x400            # 1 KB canonical user RAM

# Canonical windows
SCREEN_CPU = 0x2000          # CPU-priority screen mirror
SCREEN_VID = 0x2400          # video-priority screen mirror
CHAR_CPU = 0x2800           # CPU-priority char RAM mirror
CHAR_VID = 0x2C00           # video-priority char RAM mirror
USER_RAM = 0x3C00           # canonical user RAM window

SCREEN_VISIBLE = 24 * 32     # 768 bytes of the 1 KB screen store
CHAR_GLYPHS = 128


class AceBus:
    """Bus/memory controller for the standard Jupiter Ace.

    `rom` is the 8 KB ROM image (user-supplied; md5-verified by the
    loader, not here).  `ram_pack` selects expansion: 0, 16, 32 or 48 (KB).
    """

    def __init__(self, rom: bytes, ram_pack_kb: int = 0,
                 strict_echoes: bool = False) -> None:
        if len(rom) != ROM_SIZE:
            raise ValueError(f"ROM image must be exactly {ROM_SIZE} bytes, got {len(rom)}")
        if ram_pack_kb not in (0, 16, 32, 48):
            raise ValueError("ram_pack_kb must be one of 0, 16, 32, 48")
        self.rom = bytes(rom)
        self.screen = bytearray(SCREEN_SIZE)      # 1 KB screen store
        self.charram = bytearray(CHAR_SIZE)      # 1 KB char generator store
        self.userram = bytearray(USER_SIZE)      # 1 KB user RAM store
        self.expansion = bytearray(ram_pack_kb * 1024) if ram_pack_kb else None
        self.strict_echoes = strict_echoes
        self.exp_base = 0x4000
        # Mirror-priority accounting (TBD #2/#3 evidence gathering).
        self.cpu_priority_hits = 0
        self.video_priority_hits = 0
        self.echo_hits = 0
        # ---- Keyboard matrix (Stage 2) ----------------------------------
        # The Ace keyboard is scanned like a ZX81: Z80 IN with the port
        # address low byte = 0xFE; the high byte selects one of 8
        # half-rows (0xFE=0 ... 0x7F=7).  Bits 0-4 carry the five keys
        # of the half-row, pressed = logic LOW.  Unpressed bits float
        # HIGH, so an idle machine reads 0xFF from every half-row
        # (golden law: xAce keyboard.c; ROM scanner 0x0336-0x0375).
        self.keyports = [0xFF] * 8
        # ---- Audio / tape (Stage 4/5) ----------------------------------
        self.tape_level = 0          # current tape-signal level (port bit 11)
        self.audio_sink = None       # callable(bus, port) or None

    # ---- Keyboard ----------------------------------------------------------
    # Half-row addresses (port high byte) -> matrix row index.
    KEY_ROW_ADDR = (0xFE, 0xFD, 0xFB, 0xF7, 0xEF, 0xDF, 0xBF, 0x7F)

    # The Ace's 40-key matrix, discovered empirically by driving the real
    # ROM's KEYBOARD routine (0x0310/0x0336, decode CPL/AND 0x1F, lookup
    # tables at 0x0376 plain / 0x0396 shift / 0x039E symbol) and reading
    # what the kernel echoed to the screen.  Row order = half-row addr.
    # Two shift keys sit in row FE: bit0 = SHIFT, bit1 = SYMBOL SHIFT
    # (pressing both decodes as symbol).  [C]
    KEY_MATRIX = (
        ("SHIFT", "SYMBOL", "Z", "X", "C"),        # row 0, addr 0xFE
        ("A", "S", "D", "F", "G"),                 # row 1, addr 0xFD
        ("Q", "W", "E", "R", "T"),                 # row 2, addr 0xFB
        ("1", "2", "3", "4", "5"),                 # row 3, addr 0xF7
        ("0", "9", "8", "7", "6"),                 # row 4, addr 0xEF
        ("P", "O", "I", "U", "Y"),                 # row 5, addr 0xDF
        ("ENTER", "L", "K", "J", "H"),             # row 6, addr 0xBF
        ("SPACE", "M", "N", "B", "V"),             # row 7, addr 0x7F
    )

    def _key_cell(self, name: str):
        name = name.upper()
        for row, keys in enumerate(self.KEY_MATRIX):
            bit = 0
            for k in keys:
                if k == name:
                    return row, bit
                bit += 1
        raise ValueError(f"not an Ace key: {name!r}")

    def key_down(self, name: str) -> None:
        """Hold down a named key (see KEY_MATRIX), e.g. key_down('A')."""
        self.key_down_rc(*self._key_cell(name))

    def key_up(self, name: str) -> None:
        """Release a named key."""
        self.key_up_rc(*self._key_cell(name))

    def key_down_rc(self, row: int, bit: int) -> None:
        """Hold down the key at matrix (row, bit 0-4)."""
        if not (0 <= row < 8 and 0 <= bit < 5):
            raise ValueError("keyboard matrix is 8 rows x 5 bits")
        self.keyports[row] &= ~(1 << bit) & 0xFF

    def key_up_rc(self, row: int, bit: int) -> None:
        """Release the key at matrix (row, bit 0-4)."""
        if not (0 <= row < 8 and 0 <= bit < 5):
            raise ValueError("keyboard matrix is 8 rows x 5 bits")
        self.keyports[row] |= 1 << bit

    def key_clear(self) -> None:
        self.keyports = [0xFF] * 8

    # ---- I/O ports ------------------------------------------------------
    # Only the keyboard port block is decoded (TBD #3 resolved): IN with
    # low byte 0xFE scans the keyboard matrix.  Buzzer OUT 0xFE is Stage 5;
    # every other port floats high / is swallowed.
    def port_in(self, port: int) -> int:
        port &= 0xFFFF
        if (port & 0xFF) == 0xFE:
            hi = (port >> 8) & 0xFF
            if hi in self.KEY_ROW_ADDR:
                return self.keyports[self.KEY_ROW_ADDR.index(hi)]
        return 0xFF   # open bus: no keys, no peripherals

    def port_out(self, port: int, value: int) -> None:
        """OUT law (TBD #4 resolved).

        The single decoded port block is low byte 0xFE (address bits 8-15
        are partly undecoded; bit 11 carries the tape signal):
        * tape/mic level [C, jupiter-ace.co.uk tape-format page]: the
          tape output signal = port address bit 11 (OUT 0x08FE = high,
          OUT 0x00FE = low); the ROM's BEEP and SAVE drive it.
        * speaker [S, settled empirically 2026-11]: the internal speaker
          is edge-driven - every OUT with low byte 0xFE pulses it (the
          ROM's BEEP writes the same value hundreds of times in a row,
          so the audible pitch = the OUT rate = 3.25 MHz / (26 * pitch);
          a level law would be silent).

        Subscribers (frontend audio, cassette recorder) set
        ``audio_sink(bus, port)``; it is called on every 0xFE-block OUT.
        ``tape_level`` tracks the current tape signal for recorders.
        """
        port &= 0xFFFF
        if (port & 0xFF) != 0xFE:
            return                       # no other port block is decoded
        self.tape_level = (port >> 11) & 1
        if self.audio_sink is not None:
            self.audio_sink(self, port)

    # ---- Memory ----------------------------------------------------------
    # Decode within 0x0000-0x3FFF (the primary 16 KB):
    #   addr < 0x2000           ROM (handled inline)
    #   (addr & 0x1FFF) < 0x0800  screen store (1 KB; addr bit 10 selects
    #                              the CPU-priority 0x2000/0x2800 vs
    #                              video-priority 0x2400/0x2C00 mirror)
    #   (addr & 0x1FFF) < 0x1000  char store (1 KB, same mirror rule)
    #   else (0x3000-0x3FFF)    user RAM / its echoes
    def _decode(self, addr: int):
        """Return (store_name, offset, cpu_priority) for a low-16K address."""
        page = addr & 0x1FFF
        cpu_priority = not (addr & 0x400)
        off = addr & 0x3FF
        if page < 0x800:
            return "screen", off, cpu_priority
        if page < 0x1000:
            return "char", off, cpu_priority
        if page >= 0x1C00:
            return "user", off, True
        return "echo", off, True

    def read(self, addr: int) -> int:
        addr &= 0xFFFF
        if addr >= self.exp_base:
            return self._exp_read(addr)
        if addr < ROM_SIZE:
            return self.rom[addr]
        store, off, cpu_priority = self._decode(addr)
        if store == "screen":
            self.cpu_priority_hits += 1 if cpu_priority else 0
            self.video_priority_hits += 1 if not cpu_priority else 0
            return self.screen[off]
        if store == "char":
            self.cpu_priority_hits += 1 if cpu_priority else 0
            self.video_priority_hits += 1 if not cpu_priority else 0
            return self.charram[off]
        if store == "echo":
            if self.strict_echoes:
                return 0xFF   # open bus
            self.echo_hits += 1
            return self.userram[off]
        return self.userram[off]

    def write(self, addr: int, value: int) -> None:
        addr &= 0xFFFF
        value &= 0xFF
        if addr >= self.exp_base:
            self._exp_write(addr, value)
            return
        if addr < ROM_SIZE:
            return  # ROM is read-only
        store, off, cpu_priority = self._decode(addr)
        if store == "screen":
            self.cpu_priority_hits += 1 if cpu_priority else 0
            self.video_priority_hits += 1 if not cpu_priority else 0
            self.screen[off] = value
            return
        if store == "char":
            self.cpu_priority_hits += 1 if cpu_priority else 0
            self.video_priority_hits += 1 if not cpu_priority else 0
            self.charram[off] = value
            return
        if store == "echo":
            if self.strict_echoes:
                return       # discarded: open bus in strict-echo mode
            self.echo_hits += 1
            self.userram[off] = value
            return
        self.userram[off] = value

    # ---- Expansion (Stage 6) ----------------------------------------------
    def _exp_read(self, addr: int) -> int:
        if self.expansion is None:
            return 0xFF
        off = addr - self.exp_base
        if 0 <= off < len(self.expansion):
            return self.expansion[off]
        return 0xFF

    def _exp_write(self, addr: int, value: int) -> None:
        if self.expansion is None:
            return
        off = addr - self.exp_base
        if 0 <= off < len(self.expansion):
            self.expansion[off] = value

    # ---- Convenience views for the frontend -------------------------------
    def screen_text(self) -> bytes:
        """The visible 32x24 screen map (768 bytes)."""
        return bytes(self.screen[:SCREEN_VISIBLE])

    def glyph(self, charcode: int) -> bytes:
        """The 8 glyph rows of character `charcode` (7-bit)."""
        return bytes(self.charram[(charcode & 0x7F) * 8:(charcode & 0x7F) * 8 + 8])
