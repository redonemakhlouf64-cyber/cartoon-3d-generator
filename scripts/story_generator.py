"""Turn a plain text idea (Arabic or English) into a structured cartoon story.

Pure Python, deterministic, no paid APIs and no NLP dependencies.  The same
idea always produces the same script, which keeps GitHub Actions renders
reproducible.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from pathlib import Path

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from c3d_config import ensure_dirs, get_logger, load_config, save_json, setup_logging, stable_seed
from species_catalog import (
    ACTION_ALIASES,
    ANIMAL_KINDS,
    DEFAULT_COMPANION,
    ENVIRONMENT_ALIASES,
    HUMAN_KINDS,
    MOOD_ALIASES,
    SPECIES,
    TIME_ALIASES,
    species_height,
)

LOG = get_logger("story")

ENV_TITLES = {
    "forest": ("Forest", "الغابة"),
    "meadow": ("Meadow", "المرج"),
    "mountain": ("Mountains", "الجبال"),
    "village": ("Village", "القرية"),
    "desert": ("Desert", "الصحراء"),
    "river": ("River", "النهر"),
    "garden": ("Garden", "الحديقة"),
    "road": ("Country Road", "الطريق الريفي"),
}

ENV_NAMES_AR = {
    "forest": "الغابة", "meadow": "المرج", "mountain": "الجبال", "village": "القرية",
    "desert": "الصحراء", "river": "النهر", "garden": "الحديقة", "road": "الطريق",
}

ENV_NAMES_EN = {
    "forest": "forest", "meadow": "meadow", "mountain": "mountains", "village": "village",
    "desert": "desert", "river": "riverside", "garden": "garden", "road": "country road",
}

MALE_NAMES_EN = ["Adam", "Sami", "Omar", "Noah", "Kai", "Leo"]
FEMALE_NAMES_EN = ["Lina", "Sara", "Maya", "Nour", "Aya", "Zoe"]
MALE_NAMES_AR = ["آدم", "سامي", "عمر", "نوح", "ليان", "زين"]
FEMALE_NAMES_AR = ["لينا", "سارة", "مايا", "نور", "آية", "جوى"]
PET_NAMES_EN = ["Gigi", "Pip", "Momo", "Sunny", "Biscuit", "Lulu"]
PET_NAMES_AR = ["جيجي", "بوبو", "مومو", "لولو", "ميمي", "سوسو"]

VOICE_ACTION_EN = {
    "run": "runs", "walk": "walks", "jump": "leaps", "play": "plays",
    "dance": "dances", "sleep": "dozes", "explore": "explores",
    "graze": "munches the grass", "talk": "chats", "fly": "flutters",
    "swim": "paddles", "idle": "looks around",
}
VOICE_ACTION_AR = {
    "run": "يركض", "walk": "يمشي", "jump": "يقفز", "play": "يلعب",
    "dance": "يرقص", "sleep": "ينام", "explore": "يستكشف",
    "graze": "يأكل العشب", "talk": "يتحدث", "fly": "يطير",
    "swim": "يسبح", "idle": "يتلفت حوله",
}


def normalize(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r"[\u064b-\u0652\u0670\u0640]", "", text)  # diacritics + tatweel
    for src, dst in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه"), ("ؤ", "و"), ("ئ", "ي")):
        text = text.replace(src, dst)
    text = re.sub(r"[^\w\u0600-\u06ff]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def is_arabic(text: str) -> bool:
    arabic = len(re.findall(r"[\u0600-\u06ff]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    return arabic > latin


def _tokens(text: str) -> list[str]:
    return [t for t in text.split(" ") if t]


def _ar_token_matches(token: str, kw: str) -> bool:
    """Match Arabic tokens despite prefixes: ال، و، ب، ل، ف، ك (and combos)."""
    candidate = token
    for _ in range(4):
        if candidate.startswith("ال") and len(candidate) > 2:
            candidate = candidate[2:]
        elif candidate[:1] in {"و", "ب", "ل", "ف", "ك"} and len(candidate) > 1:
            candidate = candidate[1:]
        else:
            break
    return candidate == kw


def _match(text: str, keyword: str, arabic: bool) -> bool:
    kw = normalize(keyword)
    if not kw:
        return False
    if arabic:
        tokens = _tokens(text)
        kw_tokens = _tokens(kw)
        if len(kw_tokens) == 1:
            return any(_ar_token_matches(tok, kw) for tok in tokens)
        # Multi-word aliases ("طفل صغير"): allow prefixes on the first word.
        for i in range(len(tokens) - len(kw_tokens) + 1):
            if _ar_token_matches(tokens[i], kw_tokens[0]) and tokens[i + 1:i + len(kw_tokens)] == kw_tokens[1:]:
                return True
        return False
    pattern = r"(?<![a-z])" + re.escape(kw) + r"(?:s|es)?(?![a-z])"
    return re.search(pattern, text) is not None


def detect_terms(text: str, table: dict[str, list[str]], arabic: bool) -> list[str]:
    text = normalize(text)
    if not text:
        return []
    found: list[tuple[int, str]] = []
    for key, aliases in table.items():
        for alias in aliases:
            if _match(text, alias, arabic):
                norm_alias = normalize(alias)
                pos = text.find(norm_alias)
                found.append((pos if pos >= 0 else 10_000, key))
                break
    found.sort()
    ordered: list[str] = []
    for _, key in found:
        if key not in ordered:
            ordered.append(key)
    return ordered


def _pick_hero_kind(idea: str, arabic: bool, seed: int) -> tuple[str, bool]:
    from species_catalog import ALIASES
    detected = detect_terms(idea, ALIASES, arabic)
    human_hits = [k for k in detected if k in HUMAN_KINDS]
    animal_hits = [k for k in detected if k in ANIMAL_KINDS]
    if human_hits:
        return human_hits[0], True
    if animal_hits:
        return animal_hits[0], False
    fallback = ["boy", "girl", "child"]
    return fallback[seed % len(fallback)], True


def _name_for(kind: str, arabic: bool, seed: int) -> str:
    female = kind in {"girl", "woman"}
    if arabic:
        pool = FEMALE_NAMES_AR if female else MALE_NAMES_AR
    else:
        pool = FEMALE_NAMES_EN if female else MALE_NAMES_EN
    return pool[seed % len(pool)]


def _pet_name(arabic: bool, seed: int) -> str:
    return (PET_NAMES_AR if arabic else PET_NAMES_EN)[seed % 6]


def _choose_companion(idea: str, env: str, hero_kind: str, arabic: bool) -> str:
    from species_catalog import ALIASES
    detected = detect_terms(idea, ALIASES, arabic)
    for kind in detected:
        if kind != hero_kind and kind in ANIMAL_KINDS:
            return kind
    # A human hero without an animal gets the environment's classic friend.
    if hero_kind in HUMAN_KINDS:
        return DEFAULT_COMPANION.get(env, "rabbit")
    for kind in ANIMAL_KINDS:
        if kind != hero_kind:
            return kind
    return "rabbit"


def _describe(env: str, action: str, hero: str, other: str, arabic: bool, beat: int) -> str:
    env_en = ENV_NAMES_EN[env]
    env_ar = ENV_NAMES_AR[env]
    verb_en = VOICE_ACTION_EN.get(action, "moves")
    verb_ar = VOICE_ACTION_AR.get(action, "يتحرك")
    if arabic:
        templates = [
            f"{hero} {verb_ar} في {env_ar} الواسعة بينما يبدأ يوم جديد.",
            f"فجأة يظهر {other} ويقترب بفضول من {hero}.",
            f"{hero} و{other} {verb_ar} معا، والضحك يملأ المكان.",
            f"لحظة دهشة: {hero} يواجه مفاجأة صغيرة في {env_ar}.",
            f"{hero} و{other} يمشيان معا، والسماء تتوهج بألوان دافئة.",
        ]
    else:
        templates = [
            f"{hero} {verb_en} through a wide, beautiful {env_en} as the day begins.",
            f"Suddenly {other} appears and approaches {hero} with friendly curiosity.",
            f"{hero} and {other} {verb_en} together, filling the air with laughter.",
            f"A moment of wonder: {hero} discovers a small surprise in the {env_en}.",
            f"{hero} and {other} head home together under a warm glowing sky.",
        ]
    return templates[max(0, min(beat, len(templates) - 1))]


def extract_idea(idea: str, seed: int | None = None) -> dict:
    if not idea or not idea.strip():
        raise ValueError("The story idea is empty.")
    idea = idea.strip()
    arabic = is_arabic(idea)
    norm = normalize(idea)
    seed = stable_seed(idea) if seed is None else seed

    envs = detect_terms(norm, ENVIRONMENT_ALIASES, arabic)
    env = envs[0] if envs else "meadow"
    times = detect_terms(norm, TIME_ALIASES, arabic)
    time_of_day = times[0] if times else "day"
    moods = detect_terms(norm, MOOD_ALIASES, arabic)
    mood = moods[0] if moods else "joyful"
    actions = detect_terms(norm, ACTION_ALIASES, arabic)
    action = next((a for a in actions if a not in {"talk"}), actions[0] if actions else "explore")

    hero_kind, hero_is_human = _pick_hero_kind(idea, arabic, seed)
    companion_kind = _choose_companion(idea, env, hero_kind, arabic)
    hero_name = _name_for(hero_kind, arabic, seed)
    companion_name = _pet_name(arabic, seed + 1)

    cast = [
        {
            "id": "hero", "kind": hero_kind, "role": "hero", "name": hero_name,
            "height": species_height(hero_kind), "palette_seed": seed % 99991,
            "is_human": hero_is_human,
        },
        {
            "id": "companion", "kind": companion_kind, "role": "companion",
            "name": companion_name, "height": species_height(companion_kind),
            "palette_seed": (seed + 7) % 99991, "is_human": companion_kind in HUMAN_KINDS,
        },
    ]
    return {
        "idea": idea, "language": "ar" if arabic else "en", "seed": seed,
        "environment": env, "time_of_day": time_of_day, "mood": mood,
        "idea_action": action, "cast": cast,
    }


def build_story(idea: str, duration: float = 40.0, seed: int | None = None,
                fps: int = 24, min_seconds: float = 30, max_seconds: float = 60) -> dict:
    duration = max(min_seconds, min(max_seconds, float(duration)))
    info = extract_idea(idea, seed)
    arabic = info["language"] == "ar"
    env, tod, action = info["environment"], info["time_of_day"], info["idea_action"]
    hero, companion = info["cast"]
    hero_kind = hero["kind"]

    beats = [
        {"slug": "establishing", "action": "walk" if action not in {"run", "explore"} else action,
         "camera_intent": "crane_wide", "time_of_day": tod, "weight": 0.18},
        {"slug": "encounter", "action": "look" if action in {"run", "jump"} else action,
         "camera_intent": "push_in", "time_of_day": tod, "weight": 0.20},
        {"slug": "play", "action": action if action in {"run", "play", "dance", "jump", "fly", "swim"} else "play",
         "camera_intent": "follow", "time_of_day": tod, "weight": 0.24},
        {"slug": "wonder", "action": "explore" if action in {"walk", "explore", "talk"} else "jump",
         "camera_intent": "low_angle", "time_of_day": tod, "weight": 0.20},
        {"slug": "resolution", "action": "walk", "camera_intent": "orbit_out",
         "time_of_day": "sunset" if tod in {"day", "morning"} else tod, "weight": 0.18},
    ]

    weights = [b["weight"] for b in beats]
    total_weight = sum(weights)
    frames_total = int(round(duration * fps))
    frames = [int(round(frames_total * w / total_weight)) for w in weights]
    frames[-1] += frames_total - sum(frames)

    hero_name = hero["name"]
    companion_name = companion["name"]
    env_title_en, env_title_ar = ENV_TITLES[env]

    scenes = []
    cursor = 1
    for index, (beat, beat_frames) in enumerate(zip(beats, frames), start=1):
        actors = ["hero"] if beat["slug"] == "establishing" else ["hero", "companion"]
        scene = {
            "index": index,
            "slug": beat["slug"],
            "description": _describe(env, beat["action"], hero_name, companion_name, arabic, index - 1),
            "environment": env,
            "time_of_day": beat["time_of_day"],
            "action": beat["action"],
            "camera_intent": beat["camera_intent"],
            "actors": actors,
            "duration_frames": max(24, beat_frames),
            "frame_start": cursor,
            "frame_end": cursor + max(24, beat_frames) - 1,
        }
        cursor = scene["frame_end"] + 1
        scenes.append(scene)

    if arabic:
        title = f"{hero_name} و{companion_name} في {env_title_ar}"
        logline = f"{hero_name} يلتقي بـ{companion_name} في {env_title_ar}، لتبدأ مغامرة دافئة ومليئة بالدهشة."
    else:
        title = f"{hero_name} and {companion_name} in the {env_title_en}"
        logline = (f"{hero_name} meets {companion_name} in the {env_title_en} and together "
                   f"they share a warm little adventure full of wonder.")

    return {
        "schema": 1,
        "idea": info["idea"],
        "language": info["language"],
        "seed": info["seed"],
        "title": title,
        "logline": logline,
        "mood": info["mood"],
        "environment": env,
        "time_of_day": tod,
        "duration_seconds": round(cursor - 1) / fps,
        "fps": fps,
        "frame_count": cursor - 1,
        "cast": info["cast"],
        "idea_action": action,
        "scenes": scenes,
        "voice_action_en": VOICE_ACTION_EN.get(action, action),
    }


def summarize(story: dict) -> str:
    lines = [f"Title : {story['title']}", f"Idea  : {story['idea']}",
             f"Duration: {story['duration_seconds']:.1f}s / {story['frame_count']} frames @ {story['fps']}fps",
             f"Cast  : " + ", ".join(f"{c['name']} ({c['kind']})" for c in story["cast"])]
    for scene in story["scenes"]:
        lines.append(f"  Scene {scene['index']} [{scene['frame_start']}-{scene['frame_end']}] "
                     f"{scene['slug']:<12} {scene['action']:<8} {scene['description']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a structured cartoon story from an idea.")
    parser.add_argument("--idea", default=os.environ.get("VIDEO_IDEA"),
                        help="Story idea in Arabic or English (or set VIDEO_IDEA)")
    parser.add_argument("--duration", type=float, default=None, help="Target seconds (30-60)")
    parser.add_argument("--out", default="output/story.json")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    setup_logging()
    if not args.idea:
        parser.error("--idea is required (or set VIDEO_IDEA)")
    config = load_config()
    video = config.get("video", {})
    duration = args.duration or video.get("default_seconds", 40)

    story = build_story(
        args.idea, duration=duration, seed=args.seed,
        fps=int(video.get("fps", 24)),
        min_seconds=float(video.get("min_seconds", 30)),
        max_seconds=float(video.get("max_seconds", 60)),
    )
    ensure_dirs()
    out = Path(args.out)
    if not out.is_absolute():
        out = Path.cwd() / out
    save_json(out, story)
    if not args.quiet:
        print(summarize(story))
    LOG.info("Story written to %s", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
