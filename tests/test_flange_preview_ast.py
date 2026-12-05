# -*- coding: utf-8 -*-
"""Тести 2D-рендерера фланців та звільнення GDI+ ресурсів у sp_lib.preview."""

import csv
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.mock_sc_env import install_mock_clr, _FakeGraphics


class TestFlangePreviewRenderer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disposables = install_mock_clr()
        from sp_lib import preview
        cls.preview = preview

    def _first_row(self, fname):
        with (ROOT / "data" / "flanges" / fname).open("r", encoding="utf-8") as fh:
            return next(csv.DictReader(fh, delimiter=";"))

    def test_draw_flange_flat_and_weld_neck(self):
        for fname in ("gost-12820-80.csv", "gost-12821-80.csv"):
            row = self._first_row(fname)
            g = _FakeGraphics()
            before = len(self.disposables)
            self.preview.PartPreviewRenderer.render(g, 268, 224, "flange", row, "FEA", 0.0, extra={"face_id": "1"})
            self.assertNotIn("Помилка відображення ескізу", g.drawn_strings)
            for obj in self.disposables[before:]:
                self.assertTrue(obj.disposed)

    def test_render_backward_compatible_without_extra(self):
        row = self._first_row("gost-12820-80.csv")
        g = _FakeGraphics()
        self.preview.PartPreviewRenderer.render(g, 268, 204, "flange", row, "FULL", 0.0)
        self.assertNotIn("Помилка відображення ескізу", g.drawn_strings)


if __name__ == "__main__":
    unittest.main()
