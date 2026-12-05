# -*- coding: utf-8 -*-
"""
Детектори критичних багів аудиту v0.17.0 (C1, C2, C4-C8).
Кожен тест фіксує реальний дефект і помічений @unittest.expectedFailure на час Хвилі 0;
у міру виправлення в Хвилі 1 (дані) та Хвилі 2 (3D-геометрія) відповідні @expectedFailure знімаються.
"""

import csv
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.mock_sc_env import install_mock_clr, bind_mock_sc_api


class TestAuditRegressions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disposables = install_mock_clr()
        from sp_lib import builders, data
        bind_mock_sc_api(builders)
        cls.builders = builders
        cls.data = data
        cls.dm = data.DataManager(str(ROOT))

    def _load_csv_rows(self, rel_path):
        with (ROOT / "data" / rel_path).open("r", encoding="utf-8") as fh:
            return list(csv.DictReader(fh, delimiter=";"))

    # Зняти @expectedFailure у Хвилі 2 (C1)
    @unittest.expectedFailure
    def test_c1_saddle_support_not_inverted(self):
        rows = self._load_csv_rows("equipment/ost-26-2091-93.csv")
        row = next(r for r in rows if float(r["D_vessel"]) == 1200.0)
        built = self.builders.BUILDER_REGISTRY["saddle_support"](
            self.builders.LocalFrame.world(), row, {"lod": "FEA", "aux_opt1": True}
        )
        saddle = built[0][1]
        self.assertFalse(saddle.has_disjoint_parts(tol_mm=1.0))
        self.assertLessEqual(saddle.bbox_mm[5], float(row["H_center"]) + 1.0)

    # Зняти @expectedFailure у Хвилі 2 (C1)
    @unittest.expectedFailure
    def test_c1_vessel_lug_ribs_above_base(self):
        rows = self._load_csv_rows("equipment/atk-24-200-03-90.csv")
        row = rows[len(rows) // 2]
        built = self.builders.BUILDER_REGISTRY["vessel_lug"](
            self.builders.LocalFrame.world(), row, {"lod": "FEA", "aux_opt1": False}
        )
        lug = built[0][1]
        self.assertGreaterEqual(lug.bbox_mm[2], -1.0)
        self.assertFalse(lug.has_disjoint_parts(tol_mm=1.0))

    # Зняти @expectedFailure у Хвилі 2 (C1)
    @unittest.expectedFailure
    def test_c1_lifting_lug_extrudes_upward(self):
        rows = self._load_csv_rows("equipment/gost-13716-73.csv")
        row = rows[len(rows) // 2]
        built = self.builders.BUILDER_REGISTRY["lifting_lug"](
            self.builders.LocalFrame.world(), row, {"lod": "FEA", "aux_opt1": False}
        )
        ear = built[0][1]
        self.assertGreaterEqual(ear.bbox_mm[2], -1.0)
        self.assertGreaterEqual(ear.bbox_mm[5], float(row["H_center"]))

    # Зняти @expectedFailure у Хвилі 2 (C1)
    @unittest.expectedFailure
    def test_c1_parallel_key_variant_a_positive_z(self):
        rows = self._load_csv_rows("shafts/gost-23360-78.csv")
        row = rows[len(rows) // 2]
        built = self.builders.BUILDER_REGISTRY["parallel_key"](
            self.builders.LocalFrame.world(), row, {"lod": "FEA", "variant": "A", "length": 60.0}
        )
        key = built[0][1]
        self.assertGreaterEqual(key.bbox_mm[2], -0.5)
        self.assertLessEqual(abs(key.bbox_mm[5] - 60.0), 1.0)

    # Зняти @expectedFailure у Хвилі 2 (C2)
    @unittest.expectedFailure
    def test_c2_anchor_bolt_hook_connected(self):
        rows = self._load_csv_rows("bolts/gost-24379-1-t1.csv")
        row = next(r for r in rows if r["bolt_type"] == "hook" and r["size"] == "M30")
        built = self.builders.BUILDER_REGISTRY["anchor_bolt"](
            self.builders.LocalFrame.world(), row, {"lod": "FEA", "length": 600.0, "aux_opt1": False, "aux_opt2": False}
        )
        rod = built[0][1]
        self.assertFalse(rod.has_disjoint_parts(tol_mm=1.0))

    # Зняти @expectedFailure у Хвилі 1 (C4)
    @unittest.expectedFailure
    def test_c4_flange_bolt_smaller_than_hole(self):
        flange_stds = self.dm.get_standards("Фланці")
        for std in flange_stds:
            rows, err = self.dm.load_standard_rows(std)
            self.assertIsNone(err)
            for row in rows:
                bolt_str = row.get("bolt", "").strip()
                d_str = row.get("d", "").strip()
                if bolt_str and d_str:
                    bolt_d = float(bolt_str)
                    d_hole = float(d_str)
                    if bolt_d > 0.0 and d_hole > 0.0:
                        self.assertLess(
                            bolt_d, d_hole,
                            "{0} {1}: bolt={2} >= d={3}".format(std["id"], row["size"], bolt_d, d_hole),
                        )

    # Зняти @expectedFailure у Хвилі 1 (C5)
    @unittest.expectedFailure
    def test_c5_gost_12821_collar_taper(self):
        rows = self._load_csv_rows("flanges/gost-12821-80.csv")
        for row in rows:
            bore = float(row["bore"])
            dn_end = float(row["Dn"])
            dm = float(row["Dm"])
            d1 = float(row["D1"])
            d_hole = float(row["d"])
            self.assertLess(bore, dn_end, row["size"])
            self.assertLessEqual(dn_end, dm, "{0}: Dn={1} > Dm={2}".format(row["size"], dn_end, dm))
            self.assertLess(dm, d1 - d_hole, row["size"])

    # Зняти @expectedFailure у Хвилі 1 (C6)
    @unittest.expectedFailure
    def test_c6_flange_sealing_faces_d3_d5_ge_bore(self):
        for fname in ("flanges/gost-12820-80.csv", "flanges/gost-12821-80.csv"):
            for row in self._load_csv_rows(fname):
                bore = float(row["bore"])
                faces = json.loads(row["faces_json"])
                if "8" in faces and "D3" in faces["8"]:
                    self.assertGreaterEqual(float(faces["8"]["D3"]), bore, "{0} {1} face 8".format(fname, row["size"]))
                if "9" in faces and "D5" in faces["9"]:
                    self.assertGreaterEqual(float(faces["9"]["D5"]), bore, "{0} {1} face 9".format(fname, row["size"]))

    # Зняти @expectedFailure у Хвилі 1 (C7)
    @unittest.expectedFailure
    def test_c7_rtj_and_lens_gaskets_match_gost(self):
        flange_rows = self._load_csv_rows("flanges/gost-12821-80.csv")
        d8_by_dn_pn = {}
        for fr in flange_rows:
            faces = json.loads(fr["faces_json"])
            if "7" in faces and "D8" in faces["7"]:
                key = (float(fr["dn"]), float(fr["pressure"]))
                d8_by_dn_pn[key] = float(faces["7"]["D8"])

        rtj_rows = self._load_csv_rows("gaskets/rtj-gost-12815-7.csv")
        for gr in rtj_rows:
            key = (float(gr["dn"]), float(gr["pressure"]))
            self.assertIn(key, d8_by_dn_pn, "Відсутній фланець ГОСТ 12821 Вик. 7 для {0}".format(key))
            d_pitch = float(gr["d_mid1"])
            self.assertLessEqual(
                abs(d_pitch - d8_by_dn_pn[key]), 0.5,
                "RTJ {0}: d_mid1={1} != D8={2}".format(gr["size"], d_pitch, d8_by_dn_pn[key]),
            )

        lens_rows = self._load_csv_rows("gaskets/lens-gost-10493.csv")
        for lr in lens_rows:
            self.assertGreaterEqual(float(lr["pressure"]), 20.0, lr["size"])

    # Зняти @expectedFailure у Хвилі 1 (C8)
    @unittest.expectedFailure
    def test_c8_saddle_base_wider_than_chord(self):
        rows = self._load_csv_rows("equipment/ost-26-2091-93.csv")
        for row in rows:
            d_ves = float(row["D_vessel"])
            s_pad = float(row["s_pad"])
            b_w = float(row["B_width"])
            chord = 2.0 * (0.5 * d_ves + s_pad) * math.sin(math.radians(60.0))
            self.assertGreaterEqual(b_w, chord, "{0}: B_width={1} < chord={2:.2f}".format(row["size"], b_w, chord))


if __name__ == "__main__":
    unittest.main()
