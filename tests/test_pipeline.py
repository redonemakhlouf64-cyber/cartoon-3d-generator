"""End-to-end tests for the pure-Python half of the pipeline (no Blender needed).

Run on Android/Termux:
    python -m unittest discover -s tests -v
or:
    python tests/test_pipeline.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from c3d_config import load_config, preset_config, stable_seed  # noqa: E402
from scene_planner import plan_story, validate_plan  # noqa: E402
from shards import compute_shards  # noqa: E402
from species_catalog import SPECIES, species_height  # noqa: E402
from story_generator import build_story, detect_terms, is_arabic, normalize  # noqa: E402
from species_catalog import ACTION_ALIASES, ENVIRONMENT_ALIASES  # noqa: E402


EN_IDEA = "A little boy runs through a beautiful green forest while a friendly giraffe follows him."
AR_IDEA = "طفل صغير يركض في غابة جميلة خضراء بينما تتبعه زرافة ودودة."


class StoryTests(unittest.TestCase):
    def test_detects_english_idea(self):
        story = build_story(EN_IDEA)
        self.assertEqual(story["language"], "en")
        self.assertEqual(story["environment"], "forest")
        self.assertEqual(story["cast"][0]["kind"], "boy")
        self.assertEqual(story["cast"][1]["kind"], "giraffe")
        self.assertEqual(story["idea_action"], "run")
        self.assertEqual(story["frame_count"], 960)
        self.assertGreaterEqual(story["duration_seconds"], 30)
        self.assertLessEqual(story["duration_seconds"], 60)

    def test_detects_arabic_idea(self):
        story = build_story(AR_IDEA)
        self.assertEqual(story["language"], "ar")
        self.assertEqual(story["environment"], "forest")
        self.assertEqual(story["cast"][0]["kind"], "boy")
        self.assertEqual(story["cast"][1]["kind"], "giraffe")
        self.assertEqual(story["idea_action"], "run")
        self.assertIn("الغابة", story["title"])

    def test_arabic_normalization_and_prefixes(self):
        self.assertTrue(is_arabic(AR_IDEA))
        # "وبالغابة" = و + ب + الغابة
        self.assertEqual(detect_terms(normalize("ذهب وبالغابة"), ENVIRONMENT_ALIASES, True)[0], "forest")
        self.assertEqual(normalize("زَرَافَةٌ"), normalize("زرافة"))

    def test_english_word_boundaries(self):
        # "caterpillar" must not match "cat"
        self.assertNotIn("cat", detect_terms("a caterpillar crawls", ENVIRONMENT_ALIASES, False))
        self.assertEqual(detect_terms("two giraffes run", {"giraffe": ["giraffe"]}, False), ["giraffe"])

    def test_action_detection_en_ar(self):
        self.assertEqual(detect_terms("she jumps and dances", ACTION_ALIASES, False)[:2], ["jump", "dance"])
        self.assertIn("jump", detect_terms(normalize("الطفل يقفز"), ACTION_ALIASES, True))

    def test_deterministic(self):
        a = build_story(EN_IDEA, seed=123)
        b = build_story(EN_IDEA, seed=123)
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
        self.assertEqual(stable_seed("abc"), stable_seed("abc"))
        self.assertNotEqual(stable_seed("abc"), stable_seed("abd"))

    def test_unknown_idea_still_produces_valid_story(self):
        story = build_story("zzzz qqqq")
        self.assertEqual(len(story["scenes"]), 5)
        self.assertEqual(len(story["cast"]), 2)
        for scene in story["scenes"]:
            self.assertGreaterEqual(scene["duration_frames"], 24)
            self.assertTrue(scene["description"])

    def test_duration_clamped(self):
        self.assertLessEqual(build_story("a cat walks", duration=5)["duration_seconds"], 60)
        self.assertGreaterEqual(build_story("a cat walks", duration=500)["duration_seconds"], 60)

    def test_short_vertical_duration(self):
        story = build_story("a cat walks", duration=9, min_seconds=4)
        self.assertGreaterEqual(story["duration_seconds"], 8)
        self.assertLessEqual(story["duration_seconds"], 10)

    def test_all_species_have_metadata(self):
        for kind, meta in SPECIES.items():
            self.assertIn(meta["klass"], {"humanoid", "quadruped", "bird"})
            self.assertGreater(meta["height"], 0.1, kind)
            self.assertTrue(meta["name_en"])
            self.assertTrue(meta["name_ar"])


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config()
        self.story = build_story(EN_IDEA)
        self.plan = plan_story(self.story, self.config, preset="preview")

    def test_plan_covers_every_frame_once(self):
        validate_plan(self.plan)
        frames = sum(s["duration_frames"] for s in self.plan["shots"])
        self.assertEqual(frames, self.plan["frame_count"])
        self.assertEqual(self.plan["frame_end"], self.story["frame_count"])
        self.assertEqual(self.plan["fps"], 24)

    def test_preview_and_final_resolutions(self):
        self.assertEqual((self.plan["width"], self.plan["height"]), (480, 854))
        final = plan_story(self.story, self.config, preset="final")
        self.assertEqual((final["width"], final["height"]), (1080, 1920))

    def test_shards_cover_range(self):
        shards = self.plan["shards"]
        self.assertEqual(shards[0]["start"], 1)
        self.assertEqual(shards[-1]["end"], self.plan["frame_end"])
        self.assertEqual(sum(s["frames"] for s in shards), self.plan["frame_count"])
        for prev, nxt in zip(shards, shards[1:]):
            self.assertEqual(nxt["start"], prev["end"] + 1)

    def test_actors_have_paths_and_actions(self):
        for shot in self.plan["shots"]:
            self.assertGreaterEqual(len(shot["actors"]), 1)
            hero = shot["actors"][0]
            self.assertEqual(hero["id"], "hero")
            self.assertEqual(len(hero["from"]), 2)
            self.assertEqual(len(hero["to"]), 2)
            self.assertTrue(hero["action"])

    def test_every_planned_action_is_supported_by_engine(self):
        # animation_engine.ACTIONS is the contract; keep the list in sync here.
        supported = {"walk", "run", "jump", "play", "dance", "sleep", "explore",
                     "graze", "talk", "look", "idle", "fly", "swim"}
        for shot in self.plan["shots"]:
            for actor in shot["actors"]:
                self.assertIn(actor["action"], supported)

    def test_preset_lookup_rejects_unknown(self):
        with self.assertRaises(ValueError):
            preset_config(self.config, "ultra")


class ShardTests(unittest.TestCase):
    def test_balanced(self):
        shards = compute_shards(1, 100, 3)
        self.assertEqual([s["frames"] for s in shards], [34, 33, 33])
        self.assertEqual(shards[0]["start"], 1)
        self.assertEqual(shards[-1]["end"], 100)

    def test_more_shards_than_frames(self):
        shards = compute_shards(1, 3, 99)
        self.assertEqual(len(shards), 3)

    def test_single_shard(self):
        shards = compute_shards(7, 20, 1)
        self.assertEqual(len(shards), 1)
        self.assertEqual(shards[0]["start"], 7)
        self.assertEqual(shards[0]["end"], 20)


class OutputTests(unittest.TestCase):
    def test_json_roundtrip_preserves_arabic(self):
        story = build_story(AR_IDEA)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "story.json"
            path.write_text(json.dumps(story, ensure_ascii=False), encoding="utf-8")
            loaded = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(loaded["title"], story["title"])
        self.assertIn("الغابة", loaded["title"])
        self.assertEqual(loaded["cast"][1]["kind"], "giraffe")


if __name__ == "__main__":
    unittest.main(verbosity=2)
