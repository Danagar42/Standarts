import ast
import csv
import json
import math
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_preview_namespace():
    src = (ROOT / "spaceclaim_standard_parts_generator.py").read_text(encoding="utf-8")

    class FakeObj:
        def __init__(self, kind, *args):
            self.kind = kind
            self.args = args
            self.disposed = False

        def Dispose(self):
            self.disposed = True

    created_disposables = []

    def _track(kind):
        def _factory(*args):
            obj = FakeObj(kind, *args)
            created_disposables.append(obj)
            return obj
        return _factory

    class FakePointF:
        def __init__(self, x, y):
            self.X = float(x)
            self.Y = float(y)

    class FakeStringFormat:
        def __init__(self):
            self.Alignment = 0
            self.LineAlignment = 0
            self.disposed = False
            created_disposables.append(self)

        def Dispose(self):
            self.disposed = True

    class FakeDrawing:
        Color = type("Clr", (), {
            "White": "white",
            "FromArgb": staticmethod(lambda *a: ("argb", a)),
        })
        Pen = staticmethod(_track("Pen"))
        SolidBrush = staticmethod(_track("SolidBrush"))
        Font = staticmethod(_track("Font"))
        FontStyle = type("FSt", (), {"Bold": 1})
        Point = staticmethod(lambda x, y: (x, y))
        Size = staticmethod(lambda w, h: (w, h))
        PointF = FakePointF
        StringFormat = FakeStringFormat
        StringAlignment = type("SA", (), {"Near": 0, "Center": 1, "Far": 2})

    class FakeDrawing2D:
        SmoothingMode = type("SM", (), {"AntiAlias": 1})
        PixelOffsetMode = type("POM", (), {"HighQuality": 1})
        DashStyle = type("DS", (), {"Dash": 1, "DashDot": 2})
        HatchStyle = type("HS", (), {"BackwardDiagonal": 1})
        HatchBrush = staticmethod(_track("HatchBrush"))

    class FakeDrawingText:
        TextRenderingHint = type("TRH", (), {"ClearTypeGridFit": 1})

    class FakeSystemArray:
        def __class_getitem__(cls, item):
            return list

    class FakeSystem:
        Array = FakeSystemArray

    ns = {
        "math": math,
        "json": json,
        "unicode": str,
        "basestring": str,
        "System": FakeSystem,
        "Drawing": FakeDrawing,
        "Drawing2D": FakeDrawing2D,
        "DrawingText": FakeDrawingText,
        "build_flat_washer": lambda *a, **kw: None,
        "build_hex_nut": lambda *a, **kw: None,
        "build_hex_bolt": lambda *a, **kw: None,
        "build_stud": lambda *a, **kw: None,
    }

    helper_start = src.index("def to_unicode(")
    helper_end = src.index("def get_app_data_root(")
    exec(src[helper_start:helper_end], ns)

    flange_start = src.index("def compute_flange_rz_profile(")
    flange_end = src.index("BUILDER_REGISTRY = {")
    flange_end = src.index("}", flange_end) + 1
    exec(src[flange_start:flange_end], ns)

    ui_start = src.index("class UITheme(")
    ui_end = src.index("class StandardPartsForm(")
    exec(src[ui_start:ui_end], ns)

    ns["_created_disposables"] = created_disposables
    return ns


class RecordingGraphics:
    def __init__(self):
        self.fill_polygons = []
        self.draw_polygons = []
        self.draw_lines = []
        self.draw_strings = []
        self.draw_ellipses = []
        self.fill_ellipses = []
        self.cleared = []

    def Clear(self, color):
        self.cleared.append(color)

    def FillPolygon(self, brush, pts):
        self.fill_polygons.append((brush, [(p.X, p.Y) for p in pts]))

    def DrawPolygon(self, pen, pts):
        self.draw_polygons.append((pen, [(p.X, p.Y) for p in pts]))

    def DrawLine(self, pen, x1, y1, x2, y2):
        self.draw_lines.append((pen, float(x1), float(y1), float(x2), float(y2)))

    def DrawString(self, text, font, brush, pt, sf=None):
        self.draw_strings.append((str(text), pt.X, pt.Y))

    def DrawEllipse(self, *args):
        self.draw_ellipses.append(args)

    def FillEllipse(self, *args):
        self.fill_ellipses.append(args)


def _load_csv_rows(fname):
    with (ROOT / "data" / "flanges" / fname).open("r", encoding="utf-8") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


class TestIronPythonCompatibility(unittest.TestCase):
    def test_no_fstrings_or_type_annotations(self):
        src = (ROOT / "spaceclaim_standard_parts_generator.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            self.assertNotIsInstance(node, ast.JoinedStr, "f-strings break IronPython 2.7")
            self.assertNotIsInstance(node, ast.YieldFrom, "yield from breaks IronPython 2.7")
            self.assertNotIsInstance(node, ast.AnnAssign, "annotated assignments break IronPython 2.7")
            if isinstance(node, ast.FunctionDef):
                self.assertIsNone(node.returns, "Return annotation in {0}".format(node.name))
                for arg in node.args.args:
                    self.assertIsNone(arg.annotation, "Arg annotation in {0}".format(node.name))
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotEqual(alias.name, "pathlib")
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, "pathlib")
        self.assertIn("def _draw_flange(", src, "_draw_flange method missing")


class TestFlangePreviewRenderer(unittest.TestCase):
    def test_draw_flange_flat_and_weld_neck_and_bounds(self):
        ns = _load_preview_namespace()
        renderer = ns["PartPreviewRenderer"]

        rows_flat = _load_csv_rows("gost-12820-80.csv")
        rows_wn = _load_csv_rows("gost-12821-80.csv")

        row_flat = rows_flat[0]
        row_wn = next(r for r in rows_wn if r["size"] == "DN100_PN1.6_R1")
        row_extreme = next(r for r in rows_wn if r["size"].startswith("DN1600_PN0.1"))

        # Flat flange preview
        g_flat = RecordingGraphics()
        renderer.render(g_flat, 240, 198, "flange", row_flat, "FULL", 0.0, {"face_id": "1"})
        texts_flat = [t for t, _, _ in g_flat.draw_strings]
        self.assertNotIn("Помилка відображення ескізу", texts_flat)
        self.assertNotIn("Ескіз для цього типу відсутній", texts_flat)
        self.assertTrue(any(t.startswith("D=") for t in texts_flat), texts_flat)
        self.assertTrue(any(t.startswith("D₁=") for t in texts_flat), texts_flat)
        self.assertTrue(any(t.startswith("b=") for t in texts_flat), texts_flat)
        self.assertTrue(any("×Ø" in t for t in texts_flat), texts_flat)
        self.assertFalse(any(t.startswith("h₄=") for t in texts_flat), texts_flat)

        hatch_polys = [pts for brush, pts in g_flat.fill_polygons if brush.kind == "HatchBrush"]
        self.assertEqual(len(hatch_polys), 2)
        self.assertGreaterEqual(len(g_flat.draw_polygons), 2)
        self.assertEqual(len(hatch_polys[0]), len(hatch_polys[1]))
        cy_est = 198.0 * 0.47
        for (x_t, y_t), (x_b, y_b) in zip(hatch_polys[0], hatch_polys[1]):
            self.assertAlmostEqual(x_t, x_b, places=5)
            self.assertAlmostEqual(y_t - cy_est, cy_est - y_b, places=5)

        dash_styles = set(getattr(pen, "DashStyle", None) for pen, *_ in g_flat.draw_lines)
        self.assertIn(1, dash_styles)  # DashStyle.Dash (pen_hidden)
        self.assertIn(2, dash_styles)  # DashStyle.DashDot (pen_axis)

        # Weld-neck flange preview (with h4)
        g_wn = RecordingGraphics()
        renderer.render(g_wn, 240, 198, "flange", row_wn, "FULL", 0.0, {"face_id": "4"})
        texts_wn = [t for t, _, _ in g_wn.draw_strings]
        self.assertNotIn("Помилка відображення ескізу", texts_wn)
        self.assertTrue(any(t.startswith("h₄=") for t in texts_wn), texts_wn)
        self.assertTrue(any("×Ø" in t for t in texts_wn), texts_wn)

        # Bounds check across representative rows, faces, and LODs
        sample_rows = [rows_flat[0], rows_flat[-1], row_wn, row_extreme]
        for row in sample_rows:
            faces = ["0"] + sorted(json.loads(row["faces_json"]).keys(), key=int)
            for fid in faces:
                for lod in ("FEA", "FULL"):
                    g = RecordingGraphics()
                    renderer.render(g, 240, 198, "flange", row, lod, 0.0, {"face_id": fid})
                    texts = [t for t, _, _ in g.draw_strings]
                    self.assertNotIn("Помилка відображення ескізу", texts)
                    for _, pts in g.fill_polygons:
                        for px, py in pts:
                            self.assertGreaterEqual(px, 0.0)
                            self.assertLessEqual(px, 240.0)
                            self.assertGreaterEqual(py, 0.0)
                            self.assertLessEqual(py, 198.0)
                    for _, x1, y1, x2, y2 in g.draw_lines:
                        for px, py in ((x1, y1), (x2, y2)):
                            self.assertGreaterEqual(px, 0.0)
                            self.assertLessEqual(px, 240.0)
                            self.assertGreaterEqual(py, 0.0)
                            self.assertLessEqual(py, 198.0)
                    for _, sx, sy in g.draw_strings:
                        self.assertGreaterEqual(sx, 0.0)
                        self.assertLessEqual(sx, 240.0)
                        self.assertGreaterEqual(sy, 0.0)
                        self.assertLessEqual(sy, 198.0)

        # All created GDI+ resources disposed
        self.assertTrue(all(obj.disposed for obj in ns["_created_disposables"]))

    def test_render_backward_compatible_without_extra(self):
        ns = _load_preview_namespace()
        renderer = ns["PartPreviewRenderer"]
        g = RecordingGraphics()
        washer_row = {"d_in": "13", "d_out": "24", "t": "2.5", "chamfer": "0"}
        renderer.render(g, 240, 198, "flat_washer", washer_row, "FEA", 0.0)
        texts = [t for t, _, _ in g.draw_strings]
        self.assertNotIn("Помилка відображення ескізу", texts)

        rows_flat = _load_csv_rows("gost-12820-80.csv")
        g_fl = RecordingGraphics()
        renderer.render(g_fl, 240, 198, "flange", rows_flat[0], "FEA", 0.0)
        texts_fl = [t for t, _, _ in g_fl.draw_strings]
        self.assertNotIn("Помилка відображення ескізу", texts_fl)

    def test_form_on_preview_paint_passes_selected_face_id(self):
        from test_flange_ui_logic import FakeDataManager, load_form_harness

        render_calls = []
        ns = load_form_harness()

        class SpyPreview:
            @staticmethod
            def render(*args, **kwargs):
                render_calls.append((args, kwargs))

            @staticmethod
            def _fmt(v):
                return str(int(round(v))) if abs(v - round(v)) < 1e-4 else str(v)

        ns["PartPreviewRenderer"] = SpyPreview
        dm = FakeDataManager()
        initial_state = {
            "category": "Фланці",
            "standard_id": "gost-12821-80",
            "flange_pipe_label": "Dₙ 110 мм (DN 100)",
            "flange_pn_label": "1.6 МПа (Ряд 1)",
            "flange_face": "4",
            "lod": "FULL",
        }
        form = ns["StandardPartsForm"](dm, str(ROOT), initial_state)
        paint_args = type("PA", (), {"Graphics": object()})()
        form._on_preview_paint(form.pb_preview, paint_args)

        self.assertEqual(len(render_calls), 1)
        args, kwargs = render_calls[0]
        extra = kwargs.get("extra", args[7] if len(args) > 7 else None)
        self.assertEqual(args[3], "flange")
        self.assertEqual(extra, {"face_id": "4"})


if __name__ == "__main__":
    unittest.main()
