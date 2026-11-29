"""Deterministic checks for science scenes, caption safeguards and the local session."""

import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "lecture"))

import media
from review_tools import apply_caption_correction
from scenes import arm_points, grid_values, scene_frame, scene_spec, step_value
from studio_server import owner_token


class StudioTests(unittest.TestCase):
    def test_scene_equations_and_time_alignment(self):
        self.assertEqual(step_value(0, .35, 2), 0)
        self.assertAlmostEqual(step_value(20, 1, 2), 1)
        self.assertAlmostEqual(grid_values(.9, 6)[0], .9 ** 5)
        self.assertEqual(grid_values(.9, 6)[15], 0)
        _, tip = arm_points(1, 1, 0, math.pi / 2)
        self.assertAlmostEqual(tip[0], 1)
        self.assertAlmostEqual(tip[1], 1)
        for kind in ("matrix_transform", "two_link_arm", "step_response", "value_iteration", "gradient_descent"):
            self.assertNotEqual(scene_frame({"kind": kind}, .1).tobytes(),
                                scene_frame({"kind": kind}, .95).tobytes())
        with self.assertRaises(ValueError):
            scene_spec({"kind": "step_response", "damping": -1})
        segments = media.align([{"start": .5, "end": 4.5, "scene": {"kind": "two_link_arm"}}],
                               [(0, 2), (3, 5)])
        self.assertEqual([(row["start"], row["end"]) for row in segments], [(.5, 2.0), (2, 3.5)])
        self.assertEqual(segments[-1]["start_fraction"], .625)

    def test_only_surface_transcription_fixes(self):
        self.assertTrue(apply_caption_correction("Use Bellmon equation.", "Use Bellman equation.",
                                                 "Bellman equation", "Use the Bellman equation."))
        self.assertFalse(apply_caption_correction("Reward is 0.", "Reward is 1.", "Reward is 1", "Reward is 1."))
        self.assertFalse(apply_caption_correction("Does not converge.", "Does converge.",
                                                  "converge", "This sequence may converge."))
        cue = {"text": "A long caption. " * 15, "start": 0, "end": 12}
        rows = media.readable_captions(cue)
        self.assertTrue(all(len(row["text"].splitlines()) <= 2 for row in rows))
        self.assertAlmostEqual(rows[-1]["end"], cue["end"])

    def test_owner_session_survives_worker_restart(self):
        with TemporaryDirectory() as root:
            path = Path(root)
            first = owner_token(path)
            self.assertEqual(len(first), 43)
            self.assertEqual(first, owner_token(path))


if __name__ == "__main__":
    unittest.main()
