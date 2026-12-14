"""Host-side orchestrator for Cartoon 3D Generator (no Blender import).

Creates the story + plan, runs Blender (if installed), and encodes frames to MP4
with FFmpeg.  On Android/Termux use ``--plan-only``; rendering happens on GitHub
Actions.

Examples:
    python scripts/pipeline.py --idea "A boy meets a giraffe" --plan-only
    python scripts/pipeline.py --idea "..." --render            # needs Blender
    python scripts/pipeline.py --assemble --plan output/plan.json --frames renders --out cartoon.mp4
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from c3d_config import (  # noqa: E402
    OUTPUT_DIR, RENDERS_DIR, ROOT, ensure_dirs, get_logger, load_config,
    load_json, save_json, setup_logging,
)
from scene_planner import plan_story  # noqa: E402
from story_generator import build_story  # noqa: E402

LOG = get_logger("pipeline")
QUALITY_BY_PRESET = {"preview": 0.6, "standard": 0.8, "final": 1.0}


def find_blender(explicit: str | None = None) -> str | None:
    for candidate in (explicit, os.environ.get("BLENDER_BIN"), shutil.which("blender")):
        if candidate and Path(candidate).exists():
            return candidate
    for candidate in ("/usr/bin/blender", "/usr/local/bin/blender",
                      "/opt/blender/blender", str(ROOT / "blender" / "blender")):
        if Path(candidate).exists():
            return candidate
    return None


def find_ffmpeg() -> str | None:
    return shutil.which("ffmpeg") or ("/usr/bin/ffmpeg" if Path("/usr/bin/ffmpeg").exists() else None)


def prepare(idea: str, duration: float | None, preset: str, shards: int | None,
            config: dict) -> tuple[dict, dict]:
    video = config.get("video", {})
    ensure_dirs()
    story = build_story(
        idea,
        duration=duration or video.get("default_seconds", 40),
        fps=int(video.get("fps", 24)),
        min_seconds=float(video.get("min_seconds", 30)),
        max_seconds=float(video.get("max_seconds", 60)),
    )
    plan = plan_story(story, config, preset=preset, shards=shards)
    save_json(OUTPUT_DIR / "story.json", story)
    save_json(OUTPUT_DIR / "plan.json", plan)
    LOG.info("Story + plan ready: %s (%s, %d frames, %d shards)",
             story["title"], story["language"], plan["frame_count"], len(plan["shards"]))
    return story, plan


def _stream(cmd: list[str], log_path: Path) -> int:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    LOG.info("Running: %s", " ".join(cmd))
    with log_path.open("a", encoding="utf-8", errors="replace") as log:
        log.write("\n$ " + " ".join(cmd) + "\n")
        log.flush()
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, errors="replace")
        assert process.stdout is not None
        for line in process.stdout:
            sys.stdout.write(line)
            log.write(line)
        return process.wait()


def render(plan_path: Path, blender: str, start: int | None, end: int | None,
           out_dir: Path, preset: str, save_blend: bool = False) -> int:
    plan = load_json(plan_path)
    start = int(start if start is not None else plan["frame_start"])
    end = int(end if end is not None else plan["frame_end"])
    cmd = [blender, "-b", "--python", str(ROOT / "scripts" / "render.py"), "--",
           "--plan", str(plan_path), "--start", str(start), "--end", str(end),
           "--out", str(out_dir), "--quality", str(QUALITY_BY_PRESET.get(preset, 0.7)),
           "--manifest", str(OUTPUT_DIR / f"render_{start:04d}_{end:04d}.json")]
    if save_blend:
        cmd.append("--save-blend")
    return _stream(cmd, OUTPUT_DIR / "blender.log")


def validate(plan_path: Path, blender: str) -> int:
    cmd = [blender, "-b", "--python", str(ROOT / "scripts" / "validate_scene.py"), "--",
           "--plan", str(plan_path), "--out", str(OUTPUT_DIR / "validate.png")]
    return _stream(cmd, OUTPUT_DIR / "validate.log")


def assemble(plan_path: Path | None, frames_dir: Path, out_video: Path,
             config: dict, fps: int | None = None) -> int:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        LOG.error("FFmpeg is not installed. Install it with: pkg install ffmpeg")
        return 2
    plan = load_json(plan_path) if plan_path and Path(plan_path).exists() else None
    if not frames_dir.exists():
        LOG.error("Frames directory %s does not exist", frames_dir)
        return 2
    frames = sorted(frames_dir.glob("frame_*.png"))
    if not frames:
        LOG.error("No frame_*.png files found in %s", frames_dir)
        return 2
    start_number = int(plan["frame_start"]) if plan else int(frames[0].stem.split("_")[-1])
    expected = int(plan["frame_count"]) if plan else len(frames)
    if len(frames) != expected:
        LOG.error("Frame count mismatch: %d files, expected %d", len(frames), expected)
        return 3

    enc = config.get("encoding", {})
    fps = int(fps or (plan["fps"] if plan else config.get("video", {}).get("fps", 24)))
    out_video.parent.mkdir(parents=True, exist_ok=True)
    pattern = str(frames_dir / "frame_%04d.png")
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "warning",
        "-framerate", str(fps), "-start_number", str(start_number), "-i", pattern,
        "-c:v", str(enc.get("codec", "libx264")),
        "-preset", str(enc.get("preset", "slow")),
        "-crf", str(enc.get("crf", 18)),
        "-pix_fmt", str(enc.get("pix_fmt", "yuv420p")),
        "-movflags", "+faststart",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-r", str(fps), str(out_video),
    ]
    code = _stream(cmd, OUTPUT_DIR / "ffmpeg.log")
    if code != 0:
        return code
    try:
        probe = subprocess.run([ffmpeg.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries",
                                "format=duration,size", "-of", "default=noprint_wrappers=1",
                                str(out_video)], capture_output=True, text=True)
        LOG.info("Encoded %s (%s)", out_video, probe.stdout.strip() or "size unknown")
    except FileNotFoundError:
        LOG.info("Encoded %s (%d bytes)", out_video, out_video.stat().st_size)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cartoon 3D Generator pipeline")
    parser.add_argument("--idea", default=os.environ.get("VIDEO_IDEA"))
    parser.add_argument("--duration", type=float, default=None)
    parser.add_argument("--preset", default="preview", choices=["preview", "standard", "final"])
    parser.add_argument("--shards", type=int, default=None)
    parser.add_argument("--plan-only", action="store_true", help="Only write story.json + plan.json")
    parser.add_argument("--render", action="store_true", help="Render after planning (needs Blender)")
    parser.add_argument("--validate", action="store_true", help="Build shot 1 and render a test still")
    parser.add_argument("--assemble", action="store_true", help="Encode existing frames to MP4")
    parser.add_argument("--frames", default=str(RENDERS_DIR))
    parser.add_argument("--out", default="cartoon.mp4")
    parser.add_argument("--plan", default=str(OUTPUT_DIR / "plan.json"))
    parser.add_argument("--blender", default=None)
    parser.add_argument("--start", type=int, default=None)
    parser.add_argument("--end", type=int, default=None)
    parser.add_argument("--save-blend", action="store_true")
    args = parser.parse_args(argv)

    setup_logging()
    config = load_config()
    ensure_dirs()
    plan_path = Path(args.plan)

    if args.assemble:
        return assemble(plan_path if plan_path.exists() else None, Path(args.frames),
                        Path(args.out), config)

    if not args.idea:
        parser.error("--idea is required (or set VIDEO_IDEA)")
    story, plan = prepare(args.idea, args.duration, args.preset, args.shards, config)
    if args.plan_only:
        print(f"Story: {OUTPUT_DIR / 'story.json'}")
        print(f"Plan : {plan_path} ({plan['frame_count']} frames, {len(plan['shots'])} shots)")
        return 0

    blender = find_blender(args.blender)
    if not blender:
        LOG.error("Blender is not installed on this device. Planning succeeded; render with:")
        LOG.error("  GitHub Actions, or a Linux machine with Blender 4.5 LTS.")
        LOG.error("Android is the control plane only (see docs/ANDROID.md).")
        return 2

    if args.validate:
        code = validate(plan_path, blender)
        if code != 0:
            LOG.error("Scene validation failed; aborting before the expensive render")
            return code

    if args.render or not args.plan_only:
        code = render(plan_path, blender, args.start, args.end, RENDERS_DIR / "frames",
                      args.preset, save_blend=args.save_blend)
        if code != 0:
            return code

    if args.render:
        code = assemble(plan_path, RENDERS_DIR / "frames", Path(args.out), config)
        if code != 0:
            return code
        print(f"Video: {Path(args.out).resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
