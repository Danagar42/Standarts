import ast
import csv
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def load_flange_fns():
    src = (ROOT / "spaceclaim_standard_parts_generator.py").read_text(encoding="utf-8")
    marker = "def compute_flange_rz_profile("
    end_marker = "BUILDER_REGISTRY = {"
    start = src.index(marker)
    end = src.index(end_marker)
    end = src.index("}", end) + 1
    ns = {
        "math": math,
        "json": json,
        "unicode": str,
        "basestring": str,
        "build_flat_washer": lambda *a, **kw: None,
        "build_hex_nut": lambda *a, **kw: None,
        "build_hex_bolt": lambda *a, **kw: None,
        "build_stud": lambda *a, **kw: None,
    }
    helper_start = src.index("def to_unicode(")
    helper_end = src.index("def get_app_data_root(")
    exec(src[helper_start:helper_end], ns)
    exec(src[start:end], ns)
    return ns


def load_flange_profile_fn():
    return load_flange_fns()["compute_flange_rz_profile"]


def load_csv_rows(fname):
    path = ROOT / "data" / "flanges" / fname
    with path.open("r", encoding="utf-8") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


class TestFlangeProfile(unittest.TestCase):
    def test_all_769_rows_and_all_faces_produce_valid_closed_profiles(self):
        fn = load_flange_profile_fn()
        total_rows = 0
        for fname in ("gost-12820-80.csv", "gost-12821-80.csv"):
            rows = load_csv_rows(fname)
            total_rows += len(rows)
            for row in rows:
                D = float(row["D"])
                bore = float(row["bore"])
                faces = ["0"] + sorted(json.loads(row["faces_json"]).keys(), key=int)
                for face_id in faces:
                    for lod in ("FEA", "FULL"):
                        pts = fn(row, face_id, lod)
                        self.assertGreaterEqual(len(pts), 4, f"{row['size']} face={face_id}")
                        for r_mm, z_mm in pts:
                            self.assertGreaterEqual(r_mm, 0.5 * bore - 1e-6, row["size"])
                            self.assertLessEqual(r_mm, 0.5 * D + 1e-6, row["size"])
                        area2 = sum(
                            pts[i][0] * pts[(i + 1) % len(pts)][1]
                            - pts[(i + 1) % len(pts)][0] * pts[i][1]
                            for i in range(len(pts))
                        )
                        self.assertGreater(abs(area2), 1.0, f"Degenerate area {row['size']} face={face_id}")
        self.assertEqual(total_rows, 769)

    def test_flat_vs_weld_neck_back_profile_and_face_0(self):
        fn = load_flange_profile_fn()
        row_flat = load_csv_rows("gost-12820-80.csv")[0]
        pts_flat = fn(row_flat, "0", "FEA")
        self.assertEqual(
            pts_flat,
            [
                (0.5 * float(row_flat["bore"]), 0.0),
                (0.5 * float(row_flat["D"]), 0.0),
                (0.5 * float(row_flat["D"]), -float(row_flat["b"])),
                (0.5 * float(row_flat["bore"]), -float(row_flat["b"])),
            ],
        )

        row_wn = load_csv_rows("gost-12821-80.csv")[0]
        pts_wn = fn(row_wn, "0", "FEA")
        self.assertEqual(
            pts_wn,
            [
                (0.5 * float(row_wn["bore"]), 0.0),
                (0.5 * float(row_wn["D"]), 0.0),
                (0.5 * float(row_wn["D"]), -float(row_wn["b"])),
                (0.5 * float(row_wn["Dm"]), -float(row_wn["b"])),
                (0.5 * float(row_wn["Dn"]), -float(row_wn["h4"])),
                (0.5 * float(row_wn["bore"]), -float(row_wn["h4"])),
            ],
        )

    def test_lod_full_vs_fea_for_faces_1_6_7(self):
        fn = load_flange_profile_fn()
        rows_wn = load_csv_rows("gost-12821-80.csv")
        row_f6 = next(r for r in rows_wn if "6" in json.loads(r["faces_json"]))
        row_f7 = next(r for r in rows_wn if "7" in json.loads(r["faces_json"]))

        # Face 1: FULL has bevel at D2/2 + h; FEA has orthogonal drop at D2/2
        row_f1 = next(r for r in rows_wn if "1" in json.loads(r["faces_json"]))
        v1 = json.loads(row_f1["faces_json"])["1"]
        pts1_fea = fn(row_f1, "1", "FEA")
        pts1_full = fn(row_f1, "1", "FULL")
        self.assertIn((0.5 * v1["D2"], 0.0), pts1_fea)
        self.assertIn((0.5 * v1["D2"] + v1["h"], 0.0), pts1_full)

        # Face 6: FULL has 20.5 deg cone (2 points from bore to D7/2) + bevel; FEA has orthogonal steps
        v6 = json.loads(row_f6["faces_json"])["6"]
        pts6_fea = fn(row_f6, "6", "FEA")
        pts6_full = fn(row_f6, "6", "FULL")
        r_bore = 0.5 * float(row_f6["bore"])
        z_cone = v6["h"] - (0.5 * v6["D7"] - r_bore) * math.tan(20.5 * math.pi / 180.0)
        self.assertAlmostEqual(pts6_full[0][0], r_bore)
        self.assertAlmostEqual(pts6_full[0][1], z_cone)
        self.assertEqual(pts6_full[1], (0.5 * v6["D7"], float(v6["h"])))
        self.assertIn((0.5 * v6["D7"], z_cone), pts6_fea)

        # Face 7: FULL has 16-segment arc (17 points) + D9 bevel; FEA has trapezoidal groove + D9 step
        v7 = json.loads(row_f7["faces_json"])["7"]
        pts7_fea = fn(row_f7, "7", "FEA")
        pts7_full = fn(row_f7, "7", "FULL")
        self.assertGreater(len(pts7_full), len(pts7_fea) + 10)
        self.assertIn((0.5 * v7["D9"] + v7["h"], 0.0), pts7_full)
        self.assertIn((0.5 * v7["D9"], 0.0), pts7_fea)

    def test_bore_clipping_and_invalid_face_errors(self):
        fn = load_flange_profile_fn()
        rows_wn = load_csv_rows("gost-12821-80.csv")
        row_dn300 = next(r for r in rows_wn if r["size"] == "DN300_PN1_R1")
        for fid in ("8", "9"):
            pts = fn(row_dn300, fid, "FULL")
            r_bore = 0.5 * float(row_dn300["bore"])
            for r_mm, _ in pts:
                self.assertGreaterEqual(r_mm, r_bore - 1e-6)

        row_dn400 = next(r for r in rows_wn if r["size"] == "DN400_PN6.3_R1")
        pts_f4 = fn(row_dn400, "4", "FULL")
        self.assertGreaterEqual(len(pts_f4), 4)
        for r_mm, _ in pts_f4:
            self.assertGreaterEqual(r_mm, 0.5 * float(row_dn400["bore"]) - 1e-6)

        with self.assertRaises(ValueError):
            fn(row_dn300, "99", "FEA")

    def test_build_flange_revolve_and_bolt_holes_with_mock_geo(self):
        ns = load_flange_fns()
        calls = {"revolve": [], "cylinders": [], "subtracted": []}

        class FakeBody:
            def Subtract(self, items):
                calls["subtracted"].extend(items)

        class FakeGeo:
            @staticmethod
            def revolve_rz_profile(lf, pts):
                calls["revolve"].append(pts)
                return FakeBody()

            @staticmethod
            def cylinder(lf, radius_mm, z0_mm, z1_mm, cx_mm=0.0, cy_mm=0.0):
                c = (radius_mm, z0_mm, z1_mm, cx_mm, cy_mm)
                calls["cylinders"].append(c)
                return c

            @staticmethod
            def _body_list(items):
                return list(items)

        ns["GeoPrimitives"] = FakeGeo
        row_wn = load_csv_rows("gost-12821-80.csv")[0]
        res = ns["build_flange"](None, row_wn, {"face": "1", "flange_type": "weld_neck", "lod": "FULL"})
        self.assertEqual(len(res), 1)
        name, body = res[0]
        self.assertIn(row_wn["size"], name)
        self.assertIsInstance(body, FakeBody)
        self.assertEqual(len(calls["revolve"]), 1)
        n_holes = int(row_wn["n"])
        self.assertEqual(len(calls["cylinders"]), n_holes)
        self.assertEqual(len(calls["subtracted"]), n_holes)

        r_pitch = 0.5 * float(row_wn["D1"])
        r_hole = 0.5 * float(row_wn["d"])
        for rad, z0, z1, cx, cy in calls["cylinders"]:
            self.assertAlmostEqual(rad, r_hole)
            self.assertAlmostEqual(z0, -float(row_wn["b"]) - 2.0)
            self.assertGreater(z1, 0.0)
            self.assertAlmostEqual(math.hypot(cx, cy), r_pitch, places=6)

        # weld_neck option on a flat row without h4 must fail fast
        row_flat = load_csv_rows("gost-12820-80.csv")[0]
        with self.assertRaises(ValueError):
            ns["build_flange"](None, row_flat, {"face": "1", "flange_type": "weld_neck", "lod": "FEA"})

    def test_builder_registered_and_no_python3_only_syntax(self):
        src = (ROOT / "spaceclaim_standard_parts_generator.py").read_text(encoding="utf-8")
        self.assertIn('"flange": build_flange', src)
        self.assertIn("def build_flange(", src)
        self.assertNotIn("pathlib", src)

        tree = ast.parse(src)
        for node in ast.walk(tree):
            self.assertNotIsInstance(node, ast.JoinedStr, "f-strings break IronPython 2.7")
            self.assertNotIsInstance(node, ast.YieldFrom, "yield from breaks IronPython 2.7")
            self.assertNotIsInstance(node, ast.AnnAssign, "variable annotations break IronPython 2.7")
            if isinstance(node, ast.FunctionDef):
                self.assertIsNone(node.returns, f"Return annotation on {node.name} breaks IronPython 2.7")
                for arg in node.args.args:
                    self.assertIsNone(arg.annotation, f"Arg annotation on {node.name}.{arg.arg} breaks IronPython 2.7")


if __name__ == "__main__":
    unittest.main()
