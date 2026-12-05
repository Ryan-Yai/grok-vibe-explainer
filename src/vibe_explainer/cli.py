"""CLI: vibe-explainer

Examples:
  vibe-explainer --storyboard examples/demo.json --out out/demo.mp4
  vibe-explainer --topic "Adesanya vs Pereira" --provider grok --out out/ap.mp4
  vibe-explainer --topic "追龙" --provider local --seconds 10 --out out/demo.mp4
  vibe-explainer --storyboard examples/demo.json --preview-frames 3 --preview-dir out/preview
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from .audio import make_soundtrack
from .beats import BeatMap
from .llm import ProviderError, get_provider
from .render import Renderer
from .storyboard import Storyboard, StoryboardError, load_storyboard, save_storyboard
from .video import encode_video


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="vibe-explainer",
        description="Grok-powered code-rendered explainer-video generator (vertical, beat-synced).")
    p.add_argument("--storyboard", help="Path to a storyboard JSON file.")
    p.add_argument("--topic", help="Topic/outline text; a storyboard is generated from it.")
    p.add_argument("--provider", choices=["grok", "local"], default="local",
                   help="Storyboard provider (default: local, offline).")
    p.add_argument("--bpm", type=int, default=None, help="Override storyboard BPM.")
    p.add_argument("--duration", "--seconds", type=float, default=None, dest="duration",
                   help="Target duration in seconds (only with --topic).")
    p.add_argument("--out", required=True, help="Output MP4 path.")
    p.add_argument("--no-audio", action="store_true", help="Render silent video.")
    p.add_argument("--first-10s", action="store_true",
                   help="Render only the first 10 seconds (SOP step 4: test first, "
                        "then render section by section).")
    p.add_argument("--preview-frames", type=int, default=0,
                   help="Also save N preview PNG frames.")
    p.add_argument("--preview-dir", default=None,
                   help="Directory for preview frames (default: <out-dir>/preview).")
    p.add_argument("--fps", type=int, default=30, help="Frames per second (default 30).")
    p.add_argument("--width", type=int, default=1080, help="Frame width (default 1080).")
    p.add_argument("--height", type=int, default=1920, help="Frame height (default 1920).")
    p.add_argument("--save-storyboard", default=None,
                   help="Save the generated storyboard JSON here (only with --topic).")
    return p


def load_or_generate(args) -> Storyboard:
    if args.storyboard and args.topic:
        raise SystemExit("Use only one of --storyboard and --topic.")
    if args.storyboard:
        return load_storyboard(args.storyboard)
    if args.topic:
        provider = get_provider(args.provider)
        board = provider.generate(args.topic, duration=args.duration)
        if args.save_storyboard:
            save_storyboard(board, args.save_storyboard)
        return board
    raise SystemExit("Provide --storyboard or --topic.")


def truncate_board(board: Storyboard, seconds: float = 10.0) -> Storyboard:
    """Clip a storyboard to its first ``seconds`` (SOP step 4).

    Scenes starting at/after the cut are dropped; a scene straddling
    the cut is clipped to end at the cut. The result stays valid:
    first scene still starts at 0, duration equals the last scene end.
    """
    from dataclasses import replace

    scenes = []
    for scene in board.scenes:
        if scene.start >= seconds:
            break
        scenes.append(replace(scene, end=min(scene.end, seconds)))
    if not scenes:
        raise StoryboardError("storyboard has no scene in the first "
                              f"{seconds:g} seconds")
    return replace(board, duration=seconds, scenes=scenes)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        board = load_or_generate(args)
    except (StoryboardError, ProviderError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.first_10s:
        board = truncate_board(board, 10.0)
        print("First-10-seconds test: rendering 0-10s only (SOP step 4).")
    if args.bpm is not None:
        board.bpm = args.bpm
    beats = BeatMap(board.bpm)
    print(f"Storyboard: {board.title} | {board.duration:.2f}s | "
          f"{len(board.scenes)} scenes | {board.bpm} BPM "
          f"(beat {beats.beat:.4f}s, {len(beats.beat_times(board.duration))} beats)")
    renderer = Renderer(board, width=args.width, height=args.height, fps=args.fps)
    out = Path(args.out)
    audio_path = None
    tmpdir = None
    if not args.no_audio:
        key_moments = [s.data.get("ko_at") for s in board.scenes
                       if s.kind == "ko" and s.data.get("ko_at")]
        events = [(s.start, "chime") for s in board.scenes]
        tmpdir = tempfile.TemporaryDirectory()
        audio_path = make_soundtrack(Path(tmpdir.name) / "music.wav",
                                     board.duration, board.bpm,
                                     key_moments=key_moments, events=events)
    try:
        encode_video(renderer.frames(), out, fps=args.fps, audio=audio_path)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        if tmpdir is not None:
            tmpdir.cleanup()
    print(f"Wrote {out} ({out.stat().st_size / 1e6:.2f} MB)")
    if args.preview_frames:
        preview_dir = Path(args.preview_dir) if args.preview_dir else out.parent / "preview"
        preview_dir.mkdir(parents=True, exist_ok=True)
        for i, frame in enumerate(renderer.preview_frames(args.preview_frames)):
            path = preview_dir / f"frame-{i + 1}.png"
            frame.save(path)
            print(f"Preview: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
