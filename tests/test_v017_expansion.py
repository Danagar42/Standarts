# -*- coding: utf-8 -*-
"""
Комплексна перевірка релізу v0.17.0:
1. Сувора сумісність з IronPython 2.7 (AST-перевірка всіх .py файлів у проєкті).
2. Цілісність каталогу (100+ стандартів, 4 розділи, 24 категорії) та завантаження всіх CSV.
3. Валідність профілів усіх фланцевих стандартів (12820, 12821, EN 1092-1, ГОСТ 28759.2/3)
   і побудова повних фланцевих з'єднань (build_flange_joint).
4. Виконання ВСІХ 3D-будівельників у BUILDER_REGISTRY (FEA і FULL) на реальних рядках CSV.
5. Виконання 2D-прев'ю (PartPreviewRenderer.render) для всіх будівельників без винятків та витоків GDI+.
6. Перевірка глобального пошуку CatalogSearchIndex по нових стандартах та синонімах.
"""

import ast
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.mock_sc_env import install_mock_clr, bind_mock_sc_api, _FakeGraphics


class TestV017Expansion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disposables = install_mock_clr()
        from sp_lib import builders, data, assembly, search, preview
        bind_mock_sc_api(builders)
        cls.builders = builders
        cls.data = data
        cls.assembly = assembly
        cls.search = search
        cls.preview = preview
        cls.dm = data.DataManager(str(ROOT))

    def test_01_ironpython_27_ast_all_project_files(self):
        """Перевіряє відсутність Python 3-only синтаксису в усіх робочих модулях."""
        files = [
            ROOT / "spaceclaim_standard_parts_generator.py",
            ROOT / "build_data.py",
        ]
        files.extend(sorted((ROOT / "data_builders").glob("*.py")))
        files.extend(sorted((ROOT / "sp_lib").glob("*.py")))

        for fp in files:
            src = fp.read_text(encoding="utf-8-sig")
            tree = ast.parse(src, filename=str(fp))
            for node in ast.walk(tree):
                self.assertNotIsInstance(node, ast.JoinedStr, "f-string у {0}".format(fp.name))
                self.assertNotIsInstance(node, ast.Nonlocal, "nonlocal у {0}".format(fp.name))
                if isinstance(node, ast.FunctionDef):
                    self.assertIsNone(node.returns, "return annotation у {0}:{1}".format(fp.name, node.name))
                    self.assertEqual(len(node.args.kwonlyargs), 0, "kwonlyargs у {0}:{1}".format(fp.name, node.name))
                    for arg in node.args.args:
                        self.assertIsNone(arg.annotation, "arg annotation у {0}:{1}".format(fp.name, node.name))
                elif isinstance(node, ast.Dict):
                    for k in node.keys:
                        self.assertIsNotNone(k, "dict unpacking {{**d}} у {0}".format(fp.name))

    def test_02_catalog_structure_and_all_csvs_load(self):
        self.assertTrue(self.dm.is_loaded, self.dm.status_message)
        groups = self.dm.get_groups()
        self.assertEqual(groups, ["Кріплення", "Трубопроводи та фланці", "Металопрокат", "Обладнання"])

        total_stds = 0
        for cat in self.dm.catalog["categories"]:
            for std in cat["standards"]:
                total_stds += 1
                bkey = std["builder"]
                self.assertIn(bkey, self.builders.BUILDER_REGISTRY, "Незареєстрований builder: " + bkey)
                rows, err = self.dm.load_standard_rows(std)
                self.assertIsNone(err, "Помилка CSV {0}: {1}".format(std["id"], err))
                self.assertGreater(len(rows), 0, "Порожня таблиця: " + std["id"])
        self.assertGreaterEqual(total_stds, 90)

    def test_03_all_flange_standards_profiles_and_joints(self):
        flange_stds = self.dm.get_standards("Фланці")
        flange_ids = [s["id"] for s in flange_stds]
        for expected_id in ("gost-12820-80", "gost-12821-80", "en-1092-1-01", "en-1092-1-11", "gost-28759-2-90", "gost-28759-3-90"):
            self.assertIn(expected_id, flange_ids)

        for std in flange_stds:
            pipes, err = self.dm.load_flange_lazy(std)
            self.assertIsNone(err)
            self.assertGreater(len(pipes), 0)
            rows, err = self.dm.load_standard_rows(std)
            self.assertIsNone(err)
            for row in rows:
                faces = ["0"] + sorted(json.loads(row["faces_json"]).keys(), key=int)
                for fid in faces:
                    pts = self.builders.compute_flange_rz_profile(row, fid, "FEA")
                    self.assertGreaterEqual(len(pts), 4)
                    self.assertTrue(all(r >= 0.0 for r, _ in pts))
            # Перевірка збірки фланцевого з'єднання на середньому типорозмірі
            mid_row = rows[len(rows) // 2]
            res = self.assembly.build_flange_joint(
                self.builders.LocalFrame.world(), self.dm, mid_row,
                {"lod": "FEA", "flange_type": std["flange_type"], "face": "1", "has_gasket": True, "fastener_type": "stud"}
            )
            self.assertGreaterEqual(len(res["main_items"]), 3)
            self.assertGreater(len(res["fastener_items"]), 0)

    def test_04_all_builders_execute_3d_and_2d_preview(self):
        lf = self.builders.LocalFrame.world()
        tested_builders = set()

        for cat in self.dm.catalog["categories"]:
            for std in cat["standards"]:
                bkey = std["builder"]
                rows, err = self.dm.load_standard_rows(std)
                self.assertIsNone(err)
                row = rows[len(rows) // 2]

                variants = [""]
                if bkey == "eccentric_reducer":
                    variants = ["bottom", "top", "right"]
                elif bkey == "parallel_key":
                    variants = ["A", "B"]
                elif bkey == "rolling_bearing":
                    variants = ["solid", "rings_block", "detailed"]
                elif bkey == "instrument_boss":
                    variants = ["straight", "angled45"]

                for lod in ("FEA", "FULL"):
                    for var in variants:
                        opts = {
                            "lod": lod,
                            "length": float(std.get("default_length", 100.0)),
                            "variant": var,
                            "aux_opt1": True,
                            "aux_opt2": True,
                            "face": "1",
                            "angle_deg": 90.0,
                        }
                        if bkey == "pipe_elbow":
                            opts["wall_t"] = float(row["t_default"])
                        elif bkey in ("round_pipe", "elliptical_cap", "elliptical_head", "standalone_gasket"):
                            opts["wall_t"] = float(row["t_default"])
                        elif bkey in ("concentric_reducer", "eccentric_reducer", "pipe_tee"):
                            opts["wall_t"] = float(row["T"])
                            opts["wall_t1"] = float(row["T1"])

                        built = self.builders.BUILDER_REGISTRY[bkey](lf, row, opts)
                        self.assertIsInstance(built, list)
                        self.assertGreater(len(built), 0, "Порожній результат для {0}/{1}".format(bkey, std["id"]))

                        # 2D-прев'ю
                        g = _FakeGraphics()
                        before_disp = len(self.disposables)
                        extra = dict(opts)
                        extra["face_id"] = "1"
                        self.preview.PartPreviewRenderer.render(g, 268, 204, bkey, row, lod, opts["length"], extra=extra)
                        self.assertNotIn("Помилка відображення ескізу", g.drawn_strings,
                                         "Помилка 2D-прев'ю для {0} ({1})".format(bkey, std["id"]))
                        self.assertNotIn("Ескіз для цього типу відсутній", g.drawn_strings,
                                         "Відсутній 2D-ескіз для {0}".format(bkey))
                        for d_obj in self.disposables[before_disp:]:
                            self.assertTrue(d_obj.disposed, "Не звільнено GDI+ об'єкт у {0}".format(bkey))
                tested_builders.add(bkey)

        self.assertEqual(tested_builders, set(self.builders.BUILDER_REGISTRY.keys()))

    def test_05_global_search_covers_new_standards(self):
        idx = self.search.CatalogSearchIndex(self.dm)
        queries = [
            ("ексцентричний 159", "eccentric_reducer"),
            ("en 1092 dn100 pn16", "flange"),
            ("28759 800", "flange"),
            ("анкер м24", "anchor_bolt"),
            ("6208", "rolling_bearing"),
            ("шпонка 12х8", "parallel_key"),
            ("hea 200", "steel_ibeam"),
            ("штаба 100х10", "steel_bar"),
            ("гнутий швелер", "steel_bent_channel"),
            ("сідлова опора 1200", "saddle_support"),
            ("вушко 10", "lifting_lug"),
            ("снп dn100", "standalone_gasket"),
            ("30753", "pipe_elbow"),
        ]
        for q, expected_bkey in queries:
            res = idx.search(q, limit=10)
            self.assertGreater(len(res), 0, "Нічого не знайдено за запитом: " + q)
            bkeys = [r["builder"] for r in res]
            self.assertIn(expected_bkey, bkeys, "Запит '{0}' не знайшов builder '{1}' (знайдено: {2})".format(q, expected_bkey, bkeys))


if __name__ == "__main__":
    unittest.main()
