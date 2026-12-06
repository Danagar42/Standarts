# -*- coding: utf-8 -*-
"""
Тести релізу v0.18.0 (пакет обладнання українських АЕС):
1. Наявність і валідність усіх 27 нових стандартів (усього 131 стандарт).
2. Фланці високого тиску ГОСТ 9399-81 та ГОСТ 22790-89 + збірка з лінзовою прокладкою (face="6").
3. Усі 9 нових 3D-будівельників (FEA/FULL, варіанти, aux_opt1/2, валідні 3D bbox_mm) та 2D-прев'ю без витоків GDI+.
4. Локалізоване форматування параметрів без сирих англійських колонок CSV.
5. Глобальний пошук за запитами інженерів АЕС.
"""

import json
import os
import sys
import unittest
from unittest import mock

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from tests.mock_sc_env import install_mock_clr, bind_mock_sc_api, _FakeGraphics  # noqa: E402
from tests.test_wave5_launcher_and_resources import _make_wave5_winforms_mocks, _pop_ui_modules  # noqa: E402

NEW_NPP_STANDARD_IDS = (
    "gost-19425-74",
    "gost-9941-81",
    "gost-9940-81",
    "ost-24-125-16",
    "ost-34-10-762",
    "ost-24-125-11",
    "ost-34-10-761",
    "ost-34-10-758",
    "ost-34-10-759",
    "gost-9399-81",
    "gost-22790-89",
    "gost-9066-75-b",
    "gost-9066-75-v",
    "gost-9066-75-gd",
    "gost-20700-75",
    "ost-26-2040-96",
    "ost-26-2041-96-t1",
    "ost-26-2041-96-t2",
    "hilti-hst3",
    "hilti-hda",
    "hilti-hit-re500",
    "npp-anchor-plates",
    "ost-26-2092-93",
    "ost-26-291-94",
    "ost-26-2001-nozzles",
    "ost-26-2003-83",
)


class TestV018NPPExpansion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disposables = install_mock_clr()
        from sp_lib import builders, data, assembly, search, preview
        bind_mock_sc_api(builders)
        cls.builders = builders
        cls.data = data
        cls.assembly = assembly
        cls.search = search
        cls.preview = preview
        cls.dm = data.DataManager(ROOT_DIR)

    def _find_std(self, std_id):
        for cat in self.dm.catalog["categories"]:
            for std in cat["standards"]:
                if std["id"] == std_id:
                    rows, err = self.dm.load_standard_rows(std)
                    self.assertIsNone(err, std_id)
                    return std, rows
        raise AssertionError("Standard not found: " + std_id)

    def test_01_all_27_npp_standards_loaded(self):
        self.assertTrue(self.dm.is_loaded)
        all_stds = [s for c in self.dm.catalog["categories"] for s in c["standards"]]
        self.assertEqual(len(all_stds), 131)

        # gost-20700-75 exists in both studs and nuts (2 standards), total +27
        ids = {s["id"] for s in all_stds}
        for sid in NEW_NPP_STANDARD_IDS:
            self.assertIn(sid, ids, "Missing NPP standard: " + sid)

        nut_20700 = [s for s in self.dm.get_standards(u"Гайки") if s["id"] == "gost-20700-75"]
        stud_20700 = [s for s in self.dm.get_standards(u"Шпильки") if s["id"] == "gost-20700-75"]
        self.assertEqual(len(nut_20700), 1)
        self.assertEqual(len(stud_20700), 1)

    def test_02_hp_flanges_and_lens_joints(self):
        lf = self.builders.LocalFrame.world()
        for sid in ("gost-9399-81", "gost-22790-89"):
            std, rows = self._find_std(sid)
            for row in rows:
                faces = json.loads(row["faces_json"])
                self.assertIn("6", faces)
                pts6 = self.builders.compute_flange_rz_profile(row, "6", "FULL")
                self.assertGreaterEqual(len(pts6), 5)

            mid = rows[len(rows) // 2]
            joint = self.assembly.build_flange_joint(
                lf, self.dm, mid,
                {"lod": "FEA", "flange_type": "weld_neck", "face": "6", "has_gasket": True, "fastener_type": "stud"}
            )
            self.assertGreaterEqual(len(joint["main_items"]), 3)
            self.assertGreater(len(joint["fastener_items"]), 0)

    def test_03_all_9_npp_builders_3d_and_2d_preview(self):
        lf = self.builders.LocalFrame.world()
        cases = [
            ("power_stud", "gost-9066-75-gd", ["default", "hollow", "solid"]),
            ("seismic_anchor", "hilti-hit-re500", [""]),
            ("seismic_anchor", "hilti-hst3", [""]),
            ("branch_nozzle", "ost-24-125-11", [""]),
            ("ribbed_flat_cap", "ost-34-10-759", ["cross", "radial4"]),
            ("anchor_plate", "npp-anchor-plates", ["4", "6", "8"]),
            ("tubular_leg_support", "ost-26-2092-93", [""]),
            ("skirt_support", "ost-26-291-94", [""]),
            ("vessel_nozzle_assembly", "ost-26-2001-nozzles", [""]),
            ("vessel_manway", "ost-26-2003-83", ["elliptical", "flat"]),
        ]
        for bkey, sid, variants in cases:
            std, rows = self._find_std(sid)
            row = rows[len(rows) // 2]
            for lod in ("FEA", "FULL"):
                for var in variants:
                    opts = {
                        "lod": lod,
                        "length": float(std.get("default_length", 180.0)),
                        "variant": var,
                        "aux_opt1": True,
                        "aux_opt2": True,
                    }
                    built = self.builders.BUILDER_REGISTRY[bkey](lf, row, opts)
                    self.assertGreater(len(built), 0, bkey)
                    for b_name, body in built:
                        xmin, ymin, zmin, xmax, ymax, zmax = body.bbox_mm
                        self.assertGreater(xmax - xmin, 0.5, b_name)
                        self.assertGreater(ymax - ymin, 0.5, b_name)
                        self.assertGreater(zmax - zmin, 0.5, b_name)

                    if bkey in ("anchor_plate", "tubular_leg_support", "skirt_support", "vessel_nozzle_assembly", "vessel_manway"):
                        self.assertGreater(built[0][1].bbox_mm[5], 1.0, bkey)

                    g = _FakeGraphics()
                    before = len(self.disposables)
                    self.preview.PartPreviewRenderer.render(g, 284, 192, bkey, row, lod, opts["length"], extra=opts)
                    self.assertNotIn(u"Помилка відображення ескізу", g.drawn_strings, bkey)
                    self.assertNotIn(u"Ескіз для цього типу відсутній", g.drawn_strings, bkey)
                    for d_obj in self.disposables[before:]:
                        self.assertTrue(d_obj.disposed, "Undisposed GDI+ object in " + bkey)

    def test_04_ukrainian_formatting_and_npp_search(self):
        tracker = {"forms": [], "tooltips": [], "timers": [], "fonts": [], "dialogs": [], "messages": []}
        orig_font = sys.modules["System.Drawing"].Font
        try:
            wf_mocks = _make_wave5_winforms_mocks(tracker)
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks):
                from sp_lib import ui as sp_ui
                raw_leaks = (
                    "d_waist", "d_hole", "d_drill", "t_fix", "dn_branch", "dn_run",
                    "D_branch", "D_base", "n_ribs", "h_rib", "s_rib", "load_kn",
                    "D_pipe", "B_base", "D_vessel", "D_ring_out", "D_neck",
                )
                for sid in (
                    "gost-9066-75-gd", "hilti-hst3", "ost-24-125-11", "ost-34-10-759",
                    "npp-anchor-plates", "ost-26-2092-93", "ost-26-291-94",
                    "ost-26-2001-nozzles", "ost-26-2003-83",
                ):
                    std, rows = self._find_std(sid)
                    txt = sp_ui.format_standard_part_params(
                        std["builder"], std, rows[0],
                        {"length": float(std.get("default_length", 180.0)), "variant": "4", "aux_opt1": True, "aux_opt2": True},
                        lambda toks: u" • ".join(toks),
                    )
                    for leak in raw_leaks:
                        self.assertNotIn(leak, txt, "Leak '{0}' in {1}: {2}".format(leak, sid, txt))
                _pop_ui_modules()
        finally:
            sys.modules["System.Drawing"].Font = orig_font

        idx = self.search.CatalogSearchIndex(self.dm)
        queries = [
            (u"монорельс 30м", "steel_ibeam"),
            (u"9941 108", "round_pipe"),
            (u"9399 dn100", "flange"),
            (u"20700 m36", "power_stud"),
            (u"hilti hst3", "seismic_anchor"),
            (u"hda m16", "seismic_anchor"),
            (u"закладна плита", "anchor_plate"),
            (u"спідниця 1600", "skirt_support"),
            (u"люк 500", "vessel_manway"),
            (u"34-10-759", "ribbed_flat_cap"),
            (u"24.125.11", "branch_nozzle"),
        ]
        for q, expected_bkey in queries:
            res = idx.search(q, limit=10)
            self.assertGreater(len(res), 0, "Empty search for: " + q)
            self.assertIn(expected_bkey, [r["builder"] for r in res], q)


if __name__ == "__main__":
    unittest.main()
