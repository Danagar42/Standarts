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
APP_VERSION = u"0.19.2"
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
        if isinstance(val, bytes):
            for enc in ("utf-8", "cp1251"):
                try:
                    return val.decode(enc)
                except Exception:
                    pass
            return val.decode("utf-8", "replace")
        return str(val)
    if isinstance(val, u_type):
        return val
    if isinstance(val, str):
        for enc in ("utf-8", "cp1251"):
            try:
                return val.decode(enc)
            except Exception:
                pass
        return val.decode("utf-8", "replace")
    try:
        return u_type(val)
    except Exception:
        try:
            return u_type(repr(val))
        except Exception:
            return u""


def exc_to_unicode(ex):
    """Безпечно перетворює Python/.NET-виняток у unicode-рядок без str(ex) на кирилиці."""
    if ex is None:
        return u""
    msg_net = getattr(ex, "Message", None)
    if msg_net is not None:
        s_net = to_unicode(msg_net)
        if s_net:
            return s_net
    args = getattr(ex, "args", None)
    if args:
        if len(args) == 1:
            s_arg = to_unicode(args[0])
            if s_arg:
                return s_arg
        else:
            parts = [to_unicode(a) for a in args if a is not None]
            parts = [p for p in parts if p]
            if parts:
                return u": ".join(parts)
    msg_py = getattr(ex, "message", None)
    if msg_py:
        s_py = to_unicode(msg_py)
        if s_py:
            return s_py
    try:
        return to_unicode(ex)
    except Exception:
        try:
            return to_unicode(repr(ex))
        except Exception:
            return to_unicode(type(ex).__name__)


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
        eff_l = resolve_effective_length("anchor_bolt", row, opts.get("length", 600.0), opts.get("variant", u""))
        l_int = int(round(eff_l))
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
        eff_l = resolve_effective_length("countersunk_screw", row, opts.get("length", 30.0), opts.get("variant", u""))
        l_int = int(round(eff_l))
        parts = [u"Гвинт_потайн", u"{0}x{1}".format(sz_clean, l_int), std_code]
    elif builder_key == "set_screw":
        l_int = int(round(float(opts.get("length", 16.0))))
        parts = [u"Гвинт_устан", u"{0}x{1}".format(sz_clean, l_int), std_code]
    elif builder_key == "parallel_key":
        eff_l = resolve_effective_length("parallel_key", row, opts.get("length", 45.0), opts.get("variant", u""))
        l_int = int(round(eff_l))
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
        eff_l = resolve_effective_length("instrument_boss", row, opts.get("length", 60.0), opts.get("variant", u""))
        l_int = int(round(eff_l))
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
    elif builder_key == "power_stud":
        eff_l = resolve_effective_length("power_stud", row, opts.get("length", 140.0), opts.get("variant", u""))
        parts = [u"Шпилька_енерг", u"{0}x{1}".format(sz_clean, int(round(eff_l))), std_code]
    elif builder_key == "seismic_anchor":
        eff_l = resolve_effective_length("seismic_anchor", row, opts.get("length", 115.0))
        parts = [u"Анкер_сейсм", u"{0}x{1}".format(sz_clean, int(round(eff_l))), std_code]
    elif builder_key == "branch_nozzle":
        eff_l = resolve_effective_length("branch_nozzle", row, opts.get("length", 135.0))
        dn_b = to_unicode((row or {}).get(u"dn_branch", u"")).strip()
        parts = [u"Штуцер_відгалуж", u"DN{0}_L{1}".format(dn_b, int(round(eff_l))), std_code]
    elif builder_key == "ribbed_flat_cap":
        dn_s = to_unicode((row or {}).get(u"dn", u"")).strip()
        parts = [u"Заглушка_плоска", u"DN" + dn_s, std_code]
    elif builder_key == "anchor_plate":
        b_s = to_unicode((row or {}).get(u"B", u"")).strip()
        l_s = to_unicode((row or {}).get(u"L", u"")).strip()
        t_v = float(opts.get("wall_t", opt_float(row or {}, u"t_default", 16.0, allow_zero=False)))
        var_s = to_unicode(opts.get("variant", u"4")).strip() or u"4"
        parts = [u"Плита_опорна", u"{0}x{1}x{2}".format(b_s, l_s, fmt_num_ua(t_v).replace(u",", u".")), u"{0}отв".format(var_s), std_code]
    elif builder_key == "tubular_leg_support":
        eff_l = resolve_effective_length("tubular_leg_support", row, opts.get("length", 700.0))
        q_s = to_unicode((row or {}).get(u"load_kn", u"")).strip()
        parts = [u"Опора_стійка", u"Q{0}кН_H{1}".format(q_s, int(round(eff_l))), std_code]
    elif builder_key == "skirt_support":
        eff_l = resolve_effective_length("skirt_support", row, opts.get("length", 1400.0))
        d_s = to_unicode((row or {}).get(u"D_vessel", u"")).strip()
        parts = [u"Опора_спідниця", u"D{0}_H{1}".format(d_s, int(round(eff_l))), std_code]
    elif builder_key == "vessel_nozzle_assembly":
        eff_l = resolve_effective_length("vessel_nozzle_assembly", row, opts.get("length", 240.0))
        dn_s = to_unicode((row or {}).get(u"dn", u"")).strip()
        parts = [u"Штуцер_апар", u"DN{0}_L{1}".format(dn_s, int(round(eff_l))), std_code]
    elif builder_key == "vessel_manway":
        eff_l = resolve_effective_length("vessel_manway", row, opts.get("length", 340.0))
        dn_s = to_unicode((row or {}).get(u"dn", u"")).strip()
        parts = [u"Люк_лаз", u"DN{0}_H{1}".format(dn_s, int(round(eff_l))), std_code]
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
def is_network_path(path):
    """Перевіряє, чи вказує шлях на мережевий ресурс (UNC або мережевий диск)."""
    p = to_unicode(path).strip()
    if not p:
        return False
    if p.startswith(u"\\\\") or p.startswith(u"//"):
        return True
    if HAS_CLR and IO is not None:
        try:
            drive_root = IO.Path.GetPathRoot(p)
            if drive_root:
                di = IO.DriveInfo(drive_root)
                return di.DriveType == IO.DriveType.Network
        except Exception:
            pass
    return False


def get_app_data_root():
    local_app = System.Environment.GetFolderPath(
        System.Environment.SpecialFolder.LocalApplicationData
    )
    return IO.Path.Combine(local_app, u"StandardParts_SC")


def get_cache_dir():
    return IO.Path.Combine(get_app_data_root(), u"Database")


def get_code_cache_dir():
    return IO.Path.Combine(get_app_data_root(), u"Code")


def _files_bytes_equal(path_a, path_b):
    """Порівнює два файли побайтно через .NET File.ReadAllBytes (працює в IronPython 2.7 і Python 3)."""
    if not (IO.File.Exists(path_a) and IO.File.Exists(path_b)):
        return False
    try:
        b1 = IO.File.ReadAllBytes(path_a)
        b2 = IO.File.ReadAllBytes(path_b)
        if len(b1) != len(b2):
            return False
        return bytearray(b1) == bytearray(b2)
    except Exception:
        return False


def sync_code_to_cache(source_base):
    """
    Оновлює локальну копію sp_lib/ із джерела лише для фактично змінених файлів
    та видаляє застарілі .py-файли, яких більше немає у джерелі.
    """
    global CODE_NEEDS_RELOAD
    if not HAS_CLR:
        return 0
    src_lib = IO.Path.Combine(to_unicode(source_base), u"sp_lib")
    if not IO.Directory.Exists(src_lib):
        return 0
    dst_lib = IO.Path.Combine(get_code_cache_dir(), u"sp_lib")
    try:
        src_norm = IO.Path.GetFullPath(src_lib).rstrip(u"\\/").lower()
        dst_norm = IO.Path.GetFullPath(dst_lib).rstrip(u"\\/").lower()
        if src_norm == dst_norm:
            return 0
    except Exception:
        pass
    if not IO.Directory.Exists(dst_lib):
        IO.Directory.CreateDirectory(dst_lib)
    files = IO.Directory.GetFiles(src_lib, u"*.py", SearchOption.AllDirectories)
    prefix_len = len(src_lib.rstrip(u"\\/")) + 1
    changed = 0
    valid_rel = set()
    root_init_pair = None
    for src in files:
        rel = src[prefix_len:]
        rel_low = rel.lower()
        valid_rel.add(rel_low)
        dst = IO.Path.Combine(dst_lib, rel)
        if rel_low == u"__init__.py":
            root_init_pair = (src, dst)
            continue
        if IO.File.Exists(dst) and _files_bytes_equal(src, dst):
            continue
        folder = IO.Path.GetDirectoryName(dst)
        if not IO.Directory.Exists(folder):
            IO.Directory.CreateDirectory(folder)
        IO.File.Copy(src, dst, True)
        changed += 1

    # Очищення застарілих .py-файлів у кеші коду
    dst_prefix_len = len(dst_lib.rstrip(u"\\/")) + 1
    for existing in IO.Directory.GetFiles(dst_lib, u"*.py", SearchOption.AllDirectories):
        rel_ex = existing[dst_prefix_len:].lower()
        if rel_ex not in valid_rel:
            try:
                IO.File.Delete(existing)
                changed += 1
            except Exception:
                pass

    # Кореневий __init__.py (маркер версії) копіюється строго останнім, щоб обрив мережі не зіпсував кеш
    if root_init_pair is not None:
        src_init, dst_init = root_init_pair
        if not (IO.File.Exists(dst_init) and _files_bytes_equal(src_init, dst_init)):
            IO.File.Copy(src_init, dst_init, True)
            changed += 1

    if changed > 0:
        CODE_NEEDS_RELOAD = True
    return changed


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

        # Заодно підтягуємо можливі оновлення sp_lib/*.py у локальний кеш (помилку не проковтуємо тихо)
        sync_code_to_cache(source_base)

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
            print(u"[WARN] Не вдалося прочитати last_state.json: " + exc_to_unicode(ex))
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
            print(u"[WARN] Не вдалося зберегти last_state.json: " + exc_to_unicode(ex))


def get_min_part_length(builder_key, row, variant=u""):
    """Повертає мінімально допустиму довжину L (мм) для деталей із конструктивними обмеженнями."""
    if row is None:
        return 0.0
    bkey = str(builder_key or "")
    if bkey == "anchor_bolt":
        d_nom = opt_float(row, u"d", 20.0, allow_zero=False)
        btype = to_unicode(row.get(u"bolt_type", u"straight")).strip().lower()
        l_thr = opt_float(row, u"l_thread", 150.0, allow_zero=False)
        if btype == u"hook":
            r_bend = max(0.5 * d_nom + 2.0, opt_float(row, u"hook_r", 2.0 * d_nom, allow_zero=False))
            l_emb_min = r_bend + 0.5 * d_nom + 2.0 * d_nom
        elif btype == u"plate":
            pt = opt_float(row, u"plate_t", 16.0, allow_zero=False)
            nut_m = opt_float(row, u"nut_m", 0.85 * d_nom, allow_zero=False)
            l_emb_min = nut_m + pt + 2.0 * d_nom
        else:
            l_emb_min = max(40.0, 2.0 * d_nom)
        return float(math.ceil(min(l_emb_min / 0.60, l_emb_min + l_thr)))
    if bkey == "countersunk_screw":
        k_head = opt_float(row, u"k", 4.0, allow_zero=False)
        return float(math.ceil(k_head + 1.0))
    if bkey == "parallel_key":
        b_w = opt_float(row, u"b", 10.0, allow_zero=False)
        return float(math.ceil(b_w + 1.0))
    if bkey == "instrument_boss":
        h_thr = opt_float(row, u"h_thread", 20.0, allow_zero=False)
        d_out = opt_float(row, u"D_out", 30.0, allow_zero=False)
        if to_unicode(variant).strip().lower() == u"angled45":
            return float(math.ceil(h_thr + d_out + 2.0))
        return float(math.ceil(h_thr + 5.0))
    if bkey == "power_stud":
        b_thr = opt_float(row, u"b_thr", 32.0, allow_zero=False)
        return float(math.ceil(2.0 * b_thr + 10.0))
    if bkey == "seismic_anchor":
        h_ef = opt_float(row, u"h_ef", 60.0, allow_zero=False)
        return float(math.ceil(h_ef + 10.0))
    if bkey == "branch_nozzle":
        h_col = opt_float(row, u"h_collar", 30.0, allow_zero=False)
        return float(math.ceil(h_col + 15.0))
    if bkey == "tubular_leg_support":
        s_base = opt_float(row, u"s_base", 16.0, allow_zero=False)
        s_pad = opt_float(row, u"s_pad", 10.0, allow_zero=False)
        return float(math.ceil(s_base + s_pad + 40.0))
    if bkey == "skirt_support":
        s_ring = opt_float(row, u"s_ring", 24.0, allow_zero=False)
        h_chair = opt_float(row, u"h_chair", 180.0, allow_zero=False)
        return float(math.ceil(s_ring + h_chair + 50.0))
    if bkey in ("vessel_nozzle_assembly", "vessel_manway"):
        b_fl = opt_float(row, u"b_fl", 24.0, allow_zero=False)
        s_pad = opt_float(row, u"s_pad", 12.0, allow_zero=False)
        return float(math.ceil(b_fl + s_pad + 30.0))
    return 0.0


def resolve_effective_length(builder_key, row, length_val, variant=u""):
    """Повертає фактичну довжину, узгоджену між 3D-білдером та назвою компонента."""
    length = float(length_val)
    if row is None:
        return length
    bkey = str(builder_key or "")
    if bkey == "countersunk_screw":
        k_head = opt_float(row, u"k", 4.0, allow_zero=False)
        return (k_head + 4.0) if (length <= k_head + 0.5) else length
    if bkey == "parallel_key":
        b_w = opt_float(row, u"b", 10.0, allow_zero=False)
        return (b_w + 4.0) if (length < b_w + 1.0) else length
    if bkey == "instrument_boss":
        h_thr = opt_float(row, u"h_thread", 20.0, allow_zero=False)
        d_out = opt_float(row, u"D_out", 30.0, allow_zero=False)
        var = to_unicode(variant).strip().lower()
        if var == u"angled45":
            return max(length, h_thr + d_out + 2.0)
        if length <= h_thr + 4.0:
            return h_thr + 10.0
        return length
    if bkey == "anchor_bolt":
        min_l = get_min_part_length("anchor_bolt", row, variant)
        return max(length, min_l)
    if bkey in (
        "power_stud", "seismic_anchor", "branch_nozzle",
        "tubular_leg_support", "skirt_support", "vessel_nozzle_assembly", "vessel_manway",
    ):
        min_l = get_min_part_length(bkey, row, variant)
        return max(length, min_l)
    return length


def validate_standard_part_params(builder_key, row, opts):
    """
    Чиста перед-валідація параметрів одиночного виробу для UI та тестів.
    Повертає (is_ok, err_msg_unicode).
    """
    if row is None:
        return (True, None)
    opts = opts or {}
    bkey = str(builder_key or "")

    if bkey in ("pipe_elbow", "round_pipe", "elliptical_cap"):
        d_out = opt_float(row, u"D", 0.0, allow_zero=True)
        t_val = float(opts.get("wall_t", 4.0))
        if d_out > 0.0 and (2.0 * t_val >= d_out - 0.5):
            tag = u"труби" if bkey == "round_pipe" else (u"заглушки" if bkey == "elliptical_cap" else u"відводу")
            return (
                False,
                u"Стінка {0} T={1} мм завелика для Ø{2} мм (має бути T < {3} мм).".format(
                    tag, fmt_num_ua(t_val), fmt_num_ua(d_out), fmt_num_ua(0.5 * d_out - 0.25)
                ),
            )
    elif bkey == "elliptical_head":
        d_in = opt_float(row, u"D_in", 0.0, allow_zero=True)
        t_val = float(opts.get("wall_t", 8.0))
        if t_val < 2.0:
            return (
                False,
                u"Стінка днища T={0} мм замала (має бути T ≥ 2 мм).".format(fmt_num_ua(t_val)),
            )
        if d_in > 0.0 and t_val >= 0.45 * d_in:
            return (
                False,
                u"Стінка днища T={0} мм завелика для Dв={1} мм.".format(fmt_num_ua(t_val), fmt_num_ua(d_in)),
            )
    elif bkey == "standalone_gasket":
        shape = to_unicode(row.get(u"shape", u"flat")).strip().lower()
        t_val = float(opts.get("wall_t", opt_float(row, u"t_default", 3.0, allow_zero=False)))
        if shape == u"spiral" and t_val < 2.0:
            return (
                False,
                u"Товщина прокладки СНП t={0} мм замала (має бути t ≥ 2 мм).".format(fmt_num_ua(t_val)),
            )
        if shape == u"flat" and t_val < 0.5:
            return (
                False,
                u"Товщина прокладки t={0} мм замала (має бути t ≥ 0,5 мм).".format(fmt_num_ua(t_val)),
            )
    elif bkey in ("concentric_reducer", "eccentric_reducer", "pipe_tee"):
        d_big = opt_float(row, u"D", 0.0, allow_zero=True)
        d_small = opt_float(row, u"D1", 0.0, allow_zero=True)
        t_big = float(opts.get("wall_t", 4.0))
        t_small = float(opts.get("wall_t1", 3.5))
        if d_big > 0.0 and (2.0 * t_big >= d_big - 0.5):
            return (
                False,
                u"Стінка T={0} мм завелика для Ø{1} мм (має бути T < {2} мм).".format(
                    fmt_num_ua(t_big), fmt_num_ua(d_big), fmt_num_ua(0.5 * d_big - 0.25)
                ),
            )
        if d_small > 0.0 and (2.0 * t_small >= d_small - 0.5):
            return (
                False,
                u"Стінка T₁={0} мм завелика для Ø{1} мм (має бути T₁ < {2} мм).".format(
                    fmt_num_ua(t_small), fmt_num_ua(d_small), fmt_num_ua(0.5 * d_small - 0.25)
                ),
            )
    elif bkey in (
        "anchor_bolt", "parallel_key", "countersunk_screw", "instrument_boss",
        "power_stud", "seismic_anchor", "branch_nozzle",
        "tubular_leg_support", "skirt_support", "vessel_nozzle_assembly", "vessel_manway",
    ):
        variant = to_unicode(opts.get("variant", u""))
        min_l = get_min_part_length(bkey, row, variant)
        cur_l = float(opts.get("length", 0.0))
        if min_l > 0.0 and cur_l < min_l - 1e-6:
            return (
                False,
                u"Довжина L={0} мм замала для цього типорозміру (має бути L ≥ {1} мм).".format(
                    fmt_num_ua(cur_l), fmt_num_ua(min_l)
                ),
            )
    if bkey == "anchor_plate":
        t_val = float(opts.get("wall_t", opt_float(row, u"t_default", 16.0, allow_zero=False)))
        if t_val < 2.0:
            return (False, u"Товщина плити t={0} мм замала (має бути t ≥ 2 мм).".format(fmt_num_ua(t_val)))
    elif bkey == "skirt_support":
        d_ves = opt_float(row, u"D_vessel", 0.0, allow_zero=True)
        t_val = float(opts.get("wall_t", opt_float(row, u"t_default", 12.0, allow_zero=False)))
        if d_ves > 0.0 and (t_val < 4.0 or 2.0 * t_val >= d_ves - 20.0):
            return (False, u"Товщина спідниці s={0} мм некоректна для D={1} мм.".format(fmt_num_ua(t_val), fmt_num_ua(d_ves)))

    return (True, None)