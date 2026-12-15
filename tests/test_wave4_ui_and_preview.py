# -*- coding: utf-8 -*-
"""
Регресійні тести Хвилі 4: UI-валідація, форматування параметрів, def_len,
High-DPI/плейсхолдер, збереження стану, 2D-прев'ю та межі контролів (C2/C3 UI, H9-H13, M9).
"""

import os
import sys
import types
import unittest
from unittest import mock

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from tests.mock_sc_env import install_mock_clr, bind_mock_sc_api, _FakeGraphics  # noqa: E402


def _make_winforms_mocks():
    """Створює легкі WinForms-моки для перевірки контролерів та StandardPartsForm."""
    class _FakeControl(object):
        def __init__(self, *args, **kwargs):
            self.Controls = _FakeControlCollection()
            self.Text = u""
            self.Name = u""
            self.Tag = None
            self.Visible = True
            self.Enabled = True
            self.Checked = False
            self.Location = (0, 0)
            self.Size = (100, 24)
            self.Font = None
            self.ForeColor = None
            self.BackColor = None
            self.Cursor = None
            self.FlatStyle = 0
            self.FlatAppearance = types.SimpleNamespace(
                BorderSize=1, BorderColor=None, MouseOverBackColor=None
            )
            self.Padding = 0
            self.Margin = 0
            self.TextAlign = 0
            self.AutoSize = False
            self.AutoEllipsis = False
            self.BorderStyle = 0
            self.IsHandleCreated = False
            self.Height = 546
            self.Width = 868
            self.Top = 0
            self.ClientSize = types.SimpleNamespace(Width=868, Height=546)
            self.CurrentAutoScaleDimensions = types.SimpleNamespace(Width=96.0, Height=96.0)
            self.AutoScaleDimensions = None
            self.AutoScaleMode = None
            self.Minimum = 0.0
            self.Maximum = 1000.0
            self.DecimalPlaces = 1
            self.Increment = 1.0
            self._value = 0.0
            self.Items = _FakeComboItems()
            self.SelectedIndex = -1
            self.DropDownStyle = 0
            self.DropDownWidth = 100
            self.Focused = False
            self.ItemHeight = 38
            self.DrawMode = 0
            self.IntegralHeight = False
            self.FlowDirection = 0
            self.WrapContents = False
            self.AutoScroll = False
            self.AutoScrollPosition = (0, 0)
            self.AutoScrollMinSize = (0, 0)
            self.AcceptButton = None
            self.CancelButton = None
            self.KeyPreview = False
            self.FormBorderStyle = 0
            self.MaximizeBox = False
            self.MinimizeBox = False
            self.StartPosition = 0
            self.Click = _EventSlot()
            self.Paint = _EventSlot()
            self.Shown = _EventSlot()
            self.KeyDown = _EventSlot()
            self.FormClosing = _EventSlot()
            self.SelectedIndexChanged = _EventSlot()
            self.ValueChanged = _EventSlot()
            self.CheckedChanged = _EventSlot()
            self.TextChanged = _EventSlot()
            self.Enter = _EventSlot()
            self.Leave = _EventSlot()
            self.Tick = _EventSlot()
            self.DrawItem = _EventSlot()
            self.MouseClick = _EventSlot()
            self.MouseMove = _EventSlot()

        @property
        def Value(self):
            return self._value

        @Value.setter
        def Value(self, v):
            self._value = float(v)

        @property
        def SelectedItem(self):
            if 0 <= self.SelectedIndex < len(self.Items):
                return self.Items[self.SelectedIndex]
            return None

        def SuspendLayout(self):
            pass

        def ResumeLayout(self, *a):
            pass

        def PerformLayout(self):
            pass

        def BeginUpdate(self):
            pass

        def EndUpdate(self):
            pass

        def Invalidate(self):
            pass

        def BringToFront(self):
            pass

        def Focus(self):
            pass

        def SelectAll(self):
            pass

        def Stop(self):
            pass

        def Start(self):
            pass

        def SetToolTip(self, ctrl, txt):
            pass

        def CreateGraphics(self):
            return types.SimpleNamespace(DpiX=96.0, DpiY=96.0, Dispose=lambda: None)

    class _EventSlot(object):
        def __iadd__(self, fn):
            return self

    class _FakeControlCollection(list):
        def Add(self, item):
            self.append(item)

        def Clear(self):
            del self[:]

    class _FakeComboItems(list):
        @property
        def Count(self):
            return len(self)

        def Clear(self):
            del self[:]

        def Add(self, item):
            self.append(item)

        def AddRange(self, items):
            self.extend(list(items))

    wf = types.ModuleType("System.Windows.Forms")
    for cls_name in (
        "Form", "Panel", "FlowLayoutPanel", "Label", "Button", "ComboBox",
        "CheckBox", "NumericUpDown", "TextBox", "ListBox", "PictureBox",
        "ToolTip", "Timer",
    ):
        setattr(wf, cls_name, _FakeControl)

    wf.Padding = lambda *a: a
    wf.BorderStyle = type("BS", (), {"None": 0, "FixedSingle": 1})
    wf.FlatStyle = type("FS", (), {"Flat": 0, "System": 1})
    wf.ComboBoxStyle = type("CBS", (), {"DropDownList": 2})
    wf.FlowDirection = type("FD", (), {"LeftToRight": 0})
    wf.DrawMode = type("DM", (), {"OwnerDrawFixed": 1})
    wf.AutoScaleMode = type("ASM", (), {"Dpi": 2})
    wf.FormBorderStyle = type("FBS", (), {"FixedDialog": 3})
    wf.FormStartPosition = type("FSP", (), {"CenterScreen": 1})
    wf.Cursors = type("Cur", (), {"Hand": 1, "IBeam": 2, "WaitCursor": 3})
    wf.Keys = type("Keys", (), {"F": 70, "Escape": 27, "Down": 40, "Up": 38, "Enter": 13})
    wf.SystemInformation = type("SI", (), {"VerticalScrollBarWidth": 17})
    wf.Screen = type("Scr", (), {
        "FromControl": staticmethod(lambda c: types.SimpleNamespace(
            WorkingArea=types.SimpleNamespace(Top=0, Bottom=1040, Width=1920, Height=1040)
        ))
    })
    wf.TextRenderer = type("TR", (), {
        "MeasureText": staticmethod(lambda txt, font: types.SimpleNamespace(Width=len(str(txt)) * 6, Height=14))
    })

    win_mod = types.ModuleType("System.Windows")
    win_mod.Forms = wf

    draw_mod = sys.modules["System.Drawing"]
    draw_mod.SizeF = lambda w, h: types.SimpleNamespace(Width=float(w), Height=float(h))
    draw_mod.ContentAlignment = type("CA", (), {"MiddleCenter": 32, "MiddleRight": 64})
    draw_mod.RectangleF = lambda x, y, w, h: (float(x), float(y), float(w), float(h))

    sys_mod = sys.modules["System"]
    io_mod = types.ModuleType("System.IO")
    io_mod.Path = type("Path", (), {"Combine": staticmethod(lambda a, b: os.path.join(a, b))})
    io_mod.File = type("File", (), {"Exists": staticmethod(lambda p: os.path.isfile(p))})
    io_mod.Directory = type("Dir", (), {"Exists": staticmethod(lambda p: os.path.isdir(p))})

    return {
        "System.Windows": win_mod,
        "System.Windows.Forms": wf,
        "System.IO": io_mod,
    }


class TestWave4UIAndPreview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disposables = install_mock_clr()
        from sp_lib import core, data, builders, builders_extra, preview, preview_extra
        bind_mock_sc_api(builders)
        cls.core = core
        cls.data = data
        cls.builders = builders
        cls.builders_extra = builders_extra
        cls.preview = preview
        cls.preview_extra = preview_extra
        cls.dm = data.DataManager(ROOT_DIR)

    def _find_std_and_rows(self, builder_key, std_id=None):
        for cat in self.dm.catalog["categories"]:
            for std in cat["standards"]:
                if std["builder"] == builder_key and (std_id is None or std["id"] == std_id):
                    rows, err = self.dm.load_standard_rows(std)
                    self.assertIsNone(err)
                    return std, rows
        raise AssertionError("Not found: " + builder_key)

    def test_c2_c3_validation_bounds(self):
        _, head_rows = self._find_std_and_rows("elliptical_head")
        ok, err = self.core.validate_standard_part_params("elliptical_head", head_rows[0], {"wall_t": 0.5})
        self.assertFalse(ok)
        self.assertIn(u"≥ 2", err)
        ok_min, _ = self.core.validate_standard_part_params("elliptical_head", head_rows[0], {"wall_t": 2.0})
        self.assertTrue(ok_min)

        _, g_rows = self._find_std_and_rows("standalone_gasket", "snp-gost-r-52376")
        ok_snp, err_snp = self.core.validate_standard_part_params("standalone_gasket", g_rows[0], {"wall_t": 0.5})
        self.assertFalse(ok_snp)
        self.assertIn(u"СНП", err_snp)
        ok_snp_2, _ = self.core.validate_standard_part_params("standalone_gasket", g_rows[0], {"wall_t": 2.0})
        self.assertTrue(ok_snp_2)

        for sid in ("gost-24379-1-t1", "gost-24379-1-t2", "gost-24379-1-t5"):
            _, a_rows = self._find_std_and_rows("anchor_bolt", sid)
            for r in a_rows:
                ok_bad, _ = self.core.validate_standard_part_params("anchor_bolt", r, {"length": 5.0})
                self.assertFalse(ok_bad, sid + " " + r["size"])
                ok_def, _ = self.core.validate_standard_part_params(
                    "anchor_bolt", r, {"length": float(r["def_len"])}
                )
                self.assertTrue(ok_def, sid + " " + r["size"])

        # Anchor plate stays strictly below Z = 0 even if small length passed
        _, plate_rows = self._find_std_and_rows("anchor_bolt", "gost-24379-1-t2")
        built = self.builders_extra.build_anchor_bolt(
            self.builders.LocalFrame.world(), plate_rows[-1], {"lod": "FEA", "length": 5.0, "aux_opt1": False}
        )
        plate_body = built[1][1]
        self.assertLess(plate_body.bbox_mm[5], 0.0)

    def test_h9_ukrainian_formatting_all_new_builders(self):
        wf_mocks = _make_winforms_mocks()
        with mock.patch.dict(sys.modules, wf_mocks):
            from sp_lib import ui as sp_ui
            raw_leaks = (
                "bolt_type", "load_kn", "D_vessel", "d_mid1", "d_mid2", "ring_kind",
                "t_bore", "def_len", "d_eff", "tip =", "q_ton", "S_thick", "L_out",
                "s_base", "s_rib", "s_pad", "d_bolt", "n_bolts", "wash_dout", "wash_t",
                "nut_s", "nut_m", "hook_r", "hook_tail", "plate_b", "plate_t",
            )
            builders_to_check = (
                "standalone_gasket", "anchor_bolt", "flange_bolt", "flange_nut",
                "cap_nut", "lock_nut", "countersunk_screw", "set_screw",
                "parallel_key", "dowel_pin", "circlip", "rolling_bearing",
                "instrument_boss", "pipe_clamp", "lifting_lug", "vessel_lug", "saddle_support",
            )
            for bkey in builders_to_check:
                std_meta, rows = self._find_std_and_rows(bkey)
                row = rows[len(rows) // 2]
                opts = {"length": 120.0, "wall_t": 5.5, "variant": "A", "aux_opt1": True}
                txt = sp_ui.format_standard_part_params(
                    bkey, std_meta, row, opts, lambda toks: u"  •  ".join(toks),
                    headers=self.dm.get_standard_headers(std_meta),
                )
                for leak in raw_leaks:
                    self.assertNotIn(leak, txt, "Leak '{0}' in {1}: {2}".format(leak, bkey, txt))
                if bkey in ("cap_nut", "lock_nut"):
                    self.assertEqual(txt.count(u"h ="), 0, "Unexpected 'h =' in {0}: {1}".format(bkey, txt))
                    self.assertIn(u"H =", txt)
                if bkey == "circlip":
                    self.assertIn(u"товщ. s =", txt)
                    self.assertNotIn(u"S =", txt)
                if bkey == "standalone_gasket":
                    self.assertIn(u"t = 5,5", txt)

    def test_h10_effective_length_and_group_name_sync(self):
        std_key, key_rows = self._find_std_and_rows("parallel_key")
        big_key = key_rows[-1]  # b=50, h=28
        built_k = self.builders_extra.build_parallel_key(
            self.builders.LocalFrame.world(), big_key, {"length": 45.0, "variant": "A"}
        )
        gname_k = self.core.make_part_group_name("parallel_key", std_key, big_key, {"length": 45.0, "variant": "A"})
        self.assertIn(u"50x28x54", built_k[0][0])
        self.assertIn(u"50x28x54", gname_k)

        std_cs, cs_rows = self._find_std_and_rows("countersunk_screw")
        big_cs = cs_rows[-1]
        built_cs = self.builders_extra.build_countersunk_screw(
            self.builders.LocalFrame.world(), big_cs, {"length": 5.0}
        )
        gname_cs = self.core.make_part_group_name("countersunk_screw", std_cs, big_cs, {"length": 5.0})
        self.assertEqual(built_cs[0][0].split(u"x")[-1], gname_cs.split(u"_")[2].split(u"x")[-1])

        std_boss, boss_rows = self._find_std_and_rows("instrument_boss")
        r_boss = boss_rows[-1]
        built_b = self.builders_extra.build_instrument_boss(
            self.builders.LocalFrame.world(), r_boss, {"length": 40.0, "variant": "angled45"}
        )
        gname_b = self.core.make_part_group_name(
            "instrument_boss", std_boss, r_boss, {"length": 40.0, "variant": "angled45"}
        )
        self.assertIn(u"L90", built_b[0][0])
        self.assertIn(u"L90", gname_b)

    def test_h11_h12_m9_ui_dpi_state_isolation_and_bounds(self):
        wf_mocks = _make_winforms_mocks()
        with mock.patch.dict(sys.modules, wf_mocks):
            from sp_lib import ui as sp_ui
            from sp_lib import ui_flange_joint, ui_search

            # H11: placeholder fits 242px and keeps (Ctrl+F); layout scales with DPI
            sbar = ui_search.SearchBarController(
                wf_mocks["System.Windows.Forms"].Form(),
                wf_mocks["System.Windows.Forms"].Panel(),
                self.dm, lambda: {}, lambda e: None, None, None
            )
            self.assertIn(u"(Ctrl+F)", sbar.lbl_placeholder.Text)
            self.assertLessEqual(len(sbar.lbl_placeholder.Text) * 6, 242)
            sbar.layout(1302, 1.5, 1.5)
            self.assertEqual(sbar.pnl_box.Size, (414, 42))

            # H12 & M9 in FlangeJointController
            fj = ui_flange_joint.FlangeJointController(
                wf_mocks["System.Windows.Forms"].Form(), 16, 316,
                {"joint_len_auto": False, "joint_fastener_len": 145.0},
                wf_mocks["System.Windows.Forms"].ToolTip(),
                lambda **kw: None, lambda en: None
            )
            self.assertGreaterEqual(float(fj.num_g_din.Maximum), 5000.0)
            self.assertGreaterEqual(float(fj.num_g_dout.Maximum), 5000.0)
            self.assertEqual(float(fj.num_fast_len.Value), 145.0)
            fj_state = fj.collect_state()
            self.assertEqual(fj_state["joint_fastener_len"], 145.0)

            # StandardPartsForm: M9 num_length min=3, H10 def_len, H12 isolation & state
            form = sp_ui.StandardPartsForm(self.dm, ROOT_DIR, {}, is_local_mode=True)
            self.assertEqual(form.form.AutoScaleMode, wf_mocks["System.Windows.Forms"].AutoScaleMode.Dpi)
            self.assertLessEqual(float(form.num_length.Minimum), 3.0)

            form._refresh_from_data_manager(restore_state=False)
            form._is_loading = False

            # Switch to anchor_bolt, uncheck aux1, then switch to saddle_support -> aux1 must be True
            std_a, rows_a = self._find_std_and_rows("anchor_bolt", "gost-24379-1-t1")
            form.current_standards = [std_a]
            form.cb_standard.SelectedIndex = 0
            form._load_standard_sizes(0, restore_state=False)
            self.assertEqual(float(form.num_length.Value), float(rows_a[0]["def_len"]))
            form.chk_aux1.Checked = False
            form._on_fitting_param_changed(None, None)

            std_s, _ = self._find_std_and_rows("saddle_support")
            form.current_standards = [std_s]
            form.cb_standard.SelectedIndex = 0
            form._load_standard_sizes(0, restore_state=False)
            self.assertTrue(form.chk_aux1.Checked)

            st = form._collect_state()
            for key in ("wall_t", "wall_t1", "variant", "aux_opt1", "aux_opt2", "builder_variants", "builder_aux"):
                self.assertIn(key, st)

    def test_h13_2d_previews_match_3d_variants(self):
        # 1. flange_bolt L spans shank only (x_sh..x_end), not x_start..x_end
        _, fb_rows = self._find_std_and_rows("flange_bolt")
        g_fb = _FakeGraphics()
        self.preview.PartPreviewRenderer.render(g_fb, 284, 192, "flange_bolt", fb_rows[0], "FEA", 50.0, {})
        avail_w = 284.0 - 54.0 - 52.0
        k_px = max(30.0, min(46.0, avail_w * 0.19))
        fl_px = max(8.0, k_px * 0.26)
        x_sh_expected = 54.0 + k_px + fl_px
        x_end_expected = 284.0 - 52.0
        h_dims = [c for c in g_fb.calls if c[0] == "DrawLine" and abs(c[2] - c[4]) < 0.1 and c[2] < 60.0]
        self.assertTrue(any(abs(c[1] - x_sh_expected) < 0.5 and abs(c[3] - x_end_expected) < 0.5 for c in h_dims))
        self.assertIn(u"L=50", g_fb.drawn_strings)

        # 2. eccentric_reducer variants produce distinct labels
        _, er_rows = self._find_std_and_rows("eccentric_reducer")
        labels = set()
        for var in ("bottom", "top", "right", "left"):
            g = _FakeGraphics()
            self.preview.PartPreviewRenderer.render(g, 284, 192, "eccentric_reducer", er_rows[0], "FEA", 0.0, {"variant": var})
            labels.update(s for s in g.drawn_strings if s.startswith(u"Вид "))
        self.assertEqual(len(labels), 4)

        # 3. set_screw DIN 916 cup draws 7-point crater polygon
        _, ss_rows = self._find_std_and_rows("set_screw", "din-916")
        g_cup = _FakeGraphics()
        self.preview.PartPreviewRenderer.render(g_cup, 284, 192, "set_screw", ss_rows[0], "FEA", 16.0, {})
        self.assertIn(("DrawPolygon", 7), g_cup.calls)
        self.assertTrue(any(u"кратерний" in s for s in g_cup.drawn_strings))

        # 4. parallel_key A vs B
        _, pk_rows = self._find_std_and_rows("parallel_key")
        g_ka, g_kb = _FakeGraphics(), _FakeGraphics()
        self.preview.PartPreviewRenderer.render(g_ka, 284, 192, "parallel_key", pk_rows[0], "FEA", 45.0, {"variant": "A"})
        self.preview.PartPreviewRenderer.render(g_kb, 284, 192, "parallel_key", pk_rows[0], "FEA", 45.0, {"variant": "B"})
        self.assertTrue(any(c[0] == "DrawPolygon" for c in g_ka.calls))
        self.assertFalse(any(c[0] == "DrawPolygon" for c in g_kb.calls))

        # 5. circlip external vs internal
        _, c_ext = self._find_std_and_rows("circlip", "gost-13942-86")
        _, c_int = self._find_std_and_rows("circlip", "gost-13943-86")
        g_ce, g_ci = _FakeGraphics(), _FakeGraphics()
        self.preview.PartPreviewRenderer.render(g_ce, 284, 192, "circlip", c_ext[0], "FEA", 0.0, {})
        self.preview.PartPreviewRenderer.render(g_ci, 284, 192, "circlip", c_int[0], "FEA", 0.0, {})
        self.assertTrue(any(u"(зовн.)" in s for s in g_ce.drawn_strings))
        self.assertTrue(any(u"(внутр.)" in s for s in g_ci.drawn_strings))

        # 6. instrument_boss straight vs angled45
        _, b_rows = self._find_std_and_rows("instrument_boss")
        g_bs, g_ba = _FakeGraphics(), _FakeGraphics()
        self.preview.PartPreviewRenderer.render(g_bs, 284, 192, "instrument_boss", b_rows[0], "FEA", 70.0, {"variant": "straight"})
        self.preview.PartPreviewRenderer.render(g_ba, 284, 192, "instrument_boss", b_rows[0], "FEA", 90.0, {"variant": "angled45"})
        self.assertTrue(any(u"90°" in s for s in g_bs.drawn_strings))
        self.assertTrue(any(u"45°" in s for s in g_ba.drawn_strings))
        self.assertTrue(any(c[0] == "DrawPolygon" for c in g_ba.calls))

        # 7. pipe_clamp & saddle_support react to aux_opt1
        _, pc_rows = self._find_std_and_rows("pipe_clamp")
        g_p1, g_p0 = _FakeGraphics(), _FakeGraphics()
        self.preview.PartPreviewRenderer.render(g_p1, 284, 192, "pipe_clamp", pc_rows[0], "FEA", 0.0, {"aux_opt1": True})
        self.preview.PartPreviewRenderer.render(g_p0, 284, 192, "pipe_clamp", pc_rows[0], "FEA", 0.0, {"aux_opt1": False})
        self.assertGreater(len(g_p1.calls), len(g_p0.calls))

        _, sd_rows = self._find_std_and_rows("saddle_support")
        g_s1, g_s0 = _FakeGraphics(), _FakeGraphics()
        self.preview.PartPreviewRenderer.render(g_s1, 284, 192, "saddle_support", sd_rows[0], "FEA", 0.0, {"aux_opt1": True})
        self.preview.PartPreviewRenderer.render(g_s0, 284, 192, "saddle_support", sd_rows[0], "FEA", 0.0, {"aux_opt1": False})
        self.assertTrue(any(c[0] == "DrawPolygon" for c in g_s1.calls))
        self.assertFalse(any(c[0] == "DrawPolygon" for c in g_s0.calls))


if __name__ == "__main__":
    unittest.main()
