# -*- coding: utf-8 -*-
"""
Регресійні тести Хвилі 5: лаунчер та кешування (M10),
безпечне перетворення винятків у IronPython 2.7 і звільнення ресурсів WinForms/GDI+ (M11).
"""

import ast
import json
import os
import shutil
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from tests.mock_sc_env import install_mock_clr  # noqa: E402


def _make_dotnet_io_mock():
    """Створює легкий .NET System.IO-сумісний мок поверх локальної ФС для тестів кешування."""
    class _FileTime(object):
        def __init__(self, mtime_s):
            self.Ticks = int(round(float(mtime_s) * 10000000.0))

    class _DriveInfo(object):
        def __init__(self, root_path):
            self.DriveType = 3  # Fixed

    io_mod = types.ModuleType("System.IO")
    io_mod.SearchOption = type("SO", (), {"AllDirectories": 1, "TopDirectoryOnly": 0})
    io_mod.DriveType = type("DT", (), {"Network": 4, "Fixed": 3})
    io_mod.DriveInfo = _DriveInfo
    io_mod.Path = type("Path", (), {
        "Combine": staticmethod(lambda a, b: os.path.join(a, b)),
        "GetFullPath": staticmethod(lambda p: os.path.abspath(p)),
        "GetDirectoryName": staticmethod(lambda p: os.path.dirname(p)),
        "GetPathRoot": staticmethod(lambda p: os.path.splitdrive(os.path.abspath(p))[0] + os.sep),
    })
    io_mod.File = type("File", (), {
        "Exists": staticmethod(lambda p: os.path.isfile(p)),
        "ReadAllBytes": staticmethod(lambda p: open(p, "rb").read()),
        "Copy": staticmethod(lambda s, d, ov=True: shutil.copy2(s, d)),
        "Delete": staticmethod(lambda p: os.remove(p)),
        "GetLastWriteTimeUtc": staticmethod(lambda p: _FileTime(os.path.getmtime(p))),
    })

    def _get_files(folder, pattern="*", opt=0):
        out = []
        ext = pattern[1:].lower() if pattern.startswith("*") else None
        if opt == 1:
            for r, _, fns in os.walk(folder):
                for fn in fns:
                    if ext is None or fn.lower().endswith(ext):
                        out.append(os.path.join(r, fn))
        else:
            for fn in os.listdir(folder):
                fp = os.path.join(folder, fn)
                if os.path.isfile(fp) and (ext is None or fn.lower().endswith(ext)):
                    out.append(fp)
        return out

    io_mod.Directory = type("Dir", (), {
        "Exists": staticmethod(lambda p: os.path.isdir(p)),
        "CreateDirectory": staticmethod(lambda p: os.makedirs(p, exist_ok=True)),
        "GetFiles": staticmethod(_get_files),
    })
    return io_mod


def _make_wave5_winforms_mocks(tracker):
    """Створює ізольовані WinForms/GDI+ моки з відстеженням Dispose()/Stop()."""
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
            self.disposed = False
            self.stopped = False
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
            self.stopped = True

        def Start(self):
            self.stopped = False

        def SetToolTip(self, ctrl, txt):
            pass

        def CreateGraphics(self):
            return types.SimpleNamespace(DpiX=96.0, DpiY=96.0, Dispose=lambda: None)

        def Dispose(self):
            self.disposed = True

    class _FakeForm(_FakeControl):
        def __init__(self):
            super(_FakeForm, self).__init__()
            tracker["forms"].append(self)

        def ShowDialog(self):
            fn = tracker.get("show_dialog_fn")
            if fn is not None:
                return fn(self)
            return 1

    class _FakeToolTip(_FakeControl):
        def __init__(self):
            super(_FakeToolTip, self).__init__()
            tracker["tooltips"].append(self)

    class _FakeTimer(_FakeControl):
        def __init__(self):
            super(_FakeTimer, self).__init__()
            tracker["timers"].append(self)

    class _FakeFolderBrowserDialog(object):
        def __init__(self):
            self.Description = u""
            self.SelectedPath = u""
            self.disposed = False
            tracker["dialogs"].append(self)

        def ShowDialog(self):
            return tracker.get("browse_result", 2)  # Cancel=2, OK=1

        def Dispose(self):
            self.disposed = True

    class _TrackedFont(object):
        def __init__(self, *args):
            self.args = args
            self.disposed = False
            tracker["fonts"].append(self)

        def Dispose(self):
            self.disposed = True

    wf = types.ModuleType("System.Windows.Forms")
    for cls_name in (
        "Panel", "FlowLayoutPanel", "Label", "Button", "ComboBox",
        "CheckBox", "NumericUpDown", "TextBox", "ListBox", "PictureBox",
    ):
        setattr(wf, cls_name, _FakeControl)
    wf.Form = _FakeForm
    wf.ToolTip = _FakeToolTip
    wf.Timer = _FakeTimer
    wf.FolderBrowserDialog = _FakeFolderBrowserDialog
    wf.DialogResult = type("DR", (), {"OK": 1, "Cancel": 2})
    wf.Application = type("App", (), {"DoEvents": staticmethod(lambda: None)})
    wf.MessageBox = type("MB", (), {
        "Show": staticmethod(lambda msg, title=u"": tracker["messages"].append((msg, title)))
    })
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
    draw_mod.Font = _TrackedFont
    draw_mod.SizeF = lambda w, h: types.SimpleNamespace(Width=float(w), Height=float(h))
    draw_mod.ContentAlignment = type("CA", (), {"MiddleCenter": 32, "MiddleRight": 64})
    draw_mod.RectangleF = lambda x, y, w, h: (float(x), float(y), float(w), float(h))

    io_mod = _make_dotnet_io_mock()
    sys_mod = sys.modules["System"]
    sys_mod.Windows = win_mod
    sys_mod.IO = io_mod
    return {
        "System.Windows": win_mod,
        "System.Windows.Forms": wf,
        "System.IO": io_mod,
    }


def _pop_ui_modules():
    sp_pkg = sys.modules.get("sp_lib")
    for short_name in (
        "ui",
        "ui_widgets",
        "ui_search",
        "ui_table",
        "ui_flange_joint",
        "ui_fastener_kit",
    ):
        sys.modules.pop("sp_lib." + short_name, None)
        if sp_pkg is not None and hasattr(sp_pkg, short_name):
            delattr(sp_pkg, short_name)


class TestWave5LauncherAndResources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disposables = install_mock_clr()
        from sp_lib import core, data
        cls.core = core
        cls.data = data

    def test_m10_launcher_required_mods_covers_all_sp_lib_files(self):
        launcher_path = os.path.join(ROOT_DIR, "spaceclaim_standard_parts_generator.py")
        with open(launcher_path, "rb") as f:
            tree = ast.parse(f.read().decode("utf-8"), filename=launcher_path)

        req_mods = None
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name) and tgt.id == "REQUIRED_LIB_MODULES":
                        req_mods = tuple(ast.literal_eval(node.value))
                        break

        self.assertIsNotNone(req_mods, "REQUIRED_LIB_MODULES must be defined in launcher")
        actual_mods = tuple(sorted(
            fn for fn in os.listdir(os.path.join(ROOT_DIR, "sp_lib")) if fn.endswith(".py")
        ))
        self.assertEqual(tuple(sorted(req_mods)), actual_mods)

    def test_m10_sync_code_to_cache_only_reloads_on_real_changes(self):
        tmp = tempfile.mkdtemp(prefix="sp_w5_code_")
        try:
            src_base = os.path.join(tmp, "src_base")
            src_lib = os.path.join(src_base, "sp_lib")
            code_cache_dir = os.path.join(tmp, "code_cache")
            os.makedirs(src_lib)
            with open(os.path.join(src_lib, "__init__.py"), "wb") as f:
                f.write(b"# init\n")
            with open(os.path.join(src_lib, "core.py"), "wb") as f:
                f.write(b"X = 1\n")

            io_mod = _make_dotnet_io_mock()
            with mock.patch.object(self.core, "HAS_CLR", True), \
                 mock.patch.object(self.core, "IO", io_mod), \
                 mock.patch.object(self.core, "SearchOption", io_mod.SearchOption), \
                 mock.patch.object(self.core, "get_code_cache_dir", return_value=code_cache_dir):
                self.core.CODE_NEEDS_RELOAD = False
                n1 = self.core.sync_code_to_cache(src_base)
                self.assertEqual(n1, 2)
                self.assertTrue(self.core.CODE_NEEDS_RELOAD)

                # Identical files -> 0 copies, CODE_NEEDS_RELOAD remains False
                self.core.CODE_NEEDS_RELOAD = False
                n2 = self.core.sync_code_to_cache(src_base)
                self.assertEqual(n2, 0)
                self.assertFalse(self.core.CODE_NEEDS_RELOAD)

                # Modify 1 file -> 1 copy, CODE_NEEDS_RELOAD = True
                with open(os.path.join(src_lib, "core.py"), "wb") as f:
                    f.write(b"X = 2\n")
                self.core.CODE_NEEDS_RELOAD = False
                n3 = self.core.sync_code_to_cache(src_base)
                self.assertEqual(n3, 1)
                self.assertTrue(self.core.CODE_NEEDS_RELOAD)

                # Stale file deleted -> 1 change, CODE_NEEDS_RELOAD = True
                stale_fp = os.path.join(code_cache_dir, "sp_lib", "obsolete_mod.py")
                with open(stale_fp, "wb") as f:
                    f.write(b"OLD = True\n")
                self.core.CODE_NEEDS_RELOAD = False
                n4 = self.core.sync_code_to_cache(src_base)
                self.assertEqual(n4, 1)
                self.assertFalse(os.path.exists(stale_fp))
                self.assertTrue(self.core.CODE_NEEDS_RELOAD)

                # Same source & cache dir -> early exit 0
                self.core.CODE_NEEDS_RELOAD = False
                n5 = self.core.sync_code_to_cache(code_cache_dir)
                self.assertEqual(n5, 0)
                self.assertFalse(self.core.CODE_NEEDS_RELOAD)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _make_mini_db(self, root_dir, std_id=u"mini-std"):
        data_dir = os.path.join(root_dir, "data")
        os.makedirs(data_dir, exist_ok=True)
        with open(os.path.join(data_dir, "mini.csv"), "wb") as f:
            f.write(u"size;d;k;s\nM10;10;6,4;16\n".encode("utf-8"))
        cat = {
            "categories": [{
                "group": u"Кріплення",
                "category": u"Болти",
                "standards": [{
                    "id": std_id,
                    "name": u"Тест " + std_id,
                    "builder": "hex_bolt",
                    "csv_file": "mini.csv",
                }],
            }]
        }
        with open(os.path.join(data_dir, "catalog.json"), "wb") as f:
            f.write(json.dumps(cat, ensure_ascii=False).encode("utf-8"))

    def test_m10_local_browse_and_session_dm_invalidation(self):
        tmp = tempfile.mkdtemp(prefix="sp_w5_db_")
        tracker = {"forms": [], "tooltips": [], "timers": [], "fonts": [], "dialogs": [], "messages": []}
        orig_font = sys.modules["System.Drawing"].Font
        try:
            db_a = os.path.join(tmp, "db_a")
            db_b = os.path.join(tmp, "db_b")
            cache_dir = os.path.join(tmp, "cache_dir")
            self._make_mini_db(db_a, u"std-a")
            self._make_mini_db(db_b, u"std-b")

            wf_mocks = _make_wave5_winforms_mocks(tracker)
            _pop_ui_modules()
            with mock.patch.dict(sys.modules, wf_mocks):
                from sp_lib import ui as sp_ui
                sp_ui._SESSION_DM = None
                sp_ui._SESSION_CACHE_DIR = None
                sp_ui._SESSION_DATA_SIG = None

                dm_a = self.data.DataManager(db_a)
                form = sp_ui.StandardPartsForm(dm_a, db_a, {}, is_local_mode=True)
                form._refresh_from_data_manager(restore_state=False)
                form._is_loading = False

                with mock.patch.object(sp_ui.StateManager, "save"), \
                     mock.patch.object(sp_ui, "get_cache_dir", return_value=cache_dir):
                    form._refresh_database_from_source(db_b, user_selected=True)
                    self.assertTrue(form._is_local_mode)
                    self.assertTrue(form._base_dir_user_selected)
                    self.assertEqual(form.source_base_dir, db_b)
                    self.assertEqual(sp_ui._SESSION_CACHE_DIR, db_b)
                    self.assertEqual(sp_ui._SESSION_DM.base_dir, db_b)
                    self.assertEqual(form.dm.catalog["categories"][0]["standards"][0]["id"], u"std-b")

                    # Switching to a network path leaves local mode and updates session cache dir
                    with mock.patch.object(sp_ui, "sync_data_to_cache", return_value=2) as m_sync:
                        def _fake_sync(src, dst):
                            self._make_mini_db(dst, u"std-net")
                            return 2
                        m_sync.side_effect = _fake_sync
                        form._refresh_database_from_source(u"\\\\server\\share\\base", user_selected=True)
                        self.assertFalse(form._is_local_mode)
                        self.assertEqual(sp_ui._SESSION_CACHE_DIR, cache_dir)
                        self.assertEqual(form.dm.catalog["categories"][0]["standards"][0]["id"], u"std-net")
                form.dispose()

                # run_app respects user_selected saved_state over local_base_dir and invalidates on disk change
                sp_ui._SESSION_DM = None
                sp_ui._SESSION_CACHE_DIR = None
                sp_ui._SESSION_DATA_SIG = None
                saved = {"base_dir": db_b, "base_dir_user_selected": True}
                with mock.patch.object(sp_ui.StateManager, "load", return_value=saved), \
                     mock.patch.object(sp_ui.StateManager, "save"):
                    sp_ui.run_app(local_base_dir=db_a)
                    self.assertEqual(sp_ui._SESSION_CACHE_DIR, db_b)
                    first_dm = sp_ui._SESSION_DM

                    # Second run with unchanged db_b reuses RAM cache
                    sp_ui.run_app(local_base_dir=db_a)
                    self.assertIs(sp_ui._SESSION_DM, first_dm)

                    # Modify catalog.json -> signature changes -> DataManager must reload
                    time.sleep(0.02)
                    self._make_mini_db(db_b, u"std-b2")
                    sp_ui.run_app(local_base_dir=db_a)
                    self.assertIsNot(sp_ui._SESSION_DM, first_dm)
                    self.assertEqual(
                        sp_ui._SESSION_DM.catalog["categories"][0]["standards"][0]["id"], u"std-b2"
                    )
                _pop_ui_modules()
        finally:
            sys.modules["System.Drawing"].Font = orig_font
            shutil.rmtree(tmp, ignore_errors=True)

    def test_m11_exc_to_unicode_and_no_str_ex_antipattern(self):
        class _BadStrExc(Exception):
            def __str__(self):
                raise UnicodeEncodeError("ascii", u"Помилка", 0, 1, "bad")

        class _NetExc(object):
            Message = u"Помилка .NET: Ø100"

        self.assertEqual(self.core.exc_to_unicode(ValueError(u"Помилка: Ø100 мм")), u"Помилка: Ø100 мм")
        self.assertIn(u"Файл не знайдено", self.core.exc_to_unicode(IOError(2, u"Файл не знайдено")))
        self.assertEqual(self.core.exc_to_unicode(_NetExc()), u"Помилка .NET: Ø100")
        self.assertEqual(self.core.exc_to_unicode(_BadStrExc(u"Кирилиця без str()")), u"Кирилиця без str()")

        files_to_scan = [os.path.join(ROOT_DIR, "spaceclaim_standard_parts_generator.py")]
        sp_dir = os.path.join(ROOT_DIR, "sp_lib")
        for fn in os.listdir(sp_dir):
            if fn.endswith(".py"):
                files_to_scan.append(os.path.join(sp_dir, fn))

        for fp in files_to_scan:
            with open(fp, "rb") as f:
                txt = f.read().decode("utf-8")
            self.assertNotIn("to_unicode(str(", txt, "Forbidden pattern in " + fp)

    def test_m11_winforms_disposal_form_tooltip_timer_fonts_and_browse_dialog(self):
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

                dm = self.data.DataManager(ROOT_DIR)
                form = sp_ui.StandardPartsForm(dm, ROOT_DIR, {}, is_local_mode=True)
                self.assertGreater(len(tracker["fonts"]), 0)
                self.assertEqual(len(tracker["forms"]), 1)
                self.assertEqual(len(tracker["tooltips"]), 1)
                self.assertEqual(len(tracker["timers"]), 1)

                # Browse cancel still disposes FolderBrowserDialog
                tracker["browse_result"] = 2
                form._on_browse_click(None, None)
                self.assertEqual(len(tracker["dialogs"]), 1)
                self.assertTrue(tracker["dialogs"][0].disposed)

                form.dispose()
                form.dispose()  # idempotent
                self.assertTrue(tracker["forms"][0].disposed)
                self.assertTrue(tracker["tooltips"][0].disposed)
                self.assertTrue(tracker["timers"][0].stopped)
                self.assertTrue(tracker["timers"][0].disposed)
                self.assertTrue(all(f.disposed for f in tracker["fonts"]))

                # run_app disposes form even if ShowDialog raises
                tracker["forms"].clear()
                tracker["fonts"].clear()
                tracker["show_dialog_fn"] = lambda _f: (_ for _ in ()).throw(RuntimeError(u"Збій діалогу"))
                with mock.patch.object(sp_ui.StateManager, "load", return_value={}):
                    with self.assertRaises(RuntimeError):
                        sp_ui.run_app(local_base_dir=ROOT_DIR)
                self.assertTrue(tracker["forms"][-1].disposed)
                self.assertTrue(all(f.disposed for f in tracker["fonts"]))
                _pop_ui_modules()
        finally:
            sys.modules["System.Drawing"].Font = orig_font


if __name__ == "__main__":
    unittest.main()
