# Python Script, API Version = V252
# -*- coding: utf-8 -*-
"""
StandardParts_SC — Генератор стандартних виробів для Ansys SpaceClaim (API V252).
Усі розміри та каталоги зберігаються виключно у зовнішніх файлах (data/catalog.json та *.csv),
із локальним кешуванням у %LOCALAPPDATA% для миттєвого запуску без затримок мережевого диска.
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

_startup_total_sw = Stopwatch()
_startup_step_sw = Stopwatch()
_startup_total_sw.Start()
_startup_step_sw.Start()


def startup_mark(label):
    """Виводить у консоль час виконання етапу та загальний час від старту скрипта (мс)."""
    print("[STARTUP] {0}: +{1} ms (total: {2} ms)".format(
        label, _startup_step_sw.ElapsedMilliseconds, _startup_total_sw.ElapsedMilliseconds
    ))
    _startup_step_sw.Restart()


import json
import math
import traceback
import clr
from System.Collections.Generic import List

clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
import System
import System.IO as IO
from System.IO import SearchOption
import System.Text as Text
import System.Windows.Forms as WinForms
import System.Drawing as Drawing
import System.Drawing.Drawing2D as Drawing2D
import System.Drawing.Text as DrawingText

_NET_JSON_SER = None
try:
    clr.AddReference("System.Web.Extensions")
    from System.Web.Script.Serialization import JavaScriptSerializer
    _NET_JSON_SER = JavaScriptSerializer()
    _NET_JSON_SER.MaxJsonLength = 67108864
except Exception:
    _NET_JSON_SER = None

print("[STARTUP] Trace hook: {0} (disabled={1}), .NET JSON: {2}".format(
    repr(_PREV_TRACE), _TRACE_DISABLED, _NET_JSON_SER is not None
))
startup_mark("CLR & imports")


# ==============================================================================
# 1. КОНСТАНТИ ТА УТИЛІТИ
# ==============================================================================
MM = 0.001
APP_TITLE = u"StandardParts SC (v0.5.1)"
DEFAULT_BASE_DIR = u"Y:\\Exchange\\Демиденко\\База\\Скрипти\\Стандартні вироби"

try:
    _STR_TYPE = basestring
except NameError:
    _STR_TYPE = str


def _clr_to_py(obj):
    """Конвертує .NET-результат JavaScriptSerializer у стандартні Python dict/list/float."""
    if obj is None or isinstance(obj, (_STR_TYPE, bool, int, float)):
        return obj
    if isinstance(obj, System.Decimal):
        return float(obj)
    if isinstance(obj, System.Collections.IDictionary):
        res = {}
        for kv in obj:
            res[kv.Key] = _clr_to_py(kv.Value)
        return res
    if isinstance(obj, System.Array) or isinstance(obj, System.Collections.IList):
        return [_clr_to_py(x) for x in obj]
    return obj


def fast_json_loads(txt):
    """Швидкий розбір JSON через скомпільований .NET JavaScriptSerializer із відкатом на json.loads."""
    if _NET_JSON_SER is not None:
        try:
            return _clr_to_py(_NET_JSON_SER.DeserializeObject(txt))
        except Exception:
            pass
    return json.loads(txt)
    size_lbl = to_unicode(row.get(u"size", u"?"))
    if key not in row:
        raise ValueError(u"У таблиці відсутня обов'язкова колонка '{0}' (рядок {1}).".format(
            to_unicode(key), size_lbl
        ))
    raw = row[key]
    if raw is None or (isinstance(raw, _STR_TYPE) and raw.strip() == u""):
        raise ValueError(u"Порожнє значення '{0}' у рядку '{1}'.".format(
            to_unicode(key), size_lbl
        ))
    try:
        val = float(to_unicode(raw).strip().replace(u",", u"."))
    except Exception:
        raise ValueError(u"Некоректне число '{0}' у колонці '{1}' (рядок '{2}').".format(
            to_unicode(raw), to_unicode(key), size_lbl
        ))
    if math.isnan(val) or math.isinf(val):
        raise ValueError(u"Недопустиме значення '{0}' (NaN/Inf) у колонці '{1}' (рядок '{2}').".format(
            to_unicode(raw), to_unicode(key), size_lbl
        ))
    if positive and not allow_zero and val <= 0.0:
        raise ValueError(u"Параметр '{0}'={1} має бути > 0 (рядок '{2}').".format(
            to_unicode(key), val, size_lbl
        ))
    if positive and allow_zero and val < 0.0:
        raise ValueError(u"Параметр '{0}'={1} не може бути від'ємним (рядок '{2}').".format(
            to_unicode(key), val, size_lbl
        ))
    return val


def opt_float(row, key, default=0.0, allow_zero=True):
    """Зчитування необов'язкового числового параметра (з перевіркою, якщо він заповнений)."""
    if key not in row:
        return float(default)
    raw = row[key]
    if raw is None or (isinstance(raw, _STR_TYPE) and raw.strip() == u""):
        return float(default)
    return req_float(row, key, positive=True, allow_zero=allow_zero)


def req_int(row, key, min_val=1):
    """Суворе зчитування цілого числа без тихого округлення дробів."""
    val_f = req_float(row, key, positive=(min_val > 0), allow_zero=(min_val == 0))
    if abs(val_f - round(val_f)) > 1e-6:
        raise ValueError(u"Параметр '{0}'={1} має бути цілим числом (рядок '{2}').".format(
            to_unicode(key), val_f, to_unicode(row.get(u"size", u"?"))
        ))
    val_i = int(round(val_f))
    if val_i < min_val:
        raise ValueError(u"Параметр '{0}'={1} має бути >= {2}.".format(
            to_unicode(key), val_i, min_val
        ))
    return val_i


def _get_parsed_faces(row):
    """Ліниве кешування розібраного JSON ущільнювальних поверхонь у рядку фланця."""
    if not row:
        return {}
    cached = row.get(u"_faces_parsed")
    if cached is not None:
        return cached
    faces_raw = to_unicode(row.get(u"faces_json", u"")).strip()
    if not faces_raw:
        parsed = {}
    else:
        parsed = fast_json_loads(faces_raw)
    try:
        row[u"_faces_parsed"] = parsed
    except Exception:
        pass
    return parsed


# ==============================================================================
# 2. ЗБЕРЕЖЕННЯ СТАНУ ТА ЛОКАЛЬНЕ КЕШУВАННЯ БАЗИ (%LOCALAPPDATA%)
# ==============================================================================
def get_app_data_root():
    local_app = System.Environment.GetFolderPath(
        System.Environment.SpecialFolder.LocalApplicationData
    )
    return IO.Path.Combine(local_app, u"StandardParts_SC")


def get_cache_dir():
    return IO.Path.Combine(get_app_data_root(), u"Database")


def sync_data_to_cache(source_base, cache_base):
    """
    Атомарно синхронізує папку data/ із мережевого джерела в локальний кеш:
    1) Копіює всі файли в тимчасову папку data_staging/.
    2) Перевіряє валідність catalog.json і цілісність скопійованих CSV.
    3) Підміняє робочу папку data/ із автоматичним відкатом у разі збою.
    """
    source_data = IO.Path.Combine(to_unicode(source_base), u"data")
    cache_base_u = to_unicode(cache_base)
    cache_data = IO.Path.Combine(cache_base_u, u"data")
    staging_data = IO.Path.Combine(cache_base_u, u"data_staging")
    backup_data = IO.Path.Combine(cache_base_u, u"data_backup")

    if not IO.Directory.Exists(source_data):
        raise IOError(u"Папка бази недоступна: " + source_data)

    catalog_src = IO.Path.Combine(source_data, u"catalog.json")
    if not IO.File.Exists(catalog_src):
        raise IOError(u"У базі відсутній catalog.json: " + catalog_src)

    if not IO.Directory.Exists(cache_base_u):
        IO.Directory.CreateDirectory(cache_base_u)

    if IO.Directory.Exists(staging_data):
        IO.Directory.Delete(staging_data, True)
    IO.Directory.CreateDirectory(staging_data)

    copied = 0
    try:
        files = IO.Directory.GetFiles(source_data, u"*", SearchOption.AllDirectories)
        prefix_len = len(source_data.rstrip(u"\\/")) + 1

        for src in files:
            rel = src[prefix_len:]
            dst = IO.Path.Combine(staging_data, rel)
            folder = IO.Path.GetDirectoryName(dst)
            if not IO.Directory.Exists(folder):
                IO.Directory.CreateDirectory(folder)
            IO.File.Copy(src, dst, True)
            copied += 1

        # Перевіряємо цілісність catalog.json у staging перед підміною робочого кешу
        staging_cat = IO.Path.Combine(staging_data, u"catalog.json")
        if not IO.File.Exists(staging_cat):
            raise IOError(u"Не вдалося скопіювати catalog.json у тимчасову папку.")

        parsed = fast_json_loads(read_text_smart(staging_cat))
        if not isinstance(parsed, dict) or "categories" not in parsed:
            raise ValueError(u"Некоректна структура catalog.json (відсутнє поле categories).")

        for cat in parsed.get("categories", []):
            for std in cat.get("standards", []):
                rel_csv = to_unicode(std.get("csv_file", u"")).replace(u"/", u"\\")
                if not rel_csv:
                    continue
                src_csv = IO.Path.Combine(source_data, rel_csv)
                stg_csv = IO.Path.Combine(staging_data, rel_csv)
                if IO.File.Exists(src_csv) and not IO.File.Exists(stg_csv):
                    raise IOError(u"Неповне копіювання таблиці стандарту: " + rel_csv)
                elif not IO.File.Exists(src_csv):
                    print(u"[WARN] У джерелі відсутній файл із catalog.json: " + rel_csv)

        # Підміна робочої папки data/ із відкатом до backup_data у разі помилки
        if IO.Directory.Exists(backup_data):
            IO.Directory.Delete(backup_data, True)

        moved_old = False
        try:
            if IO.Directory.Exists(cache_data):
                IO.Directory.Move(cache_data, backup_data)
                moved_old = True
            IO.Directory.Move(staging_data, cache_data)
        except Exception:
            if moved_old and not IO.Directory.Exists(cache_data) and IO.Directory.Exists(backup_data):
                try:
                    IO.Directory.Move(backup_data, cache_data)
                except Exception:
                    pass
            raise

        if IO.Directory.Exists(backup_data):
            try:
                IO.Directory.Delete(backup_data, True)
            except Exception:
                pass

        return copied
    except Exception:
        if IO.Directory.Exists(staging_data):
            try:
                IO.Directory.Delete(staging_data, True)
            except Exception:
                pass
        raise


class StateManager(object):
    """Зберігає та відновлює останній вибір користувача локально."""

    @staticmethod
    def _state_path():
        return IO.Path.Combine(get_app_data_root(), u"last_state.json")

    @staticmethod
    def load():
        path = StateManager._state_path()
        if not IO.File.Exists(path):
            return {}
        try:
            txt = read_text_smart(path)
            data = fast_json_loads(txt)
            return data if isinstance(data, dict) else {}
        except Exception as ex:
            print("[WARN] Не вдалося прочитати last_state.json: " + to_unicode(str(ex)))
            return {}

    @staticmethod
    def save(state_dict):
        try:
            path = StateManager._state_path()
            folder = IO.Path.GetDirectoryName(path)
            if not IO.Directory.Exists(folder):
                IO.Directory.CreateDirectory(folder)
            txt = json.dumps(state_dict, ensure_ascii=False, indent=2)
            IO.File.WriteAllText(path, to_unicode(txt), Text.UTF8Encoding(False))
        except Exception as ex:
            print("[WARN] Не вдалося зберегти last_state.json: " + to_unicode(str(ex)))


# ==============================================================================
# 3. МЕНЕДЖЕР ДАНИХ (CATALOG.JSON + CSV ІЗ КЕШУВАННЯМ ТА ІНДЕКСАЦІЄЮ)
# ==============================================================================
class DataManager(object):
    def __init__(self, base_dir):
        self.base_dir = to_unicode(base_dir)
        self.data_dir = IO.Path.Combine(self.base_dir, u"data")
        self.catalog = {}
        self.is_loaded = False
        self.status_message = u""
        self._csv_cache = {}
        self._csv_headers = {}
        self._flange_index_cache = {}
        self._flange_lazy_cache = {}
        self.reload(self.base_dir)

    def reload(self, new_base_dir=None):
        if new_base_dir is not None:
            self.base_dir = to_unicode(new_base_dir)
        self.data_dir = IO.Path.Combine(self.base_dir, u"data")
        self.catalog = {}
        self.is_loaded = False
        self._csv_cache = {}
        self._csv_headers = {}
        self._flange_index_cache = {}
        self._flange_lazy_cache = {}

        cat_path = IO.Path.Combine(self.data_dir, u"catalog.json")
        if not IO.File.Exists(cat_path):
            self.status_message = u"Не знайдено файл каталогу: " + cat_path
            return

        try:
            txt = read_text_smart(cat_path)
            parsed = fast_json_loads(txt)
            if not isinstance(parsed, dict) or "categories" not in parsed:
                self.status_message = u"Некоректна структура catalog.json (відсутнє поле categories)."
                return
            self.catalog = parsed
            self.is_loaded = True
            self.status_message = u"Каталог завантажено."
        except Exception as ex:
            self.status_message = u"Помилка читання catalog.json: " + to_unicode(str(ex))

    def get_categories(self):
        if not self.is_loaded:
            return []
        return [to_unicode(c.get("category", u"")) for c in self.catalog.get("categories", [])]

    def get_standards(self, cat_name):
        if not self.is_loaded:
            return []
        target = to_unicode(cat_name)
        for c in self.catalog.get("categories", []):
            if to_unicode(c.get("category", u"")) == target:
                return c.get("standards", [])
        return []

    def _resolve_csv_path(self, std_meta):
        rel_csv = to_unicode(std_meta.get("csv_file", u"")).replace(u"/", u"\\")
        if not rel_csv:
            return (u"", u"")
        return (rel_csv, IO.Path.Combine(self.data_dir, rel_csv))

    def get_standard_headers(self, std_meta):
        _, csv_path = self._resolve_csv_path(std_meta)
        return self._csv_headers.get(csv_path, [])

    def load_standard_rows(self, std_meta):
        rel_csv, csv_path = self._resolve_csv_path(std_meta)
        if not rel_csv:
            return ([], u"У catalog.json не вказано csv_file для стандарту.")

        if csv_path in self._csv_cache:
            return (self._csv_cache[csv_path], None)

        if not IO.File.Exists(csv_path):
            return ([], u"Не знайдено таблицю стандарту: " + rel_csv)

        try:
            txt = read_text_smart(csv_path)
            raw_lines = txt.splitlines()

            header_line = None
            data_start = 0
            for idx, ln in enumerate(raw_lines):
                s = ln.strip()
                if s and not s.startswith(u"#"):
                    header_line = s
                    data_start = idx + 1
                    break

            if header_line is None:
                return ([], u"Таблиця стандарту порожня: " + rel_csv)

            delim = u";" if u";" in header_line else u","
            headers = [h.strip() for h in header_line.split(delim)]
            if u"size" not in headers:
                return ([], u"У таблиці {0} відсутня обов'язкова колонка 'size'.".format(rel_csv))

            num_headers = len(headers)
            strip_fn = type(header_line).strip
            rows = []
            for line_num, ln in enumerate(raw_lines[data_start:], start=data_start + 1):
                s = ln.strip()
                if not s or s.startswith(u"#"):
                    continue
                vals = list(map(strip_fn, s.split(delim)))
                if len(vals) < num_headers:
                    return ([], u"Неповний рядок #{0} у файлі {1}.".format(line_num, rel_csv))
                row = dict(zip(headers, vals))
                if not row.get(u"size", u""):
                    continue
                rows.append(row)

            if not rows:
                return ([], u"Таблиця стандарту не містить рядків: " + rel_csv)

            self._csv_headers[csv_path] = headers
            self._csv_cache[csv_path] = rows
            return (rows, None)
        except Exception as ex:
            return ([], u"Помилка читання CSV ({0}): {1}".format(rel_csv, to_unicode(str(ex))))

    def load_flange_lazy(self, std_meta):
        """
        Ліниве індексування каталогу фланців: робить 1 швидкий прохід без парсингу всіх 18 колонок
        і зберігає сирі рядки згрупованими за pipe_label. Повний розбір у dict відбувається
        лише для 5-12 рядків обраної труби.
        """
        rel_csv, csv_path = self._resolve_csv_path(std_meta)
        if not rel_csv:
            return ([], u"У catalog.json не вказано csv_file для стандарту.")

        cached = self._flange_lazy_cache.get(csv_path)
        if cached is not None:
            return (cached["pipes"], None)

        if not IO.File.Exists(csv_path):
            return ([], u"Не знайдено таблицю стандарту: " + rel_csv)

        try:
            txt = read_text_smart(csv_path)
            raw_lines = txt.splitlines()

            header_line = None
            data_start = 0
            for idx, ln in enumerate(raw_lines):
                s = ln.strip()
                if s and not s.startswith(u"#"):
                    header_line = s
                    data_start = idx + 1
                    break

            if header_line is None:
                return ([], u"Таблиця стандарту порожня: " + rel_csv)

            delim = u";" if u";" in header_line else u","
            headers = [h.strip() for h in header_line.split(delim)]
            if u"size" not in headers or u"pipe_label" not in headers:
                return ([], u"У таблиці {0} відсутні обов'язкові колонки 'size'/'pipe_label'.".format(rel_csv))

            pipe_col = headers.index(u"pipe_label")
            max_split = pipe_col + 1
            pipes = []
            raw_by_pipe = {}

            for ln in raw_lines[data_start:]:
                if not ln or ln[0] == u"#":
                    continue
                parts = ln.split(delim, max_split)
                if len(parts) <= pipe_col:
                    continue
                lbl = parts[pipe_col].strip()
                if not lbl:
                    continue
                grp = raw_by_pipe.get(lbl)
                if grp is None:
                    pipes.append(lbl)
                    raw_by_pipe[lbl] = [ln]
                else:
                    grp.append(ln)

            if not pipes:
                return ([], u"Таблиця фланців не містить коректних рядків: " + rel_csv)

            self._csv_headers[csv_path] = headers
            self._flange_lazy_cache[csv_path] = {
                "headers": headers,
                "delim": delim,
                "strip_fn": type(header_line).strip,
                "pipes": pipes,
                "raw_by_pipe": raw_by_pipe,
                "parsed_by_pipe": {}
            }
            return (pipes, None)
        except Exception as ex:
            return ([], u"Помилка читання CSV фланців ({0}): {1}".format(rel_csv, to_unicode(str(ex))))

    def get_flange_pn_options_lazy(self, std_meta, pipe_label):
        """Розбирає й кешує рядки PN тільки для однієї обраної труби (5-12 рядків замість 600)."""
        _, csv_path = self._resolve_csv_path(std_meta)
        entry = self._flange_lazy_cache.get(csv_path)
        if entry is None:
            return []

        target = to_unicode(pipe_label).strip()
        parsed_cache = entry["parsed_by_pipe"]
        if target in parsed_cache:
            return parsed_cache[target]

        raw_lines = entry["raw_by_pipe"].get(target, [])
        headers = entry["headers"]
        num_headers = len(headers)
        delim = entry["delim"]
        strip_fn = entry["strip_fn"]

        matched = []
        pn_counts = {}
        for ln in raw_lines:
            vals = list(map(strip_fn, ln.strip().split(delim)))
            if len(vals) < num_headers:
                continue
            row = dict(zip(headers, vals))
            matched.append(row)
            pn_str = row.get(u"pressure", u"").strip()
            pn_counts[pn_str] = pn_counts.get(pn_str, 0) + 1

        opts = []
        for row in matched:
            pn_str = row.get(u"pressure", u"").strip()
            show_series = pn_counts.get(pn_str, 0) > 1
            opts.append((_format_flange_pn_label(row, show_series=show_series), row))

        parsed_cache[target] = opts
        return opts

    def get_flange_index(self, std_meta):
        """
        Будує та кешує індекс фланців для миттєвого O(1) перемикання Труба/DN -> Тиск PN:
        повертає (pipes_list, by_pipe_pn_options_dict).
        """
        _, csv_path = self._resolve_csv_path(std_meta)
        if csv_path in self._flange_index_cache:
            return self._flange_index_cache[csv_path]

        rows = self._csv_cache.get(csv_path, [])
        pipes = []
        by_pipe_rows = {}
        for row in rows:
            lbl = row.get(u"pipe_label", u"").strip()
            if not lbl:
                continue
            grp = by_pipe_rows.get(lbl)
            if grp is None:
                pipes.append(lbl)
                by_pipe_rows[lbl] = [row]
            else:
                grp.append(row)

        by_pipe_opts = {}
        for lbl, matched in by_pipe_rows.items():
            pn_counts = {}
            for row in matched:
                pn_str = row.get(u"pressure", u"").strip()
                pn_counts[pn_str] = pn_counts.get(pn_str, 0) + 1
            opts = []
            for row in matched:
                pn_str = row.get(u"pressure", u"").strip()
                show_series = pn_counts.get(pn_str, 0) > 1
                opts.append((_format_flange_pn_label(row, show_series=show_series), row))
            by_pipe_opts[lbl] = opts

        idx_data = (pipes, by_pipe_opts)
        self._flange_index_cache[csv_path] = idx_data
        return idx_data


# ==============================================================================
# 4. ЛОКАЛЬНА СИСТЕМА КООРДИНАТ ТА ГЕОМЕТРИЧНІ ПРИМІТИВИ (SPACECLAIM API V252)
# ==============================================================================
def _vec_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _vec_cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0]
    )


def _vec_norm(v):
    length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if length < 1e-12:
        raise ValueError(u"Нульовий напрямний вектор у LocalFrame.")
    return (v[0] / length, v[1] / length, v[2] / length)


class LocalFrame(object):
    """Права ортонормована локальна система координат для побудови деталей у мм."""

    def __init__(self, origin_mm=(0.0, 0.0, 0.0), z_axis=(0.0, 0.0, 1.0), x_hint=(1.0, 0.0, 0.0)):
        self.o = (float(origin_mm[0]), float(origin_mm[1]), float(origin_mm[2]))
        self.z = _vec_norm(z_axis)

        # Проєкція x_hint на площину, перпендикулярну до z
        xh = _vec_norm(x_hint)
        if abs(_vec_dot(xh, self.z)) > 0.999:
            xh = (0.0, 1.0, 0.0) if abs(self.z[1]) < 0.9 else (1.0, 0.0, 0.0)

        dot_xz = _vec_dot(xh, self.z)
        x_ortho = (xh[0] - dot_xz * self.z[0], xh[1] - dot_xz * self.z[1], xh[2] - dot_xz * self.z[2])
        self.x = _vec_norm(x_ortho)
        self.y = _vec_norm(_vec_cross(self.z, self.x))

        self.x_dir = Direction.Create(self.x[0], self.x[1], self.x[2])
        self.y_dir = Direction.Create(self.y[0], self.y[1], self.y[2])
        self.z_dir = Direction.Create(self.z[0], self.z[1], self.z[2])

    @staticmethod
    def world():
        return LocalFrame((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))

    def pt(self, lx_mm, ly_mm, lz_mm):
        wx = self.o[0] + lx_mm * self.x[0] + ly_mm * self.y[0] + lz_mm * self.z[0]
        wy = self.o[1] + lx_mm * self.x[1] + ly_mm * self.y[1] + lz_mm * self.z[1]
        wz = self.o[2] + lx_mm * self.x[2] + ly_mm * self.y[2] + lz_mm * self.z[2]
        return Point.Create(wx * MM, wy * MM, wz * MM)

    def frame_at(self, lx_mm, ly_mm, lz_mm):
        return Frame.Create(self.pt(lx_mm, ly_mm, lz_mm), self.x_dir, self.y_dir)

    def plane_xy(self, lz_mm):
        return Plane.Create(self.frame_at(0.0, 0.0, lz_mm))

    def plane_xz(self):
        return Plane.Create(Frame.Create(self.pt(0.0, 0.0, 0.0), self.x_dir, self.z_dir))

    def axis_z(self):
        return Line.Create(self.pt(0.0, 0.0, 0.0), self.z_dir)


class GeoPrimitives(object):
    """Базові 3D-примітиви в пам'яті ядра (Mod.Body), усі вхідні розміри в мм."""

    @staticmethod
    def _body_list(items):
        lst = List[Body]()
        for b in items:
            lst.Add(b)
        return lst

    @staticmethod
    def cylinder(lf, radius_mm, z0_mm, z1_mm, cx_mm=0.0, cy_mm=0.0):
        if radius_mm <= 0.0:
            raise ValueError(u"Радіус циліндра має бути > 0 (отримано {0}).".format(radius_mm))
        height = z1_mm - z0_mm
        if height <= 1e-6:
            raise ValueError(u"Висота циліндра має бути > 0 (z0={0}, z1={1}).".format(z0_mm, z1_mm))

        circle = Circle.Create(lf.frame_at(cx_mm, cy_mm, z0_mm), radius_mm * MM)
        segs = List[ITrimmedCurve]()
        segs.Add(CurveSegment.Create(circle))
        return Body.ExtrudeProfile(Profile(lf.plane_xy(z0_mm), segs), height * MM)

    @staticmethod
    def hollow_cylinder(lf, r_in_mm, r_out_mm, z0_mm, z1_mm, cx_mm=0.0, cy_mm=0.0):
        if r_in_mm <= 0.0 or r_out_mm <= 0.0:
            raise ValueError(u"Радіуси кільця мають бути > 0.")
        if r_in_mm >= r_out_mm:
            raise ValueError(u"Внутрішній радіус ({0}) має бути меншим за зовнішній ({1}).".format(r_in_mm, r_out_mm))
        outer = GeoPrimitives.cylinder(lf, r_out_mm, z0_mm, z1_mm, cx_mm, cy_mm)
        inner = GeoPrimitives.cylinder(lf, r_in_mm, z0_mm - 1.0, z1_mm + 1.0, cx_mm, cy_mm)
        outer.Subtract(GeoPrimitives._body_list([inner]))
        return outer

    @staticmethod
    def hex_prism(lf, s_flats_mm, z0_mm, z1_mm, cx_mm=0.0, cy_mm=0.0, rot_rad=0.0):
        if s_flats_mm <= 0.0:
            raise ValueError(u"Розмір під ключ S має бути > 0.")
        height = z1_mm - z0_mm
        if height <= 1e-6:
            raise ValueError(u"Висота шестигранника має бути > 0.")

        r_circ = s_flats_mm / math.sqrt(3.0)
        pts = []
        for k in range(6):
            ang = rot_rad + k * (math.pi / 3.0)
            pts.append(lf.pt(cx_mm + r_circ * math.cos(ang), cy_mm + r_circ * math.sin(ang), z0_mm))

        segs = List[ITrimmedCurve]()
        for k in range(6):
            segs.Add(CurveSegment.Create(pts[k], pts[(k + 1) % 6]))
        return Body.ExtrudeProfile(Profile(lf.plane_xy(z0_mm), segs), height * MM)

    @staticmethod
    def revolve_rz_profile(lf, pts_rz_mm):
        """
        Створює тіло обертання в пам'яті ядра (Body) із замкненого (r, z) профілю.
        Використовує ExtrudeType.ForceIndependent та try/finally для повної ізоляції
        від існуючих тіл сцени та гарантованого очищення тимчасової геометрії.
        """
        if not pts_rz_mm or len(pts_rz_mm) < 3:
            raise ValueError(u"Профіль обертання повинен містити щонайменше 3 точки.")

        # Очищення дублікатів сусідніх точок
        clean_pts = []
        for r_val, z_val in pts_rz_mm:
            if r_val < -1e-6:
                raise ValueError(u"Радіус r у профілі обертання не може бути від'ємним.")
            r_c = max(0.0, float(r_val))
            z_c = float(z_val)
            if not clean_pts or math.hypot(r_c - clean_pts[-1][0], z_c - clean_pts[-1][1]) > 1e-5:
                clean_pts.append((r_c, z_c))
        if len(clean_pts) > 1 and math.hypot(clean_pts[0][0] - clean_pts[-1][0], clean_pts[0][1] - clean_pts[-1][1]) <= 1e-5:
            clean_pts.pop()
        if len(clean_pts) < 3:
            raise ValueError(u"Вироджений профіль обертання (менше 3 унікальних точок).")

        segs = List[ITrimmedCurve]()
        n = len(clean_pts)
        for i in range(n):
            p1 = lf.pt(clean_pts[i][0], 0.0, clean_pts[i][1])
            p2 = lf.pt(clean_pts[(i + 1) % n][0], 0.0, clean_pts[(i + 1) % n][1])
            segs.Add(CurveSegment.Create(p1, p2))

        root = GetRootPart()
        existing = set(root.Bodies)
        temp_surf = None
        created_temps = []

        try:
            planar = Body.CreatePlanarBody(lf.plane_xz(), segs)
            temp_surf = DesignBody.Create(root, "_Temp_Rev_Surf", planar)

            opts = RevolveFaceOptions()
            opts.ExtrudeType = ExtrudeType.ForceIndependent
            res = RevolveFaces.Execute(
                FaceSelection.Create(temp_surf.Faces),
                lf.axis_z(),
                2.0 * math.pi,
                opts
            )

            rev_db = None
            if res is not None and hasattr(res, "CreatedBodies") and res.CreatedBodies.Count > 0:
                rev_db = res.CreatedBodies[0]
                for cb in res.CreatedBodies:
                    created_temps.append(cb)
            else:
                new_bodies = [b for b in root.Bodies if b not in existing and b != temp_surf]
                if not new_bodies:
                    raise RuntimeError(u"RevolveFaces не створив тіло обертання.")
                rev_db = new_bodies[-1]
                created_temps.extend(new_bodies)

            return rev_db.Shape.Copy()
        finally:
            to_delete = List[IDesignBody]()
            seen = set()
            for cand in [temp_surf] + created_temps:
                if cand is not None and cand not in seen:
                    seen.add(cand)
                    try:
                        if cand in root.Bodies:
                            to_delete.Add(cand)
                    except Exception:
                        pass
            if to_delete.Count > 0:
                try:
                    Delete.Execute(BodySelection.Create(to_delete))
                except Exception:
                    pass


# ==============================================================================
# 5. БУДІВЕЛЬНИКИ ДЕТАЛЕЙ, РЕЄСТР ТА CAE HELPER
# ==============================================================================
def build_flat_washer(lf, row, options):
    d_in = req_float(row, u"d_in")
    d_out = req_float(row, u"d_out")
    t_val = req_float(row, u"t")
    chamfer = opt_float(row, u"chamfer", 0.0, allow_zero=True)
    lod = options.get("lod", "FEA")

    if d_in >= d_out:
        raise ValueError(u"Для шайби d_in ({0}) має бути меншим за d_out ({1}).".format(d_in, d_out))

    r_in = 0.5 * d_in
    r_out = 0.5 * d_out

    if lod == "FULL" and chamfer > 1e-4:
        max_ch = min(t_val, r_out - r_in) - 0.05
        if chamfer >= max_ch:
            raise ValueError(u"Фаска ({0}) завелика для перерізу шайби (t={1}, dr={2}).".format(
                chamfer, t_val, r_out - r_in
            ))
        pts = [
            (r_in, 0.0),
            (r_out, 0.0),
            (r_out, t_val - chamfer),
            (r_out - chamfer, t_val),
            (r_in, t_val)
        ]
        body = GeoPrimitives.revolve_rz_profile(lf, pts)
    else:
        body = GeoPrimitives.hollow_cylinder(lf, r_in, r_out, 0.0, t_val)

    return [(u"Washer_" + to_unicode(row["size"]), body)]


def _build_hex_chamfer_cutters(lf, s_flats, z_bot, z_top, cut_bottom=True, cut_top=True):
    """
    Будує конічні різаки 30° для зняття фасок по кутах шестигранника.
    Початок фаски зміщено до 0.97*r_flat (реальний опорний поясок d_w за ГОСТ/ISO),
    що також усуває дотичні слівери ACIS на плоских гранях шестигранника.
    Якщо фаски двосторонні й не перекриваються, об'єднує їх в один С-подібний різак.
    """
    r_flat = 0.5 * s_flats
    r_start = 0.97 * r_flat
    r_hex = s_flats / math.sqrt(3.0)
    r_bridge = r_hex + max(0.4, 0.02 * s_flats)
    r_out = r_bridge + max(1.0, 0.05 * s_flats)
    tan30 = math.tan(math.radians(30.0))
    dz_bridge = (r_bridge - r_start) * tan30
    dz_out = (r_out - r_start) * tan30

    if cut_bottom and cut_top and (2.0 * dz_bridge < (z_top - z_bot) - 0.2):
        pts_c = [
            (r_start, z_top),
            (r_bridge, z_top - dz_bridge),
            (r_bridge, z_bot + dz_bridge),
            (r_start, z_bot),
            (r_start, z_bot - 1.0),
            (r_out, z_bot - 1.0),
            (r_out, z_top + 1.0),
            (r_start, z_top + 1.0)
        ]
        return [GeoPrimitives.revolve_rz_profile(lf, pts_c)]

    cutters = []
    if cut_top:
        pts_top = [
            (r_start, z_top),
            (r_out, z_top - dz_out),
            (r_out, z_top + 1.0),
            (r_start, z_top + 1.0)
        ]
        cutters.append(GeoPrimitives.revolve_rz_profile(lf, pts_top))

    if cut_bottom:
        pts_bot = [
            (r_start, z_bot),
            (r_out, z_bot + dz_out),
            (r_out, z_bot - 1.0),
            (r_start, z_bot - 1.0)
        ]
        cutters.append(GeoPrimitives.revolve_rz_profile(lf, pts_bot))

    return cutters


def build_hex_nut(lf, row, options):
    d_nom = req_float(row, u"d")
    s_flats = req_float(row, u"s")
    m_height = req_float(row, u"m")
    pitch = opt_float(row, u"pitch", 0.0, allow_zero=True)
    d_bore = opt_float(row, u"d_bore", 0.0, allow_zero=True)
    lod = options.get("lod", "FEA")

    if d_nom >= s_flats:
        raise ValueError(u"Для гайки діаметр d ({0}) має бути меншим за розмір під ключ S ({1}).".format(d_nom, s_flats))
    if d_bore > 0.0 and d_bore > d_nom:
        raise ValueError(u"Внутрішній діаметр отвору d_bore ({0}) не може перевищувати d ({1}).".format(d_bore, d_nom))

    nut_body = GeoPrimitives.hex_prism(lf, s_flats, 0.0, m_height)
    cutters = []

    if lod == "FULL":
        hole_d = d_bore if d_bore > 0.0 else max(0.5 * d_nom, d_nom - 1.0825 * pitch)
        r_bore = 0.5 * hole_d
        cutters.append(GeoPrimitives.cylinder(lf, r_bore, -1.0, m_height + 1.0))

        # Зовнішні конічні фаски 30° на обох торцях шестигранника
        cutters.extend(_build_hex_chamfer_cutters(lf, s_flats, 0.0, m_height, cut_bottom=True, cut_top=True))
        # Внутрішні західні фаски 45° (строгий кут 45° навіть при обмеженні по висоті)
        r_entry_raw = 0.5 * d_nom + (0.05 * pitch if pitch > 0.0 else 0.1)
        r_entry_raw = min(r_entry_raw, 0.5 * s_flats - 0.3)
        c_in = min(r_entry_raw - r_bore, 0.25 * m_height)
        if c_in > 0.05:
            r_entry = r_bore + c_in
            r_min = max(0.2, 0.5 * r_bore)
            ext = 0.5
            pts_in_bot = [
                (r_min, -ext),
                (r_entry + ext, -ext),
                (r_bore, c_in),
                (r_min, c_in)
            ]
            pts_in_top = [
                (r_min, m_height - c_in),
                (r_bore, m_height - c_in),
                (r_entry + ext, m_height + ext),
                (r_min, m_height + ext)
            ]
            cutters.append(GeoPrimitives.revolve_rz_profile(lf, pts_in_bot))
            cutters.append(GeoPrimitives.revolve_rz_profile(lf, pts_in_top))
    else:
        # FEA-режим: отвір по номінальному діаметру d для чистого контакту зі шпилькою
        cutters.append(GeoPrimitives.cylinder(lf, 0.5 * d_nom, -1.0, m_height + 1.0))

    nut_body.Subtract(GeoPrimitives._body_list(cutters))
    return [(u"Nut_" + to_unicode(row["size"]), nut_body)]


def build_hex_bolt(lf, row, options):
    d_nom = req_float(row, u"d")
    s_flats = req_float(row, u"s")
    k_head = req_float(row, u"k")
    d_eff = opt_float(row, u"d_eff", d_nom, allow_zero=False)
    length = float(options.get("length", 80.0))
    lod = options.get("lod", "FEA")
    use_d_eff = bool(options.get("use_d_eff", False))

    if d_nom >= s_flats:
        raise ValueError(u"Для болта d ({0}) має бути меншим за S ({1}).".format(d_nom, s_flats))
    if length <= 0.0:
        raise ValueError(u"Довжина болта L має бути > 0.")

    d_shank = d_eff if (lod == "FEA" and use_d_eff) else d_nom
    r_shank = 0.5 * d_shank

    # Головка в [-k_head; 0], опорна площина головки Z = 0, стержень у [0; length]
    head = GeoPrimitives.hex_prism(lf, s_flats, -k_head, 0.0)
    if lod == "FULL":
        head_cutters = _build_hex_chamfer_cutters(lf, s_flats, -k_head, 0.0, cut_bottom=True, cut_top=False)
        head.Subtract(GeoPrimitives._body_list(head_cutters))

    overlap = min(0.5, 0.5 * k_head)
    shank = GeoPrimitives.cylinder(lf, r_shank, -overlap, length)

    if lod == "FULL":
        c_tip = min(0.1 * d_nom, 0.25 * length, 3.0)
        if c_tip > 0.1:
            r_out = r_shank + 1.0
            pts_tip = [
                (r_shank - c_tip, length),
                (r_out, length - c_tip - 1.0),
                (r_out, length + 1.0),
                (r_shank - c_tip, length + 1.0)
            ]
            tip_cutter = GeoPrimitives.revolve_rz_profile(lf, pts_tip)
            shank.Subtract(GeoPrimitives._body_list([tip_cutter]))

    head.Unite(GeoPrimitives._body_list([shank]))
    return [(u"Bolt_{0}x{1}".format(to_unicode(row["size"]), int(round(length))), head)]


def build_stud(lf, row, options):
    d_nom = req_float(row, u"d")
    d_eff = opt_float(row, u"d_eff", d_nom, allow_zero=False)
    length = float(options.get("length", 140.0))
    lod = options.get("lod", "FEA")
    use_d_eff = bool(options.get("use_d_eff", False))

    if length <= 0.0:
        raise ValueError(u"Довжина шпильки L має бути > 0.")

    d_val = d_eff if (lod == "FEA" and use_d_eff) else d_nom
    r_val = 0.5 * d_val
    body = GeoPrimitives.cylinder(lf, r_val, 0.0, length)

    if lod == "FULL":
        c_end = min(0.1 * d_nom, 0.2 * length, 3.0)
        if c_end > 0.1:
            r_out = r_val + 1.0
            pts_bot = [
                (r_val - c_end, 0.0),
                (r_out, c_end + 1.0),
                (r_out, -1.0),
                (r_val - c_end, -1.0)
            ]
            pts_top = [
                (r_val - c_end, length),
                (r_out, length - c_end - 1.0),
                (r_out, length + 1.0),
                (r_val - c_end, length + 1.0)
            ]
            cutters = [
                GeoPrimitives.revolve_rz_profile(lf, pts_bot),
                GeoPrimitives.revolve_rz_profile(lf, pts_top)
            ]
            body.Subtract(GeoPrimitives._body_list(cutters))

    return [(u"Stud_{0}x{1}".format(to_unicode(row["size"]), int(round(length))), body)]


def compute_flange_rz_profile(row, face_id, lod):
    """
    Чистий Python-розрахунок замкненого (r, z) профілю фланця (мм) за ГОСТ 12820-80 / 12821-80
    та виконанням ущільнювальної поверхні за ГОСТ 12815-80 (виконання 0..9).
    Z = 0 на базовій поверхні фланця; тіло простягається до -b (або -h4 для комірцевих),
    елементи ущільнювальної поверхні — у +Z / -Z. Не використовує API SpaceClaim.
    """
    size_lbl = to_unicode(row.get(u"size", u"?"))
    bore = req_float(row, u"bore")
    d_outer = req_float(row, u"D")
    b_val = req_float(row, u"b")
    h4_val = opt_float(row, u"h4", 0.0, allow_zero=True)
    dm_val = opt_float(row, u"Dm", 0.0, allow_zero=True)
    dn_val = opt_float(row, u"Dn", 0.0, allow_zero=True)

    if bore >= d_outer:
        raise ValueError(u"Для фланця '{0}' bore ({1}) має бути меншим за D ({2}).".format(
            size_lbl, bore, d_outer
        ))

    r_bore = 0.5 * bore
    r_rim = 0.5 * d_outer
    face_str = to_unicode(face_id).strip()
    lod_norm = to_unicode(lod if lod is not None else u"FEA").strip().upper()
    full_lod = (lod_norm == u"FULL")

    if face_str == u"0":
        top_pts = [(r_bore, 0.0), (r_rim, 0.0)]
    else:
        faces = _get_parsed_faces(row)
        if not faces:
            raise ValueError(u"У рядку '{0}' відсутні дані faces_json.".format(size_lbl))
        if face_str not in faces:
            raise ValueError(u"Виконання '{0}' недоступне для типорозміру '{1}'.".format(
                face_str, size_lbl
            ))
        v = faces[face_str]
        top_pts = _flange_face_top_profile(size_lbl, face_str, v, r_bore, r_rim, full_lod)

    prev_r = r_bore - 1e-5
    for r_val, z_val in top_pts:
        if r_val < r_bore - 1e-5 or r_val > r_rim + 1e-5:
            raise ValueError(
                u"Точка профілю фланця '{0}' (виконання {1}) виходить за межі [bore/2; D/2]: r={2}.".format(
                    size_lbl, face_str, r_val
                )
            )
        if r_val < prev_r - 1e-5:
            raise ValueError(
                u"Порушено монотонність радіуса у профілі фланця '{0}' (виконання {1}).".format(
                    size_lbl, face_str
                )
            )
        if z_val <= -b_val + 1e-5:
            raise ValueError(
                u"Глибина виточки профілю '{0}' (виконання {1}) перевищує товщину диска b={2}.".format(
                    size_lbl, face_str, b_val
                )
            )
        prev_r = r_val

    pts = list(top_pts)
    pts.append((r_rim, -b_val))
    if h4_val > 0.0:
        if dm_val <= bore or dn_val <= bore or dm_val >= d_outer or dn_val >= d_outer:
            raise ValueError(u"Некоректні розміри коміра Dm/Dn для '{0}'.".format(size_lbl))
        if h4_val <= b_val:
            raise ValueError(u"Для комірцевого фланця '{0}' h4 ({1}) має бути > b ({2}).".format(
                size_lbl, h4_val, b_val
            ))
        pts.append((0.5 * dm_val, -b_val))
        pts.append((0.5 * dn_val, -h4_val))
        pts.append((r_bore, -h4_val))
    else:
        pts.append((r_bore, -b_val))

    return pts


def _flange_outer_step(pts, r_outer, h_val, r_rim, full_lod, size_lbl, face_str):
    """Додає зовнішню межу з'єднувального виступу з фаскою 45° (FULL) або сходинкою (FEA)."""
    pts.append((r_outer, h_val))
    if full_lod:
        r_bev = r_outer + h_val
        if r_bev >= r_rim - 1e-5:
            raise ValueError(
                u"Фаска виступу фланця '{0}' (виконання {1}) виходить за зовнішній діаметр.".format(
                    size_lbl, face_str
                )
            )
        pts.append((r_bev, 0.0))
    else:
        pts.append((r_outer, 0.0))


def _flange_face_top_profile(size_lbl, face_str, v, r_bore, r_rim, full_lod):
    """Будує верхній контур ущільнювальної поверхні (від r_bore до r_rim) для виконань 1..9."""
    required_map = {
        u"1": (u"D2", u"h"),
        u"2": (u"D4", u"h1"),
        u"3": (u"D6", u"D2", u"h", u"h2"),
        u"4": (u"D3", u"D4", u"h1"),
        u"5": (u"D5", u"D6", u"D2", u"h", u"h2"),
        u"6": (u"D7", u"D2", u"h"),
        u"7": (u"D8", u"D9", u"b2", u"r", u"h3", u"h"),
        u"8": (u"D3", u"D4", u"h1"),
        u"9": (u"D5", u"D6", u"D2", u"h", u"h2"),
    }
    if face_str not in required_map:
        raise ValueError(u"Невідоме виконання фланця '{0}' (рядок '{1}').".format(face_str, size_lbl))
    for k in required_map[face_str]:
        if k not in v or v[k] is None:
            raise ValueError(u"Для виконання '{0}' ({1}) відсутній параметр '{2}'.".format(
                face_str, size_lbl, k
            ))

    pts = []
    if face_str == u"1":
        r_d2 = 0.5 * float(v[u"D2"])
        h_val = float(v[u"h"])
        pts.append((r_bore, h_val))
        _flange_outer_step(pts, r_d2, h_val, r_rim, full_lod, size_lbl, face_str)
    elif face_str == u"2":
        r_d4 = 0.5 * float(v[u"D4"])
        h1_val = float(v[u"h1"])
        pts.append((r_bore, h1_val))
        pts.append((r_d4, h1_val))
        pts.append((r_d4, 0.0))
    elif face_str == u"3":
        r_d6 = 0.5 * float(v[u"D6"])
        r_d2 = 0.5 * float(v[u"D2"])
        h_val = float(v[u"h"])
        h2_val = float(v[u"h2"])
        z_bot = h_val - h2_val
        pts.append((r_bore, z_bot))
        pts.append((r_d6, z_bot))
        pts.append((r_d6, h_val))
        _flange_outer_step(pts, r_d2, h_val, r_rim, full_lod, size_lbl, face_str)
    elif face_str in (u"4", u"8"):
        r_d3 = 0.5 * float(v[u"D3"])
        r_d4 = 0.5 * float(v[u"D4"])
        h1_val = float(v[u"h1"])
        if r_d3 >= r_d4 - 1e-5:
            # Інверсія діаметрів у вихідному каталозі (наприклад, DN400 PN6.3 вик.4: D3 > D4) — безпечний відкат на гладке дзеркало
            return [(r_bore, 0.0), (r_rim, 0.0)]
        if r_d3 <= r_bore + 1e-5:
            # Внутрішня стінка шипа зрізана розточкою bore — перехід до гладкого кільця від r_bore
            pts.append((r_bore, h1_val))
        else:
            pts.append((r_bore, 0.0))
            pts.append((r_d3, 0.0))
            pts.append((r_d3, h1_val))
        pts.append((r_d4, h1_val))
        pts.append((r_d4, 0.0))
    elif face_str in (u"5", u"9"):
        r_d5 = 0.5 * float(v[u"D5"])
        r_d6 = 0.5 * float(v[u"D6"])
        r_d2 = 0.5 * float(v[u"D2"])
        h_val = float(v[u"h"])
        h2_val = float(v[u"h2"])
        z_bot = h_val - h2_val
        if r_d5 >= r_d6 - 1e-5:
            return [(r_bore, 0.0), (r_rim, 0.0)]
        if r_d5 <= r_bore + 1e-5:
            # Внутрішня кромка паза зрізана розточкою bore — перехід до впадини від r_bore
            pts.append((r_bore, z_bot))
        else:
            pts.append((r_bore, h_val))
            pts.append((r_d5, h_val))
            pts.append((r_d5, z_bot))
        pts.append((r_d6, z_bot))
        pts.append((r_d6, h_val))
        _flange_outer_step(pts, r_d2, h_val, r_rim, full_lod, size_lbl, face_str)
    elif face_str == u"6":
        r_d7 = 0.5 * float(v[u"D7"])
        r_d2 = 0.5 * float(v[u"D2"])
        h_val = float(v[u"h"])
        z_cone = h_val - (r_d7 - r_bore) * math.tan(20.5 * math.pi / 180.0)
        pts.append((r_bore, z_cone))
        if not full_lod:
            pts.append((r_d7, z_cone))
        pts.append((r_d7, h_val))
        _flange_outer_step(pts, r_d2, h_val, r_rim, full_lod, size_lbl, face_str)
    elif face_str == u"7":
        r_d8 = 0.5 * float(v[u"D8"])
        r_d9 = 0.5 * float(v[u"D9"])
        b2_val = float(v[u"b2"])
        r_arc = float(v[u"r"])
        h3_val = float(v[u"h3"])
        h_val = float(v[u"h"])
        half = 0.5 * b2_val
        pts.append((r_bore, h_val))
        pts.append((r_d8 - half, h_val))
        if full_lod:
            depth = h3_val - r_arc
            distance = math.hypot(half, depth)
            if distance <= r_arc:
                raise ValueError(u"Некоректний радіус канавки виконання 7 для '{0}'.".format(size_lbl))
            angle = math.atan2(depth, half) - math.acos(r_arc / distance)
            for i in range(17):
                theta = -math.pi - angle + (math.pi + 2.0 * angle) * (float(i) / 16.0)
                pts.append((r_d8 + r_arc * math.cos(theta), h_val - depth + r_arc * math.sin(theta)))
        else:
            half_bot = max(0.5, min(half - 0.1, half - h3_val * math.tan(23.0 * math.pi / 180.0)))
            pts.append((r_d8 - half_bot, h_val - h3_val))
            pts.append((r_d8 + half_bot, h_val - h3_val))
        pts.append((r_d8 + half, h_val))
        _flange_outer_step(pts, r_d9, h_val, r_rim, full_lod, size_lbl, face_str)

    pts.append((r_rim, 0.0))
    return pts


def _extract_stepped_intervals(pts, b_val, r_bore, r_rim):
    """
    Перевіряє, чи є замкнений (r, z) профіль фланця суто східчастим (без конусів/фасок/коміра).
    Якщо так — повертає список радіальних інтервалів [(r_a, r_b, z_top), ...] для побудови
    повністю в пам'яті без RevolveFaces.Execute; інакше повертає None.
    """
    if len(pts) < 4:
        return None
    # Нижня грань має бути плоскою (плоский фланець без коміра h4)
    if abs(pts[-2][0] - r_rim) > 1e-4 or abs(pts[-2][1] + b_val) > 1e-4:
        return None
    if abs(pts[-1][0] - r_bore) > 1e-4 or abs(pts[-1][1] + b_val) > 1e-4:
        return None

    top_pts = pts[:-2]
    if len(top_pts) < 2:
        return None

    intervals = []
    for i in range(len(top_pts) - 1):
        r1, z1 = top_pts[i]
        r2, z2 = top_pts[i + 1]
        dr = abs(r2 - r1)
        dz = abs(z2 - z1)
        if dr < 1e-5 and dz < 1e-5:
            continue
        if dr > 1e-5 and dz > 1e-5:
            # Похила ділянка (фаска 45°, конус вик. 6, канавка вик. 7) — потрібен Revolve
            return None
        if dr > 1e-5:
            if r2 < r1 - 1e-5:
                return None
            intervals.append((r1, r2, z1))

    if not intervals:
        return None
    if abs(intervals[0][0] - r_bore) > 1e-4 or abs(intervals[-1][1] - r_rim) > 1e-4:
        return None
    return intervals


def _build_stepped_flange_fast(lf, intervals, b_val, r_bore, r_rim, hole_cutters):
    """
    Швидка побудова східчастого (плоского) фланця виключно в оперативній пам'яті ядра (Body)
    без жодного RevolveFaces.Execute та проміжних транзакцій у документі SpaceClaim.
    """
    z_top_max = max([iv[2] for iv in intervals])
    base_body = GeoPrimitives.cylinder(lf, r_rim, -b_val, z_top_max)

    cutters = []
    for r_a, r_b, z_t in intervals:
        if z_t >= z_top_max - 1e-5:
            continue
        if abs(r_a - r_bore) < 1e-4:
            # Внутрішня впадина/виточка від отвору
            cutters.append(GeoPrimitives.cylinder(lf, r_b, z_t, z_top_max + 2.0))
        elif abs(r_b - r_rim) < 1e-4:
            # Понижена зовнішня полиця навколо виступу
            cutters.append(GeoPrimitives.hollow_cylinder(lf, r_a, r_rim + 2.0, z_t, z_top_max + 2.0))
        else:
            # Кільцевий паз (вик. 5 / 9)
            cutters.append(GeoPrimitives.hollow_cylinder(lf, r_a, r_b, z_t, z_top_max + 2.0))

    # Центральний отвір + усі болтові отвори віднімаються за одну пакетну операцію
    cutters.append(GeoPrimitives.cylinder(lf, r_bore, -b_val - 2.0, z_top_max + 2.0))
    if hole_cutters:
        cutters.extend(hole_cutters)

    base_body.Subtract(GeoPrimitives._body_list(cutters))
    return base_body


def build_flange(lf, row, options):
    sw = Stopwatch()
    sw.Start()

    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    flange_type = to_unicode(opts.get("flange_type", "")).strip().lower()
    face_id = to_unicode(opts.get("face", "")).strip()
    if not face_id:
        faces = _get_parsed_faces(row)
        if faces:
            faces_keys = sorted(faces.keys(), key=lambda k: int(k))
            face_id = u"1" if u"1" in faces_keys else (to_unicode(faces_keys[0]) if faces_keys else u"0")
        else:
            face_id = u"0"

    if flange_type == u"weld_neck" and opt_float(row, u"h4", 0.0, allow_zero=True) <= 0.0:
        raise ValueError(u"Для комірцевого фланця '{0}' відсутній розмір h4.".format(
            to_unicode(row.get(u"size", u"?"))
        ))

    bore = req_float(row, u"bore")
    d_outer = req_float(row, u"D")
    b_val = req_float(row, u"b")
    d1_val = req_float(row, u"D1")
    n_holes = req_int(row, u"n", min_val=1)
    d_hole = req_float(row, u"d")

    r_bore = 0.5 * bore
    r_rim = 0.5 * d_outer
    r_pitch = 0.5 * d1_val
    r_hole = 0.5 * d_hole

    pts = compute_flange_rz_profile(row, face_id, lod)
    t_prof = sw.ElapsedMilliseconds
    sw.Restart()

    max_z = max([p[1] for p in pts])
    z0 = -b_val - 2.0
    z1 = max_z + 2.0

    # Зсув на півкроку за ГОСТ 12815-80 (симетрично відносно головних осей X/Y
    # та без перетину шовної кромки тіла обертання при куті 0°)
    hole_cutters = []
    step_ang = 2.0 * math.pi / float(n_holes)
    for i in range(n_holes):
        ang = (float(i) + 0.5) * step_ang
        cx = r_pitch * math.cos(ang)
        cy = r_pitch * math.sin(ang)
        hole_cutters.append(GeoPrimitives.cylinder(lf, r_hole, z0, z1, cx, cy))
    t_holes = sw.ElapsedMilliseconds
    sw.Restart()

    intervals = _extract_stepped_intervals(pts, b_val, r_bore, r_rim)
    if intervals is not None:
        # Швидкий шлях: чиста побудова в пам'яті без RevolveFaces.Execute
        body = _build_stepped_flange_fast(lf, intervals, b_val, r_bore, r_rim, hole_cutters)
        t_solid = sw.ElapsedMilliseconds
        print("[BUILD] Flange {0} (fast-memory): profile={1} ms, holes({2})={3} ms, solid+sub={4} ms".format(
            to_unicode(row[u"size"]), t_prof, n_holes, t_holes, t_solid
        ))
    else:
        body = GeoPrimitives.revolve_rz_profile(lf, pts)
        t_rev = sw.ElapsedMilliseconds
        sw.Restart()
        if hole_cutters:
            body.Subtract(GeoPrimitives._body_list(hole_cutters))
        t_sub = sw.ElapsedMilliseconds
        print("[BUILD] Flange {0} (revolve): profile={1} ms, holes({2})={3} ms, revolve={4} ms, subtract={5} ms".format(
            to_unicode(row[u"size"]), t_prof, n_holes, t_holes, t_rev, t_sub
        ))

    return [(u"Flange_{0}_F{1}".format(to_unicode(row[u"size"]), face_id), body)]


BUILDER_REGISTRY = {
    "flat_washer": build_flat_washer,
    "hex_nut": build_hex_nut,
    "hex_bolt": build_hex_bolt,
    "stud": build_stud,
    "flange": build_flange
}


class CAEHelper(object):
    """Створення тіл у дереві побудови, призначення білого кольору та Named Selections."""

    @staticmethod
    def _set_white_color(design_bodies):
        if not design_bodies:
            return
        white = Drawing.Color.White
        try:
            b_list = List[IDesignBody]()
            for db in design_bodies:
                b_list.Add(db)
            sel = BodySelection.Create(b_list)
            try:
                opts = SetColorOptions()
                opts.RandomColor = False
                ColorHelper.SetColor(sel, white, opts)
                return
            except Exception:
                pass
            ColorHelper.SetColor(sel, white)
        except Exception:
            for db in design_bodies:
                try:
                    db.SetColor(None, white)
                except Exception:
                    pass

    @staticmethod
    def commit_bodies(group_name, body_items, create_component=True, create_ns=False):
        if not body_items:
            return []

        root = GetRootPart()
        target_part = root
        created_comp = None
        created_dbs = []

        try:
            if create_component:
                new_part = Part.Create(root.Document, to_unicode(group_name))
                created_comp = Component.Create(root, new_part)
                target_part = new_part

            for b_name, mod_body in body_items:
                db = DesignBody.Create(target_part, to_unicode(b_name), mod_body)
                created_dbs.append(db)

            CAEHelper._set_white_color(created_dbs)

            if create_ns and created_dbs:
                ns_list = List[IDesignBody]()
                for db in created_dbs:
                    ns_list.Add(db)
                BodySelection.Create(ns_list).CreateAGroup(u"NS_" + to_unicode(group_name))

            return created_dbs
        except Exception:
            if created_comp is not None:
                try:
                    Delete.Execute(ComponentSelection.Create(created_comp))
                except Exception:
                    pass
            elif created_dbs:
                try:
                    del_list = List[IDesignBody]()
                    for db in created_dbs:
                        del_list.Add(db)
                    Delete.Execute(BodySelection.Create(del_list))
                except Exception:
                    pass
            raise


FLANGE_FACE_LABELS = {
    u"0": u"0 — Гладкий (без виступу)",
    u"1": u"1 — З'єднувальний виступ",
    u"2": u"2 — Виступ",
    u"3": u"3 — Западина",
    u"4": u"4 — Шип",
    u"5": u"5 — Паз",
    u"6": u"6 — Під лінзову прокладку",
    u"7": u"7 — Під прокладку овального перерізу",
    u"8": u"8 — Шип під фторопластову прокладку",
    u"9": u"9 — Паз під фторопластову прокладку",
}


def get_flange_pipe_options(rows):
    """Повертає впорядкований список унікальних міток труб (pipe_label) з рядків каталогу фланців."""
    pipes = []
    seen = set()
    for row in (rows or []):
        lbl = to_unicode(row.get(u"pipe_label", u"")).strip()
        if lbl and lbl not in seen:
            seen.add(lbl)
            pipes.append(lbl)
    return pipes


def _format_flange_pn_label(row, show_series=True):
    pn_str = to_unicode(row.get(u"pressure", u"")).strip()
    ser_str = to_unicode(row.get(u"series", u"")).strip()
    if show_series and ser_str and ser_str != u"1/2":
        return u"{0} МПа (Ряд {1})".format(pn_str, ser_str)
    return u"{0} МПа".format(pn_str)


def get_flange_pn_options(rows, pipe_label):
    """Повертає список кортежів (display_label, row_dict) для обраної труби."""
    target = to_unicode(pipe_label).strip()
    matched = []
    pn_counts = {}
    for row in (rows or []):
        if to_unicode(row.get(u"pipe_label", u"")).strip() == target:
            matched.append(row)
            pn_str = to_unicode(row.get(u"pressure", u"")).strip()
            pn_counts[pn_str] = pn_counts.get(pn_str, 0) + 1
    opts = []
    for row in matched:
        pn_str = to_unicode(row.get(u"pressure", u"")).strip()
        show_series = pn_counts.get(pn_str, 0) > 1
        opts.append((_format_flange_pn_label(row, show_series=show_series), row))
    return opts


def get_flange_face_options(row):
    """Повертає список доступних виконань ущільнювальної поверхні: [(face_id, display_label), ...]."""
    opts = [(u"0", FLANGE_FACE_LABELS[u"0"])]
    if not row:
        return opts
    faces_dict = _get_parsed_faces(row)
    if isinstance(faces_dict, dict):
        for fid in sorted(faces_dict.keys(), key=lambda k: int(k)):
            fid_str = to_unicode(fid).strip()
            if fid_str == u"0":
                continue
            opts.append((fid_str, FLANGE_FACE_LABELS.get(fid_str, fid_str)))
    return opts


def resolve_flange_row(rows, pipe_label, pn_label=None):
    """Знаходить рядок фланця за міткою труби та опційною міткою тиску/ряду."""
    pn_opts = get_flange_pn_options(rows, pipe_label)
    if not pn_opts:
        return None
    if pn_label is None or to_unicode(pn_label).strip() == u"":
        return pn_opts[0][1]
    target_pn = to_unicode(pn_label).strip()
    for lbl, row in pn_opts:
        if lbl == target_pn:
            return row
    return None


# ==============================================================================
# 6. ВЕКТОРНЕ ПРЕВ'Ю (GDI+) ТА СУЧАСНИЙ ГРАФІЧНИЙ ІНТЕРФЕЙС (WINFORMS)
# ==============================================================================
class UITheme(object):
    """Палітра кольорів і шрифтів у стилі сучасних CAD-інструментів."""
    BG_APP = Drawing.Color.FromArgb(242, 245, 249)
    BG_HEADER = Drawing.Color.FromArgb(26, 36, 51)
    BG_HEADER_BTN = Drawing.Color.FromArgb(40, 54, 74)
    BG_HEADER_BTN_HOVER = Drawing.Color.FromArgb(56, 74, 100)
    BORDER_HEADER_BTN = Drawing.Color.FromArgb(78, 97, 124)

    CARD_BG = Drawing.Color.White
    CARD_BORDER = Drawing.Color.FromArgb(216, 223, 232)
    DIVIDER = Drawing.Color.FromArgb(228, 233, 240)

    ACCENT = Drawing.Color.FromArgb(0, 114, 206)
    ACCENT_HOVER = Drawing.Color.FromArgb(0, 94, 174)
    ACCENT_SOFT = Drawing.Color.FromArgb(232, 243, 252)

    BTN_SEC_BG = Drawing.Color.FromArgb(245, 247, 250)
    BTN_SEC_HOVER = Drawing.Color.FromArgb(231, 237, 244)
    BTN_SEC_BORDER = Drawing.Color.FromArgb(202, 211, 222)

    TEXT_PRIMARY = Drawing.Color.FromArgb(28, 37, 48)
    TEXT_SECONDARY = Drawing.Color.FromArgb(95, 109, 126)
    TEXT_HEADER_SUB = Drawing.Color.FromArgb(164, 180, 200)

    STATUS_OK = Drawing.Color.FromArgb(22, 128, 61)
    STATUS_ERR = Drawing.Color.FromArgb(185, 28, 28)
    STATUS_INFO = Drawing.Color.FromArgb(3, 105, 161)

    PREVIEW_BG = Drawing.Color.FromArgb(250, 252, 255)
    PREVIEW_GRID = Drawing.Color.FromArgb(236, 241, 247)
    PREVIEW_FILL = Drawing.Color.FromArgb(223, 234, 246)
    PREVIEW_FILL_ALT = Drawing.Color.FromArgb(238, 244, 250)
    PREVIEW_LINE = Drawing.Color.FromArgb(35, 53, 74)
    PREVIEW_AXIS = Drawing.Color.FromArgb(210, 82, 82)
    PREVIEW_DIM = Drawing.Color.FromArgb(0, 102, 184)


class PartPreviewRenderer(object):
    """Малює інженерний 2D-ескіз обраної деталі з розмірними лініями та штриховкою засобами GDI+."""

    @staticmethod
    def _pts(coords):
        return System.Array[Drawing.PointF]([Drawing.PointF(float(x), float(y)) for x, y in coords])

    @staticmethod
    def _fmt(val):
        if abs(val - round(val)) < 1e-4:
            return u"{0}".format(int(round(val)))
        return u"{0:.2f}".format(val).rstrip(u"0").rstrip(u".")

    @staticmethod
    def _safe_num(row, key, default=0.0):
        try:
            return opt_float(row, key, default, allow_zero=True)
        except Exception:
            return float(default)

    @staticmethod
    def _draw_arrow(g, brush, tip_x, tip_y, dir_x, dir_y, length=5.5, half_w=2.0):
        """Малює зафарбовану стрілку, направлену в точку (tip_x, tip_y) вздовж вектора (dir_x, dir_y)."""
        bx = tip_x - dir_x * length
        by = tip_y - dir_y * length
        px = -dir_y * half_w
        py = dir_x * half_w
        pts = PartPreviewRenderer._pts([
            (tip_x, tip_y),
            (bx + px, by + py),
            (bx - px, by - py)
        ])
        g.FillPolygon(brush, pts)

    @staticmethod
    def _draw_dim_h(g, pen_dim, brush_dim, font_dim, sf_center,
                    x1, x2, y_dim, y_ref1, y_ref2, text, text_above=True):
        """Горизонтальний креслярський розмір із виносними лініями, стрілками та центрованим текстом."""
        x1 = float(x1)
        x2 = float(x2)
        y_dim = float(y_dim)
        y_ref1 = float(y_ref1)
        y_ref2 = float(y_ref2)
        if x1 > x2:
            x1, x2 = x2, x1
            y_ref1, y_ref2 = y_ref2, y_ref1

        for rx, ry in ((x1, y_ref1), (x2, y_ref2)):
            sgn = -1.0 if y_dim < ry else 1.0
            y_start = ry + sgn * 1.5
            y_end = y_dim + sgn * 3.5
            g.DrawLine(pen_dim, rx, y_start, rx, y_end)

        span = x2 - x1
        if span >= 22.0:
            g.DrawLine(pen_dim, x1, y_dim, x2, y_dim)
            PartPreviewRenderer._draw_arrow(g, brush_dim, x1, y_dim, -1.0, 0.0)
            PartPreviewRenderer._draw_arrow(g, brush_dim, x2, y_dim, 1.0, 0.0)
        else:
            ext = 9.0
            g.DrawLine(pen_dim, x1 - ext, y_dim, x2 + ext, y_dim)
            PartPreviewRenderer._draw_arrow(g, brush_dim, x1, y_dim, 1.0, 0.0)
            PartPreviewRenderer._draw_arrow(g, brush_dim, x2, y_dim, -1.0, 0.0)

        cx = 0.5 * (x1 + x2)
        ty = (y_dim - 15.0) if text_above else (y_dim + 3.0)
        g.DrawString(text, font_dim, brush_dim, Drawing.PointF(cx, ty), sf_center)

    @staticmethod
    def _draw_dim_v(g, pen_dim, brush_dim, font_dim, sf_text,
                    y1, y2, x_dim, x_ref1, x_ref2, text, text_left=True):
        """Вертикальний креслярський розмір із виносними лініями, стрілками та текстом."""
        y1 = float(y1)
        y2 = float(y2)
        x_dim = float(x_dim)
        x_ref1 = float(x_ref1)
        x_ref2 = float(x_ref2)
        if y1 > y2:
            y1, y2 = y2, y1
            x_ref1, x_ref2 = x_ref2, x_ref1

        for rx, ry in ((x_ref1, y1), (x_ref2, y2)):
            sgn = -1.0 if x_dim < rx else 1.0
            x_start = rx + sgn * 1.5
            x_end = x_dim + sgn * 3.5
            g.DrawLine(pen_dim, x_start, ry, x_end, ry)

        span = y2 - y1
        if span >= 22.0:
            g.DrawLine(pen_dim, x_dim, y1, x_dim, y2)
            PartPreviewRenderer._draw_arrow(g, brush_dim, x_dim, y1, 0.0, -1.0)
            PartPreviewRenderer._draw_arrow(g, brush_dim, x_dim, y2, 0.0, 1.0)
        else:
            ext = 9.0
            g.DrawLine(pen_dim, x_dim, y1 - ext, x_dim, y2 + ext)
            PartPreviewRenderer._draw_arrow(g, brush_dim, x_dim, y1, 0.0, 1.0)
            PartPreviewRenderer._draw_arrow(g, brush_dim, x_dim, y2, 0.0, -1.0)

        cy = 0.5 * (y1 + y2)
        tx = (x_dim - 3.5) if text_left else (x_dim + 3.5)
        g.DrawString(text, font_dim, brush_dim, Drawing.PointF(tx, cy - 6.5), sf_text)

    @staticmethod
    def render(g, width, height, builder_key, row, lod, length_val, extra=None):
        g.SmoothingMode = Drawing2D.SmoothingMode.AntiAlias
        g.PixelOffsetMode = Drawing2D.PixelOffsetMode.HighQuality
        g.TextRenderingHint = DrawingText.TextRenderingHint.ClearTypeGridFit
        g.Clear(UITheme.PREVIEW_BG)

        pen_grid = Drawing.Pen(UITheme.PREVIEW_GRID, 1.0)
        pen_main = Drawing.Pen(UITheme.PREVIEW_LINE, 1.5)
        pen_thin_geo = Drawing.Pen(Drawing.Color.FromArgb(100, 118, 140), 0.9)
        pen_hidden = Drawing.Pen(Drawing.Color.FromArgb(120, 136, 156), 0.95)
        pen_hidden.DashStyle = Drawing2D.DashStyle.Dash
        pen_dim = Drawing.Pen(UITheme.PREVIEW_DIM, 0.95)
        pen_axis = Drawing.Pen(UITheme.PREVIEW_AXIS, 0.95)
        pen_axis.DashStyle = Drawing2D.DashStyle.DashDot

        brush_fill = Drawing.SolidBrush(UITheme.PREVIEW_FILL)
        brush_fill_alt = Drawing.SolidBrush(UITheme.PREVIEW_FILL_ALT)
        brush_hatch = Drawing2D.HatchBrush(
            Drawing2D.HatchStyle.BackwardDiagonal,
            Drawing.Color.FromArgb(152, 178, 206),
            UITheme.PREVIEW_FILL
        )
        brush_dim = Drawing.SolidBrush(UITheme.PREVIEW_DIM)
        brush_muted = Drawing.SolidBrush(UITheme.TEXT_SECONDARY)
        font_dim = Drawing.Font("Segoe UI", 8.0, Drawing.FontStyle.Bold)
        font_sub = Drawing.Font("Segoe UI", 7.8)
        sf_center = Drawing.StringFormat()
        sf_center.Alignment = Drawing.StringAlignment.Center
        sf_center.LineAlignment = Drawing.StringAlignment.Near

        res_ctx = {
            "pen_main": pen_main,
            "pen_thin_geo": pen_thin_geo,
            "pen_hidden": pen_hidden,
            "pen_dim": pen_dim,
            "pen_axis": pen_axis,
            "brush_fill": brush_fill,
            "brush_fill_alt": brush_fill_alt,
            "brush_hatch": brush_hatch,
            "brush_dim": brush_dim,
            "brush_muted": brush_muted,
            "font_dim": font_dim,
            "font_sub": font_sub,
            "sf_center": sf_center
        }

        try:
            step = 18
            for x in range(step, width, step):
                g.DrawLine(pen_grid, float(x), 0.0, float(x), float(height))
            for y in range(step, height, step):
                g.DrawLine(pen_grid, 0.0, float(y), float(width), float(y))

            if not row or not builder_key:
                g.DrawString(
                    u"Оберіть деталь для перегляду",
                    font_sub, brush_muted,
                    Drawing.PointF(width * 0.5, height * 0.45), sf_center
                )
                return

            if builder_key == "flat_washer":
                PartPreviewRenderer._draw_washer(g, width, height, row, lod, res_ctx)
            elif builder_key == "hex_nut":
                PartPreviewRenderer._draw_nut(g, width, height, row, lod, res_ctx)
            elif builder_key == "hex_bolt":
                PartPreviewRenderer._draw_bolt(g, width, height, row, lod, length_val, res_ctx)
            elif builder_key == "stud":
                PartPreviewRenderer._draw_stud(g, width, height, row, lod, length_val, res_ctx)
            elif builder_key == "flange":
                face_id = u"0"
                if isinstance(extra, dict) and extra.get("face_id") is not None:
                    face_id = to_unicode(extra.get("face_id")).strip() or u"0"
                PartPreviewRenderer._draw_flange(g, width, height, row, lod, face_id, res_ctx)
            else:
                g.DrawString(
                    u"Ескіз для цього типу відсутній",
                    font_sub, brush_muted,
                    Drawing.PointF(width * 0.5, height * 0.45), sf_center
                )
        except Exception:
            g.DrawString(
                u"Помилка відображення ескізу",
                font_sub, brush_muted,
                Drawing.PointF(width * 0.5, height * 0.45), sf_center
            )
        finally:
            for obj in (
                pen_grid, pen_main, pen_thin_geo, pen_hidden, pen_dim, pen_axis,
                brush_fill, brush_fill_alt, brush_hatch, brush_dim, brush_muted,
                font_dim, font_sub, sf_center
            ):
                try:
                    obj.Dispose()
                except Exception:
                    pass

    @staticmethod
    def _draw_washer(g, w, h, row, lod, ctx):
        d_in = PartPreviewRenderer._safe_num(row, u"d_in", 20.0)
        d_out = PartPreviewRenderer._safe_num(row, u"d_out", 40.0)
        t_val = PartPreviewRenderer._safe_num(row, u"t", 4.0)
        ch_val = PartPreviewRenderer._safe_num(row, u"chamfer", 0.0)
        has_ch = (lod == "FULL" and ch_val > 1e-4)

        pen_main = ctx["pen_main"]
        pen_thin = ctx["pen_thin_geo"]
        pen_dim = ctx["pen_dim"]
        pen_axis = ctx["pen_axis"]
        brush_fill = ctx["brush_fill"]
        brush_hatch = ctx["brush_hatch"]
        brush_dim = ctx["brush_dim"]
        brush_muted = ctx["brush_muted"]
        font_dim = ctx["font_dim"]
        font_sub = ctx["font_sub"]
        sf = ctx["sf_center"]

        cx1 = float(w) * 0.29
        cy = float(h) * 0.515
        r_out_px = min(float(w) * 0.19, float(h) * 0.225)
        ratio = max(0.30, min(0.72, d_in / d_out if d_out > 0 else 0.5))
        r_in_px = r_out_px * ratio

        g.FillEllipse(brush_fill, cx1 - r_out_px, cy - r_out_px, 2.0 * r_out_px, 2.0 * r_out_px)
        g.DrawEllipse(pen_main, cx1 - r_out_px, cy - r_out_px, 2.0 * r_out_px, 2.0 * r_out_px)

        bg_brush = Drawing.SolidBrush(UITheme.PREVIEW_BG)
        try:
            g.FillEllipse(bg_brush, cx1 - r_in_px, cy - r_in_px, 2.0 * r_in_px, 2.0 * r_in_px)
        finally:
            bg_brush.Dispose()
        g.DrawEllipse(pen_main, cx1 - r_in_px, cy - r_in_px, 2.0 * r_in_px, 2.0 * r_in_px)

        if has_ch:
            r_ch = r_out_px - max(3.5, (r_out_px - r_in_px) * 0.24)
            g.DrawEllipse(pen_thin, cx1 - r_ch, cy - r_ch, 2.0 * r_ch, 2.0 * r_ch)

        g.DrawLine(pen_axis, cx1 - r_out_px - 7.0, cy, cx1 + r_out_px + 7.0, cy)
        g.DrawLine(pen_axis, cx1, cy - r_out_px - 7.0, cx1, cy + r_out_px + 7.0)

        PartPreviewRenderer._draw_dim_h(
            g, pen_dim, brush_dim, font_dim, sf,
            cx1 - r_out_px, cx1 + r_out_px, 28.0, cy, cy,
            u"Ø" + PartPreviewRenderer._fmt(d_out), text_above=True
        )
        PartPreviewRenderer._draw_dim_h(
            g, pen_dim, brush_dim, font_dim, sf,
            cx1 - r_in_px, cx1 + r_in_px, float(h) - 30.0, cy, cy,
            u"Ø" + PartPreviewRenderer._fmt(d_in), text_above=False
        )

        cx2 = float(w) * 0.76
        t_px = max(12.0, min(28.0, r_out_px * 2.0 * (t_val / d_out if d_out > 0 else 0.15) * 1.6))
        x_l = cx2 - t_px * 0.5
        x_r = cx2 + t_px * 0.5
        ch_px = min(t_px * 0.42, (r_out_px - r_in_px) * 0.42) if has_ch else 0.0

        top_poly = PartPreviewRenderer._pts([
            (x_l, cy - r_in_px),
            (x_l, cy - r_out_px),
            (x_r - ch_px, cy - r_out_px),
            (x_r, cy - r_out_px + ch_px),
            (x_r, cy - r_in_px)
        ])
        bot_poly = PartPreviewRenderer._pts([
            (x_l, cy + r_in_px),
            (x_l, cy + r_out_px),
            (x_r - ch_px, cy + r_out_px),
            (x_r, cy + r_out_px - ch_px),
            (x_r, cy + r_in_px)
        ])
        g.FillPolygon(brush_hatch, top_poly)
        g.DrawPolygon(pen_main, top_poly)
        g.FillPolygon(brush_hatch, bot_poly)
        g.DrawPolygon(pen_main, bot_poly)

        g.DrawLine(pen_main, x_l, cy - r_in_px, x_l, cy + r_in_px)
        g.DrawLine(pen_main, x_r, cy - r_in_px, x_r, cy + r_in_px)
        g.DrawLine(pen_axis, x_l - 11.0, cy, x_r + 11.0, cy)

        PartPreviewRenderer._draw_dim_h(
            g, pen_dim, brush_dim, font_dim, sf,
            x_l, x_r, 28.0, cy - r_out_px, cy - r_out_px,
            u"t=" + PartPreviewRenderer._fmt(t_val), text_above=True
        )
        if has_ch:
            g.DrawString(
                u"c=" + PartPreviewRenderer._fmt(ch_val) + u"×45°",
                font_dim, brush_dim, Drawing.PointF(cx2, float(h) - 27.0), sf
            )
        else:
            g.DrawString(
                u"без фаски",
                font_sub, brush_muted, Drawing.PointF(cx2, float(h) - 26.0), sf
            )

    @staticmethod
    def _draw_nut(g, w, h, row, lod, ctx):
        d_val = PartPreviewRenderer._safe_num(row, u"d", 24.0)
        s_val = PartPreviewRenderer._safe_num(row, u"s", 36.0)
        h_val = PartPreviewRenderer._safe_num(row, u"m", 19.0)
        is_full = (lod == "FULL")

        pen_main = ctx["pen_main"]
        pen_thin = ctx["pen_thin_geo"]
        pen_hidden = ctx["pen_hidden"]
        pen_dim = ctx["pen_dim"]
        pen_axis = ctx["pen_axis"]
        brush_fill = ctx["brush_fill"]
        brush_fill_alt = ctx["brush_fill_alt"]
        brush_dim = ctx["brush_dim"]
        brush_muted = ctx["brush_muted"]
        font_dim = ctx["font_dim"]
        font_sub = ctx["font_sub"]
        sf = ctx["sf_center"]

        cx1 = float(w) * 0.29
        cy = float(h) * 0.515
        r_circ = min(float(w) * 0.19, float(h) * 0.225)
        r_flat = r_circ * math.cos(math.pi / 6.0)

        hex_coords = []
        for k in range(6):
            ang = k * (math.pi / 3.0) + math.pi / 6.0
            hex_coords.append((cx1 + r_circ * math.cos(ang), cy + r_circ * math.sin(ang)))
        hex_poly = PartPreviewRenderer._pts(hex_coords)
        g.FillPolygon(brush_fill, hex_poly)
        g.DrawPolygon(pen_main, hex_poly)

        if is_full:
            r_ch = 0.97 * r_flat
            g.DrawEllipse(pen_thin, cx1 - r_ch, cy - r_ch, 2.0 * r_ch, 2.0 * r_ch)

        r_hole = r_flat * max(0.32, min(0.72, d_val / s_val if s_val > 0 else 0.6))
        bg_brush = Drawing.SolidBrush(UITheme.PREVIEW_BG)
        try:
            g.FillEllipse(bg_brush, cx1 - r_hole, cy - r_hole, 2.0 * r_hole, 2.0 * r_hole)
        finally:
            bg_brush.Dispose()
        g.DrawEllipse(pen_main, cx1 - r_hole, cy - r_hole, 2.0 * r_hole, 2.0 * r_hole)

        if is_full:
            r_thr = min(r_flat - 3.0, r_hole + max(2.5, r_hole * 0.16))
            if r_thr > r_hole + 1.5:
                g.DrawArc(pen_thin, cx1 - r_thr, cy - r_thr, 2.0 * r_thr, 2.0 * r_thr, -70.0, 270.0)

        g.DrawLine(pen_axis, cx1 - r_flat - 7.0, cy, cx1 + r_flat + 7.0, cy)
        g.DrawLine(pen_axis, cx1, cy - r_circ - 6.0, cx1, cy + r_circ + 6.0)

        y_flat_top = cy - 0.5 * r_circ
        PartPreviewRenderer._draw_dim_h(
            g, pen_dim, brush_dim, font_dim, sf,
            cx1 - r_flat, cx1 + r_flat, 28.0, y_flat_top, y_flat_top,
            u"S=" + PartPreviewRenderer._fmt(s_val), text_above=True
        )
        PartPreviewRenderer._draw_dim_h(
            g, pen_dim, brush_dim, font_dim, sf,
            cx1 - r_hole, cx1 + r_hole, float(h) - 30.0, cy, cy,
            u"M" + PartPreviewRenderer._fmt(d_val), text_above=False
        )

        cx2 = float(w) * 0.76
        h_px = max(24.0, min(56.0, r_circ * 2.0 * (h_val / (s_val * 1.15) if s_val > 0 else 0.55)))
        x_l = cx2 - h_px * 0.5
        x_r = cx2 + h_px * 0.5
        ch = min(5.5, h_px * 0.22) if is_full else 0.0

        side_poly = PartPreviewRenderer._pts([
            (x_l + ch, cy - r_circ),
            (x_r - ch, cy - r_circ),
            (x_r, cy - r_circ + ch),
            (x_r, cy + r_circ - ch),
            (x_r - ch, cy + r_circ),
            (x_l + ch, cy + r_circ),
            (x_l, cy + r_circ - ch),
            (x_l, cy - r_circ + ch)
        ])
        g.FillPolygon(brush_fill_alt, side_poly)
        g.DrawPolygon(pen_main, side_poly)

        g.DrawLine(pen_hidden, x_l, cy - r_hole, x_r, cy - r_hole)
        g.DrawLine(pen_hidden, x_l, cy + r_hole, x_r, cy + r_hole)
        g.DrawLine(pen_main, x_l, cy - r_circ * 0.5, x_r, cy - r_circ * 0.5)
        g.DrawLine(pen_main, x_l, cy + r_circ * 0.5, x_r, cy + r_circ * 0.5)
        g.DrawLine(pen_axis, x_l - 10.0, cy, x_r + 10.0, cy)

        PartPreviewRenderer._draw_dim_h(
            g, pen_dim, brush_dim, font_dim, sf,
            x_l, x_r, 28.0, cy - r_circ, cy - r_circ,
            u"h=" + PartPreviewRenderer._fmt(h_val), text_above=True
        )
        g.DrawString(
            u"фаски 30°" if is_full else u"без фасок",
            font_sub, brush_muted, Drawing.PointF(cx2, float(h) - 26.0), sf
        )

    @staticmethod
    def _draw_bolt(g, w, h, row, lod, length_val, ctx):
        d_val = PartPreviewRenderer._safe_num(row, u"d", 20.0)
        s_val = PartPreviewRenderer._safe_num(row, u"s", 30.0)
        k_val = PartPreviewRenderer._safe_num(row, u"k", 13.0)
        is_full = (lod == "FULL")

        pen_main = ctx["pen_main"]
        pen_thin = ctx["pen_thin_geo"]
        pen_dim = ctx["pen_dim"]
        pen_axis = ctx["pen_axis"]
        brush_fill = ctx["brush_fill"]
        brush_fill_alt = ctx["brush_fill_alt"]
        brush_dim = ctx["brush_dim"]
        font_dim = ctx["font_dim"]
        sf = ctx["sf_center"]

        cy = float(h) * 0.52
        x_start = 22.0
        k_px = 32.0
        l_px = min(float(w) - 82.0, max(92.0, 92.0 + (length_val / 250.0) * 58.0))
        x_sh = x_start + k_px
        x_end = x_sh + l_px
        r_head = min(float(h) * 0.21, 40.0)
        r_shank = r_head * max(0.32, min(0.62, d_val / (s_val * 1.15) if s_val > 0 else 0.50))
        ch = 5.0 if is_full else 0.0
        c_tip = min(4.0, r_shank * 0.28) if is_full else 0.0

        head_poly = PartPreviewRenderer._pts([
            (x_start + ch, cy - r_head),
            (x_sh, cy - r_head),
            (x_sh, cy + r_head),
            (x_start + ch, cy + r_head),
            (x_start, cy + r_head - ch),
            (x_start, cy - r_head + ch)
        ])
        g.FillPolygon(brush_fill_alt, head_poly)
        g.DrawPolygon(pen_main, head_poly)
        g.DrawLine(pen_main, x_start, cy - r_head * 0.5, x_sh, cy - r_head * 0.5)
        g.DrawLine(pen_main, x_start, cy + r_head * 0.5, x_sh, cy + r_head * 0.5)

        shank_poly = PartPreviewRenderer._pts([
            (x_sh, cy - r_shank),
            (x_end - c_tip, cy - r_shank),
            (x_end, cy - r_shank + c_tip),
            (x_end, cy + r_shank - c_tip),
            (x_end - c_tip, cy + r_shank),
            (x_sh, cy + r_shank)
        ])
        g.FillPolygon(brush_fill, shank_poly)
        g.DrawPolygon(pen_main, shank_poly)

        if is_full:
            x_thr = x_sh + l_px * 0.38
            r_in_thr = max(3.0, r_shank - 2.6)
            g.DrawLine(pen_main, x_thr, cy - r_shank, x_thr, cy + r_shank)
            g.DrawLine(pen_thin, x_thr, cy - r_in_thr, x_end - c_tip, cy - r_in_thr)
            g.DrawLine(pen_thin, x_thr, cy + r_in_thr, x_end - c_tip, cy + r_in_thr)
            g.DrawLine(pen_thin, x_end - c_tip, cy - r_shank, x_end - c_tip, cy + r_shank)

        g.DrawLine(pen_axis, x_start - 9.0, cy, x_end + 10.0, cy)

        PartPreviewRenderer._draw_dim_h(
            g, pen_dim, brush_dim, font_dim, sf,
            x_start, x_sh, 28.0, cy - r_head, cy - r_head,
            u"k=" + PartPreviewRenderer._fmt(k_val), text_above=True
        )
        PartPreviewRenderer._draw_dim_h(
            g, pen_dim, brush_dim, font_dim, sf,
            x_sh, x_end, 28.0, cy - r_head, cy - r_shank,
            u"L=" + PartPreviewRenderer._fmt(length_val), text_above=True
        )
        g.DrawString(u"S=" + PartPreviewRenderer._fmt(s_val), font_dim, brush_dim, Drawing.PointF(x_start + k_px * 0.5, float(h) - 27.0), sf)
        g.DrawString(u"M" + PartPreviewRenderer._fmt(d_val), font_dim, brush_dim, Drawing.PointF(x_sh + l_px * 0.5, float(h) - 27.0), sf)

    @staticmethod
    def _draw_stud(g, w, h, row, lod, length_val, ctx):
        d_val = PartPreviewRenderer._safe_num(row, u"d", 24.0)
        is_full = (lod == "FULL")

        pen_main = ctx["pen_main"]
        pen_thin = ctx["pen_thin_geo"]
        pen_dim = ctx["pen_dim"]
        pen_axis = ctx["pen_axis"]
        brush_fill = ctx["brush_fill"]
        brush_dim = ctx["brush_dim"]
        brush_muted = ctx["brush_muted"]
        font_dim = ctx["font_dim"]
        font_sub = ctx["font_sub"]
        sf = ctx["sf_center"]

        cy = float(h) * 0.52
        x0 = 26.0
        l_px = float(w) - 52.0
        x1 = x0 + l_px
        r_sh = min(float(h) * 0.13, 22.0)
        c = 4.5 if is_full else 0.0

        stud_poly = PartPreviewRenderer._pts([
            (x0 + c, cy - r_sh),
            (x1 - c, cy - r_sh),
            (x1, cy - r_sh + c),
            (x1, cy + r_sh - c),
            (x1 - c, cy + r_sh),
            (x0 + c, cy + r_sh),
            (x0, cy + r_sh - c),
            (x0, cy - r_sh + c)
        ])
        g.FillPolygon(brush_fill, stud_poly)
        g.DrawPolygon(pen_main, stud_poly)

        if is_full:
            thr_len = l_px * 0.28
            r_in_thr = max(3.0, r_sh - 2.6)
            for xa, xb, x_lim in ((x0 + c, x0 + thr_len, x0 + thr_len), (x1 - thr_len, x1 - c, x1 - thr_len)):
                g.DrawLine(pen_main, x_lim, cy - r_sh, x_lim, cy + r_sh)
                g.DrawLine(pen_thin, xa, cy - r_in_thr, xb, cy - r_in_thr)
                g.DrawLine(pen_thin, xa, cy + r_in_thr, xb, cy + r_in_thr)
            g.DrawLine(pen_thin, x0 + c, cy - r_sh, x0 + c, cy + r_sh)
            g.DrawLine(pen_thin, x1 - c, cy - r_sh, x1 - c, cy + r_sh)

        g.DrawLine(pen_axis, x0 - 11.0, cy, x1 + 11.0, cy)

        PartPreviewRenderer._draw_dim_h(
            g, pen_dim, brush_dim, font_dim, sf,
            x0, x1, 28.0, cy - r_sh, cy - r_sh,
            u"L=" + PartPreviewRenderer._fmt(length_val), text_above=True
        )
        g.DrawString(u"M" + PartPreviewRenderer._fmt(d_val), font_dim, brush_dim, Drawing.PointF(float(w) * 0.5, cy + r_sh + 14.0), sf)
        g.DrawString(
            u"фаски 45° на торцях" if is_full else u"гладкий циліндр",
            font_sub, brush_muted, Drawing.PointF(float(w) * 0.5, float(h) - 25.0), sf
        )

    @staticmethod
    def _draw_flange(g, w, h, row, lod, face_id, ctx):
        bore = PartPreviewRenderer._safe_num(row, u"bore", 50.0)
        d_outer = PartPreviewRenderer._safe_num(row, u"D", 140.0)
        d1_val = PartPreviewRenderer._safe_num(row, u"D1", 110.0)
        b_val = PartPreviewRenderer._safe_num(row, u"b", 16.0)
        h4_val = PartPreviewRenderer._safe_num(row, u"h4", 0.0)
        dn_val = PartPreviewRenderer._safe_num(row, u"Dn", 0.0)
        n_val = PartPreviewRenderer._safe_num(row, u"n", 4.0)
        d_hole = PartPreviewRenderer._safe_num(row, u"d", 14.0)

        pts = compute_flange_rz_profile(row, face_id, lod)

        pen_main = ctx["pen_main"]
        pen_hidden = ctx["pen_hidden"]
        pen_dim = ctx["pen_dim"]
        pen_axis = ctx["pen_axis"]
        brush_hatch = ctx["brush_hatch"]
        brush_dim = ctx["brush_dim"]
        brush_muted = ctx["brush_muted"]
        font_dim = ctx["font_dim"]
        font_sub = ctx["font_sub"]
        sf = ctx["sf_center"]

        cy = float(h) * 0.47
        r_max_px = min(float(h) * 0.255, 50.0)
        r_bore = 0.5 * bore
        r_rim = 0.5 * d_outer
        r_span = max(1e-4, r_rim - r_bore)

        bore_ratio = (r_bore / r_rim) if r_rim > 0.0 else 0.4
        r_bore_px = r_max_px * max(0.14, min(0.72, bore_ratio))
        scale_r = (r_max_px - r_bore_px) / r_span

        def r_to_py(r_mm):
            return r_bore_px + (r_mm - r_bore) * scale_r

        r_d1_px = r_to_py(0.5 * d1_val)
        max_rd = max(1.8, min(r_d1_px - r_bore_px - 1.5, r_max_px - r_d1_px - 1.5))
        r_d_px = max(1.8, min(4.5, max_rd, 0.5 * d_hole * scale_r))

        z_min_body = -h4_val if h4_val > 1e-4 else -b_val
        total_body_mm = max(1e-3, -z_min_body)
        if h4_val > 1e-4:
            body_px = max(58.0, min(92.0, 52.0 + h4_val * 0.25))
        else:
            body_px = max(24.0, min(44.0, 22.0 + b_val * 0.45))
        scale_z_body = body_px / total_body_mm

        z_face_max = max([0.0] + [p[1] for p in pts])
        if z_face_max > 1e-5:
            face_px = max(5.5, min(11.0, z_face_max * scale_z_body))
            scale_z_face = face_px / z_face_max
        else:
            face_px = 0.0
            scale_z_face = scale_z_body

        x_prof_left = 62.0
        x_prof_right = float(w) - 68.0
        x_center = 0.5 * (x_prof_left + x_prof_right)
        total_px = body_px + face_px
        x_body_left = x_center - 0.5 * total_px
        x_base = x_body_left + body_px
        x_disc_left = x_base - b_val * scale_z_body
        x_face_max = x_base + face_px

        def z_to_x(z_mm):
            if z_mm > 0.0:
                return x_base + z_mm * scale_z_face
            return x_base + z_mm * scale_z_body

        top_poly = PartPreviewRenderer._pts([
            (z_to_x(z_mm), cy - r_to_py(r_mm)) for r_mm, z_mm in pts
        ])
        bot_poly = PartPreviewRenderer._pts([
            (z_to_x(z_mm), cy + r_to_py(r_mm)) for r_mm, z_mm in pts
        ])

        g.FillPolygon(brush_hatch, top_poly)
        g.DrawPolygon(pen_main, top_poly)
        g.FillPolygon(brush_hatch, bot_poly)
        g.DrawPolygon(pen_main, bot_poly)

        x_bore_r = z_to_x(pts[0][1])
        g.DrawLine(pen_main, x_body_left, cy - r_bore_px, x_body_left, cy + r_bore_px)
        g.DrawLine(pen_main, x_bore_r, cy - r_bore_px, x_bore_r, cy + r_bore_px)

        g.DrawLine(pen_axis, x_body_left - 8.0, cy, x_face_max + 8.0, cy)

        for y_c in (cy - r_d1_px, cy + r_d1_px):
            g.DrawLine(pen_hidden, x_disc_left, y_c - r_d_px, x_base, y_c - r_d_px)
            g.DrawLine(pen_hidden, x_disc_left, y_c + r_d_px, x_base, y_c + r_d_px)
            g.DrawLine(pen_axis, x_disc_left - 5.0, y_c, x_base + 5.0, y_c)

        sf_left = Drawing.StringFormat()
        sf_left.Alignment = Drawing.StringAlignment.Near
        sf_left.LineAlignment = Drawing.StringAlignment.Near
        sf_right = Drawing.StringFormat()
        sf_right.Alignment = Drawing.StringAlignment.Far
        sf_right.LineAlignment = Drawing.StringAlignment.Near
        try:
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                x_disc_left, x_base, 25.0, cy - r_max_px, cy - r_max_px,
                u"b=" + PartPreviewRenderer._fmt(b_val), text_above=True
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_right,
                cy - r_d1_px, cy + r_d1_px, 54.0, x_disc_left, x_disc_left,
                u"D₁=" + PartPreviewRenderer._fmt(d1_val), text_left=True
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_left,
                cy - r_max_px, cy + r_max_px, float(w) - 58.0, x_base, x_base,
                u"D=" + PartPreviewRenderer._fmt(d_outer), text_left=False
            )
            if h4_val > 1e-4:
                r_dn_px = r_to_py(0.5 * dn_val) if dn_val > bore else r_bore_px
                PartPreviewRenderer._draw_dim_h(
                    g, pen_dim, brush_dim, font_dim, sf,
                    x_body_left, x_base, float(h) - 42.0, cy + r_dn_px, cy + r_max_px,
                    u"h₄=" + PartPreviewRenderer._fmt(h4_val), text_above=False
                )
            if n_val > 0.0 and d_hole > 0.0:
                holes_lbl = u"{0}×Ø{1}".format(int(round(n_val)), PartPreviewRenderer._fmt(d_hole))
                g.DrawString(
                    holes_lbl, font_sub, brush_muted,
                    Drawing.PointF(x_center, float(h) - 21.0), sf
                )
        finally:
            for sf_obj in (sf_left, sf_right):
                try:
                    sf_obj.Dispose()
                except Exception:
                    pass


class StandardPartsForm(object):
    def __init__(self, data_manager, source_base_dir, saved_state, init_warning=None):
        self.dm = data_manager
        self.source_base_dir = to_unicode(source_base_dir)
        self.saved_state = saved_state or {}
        self._init_warning = init_warning
        self._shown_initialized = False
        self.current_standards = []
        self.current_std_meta = None
        self.current_rows = []
        self.current_flange_pipes = []
        self.current_flange_by_pipe = {}
        self.current_flange_pn_options = []
        self.current_flange_face_options = []
        self.current_flange_row = None
        self.lod = "FULL" if self.saved_state.get("lod") == "FULL" else "FEA"
        self._is_loading = True

        self.form = WinForms.Form()
        startup_mark("WinForms.Form() instance")

        self._init_ui()
        self.lbl_base_path.Text = u"База: " + self.source_base_dir
        self._set_status(u"Завантаження каталогу...", UITheme.STATUS_INFO)
        self.btn_build.Enabled = False
        self.form.Shown += self._on_form_shown
        startup_mark("UI controls build (window ready to show)")

    def _on_form_shown(self, sender, args):
        if self._shown_initialized:
            return
        self._shown_initialized = True
        self.form.Refresh()
        WinForms.Application.DoEvents()
        prev_cursor = self.form.Cursor
        try:
            self.form.Cursor = WinForms.Cursors.WaitCursor
            self._refresh_from_data_manager(restore_state=True)
            startup_mark("Initial CSV + dropdowns fill (after Shown)")
            if self._init_warning:
                self._set_status(to_unicode(self._init_warning), UITheme.STATUS_ERR)
        finally:
            self.form.Cursor = prev_cursor
            self._is_loading = False

    def show_dialog(self):
        return self.form.ShowDialog()

    @staticmethod
    def _fill_combo(cb, items):
        """Пакетне заповнення ComboBox через BeginUpdate/AddRange (у 10-30x швидше за цикл Add)."""
        cb.BeginUpdate()
        try:
            cb.Items.Clear()
            if items:
                try:
                    arr = System.Array[object](list(items))
                    cb.Items.AddRange(arr)
                except Exception:
                    for it in items:
                        cb.Items.Add(it)
        finally:
            cb.EndUpdate()

    def _paint_card_border(self, sender, args):
        pen = Drawing.Pen(UITheme.CARD_BORDER, 1.0)
        try:
            args.Graphics.DrawRectangle(pen, 0, 0, sender.Width - 1, sender.Height - 1)
        finally:
            pen.Dispose()

    def _create_card(self, parent, x, y, w, h, title_text):
        pnl = WinForms.Panel()
        pnl.SuspendLayout()
        pnl.BackColor = UITheme.CARD_BG
        pnl.Location = Drawing.Point(x, y)
        pnl.Size = Drawing.Size(w, h)
        pnl.Paint += self._paint_card_border
        parent.Controls.Add(pnl)

        lbl_t = WinForms.Label()
        lbl_t.Text = title_text
        lbl_t.Font = Drawing.Font("Segoe UI", 8.5, Drawing.FontStyle.Bold)
        lbl_t.ForeColor = UITheme.TEXT_SECONDARY
        lbl_t.Location = Drawing.Point(14, 10)
        lbl_t.Size = Drawing.Size(w - 28, 18)
        pnl.Controls.Add(lbl_t)

        div = WinForms.Panel()
        div.BackColor = UITheme.DIVIDER
        div.Location = Drawing.Point(14, 31)
        div.Size = Drawing.Size(w - 28, 1)
        pnl.Controls.Add(div)
        return pnl

    def _style_secondary_btn(self, btn):
        btn.FlatStyle = WinForms.FlatStyle.Flat
        btn.BackColor = UITheme.BTN_SEC_BG
        btn.ForeColor = UITheme.TEXT_PRIMARY
        btn.FlatAppearance.BorderColor = UITheme.BTN_SEC_BORDER
        btn.FlatAppearance.BorderSize = 1
        btn.FlatAppearance.MouseOverBackColor = UITheme.BTN_SEC_HOVER
        btn.Cursor = WinForms.Cursors.Hand

    def _style_header_btn(self, btn):
        btn.FlatStyle = WinForms.FlatStyle.Flat
        btn.BackColor = UITheme.BG_HEADER_BTN
        btn.ForeColor = Drawing.Color.White
        btn.FlatAppearance.BorderColor = UITheme.BORDER_HEADER_BTN
        btn.FlatAppearance.BorderSize = 1
        btn.FlatAppearance.MouseOverBackColor = UITheme.BG_HEADER_BTN_HOVER
        btn.Cursor = WinForms.Cursors.Hand
        btn.Font = Drawing.Font("Segoe UI", 8.5)

    def _init_ui(self):
        f = self.form
        f.SuspendLayout()
        f.Text = APP_TITLE
        f.ClientSize = Drawing.Size(764, 504)
        f.BackColor = UITheme.BG_APP
        f.FormBorderStyle = WinForms.FormBorderStyle.FixedDialog
        f.MaximizeBox = False
        f.MinimizeBox = False
        f.StartPosition = WinForms.FormStartPosition.CenterScreen
        f.Font = Drawing.Font("Segoe UI", 9.0)
        f.FormClosing += self._on_form_closing

        self.tooltip = WinForms.ToolTip()

        # --- 1. Верхня шапка (Header) ---
        pnl_hdr = WinForms.Panel()
        pnl_hdr.SuspendLayout()
        pnl_hdr.BackColor = UITheme.BG_HEADER
        pnl_hdr.Location = Drawing.Point(0, 0)
        pnl_hdr.Size = Drawing.Size(764, 58)
        f.Controls.Add(pnl_hdr)

        lbl_brand = WinForms.Label()
        lbl_brand.Text = u"StandardParts SC"
        lbl_brand.Font = Drawing.Font("Segoe UI", 12.5, Drawing.FontStyle.Bold)
        lbl_brand.ForeColor = Drawing.Color.White
        lbl_brand.Location = Drawing.Point(16, 8)
        lbl_brand.Size = Drawing.Size(260, 24)
        pnl_hdr.Controls.Add(lbl_brand)

        lbl_sub = WinForms.Label()
        lbl_sub.Text = u"Генератор стандартних виробів для Ansys SpaceClaim"
        lbl_sub.Font = Drawing.Font("Segoe UI", 8.2)
        lbl_sub.ForeColor = UITheme.TEXT_HEADER_SUB
        lbl_sub.Location = Drawing.Point(17, 33)
        lbl_sub.Size = Drawing.Size(380, 18)
        pnl_hdr.Controls.Add(lbl_sub)

        btn_browse = WinForms.Button()
        btn_browse.Text = u"Папка бази..."
        btn_browse.Location = Drawing.Point(552, 15)
        btn_browse.Size = Drawing.Size(102, 28)
        self._style_header_btn(btn_browse)
        btn_browse.Click += self._on_browse_click
        pnl_hdr.Controls.Add(btn_browse)

        btn_reload = WinForms.Button()
        btn_reload.Text = u"Оновити"
        btn_reload.Location = Drawing.Point(662, 15)
        btn_reload.Size = Drawing.Size(86, 28)
        self._style_header_btn(btn_reload)
        btn_reload.Click += self._on_reload_click
        pnl_hdr.Controls.Add(btn_reload)
        pnl_hdr.ResumeLayout(False)

        accent_bar = WinForms.Panel()
        accent_bar.BackColor = UITheme.ACCENT
        accent_bar.Location = Drawing.Point(0, 58)
        accent_bar.Size = Drawing.Size(764, 3)
        f.Controls.Add(accent_bar)

        # --- 2. Ліва колонка: Картка параметрів виробу ---
        self.card_part = self._create_card(f, 16, 75, 456, 262, u"ПАРАМЕТРИ ВИРОБУ")
        self.cb_category = self._add_combo_row(self.card_part, u"Категорія:", 46)
        self.cb_standard = self._add_combo_row(self.card_part, u"Стандарт:", 84)
        self.lbl_size, self.cb_size = self._add_combo_row_pair(self.card_part, u"Типорозмір:", 122)
        self.lbl_flange_pipe, self.cb_flange_pipe = self._add_combo_row_pair(self.card_part, u"Труба / DN:", 122)
        self.lbl_flange_pn, self.cb_flange_pn = self._add_combo_row_pair(self.card_part, u"Тиск PN:", 160)
        self.lbl_flange_face, self.cb_flange_face = self._add_combo_row_pair(self.card_part, u"Виконання:", 198)
        self.tooltip.SetToolTip(self.lbl_flange_face, u"Виконання ущільнювальної поверхні (ГОСТ 12815-80)")
        self.tooltip.SetToolTip(self.cb_flange_face, u"Виконання ущільнювальної поверхні (ГОСТ 12815-80)")

        self.lbl_len = WinForms.Label()
        self.lbl_len.Text = u"Довжина L (мм):"
        self.lbl_len.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_len.Location = Drawing.Point(14, 163)
        self.lbl_len.Size = Drawing.Size(112, 22)
        self.card_part.Controls.Add(self.lbl_len)

        self.num_length = WinForms.NumericUpDown()
        self.num_length.Location = Drawing.Point(130, 160)
        self.num_length.Size = Drawing.Size(124, 24)
        self.num_length.Minimum = 5
        self.num_length.Maximum = 2000
        self.num_length.DecimalPlaces = 1
        self.num_length.Increment = 5
        self.num_length.Value = 80
        self.num_length.ValueChanged += self._on_length_changed
        self.card_part.Controls.Add(self.num_length)

        self.lbl_base_path = WinForms.Label()
        self.lbl_base_path.Font = Drawing.Font("Segoe UI", 7.8)
        self.lbl_base_path.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_base_path.Location = Drawing.Point(14, 232)
        self.lbl_base_path.Size = Drawing.Size(428, 20)
        self.lbl_base_path.AutoEllipsis = True
        self.card_part.Controls.Add(self.lbl_base_path)
        self.card_part.ResumeLayout(False)

        self.cb_category.SelectedIndexChanged += self._on_category_changed
        self.cb_standard.SelectedIndexChanged += self._on_standard_changed
        self.cb_size.SelectedIndexChanged += self._on_size_changed
        self.cb_flange_pipe.SelectedIndexChanged += self._on_flange_pipe_changed
        self.cb_flange_pn.SelectedIndexChanged += self._on_flange_pn_changed
        self.cb_flange_face.SelectedIndexChanged += self._on_flange_face_changed
        self._set_flange_mode(False, False)

        # --- 3. Ліва колонка: Картка вибору вигляду (Segmented Toggle) ---
        card_view = self._create_card(f, 16, 349, 456, 82, u"ВИГЛЯД МОДЕЛІ")

        self._font_lod_normal = Drawing.Font("Segoe UI", 9.0)
        self._font_lod_bold = Drawing.Font("Segoe UI", 9.0, Drawing.FontStyle.Bold)

        self.btn_lod_fea = WinForms.Button()
        self.btn_lod_fea.Text = u"Спрощений"
        self.btn_lod_fea.Location = Drawing.Point(14, 42)
        self.btn_lod_fea.Size = Drawing.Size(212, 30)
        self.btn_lod_fea.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_lod_fea.Cursor = WinForms.Cursors.Hand
        self.btn_lod_fea.Click += self._on_lod_fea_click
        self.tooltip.SetToolTip(
            self.btn_lod_fea,
            u"Для розрахунків МСЕ (FEA): без дрібних фасок, номінальний отвір без інтерференції"
        )
        card_view.Controls.Add(self.btn_lod_fea)

        self.btn_lod_full = WinForms.Button()
        self.btn_lod_full.Text = u"Детальний"
        self.btn_lod_full.Location = Drawing.Point(230, 42)
        self.btn_lod_full.Size = Drawing.Size(212, 30)
        self.btn_lod_full.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_lod_full.Cursor = WinForms.Cursors.Hand
        self.btn_lod_full.Click += self._on_lod_full_click
        self.tooltip.SetToolTip(
            self.btn_lod_full,
            u"Для візуалізації та перевірки збиральності: із фасками та реальним отвором під різьбу"
        )
        card_view.Controls.Add(self.btn_lod_full)
        card_view.ResumeLayout(False)

        self._update_lod_buttons()

        # --- 4. Права колонка: Картка ескізу та розмірів ---
        card_prev = self._create_card(f, 484, 75, 264, 356, u"ЕСКІЗ ТА РОЗМІРИ")

        self.pb_preview = WinForms.PictureBox()
        self.pb_preview.Location = Drawing.Point(12, 40)
        self.pb_preview.Size = Drawing.Size(240, 198)
        self.pb_preview.BackColor = UITheme.PREVIEW_BG
        self.pb_preview.BorderStyle = WinForms.BorderStyle.FixedSingle
        self.pb_preview.Paint += self._on_preview_paint
        card_prev.Controls.Add(self.pb_preview)

        self.lbl_params_info = WinForms.Label()
        self.lbl_params_info.Location = Drawing.Point(12, 246)
        self.lbl_params_info.Size = Drawing.Size(240, 100)
        self.lbl_params_info.Font = Drawing.Font("Segoe UI", 8.3)
        self.lbl_params_info.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_params_info.Text = u"Розміри: —"
        card_prev.Controls.Add(self.lbl_params_info)
        card_prev.ResumeLayout(False)

        # --- 5. Нижня панель дій (Footer) ---
        pnl_foot = WinForms.Panel()
        pnl_foot.SuspendLayout()
        pnl_foot.BackColor = Drawing.Color.White
        pnl_foot.Location = Drawing.Point(0, 446)
        pnl_foot.Size = Drawing.Size(764, 58)
        f.Controls.Add(pnl_foot)

        foot_top = WinForms.Panel()
        foot_top.BackColor = UITheme.CARD_BORDER
        foot_top.Location = Drawing.Point(0, 0)
        foot_top.Size = Drawing.Size(764, 1)
        pnl_foot.Controls.Add(foot_top)

        self.lbl_status = WinForms.Label()
        self.lbl_status.Location = Drawing.Point(16, 19)
        self.lbl_status.Size = Drawing.Size(470, 22)
        self.lbl_status.Font = Drawing.Font("Segoe UI", 8.6)
        self.lbl_status.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_status.AutoEllipsis = True
        pnl_foot.Controls.Add(self.lbl_status)

        btn_close = WinForms.Button()
        btn_close.Text = u"Закрити"
        btn_close.Location = Drawing.Point(502, 13)
        btn_close.Size = Drawing.Size(96, 33)
        self._style_secondary_btn(btn_close)
        btn_close.Click += self._on_close_click
        pnl_foot.Controls.Add(btn_close)

        self.btn_build = WinForms.Button()
        self.btn_build.Text = u"Побудувати"
        self.btn_build.Location = Drawing.Point(608, 13)
        self.btn_build.Size = Drawing.Size(140, 33)
        self.btn_build.Font = Drawing.Font("Segoe UI", 9.5, Drawing.FontStyle.Bold)
        self.btn_build.BackColor = UITheme.ACCENT
        self.btn_build.ForeColor = Drawing.Color.White
        self.btn_build.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_build.FlatAppearance.BorderSize = 0
        self.btn_build.FlatAppearance.MouseOverBackColor = UITheme.ACCENT_HOVER
        self.btn_build.Cursor = WinForms.Cursors.Hand
        self.btn_build.Click += self._on_build_click
        pnl_foot.Controls.Add(self.btn_build)
        pnl_foot.ResumeLayout(False)

        f.AcceptButton = self.btn_build
        f.CancelButton = btn_close
        f.ResumeLayout(False)

    def _add_combo_row_pair(self, parent, label_text, y_pos):
        lbl = WinForms.Label()
        lbl.Text = label_text
        lbl.ForeColor = UITheme.TEXT_PRIMARY
        lbl.Location = Drawing.Point(14, y_pos + 3)
        lbl.Size = Drawing.Size(112, 22)
        parent.Controls.Add(lbl)

        cb = WinForms.ComboBox()
        cb.DropDownStyle = WinForms.ComboBoxStyle.DropDownList
        cb.FlatStyle = WinForms.FlatStyle.System
        cb.Location = Drawing.Point(130, y_pos)
        cb.Size = Drawing.Size(312, 24)
        parent.Controls.Add(cb)
        return (lbl, cb)

    def _add_combo_row(self, parent, label_text, y_pos):
        _, cb = self._add_combo_row_pair(parent, label_text, y_pos)
        return cb

    def _set_status(self, text, color=None):
        self.lbl_status.ForeColor = color if color is not None else UITheme.TEXT_SECONDARY
        self.lbl_status.Text = to_unicode(text)

    def _update_lod_buttons(self):
        is_full = (self.lod == "FULL")
        pairs = [(self.btn_lod_fea, not is_full), (self.btn_lod_full, is_full)]
        for btn, active in pairs:
            if active:
                btn.BackColor = UITheme.ACCENT
                btn.ForeColor = Drawing.Color.White
                btn.Font = self._font_lod_bold
                btn.FlatAppearance.BorderColor = UITheme.ACCENT
                btn.FlatAppearance.MouseOverBackColor = UITheme.ACCENT_HOVER
            else:
                btn.BackColor = UITheme.BTN_SEC_BG
                btn.ForeColor = UITheme.TEXT_PRIMARY
                btn.Font = self._font_lod_normal
                btn.FlatAppearance.BorderColor = UITheme.BTN_SEC_BORDER
                btn.FlatAppearance.MouseOverBackColor = UITheme.BTN_SEC_HOVER

    def _on_lod_fea_click(self, sender, args):
        if self.lod != "FEA":
            self.lod = "FEA"
            self._update_lod_buttons()
            self.pb_preview.Invalidate()

    def _on_lod_full_click(self, sender, args):
        if self.lod != "FULL":
            self.lod = "FULL"
            self._update_lod_buttons()
            self.pb_preview.Invalidate()

    def _on_length_changed(self, sender, args):
        if not self._is_loading:
            self._update_params_label(self.cb_size.SelectedIndex)
            self.pb_preview.Invalidate()

    def _on_preview_paint(self, sender, args):
        std_idx = self.cb_standard.SelectedIndex
        builder_key = ""
        row = None
        if 0 <= std_idx < len(self.current_standards):
            builder_key = str(self.current_standards[std_idx].get("builder", ""))
        extra = None
        if builder_key == "flange":
            row = self.current_flange_row
            face_idx = self.cb_flange_face.SelectedIndex
            face_id = (
                self.current_flange_face_options[face_idx][0]
                if 0 <= face_idx < len(self.current_flange_face_options)
                else u"0"
            )
            extra = {"face_id": face_id}
        else:
            size_idx = self.cb_size.SelectedIndex
            if 0 <= size_idx < len(self.current_rows):
                row = self.current_rows[size_idx]
        PartPreviewRenderer.render(
            args.Graphics,
            sender.ClientSize.Width,
            sender.ClientSize.Height,
            builder_key,
            row,
            self.lod,
            float(self.num_length.Value),
            extra
        )

    def _set_length_visibility(self, visible):
        self.lbl_len.Visible = visible
        self.num_length.Visible = visible

    def _set_flange_mode(self, is_flange, has_len=False):
        self.lbl_size.Visible = not is_flange
        self.cb_size.Visible = not is_flange
        self.lbl_flange_pipe.Visible = is_flange
        self.cb_flange_pipe.Visible = is_flange
        self.lbl_flange_pn.Visible = is_flange
        self.cb_flange_pn.Visible = is_flange
        self.lbl_flange_face.Visible = is_flange
        self.cb_flange_face.Visible = is_flange
        self._set_length_visibility((not is_flange) and has_len)

    def _collect_state(self):
        std_id = u""
        builder_key = ""
        idx_s = self.cb_standard.SelectedIndex
        if 0 <= idx_s < len(self.current_standards):
            std_id = to_unicode(self.current_standards[idx_s].get("id", u""))
            builder_key = str(self.current_standards[idx_s].get("builder", ""))

        if builder_key == "flange":
            flange_pipe_label = (
                to_unicode(self.cb_flange_pipe.SelectedItem)
                if self.cb_flange_pipe.SelectedIndex >= 0
                else u""
            )
            flange_pn_label = (
                to_unicode(self.cb_flange_pn.SelectedItem)
                if self.cb_flange_pn.SelectedIndex >= 0
                else u""
            )
            face_idx = self.cb_flange_face.SelectedIndex
            flange_face = (
                self.current_flange_face_options[face_idx][0]
                if 0 <= face_idx < len(self.current_flange_face_options)
                else u""
            )
            size_val = (
                to_unicode(self.current_flange_row.get(u"size", u""))
                if self.current_flange_row
                else u""
            )
        else:
            flange_pipe_label = to_unicode(self.saved_state.get("flange_pipe_label", u""))
            flange_pn_label = to_unicode(self.saved_state.get("flange_pn_label", u""))
            flange_face = to_unicode(self.saved_state.get("flange_face", u""))
            size_val = to_unicode(self.cb_size.SelectedItem) if self.cb_size.SelectedIndex >= 0 else u""

        return {
            "base_dir": self.source_base_dir,
            "category": to_unicode(self.cb_category.SelectedItem) if self.cb_category.SelectedIndex >= 0 else u"",
            "standard_id": std_id,
            "size": size_val,
            "length": float(self.num_length.Value),
            "lod": self.lod,
            "flange_pipe_label": flange_pipe_label,
            "flange_pn_label": flange_pn_label,
            "flange_face": flange_face
        }

    def _save_current_state(self):
        if self.dm.is_loaded:
            st = self._collect_state()
            self.saved_state = st
            StateManager.save(st)

    def _refresh_from_data_manager(self, restore_state=False):
        prev_loading = self._is_loading
        self._is_loading = True
        try:
            self.lbl_base_path.Text = u"База: " + self.source_base_dir
            self.tooltip.SetToolTip(self.lbl_base_path, self.source_base_dir)
            self._fill_combo(self.cb_category, [])
            self._fill_combo(self.cb_standard, [])
            self._fill_combo(self.cb_size, [])
            self._fill_combo(self.cb_flange_pipe, [])
            self._fill_combo(self.cb_flange_pn, [])
            self._fill_combo(self.cb_flange_face, [])
            self.current_standards = []
            self.current_rows = []
            self.current_flange_pipes = []
            self.current_flange_by_pipe = {}
            self.current_flange_pn_options = []
            self.current_flange_face_options = []
            self.current_flange_row = None
            self.lbl_params_info.Text = u"Розміри: —"
            self._set_flange_mode(False, False)
            self.btn_build.Enabled = False

            if not self.dm.is_loaded:
                self._set_status(self.dm.status_message, UITheme.STATUS_ERR)
                self.pb_preview.Invalidate()
                return

            self._set_status(u"Локальний кеш активний (натисніть 'Оновити' для синхронізації з базою)")

            cats = self.dm.get_categories()
            self._fill_combo(self.cb_category, cats)

            if len(cats) > 0:
                cat_idx = 0
                if restore_state and self.saved_state.get("category") in cats:
                    cat_idx = cats.index(self.saved_state.get("category"))
                self.cb_category.SelectedIndex = cat_idx
                self._load_category_standards(cats[cat_idx], restore_state=restore_state)

            self.pb_preview.Invalidate()
        finally:
            self._is_loading = prev_loading

    def _load_category_standards(self, cat_name, restore_state=False):
        self.current_standards = self.dm.get_standards(cat_name)
        self.current_rows = []
        self.current_flange_pipes = []
        self.current_flange_by_pipe = {}
        self.current_flange_pn_options = []
        self.current_flange_face_options = []
        self.current_flange_row = None
        self.btn_build.Enabled = False

        std_names = [to_unicode(s.get("name", s.get("id", u""))) for s in self.current_standards]
        self._fill_combo(self.cb_standard, std_names)

        if len(self.current_standards) > 0:
            std_idx = 0
            saved_std = self.saved_state.get("standard_id", u"")
            if restore_state and saved_std:
                for i, s in enumerate(self.current_standards):
                    if to_unicode(s.get("id", u"")) == saved_std:
                        std_idx = i
                        break
            self.cb_standard.SelectedIndex = std_idx
            self._load_standard_sizes(std_idx, restore_state=restore_state)
        else:
            self._set_flange_mode(False, False)
            self._fill_combo(self.cb_size, [])
            self._fill_combo(self.cb_flange_pipe, [])
            self._fill_combo(self.cb_flange_pn, [])
            self._fill_combo(self.cb_flange_face, [])

    def _load_standard_sizes(self, idx, restore_state=False):
        if idx < 0 or idx >= len(self.current_standards):
            return
        sw = Stopwatch()
        sw.Start()

        std_meta = self.current_standards[idx]
        self.current_std_meta = std_meta
        builder_key = str(std_meta.get("builder", ""))
        is_flange = (builder_key == "flange")
        has_len = bool(std_meta.get("has_length", False))

        self._set_flange_mode(is_flange, has_len=has_len)
        self.current_rows = []
        self.current_flange_pipes = []
        self.current_flange_by_pipe = {}
        self.current_flange_pn_options = []
        self.current_flange_face_options = []
        self.current_flange_row = None

        if is_flange:
            pipes, err = self.dm.load_flange_lazy(std_meta)
            t_scan = sw.ElapsedMilliseconds
            sw.Restart()

            if err:
                self._fill_combo(self.cb_flange_pipe, [])
                self._fill_combo(self.cb_flange_pn, [])
                self._fill_combo(self.cb_flange_face, [])
                self.lbl_params_info.Text = u"Розміри: —"
                self._set_status(err, UITheme.STATUS_ERR)
                self.btn_build.Enabled = False
                self.pb_preview.Invalidate()
                return

            self.current_flange_pipes = pipes
            self._fill_combo(self.cb_flange_pipe, pipes)

            self._set_status(u"Локальний кеш активний (натисніть 'Оновити' для синхронізації з базою)")
            if len(pipes) > 0:
                pipe_idx = 0
                saved_pipe = to_unicode(self.saved_state.get("flange_pipe_label", u""))
                if restore_state and saved_pipe in pipes:
                    pipe_idx = pipes.index(saved_pipe)
                self.cb_flange_pipe.SelectedIndex = pipe_idx
                self._load_flange_pns(pipes[pipe_idx], restore_state=restore_state)
            else:
                self._fill_combo(self.cb_flange_pn, [])
                self._fill_combo(self.cb_flange_face, [])
                self.lbl_params_info.Text = u"Розміри: —"
                self.btn_build.Enabled = False
            t_ui = sw.ElapsedMilliseconds
            print("[PERF] Load {0} (lazy): scan={1} ms, ui+1pipe={2} ms".format(
                to_unicode(std_meta.get("id", u"?")), t_scan, t_ui
            ))
            self.pb_preview.Invalidate()
            return

        rows, err = self.dm.load_standard_rows(std_meta)
        self.current_rows = rows

        if err:
            self._fill_combo(self.cb_size, [])
            self.lbl_params_info.Text = u"Розміри: —"
            self._set_status(err, UITheme.STATUS_ERR)
            self.btn_build.Enabled = False
            self.pb_preview.Invalidate()
            return

        if has_len:
            target_len = self.saved_state.get("length") if restore_state else None
            if target_len is None:
                target_len = std_meta.get("default_length", 80.0)
            target_len = max(5.0, min(2000.0, float(target_len)))
            self.num_length.Value = target_len

        sizes = [to_unicode(r["size"]) for r in self.current_rows]
        self._fill_combo(self.cb_size, sizes)

        self._set_status(u"Локальний кеш активний (натисніть 'Оновити' для синхронізації з базою)")
        if len(sizes) > 0:
            size_idx = 0
            saved_size = self.saved_state.get("size", u"")
            if restore_state and saved_size in sizes:
                size_idx = sizes.index(saved_size)
            self.cb_size.SelectedIndex = size_idx
            self._update_params_label(size_idx)
            self.btn_build.Enabled = True
        else:
            self.lbl_params_info.Text = u"Розміри: —"
            self.btn_build.Enabled = False
        self.pb_preview.Invalidate()

    def _load_flange_pns(self, pipe_label, restore_state=False):
        if self.current_std_meta is not None:
            self.current_flange_pn_options = self.dm.get_flange_pn_options_lazy(self.current_std_meta, pipe_label)
        elif pipe_label in self.current_flange_by_pipe:
            self.current_flange_pn_options = self.current_flange_by_pipe[pipe_label]
        else:
            self.current_flange_pn_options = get_flange_pn_options(self.current_rows, pipe_label)
        self.current_flange_face_options = []
        self.current_flange_row = None

        pn_labels = [lbl for lbl, _ in self.current_flange_pn_options]
        self._fill_combo(self.cb_flange_pn, pn_labels)

        if len(self.current_flange_pn_options) > 0:
            pn_idx = 0
            saved_pn = to_unicode(self.saved_state.get("flange_pn_label", u""))
            if restore_state and saved_pn:
                for i, lbl in enumerate(pn_labels):
                    if lbl == saved_pn:
                        pn_idx = i
                        break
            self.cb_flange_pn.SelectedIndex = pn_idx
            self._load_flange_faces(
                self.current_flange_pn_options[pn_idx][1],
                restore_state=restore_state
            )
        else:
            self._fill_combo(self.cb_flange_face, [])
            self.lbl_params_info.Text = u"Розміри: —"
            self.btn_build.Enabled = False

    def _load_flange_faces(self, row, restore_state=False):
        prev_face = None
        prev_idx = self.cb_flange_face.SelectedIndex
        if not restore_state and 0 <= prev_idx < len(self.current_flange_face_options):
            prev_face = self.current_flange_face_options[prev_idx][0]

        self.current_flange_row = row
        self.current_flange_face_options = get_flange_face_options(row)
        face_disp = [disp for _, disp in self.current_flange_face_options]
        self._fill_combo(self.cb_flange_face, face_disp)

        if len(self.current_flange_face_options) > 0:
            face_ids = [fid for fid, _ in self.current_flange_face_options]
            face_idx = 0
            if restore_state:
                saved_face = to_unicode(self.saved_state.get("flange_face", u""))
                if saved_face in face_ids:
                    face_idx = face_ids.index(saved_face)
                elif u"1" in face_ids:
                    face_idx = face_ids.index(u"1")
            else:
                if prev_face and prev_face in face_ids:
                    face_idx = face_ids.index(prev_face)
                elif u"1" in face_ids:
                    face_idx = face_ids.index(u"1")
            self.cb_flange_face.SelectedIndex = face_idx
            self._update_params_label(-1)
            self.btn_build.Enabled = True
        else:
            self.lbl_params_info.Text = u"Розміри: —"
            self.btn_build.Enabled = False

    def _update_params_label(self, idx):
        std_idx = self.cb_standard.SelectedIndex
        std_meta = None
        builder_key = ""
        flange_type = ""
        has_len = False
        if 0 <= std_idx < len(self.current_standards):
            std_meta = self.current_standards[std_idx]
            builder_key = str(std_meta.get("builder", ""))
            flange_type = str(std_meta.get("flange_type", ""))
            has_len = bool(std_meta.get("has_length", False))

        if builder_key == "flange":
            row = self.current_flange_row
            if not row:
                self.lbl_params_info.Text = u"Розміри: —"
                return
            parts = [
                u"D = {0}".format(to_unicode(row.get(u"D", u""))),
                u"D₁ = {0}".format(to_unicode(row.get(u"D1", u""))),
                u"b = {0}".format(to_unicode(row.get(u"b", u""))),
                u"Ø отв. = {0}".format(to_unicode(row.get(u"bore", u""))),
                u"{0}×Ø{1}".format(to_unicode(row.get(u"n", u"")), to_unicode(row.get(u"d", u""))),
                u"болт M{0}".format(to_unicode(row.get(u"bolt", u""))),
            ]
            if flange_type == "weld_neck" or to_unicode(row.get(u"h4", u"")).strip():
                if to_unicode(row.get(u"h4", u"")).strip():
                    parts.append(u"h₄ = {0}".format(to_unicode(row.get(u"h4", u""))))
                if to_unicode(row.get(u"Dm", u"")).strip():
                    parts.append(u"Dm = {0}".format(to_unicode(row.get(u"Dm", u""))))
                if to_unicode(row.get(u"Dn", u"")).strip():
                    parts.append(u"Dn = {0}".format(to_unicode(row.get(u"Dn", u""))))
            self.lbl_params_info.Text = u"Розміри (мм):\n" + u"   •   ".join(parts)
            return

        if idx < 0 or idx >= len(self.current_rows):
            self.lbl_params_info.Text = u"Розміри: —"
            return

        label_map = {
            u"d_out": u"Ø зовн.",
            u"d_in": u"Ø отв.",
            u"t": u"t",
            u"chamfer": u"c",
            u"s": u"S",
            u"m": u"h",
            u"k": u"k",
            u"pitch": u"P",
            u"d_bore": u"Ø отв.",
            u"d_eff": u"d_eff",
            u"d": u"d"
        }

        row = self.current_rows[idx]
        col_order = self.dm.get_standard_headers(std_meta) if std_meta else list(row.keys())
        if not col_order:
            col_order = list(row.keys())

        parts = []
        for k in col_order:
            if k not in row or k == u"size" or k.startswith(u"_"):
                continue
            v = row[k]
            if builder_key == "flat_washer" and k == u"d":
                continue
            if k == u"chamfer":
                try:
                    if float(to_unicode(v).replace(u",", u".")) <= 1e-6:
                        continue
                except Exception:
                    pass
            if isinstance(v, _STR_TYPE) and v.strip() == u"":
                continue
            disp_k = label_map.get(k, to_unicode(k))
            parts.append(u"{0} = {1}".format(disp_k, to_unicode(v)))

        if has_len:
            parts.append(u"L = {0}".format(PartPreviewRenderer._fmt(float(self.num_length.Value))))

        self.lbl_params_info.Text = u"Розміри (мм):\n" + u"   •   ".join(parts)

    def _refresh_database_from_source(self, source_dir):
        prev_cursor = self.form.Cursor
        try:
            self.form.Cursor = WinForms.Cursors.WaitCursor
            self._set_status(u"Синхронізація бази з мережі...", UITheme.STATUS_INFO)
            WinForms.Application.DoEvents()

            copied = sync_data_to_cache(source_dir, get_cache_dir())
            self.source_base_dir = to_unicode(source_dir)
            self.saved_state = self._collect_state()
            self.dm.reload(get_cache_dir())
            self._refresh_from_data_manager(restore_state=True)
            self._save_current_state()

            self._set_status(u"Базу оновлено! Скопійовано файлів: {0}".format(copied), UITheme.STATUS_OK)
        except Exception as ex:
            self._set_status(u"Помилка синхронізації бази.", UITheme.STATUS_ERR)
            print(traceback.format_exc())
            WinForms.MessageBox.Show(
                u"Не вдалося оновити базу:\n" + to_unicode(str(ex)),
                APP_TITLE
            )
        finally:
            self.form.Cursor = prev_cursor

    def _on_browse_click(self, sender, args):
        dlg = WinForms.FolderBrowserDialog()
        dlg.Description = u"Оберіть кореневу папку бази стандартних виробів (яка містить папку data)"
        if IO.Directory.Exists(self.source_base_dir):
            dlg.SelectedPath = self.source_base_dir
        if dlg.ShowDialog() == WinForms.DialogResult.OK:
            self._refresh_database_from_source(dlg.SelectedPath)

    def _on_reload_click(self, sender, args):
        self._refresh_database_from_source(self.source_base_dir)

    def _on_category_changed(self, sender, args):
        if self._is_loading:
            return
        self._is_loading = True
        try:
            self._load_category_standards(self.cb_category.SelectedItem, restore_state=False)
        finally:
            self._is_loading = False

    def _on_standard_changed(self, sender, args):
        if self._is_loading:
            return
        self._is_loading = True
        try:
            self._load_standard_sizes(self.cb_standard.SelectedIndex, restore_state=False)
        finally:
            self._is_loading = False

    def _on_size_changed(self, sender, args):
        if self._is_loading:
            return
        self._update_params_label(self.cb_size.SelectedIndex)
        self.pb_preview.Invalidate()

    def _on_flange_pipe_changed(self, sender, args):
        if self._is_loading:
            return
        self._is_loading = True
        try:
            idx = self.cb_flange_pipe.SelectedIndex
            if 0 <= idx < len(self.current_flange_pipes):
                self._load_flange_pns(self.current_flange_pipes[idx], restore_state=False)
            self.pb_preview.Invalidate()
        finally:
            self._is_loading = False

    def _on_flange_pn_changed(self, sender, args):
        if self._is_loading:
            return
        self._is_loading = True
        try:
            idx = self.cb_flange_pn.SelectedIndex
            if 0 <= idx < len(self.current_flange_pn_options):
                self._load_flange_faces(self.current_flange_pn_options[idx][1], restore_state=False)
            self.pb_preview.Invalidate()
        finally:
            self._is_loading = False

    def _on_flange_face_changed(self, sender, args):
        if self._is_loading:
            return
        self._update_params_label(-1)
        self.pb_preview.Invalidate()

    def _on_build_click(self, sender, args):
        std_idx = self.cb_standard.SelectedIndex
        if std_idx < 0 or std_idx >= len(self.current_standards):
            self._set_status(u"Оберіть стандарт і типорозмір.", UITheme.STATUS_ERR)
            return

        std_meta = self.current_standards[std_idx]
        builder_key = str(std_meta.get("builder", ""))
        face_id = u"0"
        flange_type = u""

        if builder_key == "flange":
            row = self.current_flange_row
            face_idx = self.cb_flange_face.SelectedIndex
            if row is None or face_idx < 0 or face_idx >= len(self.current_flange_face_options):
                self._set_status(u"Оберіть трубу, тиск і виконання фланця.", UITheme.STATUS_ERR)
                return
            face_id = self.current_flange_face_options[face_idx][0]
            flange_type = to_unicode(std_meta.get("flange_type", u"flat"))
        else:
            size_idx = self.cb_size.SelectedIndex
            if size_idx < 0 or size_idx >= len(self.current_rows):
                self._set_status(u"Оберіть стандарт і типорозмір.", UITheme.STATUS_ERR)
                return
            row = self.current_rows[size_idx]

        if builder_key not in BUILDER_REGISTRY:
            WinForms.MessageBox.Show(
                u"Будівельник '{0}' ще не реалізований.".format(to_unicode(builder_key)),
                APP_TITLE
            )
            return

        self._save_current_state()

        builder_fn = BUILDER_REGISTRY[builder_key]
        has_len = bool(std_meta.get("has_length", False))
        length_val = float(self.num_length.Value)
        options = {
            "length": length_val,
            "lod": self.lod,
            "use_d_eff": False
        }
        if builder_key == "flange":
            options["face"] = face_id
            options["flange_type"] = flange_type

        prev_cursor = self.form.Cursor
        try:
            self.form.Cursor = WinForms.Cursors.WaitCursor
            sw = Stopwatch()
            sw.Start()

            built = builder_fn(LocalFrame.world(), row, options)
            t_build = sw.ElapsedMilliseconds
            sw.Restart()

            if builder_key == "flange":
                group_name = u"{0}_{1}_isp{2}".format(
                    to_unicode(std_meta.get("id", u"Part")),
                    to_unicode(row["size"]),
                    to_unicode(face_id)
                ).replace(u" ", u"_")
            elif has_len:
                group_name = u"{0}_{1}x{2}".format(
                    to_unicode(std_meta.get("id", u"Part")),
                    to_unicode(row["size"]),
                    int(round(length_val))
                ).replace(u" ", u"_")
            else:
                group_name = u"{0}_{1}".format(
                    to_unicode(std_meta.get("id", u"Part")),
                    to_unicode(row["size"])
                ).replace(u" ", u"_")

            CAEHelper.commit_bodies(
                group_name,
                built,
                create_component=True,
                create_ns=False
            )
            t_commit = sw.ElapsedMilliseconds
            print("[BUILD] Total: build={0} ms, commit+color={1} ms".format(t_build, t_commit))

            self._set_status(u"Готово! Побудовано: {0}".format(group_name), UITheme.STATUS_OK)
        except Exception as ex:
            self._set_status(u"Помилка побудови (див. консоль).", UITheme.STATUS_ERR)
            print("=== StandardParts_SC Error ===")
            print(traceback.format_exc())
            WinForms.MessageBox.Show(u"Помилка побудови:\n" + to_unicode(str(ex)), APP_TITLE)
        finally:
            self.form.Cursor = prev_cursor

    def _on_form_closing(self, sender, args):
        self._save_current_state()

    def _on_close_click(self, sender, args):
        self.form.Close()


# ==============================================================================
# 7. ТОЧКА ВХОДУ
# ==============================================================================
def main():
    startup_mark("Class & builder definitions")

    saved_state = StateManager.load()
    startup_mark("State load")

    source_base = saved_state.get("base_dir", DEFAULT_BASE_DIR) or DEFAULT_BASE_DIR
    cache_base = get_cache_dir()
    cache_catalog = IO.Path.Combine(IO.Path.Combine(cache_base, u"data"), u"catalog.json")

    init_warning = None
    # Мережева папка Y: опитується ТІЛЬКИ якщо локальний кеш ще не створений
    if not IO.File.Exists(cache_catalog):
        try:
            sync_data_to_cache(source_base, cache_base)
            startup_mark("Initial sync Y: -> local cache")
        except Exception as ex:
            init_warning = u"Не вдалося створити кеш: " + to_unicode(str(ex))
            print(traceback.format_exc())
            startup_mark("Initial sync FAILED")
    else:
        startup_mark("Local cache ready (no Y: access)")

    dm = DataManager(cache_base)
    if not dm.is_loaded and init_warning is None:
        # Локальний кеш пошкоджений — пробуємо автоматичне відновлення з джерела
        try:
            sync_data_to_cache(source_base, cache_base)
            dm.reload(cache_base)
            startup_mark("Cache recovery sync")
        except Exception as ex:
            init_warning = u"Кеш пошкоджено, відновлення не вдалося: " + to_unicode(str(ex))
            print(traceback.format_exc())

    startup_mark("DataManager / catalog load")

    form = StandardPartsForm(dm, source_base, saved_state, init_warning=init_warning)
    form.show_dialog()


try:
    main()
finally:
    if _TRACE_DISABLED and _PREV_TRACE is not None:
        try:
            sys.settrace(_PREV_TRACE)
        except Exception:
            pass