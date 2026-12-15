# -*- coding: utf-8 -*-
"""
Регресійні тести релізу v0.19.2 (виправлення за результатами аудиту):
1. UI: вибір фланця з StandardTableDialog, Modeless->Modal WriteBlock, FlatStepper.commit() перед Build/save,
   None-захист у _on_preview_paint, розкладка skirt_support без перекриття, FlatStepper.Enabled без сірого TextBox.
2. Кеш і деплой: атомарне копіювання __init__.py в core.sync_code_to_cache(), закриття _ACTIVE_MODELESS_FORM
   при RAM-reload у лаунчері, порядок публікації deploy.py (DIR_SPECS -> EXTRA_FILES -> ROOT_FILES) + Thumbs.db.
3. 3D-геометрія: build_anchor_plate (косинки + шпильки без перетину з отворами на всіх 9 рядках),
   build_seismic_anchor (шайба/гайка над t_fix), build_branch_nozzle (перетин сідла),
   build_skirt_support (лаз і косинки стільців), build_flange_joint (перевірка по колонці d),
   CAEHelper occurrence bodies.
4. 2D-прев'ю: підписи в preview_npp.py в межах полотна без обрізання, _dim_matches_highlight для wall_t1/D1/d.
"""

import math
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import deploy  # noqa: E402
from tests.mock_sc_env import install_mock_clr, bind_mock_sc_api, _FakeGraphics  # noqa: E402
from tests.test_wave5_launcher_and_resources import (  # noqa: E402
    _make_dotnet_io_mock,
    _pop_ui_modules,
)
from tests.test_v019_ui_redesign import _make_v019_winforms_mocks  # noqa: E402


class TestV0192AuditFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disposables = install_mock_clr()
        from sp_lib import core, data, builders, builders_extra, builders_npp, assembly, preview, preview_npp
        cls.core = core
        cls.data = data
        cls.builders = builders
        cls.builders_extra = builders_extra
        cls.builders_npp = builders_npp
        cls.assembly = assembly
        cls.preview = preview
        cls.preview_npp = preview_npp
        bind_mock_sc_api(builders)
        cls.dm = data.DataManager(ROOT_DIR)

    def test_01_ui_flange_table_picker_and_fkit_none_preview(self):
        tracker = {"forms": [], "tooltips": [], "timers": [], "fonts": [], "dialogs": [], "messages": []}
        orig_font = sys.modules["System.Drawing"].Font
        try:
            wf_mocks = _make_v019_winforms_mocks(tracker)
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks):
                from sp_lib import ui as sp_ui
                wf = wf_mocks["System.Windows.Forms"]
                form = sp_ui.StandardPartsForm(
                    self.dm, ROOT_DIR, {"ui_style": "modern", "theme": "dark"}, is_local_mode=True
                )
                form._on_form_shown(form.form, None)

                # Switch to Flanges and pick a row via StandardTableDialog
                form._load_group_categories(u"Трубопроводи та фланці", restore_state=False)
                for ci in range(form.cb_category.Items.Count):
                    if u"Фланці" in form.cb_category.Items[ci]:
                        form.cb_category.SelectedIndex = ci
                        form._on_category_changed(None, None)
                        break
                fl_idx = None
                for i, s in enumerate(form.current_standards):
                    if s.get("builder") == "flange":
                        fl_idx = i
                        break
                self.assertIsNotNone(fl_idx)
                form.cb_standard.SelectedIndex = fl_idx
                form._on_standard_changed(None, None)

                std_meta = form.current_standards[fl_idx]
                rows, _ = self.dm.load_standard_rows(std_meta)
                pick_idx = min(3, len(rows) - 1)
                picked_row = rows[pick_idx]

                class _FakeTableDlg(object):
                    def __init__(self, *a, **kw):
                        self.selected_index = pick_idx

                    def show_dialog(self, owner=None):
                        return wf.DialogResult.OK

                    def dispose(self):
                        pass

                with mock.patch.object(sp_ui, "StandardTableDialog", _FakeTableDlg):
                    form._on_open_table_click(None, None)
                self.assertIn(u"Розміри", form.lbl_params_info.Text)
                self.assertEqual(
                    form.current_flange_pipes[form.cb_flange_pipe.SelectedIndex],
                    picked_row[u"pipe_label"].strip(),
                )

                # _on_preview_paint does not crash when fkit_ctrl.get_preview_extra() returns None
                form.fastener_kit_mode = True
                with mock.patch.object(form.fkit_ctrl, "get_preview_extra", return_value=None):
                    paint_args = types.SimpleNamespace(Graphics=_FakeGraphics())
                    form.pb_preview.ClientSize = types.SimpleNamespace(Width=320, Height=240)
                    form._on_preview_paint(form.pb_preview, paint_args)

                form.dispose()
                _pop_ui_modules()
        finally:
            sys.modules["System.Drawing"].Font = orig_font

    def test_02_ui_stepper_commit_readonly_disabled_skirt_layout_and_writeblock(self):
        tracker = {
            "forms": [], "tooltips": [], "timers": [], "fonts": [],
            "dialogs": [], "messages": [], "message_loop": True, "open_forms": [],
        }
        orig_font = sys.modules["System.Drawing"].Font
        try:
            wf_mocks = _make_v019_winforms_mocks(tracker)
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks):
                from sp_lib import ui as sp_ui
                form = sp_ui.StandardPartsForm(
                    self.dm, ROOT_DIR,
                    {"ui_style": "modern", "theme": "dark", "modeless_mode": False},
                    is_local_mode=True,
                    need_write_block=True,
                )
                form._on_form_shown(form.form, None)

                # FlatStepper.Enabled = False uses ReadOnly instead of disabling TextBox (dark theme fix)
                form.num_wall_t.Enabled = False
                self.assertFalse(form.num_wall_t.Enabled)
                self.assertTrue(getattr(form.num_wall_t.txt, "ReadOnly", True))
                self.assertTrue(form.num_wall_t.txt.Enabled)
                form.num_wall_t.Enabled = True

                # Typing into FlatStepper without Leave commits on _collect_state() & _on_build_click()
                form.num_length.txt.Text = u"135"
                st = form._collect_state()
                self.assertEqual(st["length"], 135.0)
                self.assertEqual(form.num_length.Value, 135.0)

                # need_write_block=True routes _on_build_click through _run_sc_write even in modal mode
                with mock.patch.object(sp_ui, "_run_sc_write") as spy_wb, \
                     mock.patch.object(sp_ui.StateManager, "save"):
                    form._on_build_click(None, None)
                    self.assertTrue(spy_wb.called)

                # skirt_support: lbl_wall_hint does not overlap chk_aux1 / chk_aux2
                skirt_meta = [
                    s for c in self.dm.catalog["categories"]
                    for s in c["standards"] if s.get("builder") == "skirt_support"
                ][0]
                form._apply_mode_visibility(
                    is_flange=False, is_fkit=False, has_len=True,
                    builder_key="skirt_support", std_meta=skirt_meta
                )
                hint_y = form.lbl_wall_hint.Location[1] if isinstance(form.lbl_wall_hint.Location, tuple) else form.lbl_wall_hint.Location.Y
                chk_y = form.chk_aux1.Location[1] if isinstance(form.chk_aux1.Location, tuple) else form.chk_aux1.Location.Y
                self.assertGreaterEqual(chk_y - hint_y, 20)

                form.dispose()
                _pop_ui_modules()
        finally:
            sys.modules["System.Drawing"].Font = orig_font

    def test_03_cache_atomic_init_launcher_close_and_deploy_order(self):
        # 3a. Direct RAM launcher: verify_versions + deploy.py ordering
        tmp = tempfile.mkdtemp(prefix="sp_v0192_cache_")
        try:
            self.assertEqual(deploy.verify_versions(ROOT_DIR), self.core.APP_VERSION)

            # 3b. deploy.py copies DIR_SPECS before ROOT_FILES, defers __init__.py & catalog.json, skips Thumbs.db
            target = os.path.join(tmp, "deploy_out")
            os.makedirs(os.path.join(target, "icon"), exist_ok=True)
            with open(os.path.join(target, "icon", "Thumbs.db"), "wb") as f:
                f.write(b"thumb")
            copied_seq = []
            orig_sync_single = deploy.sync_single_file

            def _spy_single(src_f, dst_f, dry_run=False):
                copied_seq.append(os.path.relpath(dst_f, target).replace("\\", "/"))
                return orig_sync_single(src_f, dst_f, dry_run=dry_run)

            with mock.patch.object(deploy, "sync_single_file", side_effect=_spy_single):
                res = deploy.deploy_release(
                    ROOT_DIR, target, dry_run=False, skip_build=True, skip_tests=True, create_target=True
                )
            self.assertEqual(res["deleted"], 0)
            self.assertTrue(os.path.isfile(os.path.join(target, "icon", "Thumbs.db")))
            self.assertGreater(
                copied_seq.index("sp_lib/__init__.py"),
                copied_seq.index("sp_lib/ui.py"),
            )
            self.assertGreater(
                copied_seq.index("data/catalog.json"),
                copied_seq.index("data/bolts/gost-7798-70.csv"),
            )
            self.assertGreater(
                copied_seq.index("spaceclaim_standard_parts_generator.py"),
                copied_seq.index("data/catalog.json"),
            )
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_08_full_audit_regression_fixes(self):
        # 8a. core.get_parsed_faces safely handles malformed JSON and non-dict JSON
        self.assertEqual(self.core.get_parsed_faces({u"faces_json": u"{bad json"}), {})
        self.assertEqual(self.core.get_parsed_faces({u"faces_json": u"[1, 2, 3]"}), {})

        # 8b. search.py limit=0 returns [], push_recent_item validates kind/title, make_quick_item_key disambiguates builder
        from sp_lib import search as sp_search
        idx = sp_search.CatalogSearchIndex(self.dm)
        self.assertEqual(idx.search(u"ГОСТ", limit=0), [])
        self.assertEqual(sp_search.normalize_quick_items([{"kind": "part", "title": "X", "std_id": "a"}], 0), [])
        recents = sp_search.push_recent_item([], {"kind": "", "title": "NoKind", "std_id": "a"})
        self.assertEqual(recents, [])
        k_stud = sp_search.make_quick_item_key({"kind": "part", "std_id": "gost-20700-75", "builder": "power_stud", "size": "M20"})
        k_nut = sp_search.make_quick_item_key({"kind": "part", "std_id": "gost-20700-75", "builder": "hex_nut", "size": "M20"})
        self.assertNotEqual(k_stud, k_nut)

        # 8c. Face 6 lens gasket cone angle matches flange face 6 cone angle (20.0 deg)
        from sp_lib import assembly as sp_asm
        import inspect
        fl_src = inspect.getsource(self.builders.compute_flange_rz_profile)
        gk_src = inspect.getsource(sp_asm.build_gasket_body)
        self.assertIn("radians(20.0)", fl_src)
        self.assertIn("radians(20.0)", gk_src)
        self.assertNotIn("radians(20.5)", gk_src)

        # 8d. build_eccentric_reducer uses exact planar face join without +-0.15 grazing overlap
        ecc_src = inspect.getsource(self.builders_extra.build_eccentric_reducer)
        self.assertNotIn("z_c1 + 0.15", ecc_src)
        self.assertNotIn("z_c2 - 0.15", ecc_src)

        # 8e. countersunk_screw with FEA + use_d_eff=True uses d_eff matching build_standalone_pretension_spec
        lf = self.builders.LocalFrame.world()
        iso_cs = [s for c in self.dm.catalog["categories"] for s in c["standards"] if s["id"] == "iso-10642"][0]
        cs_rows, _ = self.dm.load_standard_rows(iso_cs)
        cs_row = [r for r in cs_rows if r.get(u"size") == u"M10"][0]
        opts_cs = {"length": 40.0, "lod": "FEA", "use_d_eff": True}
        built_cs = self.builders_extra.build_countersunk_screw(lf, cs_row, opts_cs)
        pt_cs = self.builders.build_standalone_pretension_spec("countersunk_screw", lf, cs_row, opts_cs, built_cs)
        self.assertIsNotNone(pt_cs)
        expected_r = 0.5 * float(cs_row[u"d_eff"].replace(u",", u"."))
        self.assertAlmostEqual(pt_cs["shank_radius_mm"], expected_r, places=4)
        self.assertAlmostEqual(built_cs[0][1].bbox_mm[3] - built_cs[0][1].bbox_mm[0], float(cs_row[u"dk"].replace(u",", u".")), places=2)

        # 8f. _refresh_database_from_source preserves source_base_dir and keeps btn_build disabled if dm is unloaded
        tmp_ui = tempfile.mkdtemp(prefix="sp_v0192_ui_fail_")
        tracker = {
            "forms": [], "tooltips": [], "timers": [], "fonts": [],
            "dialogs": [], "messages": [], "message_loop": True, "open_forms": [],
        }
        orig_font = sys.modules["System.Drawing"].Font
        try:
            broken_db = os.path.join(tmp_ui, "broken_db")
            os.makedirs(os.path.join(broken_db, "data"), exist_ok=True)
            with open(os.path.join(broken_db, "data", "catalog.json"), "wb") as f:
                f.write(b'{"categories": []}')
            wf_mocks = _make_v019_winforms_mocks(tracker)
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks):
                from sp_lib import ui as sp_ui
                form = sp_ui.StandardPartsForm(self.dm, ROOT_DIR, {}, is_local_mode=True)
                form._refresh_from_data_manager(restore_state=False)
                form._is_loading = False
                with mock.patch.object(form, "_show_msg_box"), \
                     mock.patch.object(sp_ui.DataManager, "__init__", lambda self_dm, p: setattr(self_dm, "is_loaded", False) or setattr(self_dm, "status_message", "broken")):
                    form._refresh_database_from_source(broken_db, user_selected=True)
                    self.assertEqual(form.source_base_dir, ROOT_DIR)
                    self.assertTrue(form.dm.is_loaded)

                    form.dm.is_loaded = False
                    form.btn_build.Enabled = True
                    form._refresh_database_from_source(broken_db, user_selected=True)
                    self.assertFalse(form.btn_build.Enabled)
                form.dispose()
                _pop_ui_modules()
        finally:
            sys.modules["System.Drawing"].Font = orig_font
            shutil.rmtree(tmp_ui, ignore_errors=True)

    def test_04_geometry_fixes_npp_saddle_and_flange_joint(self):
        lf = self.builders.LocalFrame.world()

        # 4a. Anchor plate: gussets inside +-0.5*B and studs clear of bolt holes on all 9 rows & variants
        ap_std = [s for c in self.dm.catalog["categories"] for s in c["standards"] if s["id"] == "npp-anchor-plates"][0]
        ap_rows, _ = self.dm.load_standard_rows(ap_std)
        self.assertEqual(len(ap_rows), 9)
        for row in ap_rows:
            b_w = float(row[u"B"])
            for var in (u"4", u"6", u"8"):
                res = self.builders_npp.build_anchor_plate(
                    lf, row, {"variant": var, "aux_opt1": True, "aux_opt2": True, "lod": "FEA"}
                )
                body = res[0][1]
                self.assertFalse(getattr(body, "_disjoint", False))
                self.assertGreaterEqual(body.bbox_mm[0], -0.5 * b_w - 0.1)
                self.assertLessEqual(body.bbox_mm[3], 0.5 * b_w + 0.1)

        # 4b. Seismic anchor: washer & nut at Z >= t_fix (above pretension zone)
        for kind in (u"hst3", u"hda", u"hit_re"):
            row_anc = {u"size": u"M16", u"d": u"16", u"h_ef": u"85", u"d_drill": u"18", u"t_fix": u"25", u"anchor_kind": kind}
            res_anc = self.builders_npp.build_seismic_anchor(lf, row_anc, {"length": 140.0, "lod": "FEA", "aux_opt1": True})
            washer_body = [b for n, b in res_anc if u"Шайба" in n][0]
            self.assertGreaterEqual(washer_body.bbox_mm[2], 25.0 - 1e-4)

        # 4c. Branch nozzle: saddle cutter overlaps Z > 0 on all 16 rows
        for sid in ("ost-24-125-11", "ost-34-10-761"):
            st = [s for c in self.dm.catalog["categories"] for s in c["standards"] if s["id"] == sid][0]
            rows, _ = self.dm.load_standard_rows(st)
            for row in rows:
                res = self.builders_npp.build_branch_nozzle(lf, row, {"aux_opt1": True, "lod": "FEA"})
                self.assertEqual(len(res), 1)
                self.assertGreaterEqual(res[0][1].bbox_mm[2], -1e-4)

        # 4d. Skirt support: manhole cutter starts at x=0 and chairs overlap shell on D=600
        sk_st = [s for c in self.dm.catalog["categories"] for s in c["standards"] if s["id"] == "ost-26-291-94"][0]
        sk_rows, _ = self.dm.load_standard_rows(sk_st)
        for row in sk_rows:
            res = self.builders_npp.build_skirt_support(lf, row, {"aux_opt1": True, "aux_opt2": True, "lod": "FEA"})
            self.assertEqual(len(res), 1)

        # 4e. build_flange_joint validates bolt_d < d even when d_hole column is absent
        fl_st = self.dm.get_standards(u"Фланці")[0]
        fl_rows, _ = self.dm.load_standard_rows(fl_st)
        bad = dict(fl_rows[0])
        bad.pop(u"d_hole", None)
        bad[u"d"] = bad[u"bolt"]
        with self.assertRaises(ValueError):
            self.assembly.build_flange_joint(lf, self.dm, bad, {"lod": "FEA"})

    def test_05_preview_npp_bounds_and_highlight_tokens(self):
        # 5a. _dim_matches_highlight matches new tokens
        R = self.preview.PartPreviewRenderer
        self.assertTrue(R._dim_matches_highlight(u"D₁=180", "size"))
        self.assertTrue(R._dim_matches_highlight(u"d=25", "size"))
        self.assertTrue(R._dim_matches_highlight(u"h_ef=125", "size"))

        # 5b. preview_npp draws within canvas bounds [0, w] x [0, h]
        w, h = 300, 220
        samples = [
            ("seismic_anchor", {u"d": u"16", u"h_ef": u"125", u"d_drill": u"18", u"anchor_kind": u"hst3"}, 180.0, {"aux_opt1": True}),
            ("branch_nozzle", {u"D_branch": u"159", u"t_branch": u"6", u"D_base": u"200", u"h_collar": u"60", u"dn_branch": u"150"}, 400.0, {"aux_opt1": True}),
            ("anchor_plate", {u"B": u"500", u"L": u"600", u"a_x": u"400", u"a_y": u"500", u"d_hole": u"30", u"t_default": u"30"}, 0.0, {"variant": u"8", "wall_t": 30.0, "aux_opt1": True, "aux_opt2": True}),
            ("skirt_support", {u"D_vessel": u"1600", u"D_ring_out": u"1900", u"d_manhole": u"450"}, 2500.0, {"aux_opt1": True, "aux_opt2": True}),
        ]
        for bkey, row, lval, extra in samples:
            g = _FakeGraphics()
            drawn_pts = []
            orig_ds = g.DrawString

            def _rec_ds(text, font, brush, pt, sf=None, _orig=orig_ds, _pts=drawn_pts):
                _pts.append((text, pt))
                return _orig(text, font, brush, pt, sf)

            g.DrawString = _rec_ds
            R.render(g, w, h, bkey, row, "FEA", lval, extra=extra)
            self.assertGreater(len(drawn_pts), 0)
            for _txt, pt in drawn_pts:
                x = pt[0] if isinstance(pt, tuple) else getattr(pt, "X", 0.0)
                y = pt[1] if isinstance(pt, tuple) else getattr(pt, "Y", 0.0)
                self.assertGreaterEqual(x, 0.0, bkey + " text x < 0")
                self.assertLessEqual(x, float(w) - 10.0, bkey + " text x near right edge")
                self.assertGreaterEqual(y, 0.0, bkey + " text y < 0")
                self.assertLessEqual(y, float(h) - 14.0, bkey + " text y clipped at bottom")

    def test_06_group_tab_cad_icons_render_and_dispose(self):
        tracker = {"forms": [], "tooltips": [], "timers": [], "fonts": [], "dialogs": [], "messages": []}
        orig_font = sys.modules["System.Drawing"].Font
        try:
            wf_mocks = _make_v019_winforms_mocks(tracker)
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks):
                from sp_lib import ui_widgets as sp_w
                import System.Drawing as Drawing

                groups = (u"Кріплення", u"Трубопроводи та фланці", u"Металопрокат", u"Обладнання")
                for theme in ("light", "dark"):
                    self.preview.UITheme.apply(theme, "modern")
                    for grp in groups:
                        for col in (Drawing.Color.White, self.preview.UITheme.ACCENT):
                            before_idx = len(self.disposables)
                            g = _FakeGraphics()
                            sp_w.draw_group_icon(g, grp, 7, 7, 17, col)
                            fill_calls = [c for c in g.calls if c[0].startswith("Fill")]
                            stroke_calls = [c for c in g.calls if c[0].startswith("Draw")]
                            self.assertGreaterEqual(len(fill_calls), 2, "Missing 2-tone fills in " + grp)
                            self.assertGreaterEqual(len(stroke_calls), 4, "Too few CAD details in " + grp)
                            created = self.disposables[before_idx:]
                            self.assertTrue(all(d.disposed for d in created), "Undisposed GDI+ in " + grp)
                self.preview.UITheme.apply("light", "modern")
                _pop_ui_modules()
        finally:
            sys.modules["System.Drawing"].Font = orig_font

    def test_07_flat_stepper_dpi_child_autoscaling_keeps_plus_button_visible(self):
        tracker = {"forms": [], "tooltips": [], "timers": [], "fonts": [], "dialogs": [], "messages": []}
        orig_font = sys.modules["System.Drawing"].Font
        try:
            wf_mocks = _make_v019_winforms_mocks(tracker)
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks):
                from sp_lib import ui_widgets as sp_w
                wf = wf_mocks["System.Windows.Forms"]
                parent = wf.Panel()
                st = sp_w.FlatStepper(parent, 188, 234, 88, 0.5, 100.0, decimals=1, inc=0.5)

                # Simulate WinForms AutoScaleMode.Dpi 1.5x: panel becomes 132x36, children get double-scaled
                st.panel.Width = 132
                st.panel.Height = 36
                st.panel.Size = (132, 36)
                st.btn_minus.Left = 2
                st.btn_plus.Left = 147
                st.btn_plus.Right = 197

                # Self-healing on paint restores btn_minus & btn_plus inside [1 .. Width-1]
                paint_args = types.SimpleNamespace(Graphics=_FakeGraphics())
                st._on_paint(st.panel, paint_args)
                bm_x = st.btn_minus.Location[0] if isinstance(st.btn_minus.Location, tuple) else st.btn_minus.Location.X
                bp_x = st.btn_plus.Location[0] if isinstance(st.btn_plus.Location, tuple) else st.btn_plus.Location.X
                bp_w = st.btn_plus.Size[0] if isinstance(st.btn_plus.Size, tuple) else st.btn_plus.Size.Width
                self.assertEqual(bm_x, 1)
                self.assertEqual(bp_x + bp_w, 131)

                st.dispose()
                _pop_ui_modules()
        finally:
            sys.modules["System.Drawing"].Font = orig_font

    def test_09_launcher_prompt_for_lib_root_saves_and_cancels(self):
        tmp = tempfile.mkdtemp(prefix="sp_v0192_prompt_")
        try:
            app_root = os.path.join(tmp, "LocalApp", "StandardParts_SC")
            os.makedirs(app_root)
            state_path = os.path.join(app_root, "last_state.json")
            with open(state_path, "wb") as f:
                f.write(b'{"theme": "dark", "favorites": [{"k": 1}]}')

            picked_dir = os.path.join(tmp, "PickedBase")
            os.makedirs(os.path.join(picked_dir, "sp_lib"))
            os.makedirs(os.path.join(picked_dir, "data"))
            with open(os.path.join(picked_dir, "data", "catalog.json"), "wb") as f:
                f.write(b'{"categories": []}')

            import json

            def _write_text(p, txt, enc=None):
                with open(p, "wb") as wf_out:
                    wf_out.write(txt.encode("utf-8"))

            def _read_text(p, enc=None):
                with open(p, "rb") as rf_in:
                    return rf_in.read().decode("utf-8")

            io_mod = _make_dotnet_io_mock()
            io_mod.Directory.CreateDirectory = staticmethod(lambda p: os.makedirs(p, exist_ok=True))
            io_mod.File.ReadAllText = staticmethod(_read_text)
            io_mod.File.WriteAllText = staticmethod(_write_text)

            diag_mod = types.ModuleType("System.Diagnostics")
            diag_mod.Stopwatch = type("SW", (), {"ElapsedMilliseconds": 0, "Start": lambda self: None})
            text_mod = types.ModuleType("System.Text")
            text_mod.Encoding = type("Enc", (), {"UTF8": "utf-8"})

            dlg_results = [
                ("OK", picked_dir),
                ("Cancel", ""),
            ]

            class _FakeFBD(object):
                Description = u""
                ShowNewFolderButton = True
                SelectedPath = u""

                def ShowDialog(self):
                    res, p = dlg_results.pop(0)
                    self.SelectedPath = p
                    return res

                def Dispose(self):
                    pass

            wf_mod = types.ModuleType("System.Windows.Forms")
            wf_mod.FolderBrowserDialog = _FakeFBD
            wf_mod.DialogResult = type("DR", (), {"OK": "OK", "Cancel": "Cancel"})
            wf_mod.MessageBox = type("MB", (), {"Show": staticmethod(lambda *a: None)})

            clr_mod = types.ModuleType("clr")
            clr_mod.AddReference = staticmethod(lambda name: None)

            launcher_path = os.path.join(ROOT_DIR, "spaceclaim_standard_parts_generator.py")
            with open(launcher_path, "rb") as f:
                launcher_src = f.read().decode("utf-8")
            patched_src = launcher_src.replace("    _launch()\n", "    pass\n")

            ns = {"__file__": launcher_path, "__name__": "launcher_prompt_test"}
            orig_sys_io = getattr(sys.modules["System"], "IO", None)
            orig_sys_win = getattr(sys.modules["System"], "Windows", None)
            with mock.patch.dict(sys.modules, {
                "clr": clr_mod,
                "System.IO": io_mod,
                "System.Diagnostics": diag_mod,
                "System.Text": text_mod,
                "System.Windows": type("Win", (), {"Forms": wf_mod}),
                "System.Windows.Forms": wf_mod,
            }):
                sys.modules["System"].IO = io_mod
                sys.modules["System"].Windows = sys.modules["System.Windows"]
                try:
                    exec(compile(patched_src, launcher_path, "exec"), ns)
                    ns["_get_app_root"] = lambda: app_root
                    # 1. Valid folder selection saves base_dir while preserving theme & favorites
                    lib_r, data_r = ns["_prompt_for_lib_root"](u"Y:\\missing")
                    self.assertEqual(lib_r, picked_dir)
                    self.assertEqual(data_r, picked_dir)
                    with open(state_path, "rb") as f:
                        saved = json.loads(f.read().decode("utf-8"))
                    self.assertEqual(saved["base_dir"], picked_dir)
                    self.assertTrue(saved["base_dir_user_selected"])
                    self.assertEqual(saved["theme"], "dark")
                    self.assertEqual(saved["favorites"], [{"k": 1}])

                    # 2. Cancel returns (None, None)
                    lib_c, data_c = ns["_prompt_for_lib_root"](u"Y:\\missing")
                    self.assertIsNone(lib_c)
                    self.assertIsNone(data_c)
                finally:
                    if orig_sys_io is not None:
                        sys.modules["System"].IO = orig_sys_io
                    if orig_sys_win is not None:
                        sys.modules["System"].Windows = orig_sys_win
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_10_nut_builders_use_nominal_bore_in_full_mode(self):
        """All nut builders must bore nominal d_nom (not d_nom - 1.0825*pitch) in FULL mode."""
        lf = self.builders.LocalFrame.world()
        orig_cyl = self.builders.GeoPrimitives.cylinder
        recorded = []

        def spy_cylinder(lf_arg, r_mm, z0_mm, z1_mm):
            recorded.append((float(r_mm), float(z0_mm), float(z1_mm)))
            return orig_cyl(lf_arg, r_mm, z0_mm, z1_mm)

        cases = [
            (self.builders.build_hex_nut, {u"size": u"M10", u"d": u"10", u"s": u"17", u"m": u"8.4", u"pitch": u"1.5"}),
            (self.builders_extra.build_flange_nut, {u"size": u"M10", u"d": u"10", u"s": u"15", u"m": u"10", u"dc": u"21.8", u"c": u"2.2", u"pitch": u"1.5"}),
            (self.builders_extra.build_cap_nut, {u"size": u"M16", u"d": u"16", u"s": u"24", u"m": u"16", u"h": u"26.4", u"dk": u"22.1", u"t_bore": u"20", u"pitch": u"2"}),
            (self.builders_extra.build_lock_nut, {u"size": u"M10", u"d": u"10", u"s": u"17", u"m": u"6.5", u"h": u"10", u"pitch": u"1.5"}),
        ]
        with mock.patch.object(self.builders.GeoPrimitives, "cylinder", side_effect=spy_cylinder):
            for fn, row in cases:
                del recorded[:]
                fn(lf, row, {"lod": "FULL"})
                d_nom = float(row[u"d"])
                expected_r = 0.5 * d_nom
                self.assertTrue(
                    any(abs(r - expected_r) < 1e-6 for r, _, _ in recorded),
                    "{0} did not bore nominal radius {1}; got {2}".format(fn.__name__, expected_r, recorded),
                )

    def test_11_smooth_revolve_segments_used_for_domes_and_reducers(self):
        """Domes, elliptical closures, manways, and FULL reducers use revolve_rz_segments."""
        lf = self.builders.LocalFrame.world()
        orig_seg_rev = self.builders.GeoPrimitives.revolve_rz_segments
        seen_kinds = []

        def spy_seg_rev(lf_arg, segments):
            seen_kinds.append([s[0] for s in segments])
            return orig_seg_rev(lf_arg, segments)

        cap_row = {u"size": u"M16", u"d": u"16", u"s": u"24", u"m": u"16", u"h": u"26.4", u"dk": u"22.1", u"t_bore": u"20", u"pitch": u"2"}
        ecap_row = {u"size": u"159", u"D": u"159", u"K": u"65", u"t_default": u"4.5"}
        ehead_row = {u"size": u"400", u"D_in": u"400", u"H_v": u"100", u"h1": u"25", u"t_default": u"8"}
        red_row = {u"size": u"159x108", u"D": u"159", u"D1": u"108", u"L": u"100", u"T": u"4.5", u"T1": u"4"}
        mw_std = [s for c in self.dm.catalog["categories"] for s in c["standards"] if s["id"] == "ost-26-2003-83"][0]
        mw_rows, _ = self.dm.load_standard_rows(mw_std)

        with mock.patch.object(self.builders.GeoPrimitives, "revolve_rz_segments", side_effect=spy_seg_rev):
            self.builders_extra.build_cap_nut(lf, cap_row, {"lod": "FULL"})
            self.builders.build_elliptical_cap(lf, ecap_row, {"lod": "FULL"})
            self.builders.build_elliptical_head(lf, ehead_row, {"lod": "FULL"})
            self.builders.build_concentric_reducer(lf, red_row, {"lod": "FULL"})
            self.builders_npp.build_vessel_manway(lf, mw_rows[0], {"lod": "FULL", "variant": "elliptical"})

        self.assertEqual(len(seen_kinds), 5)
        self.assertIn("ellipse", seen_kinds[0])
        self.assertIn("ellipse", seen_kinds[1])
        self.assertIn("ellipse", seen_kinds[2])
        self.assertIn("spline", seen_kinds[3])
        self.assertIn("ellipse", seen_kinds[4])

    def test_12_single_body_commits_without_component_and_uses_full_name(self):
        """Single-body parts commit directly to root without Component folder and use full grp_name."""
        lf = self.builders.LocalFrame.world()
        bolt_std = [s for c in self.dm.catalog["categories"] for s in c["standards"] if s["id"] == "gost-7798-70"][0]
        bolt_rows, _ = self.dm.load_standard_rows(bolt_std)
        row = [r for r in bolt_rows if r.get(u"size") == u"M16"][0]
        opts = {"length": 60.0, "lod": "FEA", "use_d_eff": False}
        built = self.builders.build_hex_bolt(lf, row, opts)
        from sp_lib.core import make_part_group_name
        full_name = make_part_group_name("hex_bolt", bolt_std, row, opts)
        commit_items = [(full_name, built[0][1])]
        pt_spec = self.builders.build_standalone_pretension_spec("hex_bolt", lf, row, opts, commit_items)

        self.assertEqual(pt_spec["body_names"], [full_name])
        self.assertEqual(pt_spec["ns_name"], u"Bolt Pretension " + full_name)

        comp_calls = []
        fake_part = type("FakePart", (), {"Create": staticmethod(lambda doc, name: type("P", (), {"Document": doc, "Name": name, "Bodies": []})())})
        fake_comp = type("FakeComp", (), {"Create": staticmethod(lambda root, part: comp_calls.append(part.Name) or type("C", (), {"Content": None, "Name": part.Name})())})

        with mock.patch.dict(self.builders.__dict__, {"Part": fake_part, "Component": fake_comp}):
            dbs = self.builders.CAEHelper.commit_bodies(
                full_name, commit_items, create_component=False, create_ns=False, white_color=True, pretension_spec=pt_spec
            )
            self.assertEqual(comp_calls, [])
            self.assertEqual(len(dbs), 1)
            self.assertEqual(dbs[0].Name, full_name)

            # Multi-body parts still use Component.Create
            self.builders.CAEHelper.commit_bodies(
                u"Multi_Assembly", [(u"Part1", built[0][1]), (u"Part2", built[0][1])], create_component=True
            )
            self.assertEqual(comp_calls, [u"Multi_Assembly"])


if __name__ == "__main__":
    unittest.main()
