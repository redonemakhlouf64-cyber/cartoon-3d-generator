"""FK animation engine: locomotion, gestures, facial expression and blinks.

All animation is keyed on the empty-based rig produced by character_generator.
Cycles are sampled at 8 poses per cycle with bezier interpolation, which gives
smooth, readable cartoon motion without simulation caches.
"""
from __future__ import annotations

import math
import os
import sys

import bpy

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

ACTIONS = {
    "walk", "run", "jump", "play", "dance", "sleep", "explore",
    "graze", "talk", "look", "idle", "fly", "swim",
}

HUMANOID_LEGS = (("thigh.L", "shin.L", "ankle.L"), ("thigh.R", "shin.R", "ankle.R"))
QUAD_LEGS = (
    ("front_thigh.L", "front_shin.L", "front_ankle.L"),
    ("front_thigh.R", "front_shin.R", "front_ankle.R"),
    ("rear_thigh.L", "rear_shin.L", "rear_ankle.L"),
    ("rear_thigh.R", "rear_shin.R", "rear_ankle.R"),
)


# --------------------------------------------------------------------------- keys
def _rot(joint, frame: int, x=0.0, y=0.0, z=0.0):
    if joint is None:
        return
    joint.rotation_euler = (x, y, z)
    joint.keyframe_insert("rotation_euler", frame=frame)


def _loc(joint, frame: int, x=None, y=None, z=None):
    if joint is None:
        return
    loc = list(joint.location)
    joint.location = (x if x is not None else loc[0],
                      y if y is not None else loc[1],
                      z if z is not None else loc[2])
    joint.keyframe_insert("location", frame=frame)


def _scale(joint, frame: int, sx=1.0, sy=1.0, sz=1.0):
    if joint is None:
        return
    joint.scale = (sx, sy, sz)
    joint.keyframe_insert("scale", frame=frame)


def _fcurves(obj):
    if not obj.animation_data or not obj.animation_data.action:
        return []
    action = obj.animation_data.action
    curves = list(getattr(action, "fcurves", []) or [])
    if curves:
        return curves
    for layer in getattr(action, "layers", []):
        for strip in getattr(layer, "strips", []):
            for bag in getattr(strip, "channelbags", []):
                curves.extend(bag.fcurves)
    return curves


def smooth(obj, handle="AUTO_CLAMPED", interpolation="BEZIER"):
    for fc in _fcurves(obj):
        for kp in fc.keyframe_points:
            kp.interpolation = interpolation
            kp.handle_left_type = handle
            kp.handle_right_type = handle
        fc.update()


def linear(obj):
    for fc in _fcurves(obj):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
        fc.update()


# --------------------------------------------------------------------------- path
def animate_path(char, actor: dict, start: int, end: int) -> None:
    root = char.root
    if root is None:
        return
    points = [(start, actor["from"]), (end, actor["to"])]
    for frame, (x, y) in points:
        _loc(root, frame, x=x, y=y, z=root.location.z)
        root.rotation_euler = (0.0, 0.0, math.radians(actor.get("yaw", 0.0)))
        root.keyframe_insert("rotation_euler", frame=frame)
    smooth(root)


def _root_z(char, frame: int, z: float) -> None:
    if char.root is None:
        return
    _loc(char.root, frame, z=z)


# --------------------------------------------------------------------------- cycles
def _sample_frames(start: int, end: int, count: int) -> list[float]:
    span = max(1, end - start)
    return [start + span * i / max(1, count - 1) for i in range(count)]


def walk_cycle(char, start: int, end: int, run: bool = False,
               quadruped: bool = False, playful: bool = False) -> None:
    duration = max(2, end - start + 1)
    base_period = (14 if run else 26) if not quadruped else (18 if run else 28)
    cycles = max(1, round(duration / base_period))
    period = duration / cycles
    amp = (0.62 if run else 0.34) * (1.15 if playful else 1.0)
    arm_amp = (0.75 if run else 0.40) * (1.2 if playful else 1.0)
    lean = 0.26 if run else 0.06
    bob_amp = (0.045 if run else 0.018) * (char.height if hasattr(char, "height") else 1.0)
    samples = max(16, int(cycles * 8))

    chest = char.joints.get("chest")
    hips = char.joints.get("hips")
    head = char.joints.get("head")
    rest_hips = list(hips.location) if hips else None

    for i in range(samples + 1):
        frame = int(round(start + (end - start) * i / samples))
        t = 2.0 * math.pi * cycles * (i / samples)
        if quadruped:
            offsets = (0.0, math.pi, math.pi, 0.0)  # diagonal pairs
            for (thigh, shin, ankle), phase in zip(QUAD_LEGS, offsets):
                swing = amp * 0.85 * math.sin(t + phase)
                bend = -max(0.0, math.sin(t + phase + 0.9)) * amp * 0.55
                _rot(char.joints.get(thigh), frame, x=swing)
                _rot(char.joints.get(shin), frame, x=bend)
                _rot(char.joints.get(ankle), frame, x=-swing * 0.35 - bend * 0.4)
            _rot(chest, frame, x=lean * 0.4 + 0.02 * math.sin(t * 2))
            _rot(head, frame, x=-0.04 * math.sin(t * 2), z=0.03 * math.sin(t))
            _rot(char.joints.get("tail"), frame, z=0.18 * math.sin(t * 0.9))
        else:
            for index, (thigh, shin, ankle) in enumerate(HUMANOID_LEGS):
                phase = t + (0.0 if index == 0 else math.pi)
                swing = amp * math.sin(phase)
                bend = -max(0.0, math.sin(phase + 1.2)) * amp * 0.9
                _rot(char.joints.get(thigh), frame, x=swing)
                _rot(char.joints.get(shin), frame, x=bend)
                _rot(char.joints.get(ankle), frame, x=-(swing + bend) * 0.55)
            for index, side in enumerate(("L", "R")):
                phase = t + (math.pi if index == 0 else 0.0)
                _rot(char.joints.get(f"shoulder.{side}"), frame,
                     x=-arm_amp * math.sin(phase) * 0.85,
                     z=0.10 if not run else 0.16)
                _rot(char.joints.get(f"elbow.{side}"), frame,
                     x=-0.25 - (0.35 if run else 0.10) - 0.12 * math.sin(phase))
            _rot(chest, frame, x=lean + 0.02 * math.sin(t * 2))
            _rot(head, frame, x=-lean * 0.45 + 0.03 * math.sin(t * 2 + 0.5))
            if hips is not None and rest_hips is not None:
                _loc(hips, frame, z=rest_hips[2] + bob_amp * (0.5 + 0.5 * math.sin(t * 2)))
                _rot(hips, frame, z=0.06 * math.sin(t))

    for joint in char.joints.values():
        smooth(joint)


def idle(char, start: int, end: int) -> None:
    duration = max(2, end - start + 1)
    samples = max(8, int(duration / 8))
    hips = char.joints.get("hips")
    chest = char.joints.get("chest")
    head = char.joints.get("head")
    rest_hips = list(hips.location) if hips else None
    for i in range(samples + 1):
        frame = int(round(start + (end - start) * i / samples))
        t = 2.0 * math.pi * i / samples
        if hips is not None and rest_hips is not None:
            _loc(hips, frame, z=rest_hips[2] + 0.006 * char.height * math.sin(t))
        _rot(chest, frame, x=0.012 * math.sin(t))
        _rot(head, frame, z=math.radians(6) * math.sin(t * 0.5), x=0.02 * math.sin(t + 0.4))
        for side in ("L", "R"):
            _rot(char.joints.get(f"shoulder.{side}"), frame, x=0.04 * math.sin(t + 0.6))
        tail = char.joints.get("tail")
        if tail:
            _rot(tail, frame, z=0.12 * math.sin(t * 0.8))
    for joint in char.joints.values():
        smooth(joint)


def jump(char, start: int, end: int, quadruped: bool = False) -> None:
    duration = max(8, end - start + 1)
    h = char.height
    hips = char.joints.get("hips")
    chest = char.joints.get("chest")
    head = char.joints.get("head")
    rest_hips = list(hips.location) if hips else None

    def at(t):
        return int(round(start + duration * t))

    keys = [
        (0.00, 0.0, 0.0, 0.0, 0.0),
        (0.16, -0.10 * h, 0.20, 0.10, -0.8),
        (0.30, 0.10 * h, -0.12, -0.15, 0.3),
        (0.50, 0.46 * h, -0.25, -0.18, 0.9),
        (0.68, 0.30 * h, 0.05, 0.05, 0.4),
        (0.80, 0.0, 0.16, 0.14, -0.9),
        (0.90, -0.05 * h, 0.05, 0.06, -0.3),
        (1.00, 0.0, 0.0, 0.0, 0.0),
    ]
    for t, root_z, bend, arm, knee in keys:
        frame = at(t)
        lift = root_z * (0.45 if quadruped else 0.85)
        _root_z(char, frame, max(0.0, lift))
        if hips is not None and rest_hips is not None:
            _loc(hips, frame, z=rest_hips[2] + min(0.0, lift))
        _rot(chest, frame, x=bend)
        _rot(head, frame, x=-bend * 0.5)
        if quadruped:
            for thigh, shin, ankle in QUAD_LEGS:
                _rot(char.joints.get(thigh), frame, x=knee * 0.55)
                _rot(char.joints.get(shin), frame, x=-abs(knee) * 0.55)
        else:
            for thigh, shin, ankle in HUMANOID_LEGS:
                _rot(char.joints.get(thigh), frame, x=knee * 0.65)
                _rot(char.joints.get(shin), frame, x=-abs(knee) * 0.85)
            for side in ("L", "R"):
                _rot(char.joints.get(f"shoulder.{side}"), frame, x=-arm, z=0.2)
                _rot(char.joints.get(f"elbow.{side}"), frame, x=-0.35 - abs(arm) * 0.4)
    for joint in char.joints.values():
        smooth(joint)


def dance(char, start: int, end: int) -> None:
    duration = max(8, end - start + 1)
    hips = char.joints.get("hips")
    chest = char.joints.get("chest")
    head = char.joints.get("head")
    rest_hips = list(hips.location) if hips else None
    beats = 8
    for i in range(beats + 1):
        frame = int(round(start + duration * i / beats))
        t = math.pi * i / (beats / 2)
        sway = math.sin(t)
        if hips is not None and rest_hips is not None:
            _loc(hips, frame, z=rest_hips[2] + abs(math.sin(t)) * 0.03 * char.height)
            _rot(hips, frame, z=0.18 * sway)
        _rot(chest, frame, x=0.05 * math.sin(t * 2), z=-0.12 * sway)
        _rot(head, frame, z=0.16 * sway, x=0.04 * math.sin(t * 2))
        for index, side in enumerate(("L", "R")):
            sign = 1 if side == "L" else -1
            _rot(char.joints.get(f"shoulder.{side}"), frame,
                 x=-0.7 - 0.45 * math.sin(t + index * math.pi), z=sign * 0.45)
            _rot(char.joints.get(f"elbow.{side}"), frame, x=-0.5 - 0.3 * math.sin(t + index * math.pi))
            _rot(char.joints.get(f"thigh.{side}"), frame, x=0.12 * math.sin(t + index * math.pi))
            _rot(char.joints.get(f"shin.{side}"), frame, x=-0.12)
    for joint in char.joints.values():
        smooth(joint)


def look_around(char, start: int, end: int) -> None:
    head = char.joints.get("head")
    chest = char.joints.get("chest")
    duration = max(4, end - start)
    poses = [(0.0, 0.0), (0.25, -22.0), (0.5, 6.0), (0.75, 26.0), (1.0, 0.0)]
    for t, deg in poses:
        frame = int(round(start + duration * t))
        _rot(head, frame, z=math.radians(deg), x=math.radians(2))
        _rot(chest, frame, z=math.radians(deg * 0.18))
    smooth(head)
    smooth(chest)


def talk(char, start: int, end: int) -> None:
    jaw = char.jaw
    head = char.joints.get("head")
    duration = max(6, end - start + 1)
    for i in range(0, 9):
        frame = int(round(start + duration * i / 8))
        _rot(jaw, frame, x=0.06 + 0.14 * abs(math.sin(i * 1.7)))
        _rot(head, frame, x=0.03 * math.sin(i * 0.9), z=0.05 * math.sin(i * 0.6))
    for index, side in enumerate(("L", "R")):
        for i in range(5):
            frame = int(round(start + duration * i / 4))
            _rot(char.joints.get(f"shoulder.{side}"), frame,
                 x=-0.35 - 0.2 * math.sin(i * 1.3 + index), z=0.25)
            _rot(char.joints.get(f"elbow.{side}"), frame, x=-0.75 - 0.2 * math.sin(i * 1.1))
    for joint in char.joints.values():
        smooth(joint)


def graze(char, start: int, end: int) -> None:
    neck = char.joints.get("neck1") or char.joints.get("neck")
    chest = char.joints.get("chest")
    head = char.joints.get("head")
    jaw = char.jaw
    duration = max(8, end - start + 1)
    for i in range(0, 9):
        frame = int(round(start + duration * i / 8))
        _rot(neck, frame, x=1.15 if char.klass == "quadruped" else 0.55)
        _rot(chest, frame, x=0.12 if char.klass == "quadruped" else 0.18)
        _rot(head, frame, x=0.25)
        _rot(jaw, frame, x=0.05 + 0.10 * abs(math.sin(i * 2.2)))
    for joint in char.joints.values():
        smooth(joint)


def sleep(char, start: int, end: int) -> None:
    hips = char.joints.get("hips")
    chest = char.joints.get("chest")
    head = char.joints.get("head")
    neck = char.joints.get("neck1") or char.joints.get("neck")
    rest_hips = list(hips.location) if hips else None
    duration = max(8, end - start + 1)
    for i in range(0, 7):
        frame = int(round(start + duration * i / 6))
        if hips is not None and rest_hips is not None:
            _loc(hips, frame, z=rest_hips[2] - 0.28 * char.height)
        _rot(chest, frame, x=0.30)
        _rot(neck, frame, x=0.55)
        _rot(head, frame, x=0.22, z=0.25)
        if char.klass != "quadruped":
            for thigh, shin, ankle in HUMANOID_LEGS:
                _rot(char.joints.get(thigh), frame, x=1.15)
                _rot(char.joints.get(shin), frame, x=-1.5)
        for lid in char.eyelids:
            _scale(lid, frame, 1.0, 1.0, 1.0)
    for joint in char.joints.values():
        smooth(joint)
    for lid in char.eyelids:
        smooth(lid)


def fly(char, start: int, end: int, quadruped: bool = False) -> None:
    duration = max(8, end - start + 1)
    samples = max(12, int(duration / 4))
    for i in range(samples + 1):
        frame = int(round(start + duration * i / samples))
        t = 2.0 * math.pi * i / samples
        if char.klass == "bird":
            for side, sign in (("L", 1.0), ("R", -1.0)):
                _rot(char.joints.get(f"wing.{side}"), frame, y=sign * (0.55 + 0.55 * math.sin(t * 3)))
            _rot(char.joints.get("head"), frame, x=0.08 * math.sin(t))
        else:
            for side in ("L", "R"):
                _rot(char.joints.get(f"shoulder.{side}"), frame, x=-1.1 + 0.6 * math.sin(t * 3))
        _root_z(char, frame, 0.35 + abs(math.sin(t * 1.5)) * 0.12)
    for joint in char.joints.values():
        smooth(joint)


def swim(char, start: int, end: int) -> None:
    duration = max(8, end - start + 1)
    samples = max(12, int(duration / 4))
    for i in range(samples + 1):
        frame = int(round(start + duration * i / samples))
        t = 2.0 * math.pi * i / samples
        _root_z(char, frame, 0.12 + 0.05 * math.sin(t * 2))
        _rot(char.joints.get("chest"), frame, x=0.18)
        if char.klass == "quadruped":
            for index, (thigh, shin, ankle) in enumerate(QUAD_LEGS):
                _rot(char.joints.get(thigh), frame, x=0.5 * math.sin(t + index * math.pi / 2))
        else:
            for side in ("L", "R"):
                _rot(char.joints.get(f"shoulder.{side}"), frame, x=-0.9, y=0.5 * math.sin(t * 2))
    for joint in char.joints.values():
        smooth(joint)


# --------------------------------------------------------------------------- face
def blink(char, start: int, end: int, interval: int = 68) -> None:
    if not char.eyelids:
        return
    frames = list(range(start + 16, end - 4, max(24, interval)))
    for frame in frames:
        for lid in char.eyelids:
            _scale(lid, frame - 2, 0.001, 0.001, 0.001)
            _scale(lid, frame, 1.0, 1.0, 1.0)
            _scale(lid, frame + 2, 0.001, 0.001, 0.001)
        for lid in char.eyelids:
            smooth(lid, handle="VECTOR")


def head_turn_to(char, target_x: float, target_y: float, start: int, end: int) -> None:
    """Turn the head toward a world point, proportionally across the shot."""
    head = char.joints.get("head")
    if head is None or char.root is None:
        return
    rx, ry = char.root.location.x, char.root.location.y
    yaw_root = char.root.rotation_euler.z
    angle = math.atan2(target_x - rx, -(target_y - ry)) - yaw_root
    angle = (angle + math.pi) % (2 * math.pi) - math.pi
    angle = max(-1.1, min(1.1, angle))
    _rot(head, start, z=angle * 0.5)
    _rot(head, int((start + end) / 2), z=angle * 0.85)
    _rot(head, end, z=angle * 0.65)
    smooth(head)


# --------------------------------------------------------------------------- entry
def animate_actor(char, actor: dict, shot: dict, expression: str = "joyful") -> None:
    start, end = int(shot["start"]), int(shot["end"])
    action = actor.get("action", "idle")
    if action not in ACTIONS:
        action = "walk"
    quad = char.klass == "quadruped"

    animate_path(char, actor, start, end)
    char.set_expression(expression, start)

    if action in {"walk", "explore"}:
        walk_cycle(char, start, end, run=False, quadruped=quad)
    elif action == "run":
        walk_cycle(char, start, end, run=True, quadruped=quad)
    elif action == "play":
        walk_cycle(char, start, end, run=True, quadruped=quad, playful=True)
    elif action == "jump":
        jump(char, start, end, quadruped=quad)
    elif action == "dance":
        dance(char, start, end)
    elif action == "sleep":
        sleep(char, start, end)
    elif action == "graze":
        graze(char, start, end)
    elif action == "talk":
        talk(char, start, end)
    elif action == "look":
        look_around(char, start, end)
    elif action == "fly":
        fly(char, start, end)
    elif action == "swim":
        swim(char, start, end)
    else:
        idle(char, start, end)

    if action == "walk" and shot.get("slug") == "encounter":
        look_around(char, start + 8, min(end, start + 48))
    if action != "sleep":
        blink(char, start, end, interval=72 if action == "run" else 64)
    smooth(char.root)
