"""Backwards-compatible entry point used by the original starter README.

    VIDEO_IDEA="..." blender -b --python scripts/create_scene.py

Delegates to the new modular renderer; the old monolithic scene code has been
replaced by character/environment/animation/camera/lighting modules.
"""
from __future__ import annotations

import os
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import render

if __name__ == "__main__":
    raise SystemExit(render.main())
