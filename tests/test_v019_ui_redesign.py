# -*- coding: utf-8 -*-
"""
Тести релізу v0.19.0 (Modern CAD UI + відкат до класичного UI):
1. UITheme.apply (Light / Dark / Blueprint / Classic rollback).
2. PartPreviewRenderer._dim_matches_highlight та повний рендер з highlight_dim (без витоків GDI+).
3. FlatStepper та FlatToggleSwitch у Modern UI vs NumericUpDown/CheckBox у Classic UI.
4. sp_lib/ui_table.py (filter_table_rows, sort_table_rows, extract_visible_headers).
5. StandardPartsForm у Modern UI (Sizable, теми, Blueprint, стрічка Обраного, ресайз, таблиця) та Classic UI.
6. Немодальний режим run_app() із single-instance reuse та очищенням на FormClosed.
7. Сумісність з IronPython 2.7 (AST-перевірка).
"""

import ast
import os
import sys
import types
import unittest
from unittest import mock

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from tests.mock_sc_env import install_mock_clr, bind_mock_sc_api, _FakeGraphics  # noqa: E402
from tests.test_wave5_launcher_and_resources import (  # noqa: E402
    _make_wave5_winforms_mocks,
    _pop_ui_modules,
)


def _make_v019_winforms_mocks(tracker):
    wf_mocks = _make_wave5_winforms_mocks(tracker)
    wf = wf_mocks["System.Windows.Forms"]

    class _EventSlot(object):
        def __init__(self):
            self.handlers = []

        def __iadd__(self, fn):
            self.handlers.append(fn)
            return self

        def __isub__(self, fn):
            try:
                self.handlers.remove(fn)
            except ValueError:
                pass
            return self

        def fire(self, sender, args=None):
            for fn in list(self.handlers):
                fn(sender, args)

    class _OpenFormsCollection(list):
        @property
        def Count(self):
            return len(self)

    orig_form = wf.Form

    class _V019Form(orig_form):
        def __init__(self):
            super(_V019Form, self).__init__()
            self.TopMost = False
            self.MinimumSize = None
            self.WindowState = 0
            self.IsDisposed = False
            self.Resize = _EventSlot()
            self.FormClosed = _EventSlot()
            self.Disposed = _EventSlot()
            self.shown_modeless = False
            self.shown_owner = None
            self.activated = False

        def Show(self, owner=None):
            self.shown_modeless = True
            self.shown_owner = owner
            self.Visible = True
            fn = tracker.get("show_modeless_fn")
            if fn is not None:
                fn(self)

        def Activate(self):
            self.activated = True

        def Close(self):
            self.Visible = False
            self.FormClosed.fire(self, None)
            self.Dispose()

        def Dispose(self):
            self.IsDisposed = True
            super(_V019Form, self).Dispose()
            self.Disposed.fire(self, None)

    wf.Form = _V019Form
    wf.Application = type("App", (), {
        "DoEvents": staticmethod(lambda: None),
        "MessageLoop": bool(tracker.get("message_loop", True)),
        "OpenForms": _OpenFormsCollection(tracker.get("open_forms", [])),
    })
    wf.FormWindowState = type("FWS", (), {"Normal": 0, "Minimized": 1, "Maximized": 2})
    wf.FormBorderStyle = type("FBS", (), {"FixedDialog": 3, "Sizable": 4})
    wf.FormStartPosition = type("FSP", (), {"CenterScreen": 1, "CenterParent": 4})
    wf.HorizontalAlignment = type("HA", (), {"Center": 2})
    wf.DrawItemState = type("DIS", (), {"Selected": 1, "ComboBoxEdit": 4096})
    return wf_mocks


class TestV019UiRedesign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disposables = install_mock_clr()
        from sp_lib import core, data, preview
        cls.core = core
        cls.data = data
        cls.preview = preview
        cls.dm = data.DataManager(ROOT_DIR)

    def test_1_ui_theme_apply_and_classic_rollback(self):
        UITheme = self.preview.UITheme
        def _rgb(c):
            if hasattr(c, "R"):
                return (c.R, c.G, c.B)
            if isinstance(c, tuple) and len(c) == 2 and c[0] == "argb":
                return tuple(c[1][:3])
            return tuple(c[:3])
        try:
            UITheme.apply(theme="dark", ui_style="modern")
            self.assertEqual(UITheme.CURRENT_THEME, "dark")
            self.assertEqual(_rgb(UITheme.BG_APP), (30, 36, 43))

            # Classic rollback forces light palette
            UITheme.apply(theme="dark", ui_style="classic")
            self.assertEqual(UITheme.UI_STYLE, "classic")
            self.assertEqual(UITheme.CURRENT_THEME, "light")
            self.assertEqual(_rgb(UITheme.BG_APP), (242, 245, 249))
        finally:
            UITheme.apply(theme="light", ui_style="modern")

    def test_2_preview_highlight_matching_and_gdi_disposal(self):
        R = self.preview.PartPreviewRenderer
        self.assertTrue(R._dim_matches_highlight(u"L = 140", "length"))
        self.assertTrue(R._dim_matches_highlight(u"H=300", "length"))
        self.assertTrue(R._dim_matches_highlight(u"T=6,0", "wall_t"))
        self.assertFalse(R._dim_matches_highlight(u"T₁=3,5", "wall_t"))
        self.assertTrue(R._dim_matches_highlight(u"T₁=3,5", "wall_t1"))
        self.assertTrue(R._dim_matches_highlight(u"θ=90°", "angle"))
        self.assertTrue(R._dim_matches_highlight(u"Ø108", "size"))

        # Render pipe & elbow with highlight_dim across dark theme and verify GDI+ disposal
        self.preview.UITheme.apply(theme="dark", ui_style="modern")
        try:
            g = _FakeGraphics()
            row_pipe = {u"dn": u"100", u"D": u"108", u"t_min": u"4", u"t_default": u"6", u"t_max": u"16"}
            R.render(g, 360, 240, "round_pipe", row_pipe, "FEA", 500.0, extra={"wall_t": 6.0, "highlight_dim": "wall_t"})
            self.assertIsNone(R._ACTIVE_HIGHLIGHT_DIM)
            self.assertGreater(len(g.calls), 3)

            row_elb = {u"dn": u"100", u"D": u"108", u"R": u"150", u"t_default": u"6"}
            R.render(g, 360, 240, "pipe_elbow", row_elb, "FEA", 0.0, extra={"angle_deg": 90.0, "wall_t": 6.0, "highlight_dim": "angle"})
            self.assertIsNone(R._ACTIVE_HIGHLIGHT_DIM)
        finally:
            self.preview.UITheme.apply(theme="light", ui_style="modern")

    def test_3_flat_stepper_and_toggle_switch(self):
        tracker = {"forms": [], "tooltips": [], "timers": [], "fonts": [], "dialogs": [], "messages": []}
        orig_font = sys.modules["System.Drawing"].Font
        try:
            wf_mocks = _make_v019_winforms_mocks(tracker)
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks):
                from sp_lib import preview as sp_prev
                from sp_lib import ui_widgets as sp_w
                wf = wf_mocks["System.Windows.Forms"]
                parent = wf.Panel()

                sp_prev.UITheme.apply(theme="light", ui_style="modern")
                stepper = sp_w.make_num_box(parent, 10, 10, 100, 5.0, 200.0, decimals=1, inc=2.5)
                self.assertIsInstance(stepper, sp_w.FlatStepper)
                changed = []
                stepper.ValueChanged += lambda s, a: changed.append(s.Value)
                stepper.Value = 50.0
                self.assertEqual(stepper.Value, 50.0)
                stepper._on_plus(None, None)
                self.assertEqual(stepper.Value, 52.5)
                stepper._on_minus(None, None)
                self.assertEqual(stepper.Value, 50.0)
                stepper.Value = 999.0
                self.assertEqual(stepper.Value, 200.0)
                self.assertGreaterEqual(len(changed), 3)

                # Press-and-hold auto-repeat (lazy timer + rapid tick + stop + dispose)
                self.assertIsNone(stepper._repeat_timer)
                stepper.Value = 100.0
                stepper._start_repeat(1)
                self.assertEqual(stepper.Value, 102.5)
                self.assertIsNotNone(stepper._repeat_timer)
                self.assertFalse(stepper._repeat_timer.stopped)
                stepper._on_repeat_tick(None, None)
                stepper._on_repeat_tick(None, None)
                self.assertEqual(stepper.Value, 107.5)
                self.assertEqual(stepper._repeat_timer.Interval, 65)
                stepper._stop_repeat()
                self.assertTrue(stepper._repeat_timer.stopped)
                stepper.dispose()
                self.assertIsNone(stepper._repeat_timer)
                self.assertTrue(tracker["timers"][-1].disposed)

                sw = sp_w.make_checkbox(parent, u"Тест тумблер", 10, 40, checked=False)
                self.assertIsInstance(sw, sp_w.FlatToggleSwitch)
                t_events = []
                sw.CheckedChanged += lambda s, a: t_events.append(s.Checked)
                sw._on_click(None, None)
                self.assertTrue(sw.Checked)
                self.assertEqual(t_events, [True])

                # Classic mode returns native WinForms controls
                sp_prev.UITheme.apply(theme="light", ui_style="classic")
                num_classic = sp_w.make_num_box(parent, 10, 80, 100, 1.0, 100.0)
                chk_classic = sp_w.make_checkbox(parent, u"Класика", 10, 110, checked=True)
                self.assertNotIsInstance(num_classic, sp_w.FlatStepper)
                self.assertNotIsInstance(chk_classic, sp_w.FlatToggleSwitch)
                _pop_ui_modules()
        finally:
            sys.modules["System.Drawing"].Font = orig_font

    def test_4_table_browser_pure_helpers(self):
        tracker = {"forms": [], "tooltips": [], "timers": [], "fonts": [], "dialogs": [], "messages": []}
        orig_font = sys.modules["System.Drawing"].Font
        try:
            wf_mocks = _make_v019_winforms_mocks(tracker)
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks):
                from sp_lib import ui_table
                rows = [
                    {u"size": u"DN 50 (Ø57)", u"dn": u"50", u"D": u"57", u"t_default": u"4", u"_hidden": u"x"},
                    {u"size": u"DN 100 (Ø108)", u"dn": u"100", u"D": u"108", u"t_default": u"6", u"_hidden": u"y"},
                    {u"size": u"DN 200 (Ø219)", u"dn": u"200", u"D": u"219", u"t_default": u"10", u"_hidden": u"z"},
                ]
                hdrs = ui_table.extract_visible_headers(rows)
                self.assertEqual(hdrs, [u"size", u"dn", u"D", u"t_default"])

                res_sub = ui_table.filter_table_rows(rows, hdrs, u"108")
                self.assertEqual(len(res_sub), 1)
                self.assertEqual(res_sub[0][0], 1)

                res_gt = ui_table.filter_table_rows(rows, hdrs, u">100")
                self.assertEqual([idx for idx, _ in res_gt], [1, 2])

                res_le = ui_table.filter_table_rows(rows, hdrs, u"<=4")
                self.assertEqual([idx for idx, _ in res_le], [0])

                sorted_desc = ui_table.sort_table_rows([(i, r) for i, r in enumerate(rows)], u"D", ascending=False)
                self.assertEqual([idx for idx, _ in sorted_desc], [2, 1, 0])
                _pop_ui_modules()
        finally:
            sys.modules["System.Drawing"].Font = orig_font

    def test_5_standard_parts_form_modern_and_classic_modes(self):
        tracker = {"forms": [], "tooltips": [], "timers": [], "fonts": [], "dialogs": [], "messages": []}
        orig_font = sys.modules["System.Drawing"].Font
        try:
            wf_mocks = _make_v019_winforms_mocks(tracker)
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks):
                from sp_lib import ui as sp_ui
                sp_ui._SESSION_DM = None
                sp_ui._SESSION_CACHE_DIR = None
                sp_ui._SESSION_DATA_SIG = None

                # Modern mode
                form = sp_ui.StandardPartsForm(self.dm, ROOT_DIR, {}, is_local_mode=True)
                form._on_form_shown(form.form, None)
                form._is_loading = False

                self.assertEqual(form.ui_style, "modern")
                self.assertTrue(form.btn_theme.Visible)
                self.assertTrue(form.btn_pin.Visible)
                self.assertTrue(form.btn_table.Visible)
                self.assertEqual(form.btn_ui_style.Text, u"Класичний UI")

                with mock.patch.object(sp_ui.StateManager, "save"):
                    form._on_theme_toggle(None, None)
                    self.assertEqual(form.theme_name, "dark")
                    self.assertEqual(sp_ui.UITheme.CURRENT_THEME, "dark")

                    # Favorite strip updates dynamically
                    self.assertFalse(form.pnl_favorites.Visible)
                    form._on_fav_click(None, None)
                    self.assertTrue(form.pnl_favorites.Visible)
                    self.assertEqual(len(form._fav_chip_buttons), 1)

                # Resize expands right preview card
                sz_before = form.card_prev.Size
                w_before = sz_before.Width if hasattr(sz_before, "Width") else sz_before[0]
                form.form.ClientSize = types.SimpleNamespace(Width=1120, Height=640)
                form._on_form_resize(None, None)
                sz_after = form.card_prev.Size
                w_after = sz_after.Width if hasattr(sz_after, "Width") else sz_after[0]
                self.assertGreater(w_after, w_before)

                # Highlight dim state
                form._set_highlight_dim("length")
                self.assertEqual(form._highlight_dim, "length")

                st = form._collect_state()
                self.assertEqual(st["ui_style"], "modern")
                self.assertEqual(st["theme"], "dark")

                form.dispose()
                self.assertTrue(all(f.disposed for f in tracker["fonts"]))

                # Classic rollback mode
                tracker["fonts"].clear()
                form_c = sp_ui.StandardPartsForm(
                    self.dm, ROOT_DIR, {"ui_style": "classic", "theme": "dark"},
                    is_local_mode=True
                )
                form_c._refresh_from_data_manager(restore_state=False)
                self.assertEqual(form_c.ui_style, "classic")
                self.assertEqual(form_c.theme_name, "light")
                self.assertFalse(form_c.btn_theme.Visible)
                self.assertFalse(form_c.btn_table.Visible)
                self.assertFalse(form_c.pnl_favorites.Visible)
                self.assertEqual(form_c.btn_ui_style.Text, u"Новий UI")
                form_c.dispose()
                self.assertTrue(all(f.disposed for f in tracker["fonts"]))
                _pop_ui_modules()
        finally:
            sys.modules["System.Drawing"].Font = orig_font

    def test_6_modeless_single_instance_and_closed_disposal(self):
        orig_font = sys.modules["System.Drawing"].Font
        try:
            # 6a. MessageLoop = True: single-instance reuse, restore from Minimized, FormClosed disposal
            tracker = {
                "forms": [], "tooltips": [], "timers": [], "fonts": [],
                "dialogs": [], "messages": [], "message_loop": True, "open_forms": [],
            }
            wf_mocks = _make_v019_winforms_mocks(tracker)
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks):
                from sp_lib import ui as sp_ui
                wf = wf_mocks["System.Windows.Forms"]
                sp_ui._SESSION_DM = None
                sp_ui._SESSION_CACHE_DIR = None
                sp_ui._SESSION_DATA_SIG = None
                sp_ui._ACTIVE_MODELESS_FORM = None

                saved = {"modeless_mode": True, "topmost_pinned": True}
                with mock.patch.object(sp_ui.StateManager, "load", return_value=saved), \
                     mock.patch.object(sp_ui.StateManager, "save"):
                    sp_ui.run_app(local_base_dir=ROOT_DIR)
                    active = sp_ui._ACTIVE_MODELESS_FORM
                    self.assertIsNotNone(active)
                    self.assertTrue(active.form.shown_modeless)
                    self.assertTrue(active.form.TopMost)

                    # Second run_app restores from Minimized & activates existing window
                    active.form.WindowState = wf.FormWindowState.Minimized
                    sp_ui.run_app(local_base_dir=ROOT_DIR)
                    self.assertEqual(len(tracker["forms"]), 1)
                    self.assertEqual(active.form.WindowState, wf.FormWindowState.Normal)
                    self.assertTrue(active.form.activated)

                    # Closing disposes and clears _ACTIVE_MODELESS_FORM
                    active.form.Close()
                    self.assertIsNone(sp_ui._ACTIVE_MODELESS_FORM)
                    self.assertTrue(active._disposed)
                    self.assertTrue(all(f.disposed for f in tracker["fonts"]))
                _pop_ui_modules()

            # 6b. Background script thread (MessageLoop=False) with SpaceClaim host form: dispatches via BeginInvoke
            dispatched = []

            class _FakeHostForm(object):
                IsDisposed = False
                IsHandleCreated = True

                def BeginInvoke(self, action):
                    dispatched.append(action)
                    action()

            host_frm = _FakeHostForm()
            tracker_bg = {
                "forms": [], "tooltips": [], "timers": [], "fonts": [],
                "dialogs": [], "messages": [], "message_loop": False, "open_forms": [host_frm],
            }
            wf_mocks_bg = _make_v019_winforms_mocks(tracker_bg)
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks_bg):
                import System as sys_net
                orig_action = getattr(sys_net, "Action", None)
                sys_net.Action = lambda fn: fn
                try:
                    from sp_lib import ui as sp_ui
                    sp_ui._SESSION_DM = None
                    sp_ui._SESSION_CACHE_DIR = None
                    sp_ui._SESSION_DATA_SIG = None
                    sp_ui._ACTIVE_MODELESS_FORM = None

                    with mock.patch.object(sp_ui.StateManager, "load", return_value={"modeless_mode": True}), \
                         mock.patch.object(sp_ui.StateManager, "save"):
                        sp_ui.run_app(local_base_dir=ROOT_DIR)
                        self.assertEqual(len(dispatched), 1)
                        active_bg = sp_ui._ACTIVE_MODELESS_FORM
                        self.assertIsNotNone(active_bg)
                        self.assertIs(active_bg.form.shown_owner, host_frm)
                        active_bg.form.Close()
                        self.assertIsNone(sp_ui._ACTIVE_MODELESS_FORM)
                finally:
                    if orig_action is None:
                        try:
                            delattr(sys_net, "Action")
                        except Exception:
                            pass
                    else:
                        sys_net.Action = orig_action
                _pop_ui_modules()

            # 6c. No MessageLoop and no host form: safe fallback to modal ShowDialog (no freeze)
            modal_called = []
            tracker_fb = {
                "forms": [], "tooltips": [], "timers": [], "fonts": [],
                "dialogs": [], "messages": [], "message_loop": False, "open_forms": [],
                "show_dialog_fn": lambda f: (modal_called.append(f), 1)[1],
            }
            wf_mocks_fb = _make_v019_winforms_mocks(tracker_fb)
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks_fb):
                from sp_lib import ui as sp_ui
                sp_ui._SESSION_DM = None
                sp_ui._SESSION_CACHE_DIR = None
                sp_ui._SESSION_DATA_SIG = None
                sp_ui._ACTIVE_MODELESS_FORM = None

                with mock.patch.object(sp_ui.StateManager, "load", return_value={"modeless_mode": True}), \
                     mock.patch.object(sp_ui.StateManager, "save"):
                    sp_ui.run_app(local_base_dir=ROOT_DIR)
                    self.assertEqual(len(modal_called), 1)
                    self.assertIsNone(sp_ui._ACTIVE_MODELESS_FORM)
                    self.assertTrue(all(f.disposed for f in tracker_fb["fonts"]))
                _pop_ui_modules()
        finally:
            sys.modules["System.Drawing"].Font = orig_font

    def test_7_ironpython27_ast_check_on_v019_files(self):
        for rel in (
            "sp_lib/preview.py",
            "sp_lib/preview_extra.py",
            "sp_lib/preview_npp.py",
            "sp_lib/ui_widgets.py",
            "sp_lib/ui_table.py",
            "sp_lib/ui_search.py",
            "sp_lib/ui_flange_joint.py",
            "sp_lib/ui_fastener_kit.py",
            "sp_lib/ui.py",
            "spaceclaim_standard_parts_generator.py",
        ):
            fp = os.path.join(ROOT_DIR, rel)
            with open(fp, "rb") as f:
                src = f.read().decode("utf-8")
            tree = ast.parse(src, filename=fp)
            for node in ast.walk(tree):
                self.assertNotIsInstance(node, ast.JoinedStr, "f-string forbidden in " + rel)
                self.assertNotIsInstance(node, ast.Nonlocal, "nonlocal forbidden in " + rel)

    def test_8_dark_theme_all_preview_renderers_no_white_cutout_leaks(self):
        from sp_lib.preview import UITheme, PartPreviewRenderer
        import System.Drawing as Drawing

        UITheme.apply("light", "modern")
        light_warn = UITheme.STATUS_WARN
        UITheme.apply("dark", "modern")
        dark_warn = UITheme.STATUS_WARN
        self.assertNotEqual(light_warn, dark_warn)

        seen_brush_colors = []
        orig_solid_brush = Drawing.SolidBrush

        def _spy_solid_brush(col):
            seen_brush_colors.append(col)
            return orig_solid_brush(col)

        forbidden = set([
            Drawing.Color.White,
            Drawing.Color.FromArgb(250, 252, 255),
            Drawing.Color.FromArgb(242, 245, 250),
            Drawing.Color.FromArgb(245, 248, 252),
            Drawing.Color.FromArgb(240, 244, 249),
        ])

        samples = [
            ("standalone_gasket", {u"shape": u"flat", u"d_in": u"100", u"d_out": u"160", u"t_default": u"3"}, 0.0, {"wall_t": 3.0}),
            ("circlip", {u"ring_kind": u"external", u"d_nom": u"30", u"s": u"1.5"}, 0.0, {}),
            ("instrument_boss", {u"D_out": u"34", u"thread_lbl": u"M20"}, 50.0, {"variant": u"straight"}),
            ("instrument_boss", {u"D_out": u"34", u"thread_lbl": u"M20"}, 50.0, {"variant": u"angled45"}),
            ("lifting_lug", {u"q_ton": u"4", u"d_eye": u"50", u"S_thick": u"24"}, 0.0, {"aux_opt1": True}),
            ("saddle_support", {u"D_vessel": u"800"}, 0.0, {"aux_opt1": True}),
            ("seismic_anchor", {u"d": u"16", u"h_ef": u"110", u"d_drill": u"18", u"anchor_kind": u"hst3"}, 140.0, {"aux_opt1": True}),
            ("anchor_plate", {u"B": u"300", u"L": u"300", u"a_x": u"210", u"a_y": u"210", u"d_hole": u"22", u"t_default": u"20"}, 0.0, {"variant": u"4", "wall_t": 20.0}),
            ("skirt_support", {u"D_vessel": u"1200", u"D_ring_out": u"1480", u"d_manhole": u"450"}, 1400.0, {"aux_opt1": True, "aux_opt2": True}),
            ("flange", {u"D": u"215", u"D1": u"180", u"b": u"22", u"h4": u"52", u"Dn": u"108", u"bore": u"100", u"n": u"8", u"d": u"18", u"bolt": u"16"}, 0.0, {"face_id": u"1", "has_pipe_stub": True, "pipe_wall_t": 5.0, "pipe_length": 100.0}),
            ("flange", {u"D": u"215", u"D1": u"180", u"b": u"22", u"h4": u"52", u"Dn": u"108", u"bore": u"100", u"n": u"8", u"d": u"18", u"bolt": u"16"}, 0.0, {"joint_mode": True, "face_id": u"1", "face_2": u"1", "has_gasket": True, "fastener_type": u"stud", "has_washers": True, "has_pipe_stub": True}),
            ("fastener_circle", {}, 0.0, {"ftype": u"stud", "bolt_d": 20.0, "d1_circle": 300.0, "n_count": 8, "clamp_h": 50.0, "length": 120.0}),
        ]

        try:
            with mock.patch.object(Drawing, "SolidBrush", side_effect=_spy_solid_brush):
                for bkey, row, lval, extra in samples:
                    seen_brush_colors[:] = []
                    g = _FakeGraphics()
                    PartPreviewRenderer.render(g, 360, 260, bkey, row, "FEA", lval, extra=extra)
                    leaked = [c for c in seen_brush_colors if c in forbidden]
                    self.assertEqual(leaked, [], "Dark mode white/light brush leak in " + bkey + ": " + repr(leaked))
        finally:
            UITheme.apply("light", "modern")

    def test_9_resize_reflow_and_fkit_non_overlapping_toggles(self):
        tracker = {"forms": [], "tooltips": [], "timers": [], "fonts": [], "dialogs": [], "messages": []}
        orig_font = sys.modules["System.Drawing"].Font
        try:
            wf_mocks = _make_v019_winforms_mocks(tracker)
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks):
                from sp_lib import ui as sp_ui
                form = sp_ui.StandardPartsForm(
                    self.dm, ROOT_DIR, {"ui_style": "modern", "theme": "dark"},
                    is_local_mode=True
                )
                form._on_form_shown(form.form, None)

                # Verify fkit 2x2 toggle layout does not overlap on same row
                fk = form.fkit_ctrl
                coords = [
                    (fk.chk_nut1.Location[0], fk.chk_nut1.Location[1]),
                    (fk.chk_nut2.Location[0], fk.chk_nut2.Location[1]),
                    (fk.chk_w1.Location[0], fk.chk_w1.Location[1]),
                    (fk.chk_w2.Location[0], fk.chk_w2.Location[1]),
                ]
                self.assertEqual(coords[0][1], coords[1][1])
                self.assertEqual(coords[2][1], coords[3][1])
                self.assertNotEqual(coords[0][1], coords[2][1])
                self.assertGreaterEqual(coords[1][0] - coords[0][0], 120)
                self.assertGreaterEqual(coords[3][0] - coords[2][0], 120)

                # Verify _on_form_resize triggers _update_params_label for dynamic reflow
                with mock.patch.object(form, "_update_params_label") as spy_params:
                    form.form.ClientSize = (1120, 680)
                    form.form.Resize.fire(form.form, None)
                    self.assertTrue(spy_params.called)

                form.dispose()
                _pop_ui_modules()
        finally:
            sys.modules["System.Drawing"].Font = orig_font

    def test_10_v0191_clr_safety_stepper_combo_and_writeblock(self):
        # 10a. AST audit: no dynamic private/lowercase attributes on non-self objects in sp_lib/ui*.py
        import glob
        for path in sorted(glob.glob(os.path.join(ROOT_DIR, "sp_lib", "ui*.py"))):
            with open(path, "rb") as f:
                src = f.read().decode("utf-8")
            tree = ast.parse(src, filename=path)
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign):
                    for t in node.targets:
                        if isinstance(t, ast.Attribute) and (t.attr[0].islower() or t.attr.startswith("_")):
                            is_safe = isinstance(t.value, ast.Name) and t.value.id in ("self", "UITheme")
                            self.assertTrue(
                                is_safe,
                                "Dynamic attr forbidden on CLR control in {0}:{1}".format(os.path.basename(path), node.lineno),
                            )

        # 10b. Strict __slots__ WinForms controls (like IronPython CLR) for create_card/update_card_theme/style_flat_combo
        tracker = {"forms": [], "tooltips": [], "timers": [], "fonts": [], "dialogs": [], "messages": []}
        orig_font = sys.modules["System.Drawing"].Font
        try:
            wf_mocks = _make_v019_winforms_mocks(tracker)
            wf = wf_mocks["System.Windows.Forms"]

            class _SlotEvent(object):
                __slots__ = ("handlers",)

                def __init__(self):
                    self.handlers = []

                def __iadd__(self, fn):
                    self.handlers.append(fn)
                    return self

                def __isub__(self, fn):
                    try:
                        self.handlers.remove(fn)
                    except ValueError:
                        pass
                    return self

                def fire(self, sender, args=None):
                    for fn in list(self.handlers):
                        fn(sender, args)

            class _StrictControls(list):
                def Add(self, item):
                    self.append(item)
                    if hasattr(item, "Parent"):
                        item.Parent = self._owner
                    if hasattr(item, "Resize"):
                        item.Resize.fire(item, None)

                def __init__(self, owner):
                    super(_StrictControls, self).__init__()
                    self._owner = owner

            class _StrictPanel(object):
                __slots__ = (
                    "Name", "Location", "Size", "BackColor", "ForeColor", "BorderStyle",
                    "Controls", "Paint", "Resize", "Parent", "Visible", "Enabled",
                    "Width", "Height", "MouseWheel",
                )

                def __init__(self):
                    self.Name = u""
                    self.Location = (0, 0)
                    self.Size = (100, 24)
                    self.Width = 100
                    self.Height = 24
                    self.BackColor = None
                    self.ForeColor = None
                    self.BorderStyle = 0
                    self.Parent = None
                    self.Visible = True
                    self.Enabled = True
                    self.Controls = _StrictControls(self)
                    self.Paint = _SlotEvent()
                    self.Resize = _SlotEvent()
                    self.MouseWheel = _SlotEvent()

                def SuspendLayout(self):
                    pass

                def ResumeLayout(self, *a):
                    pass

                def Invalidate(self):
                    pass

            class _StrictItems(list):
                @property
                def Count(self):
                    return len(self)

            class _StrictCombo(object):
                __slots__ = (
                    "Name", "Location", "Size", "BackColor", "ForeColor", "FlatStyle",
                    "DrawMode", "ItemHeight", "DropDownStyle", "Parent", "Visible",
                    "Enabled", "Focused", "Items", "SelectedIndex", "Font",
                    "DrawItem", "ParentChanged", "Enter", "Leave", "VisibleChanged",
                    "LocationChanged", "SizeChanged", "EnabledChanged",
                )

                def __init__(self):
                    self.Name = u""
                    self.Location = (0, 0)
                    self.Size = (120, 24)
                    self.BackColor = None
                    self.ForeColor = None
                    self.FlatStyle = 0
                    self.DrawMode = 0
                    self.ItemHeight = 18
                    self.DropDownStyle = 2
                    self.Parent = None
                    self.Visible = True
                    self.Enabled = True
                    self.Focused = False
                    self.Font = None
                    self.Items = _StrictItems([u"M16", u"M20"])
                    self.SelectedIndex = 0
                    self.DrawItem = _SlotEvent()
                    self.ParentChanged = _SlotEvent()
                    self.Enter = _SlotEvent()
                    self.Leave = _SlotEvent()
                    self.VisibleChanged = _SlotEvent()
                    self.LocationChanged = _SlotEvent()
                    self.SizeChanged = _SlotEvent()
                    self.EnabledChanged = _SlotEvent()

                def Invalidate(self):
                    pass

            wf.Panel = _StrictPanel
            wf.ComboBox = _StrictCombo
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks):
                from sp_lib import preview as sp_prev
                from sp_lib import ui_widgets as sp_w
                from sp_lib import ui as sp_ui
                import System.Drawing as Drawing

                sp_prev.UITheme.apply("light", "modern")
                root_pnl = wf.Panel()
                card = sp_w.create_card(root_pnl, 0, 0, 300, 120, u"Картка")
                sp_w.update_card_theme(card, inner_w=280)
                self.assertIsNotNone(sp_w._find_child_control(card, sp_w._CARD_TITLE_NAME))
                self.assertIsNotNone(sp_w._find_child_control(card, sp_w._CARD_DIV_NAME))

                # ComboBox styling is idempotent and DrawItem uses INPUT_BG for ComboBoxEdit
                cb = wf.ComboBox()
                sp_w.style_flat_combo(cb)
                sp_w.style_flat_combo(cb)
                self.assertEqual(len(cb.DrawItem.handlers), 1)
                card.Controls.Add(cb)
                sp_w._attach_combo_parent_border(cb)

                seen_bg = []
                orig_sb = Drawing.SolidBrush
                fake_g = types.SimpleNamespace(
                    FillRectangle=lambda *a: None,
                    DrawString=lambda *a: None,
                )
                with mock.patch.object(Drawing, "SolidBrush", side_effect=lambda c: (seen_bg.append(c), orig_sb(c))[1]):
                    draw_args = types.SimpleNamespace(
                        Index=0,
                        Bounds=types.SimpleNamespace(X=0, Y=0, Width=120, Height=22),
                        State=int(wf.DrawItemState.Selected) | int(wf.DrawItemState.ComboBoxEdit),
                        Graphics=fake_g,
                        Font=Drawing.Font("Segoe UI", 9.0),
                    )
                    sp_w._on_flat_combo_draw_item(cb, draw_args)
                self.assertEqual(seen_bg[0], sp_prev.UITheme.INPUT_BG)

                # FlatStepper handles immediate Resize on Controls.Add + commit()
                stepper = sp_w.FlatStepper(card, 10, 40, 120, 10.0, 200.0, decimals=1, inc=5.0)
                stepper.txt.Text = u"75,5"
                stepper.commit()
                self.assertEqual(stepper.Value, 75.5)
                stepper.dispose()

                # _run_sc_write passes SpaceClaim Task delegate (not System.Action) to WriteBlock.ExecuteTask
                called_wb = []

                class _FakeTask(object):
                    def __init__(self, fn):
                        self.fn = fn

                class _FakeWriteBlock(object):
                    @staticmethod
                    def ExecuteTask(name, task_obj):
                        called_wb.append((name, task_obj))
                        task_obj.fn()

                ran = []
                with mock.patch.object(sp_ui, "_resolve_write_block", return_value=(_FakeWriteBlock, _FakeTask)):
                    sp_ui._run_sc_write(lambda: ran.append(True))
                self.assertEqual(len(ran), 1)
                self.assertEqual(len(called_wb), 1)
                self.assertIsInstance(called_wb[0][1], _FakeTask)
                _pop_ui_modules()
        finally:
            sys.modules["System.Drawing"].Font = orig_font

    def test_11_v0191_geometry_and_launcher_cache(self):
        import importlib.util
        import shutil
        import tempfile
        from sp_lib import builders, builders_extra, builders_npp
        from tests.test_wave5_launcher_and_resources import _make_dotnet_io_mock

        # 11a. Detailed rolling bearing calls GeoPrimitives.sphere() and returns rings + balls
        bind_mock_sc_api(builders)
        lf = builders.LocalFrame.world()
        row_brg = {u"code": u"6205", u"d": u"25", u"D": u"52", u"B": u"15", u"r": u"1.0"}
        with mock.patch.object(builders.GeoPrimitives, "sphere", wraps=builders.GeoPrimitives.sphere) as spy_sph:
            built_brg = builders_extra.build_rolling_bearing(lf, row_brg, {"lod": "FEA", "variant": "detailed"})
            self.assertGreaterEqual(spy_sph.call_count, 1)
            self.assertGreaterEqual(len(built_brg), 8)

        # 11b. Seismic anchors HST3 & HDA produce connected single-piece revolved body (no disjoint gap)
        for kind in (u"hst3", u"hda"):
            row_anc = {u"size": u"M16", u"d": u"16", u"h_ef": u"85", u"d_drill": u"18", u"anchor_kind": kind}
            res_anc = builders_npp.build_seismic_anchor(lf, row_anc, {"length": 140.0, "lod": "FEA"})
            self.assertGreaterEqual(len(res_anc), 1)
            for _nm, body in res_anc:
                self.assertFalse(getattr(body, "_disjoint", False), "Disjoint anchor for " + kind)

        # 11c. Launcher SemVer comparison, atomic __init__.py copy order, and full _compute_lib_signature
        tmp_dir = tempfile.mkdtemp(prefix="sp_v0191_launcher_")
        try:
            src_lib = os.path.join(tmp_dir, "src", "sp_lib")
            dst_lib = os.path.join(tmp_dir, "dst", "sp_lib")
            os.makedirs(src_lib)
            with open(os.path.join(src_lib, "__init__.py"), "wb") as f:
                f.write(b'__version__ = "0.19.1"\n')
            with open(os.path.join(src_lib, "core.py"), "wb") as f:
                f.write(b"APP_VERSION = u'0.19.1'\n")
            with open(os.path.join(src_lib, "ui.py"), "wb") as f:
                f.write(b"# ui\n")

            io_mod = _make_dotnet_io_mock()

            class _FakeFileInfo(object):
                def __init__(self, fp):
                    self.Length = os.path.getsize(fp)
                    self.LastWriteTimeUtc = io_mod.File.GetLastWriteTimeUtc(fp)

            io_mod.FileInfo = _FakeFileInfo
            copy_order = []
            orig_copy = io_mod.File.Copy

            def _tracked_copy(s, d, ov=True):
                copy_order.append(os.path.basename(d).lower())
                return orig_copy(s, d, ov)

            io_mod.File.Copy = staticmethod(_tracked_copy)

            launcher_path = os.path.join(ROOT_DIR, "spaceclaim_standard_parts_generator.py")
            with open(launcher_path, "rb") as f:
                launcher_src = f.read().decode("utf-8")
            diag_mod = types.ModuleType("System.Diagnostics")

            class _FakeDirFileInfo(object):
                def __init__(self, fp):
                    self.Name = os.path.basename(fp)
                    self.Length = os.path.getsize(fp)
                    self.LastWriteTimeUtc = io_mod.File.GetLastWriteTimeUtc(fp)

            class _FakeDirectoryInfo(object):
                def __init__(self, path):
                    self._path = path

                def GetFiles(self, pattern, opt):
                    return [
                        _FakeDirFileInfo(os.path.join(self._path, fn))
                        for fn in os.listdir(self._path)
                        if fn.endswith(".py")
                    ]

            io_mod.DirectoryInfo = _FakeDirectoryInfo

            class _FakeSW(object):
                ElapsedMilliseconds = 0

                def Start(self):
                    pass

            diag_mod.Stopwatch = _FakeSW
            text_mod = types.ModuleType("System.Text")
            text_mod.Encoding = type("Enc", (), {"UTF8": "utf-8"})

            # Execute launcher module with `_launch()` stubbed out so helpers are bound cleanly
            patched_src = launcher_src.replace("    _launch()\n", "    pass\n")
            ns = {
                "__file__": launcher_path,
                "__name__": "launcher_test",
            }
            orig_sys_io = getattr(sys.modules["System"], "IO", None)
            with mock.patch.dict(sys.modules, {
                "System.IO": io_mod,
                "System.Diagnostics": diag_mod,
                "System.Text": text_mod,
            }):
                sys.modules["System"].IO = io_mod
                try:
                    exec(compile(patched_src, launcher_path, "exec"), ns)
                finally:
                    if orig_sys_io is not None:
                        sys.modules["System"].IO = orig_sys_io

            self.assertEqual(ns["LAUNCHER_VERSION"], self.core.APP_VERSION)

            # Full signature detects rollback of a single file to an older mtime
            src_root = os.path.dirname(src_lib)
            sig1 = ns["_compute_lib_signature"](src_root)
            ui_src = os.path.join(src_lib, "ui.py")
            st = os.stat(ui_src)
            os.utime(ui_src, (st.st_atime - 600, st.st_mtime - 600))
            sig2 = ns["_compute_lib_signature"](src_root)
            self.assertNotEqual(sig1, sig2)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
