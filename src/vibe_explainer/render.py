"""Code-rendered frames: Pillow, frame by frame, vertical 1080x1920.

No generated real people, no photos. Everything on screen is drawn:
gradient backgrounds, big subtitles revealed one per beat, a self-drawing
line (dragon / timeline), moving stick-figure silhouettes for duels and
KOs, counting numbers, a progress bar with beat dots, and a slow zoom
inside every scene. Colours come from each scene's ``accent``.
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .beats import BeatMap
from .storyboard import Scene, Storyboard

DEFAULT_W, DEFAULT_H, DEFAULT_FPS = 1080, 1920, 30
WHITE = (245, 242, 230)
GOLD = (255, 196, 66)
GREY = (200, 200, 200)
DARK = (0, 0, 0)

_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
_SERIF = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"
_REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
_FALLBACK_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
_FALLBACK_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

_fonts: dict = {}


def _font_path(bold: bool, serif: bool) -> str:
    for cand in ((_SERIF if serif else _BOLD) if bold else _REG, _FALLBACK_BOLD if bold else _FALLBACK_REG):
        if Path(cand).exists():
            return cand
    return _FALLBACK_REG


def font(size: int, bold: bool = True, serif: bool = False):
    key = (size, bold, serif)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(_font_path(bold, serif), size)
    return _fonts[key]


def hex_to_rgb(hexstr: str) -> tuple[int, int, int]:
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _darken(rgb, factor: float = 0.25):
    return tuple(max(0, int(c * factor)) for c in rgb)


def _gradient(top, bottom, w: int, h: int) -> Image.Image:
    g = Image.new("RGB", (1, 256))
    px = g.load()
    for y in range(256):
        px[0, y] = tuple(int(top[i] + (bottom[i] - top[i]) * y / 255) for i in range(3))
    return g.resize((w, h))


class Renderer:
    """Renders a Storyboard to PIL frames."""

    def __init__(self, board: Storyboard, width: int = DEFAULT_W,
                 height: int = DEFAULT_H, fps: int = DEFAULT_FPS):
        self.board = board
        self.w, self.h, self.fps = width, height, fps
        self.beats = BeatMap(board.bpm)
        self._bgs: dict[str, Image.Image] = {}

    # -- helpers ---------------------------------------------------------
    def _bg(self, scene: Scene) -> Image.Image:
        if scene.id not in self._bgs:
            accent = hex_to_rgb(scene.accent)
            self._bgs[scene.id] = _gradient(_darken(accent, 0.12), _darken(accent, 0.38), self.w, self.h)
        return self._bgs[scene.id]

    def _txt(self, d, cx, y, s, size, fill, bold=True, serif=False, stroke=6):
        d.text((cx, y), s, font=font(size, bold, serif), fill=fill, anchor="ma",
               stroke_width=stroke, stroke_fill=DARK)

    def _lines(self, d, scene: Scene, lt: float, y0: int, size: int, fill=WHITE, gap: int = 130):
        """Reveal subtitle lines one per beat, centred."""
        beat = self.beats.beat
        for i, line in enumerate(scene.lines):
            if lt >= i * beat:  # appears on its beat
                self._txt(d, self.w // 2, y0 + i * gap, line, size, fill)

    def _particles(self, d, t: float, accent, n: int = 36):
        for i in range(n):
            x = ((i * 173 + t * (30 + i * 3)) % (self.w + 80)) - 40
            y = ((i * 311 - t * (22 + i * 2)) % (self.h + 80)) - 40
            r = 3 + (i % 4)
            d.ellipse([x - r, y - r, x + r, y + r], fill=accent)

    def _progress(self, d, t: float):
        w, h = self.w, self.h
        d.rectangle([60, h - 52, w - 60, h - 38], fill=(60, 60, 70))
        d.rectangle([60, h - 52, 60 + (w - 120) * (t / self.board.duration), h - 38], fill=GOLD)
        for bt in self.beats.beat_times(self.board.duration):
            x = 60 + (w - 120) * (bt / self.board.duration)
            d.ellipse([x - 3, h - 62, x + 3, h - 56], fill=GOLD)

    def _fighter(self, d, cx, cy, s, color, phase, punch=0.0, lean=0.0,
                 fallen=0.0, flip=False, zoom=1.0):
        """Stick-figure silhouette. cy = ground (feet). fallen 0..1 lies down."""
        W, H = self.w, self.h

        def Z(x, y):
            return (W / 2 + (x - W / 2) * zoom, H / 2 + (y - H / 2) * zoom)

        bob = math.sin(phase * 2) * 8 * s
        step = math.sin(phase) * 14 * s
        m = -1 if flip else 1
        pts = {
            "head": (m * lean * 30, -168 * s + bob),
            "sh": (m * lean * 18, -112 * s + bob),
            "hip": (0, -58 * s),
            "fF": (m * (22 * s + step), 0), "fB": (m * (-24 * s - step), -4 * s),
            "kF": (m * 18 * s, -28 * s), "kB": (m * -18 * s, -30 * s),
            "eF": (m * (34 * s + punch * 70 * s), -96 * s + bob + punch * 6 * s),
            "fiF": (m * (58 * s + punch * 110 * s), -100 * s + bob + punch * 10 * s),
            "eB": (m * -30 * s, -92 * s + bob), "fiB": (m * -52 * s, -78 * s + bob),
        }
        ang = fallen * math.radians(82) * (1 if not flip else -1)
        out = {}
        for k, (x, y) in pts.items():
            rx = x * math.cos(ang) - y * math.sin(ang)
            ry = x * math.sin(ang) + y * math.cos(ang)
            out[k] = Z(cx + rx, cy + ry)
        lw = max(6, int(13 * s))

        def line(a, b, wd=None):
            d.line([out[a], out[b]], fill=color, width=wd or lw)

        line("hip", "sh"); line("hip", "kF"); line("kF", "fF")
        line("hip", "kB"); line("kB", "fB")
        line("sh", "eF"); line("eF", "fiF", max(8, int(11 * s)))
        line("sh", "eB"); line("eB", "fiB", max(8, int(11 * s)))
        d.line([out["hip"], out["sh"]], fill=color, width=max(10, int(22 * s)))
        hx, hy = out["head"]; r = 26 * s
        d.ellipse([hx - r, hy - r, hx + r, hy + r], fill=color)
        for k in ("fiF", "fiB"):
            gx, gy = out[k]; gr = 15 * s
            d.ellipse([gx - gr, gy - gr, gx + gr, gy + gr],
                      fill=GOLD if k == "fiF" else color, outline=DARK, width=2)

    def _serpent(self, d, t, ybase, color, prog, zoom):
        """A self-drawing wavy line (dragon / timeline) across the frame."""
        W, H = self.w, self.h
        pts = []
        head_x = max(0.05, prog) * W
        for x in range(-40, int(head_x) + 41, 36):
            y = ybase + math.sin(x * 0.012 + t * 3.2) * 46 + math.sin(x * 0.03 - t * 2.0) * 14
            pts.append((W / 2 + (x - W / 2) * zoom, H / 2 + (y - H / 2) * zoom))
        if len(pts) > 1:
            d.line(pts, fill=color, width=20, joint="curve")
        hx, hy = pts[-1]
        d.ellipse([hx - 42, hy - 30, hx + 42, hy + 30], outline=color, width=10)
        d.polygon([(hx + 28, hy - 18), (hx + 72, hy - 34), (hx + 58, hy + 2)], fill=color)
        d.ellipse([hx + 8, hy - 12, hx + 22, hy + 2], fill=(255, 80, 80))

    def _count(self, d, scene: Scene, lt: float):
        """Count-up numbers for a 'count' scene: data.count_to=[39, 37]."""
        targets = scene.data.get("count_to") or [100]
        span = max(1.0, scene.duration * 0.6)
        p = min(1.0, lt / span)
        nums = [int(v * p) for v in targets]
        text = " - ".join(str(v) for v in nums)
        self._txt(d, self.w // 2, 620, text, 150, GOLD, serif=True, stroke=9)

    # -- main frame ------------------------------------------------------
    def draw_frame(self, t: float) -> Image.Image:
        board = self.board
        scene = board.scene_at(t) or board.scenes[-1]
        lt = scene.local_time(t)
        prog = scene.progress(t)
        zoom = 1.0 + 0.07 * prog
        accent = hex_to_rgb(scene.accent)
        img = self._bg(scene).copy()
        d = ImageDraw.Draw(img)
        pulse = self.beats.pulse(t)
        pr = 180 + pulse * 70
        pcx, pcy = self.w // 2, int(self.h * 0.55)
        d.ellipse([pcx - pr, pcy - pr, pcx + pr, pcy + pr], outline=GOLD, width=3)
        self._particles(d, t, accent)
        self._txt(d, self.w // 2, 170, scene.title or board.title, 88, accent, serif=True, stroke=7)
        if scene.facts:
            self._txt(d, self.w // 2, 300, scene.facts[0], 48, WHITE, stroke=5)

        if scene.kind == "title":
            self._serpent(d, t, 760, GOLD, max(0.05, prog), zoom)
            self._lines(d, scene, lt, 1080, 96)
        elif scene.kind == "duel":
            cx1 = 330 + math.sin(t * 1.4) * 28
            cx2 = 750 - math.sin(t * 1.4) * 28
            self._fighter(d, cx1, 1260, 1.7, (86, 200, 255), t * 2.2,
                          punch=0.35 + 0.3 * math.sin(t * 6), zoom=zoom)
            self._fighter(d, cx2, 1260, 1.75, (255, 120, 90), t * 2.2 + 3,
                          punch=0.35 + 0.3 * math.sin(t * 6 + 2), flip=True, zoom=zoom)
            self._lines(d, scene, lt, 1330, 88)
        elif scene.kind == "count":
            ko_at = scene.data.get("ko_at")
            if ko_at is not None and t >= ko_at:
                dt = t - ko_at
                ks = 180 + int(24 * math.exp(-dt * 3) * math.sin(dt * 14))
                self._txt(d, self.w // 2, 560, scene.data.get("ko_label", "KO"),
                          max(90, ks), (255, 64, 64), serif=True, stroke=10)
                self._lines(d, scene, lt, 1330, 88)
            else:
                self._count(d, scene, lt)
                self._lines(d, scene, lt, 820, 64)
        elif scene.kind == "ko":
            ko_at = scene.data.get("ko_at", scene.start + scene.duration * 0.6)
            if t < ko_at:
                self._fighter(d, 330, 1280, 1.55, (86, 200, 255), t * 1.2,
                              punch=0.05, lean=0.9, zoom=zoom)
                self._fighter(d, 750, 1260, 1.8, (255, 120, 90), t * 2.6,
                              punch=0.7, flip=True, zoom=zoom)
                self._lines(d, scene, lt, 1330, 88)
            else:
                dt = t - ko_at
                fallen = min(1.0, dt * 2.2)
                self._fighter(d, 360, 1300, 1.7, (86, 200, 255), t, fallen=fallen, zoom=zoom)
                self._fighter(d, 760, 1260, 1.8, (255, 120, 90), t * 0.6, punch=0.9, flip=True, zoom=zoom)
                ks = 200 + int(28 * math.exp(-dt * 3) * math.sin(dt * 14))
                self._txt(d, self.w // 2, 560, scene.data.get("ko_label", "KO"),
                          max(90, ks), (255, 64, 64), serif=True, stroke=10)
                self._lines(d, scene, lt, 1330, 88)
        elif scene.kind == "close":
            self._serpent(d, t, 700, GOLD, 1.0, zoom)
            self._lines(d, scene, lt, 1080, 100)
        else:  # card
            self._lines(d, scene, lt, 700, 88)
        if len(scene.facts) > 1:
            for i, fact in enumerate(scene.facts[1:3]):
                self._txt(d, self.w // 2, 1560 + i * 90, fact, 46, GREY, stroke=4)
        self._progress(d, t)
        d.text((60, self.h - 110), scene.id.upper(), font=font(36), fill=(180, 180, 180),
               anchor="la", stroke_width=3, stroke_fill=DARK)
        return img

    def frames(self, t0: float = 0.0, t1: float | None = None):
        """Yield frames from t0 to t1 (default: whole storyboard)."""
        t1 = self.board.duration if t1 is None else t1
        n = int(round((t1 - t0) * self.fps))
        for i in range(n):
            yield self.draw_frame(t0 + i / self.fps)

    def preview_frames(self, count: int = 3) -> list[Image.Image]:
        """Evenly spaced frames across the video (for thumbnails / checks)."""
        if count <= 1:
            return [self.draw_frame(0.0)]
        return [self.draw_frame(self.board.duration * i / (count - 1) * 0.999)
                for i in range(count)]
