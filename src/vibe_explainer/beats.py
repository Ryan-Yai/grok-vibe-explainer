"""Beat maths: scene changes snap to the beat grid, risers lead key moments.

At 128 BPM one beat is 0.46875 s. Every scene boundary in the shipped
storyboards is a multiple of the beat, so cuts land on the music.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class BeatMap:
    bpm: int
    offset: float = 0.0  # seconds before beat 0 (usually 0)

    def __post_init__(self):
        if not 40 <= self.bpm <= 220:
            raise ValueError(f"bpm must be in 40..220, got {self.bpm}")

    @property
    def beat(self) -> float:
        """Seconds per beat."""
        return 60.0 / self.bpm

    @property
    def bar(self) -> float:
        return self.beat * 4

    def beat_index(self, t: float) -> int:
        return int(math.floor((t - self.offset) / self.beat))

    def beat_times(self, duration: float) -> list[float]:
        """All beat onsets in [0, duration]."""
        n = int(math.floor((duration - self.offset) / self.beat)) + 1
        return [round(self.offset + i * self.beat, 6) for i in range(max(0, n))]

    def snap(self, t: float) -> float:
        """Snap a time to the nearest beat (ties go to the later beat)."""
        return round(self.offset + round((t - self.offset) / self.beat) * self.beat, 6)

    def snap_down(self, t: float) -> float:
        return round(self.offset + math.floor((t - self.offset) / self.beat) * self.beat, 6)

    def snap_up(self, t: float) -> float:
        return round(self.offset + math.ceil((t - self.offset) / self.beat) * self.beat, 6)

    def phase(self, t: float) -> float:
        """0..1 position inside the current beat (drives pulses)."""
        return ((t - self.offset) / self.beat) % 1.0

    def pulse(self, t: float, decay: float = 0.18) -> float:
        """1 at a beat onset, decaying exponentially — for ring flashes."""
        return math.exp(-(self.phase(t) * self.beat) / decay)

    def riser_before(self, moment: float, length: float = 1.5) -> tuple[float, float]:
        """(start, end) of a riser that climaxes exactly at ``moment``."""
        return (max(0.0, moment - length), moment)


def snap_scenes_to_beats(scenes: list[dict], bpm: int) -> list[dict]:
    """Snap every scene start/end in a raw storyboard dict to the beat grid."""
    beat = BeatMap(bpm)
    out = []
    for scene in scenes:
        s = dict(scene)
        s["start"] = beat.snap(float(s["start"]))
        s["end"] = beat.snap(float(s["end"]))
        out.append(s)
    return out
