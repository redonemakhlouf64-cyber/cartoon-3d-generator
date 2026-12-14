"""Species metadata shared by the story generator and the Blender generator.

Pure Python on purpose: nothing in here imports bpy, so the catalogue can be
unit-tested on the phone (see tests/test_pipeline.py).
"""
from __future__ import annotations

# kind -> metadata
#   klass:    humanoid | quadruped | bird
#   height:   total standing height in metres (used for camera framing)
#   name_en / name_ar: how the species is referred to in generated prose
#   build:    detailed proportions consumed by character_generator.py
SPECIES: dict[str, dict] = {
    "boy": {
        "klass": "humanoid", "height": 1.42, "name_en": "boy", "name_ar": "الولد",
        "build": {"cloth": "shirt_shorts", "hair": "short", "build": "child"},
    },
    "girl": {
        "klass": "humanoid", "height": 1.36, "name_en": "girl", "name_ar": "البنت",
        "build": {"cloth": "dress", "hair": "pigtails", "build": "child"},
    },
    "child": {
        "klass": "humanoid", "height": 1.38, "name_en": "child", "name_ar": "الطفل",
        "build": {"cloth": "shirt_shorts", "hair": "short", "build": "child"},
    },
    "man": {
        "klass": "humanoid", "height": 1.78, "name_en": "man", "name_ar": "الرجل",
        "build": {"cloth": "shirt_trousers", "hair": "short", "build": "adult"},
    },
    "woman": {
        "klass": "humanoid", "height": 1.66, "name_en": "woman", "name_ar": "المرأة",
        "build": {"cloth": "dress", "hair": "long", "build": "adult"},
    },
    "giraffe": {
        "klass": "quadruped", "height": 3.2, "name_en": "giraffe", "name_ar": "الزرافة",
        "build": {"leg": 0.33, "body_r": 0.085, "body_len": 0.20, "neck": 0.45,
                  "neck_r": 0.048, "head_r": 0.052, "ears": "giraffe",
                  "horns": "ossicones", "tail": "tuft", "pattern": "spots"},
    },
    "elephant": {
        "klass": "quadruped", "height": 2.4, "name_en": "elephant", "name_ar": "الفيل",
        "build": {"leg": 0.30, "body_r": 0.18, "body_len": 0.22, "neck": 0.10,
                  "neck_r": 0.11, "head_r": 0.115, "ears": "elephant",
                  "trunk": True, "tusks": True, "tail": "string"},
    },
    "rabbit": {
        "klass": "quadruped", "height": 0.62, "name_en": "rabbit", "name_ar": "الأرنب",
        "build": {"leg": 0.09, "body_r": 0.12, "body_len": 0.15, "neck": 0.10,
                  "neck_r": 0.07, "head_r": 0.095, "ears": "long",
                  "tail": "puff", "hop": True},
    },
    "cat": {
        "klass": "quadruped", "height": 0.70, "name_en": "cat", "name_ar": "القطة",
        "build": {"leg": 0.12, "body_r": 0.08, "body_len": 0.17, "neck": 0.10,
                  "neck_r": 0.055, "head_r": 0.07, "ears": "triangle",
                  "tail": "curl", "whiskers": True},
    },
    "dog": {
        "klass": "quadruped", "height": 0.82, "name_en": "dog", "name_ar": "الكلب",
        "build": {"leg": 0.14, "body_r": 0.09, "body_len": 0.19, "neck": 0.10,
                  "neck_r": 0.06, "head_r": 0.075, "ears": "floppy",
                  "tail": "wag", "muzzle": True},
    },
    "lion": {
        "klass": "quadruped", "height": 1.15, "name_en": "lion", "name_ar": "الأسد",
        "build": {"leg": 0.15, "body_r": 0.09, "body_len": 0.20, "neck": 0.10,
                  "neck_r": 0.06, "head_r": 0.085, "ears": "round",
                  "tail": "tuft", "mane": True, "muzzle": True},
    },
    "bear": {
        "klass": "quadruped", "height": 1.35, "name_en": "bear", "name_ar": "الدب",
        "build": {"leg": 0.14, "body_r": 0.11, "body_len": 0.19, "neck": 0.08,
                  "neck_r": 0.075, "head_r": 0.085, "ears": "round",
                  "tail": "puff", "muzzle": True},
    },
    "fox": {
        "klass": "quadruped", "height": 0.72, "name_en": "fox", "name_ar": "الثعلب",
        "build": {"leg": 0.13, "body_r": 0.07, "body_len": 0.18, "neck": 0.10,
                  "neck_r": 0.05, "head_r": 0.065, "ears": "triangle",
                  "tail": "bushy", "muzzle": True},
    },
    "deer": {
        "klass": "quadruped", "height": 1.30, "name_en": "deer", "name_ar": "الغزال",
        "build": {"leg": 0.18, "body_r": 0.075, "body_len": 0.18, "neck": 0.16,
                  "neck_r": 0.045, "head_r": 0.055, "ears": "deer",
                  "horns": "antlers", "tail": "puff"},
    },
    "horse": {
        "klass": "quadruped", "height": 1.65, "name_en": "horse", "name_ar": "الحصان",
        "build": {"leg": 0.19, "body_r": 0.085, "body_len": 0.22, "neck": 0.16,
                  "neck_r": 0.05, "head_r": 0.06, "ears": "horse",
                  "tail": "string", "mane": True},
    },
    "cow": {
        "klass": "quadruped", "height": 1.40, "name_en": "cow", "name_ar": "البقرة",
        "build": {"leg": 0.16, "body_r": 0.12, "body_len": 0.22, "neck": 0.08,
                  "neck_r": 0.065, "head_r": 0.075, "ears": "cow",
                  "horns": "cow", "tail": "tuft"},
    },
    "sheep": {
        "klass": "quadruped", "height": 0.95, "name_en": "sheep", "name_ar": "الخروف",
        "build": {"leg": 0.13, "body_r": 0.13, "body_len": 0.18, "neck": 0.07,
                  "neck_r": 0.06, "head_r": 0.065, "ears": "cow",
                  "tail": "puff", "wool": True},
    },
    "bird": {
        "klass": "bird", "height": 0.42, "name_en": "bird", "name_ar": "العصفور",
        "build": {"body_r": 0.09, "head_r": 0.065, "tail": 0.08},
    },
}

# Prose keyword aliases (normalised to lowercase / stripped Arabic diacritics).
ALIASES: dict[str, list[str]] = {
    "boy": ["boy", "little boy", "ولد", "صبي", "طفل صغير", "الطفل"],
    "girl": ["girl", "little girl", "بنت", "فتاة", "الفتاة"],
    "child": ["child", "kid", "طفل", "الطفل"],
    "man": ["man", "father", "رجل", "اب", "الأب"],
    "woman": ["woman", "mother", "امرأة", "ام", "الأم"],
    "giraffe": ["giraffe", "زرافة", "الزرافة"],
    "elephant": ["elephant", "فيل", "الفيل"],
    "rabbit": ["rabbit", "bunny", "أرنب", "ارنب", "الأرنب"],
    "cat": ["cat", "kitten", "قطة", "قط", "القطة"],
    "dog": ["dog", "puppy", "كلب", "الكلب"],
    "lion": ["lion", "أسد", "اسد", "الأسد"],
    "bear": ["bear", "دب", "الدب"],
    "fox": ["fox", "ثعلب", "الثعلب"],
    "deer": ["deer", "غزال", "غزالة", "الغزال"],
    "horse": ["horse", "حصان", "الحصان"],
    "cow": ["cow", "بقرة", "البقرة"],
    "sheep": ["sheep", "خروف", "الخروف"],
    "bird": ["bird", "sparrow", "طائر", "عصفور", "العصفور"],
}

ENVIRONMENT_ALIASES: dict[str, list[str]] = {
    "forest": ["forest", "woods", "jungle", "غابة", "الغابة", "أدغال"],
    "meadow": ["meadow", "field", "grassland", "مرج", "حقل", "الحقل", "سهول"],
    "mountain": ["mountain", "mountains", "hill", "جبل", "جبال", "الجبال"],
    "village": ["village", "town", "قرية", "القرية"],
    "desert": ["desert", "sand", "صحراء", "الصحراء", "رمال"],
    "river": ["river", "lake", "stream", "نهر", "النهر", "بحيرة", "جدول"],
    "garden": ["garden", "flowers", "حديقة", "الحديقة", "زهور"],
    "road": ["road", "path", "street", "طريق", "الطريق", "شارع", "ممر"],
}

ACTION_ALIASES: dict[str, list[str]] = {
    "run": ["run", "running", "runs", "race", "chase", "يجري", "يركض", "جرى", "تجرى"],
    "walk": ["walk", "walking", "stroll", "wander", "يمشي", "مشى", "يتجول"],
    "jump": ["jump", "jumping", "leap", "hop", "يقفز", "قفز", "ينط"],
    "play": ["play", "playing", "game", "hide and seek", "يلعب", "لعب", "مرح"],
    "dance": ["dance", "dancing", "celebrate", "يرقص", "رقص", "يحتفل"],
    "sleep": ["sleep", "sleeping", "nap", "ينام", "نام", "نوم"],
    "explore": ["explore", "discover", "adventure", "يستكشف", "استكشاف", "مغامرة"],
    "graze": ["eat", "eating", "graze", "grazing", "يأكل", "أكل", "يرعى"],
    "talk": ["talk", "talking", "speak", "conversation", "يتحدث", "تحدث", "كلام"],
    "fly": ["fly", "flying", "soar", "يطير", "طار", "تحلق"],
    "swim": ["swim", "swimming", "يسبح", "سبح", "سباحة"],
}

TIME_ALIASES: dict[str, list[str]] = {
    "morning": ["morning", "sunrise", "dawn", "صباح", "الصباح", "فجر"],
    "day": ["day", "sunny", "noon", "afternoon", "نهار", "النهار", "ظهر", "مشمس"],
    "sunset": ["sunset", "dusk", "evening", "golden hour", "غروب", "الغروب", "مساء"],
    "night": ["night", "moon", "starry", "midnight", "ليل", "الليل", "قمر", "نجوم"],
}

MOOD_ALIASES: dict[str, list[str]] = {
    "joyful": ["happy", "joy", "fun", "friendly", "playful", "سعيد", "مرح", "ودود", "لعب"],
    "calm": ["calm", "quiet", "peaceful", "gentle", "هادئ", "سلام", "طمأنينة"],
    "brave": ["brave", "adventure", "curious", "explore", "شجاع", "فضول", "مغامرة"],
    "magical": ["magic", "magical", "dream", "wonder", "سحر", "حلم", "عجيب"],
}

DEFAULT_COMPANION = {
    "forest": "rabbit", "meadow": "rabbit", "mountain": "deer",
    "village": "dog", "desert": "fox", "river": "rabbit",
    "garden": "cat", "road": "dog",
}

HUMAN_KINDS = ["boy", "girl", "child", "man", "woman"]
ANIMAL_KINDS = [k for k in SPECIES if k not in HUMAN_KINDS]


def species_height(kind: str) -> float:
    return float(SPECIES.get(kind, SPECIES["rabbit"])["height"])


def species_klass(kind: str) -> str:
    return str(SPECIES.get(kind, SPECIES["rabbit"])["klass"])
