# Python Script, API Version = V252
# -*- coding: utf-8 -*-
r"""
StandardParts_SC (v0.19.2) — Компактний лаунчер для Ansys SpaceClaim (API V252).
Завантажує пакет `sp_lib/` напряму з робочої папки (або Y:\) та кешує модулі й дані в RAM сесії.
Увесь код загорнуто в єдиний топ-левел блок try/except/finally, щоб SpaceClaim Script Editor
не виконував кожен import/def окремим повільним кроком.
"""

try:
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

    _T_IMPORTS_MS = _sw_total.ElapsedMilliseconds

    LAUNCHER_VERSION = u"0.19.2"
    DEFAULT_BASE_DIR = u"Y:\\Exchange\\Демиденко\\База\\Скрипти\\Стандартні вироби"
    # Якщо True — примусово перечитує sp_lib/ на кожному запуску (зазвичай не потрібно, бо працює підпис файлів)
    DEV_RELOAD_MODULES = False

    def _get_app_root():
        local_app = System.Environment.GetFolderPath(
            System.Environment.SpecialFolder.LocalApplicationData
        )
        return IO.Path.Combine(local_app, u"StandardParts_SC")

    def _read_saved_base_dir():
        """Зчитує збережену користувачем папку бази з %LOCALAPPDATA%\\StandardParts_SC\\last_state.json."""
        try:
            import json
            state_path = IO.Path.Combine(_get_app_root(), u"last_state.json")
            if IO.File.Exists(state_path):
                raw = IO.File.ReadAllText(state_path, Text.Encoding.UTF8)
                if len(raw) > 0 and ord(raw[0]) == 0xFEFF:
                    raw = raw[1:]
                data = json.loads(raw)
                if isinstance(data, dict):
                    try:
                        _str_t = basestring
                    except NameError:
                        _str_t = str
                    val = data.get("base_dir")
                    if isinstance(val, _str_t) and val.strip():
                        return val.strip()
        except Exception:
            pass
        return DEFAULT_BASE_DIR

    def _has_catalog(base_dir):
        try:
            cat_path = IO.Path.Combine(IO.Path.Combine(base_dir, u"data"), u"catalog.json")
            return IO.File.Exists(cat_path)
        except Exception:
            return False

    def _resolve_lib_root():
        r"""
        Повертає кортеж (lib_root, data_base) для прямої роботи без локального дискового кешу:
        1) Якщо поруч із лаунчером (__file__) є sp_lib/ — використовує цю папку (локальну або мережеву Y:).
        2) Інакше бере папку з last_state.json (якщо користувач вибрав іншу папку бази і там є sp_lib/).
        3) Інакше використовує DEFAULT_BASE_DIR (Y:\...).
        """
        try:
            script_dir = IO.Path.GetDirectoryName(IO.Path.GetFullPath(__file__))
            if IO.Directory.Exists(IO.Path.Combine(script_dir, u"sp_lib")):
                return (script_dir, script_dir if _has_catalog(script_dir) else None)
        except Exception:
            pass

        saved_base = _read_saved_base_dir()
        if saved_base and IO.Directory.Exists(IO.Path.Combine(saved_base, u"sp_lib")):
            return (saved_base, saved_base if _has_catalog(saved_base) else None)

        return (DEFAULT_BASE_DIR, DEFAULT_BASE_DIR if _has_catalog(DEFAULT_BASE_DIR) else None)

    def _compute_lib_signature(lib_root):
        r"""
        Обчислює підпис файлів sp_lib/*.py (ім'я, розмір, mtime) за один запит
        DirectoryInfo.GetFiles(..., TopDirectoryOnly) для швидкого автоперезавантаження
        модулів у RAM після правки на Y:\ без зайвих SMB-звернень.
        """
        sp_dir = IO.Path.Combine(lib_root, u"sp_lib")
        if not IO.Directory.Exists(sp_dir):
            return (lib_root.lower(), ())
        try:
            di = IO.DirectoryInfo(sp_dir)
            files = di.GetFiles(u"*.py", SearchOption.TopDirectoryOnly)
            entries = [
                (fi.Name.lower(), int(fi.Length), int(fi.LastWriteTimeUtc.Ticks))
                for fi in files
            ]
            entries.sort()
            return (lib_root.lower(), tuple(entries))
        except Exception:
            return (lib_root.lower(), ())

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

    def _launch():
        t0 = _sw_total.ElapsedMilliseconds
        lib_root, direct_data_base = _resolve_lib_root()
        t_resolve = _sw_total.ElapsedMilliseconds - t0
        if lib_root in sys.path:
            sys.path.remove(lib_root)
        sys.path.insert(0, lib_root)

        t1 = _sw_total.ElapsedMilliseconds
        cur_sig = _compute_lib_signature(lib_root)
        t_sig = _sw_total.ElapsedMilliseconds - t1
        need_reload = DEV_RELOAD_MODULES
        if not need_reload:
            prev_core = sys.modules.get("sp_lib.core")
            if prev_core is not None and getattr(prev_core, "_LOADED_LIB_SIG", None) != cur_sig:
                need_reload = True

        if need_reload:
            prev_ui = sys.modules.get("sp_lib.ui")
            if prev_ui is not None:
                prev_active = getattr(prev_ui, "_ACTIVE_MODELESS_FORM", None)
                if prev_active is not None:
                    try:
                        prev_ui._ACTIVE_MODELESS_FORM = None
                        f_old = getattr(prev_active, "form", None)
                        if f_old is not None and (not getattr(f_old, "IsDisposed", False)):
                            if bool(getattr(f_old, "InvokeRequired", False)) and hasattr(f_old, "BeginInvoke") and hasattr(System, "Action"):
                                f_old.BeginInvoke(System.Action(f_old.Close))
                            elif hasattr(f_old, "Close"):
                                f_old.Close()
                    except Exception:
                        pass
            for mod_name in list(sys.modules.keys()):
                if mod_name == "sp_lib" or mod_name.startswith("sp_lib."):
                    del sys.modules[mod_name]

        t2 = _sw_total.ElapsedMilliseconds
        from sp_lib import core, builders, ui
        t_imp = _sw_total.ElapsedMilliseconds - t2
        print("[LAUNCHER] imports={0} ms, resolve={1} ms, sig={2} ms, sp_import={3} ms, reload={4}".format(
            _T_IMPORTS_MS, t_resolve, t_sig, t_imp, need_reload
        ))
        core._LOADED_LIB_SIG = cur_sig
        core.reset_startup_timer(_sw_total.ElapsedMilliseconds)
        core.startup_mark("Launcher + sp_lib import")

        builders.bind_sc_api(globals())

        ui.run_app(default_base_dir=DEFAULT_BASE_DIR, local_base_dir=direct_data_base)

    _launch()
except Exception as _ex:
    import traceback
    _tb = traceback.format_exc()
    print("=== StandardParts_SC Launcher Error ===")
    print(_tb)
    try:
        import clr as _clr
        _clr.AddReference("System.Windows.Forms")
        import System.Windows.Forms as _WF
        _fmt_fn = globals().get("_launcher_exc_to_text", None)
        _err_msg = _fmt_fn(_ex) if _fmt_fn is not None else str(_ex)
        _WF.MessageBox.Show(
            u"Помилка запуску StandardParts_SC:\n" + _err_msg + u"\n\nДеталі у консолі Script Editor.",
            u"StandardParts SC"
        )
    except Exception:
        pass
finally:
    if ("_TRACE_DISABLED" in globals()) and _TRACE_DISABLED and ("_PREV_TRACE" in globals()) and _PREV_TRACE is not None:
        try:
            sys.settrace(_PREV_TRACE)
        except Exception:
            pass