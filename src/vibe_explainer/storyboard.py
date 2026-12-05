"""Storyboard parsing and validation.

A storyboard is JSON::

    {
      "title": "Chasing the Dragon",
      "bpm": 128,
      "duration": 60,
      "scenes": [
        {"id": "hook", "start": 0, "end": 3.75, "title": "追龙",
         "lines": ["一个王，", "被同一个人打了三次。"],
         "accent": "#FFC442", "kind": "title",
         "facts": ["2016-04-02 Shenzhen: Adesanya lost by UD"]}
      ]
    }

``kind`` is a rendering hint, one of ``title``, ``duel``, ``count``,
``ko``, ``close`` or ``card`` (default). ``facts`` are plain strings
shown as small captions — they must be verifiable facts, never invented
quotes. ``data`` is an optional free-form dict (e.g. count targets).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

KINDS = {"title", "duel", "count", "ko", "close", "card"}
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
DEFAULT_ACCENTS = ["#FFC442", "#56DCFF", "#FF4040", "#5AE68C", "#C792EA", "#FF8A3D"]


class StoryboardError(ValueError):
    """Raised when a storyboard fails validation."""


@dataclass
class Scene:
    id: str
    start: float
    end: float
    title: str = ""
    lines: list[str] = field(default_factory=list)
    accent: str = "#FFC442"
    kind: str = "card"
    facts: list[str] = field(default_factory=list)
    data: dict = field(default_factory=dict)

    @property
    def duration(self) -> float:
        return self.end - self.start

    def local_time(self, t: float) -> float:
        return t - self.start

    def progress(self, t: float) -> float:
        if self.duration <= 0:
            return 0.0
        return min(1.0, max(0.0, (t - self.start) / self.duration))


@dataclass
class Storyboard:
    title: str
    bpm: int = 120
    duration: float = 0.0
    scenes: list[Scene] = field(default_factory=list)

    def scene_at(self, t: float) -> Scene | None:
        for scene in self.scenes:
            if scene.start <= t < scene.end:
                return scene
        return self.scenes[-1] if self.scenes and t >= self.scenes[-1].end else None

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "bpm": self.bpm,
            "duration": self.duration,
            "scenes": [
                {
                    "id": s.id, "start": s.start, "end": s.end,
                    "title": s.title, "lines": s.lines, "accent": s.accent,
                    "kind": s.kind, "facts": s.facts, "data": s.data,
                }
                for s in self.scenes
            ],
        }


def _require(obj: dict, key: str, where: str):
    if key not in obj:
        raise StoryboardError(f"{where}: missing required field '{key}'")
    return obj[key]


def parse_scene(raw: dict, index: int) -> Scene:
    where = f"scene[{index}]"
    if not isinstance(raw, dict):
        raise StoryboardError(f"{where}: must be an object")
    sid = _require(raw, "id", where)
    start = _require(raw, "start", where)
    end = _require(raw, "end", where)
    if not isinstance(sid, str) or not sid.strip():
        raise StoryboardError(f"{where}: 'id' must be a non-empty string")
    if not isinstance(start, (int, float)) or not isinstance(end, (int, float)):
        raise StoryboardError(f"{where} '{sid}': start/end must be numbers")
    if start < 0:
        raise StoryboardError(f"{where} '{sid}': start must be >= 0")
    if end <= start:
        raise StoryboardError(f"{where} '{sid}': end ({end}) must be > start ({start})")
    lines = raw.get("lines", [])
    if not isinstance(lines, list) or not lines or not all(isinstance(x, str) and x for x in lines):
        raise StoryboardError(f"{where} '{sid}': 'lines' must be a non-empty list of strings")
    accent = raw.get("accent", DEFAULT_ACCENTS[index % len(DEFAULT_ACCENTS)])
    if not isinstance(accent, str) or not _HEX.match(accent):
        raise StoryboardError(f"{where} '{sid}': 'accent' must be a #RRGGBB colour, got {accent!r}")
    kind = raw.get("kind", "card")
    if kind not in KINDS:
        raise StoryboardError(f"{where} '{sid}': unknown kind {kind!r}, expected one of {sorted(KINDS)}")
    facts = raw.get("facts", [])
    if not isinstance(facts, list) or not all(isinstance(x, str) for x in facts):
        raise StoryboardError(f"{where} '{sid}': 'facts' must be a list of strings")
    data = raw.get("data", {})
    if not isinstance(data, dict):
        raise StoryboardError(f"{where} '{sid}': 'data' must be an object")
    return Scene(id=sid, start=float(start), end=float(end),
                 title=str(raw.get("title", "")), lines=list(lines),
                 accent=accent, kind=kind, facts=list(facts), data=data)


def parse_storyboard(raw: dict) -> Storyboard:
    """Validate a decoded-JSON storyboard dict and return a Storyboard."""
    if not isinstance(raw, dict):
        raise StoryboardError("storyboard must be a JSON object")
    title = _require(raw, "title", "storyboard")
    if not isinstance(title, str) or not title.strip():
        raise StoryboardError("storyboard: 'title' must be a non-empty string")
    bpm = raw.get("bpm", 120)
    if not isinstance(bpm, int) or not 40 <= bpm <= 220:
        raise StoryboardError(f"storyboard: 'bpm' must be an integer in 40..220, got {bpm!r}")
    raw_scenes = _require(raw, "scenes", "storyboard")
    if not isinstance(raw_scenes, list) or not raw_scenes:
        raise StoryboardError("storyboard: 'scenes' must be a non-empty list")
    scenes = [parse_scene(s, i) for i, s in enumerate(raw_scenes)]
    ids = [s.id for s in scenes]
    if len(set(ids)) != len(ids):
        raise StoryboardError(f"storyboard: duplicate scene ids: {ids}")
    scenes.sort(key=lambda s: s.start)
    if scenes[0].start != 0:
        raise StoryboardError(f"storyboard: first scene must start at 0, got {scenes[0].start}")
    for prev, cur in zip(scenes, scenes[1:]):
        if cur.start < prev.end:
            raise StoryboardError(
                f"storyboard: scenes '{prev.id}' and '{cur.id}' overlap "
                f"({prev.start}-{prev.end} vs {cur.start}-{cur.end})")
    duration = raw.get("duration")
    total = scenes[-1].end
    if duration is None:
        duration = total
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise StoryboardError("storyboard: 'duration' must be a positive number")
    if abs(float(duration) - total) > 0.01:
        raise StoryboardError(
            f"storyboard: 'duration' ({duration}) does not match last scene end ({total})")
    return Storyboard(title=title, bpm=bpm, duration=float(duration), scenes=scenes)


def load_storyboard(path: str | Path) -> Storyboard:
    """Load and validate a storyboard JSON file."""
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise StoryboardError(f"{path}: invalid JSON: {exc}") from exc
    except OSError as exc:
        raise StoryboardError(f"{path}: cannot read file: {exc}") from exc
    return parse_storyboard(raw)


def save_storyboard(board: Storyboard, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(board.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path
