# -*- coding: utf-8 -*-
"""
Тести релізу v0.17.1:
1. Узгодженість версії 0.17.1 і наявність README.md / CHANGELOG.md.
2. Обрані (★) та Нещодавні у sp_lib/search.py (дедуплікація, ліміти, фільтрація).
3. Інтеграція кнопки ★, запису Нещодавніх і показу при порожньому пошуку Ctrl+F у UI.
4. Робота deploy.py (--dry-run, дзеркалювання без tests/deploy.py, видалення застарілих файлів).
"""

import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import deploy  # noqa: E402
from tests.mock_sc_env import install_mock_clr  # noqa: E402
from tests.test_wave5_launcher_and_resources import (  # noqa: E402
    _make_wave5_winforms_mocks,
    _pop_ui_modules,
)


class TestReleaseV0171(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disposables = install_mock_clr()
        from sp_lib import core, data, search
        cls.core = core
        cls.data = data
        cls.search = search
        cls.dm = data.DataManager(ROOT_DIR)

    def test_version_consistency_v0171(self):
        ver = deploy.verify_versions(ROOT_DIR)
        self.assertEqual(ver, self.core.APP_VERSION)

        for doc_name in ("README.md", "CHANGELOG.md"):
            doc_path = os.path.join(ROOT_DIR, doc_name)
            self.assertTrue(os.path.isfile(doc_path), "Missing " + doc_name)
            with open(doc_path, "r", encoding="utf-8") as f:
                txt = f.read()
            self.assertIn(ver, txt)

    def test_recents_and_favorites_pure_helpers(self):
        recents = []
        for i in range(12):
            recents = self.search.push_recent_item(recents, {
                "kind": "item",
                "std_id": "gost-7798-70",
                "builder": "hex_bolt",
                "size": u"M{0}".format(6 + i),
                "title": u"Болт M{0}".format(6 + i),
                "subtitle": u"ГОСТ 7798-70",
            })
        self.assertEqual(len(recents), self.search.MAX_RECENT_ITEMS)
        self.assertEqual(recents[0]["size"], u"M17")

        # Re-push existing moves it to front without duplicating
        recents = self.search.push_recent_item(recents, {
            "kind": "item",
            "std_id": "gost-7798-70",
            "builder": "hex_bolt",
            "size": u"M12",
            "title": u"Болт M12",
            "subtitle": u"ГОСТ 7798-70",
        })
        self.assertEqual(len(recents), self.search.MAX_RECENT_ITEMS)
        self.assertEqual(recents[0]["size"], u"M12")

        # Favorites add / remove / cap
        favs = []
        for i in range(20):
            favs, added = self.search.toggle_favorite_item(favs, {
                "kind": "item",
                "std_id": "gost-7798-70",
                "builder": "hex_bolt",
                "size": u"M{0}".format(6 + i),
                "title": u"Болт M{0}".format(6 + i),
            })
            self.assertTrue(added)
        self.assertEqual(len(favs), self.search.MAX_FAVORITE_ITEMS)

        favs, removed = self.search.toggle_favorite_item(favs, favs[0])
        self.assertFalse(removed)
        self.assertEqual(len(favs), self.search.MAX_FAVORITE_ITEMS - 1)

        # Combined suggestions: Favorites first, deduplicate Recents, filter invalid std_id
        fav_m12 = {
            "kind": "item",
            "std_id": "gost-7798-70",
            "builder": "hex_bolt",
            "size": u"M12",
            "title": u"Болт M12",
        }
        stale_fav = {
            "kind": "item",
            "std_id": "nonexistent-std-xyz",
            "builder": "hex_bolt",
            "size": u"M10",
            "title": u"Неіснуючий",
        }
        sugg = self.search.build_empty_search_suggestions([fav_m12, stale_fav], recents, dm=self.dm)
        self.assertEqual(sugg[0]["size"], u"M12")
        self.assertEqual(sugg[0]["badge"], u"★ Обране")
        self.assertEqual(sugg[0]["_quick_kind"], "favorite")
        self.assertFalse(any(x.get("std_id") == "nonexistent-std-xyz" for x in sugg))
        m12_count = sum(1 for x in sugg if x.get("size") == u"M12")
        self.assertEqual(m12_count, 1)
        self.assertTrue(any(x.get("_quick_kind") == "recent" for x in sugg[1:]))

    def test_ui_favorites_recents_and_empty_search_popup(self):
        tracker = {"forms": [], "tooltips": [], "timers": [], "fonts": [], "dialogs": [], "messages": []}
        orig_font = sys.modules["System.Drawing"].Font
        try:
            wf_mocks = _make_wave5_winforms_mocks(tracker)
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks):
                from sp_lib import ui as sp_ui
                sp_ui._SESSION_DM = None
                sp_ui._SESSION_CACHE_DIR = None
                sp_ui._SESSION_DATA_SIG = None

                form = sp_ui.StandardPartsForm(self.dm, ROOT_DIR, {}, is_local_mode=True)
                form._refresh_from_data_manager(restore_state=False)
                form._is_loading = False

                with mock.patch.object(sp_ui.StateManager, "save") as m_save:
                    self.assertEqual(form.btn_fav.Text, u"☆")
                    form._on_fav_click(None, None)
                    self.assertEqual(form.btn_fav.Text, u"★")
                    self.assertEqual(len(form._favorite_items), 1)
                    self.assertTrue(m_save.called)

                    # Toggle off
                    form._on_fav_click(None, None)
                    self.assertEqual(form.btn_fav.Text, u"☆")
                    self.assertEqual(len(form._favorite_items), 0)

                    # Star again with custom length and also record recent
                    form.num_length.Value = 135.0
                    form._on_fav_click(None, None)
                    form._record_recent_current()
                    st = form._collect_state()
                    self.assertEqual(len(st["favorite_items"]), 1)
                    self.assertEqual(len(st["recent_items"]), 1)

                # Focusing empty search bar shows Favorites/Recents popup
                form.search_ctrl.txt_query.Text = u""
                form.search_ctrl._on_enter(None, None)
                self.assertTrue(form.search_ctrl.pnl_popup.Visible)
                self.assertGreater(form.search_ctrl.lst_results.Items.Count, 0)
                self.assertEqual(form.search_ctrl._results[0]["_quick_kind"], "favorite")

                # Applying saved entry restores custom length
                saved_entry = dict(form._favorite_items[0])
                form.num_length.Value = 40.0
                form._apply_search_result(saved_entry)
                self.assertEqual(float(form.num_length.Value), 135.0)
                self.assertEqual(form.btn_fav.Text, u"★")

                form.dispose()
                _pop_ui_modules()
        finally:
            sys.modules["System.Drawing"].Font = orig_font

    def test_deploy_script_dry_run_and_mirror(self):
        tmp = tempfile.mkdtemp(prefix="sp_deploy_")
        try:
            target = os.path.join(tmp, "release_out")

            # Dry-run creates nothing
            res_dry = deploy.deploy_release(
                ROOT_DIR, target, dry_run=True, skip_build=True, skip_tests=True, create_target=True
            )
            self.assertEqual(res_dry["version"], self.core.APP_VERSION)
            self.assertTrue(res_dry["dry_run"])
            self.assertGreater(res_dry["copied"], 10)
            self.assertFalse(os.path.exists(target))

            # Real deploy copies release payload and skips dev/test files
            res_real = deploy.deploy_release(
                ROOT_DIR, target, dry_run=False, skip_build=True, skip_tests=True, create_target=True
            )
            self.assertEqual(res_real["copied"], res_dry["copied"])
            self.assertTrue(os.path.isfile(os.path.join(target, "spaceclaim_standard_parts_generator.py")))
            self.assertTrue(os.path.isfile(os.path.join(target, "sp_lib", "ui.py")))
            self.assertTrue(os.path.isfile(os.path.join(target, "data", "catalog.json")))
            self.assertTrue(os.path.isfile(os.path.join(target, "README.md")))
            self.assertTrue(os.path.isfile(os.path.join(target, "StandardParts_SC_Presentation.html")))
            self.assertFalse(os.path.exists(os.path.join(target, "tests")))
            self.assertFalse(os.path.exists(os.path.join(target, "deploy.py")))
            self.assertFalse(os.path.exists(os.path.join(target, "audit_report_v017.md")))

            # Second run -> 0 copied
            res_noop = deploy.deploy_release(
                ROOT_DIR, target, dry_run=False, skip_build=True, skip_tests=True
            )
            self.assertEqual(res_noop["copied"], 0)
            self.assertEqual(res_noop["unchanged"], res_real["copied"])

            # Stale file cleanup
            stale_fp = os.path.join(target, "sp_lib", "stale_old.py")
            with open(stale_fp, "w", encoding="utf-8") as f:
                f.write("# stale\n")
            res_clean = deploy.deploy_release(
                ROOT_DIR, target, dry_run=False, skip_build=True, skip_tests=True
            )
            self.assertEqual(res_clean["deleted"], 1)
            self.assertFalse(os.path.exists(stale_fp))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
