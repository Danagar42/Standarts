# -*- coding: utf-8 -*-
"""
Базові константи, профайлер запуску, сувора валідація параметрів CSV,
збереження стану користувача та атомарна синхронізація локального кешу бази й коду.
"""

import json
import math
import re
import time

try:
    import clr
    import System
    import System.IO as IO
    from System.IO import SearchOption
    import System.Text as Text
    from System.Diagnostics import Stopwatch
    HAS_CLR = True
except Exception:
    HAS_CLR = False
    System = None
    IO = None
    SearchOption = None
    Text = None
    Stopwatch = None


MM = 0.001
APP_VERSION = u"0.17.0"
APP_TITLE = u"StandardParts SC (v" + APP_VERSION + u")"
DEFAULT_BASE_DIR = u"Y:\\Exchange\\Демиденко\\База\\Скрипти\\Стандартні вироби"
CODE_NEEDS_RELOAD = False

try:
    _STR_TYPE = basestring
except NameError:
    _STR_TYPE = str


# ==============================================================================
# ПРОФАЙЛЕР ЗАПУСКУ
# ==============================================================================
_total_offset_ms = 0
_step_t0 = time.clock() if hasattr(time, "clock") else time.time()
_sw_total = None
_sw_step = None


def _now_ms():
    return int(round((time.clock() if hasattr(time, "clock") else time.time()) * 1000.0))


def reset_startup_timer(initial_elapsed_ms=0):
    global _total_offset_ms, _step_t0, _sw_total, _sw_step
    _total_offset_ms = int(initial_elapsed_ms)
    if HAS_CLR and Stopwatch is not None:
        _sw_total = Stopwatch()
        _sw_step = Stopwatch()
        _sw_total.Start()
        _sw_step.Start()
    else:
        _step_t0 = _now_ms()


def startup_mark(label):
    """Виводить у консоль час виконання етапу та загальний час від старту скрипта (мс)."""
    global _step_t0
    if _sw_total is not None and _sw_step is not None:
        step_ms = _sw_step.ElapsedMilliseconds
        total_ms = _total_offset_ms + _sw_total.ElapsedMilliseconds
        _sw_step.Restart()
    else:
        now = _now_ms()
        step_ms = now - _step_t0
        total_ms = _total_offset_ms + step_ms
        _step_t0 = now
    print("[STARTUP] {0}: +{1} ms (total: {2} ms)".format(label, step_ms, total_ms))


def make_stopwatch():
    """Повертає .NET Stopwatch або легкий Python-аналог для замірів у тестах."""
    if HAS_CLR and Stopwatch is not None:
        sw = Stopwatch()
        sw.Start()
        return sw

    class _PyStopwatch(object):
        def __init__(self):
            self._t0 = time.time()

        @property
        def ElapsedMilliseconds(self):
            return int(round((time.time() - self._t0) * 1000.0))

        def Restart(self):
            self._t0 = time.time()

    return _PyStopwatch()


# ==============================================================================
# ТЕКСТ, ЧИТАННЯ ФАЙЛІВ ТА СУВОРА ВАЛІДАЦІЯ ЧИСЕЛ
# ==============================================================================
def to_unicode(val):
    if val is None:
        return u""
    try:
        u_type = unicode
    except NameError:
        return str(val)
    if isinstance(val, u_type):
        return val
    try:
        return u_type(val)
    except Exception:
        try:
            return str(val).decode("utf-8", "replace")
        except Exception:
            return u""


_RE_DEC_DOT = re.compile(u"(\\d)\\.(\\d)")


def fmt_num_ua(val, max_dec=2):
    """Форматує число для інтерфейсу та ескізів із комою ',' як десятковим роздільником."""
    f = float(val)
    if abs(f - round(f)) < 1e-4:
        return u"{0}".format(int(round(f)))
    fmt_tpl = u"{0:." + to_unicode(int(max_dec)) + u"f}"
    return fmt_tpl.format(f).rstrip(u"0").rstrip(u".").replace(u".", u",")


def fmt_str_ua(val):
    """Замінює крапку на кому в числовому рядку з CSV для відображення в UI."""
    s = to_unicode(val).strip()
    if not s:
        return u""
    try:
        float(s.replace(u",", u"."))
        return s.replace(u".", u",")
    except Exception:
        return s


def fmt_decimal_text(text):
    """Замінює крапки між цифрами на коми в довільному підписі (наприклад, Ø21.3 -> Ø21,3)."""
    return _RE_DEC_DOT.sub(u"\\1,\\2", to_unicode(text))


def extract_std_code(std_meta):
    """
    Витягує чистий короткий код стандарту для іменування компонентів у дереві SpaceClaim:
    наприклад, 'ГОСТ 8240-97 (Серія П) — ...' -> 'ГОСТ_8240-97', 'ISO 4762 / DIN 912 — ...' -> 'ISO_4762'.
    """
    if not isinstance(std_meta, dict):
        return u""
    raw_name = to_unicode(std_meta.get("name", u"")).strip()
    if raw_name:
        head = raw_name.split(u"—")[0].strip()
        head = head.split(u"(")[0].strip()
        head = head.split(u"/")[0].strip()
        head = re.sub(u"\\s+", u"_", head)
        if head:
            return head
    return to_unicode(std_meta.get("id", u"")).strip().replace(u" ", u"_")


def make_part_group_name(builder_key, std_meta, row, options=None):
    """
    Формує зрозуміле інженерне ім'я компонента у дереві SpaceClaim (тип виробу + типорозмір + стандарт):
    наприклад: 'Швелер_24П_L1000_ГОСТ_8240-97', 'Болт_M20x80_ГОСТ_7798-70', 'Фланець_плоский_DN100_PN1.6_Вик1_ГОСТ_12820-80'.
    """
    opts = options or {}
    std_id = to_unicode((std_meta or {}).get("id", u"")).strip().lower()
    std_code = extract_std_code(std_meta)
    sz_raw = to_unicode((row or {}).get(u"size", u"")).strip()
    sz_clean = sz_raw.replace(u" ", u"_").replace(u"×", u"x").replace(u"→", u"-")

    if builder_key == "steel_channel":
        l_str = u"L{0}".format(int(round(float(opts.get("length", 1000.0)))))
        parts = [u"Швелер", sz_clean, l_str, std_code]
    elif builder_key == "steel_bent_channel":
        l_str = u"L{0}".format(int(round(float(opts.get("length", 1000.0)))))
        parts = [u"Швелер_гнутий", sz_clean, l_str, std_code]
    elif builder_key == "steel_ibeam":
        l_str = u"L{0}".format(int(round(float(opts.get("length", 1000.0)))))
        parts = [u"Двотавр", sz_clean, l_str, std_code]
    elif builder_key == "steel_angle":
        l_str = u"L{0}".format(int(round(float(opts.get("length", 1000.0)))))
        parts = [u"Кутик", sz_clean, l_str, std_code]
    elif builder_key == "steel_rect_tube":
        l_str = u"L{0}".format(int(round(float(opts.get("length", 1000.0)))))
        parts = [u"Труба_профільна", sz_clean, l_str, std_code]
    elif builder_key == "steel_bar":
        l_str = u"L{0}".format(int(round(float(opts.get("length", 1000.0)))))
        shp = to_unicode((row or {}).get(u"shape", u"round")).strip().lower()
        if shp == u"square":
            prefix = u"Квадрат"
            dim_s = to_unicode((row or {}).get(u"d", sz_clean)).strip()
        elif shp == u"hex":
            prefix = u"Шестигранник"
            dim_s = u"S" + to_unicode((row or {}).get(u"d", sz_clean)).strip()
        elif shp == u"flat":
            prefix = u"Штаба"
            dim_s = u"{0}x{1}".format(
                to_unicode((row or {}).get(u"b", (row or {}).get(u"d", u""))).strip(),
                to_unicode((row or {}).get(u"t", u"")).strip(),
            )
        else:
            prefix = u"Круг"
            dim_s = to_unicode((row or {}).get(u"d", sz_clean)).strip()
        parts = [prefix, dim_s, l_str, std_code]
    elif builder_key == "round_pipe":
        d_s = to_unicode((row or {}).get(u"D", u"")).strip()
        t_v = float(opts.get("wall_t", 4.0))
        t_s = u"{0}".format(int(round(t_v))) if abs(t_v - round(t_v)) < 1e-4 else u"{0:.1f}".format(t_v).rstrip(u"0").rstrip(u".")
        l_str = u"L{0}".format(int(round(float(opts.get("length", 1000.0)))))
        parts = [u"Труба", u"{0}x{1}".format(d_s, t_s), l_str, std_code]
    elif builder_key == "pipe_tee":
        d_s = to_unicode((row or {}).get(u"D", u"")).strip()
        d1_s = to_unicode((row or {}).get(u"D1", d_s)).strip()
        tag = d_s if d_s == d1_s else u"{0}x{1}".format(d_s, d1_s)
        parts = [u"Трійник", tag, std_code]
    elif builder_key == "elliptical_cap":
        d_s = to_unicode((row or {}).get(u"D", u"")).strip()
        t_v = float(opts.get("wall_t", 4.0))
        t_s = u"{0}".format(int(round(t_v))) if abs(t_v - round(t_v)) < 1e-4 else u"{0:.1f}".format(t_v).rstrip(u"0").rstrip(u".")
        parts = [u"Заглушка_еліптична", u"{0}x{1}".format(d_s, t_s), std_code]
    elif builder_key == "flange_blind":
        dn_s = to_unicode((row or {}).get(u"dn", u"")).strip()
        pn_s = to_unicode((row or {}).get(u"pressure", u"")).strip()
        parts = [u"Заглушка_фланцева", u"DN{0}_PN{1}".format(dn_s, pn_s), std_code]
    elif builder_key == "elliptical_head":
        din_s = to_unicode((row or {}).get(u"D_in", u"")).strip()
        t_v = float(opts.get("wall_t", 8.0))
        t_s = u"{0}".format(int(round(t_v))) if abs(t_v - round(t_v)) < 1e-4 else u"{0:.1f}".format(t_v).rstrip(u"0").rstrip(u".")
        parts = [u"Днище_еліптичне", u"D{0}x{1}".format(din_s, t_s), std_code]
    elif builder_key == "eye_bolt":
        parts = [u"Рим-болт", sz_clean, std_code]
    elif builder_key == "hex_bolt":
        l_int = int(round(float(opts.get("length", 80.0))))
        parts = [u"Болт", u"{0}x{1}".format(sz_clean, l_int), std_code]
    elif builder_key == "socket_cap_screw":
        l_int = int(round(float(opts.get("length", 40.0))))
        parts = [u"Гвинт", u"{0}x{1}".format(sz_clean, l_int), std_code]
    elif builder_key == "stud":
        l_int = int(round(float(opts.get("length", 140.0))))
        parts = [u"Шпилька", u"{0}x{1}".format(sz_clean, l_int), std_code]
    elif builder_key == "hex_nut":
        if std_id in (u"gost-5916-70", u"iso-4035"):
            prefix = u"Гайка_низька"
        elif std_id in (u"gost-15523-70", u"din-6330"):
            prefix = u"Гайка_висока"
        else:
            prefix = u"Гайка"
        parts = [prefix, sz_clean, std_code]
    elif builder_key == "flat_washer":
        parts = [u"Шайба", sz_clean, std_code]
    elif builder_key == "spring_washer":
        parts = [u"Шайба_Гровер", sz_clean, std_code]
    elif builder_key == "flange":
        fl_type = to_unicode((std_meta or {}).get("flange_type", u"flat")).strip().lower()
        prefix = u"Фланець_комірцевий" if fl_type == u"weld_neck" else u"Фланець_плоский"
        face_id = to_unicode(opts.get("face", u"0")).strip() or u"0"
        parts = [prefix, sz_clean, u"Вик" + face_id, std_code]
    elif builder_key == "pipe_elbow":
        d_s = to_unicode((row or {}).get(u"D", u"")).strip()
        t_v = float(opts.get("wall_t", 4.0))
        t_s = u"{0}".format(int(round(t_v))) if abs(t_v - round(t_v)) < 1e-4 else u"{0:.1f}".format(t_v).rstrip(u"0").rstrip(u".")
        ang_s = u"{0}deg".format(int(round(float(opts.get("angle_deg", 90.0)))))
        parts = [u"Відвід", ang_s, u"{0}x{1}".format(d_s, t_s), std_code]
    elif builder_key == "concentric_reducer":
        d_s = to_unicode((row or {}).get(u"D", u"")).strip()
        d1_s = to_unicode((row or {}).get(u"D1", u"")).strip()
        parts = [u"Перехід", u"{0}x{1}".format(d_s, d1_s), std_code]
    elif builder_key == "eccentric_reducer":
        d_s = to_unicode((row or {}).get(u"D", u"")).strip()
        d1_s = to_unicode((row or {}).get(u"D1", u"")).strip()
        parts = [u"Перехід_ексц", u"{0}x{1}".format(d_s, d1_s), std_code]
    elif builder_key == "standalone_gasket":
        dn_s = to_unicode((row or {}).get(u"dn", u"")).strip()
        pn_s = to_unicode((row or {}).get(u"pressure", u"")).strip()
        parts = [u"Прокладка", u"DN{0}_PN{1}".format(dn_s, pn_s), std_code]
    elif builder_key == "anchor_bolt":
        l_int = int(round(float(opts.get("length", 600.0))))
        parts = [u"Анкер", u"{0}x{1}".format(sz_clean, l_int), std_code]
    elif builder_key == "flange_bolt":
        l_int = int(round(float(opts.get("length", 50.0))))
        parts = [u"Болт_фланц", u"{0}x{1}".format(sz_clean, l_int), std_code]
    elif builder_key == "flange_nut":
        parts = [u"Гайка_фланц", sz_clean, std_code]
    elif builder_key == "cap_nut":
        parts = [u"Гайка_ковп", sz_clean, std_code]
    elif builder_key == "lock_nut":
        parts = [u"Гайка_самоконтр", sz_clean, std_code]
    elif builder_key == "countersunk_screw":
        l_int = int(round(float(opts.get("length", 30.0))))
        parts = [u"Гвинт_потайн", u"{0}x{1}".format(sz_clean, l_int), std_code]
    elif builder_key == "set_screw":
        l_int = int(round(float(opts.get("length", 16.0))))
        parts = [u"Гвинт_устан", u"{0}x{1}".format(sz_clean, l_int), std_code]
    elif builder_key == "parallel_key":
        l_int = int(round(float(opts.get("length", 45.0))))
        b_s = to_unicode((row or {}).get(u"b", u"")).strip()
        h_s = to_unicode((row or {}).get(u"h", u"")).strip()
        parts = [u"Шпонка", u"{0}x{1}x{2}".format(b_s, h_s, l_int), std_code]
    elif builder_key == "dowel_pin":
        l_int = int(round(float(opts.get("length", 36.0))))
        d_s = to_unicode((row or {}).get(u"d", u"")).strip()
        parts = [u"Штифт", u"{0}x{1}".format(d_s, l_int), std_code]
    elif builder_key == "circlip":
        d_s = to_unicode((row or {}).get(u"d_nom", u"")).strip()
        parts = [u"Кільце_стоп", u"D" + d_s, std_code]
    elif builder_key == "rolling_bearing":
        code_s = to_unicode((row or {}).get(u"code", sz_clean)).strip()
        parts = [u"Підшипник", code_s, std_code]
    elif builder_key == "instrument_boss":
        l_int = int(round(float(opts.get("length", 60.0))))
        th_s = to_unicode((row or {}).get(u"thread_lbl", u"")).strip().replace(u"/", u"-")
        parts = [u"Бобишка", th_s, u"L{0}".format(l_int), std_code]
    elif builder_key == "pipe_clamp":
        dn_s = to_unicode((row or {}).get(u"dn", u"")).strip()
        parts = [u"Хомут", u"DN" + dn_s, std_code]
    elif builder_key == "lifting_lug":
        q_s = to_unicode((row or {}).get(u"q_ton", u"")).strip()
        parts = [u"Вушко", u"Q{0}т".format(q_s), std_code]
    elif builder_key == "vessel_lug":
        q_s = to_unicode((row or {}).get(u"load_kn", u"")).strip()
        parts = [u"Опора_лапа", u"Q{0}кН".format(q_s), std_code]
    elif builder_key == "saddle_support":
        d_s = to_unicode((row or {}).get(u"D_vessel", u"")).strip()
        parts = [u"Опора_сідлова", u"D" + d_s, std_code]
    else:
        parts = [std_code or u"Деталь", sz_clean]

    return u"_".join([p for p in parts if p])


def read_text_smart(file_path):
    """
    Читає текстовий файл через .NET (коректно працює з кирилицею в шляхах).
    Автоматично розпізнає UTF-8 (з BOM і без) та Windows-1251 (збереження з Excel).
    """
    if not HAS_CLR:
        with open(file_path, "rb") as f:
            raw = f.read()
        if raw.startswith(b"\xef\xbb\xbf"):
            return raw[3:].decode("utf-8")
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("cp1251")

    raw_bytes = IO.File.ReadAllBytes(file_path)
    if raw_bytes.Length == 0:
        return u""

    if raw_bytes.Length >= 3 and raw_bytes[0] == 0xEF and raw_bytes[1] == 0xBB and raw_bytes[2] == 0xBF:
        return Text.Encoding.UTF8.GetString(raw_bytes, 3, raw_bytes.Length - 3)

    try:
        strict_utf8 = Text.UTF8Encoding(False, True)
        txt = strict_utf8.GetString(raw_bytes)
    except Exception:
        txt = Text.Encoding.GetEncoding(1251).GetString(raw_bytes)

    if len(txt) > 0 and ord(txt[0]) == 0xFEFF:
        txt = txt[1:]
    return txt


def req_float(row, key, positive=True, allow_zero=False):
    """Суворе зчитування обов'язкового числового параметра з рядка CSV."""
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


def get_parsed_faces(row):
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
        parsed = json.loads(faces_raw)
    try:
        row[u"_faces_parsed"] = parsed
    except Exception:
        pass
    return parsed


# ==============================================================================
# ЗБЕРЕЖЕННЯ СТАНУ ТА АТОМАРНЕ ЛОКАЛЬНЕ КЕШУВАННЯ (%LOCALAPPDATA%)
# ==============================================================================
def get_app_data_root():
    local_app = System.Environment.GetFolderPath(
        System.Environment.SpecialFolder.LocalApplicationData
    )
    return IO.Path.Combine(local_app, u"StandardParts_SC")


def get_cache_dir():
    return IO.Path.Combine(get_app_data_root(), u"Database")


def get_code_cache_dir():
    return IO.Path.Combine(get_app_data_root(), u"Code")


def sync_code_to_cache(source_base):
    """
    Оновлює локальну копію sp_lib/ із мережевого джерела, якщо вона там присутня,
    та видаляє застарілі .py-файли, яких більше немає у джерелі.
    """
    global CODE_NEEDS_RELOAD
    if not HAS_CLR:
        return 0
    src_lib = IO.Path.Combine(to_unicode(source_base), u"sp_lib")
    if not IO.Directory.Exists(src_lib):
        return 0
    dst_lib = IO.Path.Combine(get_code_cache_dir(), u"sp_lib")
    if not IO.Directory.Exists(dst_lib):
        IO.Directory.CreateDirectory(dst_lib)
    files = IO.Directory.GetFiles(src_lib, u"*.py", SearchOption.AllDirectories)
    prefix_len = len(src_lib.rstrip(u"\\/")) + 1
    copied = 0
    valid_rel = set()
    for src in files:
        rel = src[prefix_len:]
        valid_rel.add(rel.lower())
        dst = IO.Path.Combine(dst_lib, rel)
        folder = IO.Path.GetDirectoryName(dst)
        if not IO.Directory.Exists(folder):
            IO.Directory.CreateDirectory(folder)
        IO.File.Copy(src, dst, True)
        copied += 1

    # Очищення застарілих .py-файлів у кеші коду
    dst_prefix_len = len(dst_lib.rstrip(u"\\/")) + 1
    for existing in IO.Directory.GetFiles(dst_lib, u"*.py", SearchOption.AllDirectories):
        rel_ex = existing[dst_prefix_len:].lower()
        if rel_ex not in valid_rel:
            try:
                IO.File.Delete(existing)
            except Exception:
                pass

    if copied > 0:
        CODE_NEEDS_RELOAD = True
    return copied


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

        staging_cat = IO.Path.Combine(staging_data, u"catalog.json")
        if not IO.File.Exists(staging_cat):
            raise IOError(u"Не вдалося скопіювати catalog.json у тимчасову папку.")

        parsed = json.loads(read_text_smart(staging_cat))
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

        # Заодно підтягуємо можливі оновлення sp_lib/*.py у локальний кеш
        try:
            sync_code_to_cache(source_base)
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
        if not HAS_CLR:
            return {}
        path = StateManager._state_path()
        if not IO.File.Exists(path):
            return {}
        try:
            txt = read_text_smart(path)
            data = json.loads(txt)
            return data if isinstance(data, dict) else {}
        except Exception as ex:
            print("[WARN] Не вдалося прочитати last_state.json: " + to_unicode(str(ex)))
            return {}

    @staticmethod
    def save(state_dict):
        if not HAS_CLR:
            return
        try:
            path = StateManager._state_path()
            folder = IO.Path.GetDirectoryName(path)
            if not IO.Directory.Exists(folder):
                IO.Directory.CreateDirectory(folder)
            txt = json.dumps(state_dict, ensure_ascii=False, indent=2)
            IO.File.WriteAllText(path, to_unicode(txt), Text.UTF8Encoding(False))
        except Exception as ex:
            print("[WARN] Не вдалося зберегти last_state.json: " + to_unicode(str(ex)))