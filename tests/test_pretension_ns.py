# -*- coding: utf-8 -*-
"""
Тести автоматичного створення Named Selections під Bolt Pretension:
1. CAEHelper.find_pretension_face: точний вибір середньої циліндричної секції між розрізами.
2. CAEHelper.create_pretension_ns: створення групи "Bolt Pretension ..." лише для стержнів.
3. build_flange_joint і build_fastener_circle: коректний pretension_spec.
4. build_standalone_pretension_spec: підтримка болтів/гвинтів/шпильок/анкерів і ігнорування не-кріплення.
"""

import os
import sys
import types
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from tests.mock_sc_env import install_mock_clr, bind_mock_sc_api, _make_face  # noqa: E402


def _axis_z():
    return types.SimpleNamespace(Direction=types.SimpleNamespace(X=0.0, Y=0.0, Z=1.0))


def _axis_x():
    return types.SimpleNamespace(Direction=types.SimpleNamespace(X=1.0, Y=0.0, Z=0.0))


def _rows_by_id(dm, std_id):
    for cat in dm.get_categories():
        for std in dm.get_standards(cat):
            if std.get("id") == std_id:
                rows, err = dm.load_standard_rows(std)
                if err:
                    raise RuntimeError(err)
                return rows
    raise KeyError(std_id)


class TestPretensionNamedSelections(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disposables = install_mock_clr()
        from sp_lib import builders, builders_npp, assembly, data
        cls.builders = builders
        cls.builders_npp = builders_npp
        cls.assembly = assembly
        cls.dm = data.DataManager(ROOT_DIR)
        cls.root = bind_mock_sc_api(builders)

    def setUp(self):
        self.root.Bodies.clear()
        self.root.Groups.clear()

    def test_find_pretension_face_picks_middle_split_zone(self):
        lf = self.builders.LocalFrame.world()
        db = types.SimpleNamespace(Name=u"Шпилька_M24x160_1", Faces=[])
        # Неправильний радіус і перпендикулярна вісь — мають ігноруватись
        f_wrong_r = _make_face(db, "Cylinder", radius=0.020, axis=_axis_z(), z_bounds_m=(0.01, 0.09))
        f_wrong_ax = _make_face(db, "Cylinder", radius=0.012, axis=_axis_x(), z_bounds_m=(0.01, 0.09))
        # Три розрізані ділянки стержня M24 (r = 12 мм)
        f_tail_1 = _make_face(db, "Cylinder", radius=0.012, axis=_axis_z(), z_bounds_m=(-0.03, 0.00))
        f_mid = _make_face(db, "Cylinder", radius=0.012, axis=_axis_z(), z_bounds_m=(0.00, 0.10))
        f_tail_2 = _make_face(db, "Cylinder", radius=0.012, axis=_axis_z(), z_bounds_m=(0.10, 0.13))
        db.Faces = [f_wrong_r, f_wrong_ax, f_tail_1, f_mid, f_tail_2]

        picked = self.builders.CAEHelper.find_pretension_face(db, lf, 12.0, z_range_mm=(0.0, 100.0))
        self.assertIs(picked, f_mid)

    def test_create_pretension_ns_filters_rod_bodies_only(self):
        lf = self.builders.LocalFrame.world()
        bolt_1 = types.SimpleNamespace(Name=u"Болт_M24x110_1", Faces=[])
        bolt_1.Faces = [
            _make_face(bolt_1, "Cylinder", radius=0.012, axis=_axis_z(), z_bounds_m=(0.0, 0.07)),
            _make_face(bolt_1, "Cylinder", radius=0.012, axis=_axis_z(), z_bounds_m=(0.07, 0.11)),
        ]
        bolt_2 = types.SimpleNamespace(Name=u"Болт_M24x110_2", Faces=[])
        bolt_2.Faces = [
            _make_face(bolt_2, "Cylinder", radius=0.012, axis=_axis_z(), z_bounds_m=(0.0, 0.07)),
            _make_face(bolt_2, "Cylinder", radius=0.012, axis=_axis_z(), z_bounds_m=(0.07, 0.11)),
        ]
        nut = types.SimpleNamespace(Name=u"Гайка_R_M24_1", Faces=[])
        nut.Faces = [_make_face(nut, "Cylinder", radius=0.012, axis=_axis_z(), z_bounds_m=(0.07, 0.09))]

        spec = {
            "ns_name": u"Bolt Pretension Болт_M24x110",
            "body_names": [u"Болт_M24x110_1", u"Болт_M24x110_2"],
            "lf": lf,
            "shank_radius_mm": 12.0,
            "z_range_mm": (0.0, 70.0),
        }
        cnt = self.builders.CAEHelper.create_pretension_ns([bolt_1, bolt_2, nut], spec)
        self.assertEqual(cnt, 2)
        self.assertEqual(len(self.root.Groups), 1)
        grp_name, grp_faces = self.root.Groups[0]
        self.assertEqual(grp_name, u"Bolt Pretension Болт_M24x110")
        self.assertEqual(len(grp_faces), 2)
        self.assertIs(grp_faces[0], bolt_1.Faces[0])
        self.assertIs(grp_faces[1], bolt_2.Faces[0])

    def test_assembly_pretension_spec_for_flange_joint_and_fastener_circle(self):
        lf = self.builders.LocalFrame.world()
        flange_rows = _rows_by_id(self.dm, "gost-12820-80")
        row = next(r for r in flange_rows if "100" in str(r.get("size", "")))
        res_fj = self.assembly.build_flange_joint(lf, self.dm, row, {
            "lod": "FEA",
            "fastener_type": u"stud",
            "fastener_len_auto": True,
        })
        pt = res_fj.get("pretension_spec")
        self.assertIsNotNone(pt)
        self.assertTrue(pt["ns_name"].startswith(u"Bolt Pretension Шпилька_"))
        self.assertEqual(len(pt["body_names"]), int(row["n"]))
        self.assertGreater(pt["shank_radius_mm"], 0.0)
        self.assertLess(pt["z_range_mm"][0], pt["z_range_mm"][1])

        res_fc = self.assembly.build_fastener_circle(lf, self.dm, {
            "lod": "FEA",
            "rod_profile_id": "bolt_7798",
            "nw_style_id": "gost",
            "size": "M24",
            "d1_circle": 180.0,
            "n_count": 6,
            "clamp_h": 40.0,
            "len_auto": True,
        })
        pt_fc = res_fc.get("pretension_spec")
        self.assertIsNotNone(pt_fc)
        self.assertTrue(pt_fc["ns_name"].startswith(u"Bolt Pretension Болт_M24x"))
        self.assertEqual(len(pt_fc["body_names"]), 6)
        self.assertAlmostEqual(pt_fc["shank_radius_mm"], 12.0, places=3)

    def test_standalone_pretension_spec_variants(self):
        lf = self.builders.LocalFrame.world()
        bolt_row = next(r for r in _rows_by_id(self.dm, "gost-7798-70") if r.get("size") == "M24")
        spec_bolt = self.builders.build_standalone_pretension_spec(
            "hex_bolt", lf, bolt_row, {"lod": "FEA", "length": 80.0}, [(u"Bolt_M24x80", object())]
        )
        self.assertEqual(spec_bolt["ns_name"], u"Bolt Pretension Bolt_M24x80")
        self.assertAlmostEqual(spec_bolt["shank_radius_mm"], 12.0, places=3)

        pstud_row = _rows_by_id(self.dm, "gost-9066-75")[0]
        spec_pstud = self.builders.build_standalone_pretension_spec(
            "power_stud", lf, pstud_row, {"lod": "FEA", "length": 160.0}, [(u"Шпилька_енерг_M24x160", object())]
        )
        self.assertIsNotNone(spec_pstud)
        self.assertTrue(spec_pstud["ns_name"].startswith(u"Bolt Pretension Шпилька_енерг_"))

        anchor_row = _rows_by_id(self.dm, "gost-24379-1-t5")[0]
        spec_anc = self.builders.build_standalone_pretension_spec(
            "anchor_bolt", lf, anchor_row, {"lod": "FEA"}, [(u"Анкер_M24x600", object())]
        )
        self.assertIsNotNone(spec_anc)
        self.assertEqual(spec_anc["ns_name"], u"Bolt Pretension Анкер_M24x600")

        seismic_row = _rows_by_id(self.dm, "hilti-hst3")[0]
        spec_seis = self.builders.build_standalone_pretension_spec(
            "seismic_anchor", lf, seismic_row, {"lod": "FEA"}, [(u"Анкер_HST3_M12x115", object())]
        )
        self.assertIsNotNone(spec_seis)
        self.assertEqual(spec_seis["ns_name"], u"Bolt Pretension Анкер_HST3_M12x115")

        nut_row = _rows_by_id(self.dm, "gost-5915-70")[0]
        self.assertIsNone(self.builders.build_standalone_pretension_spec(
            "hex_nut", lf, nut_row, {"lod": "FEA"}, [(u"Nut_M24", object())]
        ))
        pipe_row = _rows_by_id(self.dm, "gost-8732-78")[0]
        self.assertIsNone(self.builders.build_standalone_pretension_spec(
            "round_pipe", lf, pipe_row, {"lod": "FEA"}, [(u"Pipe_108", object())]
        ))


if __name__ == "__main__":
    unittest.main()
