# -*- coding: utf-8 -*-
"""
Тести Хвилі 1: єдине джерело правди (H6) та інваріанти всіх виправлених стандартів
(C4, C5, C6, C7, C8, H4(std), H5, H7, H8, M1, M2, M3, L3).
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

DATA = ROOT / "data"
BUILDERS_DIR = ROOT / "data_builders"


def _load_csv(rel_path):
    with (DATA / rel_path).open("r", encoding="utf-8") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


class TestWave1DataInvariants(unittest.TestCase):
    def test_h6_single_source_of_truth_no_python_table_writes(self):
        for py_file in sorted(BUILDERS_DIR.glob("*.py")):
            if py_file.name == "__init__.py":
                continue
            txt = py_file.read_text(encoding="utf-8")
            self.assertNotIn("EXTRA_EYE_BOLT_DATA", txt, py_file.name)
            self.assertNotIn("EXTRA_ANGLE_DATA", txt, py_file.name)
            self.assertNotIn("SUPPLEMENT_NUT_SIZES", txt, py_file.name)
            self.assertNotIn("if not os.path.isfile(src_path):\n            items", txt, py_file.name)

        self.assertEqual(len(_load_csv("rolled/gost-8509-93.csv")), 62)
        self.assertEqual(len(_load_csv("rolled/gost-8240-97-p.csv")), 18)
        self.assertEqual(len(_load_csv("rolled/gost-26020-83-b.csv")), 25)
        self.assertEqual(len(_load_csv("fittings/gost-17375-2001-2.csv")), 21)

    def test_c7_gasket_split_and_flange_fit(self):
        self.assertFalse((DATA / "gaskets/gost-15180-86-bg.csv").exists())
        self.assertTrue((DATA / "gaskets/gost-15180-86-b.csv").is_file())
        self.assertTrue((DATA / "gaskets/gost-15180-86-v.csv").is_file())

        flanges = {}
        for row in _load_csv("flanges/gost-12821-80.csv"):
            key = (int(row["dn"]), float(row["pressure"]))
            if key not in flanges:
                flanges[key] = (float(row["bore"]), json.loads(row["faces_json"]))

        for row in _load_csv("gaskets/gost-15180-86-b.csv"):
            bore, faces = flanges[(int(row["dn"]), float(row["pressure"]))]
            d_in, d_out = float(row["d_in"]), float(row["d_out"])
            self.assertGreater(d_in, bore, row["size"])
            self.assertLessEqual(d_out, float(faces["2"]["D4"]), row["size"])
            self.assertLess(d_out, float(faces["3"]["D6"]), row["size"])

        for row in _load_csv("gaskets/gost-15180-86-v.csv"):
            _, faces = flanges[(int(row["dn"]), float(row["pressure"]))]
            d_in, d_out = float(row["d_in"]), float(row["d_out"])
            self.assertGreater(d_in, float(faces["5"]["D5"]), row["size"])
            self.assertEqual(d_in, float(faces["4"]["D3"]), row["size"])
            self.assertEqual(d_out, float(faces["4"]["D4"]), row["size"])
            self.assertLess(d_out, float(faces["5"]["D6"]), row["size"])

    def test_h4_boss_standard_renamed_and_clean(self):
        self.assertFalse((DATA / "equipment/atk-26-18-5-93.csv").exists())
        rows = _load_csv("equipment/ost-26-260-460-99.csv")
        self.assertGreaterEqual(len(rows), 8)
        for row in rows:
            self.assertGreater(float(row["def_len"]), float(row["h_thread"]) + 20.0, row["size"])

    def test_h5_vessel_flanges_pn_washers_and_studs(self):
        studs = {float(r["d"]) for r in _load_csv("studs/gost-9066-75.csv")}
        nuts = {float(r["d"]) for r in _load_csv("nuts/gost-9064-75-type-a.csv")}
        washers = {float(r["size"].lstrip("M")): float(r["d_out"]) for r in _load_csv("washers/gost-9065-75.csv")}
        for m in (33.0, 39.0, 45.0):
            self.assertIn(m, studs)
            self.assertIn(m, nuts)
            self.assertIn(m, washers)

        pns_28759_3 = set()
        for fname in ("flanges/gost-28759-2-90.csv", "flanges/gost-28759-3-90.csv"):
            for row in _load_csv(fname):
                bolt = float(row["bolt"])
                pn = float(row["pressure"])
                if fname.endswith("3-90.csv"):
                    pns_28759_3.add(pn)
                    self.assertGreaterEqual(pn, 1.0, row["size"])
                self.assertIn(bolt, studs, "{0} {1}".format(fname, row["size"]))
                self.assertIn(bolt, nuts, "{0} {1}".format(fname, row["size"]))
                self.assertIn(bolt, washers, "{0} {1}".format(fname, row["size"]))
                self.assertLessEqual(
                    float(row["D1"]) + washers[bolt],
                    float(row["D"]) + 1e-6,
                    "Washer overhang in {0} {1}".format(fname, row["size"]),
                )
        self.assertIn(1.0, pns_28759_3)
        self.assertNotIn(0.6, pns_28759_3)

    def test_h7_iso_10642_m24_90deg_head(self):
        rows = _load_csv("screws/iso-10642.csv")
        m24 = next(r for r in rows if r["size"] == "M24")
        d, dk, k = float(m24["d"]), float(m24["dk"]), float(m24["k"])
        ang = 2.0 * math.degrees(math.atan2(0.5 * (dk - d), k))
        self.assertAlmostEqual(ang, 90.0, delta=1.0)

    def test_h8_atk_24_200_02_matches_gost_12815(self):
        gost = {}
        for fname in ("flanges/gost-12821-80.csv", "flanges/gost-12820-80.csv"):
            for row in _load_csv(fname):
                faces = json.loads(row["faces_json"])
                if "1" not in faces:
                    continue
                key = (int(row["dn"]), float(row["pressure"]))
                if key not in gost:
                    gost[key] = (row, faces["1"])

        for row in _load_csv("fittings/atk-24-200-02-90.csv"):
            key = (int(row["dn"]), float(row["pressure"]))
            self.assertIn(key, gost, row["size"])
            g_row, g_f1 = gost[key]
            for col in ("D", "D1", "n", "d", "bolt"):
                self.assertEqual(float(row[col]), float(g_row[col]), "{0} {1}".format(row["size"], col))
            self.assertEqual(float(row["D2"]), float(g_f1["D2"]), row["size"])
            self.assertEqual(float(row["h"]), float(g_f1["h"]), row["size"])

    def test_m1_gost_8278_mass_formula(self):
        for row in _load_csv("rolled/gost-8278-83.csv"):
            h, b, s, R = float(row["h"]), float(row["b"]), float(row["s"]), float(row["R"])
            L_c = (h - 2.0 * (R + s)) + 2.0 * (b - (R + s)) + math.pi * (R + 0.5 * s)
            expected = round(L_c * s * 0.00785, 2)
            self.assertAlmostEqual(float(row["mass_kg_m"]), expected, delta=0.02, msg=row["size"])

    def test_m2_en_1092_1_dn65_n8_and_distinct_thicknesses(self):
        r01 = {r["size"]: r for r in _load_csv("flanges/en-1092-1-01.csv")}
        r11 = {r["size"]: r for r in _load_csv("flanges/en-1092-1-11.csv")}
        r05 = {(int(r["dn"]), float(r["pressure"])): r for r in _load_csv("fittings/en-1092-1-05.csv")}

        self.assertEqual(int(r01["DN65_PN16"]["n"]), 8)
        self.assertEqual(int(r11["DN65_PN16"]["n"]), 8)
        self.assertEqual(int(r05[(65, 1.6)]["n"]), 8)

        # Separate C1 / C2 / C4 thicknesses verified on DN 400 PN 16 (C1=30, C2=32, C4=36)
        self.assertLess(float(r01["DN400_PN16"]["b"]), float(r11["DN400_PN16"]["b"]))
        self.assertLess(float(r11["DN400_PN16"]["b"]), float(r05[(400, 1.6)]["b"]))

    def test_m3_gost_24137_13716_24379(self):
        clamps = {int(r["dn"]): float(r["D_pipe"]) for r in _load_csv("equipment/gost-24137-80.csv")}
        for dn, expected_d in ((50, 57.0), (65, 76.0), (80, 89.0), (100, 108.0), (125, 133.0), (150, 159.0), (200, 219.0)):
            self.assertEqual(clamps[dn], expected_d)

        cat = json.loads((DATA / "catalog.json").read_text(encoding="utf-8"))
        all_stds = {s["id"]: s for c in cat["categories"] for s in c["standards"]}
        self.assertNotIn("24.200.01", all_stds["gost-13716-73"]["name"])

        for row in _load_csv("bolts/gost-24379-1-t1.csv"):
            d = float(row["d"])
            self.assertGreaterEqual(float(row["hook_r"]), 2.5 * d, row["size"])

    def test_l3_classic_gost_vs_iso_wrench_sizes(self):
        classic_expected = {"M10": 17.0, "M12": 19.0, "M14": 22.0, "M22": 32.0}
        iso_expected = {"M10": 16.0, "M12": 18.0, "M14": 21.0, "M22": 34.0}

        for rel in (
            "bolts/gost-7798-70.csv", "bolts/gost-7805-70.csv",
            "nuts/gost-5915-70.csv", "nuts/gost-5927-70.csv",
            "nuts/gost-5916-70.csv", "nuts/gost-15523-70.csv",
        ):
            by_sz = {r["size"]: float(r["s"]) for r in _load_csv(rel)}
            for sz, exp_s in classic_expected.items():
                if sz in by_sz:
                    self.assertEqual(by_sz[sz], exp_s, "{0} {1}".format(rel, sz))

        for rel in (
            "bolts/gost-iso-4014-2013.csv", "bolts/gost-iso-4017-2013.csv",
            "nuts/gost-iso-4032-2014.csv", "nuts/iso-4035.csv",
        ):
            by_sz = {r["size"]: float(r["s"]) for r in _load_csv(rel)}
            for sz, exp_s in iso_expected.items():
                if sz in by_sz:
                    self.assertEqual(by_sz[sz], exp_s, "{0} {1}".format(rel, sz))


if __name__ == "__main__":
    unittest.main()
