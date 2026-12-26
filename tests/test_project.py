"""Fast checks that need no Blender:  python -m unittest discover -s tests -v"""
import hashlib
import math
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from dyson.gears import mesh_phase, outline  # noqa: E402
from dyson.timeline import composite_plan, config, load_json, shot_table  # noqa: E402
import plan_chunks  # noqa: E402


class Timing(unittest.TestCase):
    def test_eleven_shots_total_exactly_thirty_seconds(self):
        cfg, shots = config()
        self.assertEqual(len(shots), 11)
        self.assertEqual(sum(s["frames"] for s in shots), 720)
        self.assertEqual(720 / cfg["fps"], 30.0)

    def test_every_output_frame_once_with_unit_weight(self):
        plan = composite_plan()
        self.assertEqual(sorted(plan), list(range(1, 721)))
        for sources in plan.values():
            self.assertAlmostEqual(sum(w for *_, w in sources), 1.0)

    def test_dissolve_sources_are_rendered(self):
        ranges = {r["id"]: (r["render_start"], r["render_end"]) for r in shot_table()}
        for sources in composite_plan().values():
            for shot, frame, _ in sources:
                self.assertTrue(ranges[shot][0] <= frame <= ranges[shot][1])

    def test_delivery_format(self):
        cfg, _ = config()
        self.assertEqual(cfg["resolution"], [2560, 1440])
        self.assertEqual(cfg["quality"]["final"]["scale"], 100)


class Chunks(unittest.TestCase):
    def test_every_frame_in_exactly_one_chunk(self):
        for size in (1, 3, 4, 7, 24):
            chunks = plan_chunks.plan(size)
            self.assertLessEqual(len(chunks), 256)
            got = [(c["shot"], f) for c in chunks for f in range(c["start"], c["end"] + 1)]
            want = [(r["id"], f) for r in shot_table() for f in range(r["render_start"], r["render_end"] + 1)]
            self.assertEqual(sorted(got), sorted(want))


class Workflow(unittest.TestCase):
    def test_never_more_than_twenty_concurrent_jobs(self):
        text = (ROOT / ".github/workflows/render.yml").read_text()
        limits = re.findall(r"^\s*max-parallel:\s*(.+)$", text, re.M)
        self.assertEqual(limits, ["20"])
        self.assertEqual(len(re.findall(r"^\s*strategy:", text, re.M)), 1)  # one fan-out only
        self.assertRegex(text, r"(?m)^concurrency:\n  group: dyson-render\n")


class Inputs(unittest.TestCase):
    def test_reference_images_are_the_approved_ones(self):
        for ref in load_json("config/assets.json")["references"]:
            data = (ROOT / ref["file"]).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), ref["sha256"], ref["file"])


class Gears(unittest.TestCase):
    """Roll each meshing pair through a full tooth and look for overlap."""

    @staticmethod
    def polygon(teeth, module, phase, cx, cy):
        return [(cx + r * math.cos(a + phase), cy + r * math.sin(a + phase)) for a, r in outline(teeth, module)]

    @staticmethod
    def inside(pt, poly):
        x, y, hit = pt[0], pt[1], False
        for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) / (y2 - y1) * (x2 - x1):
                hit = not hit
        return hit

    def test_teeth_do_not_interpenetrate(self):
        for na, nb, module in ((48, 12, 0.17), (40, 12, 0.14)):
            beta, phase_a = math.radians(40), 0.11
            dist = (na + nb) * module / 2
            cx, cy = dist * math.cos(beta), dist * math.sin(beta)
            phase_b = mesh_phase(beta, na, phase_a, nb)
            for step in range(24):
                da = math.tau / na * step / 24
                a = self.polygon(na, module, phase_a + da, 0, 0)
                b = self.polygon(nb, module, phase_b - da * na / nb, cx, cy)
                for src, dst in ((a, b), (b, a)):
                    dense = [((x1 * (1 - t) + x2 * t), (y1 * (1 - t) + y2 * t))
                             for (x1, y1), (x2, y2) in zip(src, src[1:] + src[:1]) for t in (0, 0.25, 0.5, 0.75)]
                    bad = [p for p in dense if math.dist(p, (cx, cy)) < dist and math.hypot(*p) < dist and self.inside(p, dst)]
                    self.assertEqual(len(bad), 0, f"{na}/{nb} overlap at step {step}")


if __name__ == "__main__":
    unittest.main()
