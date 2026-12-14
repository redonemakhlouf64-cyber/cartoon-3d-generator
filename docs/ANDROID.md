# Android (Termux + proot) guide

Android is the **control plane**: writing ideas, planning, testing, git and
GitHub. Blender rendering happens on GitHub Actions. This is deliberate — Blender
is not available for Android/Termux and emulating x86 Blender on a phone is slow
and fragile.

## 1. Install the essentials

```bash
pkg update
pkg install python git gh openssh ffmpeg unzip
```

`gh auth login` (GitHub.com → HTTPS → browser or token). Then:

```bash
git clone https://github.com/<you>/cartoon-3d-generator.git
cd cartoon-3d-generator
```

If OpenCode runs inside a Linux proot (Debian/Ubuntu), keep the project in a
shared path and open that directory; Termux and the proot can both see
`~/downloads` if you bind it. OpenCode itself is only used for editing and
running the Python planner/tests — no Blender is required.

## 2. Plan and test on the phone

```bash
python3 -m unittest discover -s tests -v
python3 scripts/pipeline.py --idea "طفل صغير يركب دراجة في قرية" \
    --duration 40 --preset preview --plan-only
```

This writes `output/story.json` and `output/plan.json`. Inspect them; they are the
exact contract used by the renderer.

## 3. Trigger a render

```bash
gh workflow run render.yml \
  -f idea="A little girl dances with a friendly fox in a sunset meadow" \
  -f duration=40 \
  -f preset=preview \
  -f shards=4 \
  -f validate=true

gh run list --workflow render.yml --limit 3
gh run watch
```

Download the artifact:

```bash
gh run download --name cartoon-video --dir ~/cartoon
ls -lh ~/cartoon
```

`gh run download` also works with the run ID for older runs.

## 4. Iterate cheaply

* Use `preview` (480×854) while tuning the idea and look.
* Keep `shards` at 4–6. More shards shorten wall-clock time but increase
  per-job overhead and artifact traffic.
* `validate=true` catches broken scenes in ~1–2 minutes instead of discovering
  it after a long render.
* If a render fails, open the failed job's `debug-shard_XX` artifact:
  `blender_shard_XX.log`, `render_shard_XX.json`, `validate.log/png` and
  optionally `scene_shot01.blend`.

## 5. Practical phone notes

* Keep the screen awake / disable battery optimisation while polling runs:
  `termux-wake-lock`.
* Public repositories have free Actions minutes and artifact storage; prefer a
  public repo for this project.
* Do not commit `renders/`, `output/`, `.blend` files or videos; `.gitignore`
  already excludes them.
* Running Blender locally is optional and **not supported on Android** by design.
  Linux desktop users can render locally (see README).

## 6. Editing the generator on Android

The pure-Python half (`story_generator`, `scene_planner`, `shards`, tests) runs
fine under Termux Python. Blender-only modules (`character_generator`,
`environment_generator`, `animation_engine`, `camera_system`,
`lighting_system`, `render`) are syntax-checked with `python3 -m py_compile`
but can only be executed by Blender on a Linux machine or CI.

A safe loop is:

```bash
python3 -m py_compile scripts/*.py
python3 -m unittest discover -s tests -v
git add -A && git commit -m "tune story grammar"
git push
gh workflow run render.yml -f idea="..." -f preset=preview
```
