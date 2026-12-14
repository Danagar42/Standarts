# Python Script, API Version = V252
# -*- coding: utf-8 -*-
"""
Live Bridge для підключення до вже відкритого вікна Ansys SpaceClaim 2025 R2.
Запустіть ОДИН РАЗ у Script Editor відкритого SpaceClaim.

Черга команд: !temp/sc_bridge/
  - cmd.py     -> виконується на UI-потоці всередині WriteBlock.ExecuteTask
  - result.txt -> результат (stdout + STATUS=OK/ERR)
  - ready.txt  -> маркер активного мосту
  - stop.flag  -> коректна зупинка таймера мосту
"""

import os
import sys
import traceback
import StringIO

import clr
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
import System
import System.IO as IO
import System.Text as Text
import System.Windows.Forms as WinForms


REPO_ROOT = u"D:\\Розробка\\StandartsBase"
BRIDGE_DIR = IO.Path.Combine(IO.Path.Combine(REPO_ROOT, u"!temp"), u"sc_bridge")
CMD_FILE = IO.Path.Combine(BRIDGE_DIR, u"cmd.py")
RESULT_FILE = IO.Path.Combine(BRIDGE_DIR, u"result.txt")
READY_FILE = IO.Path.Combine(BRIDGE_DIR, u"ready.txt")
STOP_FILE = IO.Path.Combine(BRIDGE_DIR, u"stop.flag")

_BRIDGE_SLOT_KEY = "SP_SC_LIVE_BRIDGE_TIMER_V1"


def _resolve_wb():
    wb = globals().get("WriteBlock", None)
    task_cls = globals().get("Task", None)
    if wb is not None and task_cls is not None:
        return (wb, task_cls)
    try:
        import SpaceClaim.Api.V252 as sc252
        return (
            wb or getattr(sc252, "WriteBlock", None),
            task_cls or getattr(sc252, "Task", None),
        )
    except Exception:
        return (wb, task_cls)


def _get_host_control():
    try:
        forms = WinForms.Application.OpenForms
        if forms is not None and forms.Count > 0:
            for i in range(forms.Count):
                frm = forms[i]
                if frm is not None and (not getattr(frm, "IsDisposed", False)) and bool(getattr(frm, "IsHandleCreated", False)):
                    return frm
    except Exception:
        pass
    return None


def _get_wpf_dispatcher():
    try:
        clr.AddReference("WindowsBase")
        clr.AddReference("PresentationFramework")
        import System.Windows as WpfWin
        app = getattr(WpfWin.Application, "Current", None)
        if app is not None and getattr(app, "Dispatcher", None) is not None:
            return app.Dispatcher
    except Exception:
        pass
    return None


def _exec_code(code_obj, exec_ns):
    exec(code_obj, exec_ns)


def _install_bridge_timer(sc_globals):
    try:
        if not IO.Directory.Exists(BRIDGE_DIR):
            IO.Directory.CreateDirectory(BRIDGE_DIR)

        old_timer = System.AppDomain.CurrentDomain.GetData(_BRIDGE_SLOT_KEY)
        if old_timer is not None:
            try:
                old_timer.Stop()
                old_timer.Dispose()
            except Exception:
                pass

        if IO.File.Exists(STOP_FILE):
            try:
                IO.File.Delete(STOP_FILE)
            except Exception:
                pass

        state = {"busy": False}
        timer = WinForms.Timer()
        timer.Interval = 450

        def _on_tick(sender, args):
            if state["busy"]:
                return
            if IO.File.Exists(STOP_FILE):
                try:
                    IO.File.Delete(STOP_FILE)
                except Exception:
                    pass
                try:
                    timer.Stop()
                    timer.Dispose()
                except Exception:
                    pass
                System.AppDomain.CurrentDomain.SetData(_BRIDGE_SLOT_KEY, None)
                try:
                    if IO.File.Exists(READY_FILE):
                        IO.File.Delete(READY_FILE)
                except Exception:
                    pass
                return

            if not IO.File.Exists(CMD_FILE):
                return

            state["busy"] = True
            timer.Stop()
            try:
                code_txt = IO.File.ReadAllText(CMD_FILE, Text.Encoding.UTF8)
                try:
                    IO.File.Delete(CMD_FILE)
                except Exception:
                    pass

                if REPO_ROOT not in sys.path:
                    sys.path.insert(0, REPO_ROOT)

                buf = StringIO.StringIO()
                old_out = sys.stdout
                exec_err = [None]

                def _run_payload():
                    try:
                        sys.stdout = buf
                        exec_ns = dict(sc_globals)
                        exec_ns["REPO_ROOT"] = REPO_ROOT
                        exec_ns["BRIDGE_DIR"] = BRIDGE_DIR
                        _exec_code(compile(code_txt, u"<sc_live_bridge>", "exec"), exec_ns)
                    except Exception:
                        exec_err[0] = traceback.format_exc()
                    finally:
                        sys.stdout = old_out

                wb, task_cls = _resolve_wb()
                if wb is not None and hasattr(wb, "ExecuteTask"):
                    if task_cls is not None:
                        wb.ExecuteTask(u"SC_LiveBridge", task_cls(_run_payload))
                    else:
                        wb.ExecuteTask(u"SC_LiveBridge", _run_payload)
                else:
                    _run_payload()

                out_lines = []
                out_s = buf.getvalue()
                if out_s:
                    out_lines.append(out_s.rstrip())
                if exec_err[0] is not None:
                    out_lines.append(u"STATUS=ERR")
                    out_lines.append(unicode(exec_err[0]))
                else:
                    out_lines.append(u"STATUS=OK")
                IO.File.WriteAllText(RESULT_FILE, u"\n".join(out_lines), Text.Encoding.UTF8)
            except Exception:
                try:
                    IO.File.WriteAllText(
                        RESULT_FILE,
                        u"STATUS=ERR\n" + unicode(traceback.format_exc()),
                        Text.Encoding.UTF8,
                    )
                except Exception:
                    pass
            finally:
                state["busy"] = False
                try:
                    timer.Start()
                except Exception:
                    pass

        timer.Tick += _on_tick
        System.AppDomain.CurrentDomain.SetData(_BRIDGE_SLOT_KEY, timer)
        timer.Start()

        pid = System.Diagnostics.Process.GetCurrentProcess().Id
        ready_txt = u"READY pid={0} time={1}\n".format(pid, System.DateTime.Now.ToString(u"yyyy-MM-dd HH:mm:ss"))
        IO.File.WriteAllText(READY_FILE, ready_txt, Text.Encoding.UTF8)
        WinForms.MessageBox.Show(u"SC_LiveBridge активовано!\nМожна повертатися в чат.", u"SC Live Bridge")
    except Exception:
        try:
            if not IO.Directory.Exists(BRIDGE_DIR):
                IO.Directory.CreateDirectory(BRIDGE_DIR)
            IO.File.WriteAllText(
                IO.Path.Combine(BRIDGE_DIR, u"bridge_start_err.txt"),
                unicode(traceback.format_exc()),
                Text.Encoding.UTF8,
            )
        except Exception:
            pass


def start_bridge():
    print(u"[SC_LiveBridge] Запуск мосту...")
    sc_globals = dict(globals())
    if bool(getattr(WinForms.Application, "MessageLoop", False)):
        _install_bridge_timer(sc_globals)
        return
    host = _get_host_control()
    if host is not None and hasattr(host, "BeginInvoke") and hasattr(System, "Action"):
        host.BeginInvoke(System.Action(lambda: _install_bridge_timer(sc_globals)))
        return
    disp = _get_wpf_dispatcher()
    if disp is not None and hasattr(System, "Action"):
        disp.BeginInvoke(System.Action(lambda: _install_bridge_timer(sc_globals)))
        return
    raise RuntimeError(u"Не знайдено активне вікно SpaceClaim (WinForms/WPF UI thread).")


try:
    start_bridge()
except Exception:
    try:
        if not IO.Directory.Exists(BRIDGE_DIR):
            IO.Directory.CreateDirectory(BRIDGE_DIR)
        IO.File.WriteAllText(
            IO.Path.Combine(BRIDGE_DIR, u"bridge_start_err.txt"),
            unicode(traceback.format_exc()),
            Text.Encoding.UTF8,
        )
    except Exception:
        pass
    raise
