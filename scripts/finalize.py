"""Mux rendered PNG frames, the original audio mix and burned-in Arabic captions.

This runs on the host (no Blender needed) and fails loudly if the result does not
match the requested duration, resolution, frame count or audio streams.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from c3d_config import get_logger, load_json, setup_logging  # noqa: E402

LOG = get_logger("finalize")


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    LOG.info("Running: %s", " ".join(cmd))
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, errors="replace")


def _probe(path: Path) -> dict:
    proc = _run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                 "-of", "json", str(path)])
    if proc.returncode != 0:
        raise RuntimeError(proc.stdout)
    return json.loads(proc.stdout)


def verify(path: Path, plan: dict, min_seconds: float = 8.0,
           max_seconds: float = 10.0) -> tuple[bool, list[str]]:
    data = _probe(path)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float(data.get("format", {}).get("duration", 0.0))
    checks: list[str] = []
    ok = True

    def check(condition: bool, message: str) -> None:
        nonlocal ok
        checks.append(("PASS " if condition else "FAIL ") + message)
        ok = ok and condition

    check(video is not None, "video stream present")
    check(audio is not None, "audio stream present")
    if video:
        check(int(video.get("width", 0)) == int(plan["width"]),
              f"width {video.get('width')} == plan {plan['width']}")
        check(int(video.get("height", 0)) == int(plan["height"]),
              f"height {video.get('height')} == plan {plan['height']}")
        check(video.get("codec_name") == "h264", f"video codec {video.get('codec_name')} is h264")
        check(video.get("pix_fmt") == "yuv420p", f"pixel format {video.get('pix_fmt')}")
        rate = video.get("r_frame_rate", "0/1")
        try:
            num, den = [int(x) for x in rate.split("/")]
            fps = num / max(1, den)
        except ValueError:
            fps = 0.0
        check(abs(fps - float(plan["fps"])) < 0.01, f"frame rate {fps:g} == plan {plan['fps']}")
    if audio:
        check(audio.get("codec_name") == "aac", f"audio codec {audio.get('codec_name')} is aac")
        check(int(audio.get("sample_rate", 0)) == 48000,
              f"audio sample rate {audio.get('sample_rate')}")
    check(min_seconds <= duration <= max_seconds,
          f"duration {duration:.3f}s within {min_seconds}-{max_seconds}s")
    check(abs(duration - float(plan["duration_seconds"])) < 0.15,
          f"duration {duration:.3f}s matches plan {plan['duration_seconds']}s")
    check(path.stat().st_size > 200_000, f"file size {path.stat().st_size} bytes")
    return ok, checks


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", default="output/demo_plan.json")
    parser.add_argument("--frames", default="frames")
    parser.add_argument("--audio", default="assets/audio/johny_mix.wav")
    parser.add_argument("--ass", default="assets/captions/johny.ass")
    parser.add_argument("--fontdir", default="assets/fonts")
    parser.add_argument("--out", default="johny_sugar_preview.mp4")
    parser.add_argument("--crf", type=int, default=18)
    parser.add_argument("--verify-dir", default="output/verify")
    parser.add_argument("--report", default="output/verify.txt")
    args = parser.parse_args(argv)

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        LOG.error("ffmpeg/ffprobe not found")
        return 2
    plan = load_json(args.plan)
    frames_dir = Path(args.frames)
    frames = sorted(frames_dir.glob("frame_*.png"))
    expected = int(plan["frame_count"])
    if len(frames) != expected:
        LOG.error("Frame count mismatch: %d files, expected %d", len(frames), expected)
        return 3
    audio = Path(args.audio)
    ass = Path(args.ass)
    if not audio.exists():
        LOG.error("Audio mix not found: %s", audio)
        return 3
    if not ass.exists():
        LOG.error("Caption file not found: %s", ass)
        return 3

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    filters = []
    if ass.exists():
        ass_arg = str(ass).replace("\\", "/").replace(":", "\\:")
        font_arg = str(args.fontdir).replace("\\", "/").replace(":", "\\:")
        filters.append(f"ass={ass_arg}:fontsdir={font_arg}")
    vf = ",".join(filters) if filters else "null"
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-framerate", str(plan["fps"]), "-start_number", str(plan["frame_start"]),
        "-i", str(frames_dir / "frame_%04d.png"),
        "-i", str(audio),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "slow", "-crf", str(args.crf),
        "-pix_fmt", "yuv420p",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-shortest", "-movflags", "+faststart",
        "-t", f"{plan['duration_seconds']:.3f}",
        str(out),
    ]
    proc = _run(cmd)
    if proc.returncode != 0:
        LOG.error("FFmpeg failed:\n%s", proc.stdout[-4000:])
        return proc.returncode
    LOG.info("Encoded %s (%.1f MB)", out, out.stat().st_size / 1e6)

    ok, checks = verify(out, plan)
    Path(args.verify_dir).mkdir(parents=True, exist_ok=True)
    for i, t in enumerate((0.8, 4.4, 8.2)):
        frame_path = Path(args.verify_dir) / f"check_{i}.png"
        _run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", str(t),
              "-i", str(out), "-frames:v", "1", str(frame_path)])
    loud = _run(["ffmpeg", "-hide_banner", "-i", str(out), "-af", "volumedetect",
                 "-f", "null", "-"])
    mean = re.search(r"mean_volume: ([-\d.]+) dB", loud.stdout)
    peak = re.search(r"max_volume: ([-\d.]+) dB", loud.stdout)
    checks.append(f"INFO mean_volume={mean.group(1) if mean else '?'} dB "
                  f"max_volume={peak.group(1) if peak else '?'} dB")

    report = "\n".join(checks) + "\n"
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(report, encoding="utf-8")
    print(report)
    print(f"VIDEO: {out.resolve()}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
