# -*- coding: utf-8 -*-
"""
Тести Хвилі 0 (інфраструктурні запобіжники):
1. Перевірка write_csv на блокування `;`, `\r`, `\n` у заголовках та комірках.
2. Перевірка декодування кириличних байтових шляхів (cp1251 та utf-8) без `\ufffd`.
3. Перевірка 3D bounding box та виявлення роз'єднаних тіл (has_disjoint_parts) у mock_sc_env.
4. Перевірка 2D-прев'ю з HatchStyle.ForwardDiagonal (фланець з патрубком і фланцеве з'єднання).
"""

import csv
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import build_data
import data_builders
from tests.mock_sc_env import install_mock_clr, bind_mock_sc_api, _FakeGraphics


class TestWave0Guardrails(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disposables = install_mock_clr()
        from sp_lib import builders, data, preview
        cls.root_part = bind_mock_sc_api(builders)
        cls.builders = builders
        cls.data = data
        cls.preview = preview
        cls.dm = data.DataManager(str(ROOT))

    def test_write_csv_rejects_semicolon_and_newlines(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch("data_builders.OUT", tmpdir):
                for bad_val in ("10;20", "10\n20", "10\r20"):
                    with self.assertRaises(ValueError):
                        data_builders.write_csv("bad.csv", ["size", "val"], [{"size": "M10", "val": bad_val}])

                with self.assertRaises(ValueError):
                    data_builders.write_csv("bad_hdr.csv", ["size", "v;al"], [{"size": "M10", "v;al": "1"}])

                data_builders.write_csv("good.csv", ["size", "val"], [{"size": "M10", "val": "12.5"}])
                out_path = Path(tmpdir) / "good.csv"
                self.assertTrue(out_path.is_file())
                txt = out_path.read_text(encoding="utf-8")
                self.assertEqual(txt, "size;val\nM10;12.5\n")

    def test_cyrillic_bytes_decoding_cp1251_and_utf8(self):
        sample = u"Д:\\Розробка\\Стандартні вироби"
        for enc in ("cp1251", "utf-8"):
            raw_bytes = sample.encode(enc)
            res_db = data_builders.to_unicode(raw_bytes)
            res_bd = build_data._to_u_path(raw_bytes)
            self.assertEqual(res_db, sample)
            self.assertEqual(res_bd, sample)
            self.assertNotIn(u"\ufffd", res_db)
            self.assertNotIn(u"\ufffd", res_bd)

    def test_mock_sc_env_3d_bbox_and_disjoint_detection(self):
        Geo = self.builders.GeoPrimitives
        LF = self.builders.LocalFrame
        lf = LF.world()

        box = Geo.box(lf, -10.0, 20.0, -5.0, 15.0, 0.0, 50.0)
        self.assertTrue(box.IsClosed)
        self.assertIsNotNone(box.bbox_mm)
        for got, exp in zip(box.bbox_mm, (-10.0, -5.0, 0.0, 20.0, 15.0, 50.0)):
            self.assertAlmostEqual(got, exp, places=4)

        segs = self.builders.List[self.builders.ITrimmedCurve]()
        segs.Add(self.builders.CurveSegment.Create(lf.pt(0, 0, 0), lf.pt(10, 0, 0)))
        segs.Add(self.builders.CurveSegment.Create(lf.pt(10, 0, 0), lf.pt(10, 10, 0)))
        segs.Add(self.builders.CurveSegment.Create(lf.pt(10, 10, 0), lf.pt(0, 0, 0)))
        planar = self.builders.Body.CreatePlanarBody(lf.plane_xy(0.0), segs)
        self.assertFalse(planar.IsClosed)

        # Обертання круга радіусом 5 у центрі (20, 0, 0) навколо світової осі Z на +90° (X -> Y)
        before_cnt = len(self.root_part.Bodies)
        rev = Geo.revolve_disk_arc(lf, 20.0, 5.0, 0.5 * math.pi)
        self.assertTrue(rev.IsClosed)
        self.assertEqual(len(self.root_part.Bodies), before_cnt, "Тимчасові _Temp_* тіла не видалено")
        # Очікуємо X ∈ [0, 25], Y ∈ [0, 25], Z ∈ [-5, 5]
        self.assertAlmostEqual(rev.bbox_mm[0], 0.0, delta=0.5)
        self.assertAlmostEqual(rev.bbox_mm[1], 0.0, delta=0.5)
        self.assertAlmostEqual(rev.bbox_mm[2], -5.0, delta=0.5)
        self.assertAlmostEqual(rev.bbox_mm[3], 25.0, delta=0.5)
        self.assertAlmostEqual(rev.bbox_mm[4], 25.0, delta=0.5)
        self.assertAlmostEqual(rev.bbox_mm[5], 5.0, delta=0.5)

        b1 = Geo.box(lf, 0.0, 10.0, 0.0, 10.0, 0.0, 10.0)
        b_touch = Geo.box(lf, 0.0, 10.0, 0.0, 10.0, 10.0, 20.0)
        b1.Unite(Geo._body_list([b_touch]))
        self.assertFalse(b1.has_disjoint_parts(tol_mm=1e-3))

        b2 = Geo.box(lf, 0.0, 10.0, 0.0, 10.0, 0.0, 10.0)
        b_far = Geo.box(lf, 0.0, 10.0, 0.0, 10.0, 25.0, 35.0)
        b2.Unite(Geo._body_list([b_far]))
        self.assertTrue(b2.has_disjoint_parts(tol_mm=1e-3))

    def test_preview_forward_diagonal_flange_stub_and_joint(self):
        with (ROOT / "data" / "flanges" / "gost-12820-80.csv").open("r", encoding="utf-8") as fh:
            row = next(csv.DictReader(fh, delimiter=";"))

        for bkey, extra in (
            ("flange", {"face_id": "1", "has_pipe_stub": True, "pipe_wall_t": 5.0, "pipe_length": 100.0}),
            ("flange_joint", {"face_id": "1", "has_pipe_stub": True, "pipe_wall_t": 5.0, "pipe_length": 100.0}),
        ):
            g = _FakeGraphics()
            before_disp = len(self.disposables)
            self.preview.PartPreviewRenderer.render(g, 268, 224, bkey, row, "FEA", 0.0, extra=extra)
            self.assertNotIn("Помилка відображення ескізу", g.drawn_strings)
            for d_obj in self.disposables[before_disp:]:
                self.assertTrue(d_obj.disposed)


if __name__ == "__main__":
    unittest.main()
