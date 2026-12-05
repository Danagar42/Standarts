import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


class TestFlangeData(unittest.TestCase):
    def test_catalog_contains_flanges_and_valid_csvs(self):
        cat = json.loads((DATA / "catalog.json").read_text(encoding="utf-8"))
        cats = {c["category"]: c["standards"] for c in cat["categories"]}
        self.assertIn("Фланці", cats)
        flanges = {s["id"]: s for s in cats["Фланці"]}
        self.assertTrue(
            {"gost-12820-80", "gost-12821-80", "en-1092-1-01", "en-1092-1-11", "gost-28759-2-90", "gost-28759-3-90"}.issubset(
                set(flanges.keys())
            )
        )

        total_rows = 0
        for std_id, meta in flanges.items():
            self.assertEqual(meta["builder"], "flange")
            self.assertFalse(meta["has_length"])
            csv_path = DATA / meta["csv_file"]
            self.assertTrue(csv_path.is_file())
            lines = [ln for ln in csv_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            headers = lines[0].split(";")
            self.assertIn("faces_json", headers)
            self.assertIn("pipe_label", headers)
            idx_faces = headers.index("faces_json")
            for ln in lines[1:]:
                vals = ln.split(";")
                self.assertEqual(len(vals), len(headers), ln)
                faces = json.loads(vals[idx_faces])
                self.assertIsInstance(faces, dict)
                self.assertGreater(len(faces), 0)
                total_rows += 1
        self.assertGreaterEqual(total_rows, 769)

    def test_flange_columns_and_geometry_invariants(self):
        expected_headers = [
            "size", "pipe_label", "pipe_od", "dn", "pressure", "series", "pipe",
            "D", "D1", "b", "bore", "n", "d", "bolt", "Dm", "Dn", "h4", "faces_json",
        ]
        cat = json.loads((DATA / "catalog.json").read_text(encoding="utf-8"))
        cats = {c["category"]: c["standards"] for c in cat["categories"]}
        self.assertIn("Фланці", cats)
        flanges = {s["id"]: s for s in cats["Фланці"]}
        self.assertEqual(flanges["gost-12820-80"]["flange_type"], "flat")
        self.assertEqual(flanges["gost-12821-80"]["flange_type"], "weld_neck")

        for std_id, meta in flanges.items():
            csv_path = DATA / meta["csv_file"]
            lines = [ln for ln in csv_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            headers = lines[0].split(";")
            self.assertEqual(headers, expected_headers)
            idx = {h: i for i, h in enumerate(headers)}
            seen_sizes = set()
            for ln in lines[1:]:
                vals = ln.split(";")
                size_id = vals[idx["size"]]
                self.assertNotIn(size_id, seen_sizes, f"Duplicate size {size_id} in {std_id}")
                seen_sizes.add(size_id)

                D = float(vals[idx["D"]])
                D1 = float(vals[idx["D1"]])
                b = float(vals[idx["b"]])
                bore = float(vals[idx["bore"]])
                n = int(vals[idx["n"]])
                d_hole = float(vals[idx["d"]])

                self.assertLess(bore, D)
                self.assertLess(bore, D1)
                self.assertLess(D1, D)
                self.assertGreater(b, 0)
                self.assertGreaterEqual(n, 4)
                self.assertGreater(d_hole, 0)

                if std_id == "gost-12821-80":
                    Dm = float(vals[idx["Dm"]])
                    Dn = float(vals[idx["Dn"]])
                    h4 = float(vals[idx["h4"]])
                    self.assertLess(bore, Dn)
                    self.assertLess(Dn, D)
                    self.assertLess(bore, Dm)
                    self.assertLess(Dm, D)
                    self.assertGreater(h4, b)


if __name__ == "__main__":
    unittest.main()
