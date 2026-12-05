"""Pipe raw Pillow frames to ffmpeg (libx264 + AAC) and mux audio."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Iterable, Iterator

from PIL import Image

DEFAULT_CRF = 20


def encode_video(frames: Iterable[Image.Image], out: str | Path, fps: int = 30,
                 audio: str | Path | None = None, crf: int = DEFAULT_CRF,
                 preset: str = "medium") -> Path:
    """Encode ``frames`` (RGB PIL images, all the same size) to ``out``.

    Frames are streamed to ffmpeg stdin as rawvideo, so a 60 s video
    never holds all frames in memory. If ``audio`` is given it is muxed
    in (trimmed to the video length with ``-shortest``).
    """
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    iterator: Iterator[Image.Image] = iter(frames)
    try:
        first = next(iterator)
    except StopIteration:
        raise ValueError("encode_video: no frames to encode")
    w, h = first.size
    cmd = ["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{w}x{h}", "-r", str(fps), "-i", "-"]
    if audio:
        cmd += ["-i", str(audio)]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", preset,
            "-crf", str(crf), "-movflags", "+faststart"]
    if audio:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
    else:
        cmd += ["-an"]
    cmd += [str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        for img in _chain_first(first, iterator):
            if img.mode != "RGB":
                img = img.convert("RGB")
            proc.stdin.write(img.tobytes())
    except BrokenPipeError:
        pass
    finally:
        try:
            proc.stdin.close()
        except (BrokenPipeError, ValueError):
            pass
    stderr = proc.stderr.read()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed (rc={proc.returncode}): {stderr.decode(errors='replace')[-500:]}")
    return out


def _chain_first(first, rest):
    yield first
    yield from rest
