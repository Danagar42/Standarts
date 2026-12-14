# -*- coding: utf-8 -*-
"""
Тести визначення підтримки деталізації (LOD: FEA / FULL) та поведінки UI-перемикача
для деталей, що не мають відмінності між спрощеним і детальним виглядом.
"""

import os
import sys
import types
import unittest
from collections import defaultdict
from unittest import mock

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from tests.mock_sc_env import install_mock_clr, bind_mock_sc_api  # noqa: E402
from tests.test_v019_ui_redesign import _make_v019_winforms_mocks  # noqa: E402
from tests.test_wave5_launcher_and_resources import _pop_ui_modules  # noqa: E402


class TestSupportsLodLogic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        install_mock_clr()
        from sp_lib import builders
        from sp_lib.data import DataManager
        bind_mock_sc_api(builders)
        cls.builders = builders
        cls.dm = DataManager(ROOT_DIR)

    def test_always_supported_and_unsupported_builders(self):
        for bkey in self.builders.LOD_ALWAYS_SUPPORTED_BUILDERS:
            self.assertTrue(self.builders.supports_lod(bkey), bkey)
        self.assertTrue(self.builders.supports_lod("fastener_kit"))
        self.assertTrue(self.builders.supports_lod("flange_joint"))

        unsupported = (
            "power_stud",
            "anchor_bolt",
            "branch_nozzle",
            "eccentric_reducer",
            "instrument_boss",
            "lifting_lug",
            "parallel_key",
            "pipe_clamp",
            "pipe_elbow",
            "pipe_tee",
            "ribbed_flat_cap",
            "round_pipe",
            "saddle_support",
            "skirt_support",
            "tubular_leg_support",
            "vessel_lug",
            "vessel_manway",
            "vessel_nozzle_assembly",
            "unknown_builder",
        )
        for bkey in unsupported:
            self.assertFalse(self.builders.supports_lod(bkey), bkey)

    def test_conditional_builders_against_real_catalog(self):
        std_by_id = {}
        for g in self.dm.catalog.get("categories", []):
            for s in g.get("standards", []):
                std_by_id[s["id"]] = s

        # flat_washer: лише ГОСТ 9065-75 має chamfer > 0
        for sid, expected in (
            ("gost-9065-75", True),
            ("gost-11371-78-a", False),
            ("gost-11371-78-c", False),
            ("gost-6958-78", False),
            ("iso-7089", False),
            ("iso-7093-1", False),
        ):
            rows, err = self.dm.load_standard_rows(std_by_id[sid])
            self.assertFalse(err)
            self.assertEqual(
                self.builders.supports_lod("flat_washer", std_by_id[sid], rows[0]),
                expected,
                sid,
            )

        # steel_bar: лише квадрат ГОСТ 2591-2006 має R > 0
        for sid, expected in (
            ("gost-2591-2006", True),
            ("gost-2590-2006", False),
            ("gost-2879-2006", False),
            ("gost-103-2006", False),
        ):
            rows, err = self.dm.load_standard_rows(std_by_id[sid])
            self.assertFalse(err)
            self.assertEqual(
                self.builders.supports_lod("steel_bar", std_by_id[sid], rows[0]),
                expected,
                sid,
            )

        # standalone_gasket: лише СНП (spiral)
        for sid, expected in (
            ("snp-gost-r-52376", True),
            ("gost-15180-86-a", False),
            ("gost-15180-86-b", False),
            ("gost-15180-86-v", False),
            ("rtj-gost-12815-7", False),
            ("lens-gost-10493", False),
        ):
            rows, err = self.dm.load_standard_rows(std_by_id[sid])
            self.assertFalse(err)
            self.assertEqual(
                self.builders.supports_lod("standalone_gasket", std_by_id[sid], rows[0]),
                expected,
                sid,
            )

        # seismic_anchor: залежить від комплекту гайки і шайби (aux_opt1)
        self.assertTrue(self.builders.supports_lod("seismic_anchor", options={"aux_opt1": True}))
        self.assertFalse(self.builders.supports_lod("seismic_anchor", options={"aux_opt1": False}))


class TestUiLodAvailability(unittest.TestCase):
    def setUp(self):
        install_mock_clr()
        self.tracker = defaultdict(list)
        self.wf_mocks = _make_v019_winforms_mocks(self.tracker)
        _pop_ui_modules()
        self._sys_patch = mock.patch.dict(sys.modules, self.wf_mocks)
        self._sys_patch.start()
        import sp_lib.ui as ui
        self.ui = ui

    def tearDown(self):
        _pop_ui_modules()
        self._sys_patch.stop()

    def _select_standard_by_id(self, form, target_id):
        for g in form.dm.catalog.get("categories", []):
            for s in g.get("standards", []):
                if s.get("id") == target_id:
                    grp = g.get("group")
                    cat = g.get("category")
                    form._on_group_btn_click(types.SimpleNamespace(Tag=grp), None)
                    cat_idx = list(form.cb_category.Items).index(cat)
                    form.cb_category.SelectedIndex = cat_idx
                    form._on_category_changed(form.cb_category, None)
                    std_ids = [st.get("id") for st in form.current_standards]
                    form.cb_standard.SelectedIndex = std_ids.index(target_id)
                    form._on_standard_changed(form.cb_standard, None)
                    return
        self.fail("Standard not found: " + target_id)

    def test_lod_toggle_hides_for_unsupported_and_preserves_preference(self):
        from sp_lib.data import DataManager
        dm = DataManager(ROOT_DIR)
        form = self.ui.StandardPartsForm(dm, ROOT_DIR, {})
        form._on_form_shown(form.form, None)
        try:
            # 1. Болт підтримує LOD
            self._select_standard_by_id(form, "gost-7798-70")
            self.assertTrue(form._lod_supported)
            self.assertTrue(form.btn_lod_fea.Visible)
            self.assertTrue(form.btn_lod_full.Visible)
            self.assertFalse(form.lbl_lod_na.Visible)

            # Перемикаємо на Детальний
            form._on_lod_full_click(form.btn_lod_full, None)
            self.assertEqual(form.lod, "FULL")

            # 2. Кругла труба не підтримує LOD -> кнопки сховані, видно заглушку, але form.lod збережено
            self._select_standard_by_id(form, "gost-8732-78")
            self.assertFalse(form._lod_supported)
            self.assertFalse(form.btn_lod_fea.Visible)
            self.assertFalse(form.btn_lod_fea.Enabled)
            self.assertFalse(form.btn_lod_full.Visible)
            self.assertFalse(form.btn_lod_full.Enabled)
            self.assertTrue(form.lbl_lod_na.Visible)
            self.assertEqual(form.lod, "FULL")

            # Спроба кліку у неактивному стані не змінює lod
            form._on_lod_fea_click(form.btn_lod_fea, None)
            self.assertEqual(form.lod, "FULL")

            # 3. Звичайна шайба ГОСТ 11371-78 (без фаски) -> не підтримує LOD
            self._select_standard_by_id(form, "gost-11371-78-a")
            self.assertFalse(form._lod_supported)
            self.assertTrue(form.lbl_lod_na.Visible)

            # 4. Шайба ГОСТ 9065-75 (з фаскою) -> підтримує LOD
            self._select_standard_by_id(form, "gost-9065-75")
            self.assertTrue(form._lod_supported)
            self.assertTrue(form.btn_lod_fea.Visible)
            self.assertFalse(form.lbl_lod_na.Visible)
            self.assertEqual(form.lod, "FULL")

            # 5. Сейсмічний анкер: залежить від chk_aux1 («Шайба і гайка»)
            self._select_standard_by_id(form, "hilti-hst3")
            self.assertTrue(form.chk_aux1.Checked)
            self.assertTrue(form._lod_supported)
            self.assertTrue(form.btn_lod_fea.Visible)

            form.chk_aux1.Checked = False
            form._on_fitting_param_changed(form.chk_aux1, None)
            self.assertFalse(form._lod_supported)
            self.assertFalse(form.btn_lod_fea.Visible)
            self.assertTrue(form.lbl_lod_na.Visible)

            # Перевірка теми не ламає видимість lbl_lod_na
            form._on_theme_toggle(form.btn_theme, None)
            self.assertFalse(form.btn_lod_fea.Visible)
            self.assertTrue(form.lbl_lod_na.Visible)

            form.chk_aux1.Checked = True
            form._on_fitting_param_changed(form.chk_aux1, None)
            self.assertTrue(form._lod_supported)
            self.assertTrue(form.btn_lod_fea.Visible)
            self.assertFalse(form.lbl_lod_na.Visible)
        finally:
            form.form.Dispose()


if __name__ == "__main__":
    unittest.main()
