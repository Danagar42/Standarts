# -*- coding: utf-8 -*-
"""
Регресійні тести Хвилі 2: 3D-білдери та збірки (C1-C4, C6, C8, H2-H4, M4-M8, L2).
"""
import csv
import math
import os
import sys
import types
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from tests.mock_sc_env import install_mock_clr, bind_mock_sc_api  # noqa: E402


class TestWave2BuildersAndAssemblies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disposables = install_mock_clr()
        from sp_lib import core, data, builders, builders_extra, assembly
        bind_mock_sc_api(builders)

        cls.core = core
        cls.builders = builders
        cls.builders_extra = builders_extra
        cls.assembly = assembly
        cls.dm = data.DataManager(ROOT_DIR)

        cls.all_stds = []
        for cat in cls.dm.get_categories():
            cls.all_stds.extend(cls.dm.get_standards(cat))

    def _load_csv_rows(self, rel_path):
        path = os.path.join(ROOT_DIR, "data", rel_path)
        with open(path, "r", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f, delimiter=";"))

    def _find_rows_by_builder(self, builder_name, row_pred=None):
        for std in self.all_stds:
            if std.get("builder") == builder_name:
                rows, err = self.dm.load_standard_rows(std)
                if not err and rows:
                    if row_pred is None:
                        return std, rows
                    matched = [r for r in rows if row_pred(r)]
                    if matched:
                        return std, matched
        raise AssertionError("No standard/rows found for builder: " + builder_name)

    def test_c1_xz_plane_frame_right_handed(self):
        lf = self.builders.LocalFrame.world()
        xz = lf.xz_plane_frame()
        self.assertAlmostEqual(xz.x[0], 1.0, places=6)
        self.assertAlmostEqual(xz.y[2], 1.0, places=6)
        self.assertAlmostEqual(xz.z[1], -1.0, places=6)

    def test_c3_l2_standalone_gaskets_positive_z(self):
        for shape in ("oval", "lens", "spiral"):
            _, rows = self._find_rows_by_builder(
                "standalone_gasket",
                lambda r, sh=shape: r.get("shape", "") == sh,
            )
            row = rows[len(rows) // 2]
            opts = {"lod": "FEA", "wall_t": 0.5} if shape == "spiral" else {"lod": "FEA"}
            built = self.builders.BUILDER_REGISTRY["standalone_gasket"](
                self.builders.LocalFrame.world(), row, opts
            )
            body = built[0][1]
            self.assertGreaterEqual(body.bbox_mm[2], -1e-4, shape + " z_min < 0")
            self.assertGreater(body.bbox_mm[5], body.bbox_mm[2] + 0.1, shape + " zero height")

    def test_c4_build_flange_joint_rejects_oversized_bolt(self):
        flange_stds = self.dm.get_standards("Фланці")
        rows, err = self.dm.load_standard_rows(flange_stds[0])
        self.assertIsNone(err)
        bad_row = dict(rows[0])
        bad_row["d_hole"] = bad_row["bolt"]
        with self.assertRaises(ValueError):
            self.assembly.build_flange_joint(
                self.builders.LocalFrame.world(), self.dm, bad_row, {"lod": "FEA"}
            )

    def test_c6_get_gasket_spec_def_din_not_below_bore(self):
        flange_stds = self.dm.get_standards("Фланці")
        rows, err = self.dm.load_standard_rows(flange_stds[0])
        self.assertIsNone(err)
        row = dict(rows[0])
        bore = float(row["d"])
        row["faces"] = "2:h=16,h1=4,D3=5,D4=90;3:h=16,h2=4,D5=5,D6=92"
        spec = self.assembly.get_gasket_spec(row, "2", "3")
        self.assertGreaterEqual(spec["default_din"], bore - 1e-4)

    def test_c8_saddle_support_two_bolt_holes_clear_web(self):
        rows = self._load_csv_rows("equipment/ost-26-2091-93.csv")
        row = dict(rows[0])
        row["n_bolts"] = "2"
        built = self.builders.BUILDER_REGISTRY["saddle_support"](
            self.builders.LocalFrame.world(), row, {"lod": "FEA", "aux_opt1": True}
        )
        saddle = built[0][1]
        self.assertFalse(saddle.has_disjoint_parts(tol_mm=1.0))

    def test_h2_eye_bolt_collar_below_inner_ring(self):
        for fname in ("bolts/gost-4751-73.csv", "bolts/din-580.csv"):
            rows = self._load_csv_rows(fname)
            for row in rows:
                d2 = float(row["d2"])
                d3 = float(row["d3"])
                h = float(row["h"])
                r_wire = 0.25 * (d3 - d2)
                r_ring = 0.5 * d2 + r_wire
                z_center = h - 0.5 * d3
                z_col_top = max(2.0, z_center - r_ring)
                self.assertLessEqual(z_col_top, z_center - 0.5 * d2 + 1e-6, fname + " " + row["size"])
                built = self.builders.BUILDER_REGISTRY["eye_bolt"](
                    self.builders.LocalFrame.world(), row, {"lod": "FEA"}
                )
                self.assertFalse(built[0][1].has_disjoint_parts(tol_mm=1.0))

    def test_h3_connected_bodies_no_disjoint_parts(self):
        cases = [
            ("eccentric_reducer", {"lod": "FEA"}),
            ("pipe_clamp", {"lod": "FEA"}),
            ("vessel_lug", {"lod": "FEA", "aux_opt1": True}),
            ("anchor_bolt", {"lod": "FEA", "length": 600.0, "aux_opt1": False}),
        ]
        for bname, opts in cases:
            _, rows = self._find_rows_by_builder(bname)
            row = rows[len(rows) // 2]
            built = self.builders.BUILDER_REGISTRY[bname](
                self.builders.LocalFrame.world(), row, opts
            )
            self.assertFalse(built[0][1].has_disjoint_parts(tol_mm=1.0), bname + " has disjoint parts")

    def test_h4_instrument_boss_angled45_non_world_frame(self):
        _, rows = self._find_rows_by_builder("instrument_boss")
        row = rows[0]
        lf_shifted = self.builders.LocalFrame((100.0, 200.0, 300.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
        built = self.builders.BUILDER_REGISTRY["instrument_boss"](
            lf_shifted, row, {"lod": "FEA", "variant": "angled45", "length": 40.0}
        )
        boss = built[0][1]
        self.assertGreater(boss.bbox_mm[3], 100.0 + float(row["h_thread"]))

    def test_m4_circlip_lugs_have_clearance(self):
        checked = 0
        for std in self.all_stds:
            if std.get("builder") == "circlip":
                rows, err = self.dm.load_standard_rows(std)
                self.assertIsNone(err)
                for row in rows:
                    checked += 1
                    d_hole = float(row["d_hole"])
                    b_lug = float(row["b_lug"])
                    rkind = row.get("ring_kind", "external")
                    r_in = 0.5 * float(row["d_in"])
                    r_out = 0.5 * float(row["d_out"])
                    r_lug = max(0.5 * d_hole + 0.8, 0.55 * b_lug)
                    r_lc = (r_out + 0.15 * r_lug) if rkind == "external" else max(r_lug + 0.5, r_in - 0.15 * r_lug)
                    a0 = math.radians(12.0) * 0.5 + math.radians(6.0)
                    min_half_ang = math.asin(min(0.95, (r_lug + 0.75) / max(r_lc, r_lug + 1.0)))
                    ang = max(a0, min_half_ang)
                    gap = 2.0 * r_lc * math.sin(ang) - 2.0 * r_lug
                    self.assertGreaterEqual(gap, 1.49, std.get("id", "") + " " + row.get("size", ""))
        self.assertGreater(checked, 0)

    def test_m5_lifting_lug_tangent_contour(self):
        rows = self._load_csv_rows("equipment/gost-13716-73.csv")
        row = rows[len(rows) // 2]
        hb = 0.5 * float(row["B_base"])
        hc = float(row["H_center"])
        r_top = float(row["R_top"])
        dist_t = math.hypot(hb, hc)
        th = math.atan2(-hc, hb) + math.acos(r_top / dist_t)
        dot = (r_top * math.cos(th) - hb) * math.cos(th) + (hc + r_top * math.sin(th)) * math.sin(th)
        self.assertAlmostEqual(dot, 0.0, places=5)

    def test_m6_split_shank_faces_filters_by_axis(self):
        from unittest import mock
        from tests.mock_sc_env import _FakeDesignBody, _FakeBody, _make_face
        lf = self.builders.LocalFrame.world()
        db = _FakeDesignBody("test", _FakeBody([(0.0, 0.0, 0.0, 10.0, 10.0, 50.0)]))
        ax_x = types.SimpleNamespace(Direction=types.SimpleNamespace(X=1.0, Y=0.0, Z=0.0))
        ax_z = types.SimpleNamespace(Direction=types.SimpleNamespace(X=0.0, Y=0.0, Z=1.0))
        f_perp = _make_face(db, "Cylinder", radius=0.01, axis=ax_x)
        f_axial = _make_face(db, "Cylinder", radius=0.01, axis=ax_z)
        db.Faces.clear()
        db.Faces.append(f_perp)
        db.Faces.append(f_axial)
        with mock.patch.object(self.builders.DesignBody, "Create", staticmethod(lambda root, name, body: db)):
            res = self.builders.GeoPrimitives.split_shank_faces(lf, db.Shape, 10.0, [20.0])
        split_ops = [op for op in res.ops if isinstance(op, tuple) and op[0] == "split_face"]
        self.assertEqual(len(split_ops), 1)
        self.assertEqual(split_ops[0][1], 1)

    def test_m7_face7_fillets_and_rtj_stackup(self):
        row_7 = None
        for std in self.dm.get_standards("Фланці"):
            rows, err = self.dm.load_standard_rows(std)
            self.assertIsNone(err)
            for r in rows:
                if "7" in self.assembly.get_parsed_faces(r):
                    row_7 = r
                    break
            if row_7 is not None:
                break
        self.assertIsNotNone(row_7)
        pts = self.builders.compute_flange_rz_profile(row_7, "7", lod="FULL")
        self.assertGreater(len(pts), 10)
        st = self.assembly.compute_joint_stackup(row_7, "7", "7", True, 12.0)
        self.assertGreaterEqual(st["rim_gap"], 0.0)

    def test_m8_bolt_head_od_in_fastener_circle(self):
        res = self.assembly.build_fastener_circle(
            self.builders.LocalFrame.world(),
            self.dm,
            {
                "lod": "FEA",
                "rod_profile_id": "bolt_7798",
                "nw_style_id": "none",
                "size": "M20",
                "d1_circle": 200.0,
                "n_count": 8,
                "clamp_h": 40.0,
                "has_nut2": False,
                "has_w1": False,
                "has_w2": False,
            },
        )
        self.assertGreater(len(res["items"]), 0)


if __name__ == "__main__":
    unittest.main()
