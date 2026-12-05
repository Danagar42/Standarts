# Python Script, API Version = V252
# -*- coding: utf-8 -*-
"""
StandardParts_SC (v0.6.0) — Компактний лаунчер для Ansys SpaceClaim (API V252).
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

DEFAULT_BASE_DIR = u"Y:\\Exchange\\Демиденко\\База\\Скрипти\\Стандартні вироби"
# Постав True лише під час активної розробки sp_lib/, щоб перечитувати модулі без перезапуску SpaceClaim
DEV_RELOAD_MODULES = False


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
    for src in files:
        rel = src[prefix_len:]
        dst = IO.Path.Combine(dst_lib, rel)
        folder = IO.Path.GetDirectoryName(dst)
        if not IO.Directory.Exists(folder):
            IO.Directory.CreateDirectory(folder)
        IO.File.Copy(src, dst, True)
    return True


def _resolve_lib_root():
    """
    Шукає пакет sp_lib/ на локальному SSD:
    1) Якщо скрипт запущено з локального диска (наприклад, C:/D:) і поруч є sp_lib/ — використовує його.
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
            return script_dir
    except Exception:
        pass

    code_cache_root = IO.Path.Combine(_get_app_root(), u"Code")
    cached_lib = IO.Path.Combine(code_cache_root, u"sp_lib")
    cached_init = IO.Path.Combine(cached_lib, u"ui.py")

    if DEV_RELOAD_MODULES or (not IO.File.Exists(cached_init)):
        src_base = _read_saved_base_dir()
        src_lib = IO.Path.Combine(src_base, u"sp_lib")
        if IO.Directory.Exists(src_lib):
            _sync_lib_folder(src_lib, cached_lib)
        elif IO.Directory.Exists(IO.Path.Combine(DEFAULT_BASE_DIR, u"sp_lib")):
            _sync_lib_folder(IO.Path.Combine(DEFAULT_BASE_DIR, u"sp_lib"), cached_lib)

    if IO.File.Exists(cached_init):
        return code_cache_root

    # Крайній резерв: напряму з джерела
    src_base = _read_saved_base_dir()
    if IO.Directory.Exists(IO.Path.Combine(src_base, u"sp_lib")):
        return src_base
    return DEFAULT_BASE_DIR


def _launch():
    lib_root = _resolve_lib_root()
    if lib_root not in sys.path:
        sys.path.insert(0, lib_root)

    if DEV_RELOAD_MODULES:
        for mod_name in list(sys.modules.keys()):
            if mod_name == "sp_lib" or mod_name.startswith("sp_lib."):
                del sys.modules[mod_name]

    from sp_lib import core, builders, ui
    core.reset_startup_timer(_sw_total.ElapsedMilliseconds)
    core.startup_mark("Launcher + sp_lib import")

    # Передаємо глобальні символи SpaceClaim API V252 у модуль будівельників
    builders.bind_sc_api(globals())

    ui.run_app(default_base_dir=DEFAULT_BASE_DIR)


try:
    _launch()
finally:
    if _TRACE_DISABLED and _PREV_TRACE is not None:
        try:
            sys.settrace(_PREV_TRACE)
        except Exception:
            pass