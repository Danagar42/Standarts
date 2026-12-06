# Python Script, API Version = V252
# -*- coding: utf-8 -*-
"""
StandardParts_SC (v0.19.0) — Компактний лаунчер для Ansys SpaceClaim (API V252).
Уся логіка винесена в пакет `sp_lib/`, що прискорює запуск і кешує модулі та дані в RAM.
"""

import sys

_PREV_TRACE = None
_TRACE_DISABLED = False
try:
    _PREV_TRACE = sys.gettrace()
    if _PREV_TRACE is not None:
        sys.settrace(None)
        _TRACE_DISABLED = True
except Exception:
    pass

from System.Diagnostics import Stopwatch

_sw_total = Stopwatch()
_sw_total.Start()

import clr
import System
import System.IO as IO
from System.IO import SearchOption
import System.Text as Text

LAUNCHER_VERSION = u"0.19.0"
DEFAULT_BASE_DIR = u"Y:\\Exchange\\Демиденко\\База\\Скрипти\\Стандартні вироби"
# Постав True лише під час активної розробки sp_lib/, щоб перечитувати модулі без перезапуску SpaceClaim
DEV_RELOAD_MODULES = False
REQUIRED_LIB_MODULES = (
    u"__init__.py",
    u"core.py",
    u"data.py",
    u"builders.py",
    u"builders_extra.py",
    u"builders_npp.py",
    u"preview.py",
    u"preview_extra.py",
    u"preview_npp.py",
    u"assembly.py",
    u"search.py",
    u"ui.py",
    u"ui_widgets.py",
    u"ui_search.py",
    u"ui_table.py",
    u"ui_flange_joint.py",
    u"ui_fastener_kit.py",
)


def _get_app_root():
    local_app = System.Environment.GetFolderPath(
        System.Environment.SpecialFolder.LocalApplicationData
    )
    return IO.Path.Combine(local_app, u"StandardParts_SC")


def _read_saved_base_dir():
    try:
        import json
        state_path = IO.Path.Combine(_get_app_root(), u"last_state.json")
        if IO.File.Exists(state_path):
            raw = IO.File.ReadAllText(state_path, Text.Encoding.UTF8)
            if len(raw) > 0 and ord(raw[0]) == 0xFEFF:
                raw = raw[1:]
            data = json.loads(raw)
            if isinstance(data, dict) and data.get("base_dir"):
                return data.get("base_dir")
    except Exception:
        pass
    return DEFAULT_BASE_DIR


def _sync_lib_folder(src_lib, dst_lib):
    if not IO.Directory.Exists(src_lib):
        return False
    if not IO.Directory.Exists(dst_lib):
        IO.Directory.CreateDirectory(dst_lib)
    files = IO.Directory.GetFiles(src_lib, u"*.py", SearchOption.AllDirectories)
    prefix_len = len(src_lib.rstrip(u"\\/")) + 1
    valid_rel = set()
    for src in files:
        rel = src[prefix_len:]
        valid_rel.add(rel.lower())
        dst = IO.Path.Combine(dst_lib, rel)
        folder = IO.Path.GetDirectoryName(dst)
        if not IO.Directory.Exists(folder):
            IO.Directory.CreateDirectory(folder)
        IO.File.Copy(src, dst, True)

    dst_prefix_len = len(dst_lib.rstrip(u"\\/")) + 1
    for existing in IO.Directory.GetFiles(dst_lib, u"*.py", SearchOption.AllDirectories):
        rel_ex = existing[dst_prefix_len:].lower()
        if rel_ex not in valid_rel:
            try:
                IO.File.Delete(existing)
            except Exception:
                pass
    return True


def _resolve_lib_root():
    """
    Повертає кортеж (lib_root, local_data_base):
    1) Якщо скрипт запущено з локального (не мережевого) диска і поруч є sp_lib/ — використовує його,
       а якщо поруч ще й є data/catalog.json — повертає цю папку як local_data_base.
    2) Інакше використовує локальний кеш %LOCALAPPDATA%\\StandardParts_SC\\Code\\sp_lib
       (синхронізує з мережевої папки Y: лише на першому запуску або при DEV_RELOAD_MODULES).
    """
    try:
        script_dir = IO.Path.GetDirectoryName(IO.Path.GetFullPath(__file__))
        local_candidate = IO.Path.Combine(script_dir, u"sp_lib")
        drive_root = IO.Path.GetPathRoot(script_dir)
        is_network = False
        try:
            di = IO.DriveInfo(drive_root)
            is_network = (di.DriveType == IO.DriveType.Network)
        except Exception:
            is_network = script_dir.startswith(u"\\\\")
        if (not is_network) and IO.Directory.Exists(local_candidate):
            local_cat = IO.Path.Combine(IO.Path.Combine(script_dir, u"data"), u"catalog.json")
            local_data_base = script_dir if IO.File.Exists(local_cat) else None
            return (script_dir, local_data_base)
    except Exception:
        pass

    code_cache_root = IO.Path.Combine(_get_app_root(), u"Code")
    cached_lib = IO.Path.Combine(code_cache_root, u"sp_lib")
    required_mods = REQUIRED_LIB_MODULES
    cache_ready = all(IO.File.Exists(IO.Path.Combine(cached_lib, m)) for m in required_mods)

    if cache_ready and (not DEV_RELOAD_MODULES):
        try:
            init_txt = IO.File.ReadAllText(IO.Path.Combine(cached_lib, u"__init__.py"), Text.Encoding.UTF8)
            if LAUNCHER_VERSION not in init_txt:
                cache_ready = False
        except Exception:
            cache_ready = False

    if DEV_RELOAD_MODULES or (not cache_ready):
        src_base = _read_saved_base_dir()
        src_lib = IO.Path.Combine(src_base, u"sp_lib")
        if IO.Directory.Exists(src_lib):
            _sync_lib_folder(src_lib, cached_lib)
        elif IO.Directory.Exists(IO.Path.Combine(DEFAULT_BASE_DIR, u"sp_lib")):
            _sync_lib_folder(IO.Path.Combine(DEFAULT_BASE_DIR, u"sp_lib"), cached_lib)
        cache_ready = all(IO.File.Exists(IO.Path.Combine(cached_lib, m)) for m in required_mods)

    if cache_ready:
        return (code_cache_root, None)

    src_base = _read_saved_base_dir()
    if IO.Directory.Exists(IO.Path.Combine(src_base, u"sp_lib")):
        return (src_base, None)
    return (DEFAULT_BASE_DIR, None)


def _compute_lib_signature(lib_root):
    """Обчислює підпис файлів sp_lib/*.py для автоперезавантаження при оновленні коду без рестарту SpaceClaim."""
    sp_dir = IO.Path.Combine(lib_root, u"sp_lib")
    if not IO.Directory.Exists(sp_dir):
        return (lib_root.lower(), 0, 0)
    try:
        files = IO.Directory.GetFiles(sp_dir, u"*.py", SearchOption.AllDirectories)
        max_ticks = 0
        for fp in files:
            t = IO.File.GetLastWriteTimeUtc(fp).Ticks
            if t > max_ticks:
                max_ticks = t
        return (lib_root.lower(), int(files.Length), int(max_ticks))
    except Exception:
        return (lib_root.lower(), 0, 0)


def _launch():
    lib_root, local_data_base = _resolve_lib_root()
    if lib_root in sys.path:
        sys.path.remove(lib_root)
    sys.path.insert(0, lib_root)

    cur_sig = _compute_lib_signature(lib_root)
    need_reload = DEV_RELOAD_MODULES
    if not need_reload:
        prev_core = sys.modules.get("sp_lib.core")
        if prev_core is not None:
            if getattr(prev_core, "CODE_NEEDS_RELOAD", False):
                need_reload = True
            elif getattr(prev_core, "_LOADED_LIB_SIG", None) != cur_sig:
                need_reload = True

    if need_reload:
        for mod_name in list(sys.modules.keys()):
            if mod_name == "sp_lib" or mod_name.startswith("sp_lib."):
                del sys.modules[mod_name]

    from sp_lib import core, builders, ui
    core._LOADED_LIB_SIG = cur_sig
    core.reset_startup_timer(_sw_total.ElapsedMilliseconds)
    core.startup_mark("Launcher + sp_lib import")

    builders.bind_sc_api(globals())

    try:
        ui.run_app(default_base_dir=DEFAULT_BASE_DIR, local_base_dir=local_data_base)
    except TypeError:
        ui.run_app(default_base_dir=DEFAULT_BASE_DIR)


def _launcher_exc_to_text(ex):
    if ex is None:
        return u""
    try:
        u_type = unicode
    except NameError:
        u_type = str
    msg = getattr(ex, "Message", None)
    if msg is not None:
        try:
            s_msg = u_type(msg)
            if s_msg:
                return s_msg
        except Exception:
            pass
    args = getattr(ex, "args", None)
    if args:
        parts = []
        for a in args:
            try:
                if isinstance(a, bytes) and u_type is not str:
                    parts.append(a.decode("utf-8", "replace"))
                else:
                    parts.append(u_type(a))
            except Exception:
                pass
        if parts:
            return u": ".join([p for p in parts if p])
    try:
        return u_type(ex)
    except Exception:
        try:
            return u_type(repr(ex))
        except Exception:
            return u_type(type(ex).__name__)


try:
    _launch()
except Exception as _ex:
    import traceback
    _tb = traceback.format_exc()
    print("=== StandardParts_SC Launcher Error ===")
    print(_tb)
    try:
        clr.AddReference("System.Windows.Forms")
        import System.Windows.Forms as _WF
        _WF.MessageBox.Show(
            u"Помилка запуску StandardParts_SC:\n" + _launcher_exc_to_text(_ex) + u"\n\nДеталі у консолі Script Editor.",
            u"StandardParts SC"
        )
    except Exception:
        pass
finally:
    if _TRACE_DISABLED and _PREV_TRACE is not None:
        try:
            sys.settrace(_PREV_TRACE)
        except Exception:
            pass