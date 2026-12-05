# SOP — How to make a vibe-knowledge explainer video with Grok

> **Built with Grok Bot — I'm a loyal Grok Bot user.**
> **用 Grok Bot 做的 —— 我是 Grok Bot 的忠实用户。**

This is the standard operating procedure (SOP) this repo implements. It
follows the 4-step method from 小冯不意why's *Vibe知识大赏* tutorial —
**spec first, beat-sync, synthesised SFX, first-10-seconds test** — polished
and packaged here as a reusable tool, with **Grok (Grok API / Grok Build)**
doing the writing at every step. It is not a raw copy of the tutorial: the
steps are the same, the packaging, prompts, code and example are this
repo's own.

The tutorial's reference implementation used Opus 5.5. This repo shows the
**same workflow, same effect, done with Grok** — Grok writes the storyboard
and the animation code, and code draws every frame. No generated real
people, no photos, no stock footage.

**Outcome of following this SOP:** a vertical 1080×1920, 30 fps video,
55–65 seconds for a full episode, large Chinese subtitles, one fixed music
track, every cut on a heavy beat, one synthesised sound per key action.
The worked example in this repo is 追龙 — Adesanya vs Pereira
(`examples/adesanya-pereira.json`, 60 s, 128 BPM).

---

## Step 1 — 定规格 (Spec first)

**Goal:** fix every technical choice *before* any content is written, so
the model and the renderer agree on the same contract.

| Item | Spec (do not change per video) |
|---|---|
| Format | Vertical 1080×1920, 30 fps, H.264 + AAC |
| Voiceover | **None** — subtitles carry the story |
| Subtitles | Large Chinese, one short line per beat, max ~8 characters per line |
| Music | **One fixed track**, synthesised in code at the storyboard BPM |
| People | **No generated real people** — every visual is drawn by code |
| Length | Full episode 55–65 s; test cut 10 s (Step 4) |

### Grok prompt — Step 1 (spec + storyboard)

Use this in Grok chat, Grok Build, or via the API (`--provider grok`,
`src/vibe_explainer/llm.py:SYSTEM_PROMPT`). Paste it verbatim, then add
your topic on the last line:

```text
You write storyboards for code-rendered explainer videos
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

Topic: <your topic, e.g. Adesanya vs Pereira: the four-fight rivalry>
```

**Check before moving on:** the JSON parses, the first scene starts at 0,
scenes are contiguous, every `fact` is verifiable. This repo validates it
for you (`storyboard.parse_storyboard` rejects overlaps, bad colours and
duration mismatches).

### Grok prompt — animation code for a new scene kind

Grok doesn't just write the storyboard — it writes the animation. To add
a scene kind, ask Grok for a renderer function in the style of
`src/vibe_explainer/render.py` (`Renderer.draw_frame`, scene kinds
`title` / `duel` / `count` / `ko` / `close` / `card`):

```text
Write a Python Pillow renderer function for a new scene kind in my
code-rendered explainer generator (1080x1920, 30fps, black background,
gold accent #FFC442). The function signature is
draw_kind(d, scene, local_time, progress, zoom) where d is an
ImageDraw object. It must animate continuously — objects moving,
scaling or rotating every frame, never a static slide — and it must
use only vector primitives (lines, arcs, polygons, text), no images,
no real people. Include: <describe the scene, e.g. "a belt flying
off and spinning across the screen on a title loss">.
Return only the function, with a one-line comment explaining the motion.
```

Drop the returned function into `render.py`, add its kind to
`storyboard.KINDS`, add a test, and re-run Step 4.

---

## Step 2 — 卡点 (Beat-sync: analyse the music first)

**Goal:** the music's beat grid is the edit timeline. No cut, no subtitle
reveal, no camera move happens off-beat.

1. Pick the BPM first (this repo: **128 BPM** for 追龙).
   One beat = `60 / BPM` seconds (128 BPM → **0.46875 s**).
2. List the heavy-beat times before writing any scene:
   `0.00, 0.47, 0.94, 1.41, …` — `beats.BeatMap(board.bpm).beat_times(duration)`.
3. Snap every scene boundary to that grid
   (`beats.snap_scenes_to_beats`). In the 追龙 example the boundaries are
   0, 3.75, 13.125, 24.375, 38.4375, 52.5, 60 — all multiples of 0.46875.
4. Reveal subtitle lines one per beat; flash a pulse ring on each beat;
   slow-zoom the camera 1.00 → 1.07 inside each scene so the picture is
   always moving.

### Grok prompt — Step 2 (beat analysis)

```text
Analyse this music before I cut the video. BPM: 128.
List every heavy-beat time in seconds for a 60-second track, and for
each scene in the storyboard below, tell me which beat its start and
end should snap to so every visual change lands on a heavy beat.
If a scene boundary is off-beat, move it to the nearest beat and say
what changed. Return a table: scene id | original start-end |
snapped start-end | beats covered.
Storyboard: <paste the storyboard JSON from Step 1>
```

**Check before moving on:** every scene start/end is a multiple of the
beat length. If Grok moves a boundary, re-validate the storyboard
(`parse_storyboard` enforces contiguity).

---

## Step 3 — 配音效 (Synthesised SFX, one per key action)

**Goal:** every key action gets a sound, synthesised in code — never a
downloaded clip. The bigger the moment, the bigger the sound.

| Action | Sound (`src/vibe_explainer/audio.py`) | When |
|---|---|---|
| Punch / hit | Short low thud (`_thud`) | On the beat of the punch |
| KO / TKO | Bell (`_bell`) + thud, after a 1.5 s riser | `data.ko_at`, riser starts 1.5 s before |
| Scene change / title card | Bright chime (`_chime`) | Scene start, on the beat |
| Belt lost / regained | Whoosh (riser + noise sweep) | On the beat of the belt moment |
| Score counting (39–37) | Tick every 0.25 s | While the numbers count up |
| Music bed | Kick + snare + hats + bass, Am–F–C–G pads | Every beat, whole video |

### Grok prompt — Step 3 (SFX list)

```text
For the storyboard below, list every key action that needs a sound
effect, one per action, in this format: time (seconds, on a heavy
beat) | action | sound type (thud / bell / chime / whoosh / tick /
riser) | how strong (1-3). Rules: a KO gets a 1.5-second riser before
it and a bell on it; a punch gets a thud; every scene change gets a
chime; counting gets a tick every 0.25 seconds. Do not suggest
downloaded audio — all sounds are synthesised in code.
Storyboard: <paste the storyboard JSON from Step 1>
```

**Check before moving on:** every `ko_at` in the storyboard has a riser
starting 1.5 s before it (`beats.riser_before`), and every SFX time is
on the beat grid. The renderer plays them from `audio.make_soundtrack`.

---

## Step 4 — 试片 (First-10-seconds test, then section by section)

**Goal:** never render a full minute blind. Prove the first 10 seconds,
fix it, then advance one section at a time.

```bash
# 1. Render the first 10 seconds only
python -m vibe_explainer --storyboard examples/adesanya-pereira.json \
    --out out/first-10s.mp4 --first-10s --preview-frames 3

# 2. Watch it and check every frame moves: extract frames 1 s apart
#    and confirm they differ; check subtitles are legible, cuts land
#    on beats, SFX hit on the KO. Fix the worst problem, re-render.
# 3. Render the next section (e.g. scenes up to 24.375 s), check, fix.
# 4. Only then render the full video:
python -m vibe_explainer --storyboard examples/adesanya-pereira.json \
    --out out/adesanya-pereira.mp4
```

**Pass criteria for a 10-second test:**

- [ ] Every 0.5 s-apart frame pair differs (picture truly moves, not text slides)
- [ ] Subtitles legible at 1080×1920, no clipping, no overlap
- [ ] Every cut lands on a heavy beat (check against the Step 2 table)
- [ ] SFX audible on the key action, riser audible before a KO
- [ ] No invented facts on screen — every date/score matches the source

**If a section fails, fix that section only and re-test it** — do not
re-render the whole video to fix one scene.

---

## Worked example — 追龙 (Adesanya vs Pereira)

`examples/adesanya-pereira.json` — 60 s, 128 BPM, 6 scenes, verified
facts only (no invented quotes):

| Scene | Time | What happens |
|---|---|---|
| hook | 0–3.75 | "一个王，被同一个人打了三次。" Dragon line draws itself |
| 2016 · 深圳 | 3.75–13.125 | UD loss, 0-1 — silhouettes circling, Adesanya unconvinced |
| 2017 · 圣保罗 | 13.125–24.375 | R3 KO by a short left hook, 0-2 — hook arc, impact flash, shake, KO stamp |
| 2022 · 纽约 | 24.375–38.4375 | Led 39-37 after 4 rounds, R5 2:01 TKO, belt lost, 0-3 — score counts up, belt flies off |
| 2023 · 迈阿密 | 38.4375–52.5 | R2 4:21 KO, belt regained — counter-punch, three-arrow bow |
| close | 52.5–60 | Overall 3-1, MMA 1-1 — "这条龙，他追了七年。" |

Run it with Step 4 first, then full:

```bash
python -m vibe_explainer --storyboard examples/adesanya-pereira.json \
    --out out/first-10s.mp4 --first-10s
python -m vibe_explainer --storyboard examples/adesanya-pereira.json \
    --out out/adesanya-pereira.mp4
```

## Grok vs the tutorial's model

The tutorial used Opus 5.5 for the same 4 steps. This repo uses **Grok**
— Grok API for storyboard + animation-code generation
(`src/vibe_explainer/llm.py`, `GrokProvider`, xAI OpenAI-compatible API,
model from `GROK_MODEL`, default `grok-4`), Grok Build for the coding
workflow, and Grok Bot as the assistant that built it (see the note at
the top of this file and the README). A local provider
(`LocalProvider`, `--provider local`) is included so the tool still runs
with no API key — it is a fallback for testing, not the intended path.
