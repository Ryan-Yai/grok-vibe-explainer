"""Unit + end-to-end tests for vibe_explainer."""
import hashlib
import json
import math
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vibe_explainer.audio import synth_music, write_wav
from vibe_explainer.beats import BeatMap
from vibe_explainer.cli import main
from vibe_explainer.llm import GrokProvider, LocalProvider, ProviderError, parse_grok_response
from vibe_explainer.render import Renderer
from vibe_explainer.storyboard import StoryboardError, load_storyboard, parse_storyboard

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "demo.json"
FULL = ROOT / "examples" / "adesanya-pereira.json"


def demo_board():
    return load_storyboard(DEMO)


def test_storyboard_valid_demo_and_full():
    for path in (DEMO, FULL):
        board = load_storyboard(path)
        assert board.scenes[0].start == 0
        assert board.duration == board.scenes[-1].end
        assert all(s.end > s.start for s in board.scenes)


def test_storyboard_rejects_overlap_and_bad_accent():
    bad = {"title": "x", "bpm": 120, "duration": 4, "scenes": [
        {"id": "a", "start": 0, "end": 2, "lines": ["hi"], "accent": "#FFC442"},
        {"id": "b", "start": 1, "end": 4, "lines": ["hi"], "accent": "#FFC442"}]}
    with pytest.raises(StoryboardError, match="overlap"):
        parse_storyboard(bad)
    bad2 = {"title": "x", "bpm": 120, "duration": 2, "scenes": [
        {"id": "a", "start": 0, "end": 2, "lines": ["hi"], "accent": "red"}]}
    with pytest.raises(StoryboardError, match="accent"):
        parse_storyboard(bad2)
    with pytest.raises(StoryboardError, match="duration"):
        parse_storyboard({"title": "x", "bpm": 120, "duration": 99, "scenes": [
            {"id": "a", "start": 0, "end": 2, "lines": ["hi"]}]})


def test_beat_snap_and_times():
    beat = BeatMap(128)
    assert beat.beat == pytest.approx(0.46875)
    assert beat.snap(3.8) == pytest.approx(3.75)
    assert beat.snap(3.99) == pytest.approx(4.21875)
    times = beat.beat_times(1.0)
    assert times[0] == 0.0 and times[-1] == pytest.approx(0.9375)
    assert beat.pulse(0.0) == pytest.approx(1.0)


def test_local_provider_offline_and_grok_needs_key(monkeypatch):
    board = LocalProvider(bpm=120).generate("追龙\n2016 深圳\n2017 圣保罗", duration=10)
    assert len(board.scenes) >= 3 and board.duration > 0
    assert board.scenes[0].start == 0
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    with pytest.raises(ProviderError, match="XAI_API_KEY"):
        GrokProvider().generate("anything")
    # Fenced JSON from a model reply parses fine.
    board2 = parse_grok_response('```json\n{"title": "T", "bpm": 120, "duration": 2, '
                                 '"scenes": [{"id": "a", "start": 0, "end": 2, "lines": ["hi"]}]}\n```')
    assert board2.title == "T"


def test_frames_differ_across_time():
    r = Renderer(demo_board(), width=360, height=640, fps=10)
    f0 = r.draw_frame(0.0)
    f1 = r.draw_frame(5.0)
    f2 = r.draw_frame(9.5)
    assert f0.size == (360, 640)
    assert f0.tobytes() != f1.tobytes()
    assert f1.tobytes() != f2.tobytes()
    # Preview frames also differ.
    previews = r.preview_frames(3)
    hashes = [hashlib.md5(p.tobytes()).hexdigest() for p in previews]
    assert len(set(hashes)) == 3


def test_audio_wav_non_silent(tmp_path):
    stereo = synth_music(2.0, bpm=120, key_moments=[1.0], events=[(0.0, "chime")])
    assert stereo.shape == (88200, 2)
    assert np.max(np.abs(stereo)) > 0.1
    path = write_wav(tmp_path / "m.wav", stereo)
    with wave.open(str(path)) as w:
        assert w.getnchannels() == 2 and w.getframerate() == 44100
        assert w.getnframes() == 88200


def test_cli_end_to_end_demo(tmp_path):
    out = tmp_path / "demo.mp4"
    rc = main(["--storyboard", str(DEMO), "--out", str(out),
               "--preview-frames", "3", "--preview-dir", str(tmp_path / "preview"),
               "--fps", "10", "--width", "360", "--height", "640"])
    assert rc == 0
    assert out.exists() and out.stat().st_size > 10_000
    previews = sorted((tmp_path / "preview").glob("*.png"))
    assert len(previews) == 3
    hashes = [hashlib.md5(p.read_bytes()).hexdigest() for p in previews]
    assert len(set(hashes)) == 3
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                            "stream=codec_type,width,height,r_frame_rate,duration",
                            "-of", "json", str(out)], capture_output=True, text=True)
    info = json.loads(probe.stdout)
    kinds = {s["codec_type"] for s in info["streams"]}
    assert {"video", "audio"} <= kinds


def test_cli_local_topic(tmp_path):
    out = tmp_path / "topic.mp4"
    rc = main(["--topic", "追龙\n2016 深圳", "--provider", "local", "--seconds", "6",
               "--out", str(out), "--no-audio", "--fps", "10", "--width", "360", "--height", "640"])
    assert rc == 0 and out.exists()


def test_first_10s_truncates_storyboard(tmp_path):
    from vibe_explainer.cli import truncate_board
    from vibe_explainer.storyboard import load_storyboard

    board = load_storyboard(ROOT / "examples" / "adesanya-pereira.json")
    cut = truncate_board(board, 10.0)
    assert cut.duration == 10.0
    assert cut.scenes[0].start == 0
    assert cut.scenes[-1].end == 10.0
    assert all(s.start < 10.0 for s in cut.scenes)


def test_cli_first_10s(tmp_path):
    out = tmp_path / "first10.mp4"
    rc = main(["--storyboard", str(ROOT / "examples" / "adesanya-pereira.json"),
               "--out", str(out), "--first-10s",
               "--fps", "10", "--width", "360", "--height", "640"])
    assert rc == 0 and out.exists()
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                            "format=duration", "-of", "json", str(out)],
                           capture_output=True, text=True)
    dur = float(json.loads(probe.stdout)["format"]["duration"])
    assert 9.5 <= dur <= 10.5
