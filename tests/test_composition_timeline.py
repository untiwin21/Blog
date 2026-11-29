from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "lecture"))
from media import align, readable_captions
from scenes import scene_frame, scene_spec
from timeline import build, positions


class CompositionTimelineTests(unittest.TestCase):
    def test_overlay_is_split_around_insert_and_removed_source(self):
        planned = build([(0, 8), (12, 20)], [{"at": 5, "seconds": 12, "scene": {}}])
        self.assertEqual(positions(planned), [(0, 5, 0), (5, 8, 17), (12, 20, 20)])
        self.assertEqual(planned[-1]["output_end"], 28)
        captions = align([{"start": 4, "end": 13, "text": "example"}], positions(planned))
        self.assertEqual([(row["start"], row["end"]) for row in captions], [(4, 5), (17, 20), (20, 21)])

    def test_invalid_anchor_leaves_plan_unrenderable(self):
        with self.assertRaises(ValueError):
            build([(0, 8), (12, 20)], [{"at": 10, "seconds": 12, "scene": {}}])

    def test_layer_geometry_is_bounded_and_animates(self):
        arrow = {"type": "arrow", "geometry": [60, 70, 100, 70, 7],
                 "target": [60, 70, 830, 70, 7], "reveal": .4, "color": "mint"}
        raw = {"kind": "composition", "elements": [arrow]}
        start, end = scene_frame(raw, 0), scene_frame(raw, 1)
        self.assertEqual(start.size, (1920, 1080))
        self.assertNotEqual(start.getpixel((400, 70)), end.getpixel((400, 70)))
        with self.assertRaises(ValueError):
            scene_spec({"kind": "composition", "elements": [{**arrow, "target": [60, 1100, 830, 70, 7]}]})

    def test_caption_length_drives_split_duration(self):
        rows = readable_captions({"start": 10, "end": 17, "text": "short phrase " * 7}, width=19)
        speeds = [len(row["text"]) / (row["end"] - row["start"]) for row in rows]
        self.assertAlmostEqual(max(speeds), min(speeds))


if __name__ == "__main__":
    unittest.main()
