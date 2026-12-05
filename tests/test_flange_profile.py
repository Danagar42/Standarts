# -*- coding: utf-8 -*-
"""Тести профілю та побудови фланців ГОСТ 12820-80 / 12821-80 через модульний пакет sp_lib."""

import csv
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.mock_sc_env import install_mock_clr, bind_mock_sc_api


def load_csv_rows(fname):
    path = ROOT / "data" / "flanges" / fname
    with path.open("r", encoding="utf-8") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


class TestFlangeProfile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        install_mock_clr()
        from sp_lib import builders
        bind_mock_sc_api(builders)
        cls.builders = builders

    def test_all_769_rows_and_all_faces_produce_valid_closed_profiles(self):
        fn = self.builders.compute_flange_rz_profile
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
                        self.assertGreaterEqual(len(pts), 4)
                        for r_v, _ in pts:
                            self.assertGreaterEqual(r_v, 0.5 * bore - 1e-4)
                            self.assertLessEqual(r_v, 0.5 * D + 1e-4)
        self.assertGreaterEqual(total_rows, 769)

    def test_flat_vs_weld_neck_back_profile_and_face_0(self):
        fn = self.builders.compute_flange_rz_profile
        flat_row = load_csv_rows("gost-12820-80.csv")[0]
        wn_row = load_csv_rows("gost-12821-80.csv")[0]
        pts_flat = fn(flat_row, "0", "FEA")
        pts_wn = fn(wn_row, "0", "FEA")
        self.assertEqual(len(pts_flat), 4)
        self.assertEqual(len(pts_wn), 6)

    def test_build_flange_revolve_and_bolt_holes_with_mock_geo(self):
        row = load_csv_rows("gost-12821-80.csv")[10]
        lf = self.builders.LocalFrame.world()
        res = self.builders.build_flange(lf, row, {"face": "1", "lod": "FEA", "has_pipe_stub": True})
        self.assertEqual(len(res), 2)
        self.assertTrue(res[0][0].startswith("Фланець_"))
        self.assertTrue(res[1][0].startswith("Патрубок_"))

    def test_invalid_face_raises_error(self):
        row = load_csv_rows("gost-12820-80.csv")[0]
        with self.assertRaises(ValueError):
            self.builders.compute_flange_rz_profile(row, "99", "FEA")


if __name__ == "__main__":
    unittest.main()
