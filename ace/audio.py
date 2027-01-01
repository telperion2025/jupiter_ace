# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Host speaker audio for the Jupiter Ace buzzer (Stage 5 host wiring).

The Ace's loudspeaker is driven by IN/OUT alternation on the 0xFE port
block (ace.memory port law [C]): every access flips the diaphragm, so
``bus.speaker_level`` is a square wave in T-state time.  ``SpeakerTap``
captures its edges; ``render_samples`` turns them into a 16-bit mono
stream at any sample rate; ``RealtimeSpeaker`` plays that stream through
``pygame.mixer`` in small chunks, one free channel at a time (a simple
queue without a streaming API).  With no pygame the class degrades to a
silent no-op, so the emulator stays stdlib-only.

The keyboard scanner's INs tickle the speaker once per 50 Hz interrupt
[C] - the faint machine buzz is authentic and is heard here too.
"""

import struct
from typing import Callable, List, Optional, Tuple

CLOCK_HZ = 3_250_000          # Z80A clock; speaker edges are stamped in T
RATE = 44_100                 # host playback rate
AMPLITUDE = 16_000             # 16-bit half-swing
CHUNK_SAMPLES = 2_048         # ~46 ms per queued chunk
QUEUE_TARGET = 4               # chunks in flight (~185 ms latency budget)


class SpeakerTap:
    """bus.speaker_sink that records (tstates, level) edges.

    ``get_t`` returns the machine's current T-state count (the sink
    only receives the bus, so the machine is injected as a callable).
    """

    def __init__(self, get_t: Callable[[], int]) -> None:
        self.events: List[Tuple[int, int]] = []
        self._get_t = get_t

    def __call__(self, bus) -> None:
        self.events.append((self._get_t(), bus.speaker_level))

    def drain(self) -> List[Tuple[int, int]]:
        """Hand over and clear the collected edges."""
        ev, self.events = self.events, []
        return ev


def render_samples(events, start_level: int, rate: int = RATE,
                   chunk_limit: Optional[int] = None) -> bytes:
    """Edges -> 16-bit little-endian mono samples (square wave).

    The first edge's leading level is dropped (the tap records the
    reference point); each later edge closes a pulse whose duration in
    T-states becomes `duration * rate / CLOCK_HZ` samples at
    ``start_level``'s complement, alternating.  Level changes that
    repeat (diaphragm held) extend the pulse.
    """
    samples = bytearray()
    level = start_level
    prev_t = None
    first = True
    for t, lv in events:
        if prev_t is None:
            prev_t, level = t, lv
            continue
        if lv == level:
            prev_t = t
            continue                     # held: extend the current pulse
        if not first:
            n = max(1, round((t - prev_t) * rate / CLOCK_HZ))
            v = AMPLITUDE if level else -AMPLITUDE
            samples.extend(struct.pack("<h", v) * n)
        first = False
        prev_t, level = t, lv
    if chunk_limit is not None and len(samples) > chunk_limit * 2:
        samples = samples[:chunk_limit * 2]   # hard cap: drop the tail
    return bytes(samples)


class RealtimeSpeaker:
    """Chunked square-wave playback via pygame.mixer (no-op without it).

    ``pump()`` is called once per emulated frame from the machine
    worker: it renders the edges collected since last time into a
    chunk and queues it; a free channel plays the next chunk.  Output
    stops automatically when the queue runs dry (BEEP end / idle buzz).
    """

    def __init__(self, get_t: Callable[[], int], rate: int = RATE) -> None:
        self.rate = rate
        self.tap = SpeakerTap(get_t)
        self.available = False
        self._channels = []
        self._queue: List[bytes] = []
        self._last_level = 0
        try:
            # Mixer only: never pygame.init() here - the display module
            # must not fight the Tk (or pygame) front-end for the GUI.
            import pygame  # lazy: silent no-op when absent
            pygame.mixer.pre_init(rate, -16, 1, 512)
            pygame.mixer.init(rate, -16, 1, 512)
            self._pygame = pygame
            self.available = pygame.mixer.get_init() is not None
        except Exception:                          # noqa: BLE001
            self.available = False

    def attach(self, machine) -> None:
        """Wire the tap into the machine's bus."""
        machine.bus.speaker_sink = self.tap

    def pump(self) -> None:
        """Per-frame: render new edges, play one queued chunk."""
        if not self.available:
            self.tap.drain()                      # keep the buffer small
            return
        pygame = self._pygame
        edges = self.tap.drain()
        if edges:
            chunk = render_samples(edges, self._last_level, self.rate,
                                   CHUNK_SAMPLES)
            self._last_level = edges[-1][1]
            if chunk:
                self._queue.append(chunk)
        # drop chunks if we are hopelessly behind (turbo mode)
        while len(self._queue) > QUEUE_TARGET * 2:
            self._queue.pop(0)
        # find a free channel and play the next chunk
        for _ch in range(pygame.mixer.get_num_channels()):
            if not self._queue:
                return
            ch = pygame.mixer.Channel(_ch)
            if not ch.get_busy():
                snd = pygame.mixer.Sound(
                    buffer=self._queue.pop(0))
                ch.play(snd)
                return
