"""Jupiter Ace cassette codec (Stage 4, stdlib-only).

The Ace's tape format is "almost identical to the Sinclair Spectrum's"
(Robson FAQ) at 1500 baud: a leader/pilot tone, then bytes encoded as
two pulses per bit, MSB first, with a 25-byte header block describing
the file. [C] for the shape and header layout (jupiter-ace.co.uk tape
format page); the pulse timings below are [S] - taken from the Spectrum
law scaled to the Ace's 3.25 MHz clock and the 1500-baud cell (2166.7 T)
- to be confirmed against a real golden sample.

Model: a "pulse" is one tape-signal level lasting `duration` T-states.
The bus records transitions via ``tape_level`` / ``audio_sink``; the ROM
drives the signal through port address bit 11 - OUT 0x08FE = high,
OUT 0x00FE = low [C].  Note (Palser, tape-format page): consecutive LOW
outs are ignored - the tone starts high; ``events_to_pulses`` applies
that law.

 * pilot  : ``PILOT_PULSES`` pulses of ``PILOT_T`` T (leader tone)
 * sync   : one pulse of ``SYNC_T`` T
 * bit 1  : two pulses of ``BIT1_T`` T
 * bit 0  : two pulses of ``BIT0_T`` T
 * a byte : 8 bits, MSB first; the block ends with a ``TAIL_T`` trailer

WAV in/out goes through the standard library ``wave`` module.
"""

import wave
from typing import List, Optional, Tuple

T_HZ = 3_250_000          # Z80A clock the tape timings are expressed in

PILOT_PULSES = 2048
PILOT_T = 2167            # ~1500 Hz leader pulse
SYNC_T = 667
BIT0_T = 1083             # 0 = two short pulses
BIT1_T = 2167             # 1 = two long pulses
TAIL_T = BIT0_T

Pulse = Tuple[int, int]   # (duration in T-states, level 0/1)


def bytes_to_pulses(data: bytes, pilot_pulses: int = PILOT_PULSES,
                    first_level: int = 1) -> List[Pulse]:
    """Encode a block as pilot + sync + data pulses."""
    pulses: List[Pulse] = []
    level = first_level
    for _ in range(pilot_pulses):
        pulses.append((PILOT_T, level))
        level ^= 1
    pulses.append((SYNC_T, level))
    level ^= 1
    for byte in data:
        for bit in range(7, -1, -1):
            t = BIT1_T if (byte >> bit) & 1 else BIT0_T
            pulses.append((t, level))
            level ^= 1
            pulses.append((t, level))
            level ^= 1
    pulses.append((TAIL_T, level))
    return pulses


def pulses_to_bytes(pulses: List[Pulse],
                    tolerance: float = 0.25) -> Tuple[bytes, int]:
    """Decode pulses into bytes; returns (data, pilot_pulses_seen).

    Pulses whose duration is not within tolerance of a known symbol are
    skipped, so a noisy/jittery stream still decodes.  Accepts either
    (duration, level) tuples or bare durations.
    """
    durs = [p[0] if isinstance(p, tuple) else p for p in pulses]

    def near(t: int, target: float) -> bool:
        return abs(t - target) <= target * tolerance

    # 1. find the pilot: a run of pilot-long pulses (skipping leading
    #    noise), then the sync pulse
    i, pilots = 0, 0
    while i < len(durs):
        if near(durs[i], PILOT_T):
            run = 0
            while i + run < len(durs) and near(durs[i + run], PILOT_T):
                run += 1
            if run >= 8:            # a real leader, not coincidence
                pilots = run
                i += run
                break
            i += run
        else:
            i += 1
    if i < len(durs) and near(durs[i], SYNC_T):
        i += 1
    else:
        return b"", pilots          # no sync found: nothing decodable

    # 2. data bits: two equal pulses per bit
    out = bytearray()
    cur = 0
    nbits = 0
    while i + 1 < len(durs):
        a, b = durs[i], durs[i + 1]
        if near(a, BIT1_T) and near(b, BIT1_T):
            cur = (cur << 1) | 1
            nbits += 1
            i += 2
        elif near(a, BIT0_T) and near(b, BIT0_T):
            cur <<= 1
            nbits += 1
            i += 2
        elif near(a, TAIL_T):
            break
        else:
            i += 1                  # resync on noise
            continue
        if nbits == 8:
            out.append(cur & 0xFF)
            cur = 0
            nbits = 0
    return bytes(out), pilots


def events_to_pulses(events, start_level: Optional[int] = None
                     ) -> List[Pulse]:
    """Convert bus ``audio_sink`` events to pulses.

    ``events`` is an iterable of (tstates, level) as captured by an
    audio sink that sampled ``bus.tape_level``.  Applies the documented
    hardware law [C]: consecutive equal levels are ignored (a repeated
    LOW out does not retrigger), and an initial LOW is dropped (the
    tone starts high).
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
        pulses.append((TAIL_T, prev_lv))   # level decays at end of tone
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
# Ace tape-file container (25-byte header) [C: jupiter-ace.co.uk]
# ---------------------------------------------------------------------------

HEADER_LEN = 25
HDR_START = 15441        # standard: dictionary "start" value [C]


def header(filename: str, file_type: int, length: int, start: int,
           current_word: int = 0, current: int = 0, context: int = 0,
           voclnk: int = 0, stkbot: int = 0) -> bytes:
    """Build the Ace's 25-byte tape header [C].

    Layout: file type (1 byte: 0 = dictionary, non-zero e.g. 32 = bytes
    file), filename padded with spaces (10), length (2), start address
    (2; 15441 for dictionaries), current word (2), system vars CURRENT /
    CONTEXT / VOCLNK / STKBOT (2 each).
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


def split_container(stream: bytes):
    """Split a decoded tape stream into (header_bytes, data_bytes) pairs."""
    files = []
    i = 0
    while i + HEADER_LEN <= len(stream):
        h = stream[i:i + HEADER_LEN]
        length = int.from_bytes(h[11:13], "little")
        i += HEADER_LEN
        files.append((h, stream[i:i + length]))
        i += length
    return files


def fastload(bus, start: int, data: bytes) -> None:
    """Inject bytes straight into memory (the 'fastload' accelerator)."""
    for off, byte in enumerate(data):
        bus.write((start + off) & 0xFFFF, byte)
