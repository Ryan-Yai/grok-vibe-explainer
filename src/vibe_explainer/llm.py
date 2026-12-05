"""Storyboard providers: Grok (xAI) and an offline local provider.

GrokProvider talks to the xAI OpenAI-compatible API
(https://api.x.ai/v1/chat/completions). Model and key come from the
environment — ``GROK_MODEL`` (default ``grok-4``) and ``XAI_API_KEY`` —
never from code, never committed. If the key is missing or the request
fails, it raises :class:`ProviderError` with a plain message; callers
can fall back to :class:`LocalProvider`, which needs no key at all.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

from .beats import BeatMap, snap_scenes_to_beats
from .storyboard import DEFAULT_ACCENTS, Storyboard, StoryboardError, parse_storyboard

GROK_API_URL = "https://api.x.ai/v1/chat/completions"
DEFAULT_MODEL = "grok-4"
DEFAULT_TIMEOUT = 60

SYSTEM_PROMPT = """You write storyboards for code-rendered explainer videos \
(vibe-knowledge / vibe知识大赏 style: no real people, every scene drawn by code).
Return ONLY a JSON object with this shape:
{"title": str, "bpm": int (100-140), "duration": number,
 "scenes": [{"id": str, "start": number, "end": number, "title": str,
   "lines": [str, ...], "accent": "#RRGGBB",
   "kind": "title"|"duel"|"count"|"ko"|"close"|"card",
   "facts": [str, ...], "data": {}}]}
Rules:
- First scene starts at 0; scenes are contiguous, no overlaps or gaps.
- Scene boundaries should be multiples of the beat (60/bpm seconds).
- lines: short subtitle lines, revealed one per beat, max ~8 characters each in Chinese.
- facts: ONLY verified facts (dates, scores, places). NEVER invent quotes, dialogue, or numbers.
- Keep the total duration 45-75 seconds unless the user asks otherwise.
- data: optional, e.g. {"count_to": [39, 37]} for a "count" scene.
"""


class ProviderError(RuntimeError):
    """The provider could not produce a storyboard."""


@dataclass
class GrokProvider:
    """Generate a storyboard with Grok via the xAI API."""

    model: str | None = None
    api_key: str | None = None
    timeout: int = DEFAULT_TIMEOUT
    api_url: str = GROK_API_URL

    def __post_init__(self):
        self.model = self.model or os.environ.get("GROK_MODEL", DEFAULT_MODEL)
        self.api_key = self.api_key or os.environ.get("XAI_API_KEY")

    def generate(self, topic: str, duration: float | None = None) -> Storyboard:
        if not self.api_key:
            raise ProviderError(
                "XAI_API_KEY is not set. Export it (export XAI_API_KEY=...) "
                "or use --provider local for the offline demo.")
        try:
            import requests
        except ImportError as exc:  # pragma: no cover
            raise ProviderError("The 'requests' package is required for the Grok provider.") from exc
        user_prompt = f"Topic: {topic}\n"
        if duration:
            user_prompt += f"Total duration: about {duration} seconds.\n"
        user_prompt += "Write the storyboard JSON. Use verified facts only."
        try:
            resp = requests.post(
                self.api_url,
                headers={"Authorization": f"Bearer {self.api_key}",
                         "Content-Type": "application/json"},
                json={"model": self.model,
                      "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                                   {"role": "user", "content": user_prompt}],
                      "temperature": 0.7},
                timeout=self.timeout,
            )
        except Exception as exc:
            raise ProviderError(f"Could not reach the xAI API: {exc}") from exc
        if resp.status_code != 200:
            raise ProviderError(
                f"xAI API returned HTTP {resp.status_code}: {resp.text[:300]}")
        try:
            content = resp.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, ValueError) as exc:
            raise ProviderError(f"Unexpected xAI API response: {resp.text[:300]}") from exc
        return parse_grok_response(content)

    # Backwards-friendly alias
    def generate_storyboard(self, topic: str, duration: float | None = None) -> Storyboard:
        return self.generate(topic, duration)


_FENCE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)


def parse_grok_response(content: str) -> Storyboard:
    """Extract JSON from a model reply (bare JSON or ```json fenced) and validate it."""
    text = content.strip()
    match = _FENCE.search(text)
    if match:
        text = match.group(1).strip()
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProviderError(f"Grok did not return valid storyboard JSON: {exc}") from exc
    try:
        return parse_storyboard(raw)
    except StoryboardError as exc:
        raise ProviderError(f"Grok returned an invalid storyboard: {exc}") from exc


class LocalProvider:
    """Offline storyboard builder — no API key, no network.

    Splits a plain-text topic/outline into scenes: one hook scene, one
    scene per outline line (or per sentence), and a closing scene.
    Scene lengths are snapped to the beat grid so cuts stay on-beat.
    This is what the demo and the tests use.
    """

    def __init__(self, bpm: int = 120):
        self.bpm = bpm

    def generate(self, topic: str, duration: float | None = None) -> Storyboard:
        beat = BeatMap(self.bpm)
        # Outline lines: split on newlines / sentence punctuation, drop empties.
        parts = [p.strip() for p in re.split(r"[\n。；;.!?]+", topic) if p.strip()]
        title = parts[0] if parts else "Explainer"
        body = parts[1:] if len(parts) > 1 else [title]
        total = duration or 10.0
        # 3 scenes for a short demo, otherwise hook + one per body line + close.
        n_body = max(1, min(len(body), 6))
        scene_len = beat.snap_up(total / (n_body + 2))
        if scene_len <= 0:
            scene_len = beat.beat * 4
        scenes: list[dict] = []
        t = 0.0
        scenes.append({
            "id": "hook", "start": t, "end": round(t + scene_len, 6),
            "title": title, "lines": [title], "accent": DEFAULT_ACCENTS[0],
            "kind": "title", "facts": [], "data": {},
        })
        t += scene_len
        for i, line in enumerate(body[:n_body]):
            scenes.append({
                "id": f"scene-{i + 1}", "start": round(t, 6),
                "end": round(t + scene_len, 6),
                "title": line[:20], "lines": [line],
                "accent": DEFAULT_ACCENTS[(i + 1) % len(DEFAULT_ACCENTS)],
                "kind": "duel" if i % 2 == 0 else "card",
                "facts": [], "data": {},
            })
            t += scene_len
        scenes.append({
            "id": "close", "start": round(t, 6), "end": round(t + scene_len, 6),
            "title": title, "lines": ["完", title],
            "accent": DEFAULT_ACCENTS[3], "kind": "close", "facts": [], "data": {},
        })
        total = scenes[-1]["end"]
        scenes = snap_scenes_to_beats(scenes, self.bpm)
        return parse_storyboard({
            "title": title, "bpm": self.bpm, "duration": scenes[-1]["end"],
            "scenes": scenes,
        })

    def generate_storyboard(self, topic: str, duration: float | None = None) -> Storyboard:
        return self.generate(topic, duration)


def get_provider(name: str, **kwargs):
    """Return a provider by name: ``grok`` or ``local``."""
    if name == "grok":
        return GrokProvider(**kwargs)
    if name == "local":
        return LocalProvider(**kwargs)
    raise ProviderError(f"Unknown provider {name!r}; use 'grok' or 'local'.")
