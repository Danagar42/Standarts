import ast
import csv
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_ui_helpers():
    src = (ROOT / "spaceclaim_standard_parts_generator.py").read_text(encoding="utf-8")
    start = src.index("FLANGE_FACE_LABELS = ")
    end = src.index("class UITheme(")
    ns = {"json": json, "OrderedDict": dict}
    helper_start = src.index("def to_unicode(")
    helper_end = src.index("def get_app_data_root(")
    exec(src[helper_start:helper_end], ns)
    exec(src[start:end], ns)
    return ns


def load_form_harness(saved_states=None, build_calls=None, commit_calls=None):
    src = (ROOT / "spaceclaim_standard_parts_generator.py").read_text(encoding="utf-8")
    ns = load_ui_helpers()

    class FakeEvent:
        def __init__(self):
            self._handlers = []

        def __iadd__(self, fn):
            self._handlers.append(fn)
            return self

        def fire(self, sender=None, args=None):
            for fn in list(self._handlers):
                fn(sender, args)

    class FakeItems(list):
        def Clear(self):
            del self[:]

        def Add(self, item):
            self.append(item)

    class FakeControl:
        def __init__(self):
            self.Controls = FakeItems()
            self.Visible = True
            self.Enabled = True
            self.Text = ""
            self.Location = None
            self.Size = None
            self.ClientSize = type("Sz", (), {"Width": 240, "Height": 198})()
            self.Paint = FakeEvent()
            self.Click = FakeEvent()
            self.FormClosing = FakeEvent()
            self.FlatAppearance = type("FA", (), {})()
            self.Cursor = None

        def SuspendLayout(self):
            pass

        def ResumeLayout(self, *a):
            pass

        def Invalidate(self):
            pass

        def Close(self):
            pass

    class FakeComboBox(FakeControl):
        def __init__(self):
            super().__init__()
            self.Items = FakeItems()
            self._idx = -1
            self.SelectedIndexChanged = FakeEvent()

        @property
        def SelectedIndex(self):
            return self._idx

        @SelectedIndex.setter
        def SelectedIndex(self, val):
            self._idx = val
            self.SelectedIndexChanged.fire(self, None)

        @property
        def SelectedItem(self):
            if 0 <= self._idx < len(self.Items):
                return self.Items[self._idx]
            return None

    class FakeNumeric(FakeControl):
        def __init__(self):
            super().__init__()
            self.Value = 80.0
            self.ValueChanged = FakeEvent()

    class FakeToolTip:
        def SetToolTip(self, *a):
            pass

    class FakeWinForms:
        Form = FakeControl
        Panel = FakeControl
        Label = FakeControl
        Button = FakeControl
        PictureBox = FakeControl
        ComboBox = FakeComboBox
        NumericUpDown = FakeNumeric
        ToolTip = FakeToolTip
        ComboBoxStyle = type("CBS", (), {"DropDownList": 2})
        FlatStyle = type("FS", (), {"Flat": 0, "System": 3})
        FormBorderStyle = type("FBS", (), {"FixedDialog": 3})
        FormStartPosition = type("FSP", (), {"CenterScreen": 1})
        Cursors = type("Cur", (), {"Hand": 1, "WaitCursor": 2})
        BorderStyle = type("BS", (), {"FixedSingle": 1})
        MessageBox = type("MB", (), {"Show": staticmethod(lambda *a: None)})

    class FakeDrawing:
        Color = type("Clr", (), {"White": "white"})
        Font = lambda *a: None
        FontStyle = type("FSt", (), {"Bold": 1})
        Point = lambda x, y: (x, y)
        Size = lambda w, h: (w, h)
        Pen = lambda *a: None
        PointF = lambda x, y: (x, y)

    class FakeUITheme:
        BG_APP = BG_HEADER = BG_HEADER_BTN = BG_HEADER_BTN_HOVER = BORDER_HEADER_BTN = 0
        CARD_BG = CARD_BORDER = DIVIDER = ACCENT = ACCENT_HOVER = 0
        BTN_SEC_BG = BTN_SEC_HOVER = BTN_SEC_BORDER = 0
        TEXT_PRIMARY = TEXT_SECONDARY = TEXT_HEADER_SUB = 0
        STATUS_OK = STATUS_ERR = STATUS_INFO = PREVIEW_BG = 0

    class FakePreview:
        @staticmethod
        def render(*a):
            pass

        @staticmethod
        def _fmt(v):
            return str(int(round(v))) if abs(v - round(v)) < 1e-4 else str(v)

    class FakeStateManager:
        @staticmethod
        def save(st):
            if saved_states is not None:
                saved_states.append(st)

    class FakeCAEHelper:
        @staticmethod
        def commit_bodies(group_name, body_items, **kw):
            if commit_calls is not None:
                commit_calls.append((group_name, body_items, kw))
            return []

    def fake_flange_builder(lf, row, options):
        if build_calls is not None:
            build_calls.append((row, dict(options)))
        return [(f"Flange_{row['size']}_F{options.get('face')}", "FAKE_BODY")]

    ns.update({
        "startup_mark": lambda *a: None,
        "APP_TITLE": "TestApp",
        "WinForms": FakeWinForms,
        "Drawing": FakeDrawing,
        "UITheme": FakeUITheme,
        "PartPreviewRenderer": FakePreview,
        "StateManager": FakeStateManager,
        "CAEHelper": FakeCAEHelper,
        "LocalFrame": type("LF", (), {"world": staticmethod(lambda: None)}),
        "BUILDER_REGISTRY": {
            "flange": fake_flange_builder,
            "hex_bolt": lambda lf, row, opts: [("Bolt", "B")],
        },
        "unicode": str,
        "basestring": str,
    })

    form_start = src.index("class StandardPartsForm(")
    form_end = src.index("# ==============================================================================\n# 7.")
    exec(src[form_start:form_end], ns)
    return ns


class FakeDataManager:
    def __init__(self):
        self.catalog = json.loads((ROOT / "data" / "catalog.json").read_text(encoding="utf-8"))
        self.is_loaded = True
        self.status_message = "OK"

    def get_categories(self):
        return [c["category"] for c in self.catalog["categories"]]

    def get_standards(self, cat_name):
        for c in self.catalog["categories"]:
            if c["category"] == cat_name:
                return c["standards"]
        return []

    def load_standard_rows(self, std_meta):
        p = ROOT / "data" / std_meta["csv_file"]
        with p.open("r", encoding="utf-8") as fh:
            return list(csv.DictReader(fh, delimiter=";")), None


def load_csv_rows(fname):
    with (ROOT / "data" / "flanges" / fname).open("r", encoding="utf-8") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


class TestFlangeUILogic(unittest.TestCase):
    def test_cascading_pipe_pn_face_selection(self):
        ns = load_ui_helpers()
        rows = load_csv_rows("gost-12820-80.csv")

        pipes = ns["get_flange_pipe_options"](rows)
        self.assertIn("Ø108 мм (DN 100, труба А)", pipes)
        self.assertIn("Ø114 мм (DN 100, труба Б)", pipes)

        pn_opts = ns["get_flange_pn_options"](rows, "Ø108 мм (DN 100, труба А)")
        self.assertGreater(len(pn_opts), 0)
        labels = [lbl for lbl, _ in pn_opts]
        self.assertEqual(len(labels), len(set(labels)))

        _, sample_row = pn_opts[0]
        faces = ns["get_flange_face_options"](sample_row)
        self.assertEqual(faces[0][0], "0")
        self.assertGreater(len(faces), 1)

    def test_all_pipes_have_unique_pn_labels_and_valid_faces(self):
        ns = load_ui_helpers()
        for fname in ("gost-12820-80.csv", "gost-12821-80.csv"):
            rows = load_csv_rows(fname)
            pipes = ns["get_flange_pipe_options"](rows)
            self.assertGreater(len(pipes), 0)
            self.assertEqual(len(pipes), len(set(pipes)))
            for pipe_label in pipes:
                pn_opts = ns["get_flange_pn_options"](rows, pipe_label)
                self.assertGreater(len(pn_opts), 0, f"{fname}: {pipe_label}")
                labels = [lbl for lbl, _ in pn_opts]
                self.assertEqual(len(labels), len(set(labels)), f"{fname}: {pipe_label}")
                for lbl, row in pn_opts:
                    resolved = ns["resolve_flange_row"](rows, pipe_label, lbl)
                    self.assertIs(resolved, row)
                    faces = ns["get_flange_face_options"](row)
                    self.assertEqual(faces[0], ("0", ns["FLANGE_FACE_LABELS"]["0"]))
                    face_ids = [fid for fid, _ in faces]
                    self.assertEqual(len(face_ids), len(set(face_ids)))
                    self.assertGreater(len(faces), 1)

    def test_gost_12821_empty_series_and_resolve_edge_cases(self):
        ns = load_ui_helpers()
        rows_flat = load_csv_rows("gost-12820-80.csv")
        pn_dn10 = ns["get_flange_pn_options"](rows_flat, "Ø14 мм (DN 10)")
        pn_dn10_labels = [lbl for lbl, _ in pn_dn10]
        self.assertIn("0.1 МПа (Ряд 1)", pn_dn10_labels)
        self.assertIn("0.1 МПа (Ряд 2)", pn_dn10_labels)
        self.assertIn("1 МПа", pn_dn10_labels)
        self.assertNotIn("1 МПа (Ряд 1/2)", pn_dn10_labels)

        rows_wn = load_csv_rows("gost-12821-80.csv")
        pn_opts = ns["get_flange_pn_options"](rows_wn, "Dₙ 23 мм (DN 15)")
        self.assertEqual(len(pn_opts), 1)
        lbl, row = pn_opts[0]
        self.assertEqual(lbl, "20 МПа")
        self.assertEqual(row["size"], "DN15_PN20")

        self.assertIs(ns["resolve_flange_row"](rows_wn, "Dₙ 23 мм (DN 15)"), row)
        self.assertIsNone(ns["resolve_flange_row"](rows_wn, "Dₙ 23 мм (DN 15)", "999 МПа"))
        self.assertIsNone(ns["resolve_flange_row"](rows_wn, "NON_EXISTENT_PIPE"))

    def test_ironpython_27_ast_compatibility(self):
        src = (ROOT / "spaceclaim_standard_parts_generator.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            self.assertNotIsInstance(node, ast.JoinedStr)
            self.assertNotIsInstance(node, ast.YieldFrom)
            self.assertNotIsInstance(node, ast.AnnAssign)

    def test_form_cascading_state_persistence_params_and_build(self):
        saved_states = []
        build_calls = []
        commit_calls = []
        ns = load_form_harness(saved_states, build_calls, commit_calls)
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

        # Controls visibility & restored cascade
        self.assertTrue(form.cb_flange_pipe.Visible)
        self.assertTrue(form.cb_flange_pn.Visible)
        self.assertTrue(form.cb_flange_face.Visible)
        self.assertFalse(form.cb_size.Visible)
        self.assertFalse(form.num_length.Visible)
        self.assertEqual(form.cb_flange_pipe.SelectedItem, "Dₙ 110 мм (DN 100)")
        self.assertEqual(form.cb_flange_pn.SelectedItem, "1.6 МПа (Ряд 1)")
        self.assertEqual(form.current_flange_face_options[form.cb_flange_face.SelectedIndex][0], "4")

        # Params label includes 12821 neck dims (h4, Dm, Dn)
        info_wn = form.lbl_params_info.Text
        for token in ("D =", "D₁ =", "b =", "Ø отв. =", "×Ø", "болт M", "h₄ =", "Dₘ =", "Dₙ ="):
            self.assertIn(token, info_wn)

        # Build click passes face & flange_type and formats group_name with _isp{face}
        form._on_build_click(None, None)
        self.assertEqual(len(build_calls), 1)
        row_built, opts = build_calls[0]
        self.assertEqual(opts["face"], "4")
        self.assertEqual(opts["flange_type"], "weld_neck")
        self.assertEqual(opts["lod"], "FULL")
        self.assertEqual(commit_calls[0][0], f"gost-12821-80_{row_built['size']}_isp4")

        # Saved state round-trip
        self.assertEqual(saved_states[-1]["flange_pipe_label"], "Dₙ 110 мм (DN 100)")
        self.assertEqual(saved_states[-1]["flange_pn_label"], "1.6 МПа (Ряд 1)")
        self.assertEqual(saved_states[-1]["flange_face"], "4")

        # Switch to 12820 (index 0 in Фланці), pipe Ø108, default PN (0.1 МПа (Ряд 1)), face 0
        form.cb_standard.SelectedIndex = 0
        idx_108 = form.current_flange_pipes.index("Ø108 мм (DN 100, труба А)")
        form.cb_flange_pipe.SelectedIndex = idx_108
        form.cb_flange_face.SelectedIndex = 0  # face "0"
        info_flat = form.lbl_params_info.Text
        self.assertNotIn("h₄ =", info_flat)
        self.assertIn("болт M", info_flat)

        form._on_build_click(None, None)
        row_flat, opts_flat = build_calls[1]
        self.assertEqual(opts_flat["face"], "0")
        self.assertEqual(opts_flat["flange_type"], "flat")
        self.assertEqual(commit_calls[1][0], f"gost-12820-80_{row_flat['size']}_isp0")

        # Switch to Болти -> flange controls hidden, size & length visible; saved flange state preserved
        form.cb_category.SelectedIndex = 0
        self.assertFalse(form.cb_flange_pipe.Visible)
        self.assertFalse(form.cb_flange_pn.Visible)
        self.assertFalse(form.cb_flange_face.Visible)
        self.assertTrue(form.cb_size.Visible)
        self.assertTrue(form.num_length.Visible)
        st_after_switch = form._collect_state()
        self.assertEqual(st_after_switch["flange_pipe_label"], "Ø108 мм (DN 100, труба А)")
        self.assertEqual(st_after_switch["flange_face"], "0")


if __name__ == "__main__":
    unittest.main()
