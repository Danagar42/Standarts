# -*- coding: utf-8 -*-
"""Тести каскадної логіки вибору фланців (Pipe -> PN -> Face) у sp_lib.data."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sp_lib import data as sp_data


class TestFlangeUILogic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dm = sp_data.DataManager(str(ROOT))

    def test_all_pipes_have_unique_pn_labels_and_valid_faces(self):
        for std in self.dm.get_standards("Фланці"):
            pipes, err = self.dm.load_flange_lazy(std)
            self.assertIsNone(err)
            self.assertGreater(len(pipes), 0)
            for p_lbl in pipes:
                pn_opts = self.dm.get_flange_pn_options_lazy(std, p_lbl)
                self.assertGreater(len(pn_opts), 0)
                labels = [lbl for lbl, _ in pn_opts]
                self.assertEqual(len(labels), len(set(labels)),
                                 "Дублікат PN-підпису для {0} / {1}".format(std["id"], p_lbl))
                for _, row in pn_opts:
                    faces = sp_data.get_flange_face_options(row)
                    self.assertGreaterEqual(len(faces), 2)
                    self.assertEqual(faces[0][0], "0")

    def test_cascading_pipe_pn_face_selection(self):
        std = self.dm.get_standards("Фланці")[0]
        rows, err = self.dm.load_standard_rows(std)
        self.assertIsNone(err)
        pipes = sp_data.get_flange_pipe_options(rows)
        pn_opts = sp_data.get_flange_pn_options(rows, pipes[0])
        resolved = sp_data.resolve_flange_row(rows, pipes[0], pn_opts[0][0])
        self.assertIsNotNone(resolved)
        self.assertEqual(resolved["size"], pn_opts[0][1]["size"])


if __name__ == "__main__":
    unittest.main()
