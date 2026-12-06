# -*- coding: utf-8 -*-
"""
Регресійні тести Хвилі 3: глобальний пошук, ранжування та фокус (H1, L1).
"""

import os
import sys
import types
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from unittest import mock

from tests.mock_sc_env import install_mock_clr  # noqa: E402


class _FakeButton(object):
    def __init__(self, enabled=True):
        self.Enabled = enabled
        self.focused_count = 0

    def Focus(self):
        if self.Enabled:
            self.focused_count += 1


class _FakeTextBox(object):
    def __init__(self, text=u""):
        self.Text = text


class _FakePanel(object):
    def __init__(self):
        self.Visible = True
        self.invalidated = 0

    def Invalidate(self):
        self.invalidated += 1


class _FakeTimer(object):
    def Stop(self):
        pass


class TestWave3Search(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disposables = install_mock_clr()
        from sp_lib import data, search
        cls.data = data
        cls.search = search
        cls.dm = data.DataManager(ROOT_DIR)
        cls.idx = search.CatalogSearchIndex(cls.dm)

    def test_h1_flange_joint_queries_and_no_cache_mutation(self):
        for q in (
            u"фланцеве з'єднання ду100",
            u"фланцеве з\u2019єднання ду100",
            u"з'єднання гост 12821 ду100",
        ):
            res = self.idx.search(q, limit=10)
            self.assertGreater(len(res), 0, q)
            top = res[0]
            self.assertEqual(top["builder"], "flange", q)
            self.assertTrue(top["joint_mode"], q)
            self.assertEqual(top["badge"], u"Збірка", q)
            self.assertIn(u"DN 100", top["pipe_label"], q)

        # Кешовані _item_entries не повинні мутувати після пошуку з'єднання
        plain_res = self.idx.search(u"фланець гост 12821 ду100", limit=5)
        self.assertGreater(len(plain_res), 0)
        self.assertEqual(plain_res[0]["kind"], "flange_pipe")
        self.assertFalse(plain_res[0]["joint_mode"])

        en_res = self.idx.search(u"з'єднання en 1092 dn100 pn16", limit=10)
        self.assertGreater(len(en_res), 0)
        self.assertEqual(en_res[0]["kind"], "flange_pn")
        self.assertTrue(en_res[0]["joint_mode"])
        self.assertEqual(en_res[0]["badge"], u"Збірка")
        self.assertIn(en_res[0]["std_id"], ("en-1092-1-01", "en-1092-1-11"))

        std_joint_res = self.idx.search(u"фланцеве з'єднання", limit=10)
        self.assertGreater(len(std_joint_res), 0)
        self.assertEqual(std_joint_res[0]["kind"], "flange_joint_std")
        self.assertTrue(std_joint_res[0]["joint_mode"])

    def test_h1_non_joint_queries_not_hijacked(self):
        gasket_res = self.idx.search(u"прокладка dn100", limit=5)
        self.assertGreater(len(gasket_res), 0)
        self.assertEqual(gasket_res[0]["builder"], "standalone_gasket")

        fbolt_res = self.idx.search(u"фланцевий болт м10", limit=5)
        self.assertGreater(len(fbolt_res), 0)
        self.assertEqual(fbolt_res[0]["builder"], "flange_bolt")

    def test_h1_circular_fastener_array(self):
        for q in (u"круговий масив", u"круговой массив"):
            res = self.idx.search(q, limit=5)
            self.assertGreater(len(res), 0, q)
            self.assertEqual(res[0]["kind"], "fastener_kit", q)
            self.assertEqual(res[0]["builder"], "fastener_circle", q)

    def test_h1_multidigit_and_decimal_steel_suffixes(self):
        cases = [
            (u"20b1", "steel_ibeam", u"20Б1"),
            (u"26sh2", "steel_ibeam", u"26Ш2"),
            (u"30k1", "steel_ibeam", u"30К1"),
            (u"24p", "steel_channel", u"24П"),
            (u"6.5p", "steel_channel", u"6.5П"),
        ]
        for q, expected_builder, expected_size in cases:
            res = self.idx.search(q, limit=5)
            self.assertGreater(len(res), 0, q)
            self.assertEqual(res[0]["builder"], expected_builder, q)
            self.assertEqual(res[0]["size"], expected_size, q)

    def test_h1_spaceless_eu_profiles(self):
        cases = [
            (u"ipe200", u"IPE 200"),
            (u"hea200", u"HEA 200"),
            (u"heb200", u"HEB 200"),
            (u"upn160", u"UPN 160"),
        ]
        for q, expected_size in cases:
            res = self.idx.search(q, limit=5)
            self.assertGreater(len(res), 0, q)
            self.assertEqual(res[0]["size"], expected_size, q)

    def test_l1_m20_primary_ranking_and_catalog_order(self):
        for q in (u"М20", u"m20"):
            res = self.idx.search(q, limit=25)
            self.assertGreater(len(res), 0, q)
            self.assertEqual(res[0]["builder"], "hex_bolt", q)
            self.assertEqual(res[0]["std_id"], "gost-7798-70", q)
            self.assertEqual(res[0]["size"], "M20", q)

            last_primary_idx = -1
            first_clamp_idx = None
            for i, entry in enumerate(res):
                if entry.get("size") == "M20":
                    last_primary_idx = i
                if entry.get("builder") == "pipe_clamp" and first_clamp_idx is None:
                    first_clamp_idx = i
            if first_clamp_idx is not None:
                self.assertLess(last_primary_idx, first_clamp_idx, q)

        clamp_res = self.idx.search(u"хомут м20", limit=5)
        self.assertGreater(len(clamp_res), 0)
        self.assertEqual(clamp_res[0]["builder"], "pipe_clamp")

    def test_l1_complete_selection_restores_buttons_and_skips_disabled_focus(self):
        fake_wf = types.ModuleType("System.Windows.Forms")
        fake_win = types.ModuleType("System.Windows")
        fake_win.Forms = fake_wf
        with mock.patch.dict(sys.modules, {"System.Windows": fake_win, "System.Windows.Forms": fake_wf}):
            from sp_lib import ui_search
            ctrl = object.__new__(ui_search.SearchBarController)
            btn_build = _FakeButton(enabled=False)
            btn_close = _FakeButton(enabled=True)
            form = types.SimpleNamespace(AcceptButton=None, CancelButton=None)

            ctrl._form = form
            ctrl._btn_accept = btn_build
            ctrl._btn_cancel = btn_close
            ctrl._focused = True
            ctrl._timer = _FakeTimer()
            ctrl.txt_query = _FakeTextBox(u"м20")
            ctrl.pnl_popup = _FakePanel()
            ctrl.pnl_box = _FakePanel()

            ctrl.complete_selection()

            self.assertEqual(ctrl.txt_query.Text, u"")
            self.assertFalse(ctrl.pnl_popup.Visible)
            self.assertFalse(ctrl._focused)
            self.assertIs(form.AcceptButton, btn_build)
            self.assertIs(form.CancelButton, btn_close)
            self.assertEqual(btn_build.focused_count, 0)
            self.assertEqual(btn_close.focused_count, 1)


if __name__ == "__main__":
    unittest.main()
