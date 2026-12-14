"""Build the original music, SFX, Moroccan-Darija voice track and ASS captions.

Everything is synthesised locally or spoken by the free edge-tts service; no
paid library, sample pack or commercial music is used.  The music and sound
effects are generated from scratch by this file, so the mix is original.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import random
import shutil
import subprocess
import sys
import wave
from pathlib import Path

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from c3d_config import get_logger, load_json, setup_logging  # noqa: E402

LOG = get_logger("audio")
SR = 48000
TWO_PI = 2.0 * math.pi


# --------------------------------------------------------------------- helpers
def _new_buffer(seconds: float) -> list[float]:
    return [0.0] * int(round(seconds * SR))


def _add(buffer: list[float], start: float, samples: list[float], gain: float = 1.0,
         pan: float = 0.0) -> None:
    """Add a mono signal to one channel buffer (pan is kept for API symmetry)."""
    del pan
    offset = int(round(start * SR))
    for i, value in enumerate(samples):
        idx = offset + i
        if 0 <= idx < len(buffer):
            buffer[idx] += value * gain


def _write_stereo(path: Path, left: list[float], right: list[float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    peak = max(1e-9, max(abs(v) for v in left), max(abs(v) for v in right))
    scale = min(1.0, 0.88 / peak)
    with wave.open(str(path), "wb") as fh:
        fh.setnchannels(2)
        fh.setsampwidth(2)
        fh.setframerate(SR)
        frames = bytearray()
        for a, b in zip(left, right):
            frames += int(max(-1.0, min(1.0, a * scale)) * 32767).to_bytes(2, "little", signed=True)
            frames += int(max(-1.0, min(1.0, b * scale)) * 32767).to_bytes(2, "little", signed=True)
        fh.writeframes(bytes(frames))


def _read_mono(path: Path) -> list[float]:
    with wave.open(str(path), "rb") as fh:
        channels = fh.getnchannels()
        width = fh.getsampwidth()
        raw = fh.readframes(fh.getnframes())
    if width != 2:
        raise ValueError(f"Expected 16-bit WAV, got {width * 8}-bit")
    total = len(raw) // 2
    values = [int.from_bytes(raw[i * 2:i * 2 + 2], "little", signed=True) / 32768.0
              for i in range(total)]
    if channels == 2:
        values = [(values[i] + values[i + 1]) * 0.5 for i in range(0, len(values) - 1, 2)]
    return values


def _stereo_from_mono(mono: list[float]) -> tuple[list[float], list[float]]:
    return list(mono), list(mono)


# ----------------------------------------------------------------------- music
def _pluck(freq: float, dur: float, damping: float = 0.994, amp: float = 0.30) -> list[float]:
    period = max(2, int(round(SR / freq)))
    rng = random.Random(int(freq * 1000) % 99991)
    buffer = [rng.uniform(-1.0, 1.0) for _ in range(period)]
    out: list[float] = []
    idx = 0
    count = int(dur * SR)
    for i in range(count):
        current = buffer[idx]
        nxt = buffer[(idx + 1) % period]
        buffer[idx] = (current + nxt) * 0.5 * damping
        idx = (idx + 1) % period
        env = min(1.0, i / (0.004 * SR)) * math.exp(-2.4 * i / max(1, count))
        out.append(current * amp * env)
    return out


def _sine(freq: float, dur: float, amp: float, decay: float = 0.0) -> list[float]:
    count = int(dur * SR)
    out = []
    for i in range(count):
        t = i / SR
        env = math.exp(-decay * t) if decay else 1.0
        out.append(math.sin(TWO_PI * freq * t) * amp * env)
    return out


def _kick() -> list[float]:
    count = int(0.20 * SR)
    out = []
    phase = 0.0
    for i in range(count):
        t = i / SR
        freq = 105.0 - 55.0 * (i / count)
        phase += TWO_PI * freq / SR
        out.append(math.sin(phase) * math.exp(-22.0 * t) * 0.65)
    return out


def _noise_burst(dur: float, amp: float, decay: float = 30.0, lowpass: float = 0.35) -> list[float]:
    rng = random.Random(7)
    count = int(dur * SR)
    out = []
    prev = 0.0
    for i in range(count):
        prev = prev * (1.0 - lowpass) + rng.uniform(-1.0, 1.0) * lowpass
        out.append(prev * amp * math.exp(-decay * i / SR))
    return out


def make_music(duration: float) -> tuple[list[float], list[float]]:
    left = _new_buffer(duration)
    right = _new_buffer(duration)
    beat = 60.0 / 96.0
    eighth = beat / 2.0

    # D Hijaz-flavoured scale (D, Eb, F#, G, A, Bb, C, D).
    scale = [293.66, 311.13, 369.99, 392.00, 440.00, 466.16, 523.25, 587.33]
    pattern = [0, 2, 4, 2, 1, 4, 5, 4, 0, 3, 4, 2, 1, 0, 2, 4,
               2, 4, 6, 4, 3, 5, 4, 2, 0, 2, 1, 0]
    for i, note in enumerate(pattern):
        t = i * eighth
        if t >= duration:
            break
        note_samples = _pluck(scale[note], min(0.85, duration - t + 0.2), amp=0.22)
        _add(left, t, note_samples, gain=1.0, pan=-0.25)
        _add(right, t, note_samples, gain=1.0, pan=0.25)

    # Bass drone on D and A.
    for i in range(0, int(duration / beat) + 1):
        root = 146.83 if i % 2 == 0 else 220.0
        drone = _sine(root, beat * 0.95, 0.075, decay=1.2)
        _add(left, i * beat, drone, gain=1.0, pan=-0.12)
        _add(right, i * beat, drone, gain=1.0, pan=0.12)

    # Soft pad, deliberately low in the mix.
    pad_l = _sine(146.83, duration, 0.042)
    pad_r = _sine(220.0, duration, 0.032)
    for i in range(len(left)):
        trem = 0.7 + 0.3 * math.sin(TWO_PI * 0.11 * i / SR)
        left[i] += pad_l[i] * trem
        right[i] += pad_r[i] * trem

    # Darbuka-ish pulse: kick, hat, occasional slap.
    kick = _kick()
    for b in range(0, int(duration / beat) + 1):
        _add(left, b * beat, kick, gain=0.55, pan=-0.1)
        _add(right, b * beat, kick, gain=0.55, pan=0.1)
    for i in range(0, int(duration / eighth) + 1):
        hat = _noise_burst(0.055, 0.16, decay=55.0, lowpass=0.75)
        _add(left, i * eighth, hat, gain=0.25, pan=0.35)
        _add(right, i * eighth, hat, gain=0.25, pan=-0.35)
    for b in range(1, int(duration / beat) + 1, 2):
        slap = _noise_burst(0.10, 0.22, decay=38.0, lowpass=0.45)
        _add(left, b * beat, slap, gain=0.45, pan=0.2)
        _add(right, b * beat, slap, gain=0.45, pan=-0.2)
    return left, right


# ------------------------------------------------------------------------- sfx
def make_sfx(name: str) -> list[float]:
    if name == "whoosh":
        dur = 0.38
        count = int(dur * SR)
        rng = random.Random(13)
        out = []
        prev = 0.0
        for i in range(count):
            t = i / count
            prev = prev * 0.82 + rng.uniform(-1.0, 1.0) * 0.18
            env = math.sin(math.pi * t) ** 2
            out.append(prev * env * 1.3)
        return out
    if name == "pop":
        dur = 0.16
        count = int(dur * SR)
        out = []
        phase = 0.0
        for i in range(count):
            t = i / SR
            freq = 420.0 + 900.0 * (i / count)
            phase += TWO_PI * freq / SR
            out.append(math.sin(phase) * math.exp(-28.0 * t) * 0.8)
        return out
    if name == "clink":
        out = [0.0] * int(0.55 * SR)
        for freq, amp, decay in ((1760.0, 0.35, 9.0), (2630.0, 0.22, 12.0), (3490.0, 0.14, 15.0)):
            tone = _sine(freq, 0.55, amp, decay=decay)
            for i, value in enumerate(tone):
                out[i] += value
        return out
    if name == "spill":
        dur = 0.65
        out = [0.0] * int(dur * SR)
        rng = random.Random(31)
        for _ in range(34):
            at = rng.uniform(0.0, dur - 0.05)
            grain = _noise_burst(0.035, rng.uniform(0.15, 0.45), decay=60.0, lowpass=0.6)
            offset = int(at * SR)
            for i, value in enumerate(grain):
                if offset + i < len(out):
                    out[offset + i] += value
        return out
    if name == "step":
        dur = 0.14
        thump = _sine(78.0, dur, 0.45, decay=32.0)
        noise = _noise_burst(dur, 0.18, decay=45.0, lowpass=0.25)
        return [a + b for a, b in zip(thump, noise)]
    raise ValueError(f"Unknown SFX {name}")


# ---------------------------------------------------------------------- voice
async def _tts(text: str, voice: str, rate: str, pitch: str, out_mp3: Path) -> None:
    import edge_tts
    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    await communicate.save(str(out_mp3))


def _trim_to_wav(src: Path, dst: Path) -> float:
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
        "-af", ("silenceremove=start_periods=1:start_threshold=-45dB,"
                "areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
                "afade=t=in:st=0:d=0.02"),
        "-ar", str(SR), "-ac", "1", str(dst),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-2000:])
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", str(dst)], capture_output=True, text=True)
    return float(probe.stdout.strip())


def _atempo(src: Path, dst: Path, factor: float) -> float:
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
           "-filter:a", f"atempo={factor:.4f}", "-ar", str(SR), "-ac", "1", str(dst)]
    subprocess.run(cmd, check=True)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", str(dst)], capture_output=True, text=True)
    return float(probe.stdout.strip())


def _ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    whole = int(seconds % 60)
    centis = int(round((seconds - int(seconds)) * 100))
    if centis == 100:
        centis = 99
    return f"{hours}:{minutes:02d}:{whole:02d}.{centis:02d}"


def build(spec_path: Path, plan_path: Path, assets_audio: Path, ass_path: Path,
          work: Path, duration: float) -> dict:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    plan = load_json(plan_path)
    shots = {s["scene"]: s for s in plan["shots"]}
    fps = float(plan["fps"])

    voice_l, voice_r = _new_buffer(duration), _new_buffer(duration)
    lines_out = []
    work.mkdir(parents=True, exist_ok=True)
    assets_audio.mkdir(parents=True, exist_ok=True)

    for index, line in enumerate(spec["dialogue"], start=1):
        shot = shots[int(line["shot"])]
        start = (shot["start"] - 1) / fps + float(line["offset"])
        shot_end = shot["end"] / fps
        stem = f"voice_{index:02d}_{line['style']}"
        mp3 = work / f"{stem}.mp3"
        wav = work / f"{stem}.wav"
        if not mp3.exists():
            asyncio.run(_tts(line["text"], line["voice"], line["rate"], line["pitch"], mp3))
        voice_duration = _trim_to_wav(mp3, wav)
        available = shot_end - start - 0.04
        if voice_duration > available + 0.02:
            factor = min(1.35, voice_duration / max(0.2, available))
            LOG.warning("Line %d is %.2fs but only %.2fs available; speeding x%.2f",
                        index, voice_duration, available, factor)
            voice_duration = _atempo(wav, work / f"{stem}_fast.wav", factor)
            wav = work / f"{stem}_fast.wav"
            shutil.copyfile(wav, assets_audio / f"{stem}.wav")
        else:
            shutil.copyfile(wav, assets_audio / f"{stem}.wav")
        mono = _read_mono(wav)
        # tiny 15 ms fade-out so the last sample never clicks
        fade = min(len(mono), int(0.015 * SR))
        for i in range(fade):
            mono[len(mono) - fade + i] *= 1.0 - i / fade
        _add(voice_l, start, mono, gain=1.0, pan=-0.08)
        _add(voice_r, start, mono, gain=1.0, pan=0.08)
        lines_out.append({
            "index": index, "start": round(start, 3),
            "end": round(start + voice_duration, 3),
            "duration": round(voice_duration, 3), "caption": line["caption"],
            "style": line["style"], "text": line["text"], "shot": line["shot"],
        })

    music_l, music_r = make_music(duration)
    sfx_l, sfx_r = _new_buffer(duration), _new_buffer(duration)
    for cue in spec.get("sfx", []):
        samples = make_sfx(cue["name"])
        _add(sfx_l, float(cue["at"]), samples, gain=float(cue.get("gain", 0.5)), pan=-0.15)
        _add(sfx_r, float(cue["at"]), samples, gain=float(cue.get("gain", 0.5)), pan=0.15)

    _write_stereo(work / "music.wav", music_l, music_r)
    _write_stereo(work / "sfx.wav", sfx_l, sfx_r)
    _write_stereo(work / "voice.wav", voice_l, voice_r)

    mix_path = assets_audio / "johny_mix.wav"
    filter_complex = (
        "[0:a]volume=0.30[music];"
        "[1:a]volume=0.72[sfx];"
        "[music][2:a]sidechaincompress=threshold=0.035:ratio=5:attack=12:release=220[duck];"
        "[duck][2:a][sfx]amix=inputs=3:normalize=0:duration=longest,"
        "alimiter=limit=0.94,atrim=0:9.000,"
        "afade=t=in:st=0:d=0.25,afade=t=out:st=8.60:d=0.40,"
        "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[out]"
    )
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
           "-i", str(work / "music.wav"), "-i", str(work / "sfx.wav"),
           "-i", str(work / "voice.wav"), "-filter_complex", filter_complex,
           "-map", "[out]", "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le",
           str(mix_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-3000:])

    # Captions: each line stays until shortly before the next one.
    ass_path.parent.mkdir(parents=True, exist_ok=True)
    events = []
    for i, line in enumerate(lines_out):
        next_start = lines_out[i + 1]["start"] if i + 1 < len(lines_out) else duration
        end = min(line["end"] + 0.35, next_start - 0.04, duration - 0.03)
        style = "Boy" if line["style"] == "boy" else "Dad"
        text = line["caption"].replace("\n", " ")
        events.append(f"Dialogue: 0,{_ass_time(line['start'])},{_ass_time(end)},"
                      f"{style},,0,0,0,,{{\\fad(120,100)\\fs200\\an2\\pos(540,1630)}}{text}")
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Dad,Amiri,200,&H00FFFFFF,&H000000FF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,5,2,2,40,40,225,1
Style: Boy,Amiri,200,&H0000E8FF,&H000000FF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,5,2,2,40,40,225,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")

    report = {
        "mix": str(mix_path), "captions": str(ass_path), "duration": duration,
        "lines": lines_out, "music": "original procedural (scripts/make_audio.py)",
        "sfx": "original procedural (scripts/make_audio.py)",
        "voices": "edge-tts ar-MA (free)",
    }
    (work / "audio_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", default="demo/johny.json")
    parser.add_argument("--plan", default="output/demo_plan.json")
    parser.add_argument("--assets", default="assets/audio")
    parser.add_argument("--ass", default="assets/captions/johny.ass")
    parser.add_argument("--work", default="build/audio")
    parser.add_argument("--duration", type=float, default=9.0)
    args = parser.parse_args(argv)
    report = build(Path(args.spec), Path(args.plan), Path(args.assets), Path(args.ass),
                   Path(args.work), args.duration)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
