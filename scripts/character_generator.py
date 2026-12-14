"""Procedural, reusable 3D cartoon characters (Blender 4.5, headless safe).

Design notes
------------
* Rigs are FK rigs made of empties (one per joint).  Every mesh piece is parented
  to exactly one joint, so animation is predictable and needs no skinning,
  armature modifiers, or vertex groups - which keeps headless renders reliable.
* Characters are built at the world origin facing -Y, then the render layer
  moves / rotates the root empty.
* Humanoid, quadruped and bird bodies are all generated from data in
  species_catalog.py, so the same code builds a boy, a giraffe or a sparrow.
"""
from __future__ import annotations

import math
import os
import random
import sys

import bpy
from mathutils import Vector

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import blender_utils as bu
from species_catalog import SPECIES, species_klass

SKIN_TONES = [(0.98, 0.80, 0.66), (0.90, 0.70, 0.54), (0.76, 0.55, 0.40), (0.55, 0.37, 0.26), (0.38, 0.25, 0.18)]
HAIR_COLORS = [(0.09, 0.06, 0.045), (0.20, 0.11, 0.06), (0.36, 0.21, 0.10), (0.07, 0.05, 0.05), (0.55, 0.33, 0.13)]
SHIRT_COLORS = [(0.96, 0.42, 0.28), (0.98, 0.72, 0.16), (0.26, 0.58, 0.86), (0.35, 0.72, 0.45), (0.76, 0.36, 0.62), (0.93, 0.90, 0.84)]
PANTS_COLORS = [(0.18, 0.32, 0.58), (0.28, 0.24, 0.22), (0.15, 0.42, 0.38), (0.58, 0.28, 0.20)]
SHOE_COLORS = [(0.88, 0.84, 0.74), (0.16, 0.14, 0.13), (0.92, 0.92, 0.92), (0.55, 0.30, 0.18)]

FUR: dict[str, dict] = {
    "giraffe": {"fur": (0.94, 0.65, 0.24), "accent": (0.46, 0.24, 0.09), "belly": (0.98, 0.84, 0.56), "eye": (0.06, 0.04, 0.03)},
    "elephant": {"fur": (0.58, 0.60, 0.64), "accent": (0.45, 0.47, 0.52), "belly": (0.72, 0.74, 0.77), "eye": (0.06, 0.05, 0.05)},
    "rabbit": {"fur": (0.93, 0.89, 0.83), "accent": (0.86, 0.65, 0.66), "belly": (0.99, 0.97, 0.94), "eye": (0.20, 0.09, 0.12)},
    "cat": {"fur": (0.94, 0.62, 0.26), "accent": (0.55, 0.30, 0.10), "belly": (0.99, 0.90, 0.76), "eye": (0.25, 0.55, 0.20)},
    "dog": {"fur": (0.70, 0.45, 0.24), "accent": (0.40, 0.24, 0.12), "belly": (0.92, 0.82, 0.68), "eye": (0.10, 0.06, 0.04)},
    "lion": {"fur": (0.90, 0.62, 0.22), "accent": (0.46, 0.24, 0.08), "belly": (0.97, 0.82, 0.52), "eye": (0.36, 0.22, 0.05)},
    "bear": {"fur": (0.45, 0.28, 0.16), "accent": (0.28, 0.16, 0.09), "belly": (0.66, 0.45, 0.28), "eye": (0.08, 0.05, 0.03)},
    "fox": {"fur": (0.90, 0.38, 0.14), "accent": (0.97, 0.95, 0.92), "belly": (0.98, 0.94, 0.88), "eye": (0.16, 0.24, 0.10)},
    "deer": {"fur": (0.72, 0.48, 0.28), "accent": (0.94, 0.90, 0.82), "belly": (0.94, 0.86, 0.74), "eye": (0.09, 0.06, 0.04)},
    "horse": {"fur": (0.46, 0.28, 0.18), "accent": (0.18, 0.10, 0.06), "belly": (0.62, 0.42, 0.28), "eye": (0.06, 0.04, 0.03)},
    "cow": {"fur": (0.95, 0.93, 0.90), "accent": (0.20, 0.16, 0.14), "belly": (0.98, 0.96, 0.94), "eye": (0.10, 0.07, 0.05)},
    "sheep": {"fur": (0.96, 0.94, 0.90), "accent": (0.22, 0.20, 0.19), "belly": (0.99, 0.98, 0.96), "eye": (0.10, 0.08, 0.06)},
    "bird": {"fur": (0.24, 0.53, 0.88), "accent": (0.96, 0.68, 0.16), "belly": (0.90, 0.94, 0.99), "eye": (0.05, 0.04, 0.03)},
}

EXPRESSIONS = {
    "joyful": {"brow": -0.06, "jaw": 0.10, "lid": 0.92},
    "calm": {"brow": 0.02, "jaw": 0.02, "lid": 0.55},
    "curious": {"brow": 0.10, "jaw": 0.06, "lid": 0.85},
    "surprised": {"brow": 0.16, "jaw": 0.26, "lid": 1.08},
    "brave": {"brow": -0.02, "jaw": 0.08, "lid": 0.80},
    "angry": {"brow": -0.18, "jaw": 0.14, "lid": 0.68},
    "guilty": {"brow": 0.14, "jaw": 0.04, "lid": 0.72},
}


def _palette(kind: str, seed: int) -> dict:
    rng = random.Random(seed & 0x7FFFFFFF)
    if kind in FUR:
        p = dict(FUR[kind])
        p["nose"] = (0.25, 0.14, 0.12) if kind not in {"bird"} else (0.95, 0.60, 0.15)
        p["hoof"] = (0.22, 0.17, 0.14)
        return p
    skin = rng.choice(SKIN_TONES)
    hair = rng.choice(HAIR_COLORS)
    shirt = rng.choice(SHIRT_COLORS)
    pants = rng.choice(PANTS_COLORS)
    shoe = rng.choice(SHOE_COLORS)
    return {
        "skin": skin, "hair": hair, "shirt": shirt, "pants": pants, "shoe": shoe,
        "accent": shirt, "belly": skin, "eye": (0.08, 0.06, 0.05),
        "nose": tuple(c * 0.86 for c in skin),
    }


class Character:
    def __init__(self, actor: dict, collection=None, quality: float = 1.0):
        self.spec = actor
        self.id = actor.get("id", "hero")
        self.kind = actor.get("kind", "boy")
        self.klass = species_klass(self.kind)
        self.quality = quality
        self.seed = int(actor.get("palette_seed", 1))
        self.palette = _palette(self.kind, self.seed)
        self.build_meta = dict(SPECIES[self.kind].get("build", {}))
        self.collection = collection
        self.joints: dict[str, bpy.types.Object] = {}
        self.parts: list[bpy.types.Object] = []
        self.eyelids: list[bpy.types.Object] = []
        self.brows: list[bpy.types.Object] = []
        self.jaw: bpy.types.Object | None = None
        self.root: bpy.types.Object | None = None
        self.height = 1.5
        self.head_z = 1.5
        self.radius = 0.3
        self._mat_cache: dict[str, bpy.types.Material] = {}
        self.seg = 20 if quality >= 0.75 else 14
        self.ring = 12 if quality >= 0.75 else 9

    # ------------------------------------------------------------------ utils
    def _name(self, suffix: str) -> str:
        return f"{self.id}__{suffix}"

    SPECIAL_COLORS = {
        "eye": (0.985, 0.975, 0.945), "pupil": (0.055, 0.042, 0.035),
        "glint": (1.0, 1.0, 1.0), "mouth": (0.30, 0.10, 0.12),
        "blush": (0.95, 0.53, 0.49), "hoof": (0.23, 0.18, 0.14),
    }

    def _mat(self, role: str, noise: bool = False) -> bpy.types.Material:
        key = role
        if key in self._mat_cache:
            return self._mat_cache[key]
        if role in self.SPECIAL_COLORS:
            color = self.SPECIAL_COLORS[role]
        else:
            color = self.palette.get(role)
            if color is None:
                color = self.palette.get("fur") or self.palette.get("skin") or (0.8, 0.6, 0.5)
        rough = 0.85 if role in {"fur", "shirt", "pants", "hair"} else 0.65
        if role in {"eye", "pupil", "glint"}:
            rough = 0.22
        mat = bu.material(f"{self.kind}_{role}_{self.seed % 97}", color,
                          roughness=rough, noise_scale=(6.0 if noise else None),
                          noise_strength=0.06)
        self._mat_cache[key] = mat
        return mat

    def _joint(self, name: str, loc, parent: str | None = None):
        parent_obj = self.joints.get(parent) if parent else None
        obj = bu.empty(self._name(name), loc, self.collection, size=0.05, parent=parent_obj)
        self.joints[name] = obj
        return obj

    def _attach(self, obj, joint_name: str):
        if obj is None:
            return None
        bu.parent_keep(obj, self.joints[joint_name])
        self.parts.append(obj)
        return obj

    def _sphere(self, name, loc, radii, mat_role, joint, noise=False, segments=None):
        obj = bu.sphere(self._name(name), loc, radii, self._mat(mat_role, noise),
                        self.collection, segments=segments or self.seg,
                        rings=self.ring)
        return self._attach(obj, joint)

    def _segment(self, name, start, end, radius, mat_role, joint, radius_end=None):
        radius_end = radius if radius_end is None else radius_end
        radii = (radius, radius_end, min(radius, radius_end) * 0.5)
        obj = bu.ellipsoid_between(self._name(name), start, end, radii,
                                   self._mat(mat_role), self.collection,
                                   segments=max(12, self.seg - 4), rings=max(8, self.ring - 4))
        return self._attach(obj, joint)

    # ------------------------------------------------------------------ build
    def build(self) -> "Character":
        self.root = self._joint("root", (0.0, 0.0, 0.0))
        if self.klass == "humanoid":
            self._build_humanoid()
        elif self.klass == "quadruped":
            self._build_quadruped()
        else:
            self._build_bird()
        bpy.context.view_layer.update()
        return self

    # --------------------------------------------------------------- humanoid
    def _build_humanoid(self):
        h = float(self.spec.get("height") or SPECIES[self.kind]["height"])
        build = self.build_meta
        cloth = build.get("cloth", "shirt_shorts")
        hair_style = build.get("hair", "short")

        hip_z = 0.455 * h
        self._joint("hips", (0, 0, hip_z), "root")
        self._joint("chest", (0, 0, 0.625 * h), "hips")
        self._joint("neck", (0, 0.004 * h, 0.735 * h), "chest")
        head_c = Vector((0, -0.004 * h, 0.862 * h))
        self._joint("head", (0, -0.004 * h, 0.792 * h), "neck")
        self._joint("jaw", (0, -0.028 * h, 0.806 * h), "head")
        self.jaw = self.joints["jaw"]

        head_r = (0.100 * h, 0.096 * h, 0.106 * h)
        self._sphere("head", head_c, head_r, "skin", "head")
        self.height = head_c.z + head_r[2] + 0.02 * h
        self.head_z = head_c.z
        self.radius = max(head_r) * 1.2

        # Torso / clothes
        if cloth == "dress":
            self._sphere("torso", (0, 0, 0.60 * h), (0.088 * h, 0.070 * h, 0.108 * h), "shirt", "chest")
            skirt = bu.cone(self._name("skirt"), (0, 0, 0.445 * h), 0.145 * h, 0.082 * h,
                            0.20 * h, self._mat("shirt"), self.collection, vertices=24)
            self._attach(skirt, "hips")
            self._sphere("collar", (0, 0, 0.72 * h), (0.052 * h, 0.048 * h, 0.020 * h), "shirt", "chest")
        else:
            self._sphere("torso", (0, 0, 0.595 * h), (0.090 * h, 0.072 * h, 0.112 * h), "shirt", "chest")
        trouser_thighs = "trousers" in cloth
        self._sphere("pelvis", (0, 0, 0.452 * h), (0.076 * h, 0.062 * h, 0.070 * h), "pants", "hips")
        self._sphere("neck", (0, 0, 0.748 * h), (0.040 * h, 0.036 * h, 0.048 * h), "skin", "neck")

        # Legs
        for side, sign in (("L", 1.0), ("R", -1.0)):
            x = sign * 0.048 * h
            hip = Vector((x, 0, hip_z - 0.012 * h))
            knee = Vector((x, 0.004 * h, 0.255 * h))
            ankle = Vector((x, -0.004 * h, 0.062 * h))
            self._joint(f"thigh.{side}", hip, "hips")
            self._joint(f"shin.{side}", knee, f"thigh.{side}")
            self._joint(f"ankle.{side}", ankle, f"shin.{side}")
            self._segment(f"thigh.{side}", hip, knee, 0.034 * h, "pants" if trouser_thighs else "skin", f"thigh.{side}")
            self._segment(f"shin.{side}", knee, ankle, 0.028 * h, "pants" if trouser_thighs else "skin", f"shin.{side}")
            foot = bu.sphere(self._name(f"foot.{side}"), (x, -0.038 * h, 0.030 * h),
                             (0.042 * h, 0.075 * h, 0.032 * h), self._mat("shoe"),
                             self.collection, segments=self.seg, rings=self.ring)
            self._attach(foot, f"ankle.{side}")

        # Arms
        for side, sign in (("L", 1.0), ("R", -1.0)):
            shoulder = Vector((sign * 0.098 * h, 0, 0.672 * h))
            elbow = Vector((sign * 0.122 * h, 0.004 * h, 0.552 * h))
            wrist = Vector((sign * 0.130 * h, 0.006 * h, 0.438 * h))
            self._joint(f"shoulder.{side}", shoulder, "chest")
            self._joint(f"elbow.{side}", elbow, f"shoulder.{side}")
            self._joint(f"wrist.{side}", wrist, f"elbow.{side}")
            sleeve = self._sphere(f"sleeve.{side}", shoulder, (0.032 * h, 0.032 * h, 0.036 * h),
                                  "shirt", f"shoulder.{side}")
            self._segment(f"upper_arm.{side}", shoulder, elbow, 0.026 * h, "skin", f"shoulder.{side}")
            self._segment(f"forearm.{side}", elbow, wrist, 0.022 * h, "skin", f"elbow.{side}")
            self._sphere(f"hand.{side}", wrist, (0.028 * h, 0.024 * h, 0.030 * h), "skin", f"wrist.{side}")

        self._build_face(head_c, head_r, h, muzzle_scale=1.0)
        self._build_hair(head_c, head_r, h, hair_style)
        for side, sign in (("L", 1.0), ("R", -1.0)):
            ear = self._sphere(f"ear.{side}", (sign * 0.098 * h, 0.0, head_c.z - 0.004 * h),
                               (0.016 * h, 0.012 * h, 0.024 * h), "skin", "head")

    def _build_face(self, center: Vector, head_r, h: float, muzzle_scale=1.0):
        cx, cy, cz = center
        eye_dx = head_r[0] * 0.46
        eye_y = cy - head_r[1] * 0.83
        eye_z = cz + head_r[2] * 0.14
        for side, sign in (("L", 1.0), ("R", -1.0)):
            self._sphere(f"eye_white.{side}", (cx + sign * eye_dx, eye_y, eye_z),
                         (0.026 * h, 0.010 * h, 0.031 * h), "eye", "head")
            self._sphere(f"pupil.{side}", (cx + sign * eye_dx, eye_y - 0.007 * h, eye_z - 0.001 * h),
                         (0.014 * h, 0.006 * h, 0.019 * h), "pupil", "head")
            self._sphere(f"glint.{side}", (cx + sign * eye_dx + 0.004 * h, eye_y - 0.013 * h, eye_z + 0.007 * h),
                         (0.0040 * h, 0.0025 * h, 0.0050 * h), "glint", "head")
            lid = bu.sphere(self._name(f"eyelid.{side}"), (cx + sign * eye_dx, eye_y - 0.001 * h, eye_z),
                            (0.028 * h, 0.016 * h, 0.034 * h), self._mat("skin"),
                            self.collection, segments=self.seg, rings=self.ring)
            self._attach(lid, "head")
            lid.scale = (0.001, 0.001, 0.001)
            self.eyelids.append(lid)
            brow = self._sphere(f"brow.{side}", (cx + sign * eye_dx, eye_y - 0.004 * h, eye_z + 0.041 * h),
                                (0.026 * h, 0.007 * h, 0.0055 * h), "hair", "head")
            self.brows.append(brow)

        self._sphere("nose", (cx, cy - head_r[1] * 1.02, cz - 0.034 * h),
                     (0.014 * h, 0.012 * h, 0.011 * h), "nose", "head")
        mouth_z = cz - head_r[2] * 0.62
        mouth_y = cy - head_r[1] * 0.98
        bu.tube(self._name("smile"), [
            (cx - 0.034 * h, mouth_y + 0.004 * h, mouth_z + 0.010 * h),
            (cx, mouth_y - 0.001 * h, mouth_z - 0.004 * h),
            (cx + 0.034 * h, mouth_y + 0.004 * h, mouth_z + 0.010 * h),
        ], 0.0030 * h, self._mat("mouth"), self.collection)
        smile = bpy.data.objects.get(self._name("smile"))
        self._attach(smile, "head")
        self._sphere("mouth", (cx, mouth_y + 0.012 * h, mouth_z - 0.010 * h),
                     (0.030 * h, 0.012 * h, 0.014 * h), "mouth", "jaw")
        # cheeks
        for side, sign in (("L", 1.0), ("R", -1.0)):
            self._sphere(f"cheek.{side}", (cx + sign * 0.062 * h, cy - head_r[1] * 0.72, cz - 0.028 * h),
                         (0.020 * h, 0.008 * h, 0.013 * h), "blush", "head")

    def _build_hair(self, center: Vector, head_r, h: float, style: str):
        cx, cy, cz = center
        self._sphere("hair_cap", (cx, cy + 0.010 * h, cz + 0.055 * h),
                     (head_r[0] * 1.03, head_r[1] * 1.00, head_r[2] * 0.62), "hair", "head")
        self._sphere("fringe", (cx, cy - head_r[1] * 0.84, cz + 0.070 * h),
                     (head_r[0] * 0.92, 0.022 * h, 0.026 * h), "hair", "head")
        if style == "pigtails":
            for side, sign in (("L", 1.0), ("R", -1.0)):
                self._sphere(f"pigtail.{side}", (cx + sign * 0.118 * h, cy + 0.020 * h, cz - 0.052 * h),
                             (0.036 * h, 0.036 * h, 0.062 * h), "hair", "head")
                self._sphere(f"hair_tie.{side}", (cx + sign * 0.098 * h, cy + 0.012 * h, cz + 0.012 * h),
                             (0.022 * h, 0.022 * h, 0.014 * h), "accent", "head")
        elif style == "long":
            self._sphere("hair_back", (cx, cy + 0.055 * h, cz - 0.045 * h),
                         (head_r[0] * 0.98, 0.045 * h, 0.110 * h), "hair", "head")

    # -------------------------------------------------------------- quadruped
    def _build_quadruped(self):
        H = float(self.spec.get("height") or SPECIES[self.kind]["height"])
        b = self.build_meta
        leg = float(b.get("leg", 0.15)) * H
        body_r = float(b.get("body_r", 0.10)) * H
        half_len = float(b.get("body_len", 0.18)) * H
        neck_len = float(b.get("neck", 0.10)) * H
        neck_r = float(b.get("neck_r", 0.06)) * H
        head_r = float(b.get("head_r", 0.07)) * H
        body_z = leg + body_r * 0.82

        self._joint("hips", (0, half_len * 0.55, body_z), "root")
        self._joint("chest", (0, -half_len * 0.55, body_z), "hips")
        neck_base = Vector((0, -half_len * 0.82, body_z + body_r * 0.55))
        neck_dir = Vector((0, -0.30, 1.0)).normalized()
        self._joint("neck1", neck_base, "chest")
        neck_mid = neck_base + neck_dir * neck_len * 0.52
        self._joint("neck2", neck_mid, "neck1")
        head_joint = neck_base + neck_dir * neck_len
        self._joint("head", head_joint, "neck2")
        head_center = head_joint + neck_dir * head_r * 0.55
        self._joint("jaw", head_center + Vector((0, -head_r * 0.35, -head_r * 0.55)), "head")
        self.jaw = self.joints["jaw"]

        # Body
        mat = "fur"
        if b.get("wool"):
            for i in range(9):
                ang = (i / 9.0) * math.tau
                self._sphere(f"wool.{i}", (math.cos(ang) * body_r * 0.75,
                                          math.sin(ang) * half_len * 0.7,
                                          body_z + math.sin(ang * 2) * body_r * 0.35),
                             (body_r * 0.65, body_r * 0.65, body_r * 0.55), "fur", "hips", noise=True)
        self._sphere("body", (0, 0, body_z), (body_r, half_len * 1.12, body_r * 0.96), mat, "hips", noise=True)
        self._sphere("belly", (0, 0, body_z - body_r * 0.42), (body_r * 0.92, half_len * 1.02, body_r * 0.55), "belly", "hips")
        self._segment("neck1", neck_base, neck_mid, neck_r, "fur", "neck1")
        self._segment("neck2", neck_mid, head_joint, neck_r * 0.88, "fur", "neck2")

        # Head
        hm = "fur"
        self._sphere("head", head_center, (head_r * 0.92, head_r * 1.18, head_r * 0.96), hm, "head", noise=True)
        muzzle_dir = Vector((0, -1.0, -0.22)).normalized()
        muzzle_c = head_center + muzzle_dir * head_r * 0.95
        self._sphere("muzzle", muzzle_c, (head_r * 0.52, head_r * 0.62, head_r * 0.46), "belly", "head")
        self._sphere("nose", muzzle_c + Vector((0, -head_r * 0.5, head_r * 0.10)),
                     (head_r * 0.24, head_r * 0.16, head_r * 0.16), "nose", "head")
        for side, sign in (("L", 1.0), ("R", -1.0)):
            eye_p = head_center + Vector((sign * head_r * 0.56, -head_r * 0.62, head_r * 0.22))
            self._sphere(f"eye_white.{side}", eye_p, (head_r * 0.24, head_r * 0.13, head_r * 0.27), "eye", "head")
            self._sphere(f"pupil.{side}", eye_p + Vector((0, -head_r * 0.11, 0)),
                         (head_r * 0.12, head_r * 0.07, head_r * 0.16), "pupil", "head")
            self._sphere(f"glint.{side}", eye_p + Vector((head_r * 0.05, -head_r * 0.17, head_r * 0.06)),
                         (head_r * 0.045, head_r * 0.03, head_r * 0.05), "glint", "head")
            lid = bu.sphere(self._name(f"eyelid.{side}"), eye_p, (head_r * 0.26, head_r * 0.15, head_r * 0.30),
                            self._mat("fur"), self.collection, segments=self.seg, rings=self.ring)
            self._attach(lid, "head")
            lid.scale = (0.001, 0.001, 0.001)
            self.eyelids.append(lid)
            self.brows.append(self._sphere(f"brow.{side}", eye_p + Vector((0, -head_r * 0.05, head_r * 0.30)),
                                           (head_r * 0.18, head_r * 0.05, head_r * 0.04), "accent", "head"))
        # mouth cavity + smile
        self._sphere("mouth", muzzle_c + Vector((0, -head_r * 0.28, -head_r * 0.24)),
                     (head_r * 0.26, head_r * 0.10, head_r * 0.09), "mouth", "jaw")
        smile = bu.tube(self._name("smile"), [
            (muzzle_c.x - head_r * 0.30, muzzle_c.y - head_r * 0.32, muzzle_c.z - head_r * 0.20),
            (muzzle_c.x, muzzle_c.y - head_r * 0.40, muzzle_c.z - head_r * 0.30),
            (muzzle_c.x + head_r * 0.30, muzzle_c.y - head_r * 0.32, muzzle_c.z - head_r * 0.20),
        ], head_r * 0.045, self._mat("pupil"), self.collection)
        self._attach(bpy.data.objects.get(self._name("smile")), "head")

        self._build_species_extras(H, b, body_r, half_len, body_z, head_center, head_r,
                                   neck_base, neck_mid, head_joint, neck_r)

        # Legs
        leg_upper = leg * 0.55
        ankle_z = max(body_r * 0.34, 0.035)
        foot_z = ankle_z * 0.52
        for side, sign in (("L", 1.0), ("R", -1.0)):
            for pair, y in (("front", -half_len * 0.58), ("rear", half_len * 0.58)):
                x = sign * body_r * 0.62
                hip = Vector((x, y, body_z - body_r * 0.30))
                knee = Vector((x, y + (0.01 if pair == "front" else -0.012) * H, hip.z - leg_upper))
                ankle = Vector((x, y, ankle_z))
                prefix = f"{pair}"
                self._joint(f"{prefix}_thigh.{side}", hip, "chest" if pair == "front" else "hips")
                self._joint(f"{prefix}_shin.{side}", knee, f"{prefix}_thigh.{side}")
                self._joint(f"{prefix}_ankle.{side}", ankle, f"{prefix}_shin.{side}")
                self._segment(f"{prefix}_thigh.{side}", hip, knee, body_r * 0.26, "fur", f"{prefix}_thigh.{side}")
                self._segment(f"{prefix}_shin.{side}", knee, ankle, body_r * 0.20, "fur", f"{prefix}_shin.{side}")
                hoof_mat = "hoof" if self.kind in {"giraffe", "deer", "horse", "cow", "sheep"} else "fur"
                foot = bu.sphere(self._name(f"{prefix}_foot.{side}"),
                                 (x, y - 0.015 * H, foot_z),
                                 (body_r * 0.30, body_r * 0.46, foot_z),
                                 self._mat(hoof_mat), self.collection, segments=self.seg, rings=self.ring)
                self._attach(foot, f"{prefix}_ankle.{side}")

        # Tail
        tail_z = body_z + body_r * 0.55
        self._joint("tail", (0, half_len * 1.05, tail_z), "hips")
        tail_type = b.get("tail", "string")
        if tail_type == "puff":
            self._sphere("tail_puff", (0, half_len * 1.05 + body_r * 0.5, tail_z),
                         (body_r * 0.42, body_r * 0.42, body_r * 0.42), "belly", "tail")
        else:
            tail_end = (0, half_len * 1.05 + body_r * 0.9, tail_z - body_r * 1.0)
            self._segment("tail_seg", (0, half_len * 1.05, tail_z), tail_end, body_r * 0.10, "fur", "tail")
            if tail_type == "tuft":
                self._sphere("tail_tuft", tail_end, (body_r * 0.24, body_r * 0.24, body_r * 0.30), "accent", "tail")
            elif tail_type == "bushy":
                self._sphere("tail_bush", (0, tail_end[1] + body_r * 0.1, tail_end[2]),
                             (body_r * 0.42, body_r * 0.55, body_r * 0.42), "accent", "tail", noise=True)
            elif tail_type == "wag":
                self._sphere("tail_tip", tail_end, (body_r * 0.20, body_r * 0.20, body_r * 0.24), "accent", "tail")

        self.height = max(head_center.z + head_r * 1.15, body_z + body_r)
        self.head_z = head_center.z
        self.radius = max(body_r, half_len * 0.6)
        self.body_z = body_z

    def _build_species_extras(self, H, b, body_r, half_len, body_z, head_center, head_r,
                              neck_base, neck_mid, head_joint, neck_r=0.05):
        kind = self.kind
        ears = b.get("ears")
        # ears
        for side, sign in (("L", 1.0), ("R", -1.0)):
            base = head_center + Vector((sign * head_r * 0.72, head_r * 0.05, head_r * 0.55))
            if ears == "long":
                self._sphere(f"ear.{side}", head_center + Vector((sign * head_r * 0.42, head_r * 0.10, head_r * 1.35)),
                             (head_r * 0.22, head_r * 0.11, head_r * 1.15), "fur", "head")
                self._sphere(f"ear_inner.{side}", head_center + Vector((sign * head_r * 0.42, head_r * 0.02, head_r * 1.35)),
                             (head_r * 0.13, head_r * 0.05, head_r * 0.95), "accent", "head")
            elif ears == "triangle":
                ear = bu.cone(self._name(f"ear.{side}"),
                              head_center + Vector((sign * head_r * 0.62, 0.05 * head_r, head_r * 1.05)),
                              head_r * 0.34, head_r * 0.03, head_r * 0.72, self._mat("fur"),
                              self.collection, vertices=12,
                              rotation=(0, math.radians(sign * 16), 0))
                self._attach(ear, "head")
            elif ears == "floppy":
                self._sphere(f"ear.{side}", head_center + Vector((sign * head_r * 0.82, head_r * 0.05, head_r * 0.30)),
                             (head_r * 0.20, head_r * 0.42, head_r * 0.52), "accent", "head")
            elif ears == "elephant":
                self._sphere(f"ear.{side}", head_center + Vector((sign * head_r * 1.05, head_r * 0.15, head_r * 0.10)),
                             (head_r * 0.28, head_r * 1.15, head_r * 1.20), "fur", "head")
            elif ears == "giraffe":
                self._sphere(f"ear.{side}", base, (head_r * 0.30, head_r * 0.12, head_r * 0.22), "fur", "head")
            elif ears == "deer":
                ear = bu.cone(self._name(f"ear.{side}"),
                              head_center + Vector((sign * head_r * 0.72, head_r * 0.15, head_r * 0.72)),
                              head_r * 0.24, head_r * 0.02, head_r * 0.55, self._mat("fur"),
                              self.collection, vertices=10,
                              rotation=(math.radians(-18), math.radians(sign * 55), 0))
                self._attach(ear, "head")
            else:
                self._sphere(f"ear.{side}", base, (head_r * 0.26, head_r * 0.13, head_r * 0.28), "fur", "head")

        horns = b.get("horns")
        if horns == "ossicones":
            for side, sign in (("L", 1.0), ("R", -1.0)):
                x = head_center.x + sign * head_r * 0.34
                stalk = bu.cylinder(self._name(f"ossicone.{side}"),
                                    (x, head_center.y + head_r * 0.05, head_center.z + head_r * 0.95),
                                    head_r * 0.10, head_r * 0.55, self._mat("accent"),
                                    self.collection, vertices=10)
                self._attach(stalk, "head")
                self._sphere(f"ossicone_tip.{side}",
                             (x, head_center.y + head_r * 0.05, head_center.z + head_r * 1.24),
                             (head_r * 0.15, head_r * 0.15, head_r * 0.14), "accent", "head")
        elif horns == "antlers":
            for side, sign in (("L", 1.0), ("R", -1.0)):
                base = head_center + Vector((sign * head_r * 0.38, head_r * 0.15, head_r * 0.85))
                for i, (tilt, height) in enumerate(((28, 0.9), (-24, 0.7))):
                    branch = bu.cone(self._name(f"antler.{side}.{i}"),
                                     (base.x, base.y, base.z + head_r * height * 0.5),
                                     head_r * 0.07, head_r * 0.02, head_r * height,
                                     self._mat("accent"), self.collection, vertices=8,
                                     rotation=(0, math.radians(sign * tilt), 0))
                    self._attach(branch, "head")
        elif horns == "cow":
            for side, sign in (("L", 1.0), ("R", -1.0)):
                horn = bu.cone(self._name(f"horn.{side}"),
                               (head_center.x + sign * head_r * 0.62, head_center.y + head_r * 0.15,
                                head_center.z + head_r * 0.85),
                               head_r * 0.13, head_r * 0.02, head_r * 0.42, self._mat("accent"),
                               self.collection, vertices=10,
                               rotation=(0, math.radians(sign * 60), 0))
                self._attach(horn, "head")

        if b.get("mane"):
            for i in range(7):
                ang = -0.9 + i * 0.30
                self._sphere(f"mane.{i}", (math.sin(ang) * head_r * 1.02, head_r * 0.30,
                                           math.cos(ang) * head_r * 1.02 + head_center.z),
                             (head_r * 0.30, head_r * 0.22, head_r * 0.30), "accent",
                             "head", noise=True)
        if b.get("trunk"):
            p0 = head_center + Vector((0, -head_r * 0.95, -head_r * 0.30))
            p1 = p0 + Vector((0, -head_r * 0.55, -head_r * 0.95))
            p2 = p1 + Vector((0, head_r * 0.10, -head_r * 0.85))
            self._segment("trunk1", p0, p1, head_r * 0.28, "fur", "head")
            self._segment("trunk2", p1, p2, head_r * 0.20, "fur", "head")
        if b.get("tusks"):
            for side, sign in (("L", 1.0), ("R", -1.0)):
                tusk = bu.cone(self._name(f"tusk.{side}"),
                               head_center + Vector((sign * head_r * 0.35, -head_r * 0.85, -head_r * 0.55)),
                               head_r * 0.07, head_r * 0.015, head_r * 0.45,
                               self._mat("belly"), self.collection, vertices=8,
                               rotation=(math.radians(20), 0, 0))
                self._attach(tusk, "head")
        if b.get("whiskers"):
            for side, sign in (("L", 1.0), ("R", -1.0)):
                for i, dz in enumerate((-0.10, 0.0, 0.10)):
                    muzzle = head_center + Vector((sign * head_r * 0.4, -head_r * 0.95, -head_r * 0.15 + dz * head_r))
                    bu.tube(self._name(f"whisker.{side}.{i}"), [
                        (muzzle.x, muzzle.y, muzzle.z),
                        (muzzle.x + sign * head_r * 0.55, muzzle.y - head_r * 0.30, muzzle.z + dz * head_r),
                    ], head_r * 0.012, self._mat("accent"), self.collection)
                    w = bpy.data.objects.get(self._name(f"whisker.{side}.{i}"))
                    self._attach(w, "head")

        pattern = b.get("pattern")
        if pattern == "spots":
            rng = random.Random(self.seed)
            for i in range(10):
                y = (rng.random() - 0.5) * half_len * 1.55
                z = body_z + (rng.random() - 0.45) * body_r * 1.3
                size = body_r * (0.16 + rng.random() * 0.12)
                for sign in (1.0, -1.0):
                    self._sphere(f"spot.{i}.{sign:+.0f}", (sign * body_r * 0.93, y, z),
                                 (body_r * 0.10, size, size * 0.85), "accent", "hips")
            for i in range(5):
                t = 0.15 + i * 0.16
                p = neck_base.lerp(head_joint, t) + Vector((0, -neck_r * 0.55, 0))
                for sign in (1.0, -1.0):
                    self._sphere(f"neck_spot.{i}.{sign:+.0f}", (p.x + sign * neck_r * 0.72, p.y, p.z),
                                 (neck_r * 0.30, neck_r * 0.22, neck_r * 0.30), "accent", "neck1" if t < 0.5 else "neck2")

    # ------------------------------------------------------------------- bird
    def _build_bird(self):
        H = float(self.spec.get("height") or SPECIES[self.kind]["height"])
        body_r = H * 0.24
        self._joint("hips", (0, 0, H * 0.46), "root")
        self._joint("chest", (0, -H * 0.03, H * 0.52), "hips")
        self._joint("neck", (0, -H * 0.06, H * 0.62), "chest")
        self._joint("head", (0, -H * 0.08, H * 0.72), "neck")
        self._joint("jaw", (0, -H * 0.16, H * 0.70), "head")
        self.jaw = self.joints["jaw"]
        head_c = Vector((0, -H * 0.09, H * 0.76))
        self._sphere("body", (0, 0, H * 0.48), (body_r, body_r * 1.25, body_r * 1.05), "fur", "hips")
        self._sphere("belly", (0, -H * 0.02, H * 0.44), (body_r * 0.78, body_r * 0.95, body_r * 0.75), "belly", "hips")
        self._sphere("head", head_c, (H * 0.15, H * 0.15, H * 0.16), "fur", "head")
        beak = bu.cone(self._name("beak"), (0, -H * 0.24, H * 0.75), H * 0.07, H * 0.005,
                       H * 0.14, self._mat("accent"), self.collection, vertices=10,
                       rotation=(math.radians(90), 0, 0))
        self._attach(beak, "head")
        for side, sign in (("L", 1.0), ("R", -1.0)):
            eye_p = head_c + Vector((sign * H * 0.09, -H * 0.10, H * 0.04))
            self._sphere(f"eye_white.{side}", eye_p, (H * 0.045, H * 0.028, H * 0.05), "eye", "head")
            self._sphere(f"pupil.{side}", eye_p + Vector((0, -H * 0.02, 0)), (H * 0.025, H * 0.017, H * 0.03), "pupil", "head")
            lid = bu.sphere(self._name(f"eyelid.{side}"), eye_p, (H * 0.048, H * 0.031, H * 0.054),
                            self._mat("fur"), self.collection, segments=12, rings=8)
            self._attach(lid, "head")
            lid.scale = (0.001, 0.001, 0.001)
            self.eyelids.append(lid)
            self._joint(f"wing.{side}", (sign * body_r * 0.85, 0, H * 0.50), "chest")
            wing = bu.sphere(self._name(f"wing.{side}"), (sign * body_r * 1.02, 0.01, H * 0.50),
                             (body_r * 0.20, body_r * 0.72, body_r * 0.55), self._mat("accent"),
                             self.collection, segments=14, rings=10)
            self._attach(wing, f"wing.{side}")
            self._joint(f"leg.{side}", (sign * H * 0.06, 0.0, H * 0.30), "hips")
            self._segment(f"leg.{side}", (sign * H * 0.06, 0.0, H * 0.30),
                          (sign * H * 0.06, -0.01, H * 0.05), H * 0.018, "accent", f"leg.{side}")
        tail = bu.cone(self._name("tail"), (0, body_r * 1.15, H * 0.48), body_r * 0.35, 0.0,
                       body_r * 0.75, self._mat("accent"), self.collection, vertices=10,
                       rotation=(math.radians(78), 0, 0))
        self._attach(tail, "hips")
        self.height = head_c.z + H * 0.16
        self.head_z = head_c.z
        self.radius = body_r
        self.body_z = H * 0.48

    # --------------------------------------------------------------- expression
    def set_expression(self, name: str, frame: int) -> None:
        expr = EXPRESSIONS.get(name, EXPRESSIONS["joyful"])
        if self.jaw:
            self.jaw.rotation_euler[0] = expr["jaw"]
            self.jaw.keyframe_insert("rotation_euler", frame=frame)
        for side_index, brow in enumerate(self.brows):
            sign = 1.0 if side_index % 2 == 0 else -1.0
            brow.rotation_euler[1] = expr["brow"] * sign
            brow.keyframe_insert("rotation_euler", frame=frame)


def build_character(actor: dict, collection=None, quality: float = 1.0) -> Character:
    char = Character(actor, collection=collection, quality=quality)
    return char.build()
