"""Synthesised music + SFX, written as WAV. No audio files needed.

Kick/snare/hats/bass at a given BPM over an Am–F–C–G pad cycle,
plus risers before key moments and chimes/thuds/bells on events.
Everything is numpy synthesis — deterministic (fixed RNG seeds).
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 44100
ROOTS = [110.0, 87.31, 130.81, 98.0]  # A2 F2 C3 G2, one per bar
CHORDS = [[220, 261.63, 329.63], [174.61, 220, 261.63],
          [261.63, 329.63, 392.0], [196.0, 246.94, 293.66]]


def _kick(dur=0.28):
    n = int(dur * SR); tt = np.arange(n) / SR
    freq = 150 * np.exp(-tt * 18) + 48
    return np.sin(np.cumsum(freq) / SR * 2 * np.pi) * np.exp(-tt * 14) * 0.95


def _snare(dur=0.18):
    n = int(dur * SR); rng = np.random.default_rng(7)
    noise = rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 28)
    tt = np.arange(n) / SR
    return noise * 0.55 + np.sin(2 * np.pi * 190 * tt) * np.exp(-tt * 30) * 0.5


def _hat(dur=0.06):
    n = int(dur * SR); rng = np.random.default_rng(11)
    return rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 90) * 0.28


def _bass(freq, dur):
    n = int(dur * SR); tt = np.arange(n) / SR
    env = np.minimum(1, tt * 8) * np.exp(-tt * 1.2)
    return (np.sin(2 * np.pi * freq * tt) + 0.35 * np.sin(2 * np.pi * freq * 2 * tt)) * env * 0.42


def _pad(freqs, dur, gain=0.09):
    n = int(dur * SR); tt = np.arange(n) / SR
    env = np.minimum(1, tt * 1.5) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.25 * tt))
    s = sum(np.sin(2 * np.pi * f * tt) for f in freqs)
    return s * env * gain


def _riser(dur=1.5):
    n = int(dur * SR); rng = np.random.default_rng(3)
    tt = np.arange(n) / SR; ramp = (tt / dur) ** 2
    return rng.standard_normal(n) * ramp * 0.22 + np.sin(2 * np.pi * (300 + 900 * tt / dur) * tt) * 0.12 * ramp


def _thud():
    n = int(0.22 * SR); tt = np.arange(n) / SR
    freq = 120 * np.exp(-tt * 20) + 40
    return np.sin(np.cumsum(freq) / SR * 2 * np.pi) * np.exp(-tt * 18) * 0.9


def _bell(dur=1.2):
    n = int(dur * SR); tt = np.arange(n) / SR
    s = sum(np.sin(2 * np.pi * f * tt) * np.exp(-tt * 3.5) * g
            for f, g in [(1244, 0.5), (1866, 0.3), (830, 0.25)])
    return s * 0.85


def _chime():
    n = int(1.0 * SR); tt = np.arange(n) / SR
    s = sum(np.sin(2 * np.pi * f * tt) * np.exp(-tt * 4) * g
            for f, g in [(1046, 0.4), (1318, 0.35), (1568, 0.3), (2093, 0.2)])
    return s * 0.6


def synth_music(duration: float, bpm: int = 120, key_moments: list[float] | None = None,
                events: list[tuple[float, str]] | None = None) -> np.ndarray:
    """Return a stereo float64 array, shape (samples, 2), in [-1, 1]."""
    n = int(SR * duration)
    audio = np.zeros(n, dtype=np.float64)
    beat = 60.0 / bpm

    def add(start: float, sig, gain: float = 1.0):
        s = int(start * SR)
        if s >= n:
            return
        skip = max(0, -s)  # clip signals that start before t=0 (e.g. risers)
        s = max(0, s)
        e = min(n, s + len(sig) - skip)
        if e <= s:
            return
        audio[s:e] += sig[skip:skip + (e - s)] * gain

    nbeats = int(duration / beat)
    for b in range(nbeats):
        bt = b * beat
        add(bt, _kick())
        if b % 4 in (1, 3):
            add(bt, _snare())
        add(bt, _hat()); add(bt + beat / 2, _hat(), 0.7)
        root = ROOTS[(b // 4) % 4]
        add(bt, _bass(root if b % 4 != 2 else root * 2, beat * 0.95), 0.9)
        if b % 4 == 0:
            add(bt, _pad(CHORDS[(b // 4) % 4], beat * 4))
    for moment in (key_moments or []):
        add(moment - 1.5, _riser(1.5))
        add(moment, _thud(), 1.2)
        add(moment, _bell(1.4), 1.0)
    for ts, kind in (events or []):
        if kind == "chime":
            add(ts, _chime(), 0.9)
        elif kind == "thud":
            add(ts, _thud(), 0.9)
        elif kind == "bell":
            add(ts, _bell(1.4), 1.0)
    peak = np.max(np.abs(audio)) if n else 0.0
    if peak > 0:
        audio = np.tanh(audio * 0.9) / np.tanh(0.9) * 0.89
    stereo = np.zeros((n, 2), dtype=np.float64)
    stereo[:, 0] = audio
    d = int(0.003 * SR)  # 3 ms delay on the right channel for width
    stereo[d:, 1] = audio[:-d]; stereo[:d, 1] = audio[:d]
    return np.clip(stereo, -1, 1)


def write_wav(path: str | Path, stereo: np.ndarray) -> Path:
    """Write a stereo float array as 16-bit PCM WAV."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (stereo * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return path


def make_soundtrack(path: str | Path, duration: float, bpm: int = 120,
                    key_moments: list[float] | None = None,
                    events: list[tuple[float, str]] | None = None) -> Path:
    """Synthesise the full soundtrack and write it to ``path``."""
    return write_wav(path, synth_music(duration, bpm, key_moments, events))
