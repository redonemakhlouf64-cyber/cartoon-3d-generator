"""Shared configuration, paths and small utilities for Cartoon 3D Generator.

This module must stay importable without Blender.  Every other non-Blender
module builds on it.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
DEFAULT_CONFIG_PATH = CONFIG_DIR / "default.json"
OUTPUT_DIR = ROOT / "output"
RENDERS_DIR = ROOT / "renders"
ASSETS_DIR = ROOT / "assets"

LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"


def ensure_dirs() -> None:
    for path in (OUTPUT_DIR, RENDERS_DIR, ASSETS_DIR):
        path.mkdir(parents=True, exist_ok=True)


def setup_logging(level: int = logging.INFO) -> None:
    root = logging.getLogger()
    if root.handlers:
        root.setLevel(level)
        return
    logging.basicConfig(level=level, format=LOG_FORMAT, stream=sys.stdout)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


def deep_merge(base: dict, extra: dict) -> dict:
    """Recursively merge ``extra`` into a copy of ``base``."""
    out = dict(base)
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(path: str | os.PathLike | None = None) -> dict:
    cfg_path = Path(path) if path else DEFAULT_CONFIG_PATH
    with cfg_path.open("r", encoding="utf-8") as fh:
        config = json.load(fh)
    env_path = os.environ.get("C3D_CONFIG")
    if env_path and Path(env_path).resolve() != cfg_path.resolve():
        with Path(env_path).open("r", encoding="utf-8") as fh:
            config = deep_merge(config, json.load(fh))
    return config


def preset_config(config: dict, preset: str) -> dict:
    presets = config.get("presets", {})
    if preset not in presets:
        raise ValueError(f"Unknown preset {preset!r}. Available: {sorted(presets)}")
    merged = dict(config.get("video", {}))
    merged.update(presets[preset])
    merged["preset"] = preset
    return merged


def stable_seed(*parts: object) -> int:
    """Deterministic seed that does not depend on PYTHONHASHSEED."""
    digest = hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()
    return int(digest[:12], 16)


def save_json(path: str | os.PathLike, payload: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def load_json(path: str | os.PathLike) -> dict:
    with Path(path).open("r", encoding="utf-8") as fh:
        return json.load(fh)


def slugify(text: str, max_len: int = 60) -> str:
    text = text.strip().lower()
    text = re.sub(r"[^\w\u0600-\u06FF]+", "-", text, flags=re.UNICODE)
    return text.strip("-")[:max_len] or "cartoon"


def resolve_output(name: str = "story.json") -> Path:
    return OUTPUT_DIR / name
