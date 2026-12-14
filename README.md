# Cartoon 3D Generator

Turn a one-line story idea in **Arabic or English** into a finished, vertical,
stylised 3D cartoon video — fully automatically, using only free and
open-source software.

```text
TEXT IDEA → STORY → SHOT PLAN → CHARACTERS → ENVIRONMENT
          → ANIMATION → CYCLES RENDER (sharded) → FFMPEG → MP4
```

* **Blender 4.5 LTS** (pinned, checksum-verified) for modelling, rigging,
  animation and rendering.
* **Python** for the procedural generator and the pipeline.
* **FFmpeg** for H.264 encoding.
* **GitHub Actions** for the actual rendering, sharded across parallel jobs.
* **No paid APIs, no subscriptions, no commercial assets, no GPU required.**

Example click: **Actions → Cartoon 3D render → Run workflow**
with `A little boy runs through a beautiful green forest while a friendly giraffe follows him.`

---

## What is actually implemented

| Requirement | Implementation |
| --- | --- |
| Story from text (EN/AR) | `scripts/story_generator.py` — bilingual keyword/structure parser, deterministic, no NLP dependency |
| Automatic scene planning | `scripts/scene_planner.py` — 5-beat story arc → shots, paths, camera language, frame ranges |
| Reusable 3D characters | `scripts/character_generator.py` — 18 species, empty-based FK rigs, faces, hair, clothing, eyelids, brows, jaw |
| Environments | `scripts/environment_generator.py` — forest, meadow, mountains, village, desert, river, garden, road, procedural terrain/grass/flowers/trees/houses/water/clouds |
| Animation | `scripts/animation_engine.py` — walk, run, jump, play, dance, doze, explore, graze, talk, look, fly, swim, blink, head turns |
| Cinematic camera | `scripts/camera_system.py` — 9:16 framing from character height, crane/push-in/follow/low-orbit/orbit-out, handheld drift, DOF |
| Lighting | `scripts/lighting_system.py` — soft sun, sky gradient, fill + rim, morning/day/sunset/night, moon and stars |
| Rendering | `scripts/render.py` — headless Cycles CPU, per-shot scenes, shard frame ranges, manifests, optional `.blend` |
| CI | `.github/workflows/render.yml` — plan → validate → sharded render → concat encode → artifact |
| Android | planning/testing/git/OpenCode on the phone; rendering on Actions ([docs/ANDROID.md](docs/ANDROID.md)) |

The original starter script is **not deleted**: `scripts/create_scene.py` remains
as a backwards-compatible entry point that now delegates to the modular renderer.

---

## Quick start (GitHub Actions)

1. Push this repository to GitHub (public repos get free Actions minutes).
2. Open **Actions → Cartoon 3D render → Run workflow**.
3. Fill in:
   * **idea** — Arabic or English.
   * **duration** — 30–60 seconds (default 40).
   * **preset** — `preview` (480×854), `standard` (720×1280) or `final` (1080×1920).
   * **shards** — parallel render jobs (default 4, max 8 recommended).
   * **validate** — renders a cheap test still before the full render.
4. Download the **cartoon-video** artifact when the run finishes.

With the GitHub CLI:

```bash
gh workflow run render.yml \
  -f idea="طفل صغير يركض في غابة بينما تتبعه زرافة" \
  -f duration=40 -f preset=preview -f shards=4
gh run watch
gh run download --name cartoon-video
```

Rendering is split into contiguous frame ranges. Every shard builds only the
shots that intersect its range, renders PNG frames with globally unique frame
numbers, uploads them, and the final job concatenates the frames in order and
encodes H.264. If one shard fails, the others still finish and the failed shard
uploads Blender/validation logs, manifests and a debugging `.blend`.

---

## Local usage (Linux with Blender 4.5 + FFmpeg)

```bash
# Plan only (works anywhere, including Android)
python3 scripts/pipeline.py --idea "A curious girl meets a shy deer" --preset preview --plan-only

# Full render + encode
python3 scripts/pipeline.py --idea "A curious girl meets a shy deer" \
    --preset preview --render --out cartoon.mp4

# Validate the generated scene first (fast, one still)
python3 scripts/pipeline.py --idea "..." --preset preview --validate --plan-only
blender -b --python scripts/validate_scene.py -- --plan output/plan.json
```

The legacy command is still supported:

```bash
VIDEO_IDEA="A boy meets a giraffe" blender -b --python scripts/create_scene.py
```

Requirements: Blender **4.5 LTS** (4.2+ works), FFmpeg, Python 3.9+ for the
planner/tests. Blender ships its own Python, so no extra packages are needed.

---

## Android / Termux

Do **not** install Blender on the phone. Android is the authoring and control
device; GitHub Actions renders. Full instructions: [docs/ANDROID.md](docs/ANDROID.md).

```bash
python3 -m unittest discover -s tests -v      # pure-Python test suite
python3 scripts/pipeline.py --idea "..." --plan-only
gh workflow run render.yml -f idea="..." -f preset=preview
```

---

## Quality defaults

| Setting | Preview (CI default) | Final |
| --- | --- | --- |
| Resolution | 480×854 | 1080×1920 |
| Frame rate | 24 fps | 24 fps |
| Duration | 30–60 s | 30–60 s |
| Engine | Cycles CPU | Cycles CPU |
| Samples | 16 + OIDN denoise | 48 + OIDN denoise |
| Codec | H.264 / yuv420p / faststart | same |

Why Cycles instead of EEVEE? GitHub-hosted runners have no GPU; EEVEE Next needs
a working OpenGL 4.3+ context, which is unreliable in headless CI. Cycles CPU is
slower but deterministic and dependable. Lighting, soft shadows, ambient
occlusion and bounces therefore come from real path tracing.

Everything is tunable in [`config/default.json`](config/default.json): presets,
samples, shards, encoding CRF, colour management. Blender runs headless:
`blender -b --python scripts/render.py`.

---

## Characters

Procedural species (see `scripts/species_catalog.py`):

* **Humanoids:** boy, girl, child, man, woman
* **Quadrupeds:** giraffe, elephant, rabbit, cat, dog, lion, bear, fox, deer,
  horse, cow, sheep
* **Birds:** bird

Each character gets:

* a reusable FK rig (hips, chest, neck, head, jaw, shoulders/elbows/wrists,
  thighs/knees/ankles, tail/wings as appropriate),
* expressive eyes with pupils, glints, eyelids and brows,
* a smiling mouth that opens when talking/eating,
* hair or ears/horns/antlers/trunks/manes/wool/spots by species,
* clothing, shoes and a seeded colour palette.

Rigs are built from empties with mesh parts parented 1:1 to each joint. This is
deliberately skinning-free: it is lighter, has zero auto-weight failures, and is
completely deterministic in headless Blender.

## Environments

`forest`, `meadow`, `mountain`, `village`, `desert`, `river`, `garden`, `road`,
each composed from procedural terrain, merged grass/flowers, round or pine
trees, rocks, mountains with snow caps, clouds, dunes, cacti, houses, fences,
roads, and water. The plot stage is kept clear, trees are clustered toward the
background, and a few foreground elements create depth.

## Story and plan JSON

```text
output/story.json   # title, cast, 5 scenes, localized descriptions, frame ranges
output/plan.json    # shots, actors + paths, camera per shot, resolution, shards
```

Both are plain JSON and are uploaded as CI artifacts, so a render can be
reproduced exactly from the plan (`seed` is derived from the idea hash, not from
Python's randomized `hash()`).

---

## Project layout

```text
.github/
  workflows/render.yml        # plan → render matrix → encode → artifacts
  scripts/install_blender.sh  # pinned Blender download + SHA-256 verification
config/default.json           # resolutions, presets, shards, encoding
scripts/
  c3d_config.py               # paths, config merging, logging, JSON helpers
  species_catalog.py          # species metadata + bilingual aliases
  story_generator.py          # text idea → structured story
  scene_planner.py            # story → shot plan + shard ranges
  shards.py                   # frame-range sharding + Actions matrix
  blender_utils.py            # materials, primitives, parenting helpers
  character_generator.py      # procedural rigged characters
  environment_generator.py    # procedural environments
  animation_engine.py         # locomotion, gestures, expressions, blinks
  camera_system.py            # framing and camera moves
  lighting_system.py          # sky, sun, fill, rim, night/moon/stars
  render.py                   # headless shot builder + renderer
  validate_scene.py           # fast CI smoke test (build + 1 still + pixel check)
  pipeline.py                 # host orchestrator (no Blender import)
  create_scene.py             # legacy entry point
tests/test_pipeline.py        # 19 pure-Python tests
docs/ANDROID.md               # Termux workflow
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Covers bilingual detection (including Arabic prefixes/diacritics and English
word boundaries), deterministic generation, 30–60 s clamping, plan contiguity,
shard coverage, preset lookup and Arabic JSON round-trips. The CI workflow runs
these before planning, and `validate_scene.py` additionally renders one real
still and checks that it is not blank.

---

## Honest limitations

* This is a **procedural animation system**, not a text-to-video neural model.
  The idea drives cast, environment, action, mood, time of day and shot
  selection through a deterministic story grammar.
* Videos are **silent**. No paid voice/music assets are bundled; adding audio is
  a separate, optional step.
* On-screen text (titles/captions) is intentionally omitted because reliable
  Arabic shaping requires font files that are not bundled.
* The characters are stylised primitives (spheres, ellipsoids, cones), not
  sculpted production meshes. The style target is clean, soft, toy-like 3D.
* Render time on a free 4-core runner is the real constraint. A 40 s preview in
  4 shards is typically minutes per shard; a 1080×1920 final costs considerably
  more. Use `preview` while iterating, then `final` with more shards.
* Estimation: a 40 s preview is roughly 960 frames; each CPU shard renders
  ~240 of them. Runtime depends heavily on runner speed and scene density.

## License

MIT — see [LICENSE](LICENSE).
