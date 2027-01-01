# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Jupiter Ace cassette codec (Stage 4, stdlib-only).

Tape law [C - derived from the real ROM's write routine at $1820 and
verified by decoding a ROM-driven SAVE]:

Each block is written as:

 * pilot  : 8192 pulses of ~2011 T for a header block (C = $00),
            1024 pulses for a data block (C = $FF); the level alternates
 * sync   : two setup pulses of ~601 T and ~791 T
 * body   : the marker byte C, then the data bytes, then a checksum byte
            (XOR of the data bytes only)
 * tail   : ~917 T pulse, then a ~1083 T gap mark

Each byte is sent MSB first; each bit is TWO pulses (a LOW half then a
HIGH half).  A 0 bit is two ~801 T pulses; a 1 bit is two ~1591 T pulses
(the ROM's bit loop at $1859-$186F adds a $3D DJNZ delay to both halves
when the carry is set).

The bus records transitions via ``tape_level`` / ``audio_sink``; the ROM
drives the signal through port bit 3 - OUT 0x08FE = high, OUT 0x00FE =
low [C].  Consecutive equal levels are ignored by the hardware (a
repeated LOW out does not retrigger); `events_to_pulses` applies that
law [C: Palser, tape-format page].

WAV in/out goes through the standard library `wave` module.
"""

import wave
from typing import List, Optional, Tuple

T_HZ = 3_250_000          # Z80A clock the tape timings are expressed in

# --- measured from the real ROM's SAVE [C] -------------------------------
PILOT_T = 2011            # leader pulse (~1500 Hz)
HEADER_PILOT_PULSES = 8192   # header block leader (H = $E0 loop count)
DATA_PILOT_PULSES = 1024     # data block leader (H = $FC loop count)
SYNC1_T = 601             # pilot-exit pulse
SYNC2_T = 791             # second setup pulse
BIT0_T = 801              # 0 bit: two short pulses
BIT1_T = 1591             # 1 bit: two long pulses
TAIL_T = 917              # end-of-block pulse
MARK_T = 1083             # inter-block gap mark
END_T = 6000              # synthetic terminator (never a data symbol)

Pulse = Tuple[int, int]   # (duration in T-states, level 0/1)


def encode_block(marker: int, data: bytes,
                 pilot_pulses: int = HEADER_PILOT_PULSES,
                 first_level: int = 1) -> List[Pulse]:
    """Encode one Ace block: pilot + sync + [marker][data][xor] + tail."""
    body = bytes([marker & 0xFF]) + bytes(data) + bytes([_xor_checksum(data)])
    pulses: List[Pulse] = []
    level = first_level
    for _ in range(pilot_pulses):
        pulses.append((PILOT_T, level))
        level ^= 1
    pulses.append((SYNC1_T, level)); level ^= 1
    pulses.append((SYNC2_T, level)); level ^= 1
    for byte in body:
        for bit in range(7, -1, -1):
            t = BIT1_T if (byte >> bit) & 1 else BIT0_T
            pulses.append((t, level)); level ^= 1   # low half
            pulses.append((t, level)); level ^= 1   # high half
    pulses.append((TAIL_T, level)); level ^= 1
    pulses.append((MARK_T, level))
    return pulses


def _xor_checksum(data: bytes) -> int:
    x = 0
    for b in data:
        x ^= b
    return x


def _is_pilot(duration: int) -> bool:
    """True if the pulse length is the ~2011 T leader symbol [C]."""
    return abs(duration - PILOT_T) <= PILOT_T * 0.15


def _bit_of(duration: int) -> Optional[int]:
    """Classify a data pulse as 0 (short) / 1 (long) bit half, or None.

    The short band is 20% wide: the writer trims the second half of the last
    bit of a byte for the next-byte setup, and the final bit of a block can
    carry the tail-path overhead.  The tail (917 T) lands in the short band
    but pairs with the gap (1083 T), which is outside both bands, so a block
    still ends cleanly; sync pulses are skipped before decoding.
    """
    if abs(duration - BIT0_T) <= BIT0_T * 0.25:
        return 0
    if abs(duration - BIT1_T) <= BIT1_T * 0.12:
        return 1
    return None


def pulses_to_bytes(pulses: List[Pulse]) -> Tuple[bytes, int]:
    """Decode one block's pulses into (body, pilot_pulses_seen).

    The body includes the leading marker byte and the trailing XOR
    checksum.  Every block carries exactly two sync pulses after its
    pilot [C]; decoding then reads bit pairs until a pulse that is not
    a bit half (the tail/gap marks).  Accepts either (duration, level)
    tuples or bare durations.
    """
    durs = [p[0] if isinstance(p, tuple) else p for p in pulses]

    # 1. find the pilot: a run of >= 8 leader pulses (skipping noise)
    i, pilots = 0, 0
    while i < len(durs):
        if _is_pilot(durs[i]):
            run = 0
            while i + run < len(durs) and _is_pilot(durs[i + run]):
                run += 1
            if run >= 8:            # a real leader, not coincidence
                pilots = run
                i += run
                break
            i += run
        else:
            i += 1
    if pilots == 0:
        return b"", 0               # no leader: nothing decodable
    if i + 1 >= len(durs):
        return b"", pilots

    # 2. skip the two sync pulses (pilot-exit + setup) [C]
    i += 2

    # 3. data bits: two equal pulses per bit; stop at the tail marks
    out = bytearray()
    cur = 0
    nbits = 0
    while i + 1 < len(durs):
        a, b = _bit_of(durs[i]), _bit_of(durs[i + 1])
        if a is None or b is None or a != b:
            break                   # tail / gap mark: end of block
        cur = (cur << 1) | a
        nbits += 1
        i += 2
        if nbits == 8:
            out.append(cur & 0xFF)
            cur = 0
            nbits = 0
    return bytes(out), pilots


def decode_blocks(pulses: List[Pulse]) -> List[Tuple[bytes, int]]:
    """Decode every block in a pulse stream.

    Returns a list of (body, pilot_pulses) where body is
    [marker][data][checksum].  Blocks are located by their pilots: each
    pilot run starts a block, which ends where the next pilot run (or
    the stream) begins.
    """
    durs = [p[0] if isinstance(p, tuple) else p for p in pulses]
    # 1. locate pilot runs (>= 8 leader pulses)
    runs = []
    i = 0
    while i < len(durs):
        if _is_pilot(durs[i]):
            j = i
            while j < len(durs) and _is_pilot(durs[j]):
                j += 1
            if j - i >= 8:
                runs.append((i, j))
            i = j
        else:
            i += 1
    # 2. decode each pilot-to-next-pilot slice
    blocks = []
    for n, (a, b) in enumerate(runs):
        end = runs[n + 1][0] if n + 1 < len(runs) else len(durs)
        body, pilots = pulses_to_bytes(durs[a:end])
        if body:
            blocks.append((body, pilots))
    return blocks


def events_to_pulses(events, start_level: Optional[int] = None
                     ) -> List[Pulse]:
    """Convert bus `audio_sink` events to pulses.

    `events` is an iterable of (tstates, level) as captured by an
    audio sink that sampled `bus.tape_level`.  Applies the documented
    hardware law [C]: consecutive equal levels are ignored (a repeated
    LOW out does not retrigger), and an initial LOW is dropped (the
    tone starts high).  A synthetic long pulse terminates the stream so
    block decoders see the final level end.
    """
    pulses: List[Pulse] = []
    prev_t = None
    prev_lv = start_level
    first = True
    for t, lv in events:
        if prev_lv is None:
            prev_t, prev_lv = t, lv
            continue                 # first event: reference point only
        if lv == prev_lv:
            continue                  # no edge: ignored by the hardware
        if not first:
            pulses.append((t - prev_t, prev_lv))
        first = False                # the initial level is dropped [C]
        prev_t, prev_lv = t, lv
    if prev_t is not None and pulses:
        pulses.append((END_T, prev_lv))   # synthetic end-of-tone pulse
    return pulses


# ---------------------------------------------------------------------------
# WAV bridge (level-per-sample square wave, stdlib `wave` module)
# ---------------------------------------------------------------------------

def pulses_to_wav(pulses: List[Pulse], path, rate: int = 44100,
                  amplitude: int = 20000) -> None:
    """Write the pulse train as a mono 16-bit square-wave WAV."""
    import struct
    frames = bytearray()
    for duration, level in pulses:
        nsamples = max(1, round(duration * rate / T_HZ))
        v = amplitude if level else -amplitude
        frames.extend(struct.pack("<h", v) * nsamples)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))


def wav_to_pulses(path, threshold: float = 0.25,
                  rate: Optional[int] = None) -> List[Pulse]:
    """Read a WAV back into (duration_T, level) pulses.

    The level is the sign of each sample relative to the peak amplitude
    seen; a sign change closes a pulse.
    """
    import struct
    with wave.open(str(path), "rb") as w:
        rate = rate or w.getframerate()
        raw = w.readframes(w.getnframes())
    samples = struct.unpack("<%dh" % (len(raw) // 2), raw)
    if not samples:
        return []
    peak = max(1, max(abs(s) for s in samples))
    edge_hi, edge_lo = peak * threshold, -peak * threshold
    t_per_sample = T_HZ / rate
    pulses: List[Pulse] = []
    level = 1 if samples[0] >= 0 else 0
    start = 0.0
    for idx in range(1, len(samples)):
        s = samples[idx]
        lv = 1 if s >= edge_hi else (0 if s <= edge_lo else level)
        if lv != level:
            pulses.append((round(idx * t_per_sample - start), level))
            level = lv
            start = idx * t_per_sample
    return pulses


# ---------------------------------------------------------------------------
# Ace tape-file container [C: layout verified against a ROM-driven SAVE]
# ---------------------------------------------------------------------------

HEADER_LEN = 25
HDR_START = 15441        # standard: dictionary "start" value [C]
MARKER_HEADER = 0x00     # first byte of a header block
MARKER_DATA = 0xFF       # first byte of a data block


def header(filename: str, file_type: int, length: int, start: int,
           current_word: int = 0, current: int = 0, context: int = 0,
           voclnk: int = 0, stkbot: int = 0) -> bytes:
    """Build the Ace's 25-byte tape header [C].

    Layout (as decoded from a real SAVE): file type (1 byte: 0 =
    dictionary, non-zero e.g. 32 = bytes file), filename padded with
    spaces (10), length (2, little-endian), start address (2), then
    five system words: current word, CURRENT, CONTEXT, VOCLNK, STKBOT.
    """
    name = filename.encode("ascii", "replace")[:10].ljust(10, b" ")
    return (bytes([file_type & 0xFF]) + name
            + length.to_bytes(2, "little")
            + start.to_bytes(2, "little")
            + current_word.to_bytes(2, "little")
            + current.to_bytes(2, "little")
            + context.to_bytes(2, "little")
            + voclnk.to_bytes(2, "little")
            + stkbot.to_bytes(2, "little"))


def split_blocks(blocks) -> List[Tuple[bytes, bytes]]:
    """Split decoded blocks into (header_bytes, data_bytes) pairs.

    `blocks` is a list of decoded bodies, each
    [marker][payload][xor-checksum].  Verifies the checksum and returns
    the 25-byte header and the data payload of each file.
    """
    files = []
    cur_header = None
    for body, _pilots in blocks:
        if len(body) < 2:
            continue
        marker, payload, chk = body[0], body[1:-1], body[-1]
        if _xor_checksum(payload) != chk:
            continue                  # corrupt block: skip
        if marker == MARKER_HEADER and len(payload) >= HEADER_LEN:
            cur_header = payload[:HEADER_LEN]
        elif marker == MARKER_DATA and cur_header is not None:
            length = int.from_bytes(cur_header[11:13], "little")
            files.append((cur_header, payload[:length]))
            cur_header = None
    return files


def fastload(bus, start: int, data: bytes) -> None:
    """Inject bytes straight into memory (the 'fastload' accelerator)."""
    for off, byte in enumerate(data):
        bus.write((start + off) & 0xFFFF, byte)


# ---------------------------------------------------------------------------
# .TAP container (preserved-software loading) [C empirical]
# ---------------------------------------------------------------------------

def tap_blocks(data: bytes):
    """Parse a .TAP file into (marker, data) blocks.

    Layout [C, verified against the preserved Ace software collection
    in resources/]: each block is a little-endian 16-bit length
    followed by that many bytes; the block payload is
    [data][xor-checksum] with the checksum covering all the data
    bytes - the on-tape marker byte is folded away (a header block's
    data simply *starts* with the file type, which is $00 for
    dictionary files, and data blocks carry no marker at all).  We
    re-inflate the marker from block parity: even blocks are headers
    ($00), odd blocks are data ($FF).  Raises on a checksum mismatch.
    """
    blocks = []
    i = 0
    while i + 2 <= len(data):
        ln = int.from_bytes(data[i:i + 2], "little")
        i += 2
        if i + ln > len(data):
            break                      # truncated tail: stop
        body = data[i:i + ln]
        i += ln
        if len(body) < 2:
            continue
        payload, chk = body[:-1], body[-1]
        if _xor_checksum(payload) != chk:
            raise ValueError("checksum mismatch in .TAP block "
                             f"{len(blocks)}")
        blocks.append(payload)
    return [(MARKER_HEADER if n % 2 == 0 else MARKER_DATA, payload)
            for n, payload in enumerate(blocks)]


def tap_to_pulses(data: bytes) -> List[Pulse]:
    """Convert a .TAP file to the on-tape pulse timeline.

    Re-inflates the markers and pilots the ROM's loader expects:
    header blocks get the 8192-pulse leader, data blocks 1024.  Feed
    the result to bus.set_tape_input and the ROM's LOAD reads it off
    the emulated EAR line like a recording.
    """
    pulses: List[Pulse] = []
    level = 1
    for marker, payload in tap_blocks(data):
        pilot = HEADER_PILOT_PULSES if marker == MARKER_HEADER \
            else DATA_PILOT_PULSES
        blk = encode_block(marker, payload, pilot, first_level=level)
        pulses.extend(blk)
        level = blk[-1][1] ^ 1          # blocks continue the level stream
    return pulses


# ---------------------------------------------------------------------------
# TZX -> Ace pulses
# ---------------------------------------------------------------------------
def tzx_to_pulses(raw: bytes) -> List[Pulse]:
    """Convert a TZX 1.x tape to Ace pulse pairs.

    The preserved archive is TZX-wrapped Ace data (standard-speed blocks
    carrying the flag byte, payload and XOR checksum).  We keep the data
    bytes but re-encode them with the Ace ROM's measured pilot/sync/bit
    law, so the ROM's own LOAD can read them.  Metadata, groups, loops and
    pauses are skipped; pure tones/pulse sequences are passed through as
    pulses.
    """
    if raw[:8] != b"ZXTape!\x1a":
        raise ValueError("not a TZX file")
    i = 10
    pulses: List[Pulse] = []
    level = 1
    n = len(raw)

    def need(k):
        if i + k > n:
            raise ValueError("truncated TZX block")

    def block(data: bytes):
        nonlocal level
        if not data:
            return
        marker = data[0]
        payload = data[1:-1]          # drop flag and checksum
        pilot = HEADER_PILOT_PULSES if marker == 0 else DATA_PILOT_PULSES
        chunk = encode_block(marker, payload, pilot, level)
        pulses.extend(chunk)
        level ^= len(chunk) & 1

    while i < n:
        b = raw[i]
        i += 1
        if b == 0x10:                  # standard speed data
            need(4)
            ln = raw[i + 2] | (raw[i + 3] << 8)
            i += 4
            need(ln)
            block(raw[i:i + ln])
            i += ln
        elif b == 0x11:                # turbo speed data
            need(18)
            ln = raw[i + 15] | (raw[i + 16] << 8) | (raw[i + 17] << 16)
            i += 18
            need(ln)
            block(raw[i:i + ln])
            i += ln
        elif b == 0x12:                # pure tone
            need(4)
            dur = raw[i] | (raw[i + 1] << 8)
            count = raw[i + 2] | (raw[i + 3] << 8)
            i += 4
            for _ in range(count):
                pulses.append((dur, level))
                level ^= 1
        elif b == 0x13:                # pulse sequence
            need(1)
            count = raw[i]
            i += 1
            need(count * 2)
            for _ in range(count):
                pulses.append((raw[i] | (raw[i + 1] << 8), level))
                level ^= 1
                i += 2
        elif b == 0x14:                # pure data
            need(5)
            ln = raw[i + 2] | (raw[i + 3] << 8) | (raw[i + 4] << 16)
            i += 5
            need(ln)
            block(raw[i:i + ln])
            i += ln
        elif b == 0x20:                # pause
            need(2)
            i += 2
        elif b == 0x21:                # group start
            need(1)
            ln = raw[i]
            i += 1 + ln
        elif b == 0x22:                # group end
            pass
        elif b in (0x23, 0x24, 0x25, 0x27):   # jump/loop/call/select
            need(2)
            i += 2
        elif b == 0x26:                # return
            pass
        elif b == 0x28:                # stop
            need(4)
            i += 4
        elif b == 0x2A:                # set signal level
            need(1)
            level = raw[i] & 1
            i += 1
        elif b == 0x30:                # text
            need(1)
            ln = raw[i]
            i += 1 + ln
        elif b == 0x31:                # message
            need(3)
            ln = raw[i + 1] | (raw[i + 2] << 8)
            i += 3 + ln
        elif b == 0x32:                # archive info
            need(2)
            ln = raw[i] | (raw[i + 1] << 8)
            i += 2 + ln
        elif b == 0x33:                # hardware type
            need(1)
            cnt = raw[i]
            i += 1 + 3 * cnt
        elif b == 0x35:                # custom info
            need(20)
            ln = raw[i + 16] | (raw[i + 17] << 8) | \
                (raw[i + 18] << 16) | (raw[i + 19] << 24)
            i += 20 + ln
        else:
            raise ValueError(f"unsupported TZX block 0x{b:02X}")
        if i > n:
            raise ValueError("truncated TZX stream")
    return pulses


# ---------------------------------------------------------------------------
# TZX writer (standard-speed blocks)
# ---------------------------------------------------------------------------
def files_to_tzx(files, pause_ms: int = 1000) -> bytes:
    """Encode (header, data) file pairs as a minimal TZX 1.20 stream.

    Each Ace block becomes a standard-speed data block ($10) whose payload
    is the marker byte, the data and the XOR checksum.  This is the inverse
    of `tzx_to_pulses` for the forms the project uses.
    """
    out = bytearray(b"ZXTape!\x1a")
    out += bytes([1, 20])
    for header, data in files:
        for marker, payload in ((MARKER_HEADER, header),
                                (MARKER_DATA, data)):
            body = (bytes([marker]) + bytes(payload)
                    + bytes([_xor_checksum(payload)]))
            out += bytes([0x10])
            out += int(pause_ms).to_bytes(2, "little")
            out += len(body).to_bytes(2, "little")
            out += body
    return bytes(out)


def tap_to_tzx(tap: bytes, pause_ms: int = 1000) -> bytes:
    """Convert a .TAP file to TZX using the inferred header/data markers."""
    blocks = tap_blocks(tap)
    files = [(blocks[i][1], blocks[i + 1][1])
             for i in range(0, len(blocks) - 1, 2)]
    return files_to_tzx(files, pause_ms)
