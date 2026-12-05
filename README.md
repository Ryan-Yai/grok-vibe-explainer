# Grok Vibe Explainer

> **Built with Grok Bot — I'm a loyal Grok Bot user.**
> **用 Grok Bot 做的 —— 我是 Grok Bot 的忠实用户。**

**Built with Grok / Grok API / Grok Build.** A Grok-powered code-rendered explainer-video generator.
**Grok 驱动的代码渲染解说视频生成器。**

Give it a topic — **Grok writes the storyboard and the animation code**, and every frame is drawn in
code (Pillow, frame by frame): animated title cards, self-drawing lines,
moving silhouettes, counting numbers, beat-synced cuts. No generated real
people, no photos, no stock footage. The output is a vertical 1080×1920,
30 fps video with synthesised music and sound effects — the
*vibe-knowledge / vibe知识大赏* style.

> The workflow in this repo follows the 4-step method from 小冯不意why's
> *Vibe知识大赏* tutorial — spec first, beat-sync, synthesised SFX,
> first-10-seconds test — polished and packaged here as a reusable tool,
> with Grok doing the writing. See [docs/SOP.md](docs/SOP.md) for the full
> SOP and the exact Grok prompts for each step.

给它一个主题，Grok 写分镜脚本，每一帧都由代码绘制：动态标题卡、自己画出来的线条、
移动的人形剪影、数字滚动、卡点剪辑。没有 AI 生成的真人，没有照片，没有素材库。
输出是竖屏 1080×1920、30fps、带合成音乐和音效的视频 —— vibe知识大赏风格。

## The 4-step method / 四步法

This repo implements 小冯不意why's 4-step *Vibe知识大赏* method, with Grok
in the writing seat at every step. Full SOP + exact Grok prompts:
**[docs/SOP.md](docs/SOP.md)**.

1. **定规格 (Spec first)** — 1080×1920 vertical, 30 fps, **no voiceover**,
   large Chinese subtitles, one fixed music track.
2. **卡点 (Beat-sync)** — Grok / the tool analyses the music first (BPM and
   where each heavy beat lands); **every scene change lands on a heavy beat**.
3. **配音效 (Synthesised SFX)** — one synthesised sound per key action
   (punch thud, KO bell, chime, whoosh, riser) — no downloaded audio.
4. **试片 (First-10-seconds test)** — render and check the first 10 seconds
   first (`--first-10s`), fix it, then render section by section to the full video.

```bash
# Step 4: test the first 10 seconds first
python -m vibe_explainer --storyboard examples/adesanya-pereira.json \
    --out out/first-10s.mp4 --first-10s
# Then the full 60 seconds, section by section
python -m vibe_explainer --storyboard examples/adesanya-pereira.json \
    --out out/adesanya-pereira.mp4
```

## Why this exists / 为什么做这个

Short-form explainers about famous rivalries and events (e.g. Adesanya vs
Pereira) are usually edited by hand. This tool turns the whole pipeline —
research outline → storyboard → beat-synced visuals → music → video —
into one command, with Grok doing the writing and code doing the drawing.

## Quick start / 快速开始

```bash
git clone https://github.com/Ryan-Yai/grok-vibe-explainer.git
cd grok-vibe-explainer
pip install -r requirements.txt
# Offline demo — no API key needed / 离线演示，不需要 key
python -m vibe_explainer --storyboard examples/demo.json \
    --out examples/output/demo-10s.mp4 --preview-frames 3
```

The demo is 10 seconds, 1080×1920, 30 fps, with audio.

## Grok provider / Grok 模式

Set your xAI API key (never commit it — see `.gitignore`):

```bash
export XAI_API_KEY=your-xai-api-key
export GROK_MODEL=grok-4        # optional, grok-4 is the default
python -m vibe_explainer --topic "Adesanya vs Pereira: the four-fight rivalry" \
    --provider grok --out out/adesanya-pereira.mp4
```

Grok is called through the xAI OpenAI-compatible API
(`https://api.x.ai/v1/chat/completions`). The system prompt tells it to
return storyboard JSON only, with **verified facts only — no invented
quotes or numbers** — and the result is validated before rendering.
If the key is missing or the API fails, the CLI errors out with a plain
message; use `--provider local` for the offline fallback.

## CLI usage / 命令行

```
vibe-explainer --storyboard examples/demo.json --out out/demo.mp4
vibe-explainer --topic "追龙" --provider local --seconds 10 --out out/demo.mp4
vibe-explainer --storyboard examples/adesanya-pereira.json --out out/full.mp4
vibe-explainer --storyboard examples/demo.json --out out/silent.mp4 --no-audio
vibe-explainer --storyboard examples/demo.json --out out/demo.mp4 \
    --preview-frames 3 --preview-dir out/preview
```

| Flag | Meaning |
|---|---|
| `--storyboard` | Path to a storyboard JSON file |
| `--topic` | Topic/outline text; a storyboard is generated from it |
| `--provider grok\|local` | Storyboard provider (default `local`) |
| `--bpm` | Override storyboard BPM |
| `--duration` / `--seconds` | Target duration with `--topic` |
| `--out` | Output MP4 path |
| `--first-10s` | Render only the first 10 seconds (SOP step 4: test first) |
| `--no-audio` | Render silent video |
| `--preview-frames N` | Also save N preview PNG frames |
| `--fps`, `--width`, `--height` | Frame rate / size (defaults 30, 1080, 1920) |
| `--save-storyboard` | Save the generated storyboard JSON |

## Storyboard format / 分镜格式

```json
{
  "title": "追龙 Chasing the Dragon",
  "bpm": 128,
  "duration": 60,
  "scenes": [
    {"id": "2017", "start": 13.125, "end": 24.375,
     "title": "2017 · 圣保罗",
     "lines": ["短左勾拳", "生涯首次被 KO", "0 - 2"],
     "accent": "#FF4040", "kind": "ko",
     "facts": ["2017-03-04 São Paulo: Pereira KO'd Adesanya in round 3"],
     "data": {"ko_at": 22.03125, "ko_label": "KO"}}
  ]
}
```

- `kind`: `title` | `duel` | `count` | `ko` | `close` | `card` — a rendering hint.
- `lines`: subtitle lines, revealed one per beat.
- `facts`: verifiable facts shown as captions. Never invented quotes.
- `data`: optional extras, e.g. `{"count_to": [39, 37]}` for a `count` scene.
- Scenes must start at 0, be contiguous, and not overlap; `duration`
  must equal the last scene's end.

`examples/adesanya-pereira.json` is a real 60-second storyboard for the
Adesanya vs Pereira rivalry, with verified facts only:
2016-04-02 Shenzhen UD loss (0-1); 2017-03-04 São Paulo R3 KO (0-2);
2022-11-12 UFC 281 New York, led 39-37 after 4 rounds, R5 2:01 TKO,
belt lost (0-3); 2023-04-08 UFC 287 Miami R2 4:21 KO, belt regained;
overall 3-1, MMA 1-1.

## Beat-sync method / 卡点方法

- One beat = `60 / BPM` seconds (128 BPM → 0.46875 s).
- Every scene boundary is snapped to the beat grid (`beats.BeatMap.snap`),
  so cuts land on the music.
- Subtitle lines appear one per beat; a pulse ring flashes on each beat.
- Risers start 1.5 s before key moments (KOs) and climax exactly on them.
- Music is synthesised in code (kick/snare/hats/bass over an Am–F–C–G
  pad cycle) at the same BPM, so audio and video share one clock.

## Layout / 结构

```
src/vibe_explainer/
  storyboard.py  parse/validate storyboard JSON
  llm.py         GrokProvider (xAI API) + LocalProvider (offline)
  beats.py       BPM -> beat times, snapping, risers
  render.py      Pillow frame-by-frame renderer (1080x1920, 30fps)
  audio.py       numpy-synthesised music + SFX -> WAV
  video.py       pipe raw frames to ffmpeg (libx264 + AAC)
  cli.py         argparse CLI
examples/
  adesanya-pereira.json   real 60s storyboard (verified facts only)
  demo.json               10s, 3-scene demo storyboard
  output/demo-10s.mp4     rendered demo video (+ preview PNGs)
tests/                    pytest: validation, beats, rendering, audio, CLI
```

## Requirements

- Python 3.10+, Pillow, numpy, requests
- `ffmpeg` + `ffprobe` on PATH (for encoding / verification)

```bash
pip install -r requirements.txt
pytest -q
```

## Roadmap / 路线图

- [ ] More scene kinds (timeline, map, chart) driven by `data`
- [ ] Grok video-model B-roll as an optional layer (still code-first)
- [ ] Auto-upload / draft posting (with human confirmation)
- [ ] Web UI for editing the storyboard before rendering

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Ryan Li.
