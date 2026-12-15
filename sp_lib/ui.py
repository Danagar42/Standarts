# -*- coding: utf-8 -*-
r"""
Головне вікно (StandardPartsForm) та точка входу сесії (run_app) для StandardParts_SC (v0.19.2).
Працює напряму з робочою папкою бази (включно з Y:\) без локального дискового кешу,
зберігаючи кешування DataManager у RAM сесії SpaceClaim та особистий стан користувача в %LOCALAPPDATA%.
"""

import json
import math
import os
import traceback
import clr

clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
import System
import System.IO as IO
import System.Windows.Forms as WinForms
import System.Drawing as Drawing

from sp_lib.core import (
    APP_TITLE,
    DEFAULT_BASE_DIR,
    to_unicode,
    exc_to_unicode,
    read_text_smart,
    fmt_num_ua,
    fmt_str_ua,
    fmt_decimal_text,
    opt_float,
    make_part_group_name,
    resolve_effective_length,
    validate_standard_part_params,
    startup_mark,
    make_stopwatch,
    StateManager,
)
from sp_lib.data import DataManager, get_flange_face_options
from sp_lib.builders import (
    LocalFrame,
    FASTENER_BUILDERS,
    BUILDER_REGISTRY,
    CAEHelper,
    build_standalone_pretension_spec,
    get_flange_default_pipe_wall,
    supports_lod,
)
from sp_lib.preview import UITheme, PartPreviewRenderer
from sp_lib.ui_widgets import (
    FontPool,
    create_card,
    update_card_theme,
    draw_group_icon,
    style_secondary_btn,
    style_header_btn,
    style_toggle_pair,
    add_combo_row_pair,
    apply_combo_theme,
    make_num_box,
    make_checkbox,
    set_num_safe,
    fill_combo,
    wrap_param_tokens,
)
from sp_lib.ui_table import StandardTableDialog
from sp_lib.ui_flange_joint import FlangeJointController
from sp_lib.ui_fastener_kit import FASTENER_KIT_CATEGORY, FastenerKitController
from sp_lib.ui_search import SearchBarController
from sp_lib.search import (
    MAX_RECENT_ITEMS,
    MAX_FAVORITE_ITEMS,
    make_quick_item_key,
    normalize_quick_items,
    push_recent_item,
    is_favorite_item,
    toggle_favorite_item,
    build_empty_search_suggestions,
)


# Кеш DataManager у пам'яті сесії SpaceClaim (миттєвий повторний запуск вікна)
_SESSION_DM = None
_SESSION_CACHE_DIR = None
_SESSION_DATA_SIG = None
_ACTIVE_MODELESS_FORM = None


def _resolve_write_block():
    """Знаходить SpaceClaim WriteBlock і делегат Task у доступних просторах імен (для побудови з немодального вікна)."""
    wb = globals().get("WriteBlock", None)
    if wb is not None:
        return (wb, globals().get("Task", None))
    try:
        from sp_lib import builders as _b_mod
        wb = getattr(_b_mod, "WriteBlock", None)
        if wb is not None:
            return (wb, getattr(_b_mod, "Task", None))
    except Exception:
        pass
    try:
        import __main__ as _main_mod
        wb = getattr(_main_mod, "WriteBlock", None)
        if wb is not None:
            return (wb, getattr(_main_mod, "Task", None))
    except Exception:
        pass
    try:
        import SpaceClaim.Api.V252 as _sc_api
        wb = getattr(_sc_api, "WriteBlock", None)
        if wb is not None:
            return (wb, getattr(_sc_api, "Task", None))
    except Exception:
        pass
    return (None, None)


def _run_sc_write(action_fn):
    """Виконує побудову в SpaceClaim WriteBlock через делегат SpaceClaim Task (для немодального режиму), або напряму."""
    wb, sc_task = _resolve_write_block()
    if wb is not None and hasattr(wb, "ExecuteTask"):
        if sc_task is None:
            try:
                import SpaceClaim.Api.V252 as _sc_api
                sc_task = getattr(_sc_api, "Task", None)
            except Exception:
                sc_task = None
        if sc_task is not None:
            wb.ExecuteTask(u"StandardParts_SC", sc_task(action_fn))
        else:
            wb.ExecuteTask(u"StandardParts_SC", action_fn)
        return
    action_fn()


def _get_host_ui_control():
    """Повертає живий WinForms-контрол головного UI-потоку SpaceClaim для безпечного BeginInvoke."""
    try:
        open_forms = WinForms.Application.OpenForms
        if open_forms is not None and open_forms.Count > 0:
            for i in range(open_forms.Count):
                frm = open_forms[i]
                if (
                    frm is not None
                    and (not getattr(frm, "IsDisposed", False))
                    and bool(getattr(frm, "IsHandleCreated", False))
                ):
                    return frm
    except Exception:
        pass
    return None


def _compute_data_signature(data_base_dir):
    """Обчислює підпис папки data/ (кількість файлів, макс. mtime, розмір catalog.json) для інвалідації RAM-кешу."""
    base_u = to_unicode(data_base_dir).strip()
    if not base_u:
        return None
    data_dir = IO.Path.Combine(base_u, u"data")
    cat_path = IO.Path.Combine(data_dir, u"catalog.json")
    if not IO.File.Exists(cat_path):
        return None
    try:
        search_opt = getattr(IO, "SearchOption", None)
        if hasattr(IO, "DirectoryInfo") and search_opt is not None:
            di = IO.DirectoryInfo(data_dir)
            files = di.GetFiles(u"*", search_opt.AllDirectories)
            max_ticks = 0
            cat_size = -1
            for fi in files:
                t = fi.LastWriteTimeUtc.Ticks
                if t > max_ticks:
                    max_ticks = t
                if fi.Name.lower() == u"catalog.json":
                    cat_size = int(fi.Length)
            if cat_size < 0:
                try:
                    cat_size = int(IO.FileInfo(cat_path).Length)
                except Exception:
                    cat_size = int(len(read_text_smart(cat_path)))
            return (data_dir.lower(), int(len(files)), int(max_ticks), cat_size)
    except Exception:
        pass
    try:
        file_count = 0
        max_mtime = 0
        for root_dir, _, filenames in os.walk(data_dir):
            for fn in filenames:
                file_count += 1
                fp = os.path.join(root_dir, fn)
                mt = int(round(os.path.getmtime(fp) * 10000000.0))
                if mt > max_mtime:
                    max_mtime = mt
        cat_size = int(os.path.getsize(cat_path))
        return (data_dir.lower(), file_count, max_mtime, cat_size)
    except Exception:
        return None


def _update_session_dm_cache(dm, data_base_dir, data_sig=None):
    global _SESSION_DM, _SESSION_CACHE_DIR, _SESSION_DATA_SIG
    if dm is None or not getattr(dm, "is_loaded", False):
        _SESSION_DM = None
        _SESSION_CACHE_DIR = None
        _SESSION_DATA_SIG = None
        return
    _SESSION_DM = dm
    _SESSION_CACHE_DIR = to_unicode(data_base_dir)
    _SESSION_DATA_SIG = data_sig if data_sig is not None else _compute_data_signature(data_base_dir)


ELBOW_ANGLE_ITEMS = [
    (90.0, u"90°"),
    (45.0, u"45°"),
    (60.0, u"60°"),
    (30.0, u"30°"),
    (180.0, u"180°"),
]

ROLLED_BUILDERS = ("steel_channel", "steel_bent_channel", "steel_ibeam", "steel_angle", "steel_rect_tube", "steel_bar")
SINGLE_WALL_BUILDERS = ("elliptical_cap", "elliptical_head", "standalone_gasket", "anchor_plate")

VARIANT_OPTIONS_BY_BUILDER = {
    "eccentric_reducer": (u"Вирівнювання:", [
        (u"bottom", u"По нижній твірній (-Y)"),
        (u"top", u"По верхній твірній (+Y)"),
        (u"right", u"По осі +X"),
        (u"left", u"По осі -X"),
    ]),
    "parallel_key": (u"Виконання:", [
        (u"A", u"Вик. А — Скруглені торці"),
        (u"B", u"Вик. Б — Плоскі торці"),
    ]),
    "rolling_bearing": (u"Модель МСЕ:", [
        (u"solid", u"Суцільний блок (МСЕ / Joint)"),
        (u"rings_block", u"Кільця + блок кочення (3 тіла)"),
        (u"detailed", u"Детальний (кільця + кульки)"),
    ]),
    "instrument_boss": (u"Основа:", [
        (u"straight", u"Пряма (90°)"),
        (u"angled45", u"Скошена (45°)"),
    ]),
    "power_stud": (u"Отвір:", [
        (u"default", u"За стандартом"),
        (u"hollow", u"З осьовим отвором"),
        (u"solid", u"Суцільна (без отвору)"),
    ]),
    "ribbed_flat_cap": (u"Ребра:", [
        (u"cross", u"Хрестоподібні (2 ребра)"),
        (u"radial4", u"Радіальні (4 ребра)"),
    ]),
    "anchor_plate": (u"Отвори:", [
        (u"4", u"4 отвори (по кутах)"),
        (u"6", u"6 отворів (3×2)"),
        (u"8", u"8 отворів (по периметру)"),
    ]),
    "vessel_manway": (u"Кришка:", [
        (u"elliptical", u"Еліптична опукла"),
        (u"flat", u"Плоска кришка"),
    ]),
}

AUX_CHECKBOX_BY_BUILDER = {
    "anchor_bolt": (u"Комплект гайок і шайби", None),
    "pipe_clamp": (u"Комплект гайок і шайб", None),
    "lifting_lug": (u"Підкладний лист", None),
    "vessel_lug": (u"Підкладний лист на корпус", None),
    "saddle_support": (u"Підкладний лист на обичайку", None),
    "seismic_anchor": (u"Шайба і гайка", None),
    "branch_nozzle": (u"Підрізка сідла під магістраль", None),
    "anchor_plate": (u"Косинки жорсткості", u"Закладні анкери (-Z)"),
    "tubular_leg_support": (u"Ребра жорсткості", u"Верхня підкладка"),
    "skirt_support": (u"Анкерні стільці з ребрами", u"Оглядовий лаз"),
    "vessel_nozzle_assembly": (u"Підсилювальна накладка", u"Фланцева заглушка"),
    "vessel_manway": (u"Підсилювальна накладка", u"Ущільнювальна прокладка"),
}


def _detect_dpi_scale(form):
    """Визначає коефіцієнт масштабування DPI (1.0 при 96 DPI, 1.25 при 120, 1.5 при 144)."""
    dx, dy = 1.0, 1.0
    try:
        cur = getattr(form, "CurrentAutoScaleDimensions", None)
        if cur is not None and float(cur.Width) > 10.0 and float(cur.Height) > 10.0:
            dx = float(cur.Width) / 96.0
            dy = float(cur.Height) / 96.0
        else:
            g = form.CreateGraphics()
            try:
                dx = float(g.DpiX) / 96.0
                dy = float(g.DpiY) / 96.0
            finally:
                g.Dispose()
    except Exception:
        dx, dy = 1.0, 1.0
    return (max(1.0, min(3.0, dx)), max(1.0, min(3.0, dy)))


def _fmt_opt(row, key):
    val = row.get(key, u"") if row else u""
    if to_unicode(val).strip() == u"":
        return u""
    return fmt_str_ua(val)


def format_standard_part_params(bkey, std_meta, row, opts, wrap_fn, headers=None):
    """
    Форматує локалізований блок розмірів для правої панелі «ЕСКІЗ ТА РОЗМІРИ»
    без сирих англійських назв колонок CSV та дублікатів.
    """
    if row is None:
        return u"Розміри: —"

    opts = opts or {}
    std_meta = std_meta or {}
    has_len = bool(std_meta.get("has_length", False))
    length_v = float(opts.get("length", 0.0))
    variant = to_unicode(opts.get("variant", u"")).strip()
    aux1 = bool(opts.get("aux_opt1", True))
    extra_lines = []

    if bkey == "standalone_gasket":
        shape = to_unicode(row.get(u"shape", u"flat")).strip().lower()
        t_val = (
            float(opts.get("wall_t", opt_float(row, u"t_default", 3.0, allow_zero=False)))
            if shape in (u"flat", u"spiral")
            else opt_float(row, u"t_default", 14.0, allow_zero=False)
        )
        tokens = [
            u"DN = {0}".format(_fmt_opt(row, u"dn")),
            u"PN = {0}\u00a0МПа".format(_fmt_opt(row, u"pressure")),
            u"Ø вн = {0}".format(_fmt_opt(row, u"d_in")),
            u"Ø зовн = {0}".format(_fmt_opt(row, u"d_out")),
            u"t = {0}".format(fmt_num_ua(t_val)),
        ]
        dm1 = _fmt_opt(row, u"d_mid1")
        dm2 = _fmt_opt(row, u"d_mid2")
        if shape == u"spiral" and dm1 and dm2:
            tokens.append(u"Ø спір. = {0}–{1}".format(dm1, dm2))
        elif shape in (u"oval", u"lens") and dm1:
            tokens.append(u"Ø сер. = {0}".format(dm1))
        shp_lbl = {
            u"flat": u"плоска",
            u"spiral": u"СНП (спірально-навита)",
            u"oval": u"овальна RTJ",
            u"lens": u"лінзова 20°",
        }.get(shape, shape)
        extra_lines.append(u"Тип: " + shp_lbl)

    elif bkey == "anchor_bolt":
        btype = to_unicode(row.get(u"bolt_type", u"straight")).strip().lower()
        tokens = [
            u"d = M{0}".format(_fmt_opt(row, u"d")),
            u"P = {0}".format(_fmt_opt(row, u"pitch")),
            u"L = {0}".format(fmt_num_ua(length_v)),
            u"l₀ = {0}".format(_fmt_opt(row, u"l_thread")),
        ]
        if btype == u"hook":
            tokens.append(u"R = {0}".format(_fmt_opt(row, u"hook_r")))
            tokens.append(u"l₁ = {0}".format(_fmt_opt(row, u"hook_tail")))
        elif btype == u"plate":
            tokens.append(u"плита = {0}×{0}×{1}".format(_fmt_opt(row, u"plate_b"), _fmt_opt(row, u"plate_t")))
        if aux1:
            tokens.append(u"S = {0}".format(_fmt_opt(row, u"nut_s")))
            tokens.append(u"шайба Ø{0}".format(_fmt_opt(row, u"wash_dout")))
        btype_lbl = {
            u"hook": u"Тип 1.1 (з гаком)",
            u"plate": u"Тип 2.1 (з плитою)",
            u"straight": u"Тип 5 (прямий)",
        }.get(btype, btype)
        extra_lines.append(u"Вик.: " + btype_lbl)

    elif bkey == "flange_bolt":
        tokens = [
            u"d = {0}".format(_fmt_opt(row, u"d")),
            u"S = {0}".format(_fmt_opt(row, u"s")),
            u"k = {0}".format(_fmt_opt(row, u"k")),
            u"Ø бурт. = {0}".format(_fmt_opt(row, u"dc")),
            u"c = {0}".format(_fmt_opt(row, u"c")),
            u"P = {0}".format(_fmt_opt(row, u"pitch")),
            u"L = {0}".format(fmt_num_ua(length_v)),
        ]

    elif bkey == "flange_nut":
        tokens = [
            u"d = {0}".format(_fmt_opt(row, u"d")),
            u"S = {0}".format(_fmt_opt(row, u"s")),
            u"m = {0}".format(_fmt_opt(row, u"m")),
            u"Ø бурт. = {0}".format(_fmt_opt(row, u"dc")),
            u"c = {0}".format(_fmt_opt(row, u"c")),
            u"P = {0}".format(_fmt_opt(row, u"pitch")),
        ]

    elif bkey == "cap_nut":
        tokens = [
            u"d = {0}".format(_fmt_opt(row, u"d")),
            u"S = {0}".format(_fmt_opt(row, u"s")),
            u"m = {0}".format(_fmt_opt(row, u"m")),
            u"H = {0}".format(_fmt_opt(row, u"h")),
            u"Ø купол. = {0}".format(_fmt_opt(row, u"dk")),
            u"t = {0}".format(_fmt_opt(row, u"t_bore")),
            u"P = {0}".format(_fmt_opt(row, u"pitch")),
        ]

    elif bkey == "lock_nut":
        tokens = [
            u"d = {0}".format(_fmt_opt(row, u"d")),
            u"S = {0}".format(_fmt_opt(row, u"s")),
            u"m = {0}".format(_fmt_opt(row, u"m")),
            u"H = {0}".format(_fmt_opt(row, u"h")),
            u"P = {0}".format(_fmt_opt(row, u"pitch")),
        ]

    elif bkey == "countersunk_screw":
        tokens = [
            u"d = {0}".format(_fmt_opt(row, u"d")),
            u"Ø гол. = {0}".format(_fmt_opt(row, u"dk")),
            u"k = {0}".format(_fmt_opt(row, u"k")),
        ]
        if opt_float(row, u"s", 0.0, allow_zero=True) > 0.0:
            tokens.append(u"S = {0}".format(_fmt_opt(row, u"s")))
        if opt_float(row, u"t", 0.0, allow_zero=True) > 0.0:
            tokens.append(u"t = {0}".format(_fmt_opt(row, u"t")))
        tokens.extend([
            u"P = {0}".format(_fmt_opt(row, u"pitch")),
            u"L = {0}".format(fmt_num_ua(length_v)),
        ])

    elif bkey == "set_screw":
        tip = to_unicode(row.get(u"tip", u"flat")).strip().lower()
        tokens = [
            u"d = {0}".format(_fmt_opt(row, u"d")),
            u"S = {0}".format(_fmt_opt(row, u"s")),
            u"t = {0}".format(_fmt_opt(row, u"t")),
            u"Ø кінц. = {0}".format(_fmt_opt(row, u"dp")),
            u"P = {0}".format(_fmt_opt(row, u"pitch")),
            u"L = {0}".format(fmt_num_ua(length_v)),
        ]
        tip_lbl = {u"flat": u"плоский", u"cone": u"конічний", u"cup": u"кратерний"}.get(tip, tip)
        extra_lines.append(u"Кінець: " + tip_lbl)

    elif bkey == "parallel_key":
        tokens = [
            u"b = {0}".format(_fmt_opt(row, u"b")),
            u"h = {0}".format(_fmt_opt(row, u"h")),
            u"t₁ = {0}".format(_fmt_opt(row, u"t1")),
            u"вал Ø{0}–{1}".format(_fmt_opt(row, u"d_min"), _fmt_opt(row, u"d_max")),
            u"L = {0}".format(fmt_num_ua(length_v)),
        ]
        var_lbl = u"Вик. А (скруглені торці)" if variant.upper() == u"A" else u"Вик. Б (плоскі торці)"
        extra_lines.append(u"Виконання: " + var_lbl)

    elif bkey == "dowel_pin":
        tokens = [
            u"Ød = {0}".format(_fmt_opt(row, u"d")),
            u"фаска c = {0}".format(_fmt_opt(row, u"c")),
            u"L = {0}".format(fmt_num_ua(length_v)),
        ]

    elif bkey == "circlip":
        rkind = to_unicode(row.get(u"ring_kind", u"external")).strip().lower()
        tokens = [
            u"d = {0}".format(_fmt_opt(row, u"d_nom")),
            u"Ø вн = {0}".format(_fmt_opt(row, u"d_in")),
            u"Ø зовн = {0}".format(_fmt_opt(row, u"d_out")),
            u"товщ. s = {0}".format(_fmt_opt(row, u"s")),
            u"вушко b = {0}".format(_fmt_opt(row, u"b_lug")),
            u"Ø отв. = {0}".format(_fmt_opt(row, u"d_hole")),
        ]
        extra_lines.append(u"Тип: " + (u"зовнішнє (вал)" if rkind == u"external" else u"внутрішнє (отвір)"))

    elif bkey == "rolling_bearing":
        tokens = [
            u"№ {0}".format(to_unicode(row.get(u"code", u"")).strip()),
            u"d = {0}".format(_fmt_opt(row, u"d")),
            u"D = {0}".format(_fmt_opt(row, u"D")),
            u"B = {0}".format(_fmt_opt(row, u"B")),
            u"r = {0}".format(_fmt_opt(row, u"r")),
        ]
        var_lbl = {
            u"solid": u"суцільний блок",
            u"rings_block": u"кільця + блок (3 тіла)",
            u"detailed": u"детальний (з кульками)",
        }.get(variant.lower(), variant)
        if var_lbl:
            extra_lines.append(u"Модель: " + var_lbl)

    elif bkey == "instrument_boss":
        tokens = [
            u"різьба {0}".format(to_unicode(row.get(u"thread_lbl", u"")).strip()),
            u"ØD = {0}".format(_fmt_opt(row, u"D_out")),
            u"Ø прох. = {0}".format(_fmt_opt(row, u"d_bore")),
            u"h різ. = {0}".format(_fmt_opt(row, u"h_thread")),
            u"H = {0}".format(fmt_num_ua(length_v)),
        ]
        extra_lines.append(u"Основа: " + (u"скошена (45°)" if variant.lower() == u"angled45" else u"пряма (90°)"))

    elif bkey == "pipe_clamp":
        tokens = [
            u"DN = {0}".format(_fmt_opt(row, u"dn")),
            u"Ø труби = {0}".format(_fmt_opt(row, u"D_pipe")),
            u"пруток M{0}".format(_fmt_opt(row, u"d_rod")),
            u"між осями C = {0}".format(_fmt_opt(row, u"C_span")),
            u"H = {0}".format(_fmt_opt(row, u"H_leg")),
            u"l різ. = {0}".format(_fmt_opt(row, u"l_thread")),
        ]
        if aux1:
            extra_lines.append(
                u"Комплект: 4 гайки S={0}, 2 шайби Ø{1}".format(_fmt_opt(row, u"nut_s"), _fmt_opt(row, u"wash_dout"))
            )

    elif bkey == "lifting_lug":
        tokens = [
            u"Q = {0}\u00a0т".format(_fmt_opt(row, u"q_ton")),
            u"B = {0}".format(_fmt_opt(row, u"B_base")),
            u"H = {0}".format(_fmt_opt(row, u"H_center")),
            u"R = {0}".format(_fmt_opt(row, u"R_top")),
            u"Ø отв. = {0}".format(_fmt_opt(row, u"d_eye")),
            u"S = {0}".format(_fmt_opt(row, u"S_thick")),
        ]
        if aux1:
            extra_lines.append(
                u"Підкладка: {0}×{1}×{2}\u00a0мм".format(
                    _fmt_opt(row, u"pad_L"), _fmt_opt(row, u"pad_B"), _fmt_opt(row, u"pad_s")
                )
            )

    elif bkey == "vessel_lug":
        tokens = [
            u"Q = {0}\u00a0кН".format(_fmt_opt(row, u"load_kn")),
            u"B = {0}".format(_fmt_opt(row, u"B")),
            u"L = {0}".format(_fmt_opt(row, u"L_out")),
            u"H = {0}".format(_fmt_opt(row, u"H")),
            u"плита s = {0}".format(_fmt_opt(row, u"s_base")),
            u"ребра s = {0}".format(_fmt_opt(row, u"s_rib")),
            u"Ø болт. = {0}".format(_fmt_opt(row, u"d_bolt")),
        ]
        if aux1:
            extra_lines.append(u"Підкладка: s = {0}\u00a0мм".format(_fmt_opt(row, u"s_pad")))

    elif bkey == "power_stud":
        tokens = [
            u"M{0}".format(_fmt_opt(row, u"d")),
            u"крок P = {0}".format(_fmt_opt(row, u"pitch")),
            u"d прот. = {0}".format(_fmt_opt(row, u"d_waist")),
            u"L = {0}".format(fmt_num_ua(length_v)),
        ]
        d_h = opt_float(row, u"d_hole", 0.0, allow_zero=True)
        if variant.lower() == u"hollow" or (variant.lower() != u"solid" and d_h > 0.0):
            tokens.append(u"Ø отв. = {0}".format(fmt_num_ua(d_h if d_h > 0.0 else max(4.0, 0.25 * opt_float(row, u"d", 24.0)))))

    elif bkey == "seismic_anchor":
        tokens = [
            u"M{0}".format(_fmt_opt(row, u"d")),
            u"Ø бура = {0}".format(_fmt_opt(row, u"d_drill")),
            u"глибина h_ef = {0}".format(_fmt_opt(row, u"h_ef")),
            u"t закр. ≤ {0}".format(_fmt_opt(row, u"t_fix")),
            u"L = {0}".format(fmt_num_ua(length_v)),
        ]
        if aux1:
            extra_lines.append(u"Комплект: гайка S={0}, шайба Ø{1}".format(_fmt_opt(row, u"nut_s"), _fmt_opt(row, u"wash_dout")))

    elif bkey == "branch_nozzle":
        tokens = [
            u"відгалуж. DN {0} (Ø{1}×{2})".format(_fmt_opt(row, u"dn_branch"), _fmt_opt(row, u"D_branch"), _fmt_opt(row, u"t_branch")),
            u"магістраль DN {0} (Ø{1})".format(_fmt_opt(row, u"dn_run"), _fmt_opt(row, u"D_run")),
            u"L = {0}".format(fmt_num_ua(length_v)),
        ]
        extra_lines.append(u"Торець: " + (u"підрізка сідла під магістраль" if aux1 else u"прямий"))

    elif bkey == "ribbed_flat_cap":
        tokens = [
            u"DN = {0}".format(_fmt_opt(row, u"dn")),
            u"ØD = {0}".format(_fmt_opt(row, u"D")),
            u"товщ. s = {0}".format(_fmt_opt(row, u"s")),
        ]
        n_r = int(opt_float(row, u"n_ribs", 0.0, allow_zero=True))
        if n_r > 0:
            tokens.append(u"ребра h = {0}×{1}".format(_fmt_opt(row, u"h_rib"), _fmt_opt(row, u"s_rib")))
            extra_lines.append(u"Ребра: " + (u"4 радіальні" if variant.lower() == u"radial4" else u"хрестоподібні (2)"))

    elif bkey == "anchor_plate":
        t_v = float(opts.get("wall_t", opt_float(row, u"t_default", 16.0, allow_zero=False)))
        tokens = [
            u"B = {0}".format(_fmt_opt(row, u"B")),
            u"L = {0}".format(_fmt_opt(row, u"L")),
            u"товщ. t = {0}".format(fmt_num_ua(t_v)),
            u"крок {0}×{1}".format(_fmt_opt(row, u"a_x"), _fmt_opt(row, u"a_y")),
            u"Ø отв. = {0}".format(_fmt_opt(row, u"d_hole")),
        ]
        extra_lines.append(u"Отвори: {0} шт.".format(variant or u"4") + (u"; з косинками" if aux1 else u"") + (u"; з анкерами" if bool(opts.get("aux_opt2", False)) else u""))

    elif bkey == "tubular_leg_support":
        tokens = [
            u"Q = {0}\u00a0кН".format(_fmt_opt(row, u"load_kn")),
            u"стійка Ø{0}×{1}".format(_fmt_opt(row, u"D_pipe"), _fmt_opt(row, u"s_pipe")),
            u"плита {0}×{0}×{1}".format(_fmt_opt(row, u"B_base"), _fmt_opt(row, u"s_base")),
            u"H = {0}".format(fmt_num_ua(length_v)),
        ]

    elif bkey == "skirt_support":
        t_v = float(opts.get("wall_t", opt_float(row, u"t_default", 12.0, allow_zero=False)))
        tokens = [
            u"D = {0}".format(_fmt_opt(row, u"D_vessel")),
            u"стінка s = {0}".format(fmt_num_ua(t_v)),
            u"кільце Ø{0}×{1}".format(_fmt_opt(row, u"D_ring_out"), _fmt_opt(row, u"s_ring")),
            u"болт. {0}×Ø{1}".format(_fmt_opt(row, u"n_bolts"), _fmt_opt(row, u"d_bolt")),
            u"H = {0}".format(fmt_num_ua(length_v)),
        ]

    elif bkey == "vessel_nozzle_assembly":
        tokens = [
            u"DN {0} (PN {1})".format(_fmt_opt(row, u"dn"), _fmt_opt(row, u"pn")),
            u"патрубок Ø{0}×{1}".format(_fmt_opt(row, u"D_pipe"), _fmt_opt(row, u"s_pipe")),
            u"фланець Ø{0}×{1}".format(_fmt_opt(row, u"D_fl"), _fmt_opt(row, u"b_fl")),
            u"L = {0}".format(fmt_num_ua(length_v)),
        ]

    elif bkey == "vessel_manway":
        tokens = [
            u"DN {0} (PN {1})".format(_fmt_opt(row, u"dn"), _fmt_opt(row, u"pn")),
            u"горловина Ø{0}×{1}".format(_fmt_opt(row, u"D_neck"), _fmt_opt(row, u"s_neck")),
            u"фланець Ø{0}".format(_fmt_opt(row, u"D_fl")),
            u"H = {0}".format(fmt_num_ua(length_v)),
        ]
        extra_lines.append(u"Кришка: " + (u"плоска" if variant.lower() == u"flat" else u"еліптична"))

    elif bkey == "saddle_support":
        tokens = [
            u"Ø апар. = {0}".format(_fmt_opt(row, u"D_vessel")),
            u"H = {0}".format(_fmt_opt(row, u"H_center")),
            u"B = {0}".format(_fmt_opt(row, u"B_width")),
            u"L = {0}".format(_fmt_opt(row, u"L_base")),
            u"s пл. = {0}".format(_fmt_opt(row, u"s_base")),
            u"s ст. = {0}".format(_fmt_opt(row, u"s_web")),
            u"{0}×Ø{1}".format(_fmt_opt(row, u"n_bolts"), _fmt_opt(row, u"d_bolt")),
        ]
        if aux1:
            extra_lines.append(
                u"Підкладка: b={0}, s={1}\u00a0мм".format(_fmt_opt(row, u"b_pad"), _fmt_opt(row, u"s_pad"))
            )

    else:
        label_map = {
            u"d_out": u"Ø зовн.",
            u"d_in": u"Ø отв.",
            u"t": u"t",
            u"chamfer": u"c",
            u"s": u"S",
            u"m": u"h",
            u"k": u"k",
            u"dk": u"Ø гол.",
            u"d1": u"Ø бурт.",
            u"d2": u"Ø вн.",
            u"d3": u"Ø кільц.",
            u"h": u"h",
            u"l": u"l",
            u"pitch": u"P",
            u"d_bore": u"Ø отв.",
            u"d_eff": u"d сер.",
            u"b1": u"b₁",
            u"b": u"b",
            u"gap": u"зазор",
            u"d": u"d",
        }
        hdrs = headers if headers else list(row.keys())
        tokens = []
        for k in hdrs:
            if k in (u"size", u"def_len") or k.startswith(u"_"):
                continue
            v = row.get(k, u"")
            if to_unicode(v).strip() == u"":
                continue
            if bkey in ("flat_washer", "spring_washer") and k == u"d":
                continue
            if k == u"chamfer":
                try:
                    if float(to_unicode(v).replace(u",", u".")) <= 1e-6:
                        continue
                except Exception:
                    pass
            disp_k = label_map.get(k, to_unicode(k))
            tokens.append(u"{0} = {1}".format(disp_k, fmt_str_ua(v)))
        if has_len:
            tokens.append(u"L = {0}".format(fmt_num_ua(length_v)))

    txt = u"Розміри (мм):\n" + wrap_fn(tokens)
    if extra_lines:
        txt += u"\n" + u"\n".join(extra_lines)
    return txt


class StandardPartsForm(object):
    def __init__(self, data_manager, source_base_dir, saved_state, init_warning=None, is_local_mode=True, need_write_block=False):
        self.dm = data_manager
        self.source_base_dir = to_unicode(source_base_dir)
        self.saved_state = saved_state or {}
        self._init_warning = init_warning
        self._is_local_mode = bool(is_local_mode)
        self._need_write_block = bool(need_write_block)
        self._is_syncing = False
        self._default_status_text = u"База активна: " + self.source_base_dir

        self.current_group = u""
        self._group_buttons = []
        self.current_standards = []
        self.current_std_meta = None
        self.current_rows = []
        self.current_flange_pipes = []
        self.current_flange_pn_options = []
        self.current_flange_face_options = []
        self.current_flange_row = None

        self.flange_joint_mode = bool(self.saved_state.get("flange_joint_mode", False))
        self.fastener_kit_mode = False
        self.lod = "FULL" if self.saved_state.get("lod") == "FULL" else "FEA"
        self._lod_supported = True
        self.ui_style = "classic" if self.saved_state.get("ui_style") == "classic" else "modern"
        self.theme_name = "dark" if (self.ui_style == "modern" and self.saved_state.get("theme") == "dark") else "light"
        self.modeless_mode = bool(self.saved_state.get("modeless_mode", False)) and (self.ui_style == "modern")
        self.topmost_pinned = bool(self.saved_state.get("topmost_pinned", True))
        self._saved_win_w = opt_float(self.saved_state, "win_width", 0.0, allow_zero=True)
        self._saved_win_h = opt_float(self.saved_state, "win_height", 0.0, allow_zero=True)
        self._reopen_requested = False
        self._highlight_dim = None
        self._fav_chip_buttons = []
        self._in_layout = False
        self._last_content_h = 390
        self._custom_client_w = int(round(self._saved_win_w)) if (self.ui_style == "modern" and self._saved_win_w >= 868.0) else 0
        self._custom_client_h = int(round(self._saved_win_h)) if (self.ui_style == "modern" and self._saved_win_h >= 546.0) else 0

        UITheme.apply(theme=self.theme_name, ui_style=self.ui_style)

        self._is_loading = True
        self._initial_populated = False
        self._has_validation_err = False
        self._dpi_x = 1.0
        self._dpi_y = 1.0
        self._fonts = FontPool()
        self._disposed = False
        self._base_dir_user_selected = bool(self.saved_state.get("base_dir_user_selected", False))
        self._builder_variants = dict(self.saved_state.get("builder_variants") or {})
        self._builder_aux = dict(self.saved_state.get("builder_aux") or {})
        self._recent_items = normalize_quick_items(self.saved_state.get("recent_items"), MAX_RECENT_ITEMS)
        self._favorite_items = normalize_quick_items(self.saved_state.get("favorite_items"), MAX_FAVORITE_ITEMS)

        self.form = WinForms.Form()
        startup_mark("WinForms.Form() instance")

        self._init_ui()
        startup_mark("UI controls build")
        self.form.Shown += self._on_form_shown

    def _sx(self, px):
        return int(round(float(px) * self._dpi_x))

    def _sy(self, px):
        return int(round(float(px) * self._dpi_y))

    def show_dialog(self):
        return self.form.ShowDialog()

    def dispose(self, dispose_form=True):
        if self._disposed:
            return
        self._disposed = True
        try:
            if getattr(self, "search_ctrl", None) is not None and getattr(self.search_ctrl, "_timer", None) is not None:
                self.search_ctrl._timer.Stop()
        except Exception:
            pass
        if dispose_form:
            try:
                if getattr(self, "form", None) is not None:
                    self.form.Dispose()
            except Exception:
                pass
            try:
                self._fonts.dispose()
            except Exception:
                pass
        else:
            # У FormClosed дочірні контролы ще знищуються WinForms — звільняємо FontPool у Disposed
            frm_obj = getattr(self, "form", None)
            if frm_obj is not None and hasattr(frm_obj, "Disposed"):
                def _on_form_disposed(sender, args):
                    try:
                        self._fonts.dispose()
                    except Exception:
                        pass
                try:
                    frm_obj.Disposed += _on_form_disposed
                except Exception:
                    pass
        try:
            if getattr(self, "tooltip", None) is not None:
                self.tooltip.Dispose()
        except Exception:
            pass
        for ctrl_attr in ("search_ctrl", "joint_ctrl", "fkit_ctrl",
                          "num_length", "num_wall_t", "num_wall_t1", "num_fl_pipe_s", "num_fl_pipe_l"):
            ctrl = getattr(self, ctrl_attr, None)
            if ctrl is not None and hasattr(ctrl, "dispose"):
                try:
                    ctrl.dispose()
                except Exception:
                    pass

    def _show_msg_box(self, text, title=APP_TITLE):
        try:
            return WinForms.MessageBox.Show(self.form, text, title)
        except TypeError:
            return WinForms.MessageBox.Show(text, title)

    def _set_status(self, text, color=None):
        self.lbl_status.ForeColor = color if color is not None else UITheme.TEXT_SECONDARY
        self.lbl_status.Text = to_unicode(text)

    def _set_build_enabled(self, enabled):
        self.btn_build.Enabled = bool(enabled)

    def _update_combo_tooltip(self, cb):
        """Призначає ToolTip із повним текстом вибраного пункту для вузького ComboBox."""
        try:
            txt = to_unicode(cb.SelectedItem) if cb.SelectedIndex >= 0 else u""
            self.tooltip.SetToolTip(cb, txt)
        except Exception:
            pass

    def _current_flange_face_id(self):
        idx = self.cb_flange_face.SelectedIndex
        if 0 <= idx < len(self.current_flange_face_options):
            return self.current_flange_face_options[idx][0]
        return u"0"

    def _selected_elbow_angle(self):
        idx = self.cb_elbow_angle.SelectedIndex
        if 0 <= idx < len(ELBOW_ANGLE_ITEMS):
            return float(ELBOW_ANGLE_ITEMS[idx][0])
        return 90.0

    def _get_flange_pipe_stub_opts(self):
        """Повертає словник параметрів короткого патрубка до фланця."""
        row = self.current_flange_row
        d_out = 0.0
        if row is not None:
            h4_val = opt_float(row, u"h4", 0.0, allow_zero=True)
            dn_val = opt_float(row, u"Dn", 0.0, allow_zero=True)
            bore = opt_float(row, u"bore", 0.0, allow_zero=True)
            pipe_od = opt_float(row, u"pipe_od", dn_val if dn_val > 0.0 else bore, allow_zero=True)
            d_out = (dn_val if dn_val > 0.0 else pipe_od) if h4_val > 0.0 else min(pipe_od, bore)
        return {
            "has_pipe_stub": bool(self.chk_fl_pipe.Checked),
            "pipe_wall_t": float(self.num_fl_pipe_s.Value),
            "pipe_length": float(self.num_fl_pipe_l.Value),
            "pipe_od": d_out,
        }

    # ==========================================================================
    # ІНІЦІАЛІЗАЦІЯ ІНТЕРФЕЙСУ (WINFORMS)
    # ==========================================================================
    def _init_ui(self):
        f = self.form
        f.SuspendLayout()
        f.Text = APP_TITLE
        f.AutoScaleDimensions = Drawing.SizeF(96.0, 96.0)
        f.AutoScaleMode = WinForms.AutoScaleMode.Dpi
        f.ClientSize = Drawing.Size(868, 546)
        f.BackColor = UITheme.BG_APP
        if self.ui_style == "modern":
            f.FormBorderStyle = getattr(WinForms.FormBorderStyle, "Sizable", WinForms.FormBorderStyle.FixedDialog)
            f.MaximizeBox = True
            f.MinimizeBox = True
            if hasattr(f, "Resize"):
                f.Resize += self._on_form_resize
        else:
            f.FormBorderStyle = WinForms.FormBorderStyle.FixedDialog
            f.MaximizeBox = False
            f.MinimizeBox = False
        f.StartPosition = WinForms.FormStartPosition.CenterScreen
        f.Font = self._fonts.get("Segoe UI", 9.0)
        f.KeyPreview = True
        f.KeyDown += self._on_form_keydown
        f.FormClosing += self._on_form_closing

        self.tooltip = WinForms.ToolTip()
        self._font_lod_normal = self._fonts.get("Segoe UI", 9.0)
        self._font_lod_bold = self._fonts.get("Segoe UI", 9.0, Drawing.FontStyle.Bold)
        self._font_mode_normal = self._fonts.get("Segoe UI", 8.2)
        self._font_mode_bold = self._fonts.get("Segoe UI", 8.2, Drawing.FontStyle.Bold)
        self._font_grp_normal = self._fonts.get("Segoe UI", 8.6)
        self._font_grp_bold = self._fonts.get("Segoe UI", 8.6, Drawing.FontStyle.Bold)

        # --- 1. Верхня шапка (Header) ---
        self.pnl_hdr = WinForms.Panel()
        self.pnl_hdr.SuspendLayout()
        self.pnl_hdr.BackColor = UITheme.BG_HEADER
        self.pnl_hdr.Location = Drawing.Point(0, 0)
        self.pnl_hdr.Size = Drawing.Size(868, 58)
        f.Controls.Add(self.pnl_hdr)

        self.lbl_brand = WinForms.Label()
        self.lbl_brand.Text = u"StandardParts SC"
        self.lbl_brand.Font = self._fonts.get("Segoe UI", 12.5, Drawing.FontStyle.Bold)
        self.lbl_brand.ForeColor = Drawing.Color.White
        self.lbl_brand.Location = Drawing.Point(16, 8)
        self.lbl_brand.AutoSize = True
        self.pnl_hdr.Controls.Add(self.lbl_brand)

        self.lbl_sub = WinForms.Label()
        self.lbl_sub.Text = u"Генератор стандартних виробів для Ansys SpaceClaim"
        self.lbl_sub.Font = self._fonts.get("Segoe UI", 8.2)
        self.lbl_sub.ForeColor = UITheme.TEXT_HEADER_SUB
        self.lbl_sub.Location = Drawing.Point(17, 34)
        self.lbl_sub.AutoSize = True
        self.pnl_hdr.Controls.Add(self.lbl_sub)

        is_modern = (self.ui_style == "modern")

        self.btn_ui_style = WinForms.Button()
        self.btn_ui_style.Text = u"Класичний UI" if is_modern else u"Новий UI"
        self.btn_ui_style.Location = Drawing.Point(442, 15)
        self.btn_ui_style.Size = Drawing.Size(102, 28)
        style_header_btn(self.btn_ui_style, font_pool=self._fonts)
        self.tooltip.SetToolTip(self.btn_ui_style, u"Перемкнутися між новим інтерфейсом і класичним v0.18.0")
        self.btn_ui_style.Click += self._on_ui_style_toggle
        self.pnl_hdr.Controls.Add(self.btn_ui_style)

        self.btn_theme = WinForms.Button()
        self.btn_theme.Text = u"☀" if self.theme_name == "dark" else u"🌙"
        self.btn_theme.Location = Drawing.Point(550, 15)
        self.btn_theme.Size = Drawing.Size(34, 28)
        style_header_btn(self.btn_theme, font_pool=self._fonts)
        self.btn_theme.Visible = is_modern
        self.tooltip.SetToolTip(self.btn_theme, u"Перемкнути Світлу / Темну CAD-тему")
        self.btn_theme.Click += self._on_theme_toggle
        self.pnl_hdr.Controls.Add(self.btn_theme)

        self.btn_pin = WinForms.Button()
        self.btn_pin.Text = u"📌"
        self.btn_pin.Location = Drawing.Point(590, 15)
        self.btn_pin.Size = Drawing.Size(34, 28)
        style_header_btn(self.btn_pin, font_pool=self._fonts)
        self.btn_pin.Visible = is_modern
        self.tooltip.SetToolTip(self.btn_pin, u"Немодальний режим (поверх вікон SpaceClaim, без блокування)")
        self.btn_pin.Click += self._on_pin_toggle
        self.pnl_hdr.Controls.Add(self.btn_pin)
        self._update_pin_button_style()

        self.btn_browse = WinForms.Button()
        self.btn_browse.Text = u"Папка бази..."
        self.btn_browse.Location = Drawing.Point(632, 15)
        self.btn_browse.Size = Drawing.Size(118, 28)
        style_header_btn(self.btn_browse, font_pool=self._fonts)
        self.btn_browse.Click += self._on_browse_click
        self.pnl_hdr.Controls.Add(self.btn_browse)

        self.btn_reload = WinForms.Button()
        self.btn_reload.Text = u"Оновити"
        self.btn_reload.Location = Drawing.Point(758, 15)
        self.btn_reload.Size = Drawing.Size(94, 28)
        style_header_btn(self.btn_reload, font_pool=self._fonts)
        self.tooltip.SetToolTip(self.btn_reload, u"Перечитати каталог і таблиці стандартів із папки бази")
        self.btn_reload.Click += self._on_reload_click
        self.pnl_hdr.Controls.Add(self.btn_reload)
        self.pnl_hdr.ResumeLayout(False)

        self.accent_bar = WinForms.Panel()
        self.accent_bar.BackColor = UITheme.ACCENT
        self.accent_bar.Location = Drawing.Point(0, 58)
        self.accent_bar.Size = Drawing.Size(868, 3)
        f.Controls.Add(self.accent_bar)

        # --- 1b. Панель розділів (Кріплення / Трубопроводи та фланці / Металопрокат / Обладнання) + Пошук ---
        self.pnl_groups = WinForms.Panel()
        self.pnl_groups.SuspendLayout()
        self.pnl_groups.BackColor = UITheme.CARD_BG
        self.pnl_groups.Location = Drawing.Point(0, 61)
        self.pnl_groups.Size = Drawing.Size(868, 42)
        f.Controls.Add(self.pnl_groups)

        self.grp_bot = WinForms.Panel()
        self.grp_bot.BackColor = UITheme.CARD_BORDER
        self.grp_bot.Location = Drawing.Point(0, 41)
        self.grp_bot.Size = Drawing.Size(868, 1)
        self.pnl_groups.Controls.Add(self.grp_bot)

        self.flp_groups = WinForms.FlowLayoutPanel()
        self.flp_groups.FlowDirection = WinForms.FlowDirection.LeftToRight
        self.flp_groups.WrapContents = False
        self.flp_groups.Location = Drawing.Point(12, 5)
        self.flp_groups.Size = Drawing.Size(560, 34)
        self.flp_groups.BackColor = UITheme.CARD_BG
        self.pnl_groups.Controls.Add(self.flp_groups)

        # Контролер глобального пошуку праворуч у панелі розділів (Ctrl+F)
        self.search_ctrl = SearchBarController(
            f, self.pnl_groups, self.dm,
            self._get_search_context, self._apply_search_result,
            None, None, font_pool=self._fonts,
            get_empty_suggestions_cb=self._get_empty_search_suggestions
        )
        self.pnl_groups.ResumeLayout(False)

        # --- 1c. Стрічка швидкого доступу «★ Обране» (лише Modern UI) ---
        self.pnl_favorites = WinForms.Panel()
        self.pnl_favorites.SuspendLayout()
        self.pnl_favorites.BackColor = UITheme.SURFACE_ALT
        self.pnl_favorites.Location = Drawing.Point(0, 103)
        self.pnl_favorites.Size = Drawing.Size(868, 32)
        self.pnl_favorites.Visible = False
        f.Controls.Add(self.pnl_favorites)

        self.fav_bot = WinForms.Panel()
        self.fav_bot.BackColor = UITheme.CARD_BORDER
        self.fav_bot.Location = Drawing.Point(0, 31)
        self.fav_bot.Size = Drawing.Size(868, 1)
        self.pnl_favorites.Controls.Add(self.fav_bot)

        self.lbl_fav_strip = WinForms.Label()
        self.lbl_fav_strip.Text = u"★ Обране:"
        self.lbl_fav_strip.Font = self._fonts.get("Segoe UI", 8.0, Drawing.FontStyle.Bold)
        self.lbl_fav_strip.ForeColor = UITheme.FAV_STAR
        self.lbl_fav_strip.Location = Drawing.Point(14, 8)
        self.lbl_fav_strip.AutoSize = True
        self.pnl_favorites.Controls.Add(self.lbl_fav_strip)

        self.flp_favorites = WinForms.FlowLayoutPanel()
        self.flp_favorites.FlowDirection = WinForms.FlowDirection.LeftToRight
        self.flp_favorites.WrapContents = False
        self.flp_favorites.Location = Drawing.Point(86, 4)
        self.flp_favorites.Size = Drawing.Size(768, 24)
        self.flp_favorites.BackColor = UITheme.SURFACE_ALT
        self.pnl_favorites.Controls.Add(self.flp_favorites)
        self.pnl_favorites.ResumeLayout(False)

        # --- 2. Прокручувана центральна область (під 125–150% DPI) ---
        self.pnl_scroll = WinForms.Panel()
        self.pnl_scroll.SuspendLayout()
        self.pnl_scroll.BackColor = UITheme.BG_APP
        self.pnl_scroll.Location = Drawing.Point(0, 103)
        self.pnl_scroll.Size = Drawing.Size(868, 385)
        self.pnl_scroll.AutoScroll = True
        f.Controls.Add(self.pnl_scroll)

        # --- 2a. Ліва колонка: Картка параметрів виробу ---
        self.card_part = create_card(self.pnl_scroll, 16, 12, 516, 268, u"ПАРАМЕТРИ ВИРОБУ", font_pool=self._fonts)

        # Перемикач режиму фланців (Одиночний / З'єднання) у шапці картки
        self.btn_flange_single = WinForms.Button()
        self.btn_flange_single.Text = u"Одиночний"
        self.btn_flange_single.Location = Drawing.Point(288, 5)
        self.btn_flange_single.Size = Drawing.Size(104, 28)
        self.btn_flange_single.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_flange_single.Cursor = WinForms.Cursors.Hand
        self.btn_flange_single.Visible = False
        self.btn_flange_single.Click += self._on_flange_single_click
        self.card_part.Controls.Add(self.btn_flange_single)

        self.btn_flange_joint = WinForms.Button()
        self.btn_flange_joint.Text = u"З'єднання"
        self.btn_flange_joint.Location = Drawing.Point(398, 5)
        self.btn_flange_joint.Size = Drawing.Size(104, 28)
        self.btn_flange_joint.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_flange_joint.Cursor = WinForms.Cursors.Hand
        self.btn_flange_joint.Visible = False
        self.btn_flange_joint.Click += self._on_flange_joint_click
        self.card_part.Controls.Add(self.btn_flange_joint)
        self._update_flange_mode_buttons()

        self.btn_fav = WinForms.Button()
        self.btn_fav.Text = u"☆"
        self.btn_fav.Font = self._fonts.get("Segoe UI", 10.5)
        self.btn_fav.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_fav.FlatAppearance.BorderSize = 1
        self.btn_fav.Padding = WinForms.Padding(0)
        self.btn_fav.TextAlign = Drawing.ContentAlignment.MiddleCenter
        self.btn_fav.Location = Drawing.Point(472, 5)
        self.btn_fav.Size = Drawing.Size(30, 28)
        self.btn_fav.Cursor = WinForms.Cursors.Hand
        self.btn_fav.Click += self._on_fav_click
        self.card_part.Controls.Add(self.btn_fav)
        self.btn_fav.BringToFront()

        self.lbl_category, self.cb_category = add_combo_row_pair(self.card_part, u"Категорія:", 46)
        self.lbl_standard, self.cb_standard = add_combo_row_pair(self.card_part, u"Стандарт:", 84)
        size_cb_w = 286 if is_modern else 374
        self.lbl_size, self.cb_size = add_combo_row_pair(self.card_part, u"Типорозмір:", 122, cb_w=size_cb_w)

        self.btn_table = WinForms.Button()
        self.btn_table.Text = u"⊞ Таблиця"
        self.btn_table.Font = self._fonts.get("Segoe UI", 8.2)
        self.btn_table.Location = Drawing.Point(420, 121)
        self.btn_table.Size = Drawing.Size(82, 25)
        style_secondary_btn(self.btn_table)
        self.btn_table.Visible = is_modern
        self.tooltip.SetToolTip(self.btn_table, u"Таблиця всіх розмірів стандарту (Ctrl+T)")
        self.btn_table.Click += self._on_open_table_click
        self.card_part.Controls.Add(self.btn_table)

        # Довжина (для болтів, гвинтів, шпильок, труб, металопрокату)
        self.lbl_len = WinForms.Label()
        self.lbl_len.Text = u"Довжина L (мм):"
        self.lbl_len.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_len.Location = Drawing.Point(14, 163)
        self.lbl_len.AutoSize = True
        self.card_part.Controls.Add(self.lbl_len)

        self.num_length = make_num_box(self.card_part, 154, 160, 124, 3, 20000, 1, 5, font_pool=self._fonts)
        set_num_safe(self.num_length, 80.0)
        self.num_length.ValueChanged += self._on_length_changed
        self._bind_dim_highlight(self.num_length, "length")

        # Параметри відводів / труб / переходів / трійників / заглушок / днищ
        self.lbl_elbow_ang = WinForms.Label()
        self.lbl_elbow_ang.Text = u"Кут згину θ:"
        self.lbl_elbow_ang.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_elbow_ang.Location = Drawing.Point(14, 163)
        self.lbl_elbow_ang.AutoSize = True
        self.card_part.Controls.Add(self.lbl_elbow_ang)

        self.cb_elbow_angle = WinForms.ComboBox()
        self.cb_elbow_angle.DropDownStyle = WinForms.ComboBoxStyle.DropDownList
        from sp_lib.ui_widgets import style_flat_combo
        style_flat_combo(self.cb_elbow_angle)
        self.cb_elbow_angle.Location = Drawing.Point(122, 160)
        self.cb_elbow_angle.Size = Drawing.Size(112, 24)
        fill_combo(self.cb_elbow_angle, [disp for _, disp in ELBOW_ANGLE_ITEMS])
        saved_ang = float(self.saved_state.get("elbow_angle", 90.0))
        ang_idx = 0
        for i, (val_a, _) in enumerate(ELBOW_ANGLE_ITEMS):
            if abs(val_a - saved_ang) < 0.1:
                ang_idx = i
                break
        self.cb_elbow_angle.SelectedIndex = ang_idx
        self.cb_elbow_angle.SelectedIndexChanged += self._on_fitting_param_changed
        self._bind_dim_highlight(self.cb_elbow_angle, "angle")
        self.card_part.Controls.Add(self.cb_elbow_angle)

        self.lbl_wall_t = WinForms.Label()
        self.lbl_wall_t.Text = u"Стінка T (мм):"
        self.lbl_wall_t.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_wall_t.Location = Drawing.Point(252, 163)
        self.lbl_wall_t.AutoSize = True
        self.card_part.Controls.Add(self.lbl_wall_t)

        self.num_wall_t = make_num_box(self.card_part, 366, 160, 96, 0.5, 100, 1, 0.5, font_pool=self._fonts)
        set_num_safe(self.num_wall_t, 4.0)
        self.num_wall_t.ValueChanged += self._on_fitting_param_changed
        self._bind_dim_highlight(self.num_wall_t, "wall_t")

        self.lbl_wall_t1 = WinForms.Label()
        self.lbl_wall_t1.Text = u"Стінка T₁ (мм):"
        self.lbl_wall_t1.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_wall_t1.Location = Drawing.Point(252, 163)
        self.lbl_wall_t1.AutoSize = True
        self.card_part.Controls.Add(self.lbl_wall_t1)

        self.num_wall_t1 = make_num_box(self.card_part, 374, 160, 96, 0.5, 100, 1, 0.5, font_pool=self._fonts)
        set_num_safe(self.num_wall_t1, 3.5)
        self.num_wall_t1.ValueChanged += self._on_fitting_param_changed
        self._bind_dim_highlight(self.num_wall_t1, "wall_t1")

        self.lbl_wall_hint = WinForms.Label()
        self.lbl_wall_hint.Font = self._fonts.get("Segoe UI", 8.0)
        self.lbl_wall_hint.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_wall_hint.Location = Drawing.Point(14, 196)
        self.lbl_wall_hint.Size = Drawing.Size(488, 22)
        self.lbl_wall_hint.AutoEllipsis = True
        self.card_part.Controls.Add(self.lbl_wall_hint)

        # Універсальний вибір варіанту виконання (ексцентричний перехід, шпонка, підшипник, бобишка)
        self.lbl_variant, self.cb_variant = add_combo_row_pair(self.card_part, u"Виконання:", 196)
        self.cb_variant.SelectedIndexChanged += self._on_fitting_param_changed
        self._current_variant_items = []

        # Універсальні прапорці / тумблери
        self.chk_aux1 = make_checkbox(self.card_part, u"", 14, 198, checked=True, font_pool=self._fonts)
        self.chk_aux1.CheckedChanged += self._on_fitting_param_changed

        self.chk_aux2 = make_checkbox(self.card_part, u"", 242, 198, checked=True, font_pool=self._fonts)
        self.chk_aux2.CheckedChanged += self._on_fitting_param_changed

        # Контроли фланців (Труба/DN, Тиск/болти, Виконання, Патрубок)
        self.lbl_flange_pipe, self.cb_flange_pipe = add_combo_row_pair(self.card_part, u"Труба / DN:", 122, cb_w=size_cb_w)
        self.lbl_flange_pn, self.cb_flange_pn = add_combo_row_pair(self.card_part, u"Тиск / болти:", 160)
        self.lbl_flange_face, self.cb_flange_face = add_combo_row_pair(self.card_part, u"Виконання:", 198)

        self.chk_fl_pipe = make_checkbox(
            self.card_part, u"Патрубок", 14, 236,
            checked=bool(self.saved_state.get("flange_has_pipe_stub", False)), font_pool=self._fonts
        )
        self.chk_fl_pipe.CheckedChanged += self._on_flange_pipe_stub_changed

        self.lbl_fl_pipe_s = WinForms.Label()
        self.lbl_fl_pipe_s.Text = u"s (мм):"
        self.lbl_fl_pipe_s.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_fl_pipe_s.Location = Drawing.Point(136, 237)
        self.lbl_fl_pipe_s.AutoSize = True
        self.card_part.Controls.Add(self.lbl_fl_pipe_s)

        self.num_fl_pipe_s = make_num_box(self.card_part, 188, 234, 88, 0.5, 100, 1, 0.5, font_pool=self._fonts)
        set_num_safe(self.num_fl_pipe_s, float(self.saved_state.get("flange_pipe_wall", 4.0)))
        self.num_fl_pipe_s.ValueChanged += self._on_flange_pipe_stub_changed
        self._bind_dim_highlight(self.num_fl_pipe_s, "wall_t")

        self.lbl_fl_pipe_l = WinForms.Label()
        self.lbl_fl_pipe_l.Text = u"L (мм):"
        self.lbl_fl_pipe_l.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_fl_pipe_l.Location = Drawing.Point(290, 237)
        self.lbl_fl_pipe_l.AutoSize = True
        self.card_part.Controls.Add(self.lbl_fl_pipe_l)

        self.num_fl_pipe_l = make_num_box(self.card_part, 348, 234, 96, 5, 5000, 0, 10, font_pool=self._fonts)
        set_num_safe(self.num_fl_pipe_l, float(self.saved_state.get("flange_pipe_len", 100.0)))
        self.num_fl_pipe_l.ValueChanged += self._on_flange_pipe_stub_changed
        self._bind_dim_highlight(self.num_fl_pipe_l, "length")

        self.num_fl_pipe_s.Enabled = bool(self.chk_fl_pipe.Checked)
        self.num_fl_pipe_l.Enabled = bool(self.chk_fl_pipe.Checked)

        self._bind_dim_highlight(self.cb_size, "size")
        self._bind_dim_highlight(self.cb_flange_pipe, "size")

        # Підмодуль кругового кріплення (додає верхні контроли в card_part і нижню картку)
        self.fkit_ctrl = FastenerKitController(
            self.pnl_scroll, self.card_part, 16, 292, self.saved_state, self.tooltip,
            self._on_fkit_changed, self._set_build_enabled, font_pool=self._fonts
        )

        self.lbl_base_path = WinForms.Label()
        self.lbl_base_path.Font = self._fonts.get("Segoe UI", 7.8)
        self.lbl_base_path.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_base_path.Location = Drawing.Point(14, 238)
        self.lbl_base_path.Size = Drawing.Size(488, 20)
        self.lbl_base_path.AutoEllipsis = True
        self.card_part.Controls.Add(self.lbl_base_path)
        self.card_part.ResumeLayout(False)

        self.cb_category.SelectedIndexChanged += self._on_category_changed
        self.cb_standard.SelectedIndexChanged += self._on_standard_changed
        self.cb_size.SelectedIndexChanged += self._on_size_changed
        self.cb_flange_pipe.SelectedIndexChanged += self._on_flange_pipe_changed
        self.cb_flange_pn.SelectedIndexChanged += self._on_flange_pn_changed
        self.cb_flange_face.SelectedIndexChanged += self._on_flange_face_changed

        # Підмодуль фланцевого з'єднання (картка «ПРОКЛАДКА ТА КРІПЛЕННЯ»)
        self.joint_ctrl = FlangeJointController(
            self.pnl_scroll, 16, 316, self.saved_state, self.tooltip,
            self._on_joint_changed, self._set_build_enabled, font_pool=self._fonts
        )

        # --- 3. Картка вибору вигляду моделі ---
        self.card_view = create_card(self.pnl_scroll, 16, 292, 516, 86, u"ВИГЛЯД МОДЕЛІ", font_pool=self._fonts)

        self.btn_lod_fea = WinForms.Button()
        self.btn_lod_fea.Text = u"Спрощений"
        self.btn_lod_fea.Location = Drawing.Point(14, 44)
        self.btn_lod_fea.Size = Drawing.Size(240, 30)
        self.btn_lod_fea.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_lod_fea.Cursor = WinForms.Cursors.Hand
        self.btn_lod_fea.Click += self._on_lod_fea_click
        self.tooltip.SetToolTip(
            self.btn_lod_fea,
            u"Для розрахунків МСЕ (FEA): без дрібних фасок і радіусів, чиста геометрія під сітку"
        )
        self.card_view.Controls.Add(self.btn_lod_fea)

        self.btn_lod_full = WinForms.Button()
        self.btn_lod_full.Text = u"Детальний"
        self.btn_lod_full.Location = Drawing.Point(262, 44)
        self.btn_lod_full.Size = Drawing.Size(240, 30)
        self.btn_lod_full.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_lod_full.Cursor = WinForms.Cursors.Hand
        self.btn_lod_full.Click += self._on_lod_full_click
        self.tooltip.SetToolTip(
            self.btn_lod_full,
            u"Для візуалізації та перевірки збиральності: із фасками, скругленнями та лунками"
        )
        self.card_view.Controls.Add(self.btn_lod_full)

        self.lbl_lod_na = WinForms.Label()
        self.lbl_lod_na.Text = u"Для цієї деталі передбачено єдиний вигляд моделі"
        self.lbl_lod_na.Location = Drawing.Point(14, 44)
        self.lbl_lod_na.Size = Drawing.Size(488, 30)
        self.lbl_lod_na.Font = self._fonts.get("Segoe UI", 8.8)
        self.lbl_lod_na.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_lod_na.BackColor = UITheme.BTN_SEC_BG
        self.lbl_lod_na.TextAlign = Drawing.ContentAlignment.MiddleCenter
        self.lbl_lod_na.BorderStyle = WinForms.BorderStyle.FixedSingle
        self.lbl_lod_na.Visible = False
        self.tooltip.SetToolTip(
            self.lbl_lod_na,
            u"Спрощена (FEA) та детальна (FULL) геометрії для цієї деталі збігаються"
        )
        self.card_view.Controls.Add(self.lbl_lod_na)

        self.card_view.ResumeLayout(False)
        self._update_lod_buttons()

        # --- 4. Права колонка: Картка ескізу та розмірів ---
        self.card_prev = create_card(self.pnl_scroll, 544, 12, 308, 366, u"ЕСКІЗ ТА РОЗМІРИ", font_pool=self._fonts)

        self.pb_preview = WinForms.PictureBox()
        self.pb_preview.Location = Drawing.Point(12, 42)
        self.pb_preview.Size = Drawing.Size(284, 192)
        self.pb_preview.BackColor = UITheme.PREVIEW_BG
        self.pb_preview.BorderStyle = WinForms.BorderStyle.FixedSingle
        self.pb_preview.Paint += self._on_preview_paint
        self.card_prev.Controls.Add(self.pb_preview)

        self.lbl_params_info = WinForms.Label()
        self.lbl_params_info.Location = Drawing.Point(12, 242)
        self.lbl_params_info.Size = Drawing.Size(284, 114)
        self.lbl_params_info.Font = self._fonts.get("Segoe UI", 8.3)
        self.lbl_params_info.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_params_info.AutoEllipsis = True
        self.lbl_params_info.Text = u"Розміри: —"
        self.card_prev.Controls.Add(self.lbl_params_info)
        self.card_prev.ResumeLayout(False)
        self.pnl_scroll.ResumeLayout(False)

        # --- 5. Нижня панель дій (Footer — завжди закріплена внизу вікна) ---
        self.pnl_foot = WinForms.Panel()
        self.pnl_foot.SuspendLayout()
        self.pnl_foot.BackColor = UITheme.CARD_BG
        self.pnl_foot.Location = Drawing.Point(0, 488)
        self.pnl_foot.Size = Drawing.Size(868, 58)
        f.Controls.Add(self.pnl_foot)

        self.foot_top = WinForms.Panel()
        self.foot_top.BackColor = UITheme.CARD_BORDER
        self.foot_top.Location = Drawing.Point(0, 0)
        self.foot_top.Size = Drawing.Size(868, 1)
        self.pnl_foot.Controls.Add(self.foot_top)

        self.lbl_status = WinForms.Label()
        self.lbl_status.Location = Drawing.Point(16, 19)
        self.lbl_status.Size = Drawing.Size(564, 22)
        self.lbl_status.Font = self._fonts.get("Segoe UI", 8.6)
        self.lbl_status.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_status.AutoEllipsis = True
        self.lbl_status.Text = u"Завантаження каталогу..."
        self.pnl_foot.Controls.Add(self.lbl_status)

        self.btn_close = WinForms.Button()
        self.btn_close.Text = u"Закрити"
        self.btn_close.Location = Drawing.Point(594, 13)
        self.btn_close.Size = Drawing.Size(104, 33)
        style_secondary_btn(self.btn_close)
        self.btn_close.Click += self._on_close_click
        self.pnl_foot.Controls.Add(self.btn_close)

        self.btn_build = WinForms.Button()
        self.btn_build.Text = u"Побудувати"
        self.btn_build.Location = Drawing.Point(708, 13)
        self.btn_build.Size = Drawing.Size(144, 33)
        self.btn_build.Font = self._fonts.get("Segoe UI", 9.5, Drawing.FontStyle.Bold)
        self.btn_build.BackColor = UITheme.ACCENT
        self.btn_build.ForeColor = Drawing.Color.White
        self.btn_build.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_build.FlatAppearance.BorderSize = 0
        self.btn_build.FlatAppearance.MouseOverBackColor = UITheme.ACCENT_HOVER
        self.btn_build.Padding = WinForms.Padding(0)
        self.btn_build.TextAlign = Drawing.ContentAlignment.MiddleCenter
        self.btn_build.Cursor = WinForms.Cursors.Hand
        self.btn_build.Enabled = False
        self.btn_build.Click += self._on_build_click
        self.pnl_foot.Controls.Add(self.btn_build)
        self.pnl_foot.ResumeLayout(False)

        self.search_ctrl.set_form_buttons(self.btn_build, self.btn_close)
        self.search_ctrl.bring_popup_to_front()
        f.AcceptButton = self.btn_build
        f.CancelButton = self.btn_close
        f.ResumeLayout(False)
        f.PerformLayout()
        self._dpi_x, self._dpi_y = _detect_dpi_scale(f)
        self._relayout_all_steppers()
        if self.ui_style == "modern":
            try:
                wa = WinForms.Screen.FromControl(f).WorkingArea
                min_w = min(self._sx(800), max(self._sx(700), int(wa.Width) - self._sx(16)))
                min_h = min(self._sy(546), max(self._sy(380), int(wa.Height) - self._sy(16)))
                f.MinimumSize = Drawing.Size(min_w, min_h)
            except Exception:
                pass
        self._apply_mode_visibility(is_flange=False, is_fkit=False, has_len=False)

    # ==========================================================================
    # КЕРУВАННЯ ВІДОБРАЖЕННЯМ РЕЖИМІВ ТА РОЗДІЛІВ
    # ==========================================================================
    def _update_lod_buttons(self):
        style_toggle_pair(
            self.btn_lod_fea, self.btn_lod_full, self.lod == "FULL",
            self._font_lod_normal, self._font_lod_bold
        )

    def _current_lod_supported(self):
        if self.fastener_kit_mode:
            return True
        std_meta = getattr(self, "current_std_meta", None)
        if std_meta is None:
            std_idx = self.cb_standard.SelectedIndex
            if 0 <= std_idx < len(self.current_standards):
                std_meta = self.current_standards[std_idx]
        if std_meta is None:
            return False
        bkey = str(std_meta.get("builder", ""))
        if bkey == "flange":
            return True
        row = None
        if self.current_rows:
            sz_idx = self.cb_size.SelectedIndex
            if 0 <= sz_idx < len(self.current_rows):
                row = self.current_rows[sz_idx]
            else:
                row = self.current_rows[0]
        opts = {
            "aux_opt1": bool(self.chk_aux1.Checked),
            "aux_opt2": bool(self.chk_aux2.Checked),
        }
        return supports_lod(bkey, std_meta=std_meta, row=row, options=opts)

    def _update_lod_availability(self):
        supported = bool(self._current_lod_supported())
        self._lod_supported = supported
        self.btn_lod_fea.Visible = supported
        self.btn_lod_fea.Enabled = supported
        self.btn_lod_full.Visible = supported
        self.btn_lod_full.Enabled = supported
        self.lbl_lod_na.Visible = not supported
        if supported:
            self._update_lod_buttons()

    def _update_flange_mode_buttons(self):
        style_toggle_pair(
            self.btn_flange_single, self.btn_flange_joint, self.flange_joint_mode,
            self._font_mode_normal, self._font_mode_bold
        )

    def _rebuild_group_tabs(self, groups, active_group):
        self.flp_groups.SuspendLayout()
        is_modern = (self.ui_style == "modern")
        try:
            old_btns = list(self._group_buttons)
            self.flp_groups.Controls.Clear()
            self._group_buttons = []
            for ob in old_btns:
                try:
                    ob.Dispose()
                except Exception:
                    pass
            for grp in groups:
                btn = WinForms.Button()
                btn.Text = grp
                btn.Tag = grp
                btn.FlatStyle = WinForms.FlatStyle.Flat
                btn.FlatAppearance.BorderSize = 1
                btn.Padding = WinForms.Padding(self._sx(23), 0, self._sx(5), 0) if is_modern else WinForms.Padding(0)
                btn.TextAlign = Drawing.ContentAlignment.MiddleRight if (is_modern and hasattr(Drawing.ContentAlignment, "MiddleRight")) else Drawing.ContentAlignment.MiddleCenter
                btn.Cursor = WinForms.Cursors.Hand
                btn.Margin = WinForms.Padding(0, 0, 5, 0)
                tw = WinForms.TextRenderer.MeasureText(grp, self._font_grp_bold).Width
                extra_w = self._sx(38) if is_modern else self._sx(18)
                btn.Size = Drawing.Size(max(self._sx(88), tw + extra_w), self._sy(31))
                if is_modern:
                    btn.Paint += self._on_group_btn_paint
                btn.Click += self._on_group_btn_click
                self.flp_groups.Controls.Add(btn)
                self._group_buttons.append(btn)
            self._style_group_buttons(active_group)
        finally:
            self.flp_groups.ResumeLayout(True)

    def _on_group_btn_paint(self, sender, args):
        grp = to_unicode(sender.Tag)
        active = (grp == to_unicode(self.current_group))
        col = Drawing.Color.White if active else UITheme.ACCENT
        icon_sz = self._sx(17)
        sz_obj = getattr(sender, "Size", None)
        btn_h = int(sz_obj.Height) if (sz_obj is not None and hasattr(sz_obj, "Height")) else (int(sz_obj[1]) if isinstance(sz_obj, tuple) else self._sy(31))
        iy = max(2, (btn_h - icon_sz) // 2)
        draw_group_icon(args.Graphics, grp, self._sx(7), iy, icon_sz, col)

    def _style_group_buttons(self, active_group):
        for btn in self._group_buttons:
            active = (to_unicode(btn.Tag) == to_unicode(active_group))
            if active:
                btn.BackColor = UITheme.ACCENT
                btn.ForeColor = Drawing.Color.White
                btn.Font = self._font_grp_bold
                btn.FlatAppearance.BorderColor = UITheme.ACCENT
                btn.FlatAppearance.MouseOverBackColor = UITheme.ACCENT_HOVER
            else:
                btn.BackColor = UITheme.BTN_SEC_BG
                btn.ForeColor = UITheme.TEXT_PRIMARY
                btn.Font = self._font_grp_normal
                btn.FlatAppearance.BorderColor = UITheme.BTN_SEC_BORDER
                btn.FlatAppearance.MouseOverBackColor = UITheme.BTN_SEC_HOVER
            btn.Invalidate()

    def _bind_dim_highlight(self, ctrl, dim_key):
        if ctrl is None:
            return
        if hasattr(ctrl, "bind_highlight"):
            ctrl.bind_highlight(lambda active: self._set_highlight_dim(dim_key if active else None))
            return
        if hasattr(ctrl, "MouseEnter"):
            ctrl.MouseEnter += lambda s, a: self._set_highlight_dim(dim_key)
        if hasattr(ctrl, "MouseLeave"):
            ctrl.MouseLeave += lambda s, a: self._set_highlight_dim(None)
        if hasattr(ctrl, "Enter"):
            ctrl.Enter += lambda s, a: self._set_highlight_dim(dim_key)
        if hasattr(ctrl, "Leave"):
            ctrl.Leave += lambda s, a: self._set_highlight_dim(None)

    def _set_highlight_dim(self, dim_key):
        if self.ui_style != "modern":
            dim_key = None
        if self._highlight_dim != dim_key:
            self._highlight_dim = dim_key
            self.pb_preview.Invalidate()

    def _update_pin_button_style(self):
        if not hasattr(self, "btn_pin"):
            return
        style_header_btn(self.btn_pin, font_pool=self._fonts)
        if self.modeless_mode:
            self.btn_pin.BackColor = UITheme.ACCENT
            self.btn_pin.FlatAppearance.BorderColor = UITheme.ACCENT
            self.btn_pin.FlatAppearance.MouseOverBackColor = UITheme.ACCENT_HOVER

    def _rebuild_favorites_strip(self):
        if not hasattr(self, "pnl_favorites"):
            return
        show_strip = (self.ui_style == "modern") and (len(self._favorite_items) > 0)
        self.pnl_favorites.Visible = show_strip
        if not show_strip:
            return
        self.flp_favorites.SuspendLayout()
        try:
            old_chips = list(self._fav_chip_buttons)
            self.flp_favorites.Controls.Clear()
            self._fav_chip_buttons = []
            for oc in old_chips:
                try:
                    oc.Dispose()
                except Exception:
                    pass
            for entry in self._favorite_items[:10]:
                btn = WinForms.Button()
                short_title = to_unicode(entry.get("title", u""))
                if len(short_title) > 26:
                    short_title = short_title[:24] + u"…"
                btn.Text = u"★ " + short_title
                btn.Tag = entry
                btn.Font = self._fonts.get("Segoe UI", 7.8)
                btn.FlatStyle = WinForms.FlatStyle.Flat
                btn.FlatAppearance.BorderSize = 1
                btn.BackColor = UITheme.CARD_BG
                btn.ForeColor = UITheme.TEXT_PRIMARY
                btn.FlatAppearance.BorderColor = UITheme.BTN_SEC_BORDER
                btn.FlatAppearance.MouseOverBackColor = UITheme.ACCENT_SOFT
                btn.Padding = WinForms.Padding(self._sx(4), 0, self._sx(4), 0)
                btn.Margin = WinForms.Padding(0, 0, 5, 0)
                btn.Cursor = WinForms.Cursors.Hand
                tw = WinForms.TextRenderer.MeasureText(btn.Text, btn.Font).Width
                btn.Size = Drawing.Size(max(self._sx(68), tw + self._sx(14)), self._sy(22))
                btn.Click += self._on_fav_chip_click
                self.tooltip.SetToolTip(btn, to_unicode(entry.get("title", u"")) + u"\n" + to_unicode(entry.get("subtitle", u"")))
                self.flp_favorites.Controls.Add(btn)
                self._fav_chip_buttons.append(btn)
        finally:
            self.flp_favorites.ResumeLayout(True)

    def _on_fav_chip_click(self, sender, args):
        entry = getattr(sender, "Tag", None)
        if isinstance(entry, dict):
            self._apply_search_result(entry)

    def _on_theme_toggle(self, sender, args):
        if self.ui_style != "modern":
            return
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        UITheme.apply(theme=self.theme_name, ui_style=self.ui_style)
        self.btn_theme.Text = u"☀" if self.theme_name == "dark" else u"🌙"
        self._apply_theme_colors()
        self._save_current_state()

    def _on_ui_style_toggle(self, sender, args):
        self.ui_style = "classic" if self.ui_style == "modern" else "modern"
        self._reopen_requested = True
        self._save_current_state()
        self.form.Close()

    def _on_pin_toggle(self, sender, args):
        if self.ui_style != "modern":
            return
        self.modeless_mode = not self.modeless_mode
        self._reopen_requested = True
        self._save_current_state()
        self.form.Close()

    def _apply_theme_colors(self):
        self.form.BackColor = UITheme.BG_APP
        self.pnl_scroll.BackColor = UITheme.BG_APP
        self.pnl_hdr.BackColor = UITheme.BG_HEADER
        self.lbl_sub.ForeColor = UITheme.TEXT_HEADER_SUB
        self.accent_bar.BackColor = UITheme.ACCENT

        for hb in (self.btn_ui_style, self.btn_theme, self.btn_pin, self.btn_browse, self.btn_reload):
            style_header_btn(hb, font_pool=self._fonts)
        self._update_pin_button_style()

        self.pnl_groups.BackColor = UITheme.CARD_BG
        self.flp_groups.BackColor = UITheme.CARD_BG
        self.grp_bot.BackColor = UITheme.CARD_BORDER
        self._style_group_buttons(self.current_group)

        self.pnl_favorites.BackColor = UITheme.SURFACE_ALT
        self.flp_favorites.BackColor = UITheme.SURFACE_ALT
        self.fav_bot.BackColor = UITheme.CARD_BORDER
        self.lbl_fav_strip.ForeColor = UITheme.FAV_STAR
        self._rebuild_favorites_strip()

        update_card_theme(self.card_part)
        update_card_theme(self.card_view)
        update_card_theme(self.card_prev, self.card_prev.Width - self._sx(28))

        for lbl in (self.lbl_category, self.lbl_standard, self.lbl_size, self.lbl_len,
                    self.lbl_elbow_ang, self.lbl_wall_t, self.lbl_wall_t1, self.lbl_variant,
                    self.lbl_flange_pipe, self.lbl_flange_pn, self.lbl_flange_face, self.lbl_params_info):
            lbl.ForeColor = UITheme.TEXT_PRIMARY
        for lbl in (self.lbl_wall_hint, self.lbl_fl_pipe_s, self.lbl_fl_pipe_l, self.lbl_base_path):
            lbl.ForeColor = UITheme.TEXT_SECONDARY

        for cb in (self.cb_category, self.cb_standard, self.cb_size, self.cb_elbow_angle,
                   self.cb_variant, self.cb_flange_pipe, self.cb_flange_pn, self.cb_flange_face):
            apply_combo_theme(cb)

        for ctrl in (self.num_length, self.num_wall_t, self.num_wall_t1, self.num_fl_pipe_s, self.num_fl_pipe_l,
                     self.chk_aux1, self.chk_aux2, self.chk_fl_pipe):
            if hasattr(ctrl, "apply_theme"):
                ctrl.apply_theme()
            else:
                ctrl.ForeColor = UITheme.TEXT_PRIMARY

        style_secondary_btn(self.btn_table)
        style_secondary_btn(self.btn_close)
        self.btn_build.BackColor = UITheme.ACCENT
        self.btn_build.FlatAppearance.MouseOverBackColor = UITheme.ACCENT_HOVER
        self.lbl_lod_na.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_lod_na.BackColor = UITheme.BTN_SEC_BG
        self._update_lod_availability()
        self._update_flange_mode_buttons()
        self._update_favorite_button()

        self.pnl_foot.BackColor = UITheme.CARD_BG
        self.foot_top.BackColor = UITheme.CARD_BORDER
        self.lbl_status.ForeColor = UITheme.STATUS_ERR if self._has_validation_err else UITheme.TEXT_SECONDARY
        self.pb_preview.BackColor = UITheme.PREVIEW_BG
        self.pb_preview.Invalidate()

        self.search_ctrl.apply_theme()
        self.joint_ctrl.apply_theme()
        self.fkit_ctrl.apply_theme()

    def _on_open_table_click(self, sender, args):
        std_idx = self.cb_standard.SelectedIndex
        if std_idx < 0 or std_idx >= len(self.current_standards):
            return
        std_meta = self.current_standards[std_idx]
        bkey = str(std_meta.get("builder", ""))
        title = to_unicode(std_meta.get("name", std_meta.get("id", u"")))

        if bkey == "flange":
            rows, err = self.dm.load_standard_rows(std_meta)
            if err or not rows:
                return
            headers = self.dm.get_standard_headers(std_meta)
            cur_idx = rows.index(self.current_flange_row) if self.current_flange_row in rows else 0
            dlg = StandardTableDialog(title, rows, headers=headers, current_index=cur_idx, dpi_x=self._dpi_x, dpi_y=self._dpi_y)
            try:
                if dlg.show_dialog(self.form) == WinForms.DialogResult.OK and 0 <= dlg.selected_index < len(rows):
                    picked = rows[dlg.selected_index]
                    p_lbl = to_unicode(picked.get(u"pipe_label", u"")).strip()
                    if p_lbl in self.current_flange_pipes:
                        self._is_loading = True
                        try:
                            p_i = self.current_flange_pipes.index(p_lbl)
                            self.cb_flange_pipe.SelectedIndex = p_i
                            self._load_flange_pns(p_lbl, restore_state=False)
                            pk_key = (
                                to_unicode(picked.get(u"pressure", u"")),
                                to_unicode(picked.get(u"bolt", u"")),
                                to_unicode(picked.get(u"h4", u"")),
                                to_unicode(picked.get(u"D1", u"")),
                                to_unicode(picked.get(u"bore", u"")),
                                to_unicode(picked.get(u"D", u"")),
                            )
                            for pn_i, (_, pn_row) in enumerate(self.current_flange_pn_options):
                                pn_key = (
                                    to_unicode(pn_row.get(u"pressure", u"")),
                                    to_unicode(pn_row.get(u"bolt", u"")),
                                    to_unicode(pn_row.get(u"h4", u"")),
                                    to_unicode(pn_row.get(u"D1", u"")),
                                    to_unicode(pn_row.get(u"bore", u"")),
                                    to_unicode(pn_row.get(u"D", u"")),
                                )
                                if pn_row is picked or pn_key == pk_key or (pn_key[0] == pk_key[0] and pn_key[1] == pk_key[1]):
                                    self.cb_flange_pn.SelectedIndex = pn_i
                                    self._load_flange_faces(pn_row, restore_state=False)
                                    break
                        finally:
                            self._is_loading = False
                        self._update_params_label(-1)
                        self.pb_preview.Invalidate()
            finally:
                dlg.dispose()
            return

        if not self.current_rows:
            return
        headers = self.dm.get_standard_headers(std_meta)
        cur_idx = self.cb_size.SelectedIndex
        dlg = StandardTableDialog(title, self.current_rows, headers=headers, current_index=cur_idx, dpi_x=self._dpi_x, dpi_y=self._dpi_y)
        try:
            if dlg.show_dialog(self.form) == WinForms.DialogResult.OK and 0 <= dlg.selected_index < len(self.current_rows):
                self.cb_size.SelectedIndex = dlg.selected_index
        finally:
            dlg.dispose()

    def _selected_variant_code(self):
        idx = self.cb_variant.SelectedIndex
        if 0 <= idx < len(self._current_variant_items):
            return self._current_variant_items[idx][0]
        return u""

    def _apply_mode_visibility(self, is_flange, is_fkit=False, has_len=False, builder_key="", std_meta=None):
        is_pipe = (not is_flange) and (not is_fkit) and (builder_key in ("round_pipe", "skirt_support"))
        is_elbow = (not is_flange) and (not is_fkit) and (builder_key == "pipe_elbow")
        gasket_shape = to_unicode((std_meta or {}).get("gasket_shape", u"")).strip().lower()
        is_gasket_t = (builder_key == "standalone_gasket") and (gasket_shape in (u"flat", u"spiral"))
        is_plate_t = (builder_key == "anchor_plate")
        is_single_wall = (not is_flange) and (not is_fkit) and (
            (builder_key in ("elliptical_cap", "elliptical_head")) or is_gasket_t or is_plate_t
        )
        is_dual_wall = (not is_flange) and (not is_fkit) and (builder_key in ("concentric_reducer", "eccentric_reducer", "pipe_tee"))
        show_std_part = (not is_flange) and (not is_fkit)
        show_joint = bool(is_flange and self.flange_joint_mode)

        has_variant = show_std_part and (builder_key in VARIANT_OPTIONS_BY_BUILDER)
        aux_pair = AUX_CHECKBOX_BY_BUILDER.get(builder_key) if show_std_part else None
        has_aux1 = bool(aux_pair and aux_pair[0])
        has_aux2 = bool(aux_pair and aux_pair[1])

        self.lbl_standard.Visible = not is_fkit
        self.cb_standard.Visible = not is_fkit

        self.lbl_size.Visible = show_std_part
        self.cb_size.Visible = show_std_part
        if hasattr(self, "btn_table"):
            self.btn_table.Visible = (self.ui_style == "modern") and (show_std_part or is_flange)
            self.btn_table.BringToFront()

        self.lbl_len.Visible = show_std_part and bool(has_len)
        self.num_length.Visible = show_std_part and bool(has_len)

        self.lbl_elbow_ang.Visible = is_elbow
        self.cb_elbow_angle.Visible = is_elbow
        self.lbl_wall_t.Text = u"Товщина t (мм):" if (is_gasket_t or is_plate_t) else u"Стінка T (мм):"
        self.lbl_wall_t.Visible = is_pipe or is_elbow or is_single_wall or is_dual_wall
        self.num_wall_t.Visible = is_pipe or is_elbow or is_single_wall or is_dual_wall
        self.lbl_wall_t1.Visible = is_dual_wall
        self.num_wall_t1.Visible = is_dual_wall
        self.lbl_wall_hint.Visible = (is_pipe or is_elbow or is_single_wall or is_dual_wall) and (not has_variant)

        self.lbl_variant.Visible = has_variant
        self.cb_variant.Visible = has_variant
        prev_loading = self._is_loading
        self._is_loading = True
        try:
            if has_variant:
                v_lbl, v_items = VARIANT_OPTIONS_BY_BUILDER[builder_key]
                self.lbl_variant.Text = v_lbl
                if self._current_variant_items != v_items:
                    self._current_variant_items = v_items
                    fill_combo(self.cb_variant, [disp for _, disp in v_items])
                saved_var = to_unicode(self._builder_variants.get(builder_key, u"")).strip()
                v_idx = 0
                if saved_var:
                    for i, (code, _) in enumerate(v_items):
                        if code == saved_var:
                            v_idx = i
                            break
                if 0 <= v_idx < len(v_items):
                    self.cb_variant.SelectedIndex = v_idx

            self.chk_aux1.Visible = has_aux1
            self.chk_aux2.Visible = has_aux2
            if has_aux1:
                self.chk_aux1.Text = aux_pair[0]
            if has_aux2:
                self.chk_aux2.Text = aux_pair[1]
            if has_aux1 or has_aux2:
                saved_aux = self._builder_aux.get(builder_key)
                if isinstance(saved_aux, (list, tuple)) and len(saved_aux) >= 2:
                    self.chk_aux1.Checked = bool(saved_aux[0])
                    self.chk_aux2.Checked = bool(saved_aux[1])
                else:
                    self.chk_aux1.Checked = True
                    self.chk_aux2.Checked = True
        finally:
            self._is_loading = prev_loading

        row4_used = bool(has_len) or is_elbow or is_single_wall or is_dual_wall
        y_aux = 196 if row4_used else 160
        has_wall_hint = bool(self.lbl_wall_hint.Visible)
        has_both_var_aux = has_variant and (has_aux1 or has_aux2)
        if has_both_var_aux:
            y_chk = y_aux + 34
        elif has_wall_hint and (has_aux1 or has_aux2):
            self.lbl_wall_hint.Location = Drawing.Point(self._sx(14), self._sy(192))
            y_chk = 218
        else:
            y_chk = y_aux + 2
        self.lbl_variant.Location = Drawing.Point(self._sx(14), self._sy(y_aux + 3))
        self.cb_variant.Location = Drawing.Point(self._sx(128), self._sy(y_aux))
        self.chk_aux1.Location = Drawing.Point(self._sx(14), self._sy(y_chk))
        self.chk_aux2.Location = Drawing.Point(self._sx(252), self._sy(y_chk))
        has_row6 = row4_used and (has_both_var_aux or (has_wall_hint and (has_aux1 or has_aux2)))
        has_row5 = (row4_used and (has_variant or has_aux1 or has_aux2)) or ((not row4_used) and has_both_var_aux)

        if is_pipe:
            self.lbl_len.Location = Drawing.Point(self._sx(14), self._sy(163))
            self.num_length.Location = Drawing.Point(self._sx(140), self._sy(160))
            self.num_length.Size = Drawing.Size(self._sx(96), self._sy(24))
            self.lbl_wall_t.Location = Drawing.Point(self._sx(254), self._sy(163))
            self.num_wall_t.Location = Drawing.Point(self._sx(372), self._sy(160))
        elif is_single_wall:
            self.lbl_wall_t.Location = Drawing.Point(self._sx(14), self._sy(163))
            self.num_wall_t.Location = Drawing.Point(self._sx(140), self._sy(160))
        elif is_dual_wall:
            self.lbl_wall_t.Location = Drawing.Point(self._sx(14), self._sy(163))
            self.num_wall_t.Location = Drawing.Point(self._sx(140), self._sy(160))
            self.lbl_wall_t1.Location = Drawing.Point(self._sx(258), self._sy(163))
            self.num_wall_t1.Location = Drawing.Point(self._sx(384), self._sy(160))
        elif is_elbow:
            self.lbl_wall_t.Location = Drawing.Point(self._sx(258), self._sy(163))
            self.num_wall_t.Location = Drawing.Point(self._sx(376), self._sy(160))
        else:
            self.lbl_len.Location = Drawing.Point(self._sx(14), self._sy(163))
            self.num_length.Location = Drawing.Point(self._sx(154), self._sy(160))
            self.num_length.Size = Drawing.Size(self._sx(124), self._sy(24))

        self.btn_flange_single.Visible = is_flange
        self.btn_flange_joint.Visible = is_flange
        if hasattr(self, "btn_fav"):
            self.btn_fav.Location = Drawing.Point(self._sx(252 if is_flange else 472), self._sy(5))
            self.btn_fav.Size = Drawing.Size(self._sx(30), self._sy(28))
            self.btn_fav.BringToFront()
        self.lbl_flange_pipe.Visible = is_flange
        self.cb_flange_pipe.Visible = is_flange
        self.lbl_flange_pn.Visible = is_flange
        self.cb_flange_pn.Visible = is_flange
        self.lbl_flange_face.Visible = is_flange
        self.cb_flange_face.Visible = is_flange
        self.chk_fl_pipe.Visible = is_flange
        self.lbl_fl_pipe_s.Visible = is_flange
        self.num_fl_pipe_s.Visible = is_flange
        self.lbl_fl_pipe_l.Visible = is_flange
        self.num_fl_pipe_l.Visible = is_flange

        self.joint_ctrl.set_visible(show_joint)
        self.fkit_ctrl.set_visible(is_fkit)

        self.form.SuspendLayout()
        self.pnl_scroll.SuspendLayout()
        try:
            self.pnl_scroll.AutoScrollPosition = Drawing.Point(0, 0)
            if has_row6:
                self.card_part.Size = Drawing.Size(self._sx(516), self._sy(324))
                self.lbl_base_path.Location = Drawing.Point(self._sx(14), self._sy(296))
                self.joint_ctrl.card.Location = Drawing.Point(self._sx(16), self._sy(346))
            elif is_flange or is_fkit or has_row5:
                self.card_part.Size = Drawing.Size(self._sx(516), self._sy(294))
                self.lbl_base_path.Location = Drawing.Point(self._sx(14), self._sy(266))
                self.joint_ctrl.card.Location = Drawing.Point(self._sx(16), self._sy(316))
            else:
                self.card_part.Size = Drawing.Size(self._sx(516), self._sy(268))
                self.lbl_base_path.Location = Drawing.Point(self._sx(14), self._sy(238))

            if show_joint:
                self.card_view.Location = Drawing.Point(self._sx(16), self._sy(546))
                self.card_prev.Size = Drawing.Size(self._sx(308), self._sy(620))
                self.pb_preview.Size = Drawing.Size(self._sx(284), self._sy(334))
                self.lbl_params_info.Location = Drawing.Point(self._sx(12), self._sy(384))
                self.lbl_params_info.Size = Drawing.Size(self._sx(284), self._sy(224))
                content_h = 644
            elif has_row6:
                self.card_view.Location = Drawing.Point(self._sx(16), self._sy(346))
                self.card_prev.Size = Drawing.Size(self._sx(308), self._sy(420))
                self.pb_preview.Size = Drawing.Size(self._sx(284), self._sy(212))
                self.lbl_params_info.Location = Drawing.Point(self._sx(12), self._sy(260))
                self.lbl_params_info.Size = Drawing.Size(self._sx(284), self._sy(150))
                content_h = 444
            elif is_fkit:
                self.fkit_ctrl.card.Location = Drawing.Point(self._sx(16), self._sy(316))
                self.card_view.Location = Drawing.Point(self._sx(16), self._sy(532))
                self.card_prev.Size = Drawing.Size(self._sx(308), self._sy(606))
                self.pb_preview.Size = Drawing.Size(self._sx(284), self._sy(322))
                self.lbl_params_info.Location = Drawing.Point(self._sx(12), self._sy(372))
                self.lbl_params_info.Size = Drawing.Size(self._sx(284), self._sy(222))
                content_h = 630
            elif is_flange or has_row5:
                self.card_view.Location = Drawing.Point(self._sx(16), self._sy(316))
                self.card_prev.Size = Drawing.Size(self._sx(308), self._sy(390))
                self.pb_preview.Size = Drawing.Size(self._sx(284), self._sy(212))
                self.lbl_params_info.Location = Drawing.Point(self._sx(12), self._sy(260))
                self.lbl_params_info.Size = Drawing.Size(self._sx(284), self._sy(120))
                content_h = 414
            else:
                self.card_view.Location = Drawing.Point(self._sx(16), self._sy(292))
                self.card_prev.Size = Drawing.Size(self._sx(308), self._sy(366))
                self.pb_preview.Size = Drawing.Size(self._sx(284), self._sy(192))
                self.lbl_params_info.Location = Drawing.Point(self._sx(12), self._sy(242))
                self.lbl_params_info.Size = Drawing.Size(self._sx(284), self._sy(114))
                content_h = 390

            self._last_content_h = content_h

            # Адаптація висоти під WorkingArea (захист кнопок футера на 1366x768 і 125–150% DPI)
            wa = WinForms.Screen.FromControl(self.form).WorkingArea
            chrome_h = max(self._sy(32), self.form.Height - self.form.ClientSize.Height) if self.form.IsHandleCreated else self._sy(42)
            max_client_h = max(self._sy(380), wa.Height - chrome_h - self._sy(16))
            content_h_px = self._sy(content_h)
            fav_h_px = self._sy(32) if (self.ui_style == "modern" and len(self._favorite_items) > 0) else 0
            top_h_px = self._sy(103) + fav_h_px
            foot_h_px = self._sy(58)
            desired_client_h = top_h_px + content_h_px + foot_h_px
            min_w = self._sx(868)
            fws = getattr(WinForms, "FormWindowState", None)
            is_max = (fws is not None and getattr(self.form, "WindowState", None) == getattr(fws, "Maximized", None))
            if is_max:
                cs = self.form.ClientSize
                cur_cw = int(cs.Width) if hasattr(cs, "Width") else int(cs[0])
                cur_ch = int(cs.Height) if hasattr(cs, "Height") else int(cs[1])
                self._layout_window(max(min_w, cur_cw), max(self._sy(400), cur_ch), content_h_px, set_client_size=False)
            else:
                if self.ui_style == "modern" and self._custom_client_w >= min_w:
                    client_w = max(min_w, self._custom_client_w)
                    client_h = max(min(self._sy(500), max_client_h), min(max_client_h, self._custom_client_h or desired_client_h))
                else:
                    need_scroll = (desired_client_h > max_client_h)
                    client_h = min(desired_client_h, max_client_h)
                    scroll_pad = WinForms.SystemInformation.VerticalScrollBarWidth if need_scroll else 0
                    client_w = min_w + scroll_pad

                self._layout_window(client_w, client_h, content_h_px, set_client_size=True)
                if self.form.IsHandleCreated and (self.form.Top + self.form.Height > wa.Bottom):
                    self.form.Top = max(wa.Top, wa.Bottom - self.form.Height)

            self.card_part.Invalidate()
            self.card_prev.Invalidate()
            self._update_lod_availability()
        finally:
            self.pnl_scroll.ResumeLayout(True)
            self.form.ResumeLayout(True)

    def _layout_window(self, client_w, client_h, content_h_px=None, set_client_size=False):
        if self._in_layout:
            return
        self._in_layout = True
        try:
            if content_h_px is None:
                content_h_px = self._sy(self._last_content_h)
            fav_on = (self.ui_style == "modern") and (len(self._favorite_items) > 0)
            fav_h_px = self._sy(32) if fav_on else 0
            top_h_px = self._sy(103) + fav_h_px
            foot_h_px = self._sy(58)

            avail_scroll_h = max(self._sy(220), int(client_h) - top_h_px - foot_h_px)
            need_scroll = (int(content_h_px) > avail_scroll_h)
            scroll_pad = WinForms.SystemInformation.VerticalScrollBarWidth if need_scroll else 0

            self.pnl_hdr.Size = Drawing.Size(client_w, self._sy(58))
            self.btn_reload.Location = Drawing.Point(client_w - self._sx(110), self._sy(15))
            self.btn_browse.Location = Drawing.Point(client_w - self._sx(236), self._sy(15))
            if self.ui_style == "modern":
                self.btn_pin.Location = Drawing.Point(client_w - self._sx(276), self._sy(15))
                self.btn_theme.Location = Drawing.Point(client_w - self._sx(316), self._sy(15))
                self.btn_ui_style.Location = Drawing.Point(client_w - self._sx(424), self._sy(15))
            else:
                self.btn_ui_style.Location = Drawing.Point(client_w - self._sx(344), self._sy(15))
            try:
                max_hdr_w = max(self._sx(80), int(self.btn_ui_style.Left) - self._sx(24))
                self.lbl_sub.Width = max_hdr_w
            except Exception:
                pass

            self.accent_bar.Size = Drawing.Size(client_w, self._sy(3))
            self.pnl_groups.Size = Drawing.Size(client_w, self._sy(42))
            self.grp_bot.Size = Drawing.Size(client_w, 1)
            self.flp_groups.Size = Drawing.Size(max(self._sx(220), client_w - self._sx(304)), self._sy(34))
            self.search_ctrl.layout(client_w, self._dpi_x, self._dpi_y)

            self.pnl_favorites.Visible = fav_on
            if fav_on:
                self.pnl_favorites.Location = Drawing.Point(0, self._sy(103))
                self.pnl_favorites.Size = Drawing.Size(client_w, fav_h_px)
                self.fav_bot.Size = Drawing.Size(client_w, 1)
                self.flp_favorites.Size = Drawing.Size(max(self._sx(160), client_w - self._sx(100)), self._sy(24))

            self.pnl_scroll.Location = Drawing.Point(0, top_h_px)
            self.pnl_scroll.Size = Drawing.Size(client_w, avail_scroll_h)
            self.pnl_scroll.AutoScrollMinSize = Drawing.Size(0, int(content_h_px) if need_scroll else 0)

            # Гумова права картка ескізу при розтягуванні вікна
            prev_x = self._sx(544)
            prev_w = max(self._sx(220), int(client_w) - scroll_pad - prev_x - self._sx(16))
            base_prev_h = max(self._sy(366), int(content_h_px) - self._sy(24))
            prev_h = max(base_prev_h, avail_scroll_h - self._sy(24))
            inner_w = max(self._sx(196), prev_w - self._sx(24))
            info_h = max(self._sy(110), min(self._sy(220), int(prev_h * 0.30)))
            pb_h = max(self._sy(170), prev_h - info_h - self._sy(60))

            self.card_prev.Location = Drawing.Point(prev_x, self._sy(12))
            self.card_prev.Size = Drawing.Size(prev_w, prev_h)
            update_card_theme(self.card_prev, prev_w - self._sx(28))
            self.pb_preview.Location = Drawing.Point(self._sx(12), self._sy(42))
            self.pb_preview.Size = Drawing.Size(inner_w, pb_h)
            self.lbl_params_info.Location = Drawing.Point(self._sx(12), self._sy(48) + pb_h)
            self.lbl_params_info.Size = Drawing.Size(inner_w, prev_h - pb_h - self._sy(56))

            self.pnl_foot.Location = Drawing.Point(0, int(client_h) - foot_h_px)
            self.pnl_foot.Size = Drawing.Size(client_w, foot_h_px)
            self.foot_top.Size = Drawing.Size(client_w, 1)
            self.btn_build.Location = Drawing.Point(client_w - self._sx(160), self._sy(13))
            self.btn_close.Location = Drawing.Point(client_w - self._sx(274), self._sy(13))
            self.lbl_status.Size = Drawing.Size(max(self._sx(160), client_w - self._sx(304)), self._sy(22))

            if set_client_size:
                self.form.ClientSize = Drawing.Size(client_w, client_h)
        finally:
            self._in_layout = False

    def _on_form_resize(self, sender, args):
        if self.ui_style != "modern" or self._in_layout or self._is_loading:
            return
        max_state = getattr(getattr(WinForms, "FormWindowState", None), "Maximized", None)
        if max_state is not None and getattr(self.form, "WindowState", None) == max_state:
            cs_max = self.form.ClientSize
            cw_m = int(cs_max.Width) if hasattr(cs_max, "Width") else int(cs_max[0])
            ch_m = int(cs_max.Height) if hasattr(cs_max, "Height") else int(cs_max[1])
            self._layout_window(cw_m, ch_m, set_client_size=False)
            self._update_params_label(self.cb_size.SelectedIndex)
            self.pb_preview.Invalidate()
            return
        cs = self.form.ClientSize
        cw = int(cs.Width) if hasattr(cs, "Width") else int(cs[0])
        ch = int(cs.Height) if hasattr(cs, "Height") else int(cs[1])
        if cw < self._sx(700) or ch < self._sy(400):
            return
        self._custom_client_w = int(cw)
        self._custom_client_h = int(ch)
        self._layout_window(cw, ch, set_client_size=False)
        self._update_params_label(self.cb_size.SelectedIndex)
        self.pb_preview.Invalidate()

    # ==========================================================================
    # ВАЛІДАЦІЯ СТІНОК ТА АВТОПІДСТАНОВКА ДЕФОЛТІВ
    # ==========================================================================
    def _sync_flange_pipe_defaults(self, row):
        if row is None:
            return
        set_num_safe(self.num_fl_pipe_s, get_flange_default_pipe_wall(row))

    def _sync_fitting_wall_defaults(self, builder_key, row):
        if row is None:
            return
        if builder_key in ("pipe_elbow", "round_pipe", "elliptical_cap", "elliptical_head", "anchor_plate", "skirt_support"):
            set_num_safe(self.num_wall_t, opt_float(row, u"t_default", 4.0, allow_zero=False))
            t_min = fmt_str_ua(row.get(u"t_min", u"2"))
            t_max = fmt_str_ua(row.get(u"t_max", u"20"))
            self.lbl_wall_hint.Text = u"Стандартний діапазон стінок T: {0} .. {1} мм".format(t_min, t_max)
        elif builder_key == "standalone_gasket":
            set_num_safe(self.num_wall_t, opt_float(row, u"t_default", 3.0, allow_zero=False))
            self.lbl_wall_hint.Text = u"Ø вн = {0} мм; Ø зовн = {1} мм".format(
                fmt_str_ua(row.get(u"d_in", u"")), fmt_str_ua(row.get(u"d_out", u""))
            )
        elif builder_key in ("concentric_reducer", "eccentric_reducer"):
            t_def = opt_float(row, u"T", 4.0, allow_zero=False)
            t1_def = opt_float(row, u"T1", 3.5, allow_zero=False)
            set_num_safe(self.num_wall_t, t_def)
            set_num_safe(self.num_wall_t1, t1_def)
            self.lbl_wall_hint.Text = u"Будівельна довжина L = {0} мм (Т = {1}, Т₁ = {2} мм)".format(
                fmt_str_ua(row.get(u"L", u"")), fmt_num_ua(t_def), fmt_num_ua(t1_def)
            )
        elif builder_key == "pipe_tee":
            t_def = opt_float(row, u"T", 4.0, allow_zero=False)
            t1_def = opt_float(row, u"T1", t_def, allow_zero=False)
            f_val = opt_float(row, u"F", 50.0, allow_zero=False)
            h_val = opt_float(row, u"H", 45.0, allow_zero=False)
            set_num_safe(self.num_wall_t, t_def)
            set_num_safe(self.num_wall_t1, t1_def)
            self.lbl_wall_hint.Text = u"Довжина 2F = {0} мм; Висота відводу H = {1} мм".format(
                fmt_num_ua(2.0 * f_val), fmt_num_ua(h_val)
            )

    def _sync_part_length_default(self, std_meta, row):
        if std_meta is None or row is None or (not bool(std_meta.get("has_length", False))):
            return
        def_l = opt_float(row, u"def_len", 0.0, allow_zero=True)
        if def_l > 0.0:
            set_num_safe(self.num_length, def_l)

    def _validate_wall_thickness(self):
        """
        Превентивна перевірка параметрів виробу (товщина стінки, мінімальна довжина
        анкерів/бобишок/шпонок/потайних гвинтів, мінімальна товщина СНП і днищ).
        Повертає (is_ok, err_msg).
        """
        if self.fastener_kit_mode:
            return (True, None)
        std_idx = self.cb_standard.SelectedIndex
        if std_idx < 0 or std_idx >= len(self.current_standards):
            return (True, None)
        std_meta = self.current_standards[std_idx]
        bkey = str(std_meta.get("builder", ""))

        if bkey == "flange" and self.current_flange_row is not None and bool(self.chk_fl_pipe.Checked):
            stub = self._get_flange_pipe_stub_opts()
            d_p = float(stub.get("pipe_od", 0.0))
            s_p = float(stub.get("pipe_wall_t", 0.0))
            if d_p > 0.0 and (2.0 * s_p >= d_p - 0.5):
                return (
                    False,
                    u"Стінка патрубка s={0} мм завелика для Ø{1} мм (має бути s < {2} мм).".format(
                        fmt_num_ua(s_p), fmt_num_ua(d_p), fmt_num_ua(0.5 * d_p - 0.25)
                    ),
                )
            return (True, None)

        sz_idx = self.cb_size.SelectedIndex
        if not (0 <= sz_idx < len(self.current_rows)):
            return (True, None)
        row = self.current_rows[sz_idx]
        opts = {
            "length": float(self.num_length.Value),
            "wall_t": float(self.num_wall_t.Value),
            "wall_t1": float(self.num_wall_t1.Value),
            "variant": self._selected_variant_code(),
        }
        return validate_standard_part_params(bkey, row, opts)

    def _apply_wall_validation(self, base_ok=True):
        w_ok, w_err = self._validate_wall_thickness()
        if not w_ok:
            self._has_validation_err = True
            self._set_status(u"✖ " + w_err, UITheme.STATUS_ERR)
            self._set_build_enabled(False)
            return False
        if self._has_validation_err:
            self._has_validation_err = False
            self._set_status(self._default_status_text)
        self._set_build_enabled(base_ok)
        return base_ok

    # ==========================================================================
    # 2D-ПРЕВ'Ю ТА ПІДПИС РОЗМІРІВ
    # ==========================================================================
    def _on_preview_paint(self, sender, args):
        w = sender.ClientSize.Width
        h = sender.ClientSize.Height
        if self.fastener_kit_mode:
            extra = self.fkit_ctrl.get_preview_extra()
            if extra is None:
                PartPreviewRenderer.render(args.Graphics, w, h, "", None, self.lod, 0.0)
                return
            extra["highlight_dim"] = self._highlight_dim
            PartPreviewRenderer.render(args.Graphics, w, h, "fastener_circle", None, self.lod, 0.0, extra=extra)
            return

        std_idx = self.cb_standard.SelectedIndex
        if std_idx < 0 or std_idx >= len(self.current_standards):
            PartPreviewRenderer.render(args.Graphics, w, h, "", None, self.lod, 0.0)
            return

        std_meta = self.current_standards[std_idx]
        bkey = str(std_meta.get("builder", ""))

        if bkey == "flange":
            row = self.current_flange_row
            face_id = self._current_flange_face_id()
            stub_opts = self._get_flange_pipe_stub_opts()
            if self.flange_joint_mode and row is not None:
                extra = self.joint_ctrl.get_preview_extra(row, face_id, pipe_stub_opts=stub_opts)
            else:
                extra = {
                    "face_id": face_id,
                    "joint_mode": False,
                    "has_pipe_stub": stub_opts["has_pipe_stub"],
                    "pipe_wall_t": stub_opts["pipe_wall_t"],
                    "pipe_length": stub_opts["pipe_length"],
                }
            extra["highlight_dim"] = self._highlight_dim
            PartPreviewRenderer.render(args.Graphics, w, h, "flange", row, self.lod, 0.0, extra=extra)
            return

        sz_idx = self.cb_size.SelectedIndex
        row = self.current_rows[sz_idx] if 0 <= sz_idx < len(self.current_rows) else None
        extra = {
            "variant": self._selected_variant_code(),
            "aux_opt1": bool(self.chk_aux1.Checked),
            "aux_opt2": bool(self.chk_aux2.Checked),
            "highlight_dim": self._highlight_dim,
        }
        if bkey == "pipe_elbow":
            extra["angle_deg"] = self._selected_elbow_angle()
            extra["wall_t"] = float(self.num_wall_t.Value)
        elif bkey in ("round_pipe", "elliptical_cap", "elliptical_head", "standalone_gasket", "anchor_plate", "skirt_support"):
            extra["wall_t"] = float(self.num_wall_t.Value)
        elif bkey in ("concentric_reducer", "eccentric_reducer", "pipe_tee"):
            extra["wall_t"] = float(self.num_wall_t.Value)
            extra["wall_t1"] = float(self.num_wall_t1.Value)

        PartPreviewRenderer.render(
            args.Graphics, w, h, bkey, row, self.lod, float(self.num_length.Value), extra=extra
        )

    def _update_params_label(self, idx):
        if self.fastener_kit_mode:
            self.lbl_params_info.Text = self.fkit_ctrl.format_params_text(self.lbl_params_info)
            return

        std_idx = self.cb_standard.SelectedIndex
        if std_idx < 0 or std_idx >= len(self.current_standards):
            self.lbl_params_info.Text = u"Розміри: —"
            return

        std_meta = self.current_standards[std_idx]
        bkey = str(std_meta.get("builder", ""))

        # 1. Фланці (одиночний або з'єднання)
        if bkey == "flange":
            row = self.current_flange_row
            if row is None:
                self.lbl_params_info.Text = u"Розміри: —"
                return
            fl_type = to_unicode(std_meta.get("flange_type", u"flat"))
            stub_opts = self._get_flange_pipe_stub_opts()
            if self.flange_joint_mode:
                self.lbl_params_info.Text = self.joint_ctrl.format_params_text(
                    self.lbl_params_info, row, fl_type, pipe_stub_opts=stub_opts
                )
                return

            tokens = [
                u"D = {0}".format(fmt_str_ua(row.get(u"D", u""))),
                u"D₁ = {0}".format(fmt_str_ua(row.get(u"D1", u""))),
                u"b = {0}".format(fmt_str_ua(row.get(u"b", u""))),
                u"Ø отв. = {0}".format(fmt_str_ua(row.get(u"bore", u""))),
                u"{0}×Ø{1}".format(fmt_str_ua(row.get(u"n", u"")), fmt_str_ua(row.get(u"d", u""))),
                u"болт M{0}".format(fmt_str_ua(row.get(u"bolt", u""))),
            ]
            if fl_type == "weld_neck" and to_unicode(row.get(u"h4", u"")).strip():
                tokens.extend([
                    u"h₄ = {0}".format(fmt_str_ua(row.get(u"h4", u""))),
                    u"Dm = {0}".format(fmt_str_ua(row.get(u"Dm", u""))),
                    u"Dn = {0}".format(fmt_str_ua(row.get(u"Dn", u""))),
                ])
            lines = [u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)]
            if stub_opts["has_pipe_stub"]:
                lines.append(u"Патрубок: Ø{0}×{1}, L={2}\u00a0мм".format(
                    fmt_num_ua(stub_opts["pipe_od"]),
                    fmt_num_ua(stub_opts["pipe_wall_t"]),
                    fmt_num_ua(stub_opts["pipe_length"]),
                ))
            self.lbl_params_info.Text = u"\n".join(lines)
            return

        if idx < 0 or idx >= len(self.current_rows):
            self.lbl_params_info.Text = u"Розміри: —"
            return

        row = self.current_rows[idx]

        # 2. Круглі труби
        if bkey == "round_pipe":
            d_out = opt_float(row, u"D", 0.0, allow_zero=True)
            t_v = float(self.num_wall_t.Value)
            l_v = float(self.num_length.Value)
            d_in = max(0.0, d_out - 2.0 * t_v)
            tokens = [
                u"DN = {0}".format(fmt_str_ua(row.get(u"dn", u""))),
                u"ØD = {0}".format(fmt_num_ua(d_out)),
                u"T = {0}".format(fmt_num_ua(t_v)),
                u"Ø вн = {0}".format(fmt_num_ua(d_in)),
                u"L = {0}".format(fmt_num_ua(l_v)),
            ]
            self.lbl_params_info.Text = u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
            return

        # 3. Відводи, переходи, трійники, заглушки, днища
        if bkey == "pipe_elbow":
            tokens = [
                u"DN = {0}".format(fmt_str_ua(row.get(u"dn", u""))),
                u"ØD = {0}".format(fmt_str_ua(row.get(u"D", u""))),
                u"R = {0}".format(fmt_str_ua(row.get(u"R", u""))),
                u"T = {0}".format(fmt_num_ua(float(self.num_wall_t.Value))),
                u"θ = {0}°".format(fmt_num_ua(self._selected_elbow_angle())),
            ]
            self.lbl_params_info.Text = u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
            return

        if bkey in ("concentric_reducer", "eccentric_reducer"):
            tokens = [
                u"ØD = {0}".format(fmt_str_ua(row.get(u"D", u""))),
                u"ØD₁ = {0}".format(fmt_str_ua(row.get(u"D1", u""))),
                u"L = {0}".format(fmt_str_ua(row.get(u"L", u""))),
                u"T = {0}".format(fmt_num_ua(float(self.num_wall_t.Value))),
                u"T₁ = {0}".format(fmt_num_ua(float(self.num_wall_t1.Value))),
            ]
            if bkey == "eccentric_reducer" and row.get(u"ecc"):
                tokens.append(u"e = {0}".format(fmt_str_ua(row.get(u"ecc", u""))))
            self.lbl_params_info.Text = u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
            return

        if bkey == "pipe_tee":
            f_v = opt_float(row, u"F", 0.0, allow_zero=True)
            tokens = [
                u"ØD = {0}".format(fmt_str_ua(row.get(u"D", u""))),
                u"ØD₁ = {0}".format(fmt_str_ua(row.get(u"D1", u""))),
                u"2F = {0}".format(fmt_num_ua(2.0 * f_v)),
                u"H = {0}".format(fmt_str_ua(row.get(u"H", u""))),
                u"T = {0}".format(fmt_num_ua(float(self.num_wall_t.Value))),
                u"T₁ = {0}".format(fmt_num_ua(float(self.num_wall_t1.Value))),
            ]
            self.lbl_params_info.Text = u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
            return

        if bkey == "elliptical_cap":
            d_out = opt_float(row, u"D", 0.0, allow_zero=True)
            k_v = opt_float(row, u"K", 0.0, allow_zero=True)
            t_v = float(self.num_wall_t.Value)
            tokens = [
                u"DN = {0}".format(fmt_str_ua(row.get(u"dn", u""))),
                u"ØD = {0}".format(fmt_num_ua(d_out)),
                u"K = {0}".format(fmt_num_ua(k_v)),
                u"T = {0}".format(fmt_num_ua(t_v)),
            ]
            self.lbl_params_info.Text = u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
            return

        if bkey == "elliptical_head":
            d_in = opt_float(row, u"D_in", 0.0, allow_zero=True)
            hv = opt_float(row, u"H_v", 0.0, allow_zero=True)
            h1 = opt_float(row, u"h1", 0.0, allow_zero=True)
            t_v = float(self.num_wall_t.Value)
            tokens = [
                u"Dв = {0}".format(fmt_num_ua(d_in)),
                u"Hв = {0}".format(fmt_num_ua(hv)),
                u"h₁ = {0}".format(fmt_num_ua(h1)),
                u"T = {0}".format(fmt_num_ua(t_v)),
                u"H = {0}".format(fmt_num_ua(h1 + hv + t_v)),
            ]
            self.lbl_params_info.Text = u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
            return

        if bkey == "flange_blind":
            tokens = [
                u"DN = {0}".format(fmt_str_ua(row.get(u"dn", u""))),
                u"PN = {0} МПа".format(fmt_str_ua(row.get(u"pressure", u""))),
                u"D = {0}".format(fmt_str_ua(row.get(u"D", u""))),
                u"D₁ = {0}".format(fmt_str_ua(row.get(u"D1", u""))),
                u"D₂ = {0}".format(fmt_str_ua(row.get(u"D2", u""))),
                u"b = {0}".format(fmt_str_ua(row.get(u"b", u""))),
                u"h = {0}".format(fmt_str_ua(row.get(u"h", u""))),
                u"{0}×Ø{1}".format(fmt_str_ua(row.get(u"n", u"")), fmt_str_ua(row.get(u"d", u""))),
                u"болт M{0}".format(fmt_str_ua(row.get(u"bolt", u""))),
            ]
            self.lbl_params_info.Text = u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
            return

        # 4. Металопрокат (швелери, двотаври, кутики, профільні труби, сортовий прокат)
        if bkey in ROLLED_BUILDERS:
            l_v = float(self.num_length.Value)
            if bkey == "steel_bar":
                shp = to_unicode(row.get(u"shape", u"round")).strip().lower()
                if shp == u"flat":
                    tokens = [
                        u"b = {0}".format(fmt_str_ua(row.get(u"b", row.get(u"d", u"")))),
                        u"t = {0}".format(fmt_str_ua(row.get(u"t", u""))),
                        u"L = {0}".format(fmt_num_ua(l_v)),
                    ]
                else:
                    dim_k = u"a" if shp == u"square" else (u"S" if shp == u"hex" else u"Ø")
                    tokens = [
                        u"{0} = {1}".format(dim_k, fmt_str_ua(row.get(u"d", u""))),
                        u"L = {0}".format(fmt_num_ua(l_v)),
                    ]
            elif bkey == "steel_bent_channel":
                tokens = [
                    u"h = {0}".format(fmt_str_ua(row.get(u"h", u""))),
                    u"b = {0}".format(fmt_str_ua(row.get(u"b", u""))),
                    u"s = {0}".format(fmt_str_ua(row.get(u"s", u""))),
                    u"R = {0}".format(fmt_str_ua(row.get(u"R", u""))),
                    u"L = {0}".format(fmt_num_ua(l_v)),
                ]
            elif bkey == "steel_rect_tube":
                a_s = fmt_str_ua(row.get(u"A", u""))
                b_s = fmt_str_ua(row.get(u"B", a_s))
                tokens = [
                    u"A = {0}".format(a_s),
                    u"B = {0}".format(b_s),
                    u"t = {0}".format(fmt_str_ua(row.get(u"t", u""))),
                    u"R = {0}".format(fmt_str_ua(row.get(u"R", u""))),
                    u"L = {0}".format(fmt_num_ua(l_v)),
                ]
            elif bkey == "steel_angle":
                b_sm = fmt_str_ua(row.get(u"b", u""))
                b_big = fmt_str_ua(row.get(u"B", b_sm))
                if b_big and b_big != b_sm:
                    tokens = [u"B = {0}".format(b_big), u"b = {0}".format(b_sm)]
                else:
                    tokens = [u"b = {0}".format(b_sm)]
                tokens.extend([
                    u"t = {0}".format(fmt_str_ua(row.get(u"t", u""))),
                    u"R = {0}".format(fmt_str_ua(row.get(u"R", u""))),
                    u"L = {0}".format(fmt_num_ua(l_v)),
                ])
            else:
                tokens = [
                    u"h = {0}".format(fmt_str_ua(row.get(u"h", u""))),
                    u"b = {0}".format(fmt_str_ua(row.get(u"b", u""))),
                    u"s = {0}".format(fmt_str_ua(row.get(u"s", u""))),
                    u"t = {0}".format(fmt_str_ua(row.get(u"t", u""))),
                    u"R = {0}".format(fmt_str_ua(row.get(u"R", u""))),
                    u"L = {0}".format(fmt_num_ua(l_v)),
                ]
            self.lbl_params_info.Text = u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
            return

        # 5. Стандартне кріплення, прокладки та деталі обладнання (форматування через format_standard_part_params)
        opts_fmt = {
            "length": float(self.num_length.Value),
            "wall_t": float(self.num_wall_t.Value),
            "wall_t1": float(self.num_wall_t1.Value),
            "variant": self._selected_variant_code(),
            "aux_opt1": bool(self.chk_aux1.Checked),
            "aux_opt2": bool(self.chk_aux2.Checked),
        }
        headers = self.dm.get_standard_headers(std_meta) or list(row.keys())
        txt = format_standard_part_params(
            bkey, std_meta, row, opts_fmt,
            lambda toks: wrap_param_tokens(self.lbl_params_info, toks),
            headers=headers,
        )
        self.lbl_params_info.Text = txt
        self.tooltip.SetToolTip(self.lbl_params_info, txt)

    # ==========================================================================
    # ЗАВАНТАЖЕННЯ ДАНИХ У СПИСКИ
    # ==========================================================================
    def _on_form_shown(self, sender, args):
        if self._initial_populated:
            return
        self._initial_populated = True
        try:
            self._refresh_from_data_manager(restore_state=True)
            startup_mark("Initial CSV + dropdowns fill")
            if self._init_warning:
                self._set_status(to_unicode(self._init_warning), UITheme.STATUS_ERR)
        finally:
            self._is_loading = False

    def _refresh_from_data_manager(self, restore_state=False):
        prev_loading = self._is_loading
        self._is_loading = True
        try:
            self.search_ctrl.invalidate_index()
            self.lbl_base_path.Text = u"База: " + self.source_base_dir
            self.tooltip.SetToolTip(self.lbl_base_path, self.source_base_dir)

            fill_combo(self.cb_category, [])
            fill_combo(self.cb_standard, [])
            fill_combo(self.cb_size, [])
            fill_combo(self.cb_flange_pipe, [])
            fill_combo(self.cb_flange_pn, [])
            fill_combo(self.cb_flange_face, [])

            self.current_standards = []
            self.current_std_meta = None
            self.current_rows = []
            self.current_flange_pipes = []
            self.current_flange_pn_options = []
            self.current_flange_face_options = []
            self.current_flange_row = None
            self.fastener_kit_mode = False

            self.lbl_params_info.Text = u"Розміри: —"
            self._apply_mode_visibility(is_flange=False, is_fkit=False, has_len=False)
            self._set_build_enabled(False)

            if not self.dm.is_loaded:
                self._set_status(self.dm.status_message, UITheme.STATUS_ERR)
                self.pb_preview.Invalidate()
                return

            self._set_status(self._default_status_text)
            groups = list(self.dm.get_groups())
            if not groups:
                self._set_status(u"Каталог порожній.", UITheme.STATUS_ERR)
                self.pb_preview.Invalidate()
                return

            target_group = groups[0]
            if restore_state:
                saved_cat = to_unicode(self.saved_state.get("category", u"")).strip()
                saved_grp = to_unicode(self.saved_state.get("group", u"")).strip()
                if saved_cat == FASTENER_KIT_CATEGORY:
                    target_group = u"Кріплення" if u"Кріплення" in groups else groups[0]
                elif saved_cat:
                    inferred = self.dm.get_group_for_category(saved_cat)
                    if inferred in groups:
                        target_group = inferred
                elif saved_grp in groups:
                    target_group = saved_grp

            self.current_group = target_group
            self._rebuild_favorites_strip()
            self._rebuild_group_tabs(groups, target_group)
            self._load_group_categories(target_group, restore_state=restore_state)
            self.pb_preview.Invalidate()
        finally:
            self._is_loading = prev_loading

    def _load_group_categories(self, group_name, restore_state=False):
        self.current_group = to_unicode(group_name)
        self._style_group_buttons(self.current_group)

        cats = list(self.dm.get_categories(self.current_group))
        if self.current_group == u"Кріплення":
            cats.append(FASTENER_KIT_CATEGORY)

        fill_combo(self.cb_category, cats)
        if not cats:
            self._apply_mode_visibility(is_flange=False, is_fkit=False, has_len=False)
            self._set_build_enabled(False)
            return

        cat_idx = 0
        saved_cat = to_unicode(self.saved_state.get("category", u"")).strip()
        if restore_state and saved_cat in cats:
            cat_idx = cats.index(saved_cat)
        self.cb_category.SelectedIndex = cat_idx
        self._update_combo_tooltip(self.cb_category)
        self._load_category_standards(cats[cat_idx], restore_state=restore_state)

    def _load_category_standards(self, cat_name, restore_state=False):
        cat_u = to_unicode(cat_name).strip()
        if cat_u == FASTENER_KIT_CATEGORY:
            self.fastener_kit_mode = True
            self.current_standards = []
            self.current_std_meta = None
            self.current_rows = []
            self.current_flange_row = None
            self._apply_mode_visibility(is_flange=False, is_fkit=True, has_len=False)
            self.fkit_ctrl.sync(self.dm, self.saved_state, reload_sizes=True, restore_state=restore_state)
            self._update_params_label(-1)
            self._update_favorite_button()
            self.pb_preview.Invalidate()
            return

        self.fastener_kit_mode = False
        self.current_standards = self.dm.get_standards(cat_u)
        self.current_std_meta = None
        self.current_rows = []
        self.current_flange_row = None
        self._set_build_enabled(False)

        fill_combo(self.cb_standard, [to_unicode(s.get("name", s.get("id", u""))) for s in self.current_standards])
        fill_combo(self.cb_size, [])

        if self.current_standards:
            std_idx = 0
            saved_std = to_unicode(self.saved_state.get("standard_id", u""))
            if restore_state and saved_std:
                for i, s in enumerate(self.current_standards):
                    if to_unicode(s.get("id", u"")) == saved_std:
                        std_idx = i
                        break
            self.cb_standard.SelectedIndex = std_idx
            self._update_combo_tooltip(self.cb_standard)
            self._load_standard_sizes(std_idx, restore_state=restore_state)
        else:
            self._apply_mode_visibility(is_flange=False, is_fkit=False, has_len=False)
            self.lbl_params_info.Text = u"Розміри: —"
            self._update_favorite_button()

    def _load_standard_sizes(self, idx, restore_state=False):
        if idx < 0 or idx >= len(self.current_standards):
            return
        std_meta = self.current_standards[idx]
        self.current_std_meta = std_meta
        builder_key = str(std_meta.get("builder", ""))
        is_flange = (builder_key == "flange")
        has_len = bool(std_meta.get("has_length", False))

        self._apply_mode_visibility(
            is_flange=is_flange, is_fkit=False, has_len=has_len, builder_key=builder_key, std_meta=std_meta
        )

        if is_flange:
            pipes, err = self.dm.load_flange_lazy(std_meta)
            self.current_rows = []
            self.current_flange_pipes = []
            self.current_flange_pn_options = []
            self.current_flange_face_options = []
            self.current_flange_row = None
            fill_combo(self.cb_flange_pipe, [])
            fill_combo(self.cb_flange_pn, [])
            fill_combo(self.cb_flange_face, [])

            if err:
                self.lbl_params_info.Text = u"Розміри: —"
                self._set_status(err, UITheme.STATUS_ERR)
                self._set_build_enabled(False)
                self.pb_preview.Invalidate()
                return

            self.current_flange_pipes = pipes
            fill_combo(self.cb_flange_pipe, [fmt_decimal_text(p) for p in pipes])
            self._set_status(self._default_status_text)

            if pipes:
                pipe_idx = 0
                saved_pipe = to_unicode(self.saved_state.get("flange_pipe_label", u""))
                if restore_state and saved_pipe:
                    if saved_pipe in pipes:
                        pipe_idx = pipes.index(saved_pipe)
                    else:
                        saved_norm = fmt_decimal_text(saved_pipe)
                        for i, p in enumerate(pipes):
                            if fmt_decimal_text(p) == saved_norm:
                                pipe_idx = i
                                break
                self.cb_flange_pipe.SelectedIndex = pipe_idx
                self._update_combo_tooltip(self.cb_flange_pipe)
                self._load_flange_pns(pipes[pipe_idx], restore_state=restore_state)
            else:
                self.lbl_params_info.Text = u"Розміри: —"
                self._set_build_enabled(False)
            self.pb_preview.Invalidate()
            return

        # Звичайні одиночні вироби (кріплення, труби, відводи, переходи, трійники, заглушки, днища, прокат)
        rows, err = self.dm.load_standard_rows(std_meta)
        self.current_rows = rows
        self.current_flange_row = None

        if has_len:
            is_long = (builder_key in ROLLED_BUILDERS) or (builder_key == "round_pipe")
            self.num_length.Minimum = System.Decimal(3.0)
            self.num_length.Maximum = System.Decimal(20000.0 if is_long else 2500.0)
            if is_long:
                self.num_length.Increment = System.Decimal(50.0)
            elif builder_key in ("set_screw", "dowel_pin"):
                self.num_length.Increment = System.Decimal(1.0)
            else:
                self.num_length.Increment = System.Decimal(5.0)
            self.num_length.DecimalPlaces = 0 if is_long else 1
            target_len = self.saved_state.get("length") if restore_state else None
            if target_len is None:
                target_len = std_meta.get("default_length", 1000.0 if is_long else 80.0)
            set_num_safe(self.num_length, float(target_len))

        if err:
            fill_combo(self.cb_size, [])
            self.lbl_params_info.Text = u"Розміри: —"
            self._set_status(err, UITheme.STATUS_ERR)
            self._set_build_enabled(False)
            self.pb_preview.Invalidate()
            return

        sizes = [to_unicode(r["size"]) for r in self.current_rows]
        fill_combo(self.cb_size, [fmt_decimal_text(s) for s in sizes])
        self._set_status(self._default_status_text)

        if sizes:
            size_idx = 0
            saved_size = to_unicode(self.saved_state.get("size", u""))
            if restore_state and saved_size:
                if saved_size in sizes:
                    size_idx = sizes.index(saved_size)
                else:
                    saved_norm = fmt_decimal_text(saved_size)
                    for i, s in enumerate(sizes):
                        if fmt_decimal_text(s) == saved_norm:
                            size_idx = i
                            break
            self.cb_size.SelectedIndex = size_idx
            self._update_combo_tooltip(self.cb_size)
            sel_row = self.current_rows[size_idx]
            restored_same_std = (
                restore_state and to_unicode(self.saved_state.get("standard_id", u"")) == to_unicode(std_meta.get("id", u""))
            )
            if not (restored_same_std and self.saved_state.get("length") is not None):
                self._sync_part_length_default(std_meta, sel_row)
            self._sync_fitting_wall_defaults(builder_key, sel_row)
            if restored_same_std and to_unicode(sel_row.get(u"size", u"")) == saved_size:
                if self.saved_state.get("wall_t") is not None:
                    set_num_safe(self.num_wall_t, float(self.saved_state["wall_t"]))
                if self.saved_state.get("wall_t1") is not None:
                    set_num_safe(self.num_wall_t1, float(self.saved_state["wall_t1"]))
            self._update_params_label(size_idx)
            self._apply_wall_validation(True)
        else:
            self.lbl_params_info.Text = u"Розміри: —"
            self._set_build_enabled(False)
        self._update_lod_availability()
        self._update_favorite_button()
        self.pb_preview.Invalidate()

    def _load_flange_pns(self, pipe_label, restore_state=False):
        self.current_flange_pn_options = self.dm.get_flange_pn_options_lazy(self.current_std_meta, pipe_label)
        self.current_flange_face_options = []
        self.current_flange_row = None

        fill_combo(self.cb_flange_pn, [lbl for lbl, _ in self.current_flange_pn_options])
        fill_combo(self.cb_flange_face, [])

        if self.current_flange_pn_options:
            pn_idx = 0
            saved_pn = to_unicode(self.saved_state.get("flange_pn_label", u""))
            if restore_state and saved_pn:
                saved_norm = fmt_decimal_text(saved_pn)
                for i, (lbl, _) in enumerate(self.current_flange_pn_options):
                    if lbl == saved_pn or fmt_decimal_text(lbl) == saved_norm:
                        pn_idx = i
                        break
            self.cb_flange_pn.SelectedIndex = pn_idx
            self._update_combo_tooltip(self.cb_flange_pn)
            self._load_flange_faces(self.current_flange_pn_options[pn_idx][1], restore_state=restore_state)
        else:
            self.lbl_params_info.Text = u"Розміри: —"
            self._set_build_enabled(False)
            self._update_favorite_button()

    def _load_flange_faces(self, row, restore_state=False):
        self.current_flange_row = row
        self.current_flange_face_options = get_flange_face_options(row)
        fill_combo(self.cb_flange_face, [lbl for _, lbl in self.current_flange_face_options])

        if self.current_flange_face_options:
            face_ids = [fid for fid, _ in self.current_flange_face_options]
            face_idx = 1 if len(face_ids) > 1 and face_ids[1] == u"1" else 0
            saved_face = to_unicode(self.saved_state.get("flange_face", u"")).strip()
            if restore_state and saved_face in face_ids:
                face_idx = face_ids.index(saved_face)
            self.cb_flange_face.SelectedIndex = face_idx
            self._update_combo_tooltip(self.cb_flange_face)
            self._sync_flange_pipe_defaults(row)
            if self.flange_joint_mode:
                j_ok = self.joint_ctrl.sync(self.dm, row, face_ids[face_idx], reset_gasket=True)
                self._apply_wall_validation(j_ok)
            else:
                self._apply_wall_validation(True)
            self._update_params_label(-1)
        else:
            self.lbl_params_info.Text = u"Розміри: —"
            self._set_build_enabled(False)
        self._update_favorite_button()

    # ==========================================================================
    # ГЛОБАЛЬНИЙ ШВИДКИЙ ПОШУК (CTRL+F)
    # ==========================================================================
    def _on_form_keydown(self, sender, args):
        if args.Control and args.KeyCode == WinForms.Keys.F:
            self.search_ctrl.focus()
            args.Handled = True
            args.SuppressKeyPress = True
        elif args.Control and args.KeyCode == WinForms.Keys.T:
            if self.ui_style == "modern" and hasattr(self, "btn_table") and self.btn_table.Visible and self.btn_table.Enabled:
                self._on_open_table_click(sender, args)
                args.Handled = True
                args.SuppressKeyPress = True

    def _build_current_quick_entry(self):
        if not self.dm.is_loaded:
            return None
        if self.fastener_kit_mode:
            return {
                "kind": "fastener_kit",
                "group": u"Кріплення",
                "category": FASTENER_KIT_CATEGORY,
                "std_id": u"fastener-kit",
                "builder": "fastener_kit",
                "title": u"З'єднання кріпленням (без фланців)",
                "subtitle": u"Круговий масив болтів/шпильок, гайок і шайб",
            }
        std_idx = self.cb_standard.SelectedIndex
        if std_idx < 0 or std_idx >= len(self.current_standards):
            return None
        std_meta = self.current_standards[std_idx]
        std_id = to_unicode(std_meta.get("id", u""))
        bkey = str(std_meta.get("builder", ""))
        cat = to_unicode(self.cb_category.SelectedItem) if self.cb_category.SelectedIndex >= 0 else u""
        std_name = to_unicode(std_meta.get("name", std_id))
        std_short = std_name.split(u"—")[0].strip()

        if bkey == "flange":
            if self.current_flange_row is None:
                return None
            p_idx = self.cb_flange_pipe.SelectedIndex
            pn_idx = self.cb_flange_pn.SelectedIndex
            pipe_lbl = self.current_flange_pipes[p_idx] if 0 <= p_idx < len(self.current_flange_pipes) else u""
            pn_lbl = self.current_flange_pn_options[pn_idx][0] if 0 <= pn_idx < len(self.current_flange_pn_options) else u""
            face_id = self._current_flange_face_id()
            if not pipe_lbl or not pn_lbl:
                return None
            prefix = u"Фланцеве з'єднання" if self.flange_joint_mode else u"Фланець"
            return {
                "kind": "flange_pn",
                "group": self.current_group,
                "category": cat,
                "std_id": std_id,
                "builder": "flange",
                "pipe_label": pipe_lbl,
                "pn_label": pn_lbl,
                "face_id": face_id,
                "joint_mode": bool(self.flange_joint_mode),
                "title": u"{0} {1} — {2} ({3})".format(prefix, std_short, fmt_decimal_text(pipe_lbl), pn_lbl),
                "subtitle": u"{0} • Вик. {1}".format(std_name, face_id),
            }

        sz_idx = self.cb_size.SelectedIndex
        if sz_idx < 0 or sz_idx >= len(self.current_rows):
            return None
        row = self.current_rows[sz_idx]
        sz_val = to_unicode(row.get(u"size", u"")).strip()
        if not sz_val:
            return None
        entry = {
            "kind": "item",
            "group": self.current_group,
            "category": cat,
            "std_id": std_id,
            "builder": bkey,
            "size": sz_val,
            "title": u"{0} — {1}".format(std_short, fmt_decimal_text(sz_val)),
            "subtitle": std_name,
        }
        if bool(std_meta.get("has_length", False)):
            entry["length"] = float(self.num_length.Value)
        if self.num_wall_t.Visible:
            entry["wall_t"] = float(self.num_wall_t.Value)
        if self.num_wall_t1.Visible:
            entry["wall_t1"] = float(self.num_wall_t1.Value)
        if bkey in VARIANT_OPTIONS_BY_BUILDER:
            entry["variant"] = self._selected_variant_code()
        return entry

    def _update_favorite_button(self):
        if not hasattr(self, "btn_fav"):
            return
        entry = self._build_current_quick_entry()
        if entry is None:
            self.btn_fav.Enabled = False
            self.btn_fav.Text = u"☆"
            self.btn_fav.BackColor = UITheme.BTN_SEC_BG
            self.btn_fav.ForeColor = UITheme.TEXT_SECONDARY
            self.btn_fav.FlatAppearance.BorderColor = UITheme.BTN_SEC_BORDER
            self.btn_fav.FlatAppearance.MouseOverBackColor = UITheme.BTN_SEC_HOVER
            self.tooltip.SetToolTip(self.btn_fav, u"Додати в Обрані")
            return
        self.btn_fav.Enabled = True
        key = make_quick_item_key(entry)
        starred = is_favorite_item(self._favorite_items, key)
        if starred:
            self.btn_fav.Text = u"★"
            if UITheme.CURRENT_THEME == "dark" and self.ui_style == "modern":
                self.btn_fav.ForeColor = UITheme.FAV_STAR
                self.btn_fav.BackColor = Drawing.Color.FromArgb(66, 48, 16)
                self.btn_fav.FlatAppearance.BorderColor = Drawing.Color.FromArgb(146, 100, 24)
                self.btn_fav.FlatAppearance.MouseOverBackColor = Drawing.Color.FromArgb(84, 61, 20)
            else:
                self.btn_fav.ForeColor = Drawing.Color.FromArgb(204, 122, 0)
                self.btn_fav.BackColor = Drawing.Color.FromArgb(255, 248, 225)
                self.btn_fav.FlatAppearance.BorderColor = Drawing.Color.FromArgb(230, 184, 76)
                self.btn_fav.FlatAppearance.MouseOverBackColor = Drawing.Color.FromArgb(255, 240, 200)
            self.tooltip.SetToolTip(self.btn_fav, u"Прибрати з Обраних (Ctrl+F)")
        else:
            self.btn_fav.Text = u"☆"
            self.btn_fav.ForeColor = UITheme.TEXT_SECONDARY
            self.btn_fav.BackColor = UITheme.BTN_SEC_BG
            self.btn_fav.FlatAppearance.BorderColor = UITheme.BTN_SEC_BORDER
            self.btn_fav.FlatAppearance.MouseOverBackColor = UITheme.BTN_SEC_HOVER
            self.tooltip.SetToolTip(self.btn_fav, u"Додати в Обрані (Ctrl+F)")

    def _on_fav_click(self, sender, args):
        entry = self._build_current_quick_entry()
        if entry is None:
            return
        was_empty = (len(self._favorite_items) == 0)
        self._favorite_items, added = toggle_favorite_item(self._favorite_items, entry)
        is_empty = (len(self._favorite_items) == 0)
        self._update_favorite_button()
        self._rebuild_favorites_strip()
        if self.ui_style == "modern" and (was_empty != is_empty):
            cs = self.form.ClientSize
            cs_w = int(cs.Width) if hasattr(cs, "Width") else int(cs[0])
            cs_h = int(cs.Height) if hasattr(cs, "Height") else int(cs[1])
            cw = self._custom_client_w if self._custom_client_w >= self._sx(868) else cs_w
            ch = self._custom_client_h if self._custom_client_h >= self._sy(500) else cs_h
            self._layout_window(cw, ch, set_client_size=False)
        self._save_current_state()
        if added:
            self._set_status(u"Додано в Обрані: " + entry["title"], UITheme.STATUS_OK)
        else:
            self._set_status(u"Прибрано з Обраних: " + entry["title"], UITheme.STATUS_INFO)

    def _record_recent_current(self):
        entry = self._build_current_quick_entry()
        if entry is None:
            return
        self._recent_items = push_recent_item(self._recent_items, entry)
        self._save_current_state()

    def _get_empty_search_suggestions(self):
        return build_empty_search_suggestions(self._favorite_items, self._recent_items, dm=self.dm)

    def _get_search_context(self):
        std_id = u""
        if (not self.fastener_kit_mode) and self.current_std_meta:
            std_id = to_unicode(self.current_std_meta.get("id", u""))
        cat = to_unicode(self.cb_category.SelectedItem) if self.cb_category.SelectedIndex >= 0 else u""
        return {"std_id": std_id, "category": cat, "group": self.current_group}

    def _apply_search_result(self, entry):
        """Миттєво переводить форму до знайденого розділу, категорії, стандарту й типорозміру."""
        self.search_ctrl.hide_popup()
        self._is_loading = True
        try:
            grp = to_unicode(entry.get("group", u""))
            cat = to_unicode(entry.get("category", u""))
            std_id = to_unicode(entry.get("std_id", u""))
            kind = entry.get("kind", "")

            if grp and grp != self.current_group:
                self._load_group_categories(grp, restore_state=False)

            cat_idx = -1
            for i in range(self.cb_category.Items.Count):
                if to_unicode(self.cb_category.Items[i]) == cat:
                    cat_idx = i
                    break
            if cat_idx >= 0:
                if self.cb_category.SelectedIndex != cat_idx or (cat == FASTENER_KIT_CATEGORY and not self.fastener_kit_mode):
                    self.cb_category.SelectedIndex = cat_idx
                    self._update_combo_tooltip(self.cb_category)
                    self._load_category_standards(cat, restore_state=False)

            if kind != "fastener_kit":
                std_idx = -1
                for i, s in enumerate(self.current_standards):
                    if to_unicode(s.get("id", u"")) == std_id:
                        std_idx = i
                        break
                if std_idx >= 0:
                    if entry.get("builder") == "flange":
                        want_joint = bool(entry.get("joint_mode", False))
                        if self.flange_joint_mode != want_joint:
                            self.flange_joint_mode = want_joint
                            self._update_flange_mode_buttons()

                    self.cb_standard.SelectedIndex = std_idx
                    self._update_combo_tooltip(self.cb_standard)
                    self._load_standard_sizes(std_idx, restore_state=False)

                    if kind == "item" and entry.get("size"):
                        target_sz = to_unicode(entry["size"])
                        std_meta_sel = self.current_standards[std_idx]
                        for i, r in enumerate(self.current_rows):
                            if to_unicode(r.get(u"size", u"")) == target_sz:
                                self.cb_size.SelectedIndex = i
                                self._update_combo_tooltip(self.cb_size)
                                self._sync_part_length_default(std_meta_sel, r)
                                self._sync_fitting_wall_defaults(entry.get("builder", ""), r)
                                if entry.get("length") is not None:
                                    set_num_safe(self.num_length, float(entry["length"]))
                                if entry.get("wall_t") is not None:
                                    set_num_safe(self.num_wall_t, float(entry["wall_t"]))
                                if entry.get("wall_t1") is not None:
                                    set_num_safe(self.num_wall_t1, float(entry["wall_t1"]))
                                if entry.get("variant") and self._current_variant_items:
                                    var_u = to_unicode(entry["variant"]).strip()
                                    for vi, (vcode, _) in enumerate(self._current_variant_items):
                                        if vcode == var_u:
                                            self.cb_variant.SelectedIndex = vi
                                            break
                                self._update_params_label(i)
                                self._apply_wall_validation(True)
                                break

                    elif kind in ("flange_pipe", "flange_pn") and entry.get("pipe_label"):
                        target_pipe = to_unicode(entry["pipe_label"])
                        if target_pipe in self.current_flange_pipes:
                            p_idx = self.current_flange_pipes.index(target_pipe)
                            self.cb_flange_pipe.SelectedIndex = p_idx
                            self._update_combo_tooltip(self.cb_flange_pipe)
                            self._load_flange_pns(target_pipe, restore_state=False)

                            target_pn = to_unicode(entry.get("pn_label", u""))
                            if target_pn:
                                for i, (pn_lbl, pn_row) in enumerate(self.current_flange_pn_options):
                                    if pn_lbl == target_pn:
                                        self.cb_flange_pn.SelectedIndex = i
                                        self._update_combo_tooltip(self.cb_flange_pn)
                                        self._load_flange_faces(pn_row, restore_state=False)
                                        target_face = to_unicode(entry.get("face_id", u"")).strip()
                                        if target_face and self.current_flange_face_options:
                                            for fi, (fid, _) in enumerate(self.current_flange_face_options):
                                                if fid == target_face:
                                                    self.cb_flange_face.SelectedIndex = fi
                                                    self._update_combo_tooltip(self.cb_flange_face)
                                                    if self.flange_joint_mode:
                                                        j_ok = self.joint_ctrl.sync(self.dm, pn_row, target_face, reset_gasket=True)
                                                        self._apply_wall_validation(j_ok)
                                                    self._update_params_label(-1)
                                                    break
                                        break

            self._update_favorite_button()
            self.pb_preview.Invalidate()
            self._set_status(u"Перехід: " + entry["title"], UITheme.STATUS_INFO)
        finally:
            self._is_loading = False

        self.search_ctrl.complete_selection()

    # ==========================================================================
    # ОБРОБНИКИ ПОДІЙ UI
    # ==========================================================================
    def _on_group_btn_click(self, sender, args):
        if self._is_loading:
            return
        grp = to_unicode(sender.Tag)
        if grp == self.current_group:
            return
        self._is_loading = True
        try:
            self._load_group_categories(grp, restore_state=False)
            self.pb_preview.Invalidate()
        finally:
            self._is_loading = False

    def _on_lod_fea_click(self, sender, args):
        if not self._lod_supported:
            return
        if self.lod != "FEA":
            self.lod = "FEA"
            self._update_lod_buttons()
            self.pb_preview.Invalidate()

    def _on_lod_full_click(self, sender, args):
        if not self._lod_supported:
            return
        if self.lod != "FULL":
            self.lod = "FULL"
            self._update_lod_buttons()
            self.pb_preview.Invalidate()

    def _on_flange_single_click(self, sender, args):
        if self.flange_joint_mode:
            self.flange_joint_mode = False
            self._update_flange_mode_buttons()
            self._apply_mode_visibility(is_flange=True, is_fkit=False, has_len=False, builder_key="flange")
            self._apply_wall_validation(self.current_flange_row is not None)
            self._update_params_label(-1)
            self._update_favorite_button()
            self.pb_preview.Invalidate()

    def _on_flange_joint_click(self, sender, args):
        if not self.flange_joint_mode:
            self.flange_joint_mode = True
            self._update_flange_mode_buttons()
            self._apply_mode_visibility(is_flange=True, is_fkit=False, has_len=False, builder_key="flange")
            j_ok = self.joint_ctrl.sync(self.dm, self.current_flange_row, self._current_flange_face_id(), reset_gasket=True)
            self._apply_wall_validation(j_ok)
            self._update_params_label(-1)
            self._update_favorite_button()
            self.pb_preview.Invalidate()

    def _on_length_changed(self, sender, args):
        if not self._is_loading:
            self._update_lod_availability()
            self._update_params_label(self.cb_size.SelectedIndex)
            self._apply_wall_validation(self.cb_size.SelectedIndex >= 0)
            self.pb_preview.Invalidate()

    def _on_category_changed(self, sender, args):
        if self._is_loading:
            return
        self._is_loading = True
        try:
            self._update_combo_tooltip(self.cb_category)
            self._load_category_standards(self.cb_category.SelectedItem, restore_state=False)
        finally:
            self._is_loading = False

    def _on_standard_changed(self, sender, args):
        if self._is_loading:
            return
        self._is_loading = True
        try:
            self._update_combo_tooltip(self.cb_standard)
            self._load_standard_sizes(self.cb_standard.SelectedIndex, restore_state=False)
        finally:
            self._is_loading = False

    def _on_size_changed(self, sender, args):
        if not self._is_loading:
            self._update_combo_tooltip(self.cb_size)
            std_idx = self.cb_standard.SelectedIndex
            std_meta = self.current_standards[std_idx] if 0 <= std_idx < len(self.current_standards) else None
            bkey = str(std_meta.get("builder", "")) if std_meta is not None else ""
            sz_idx = self.cb_size.SelectedIndex
            if 0 <= sz_idx < len(self.current_rows):
                self._is_loading = True
                try:
                    self._sync_part_length_default(std_meta, self.current_rows[sz_idx])
                    if bkey in (
                        "round_pipe", "pipe_elbow", "concentric_reducer", "eccentric_reducer",
                        "pipe_tee", "elliptical_cap", "elliptical_head", "standalone_gasket",
                        "anchor_plate", "skirt_support",
                    ):
                        self._sync_fitting_wall_defaults(bkey, self.current_rows[sz_idx])
                finally:
                    self._is_loading = False
            self._update_lod_availability()
            self._update_params_label(sz_idx)
            self._apply_wall_validation(sz_idx >= 0)
            self._update_favorite_button()
            self.pb_preview.Invalidate()

    def _on_flange_pipe_stub_changed(self, sender, args):
        stub_on = bool(self.chk_fl_pipe.Checked)
        self.num_fl_pipe_s.Enabled = stub_on
        self.num_fl_pipe_l.Enabled = stub_on
        if not self._is_loading:
            base_ok = (
                self.joint_ctrl.sync(self.dm, self.current_flange_row, self._current_flange_face_id(), reset_gasket=False)
                if self.flange_joint_mode
                else (self.current_flange_row is not None)
            )
            self._apply_wall_validation(base_ok)
            self._update_params_label(-1)
            self.pb_preview.Invalidate()

    def _on_fitting_param_changed(self, sender, args):
        if not self._is_loading:
            std_idx = self.cb_standard.SelectedIndex
            if 0 <= std_idx < len(self.current_standards):
                bkey = str(self.current_standards[std_idx].get("builder", ""))
                if bkey in VARIANT_OPTIONS_BY_BUILDER:
                    self._builder_variants[bkey] = self._selected_variant_code()
                if bkey in AUX_CHECKBOX_BY_BUILDER:
                    self._builder_aux[bkey] = [bool(self.chk_aux1.Checked), bool(self.chk_aux2.Checked)]
            self._update_lod_availability()
            self._update_params_label(self.cb_size.SelectedIndex)
            self._apply_wall_validation(self.cb_size.SelectedIndex >= 0)
            self.pb_preview.Invalidate()

    def _on_flange_pipe_changed(self, sender, args):
        if self._is_loading:
            return
        self._is_loading = True
        try:
            self._update_combo_tooltip(self.cb_flange_pipe)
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
            self._update_combo_tooltip(self.cb_flange_pn)
            idx = self.cb_flange_pn.SelectedIndex
            if 0 <= idx < len(self.current_flange_pn_options):
                self._load_flange_faces(self.current_flange_pn_options[idx][1], restore_state=False)
            self.pb_preview.Invalidate()
        finally:
            self._is_loading = False

    def _on_flange_face_changed(self, sender, args):
        if self._is_loading:
            return
        self._update_combo_tooltip(self.cb_flange_face)
        if self.flange_joint_mode:
            j_ok = self.joint_ctrl.sync(self.dm, self.current_flange_row, self._current_flange_face_id(), reset_gasket=True)
            self._apply_wall_validation(j_ok)
        self._update_params_label(-1)
        self._update_lod_availability()
        self._update_favorite_button()
        self.pb_preview.Invalidate()

    def _on_joint_changed(self, reset_gasket=False):
        if self._is_loading or (not self.flange_joint_mode):
            return
        j_ok = self.joint_ctrl.sync(self.dm, self.current_flange_row, self._current_flange_face_id(), reset_gasket=reset_gasket)
        self._apply_wall_validation(j_ok)
        self._update_params_label(-1)
        self.pb_preview.Invalidate()

    def _on_fkit_changed(self, reload_sizes=False):
        if self._is_loading or (not self.fastener_kit_mode):
            return
        self.fkit_ctrl.sync(self.dm, self.saved_state, reload_sizes=reload_sizes, restore_state=False)
        self._update_params_label(-1)
        self.pb_preview.Invalidate()

    # ==========================================================================
    # ЗБЕРЕЖЕННЯ СТАНУ, ОНОВЛЕННЯ БАЗИ ТА ПОБУДОВА 3D
    # ==========================================================================
    def _iter_steppers(self):
        """Повертає всі екземпляри FlatStepper у формі та підконтролерах."""
        steppers = [
            getattr(self, "num_length", None),
            getattr(self, "num_wall_t", None),
            getattr(self, "num_wall_t1", None),
            getattr(self, "num_fl_pipe_s", None),
            getattr(self, "num_fl_pipe_l", None),
        ]
        if getattr(self, "joint_ctrl", None) is not None:
            steppers.extend([
                getattr(self.joint_ctrl, "num_g_din", None),
                getattr(self.joint_ctrl, "num_g_dout", None),
                getattr(self.joint_ctrl, "num_g_t", None),
                getattr(self.joint_ctrl, "num_fast_len", None),
            ])
        if getattr(self, "fkit_ctrl", None) is not None:
            steppers.extend([
                getattr(self.fkit_ctrl, "num_d1", None),
                getattr(self.fkit_ctrl, "num_n", None),
                getattr(self.fkit_ctrl, "num_h", None),
                getattr(self.fkit_ctrl, "num_len", None),
            ])
        return [st for st in steppers if st is not None]

    def _relayout_all_steppers(self):
        """Вирівнює кнопки [-] та [+] усіх FlatStepper після AutoScaleMode.Dpi."""
        for st in self._iter_steppers():
            if hasattr(st, "relayout"):
                try:
                    st.relayout()
                except Exception:
                    pass

    def _commit_all_steppers(self):
        """Фіксує ручне введення у всіх FlatStepper перед валідацією, збереженням чи побудовою."""
        for st in self._iter_steppers():
            if hasattr(st, "commit"):
                try:
                    st.commit()
                except Exception:
                    pass

    def _collect_state(self):
        self._commit_all_steppers()
        std_id = u""
        idx_s = self.cb_standard.SelectedIndex
        if (not self.fastener_kit_mode) and 0 <= idx_s < len(self.current_standards):
            std_id = to_unicode(self.current_standards[idx_s].get("id", u""))

        pipe_lbl = u""
        p_idx = self.cb_flange_pipe.SelectedIndex
        if 0 <= p_idx < len(self.current_flange_pipes):
            pipe_lbl = self.current_flange_pipes[p_idx]

        pn_lbl = u""
        pn_idx = self.cb_flange_pn.SelectedIndex
        if 0 <= pn_idx < len(self.current_flange_pn_options):
            pn_lbl = self.current_flange_pn_options[pn_idx][0]

        sz_val = u""
        sz_idx = self.cb_size.SelectedIndex
        if 0 <= sz_idx < len(self.current_rows):
            sz_val = to_unicode(self.current_rows[sz_idx].get(u"size", u""))

        state = {
            "base_dir": self.source_base_dir,
            "base_dir_user_selected": bool(self._base_dir_user_selected),
            "group": self.current_group,
            "category": to_unicode(self.cb_category.SelectedItem) if self.cb_category.SelectedIndex >= 0 else u"",
            "standard_id": std_id,
            "size": sz_val,
            "length": float(self.num_length.Value),
            "wall_t": float(self.num_wall_t.Value),
            "wall_t1": float(self.num_wall_t1.Value),
            "variant": self._selected_variant_code(),
            "aux_opt1": bool(self.chk_aux1.Checked),
            "aux_opt2": bool(self.chk_aux2.Checked),
            "builder_variants": dict(self._builder_variants),
            "builder_aux": dict(self._builder_aux),
            "lod": self.lod,
            "flange_pipe_label": pipe_lbl,
            "flange_pn_label": pn_lbl,
            "flange_face": self._current_flange_face_id(),
            "flange_joint_mode": bool(self.flange_joint_mode),
            "flange_has_pipe_stub": bool(self.chk_fl_pipe.Checked),
            "flange_pipe_wall": float(self.num_fl_pipe_s.Value),
            "flange_pipe_len": float(self.num_fl_pipe_l.Value),
            "elbow_angle": self._selected_elbow_angle(),
            "recent_items": list(self._recent_items),
            "favorite_items": list(self._favorite_items),
            "ui_style": self.ui_style,
            "theme": self.theme_name,
            "modeless_mode": bool(self.modeless_mode),
            "topmost_pinned": bool(self.topmost_pinned),
            "win_width": float(self._custom_client_w) if self._custom_client_w >= self._sx(868) else 0.0,
            "win_height": float(self._custom_client_h) if self._custom_client_h >= self._sy(500) else 0.0,
        }
        state.update(self.joint_ctrl.collect_state())
        state.update(self.fkit_ctrl.collect_state(self.saved_state))
        return state

    def _save_current_state(self):
        if self.dm.is_loaded:
            StateManager.save(self._collect_state())

    def _refresh_database_from_source(self, source_dir, user_selected=False):
        """Перечитує каталог і таблиці стандартів напряму з папки бази (без локального дискового кешу)."""
        if self._is_syncing or self._disposed:
            return
        self._is_syncing = True
        prev_cursor = self.form.Cursor
        prev_reload_en = getattr(self.btn_reload, "Enabled", True)
        prev_browse_en = getattr(self.btn_browse, "Enabled", True)
        prev_build_en = getattr(self.btn_build, "Enabled", True)
        sync_ok = False
        try:
            self.btn_reload.Enabled = False
            self.btn_browse.Enabled = False
            self.btn_build.Enabled = False
            self.form.Cursor = WinForms.Cursors.WaitCursor
            self._set_status(u"Оновлення бази...", UITheme.STATUS_INFO)
            WinForms.Application.DoEvents()
            if self._disposed:
                return

            src_u = to_unicode(source_dir).strip()
            src_data = IO.Path.Combine(src_u, u"data")
            src_cat = IO.Path.Combine(src_data, u"catalog.json")
            if not IO.Directory.Exists(src_data):
                raise IOError(u"Папка бази недоступна: " + src_data)
            if not IO.File.Exists(src_cat):
                raise IOError(u"У базі відсутній catalog.json: " + src_cat)

            parsed = json.loads(read_text_smart(src_cat))
            if not isinstance(parsed, dict) or "categories" not in parsed:
                raise ValueError(u"Некоректна структура catalog.json (відсутнє поле categories).")

            prev_base = self.source_base_dir
            prev_user_sel = self._base_dir_user_selected
            prev_status_def = self._default_status_text
            next_dm = DataManager(src_u)
            if not next_dm.is_loaded:
                raise IOError(next_dm.status_message)

            self.dm = next_dm
            self._is_local_mode = True
            self.source_base_dir = src_u
            if user_selected:
                self._base_dir_user_selected = True
            self._default_status_text = u"База активна: " + self.source_base_dir
            self.saved_state = self._collect_state()
            _update_session_dm_cache(self.dm, src_u)
            self._refresh_from_data_manager(restore_state=True)
            self._save_current_state()
            sync_ok = True
            self._set_status(u"Базу перечитано: " + src_u, UITheme.STATUS_OK)
        except Exception as ex:
            if not self._disposed:
                self._set_status(u"Помилка оновлення бази.", UITheme.STATUS_ERR)
            print(traceback.format_exc())
            if not self._disposed:
                self._show_msg_box(u"Не вдалося оновити базу:\n" + exc_to_unicode(ex), APP_TITLE)
        finally:
            self._is_syncing = False
            if not self._disposed:
                try:
                    self.btn_reload.Enabled = prev_reload_en
                    self.btn_browse.Enabled = prev_browse_en
                    if not sync_ok:
                        self.btn_build.Enabled = prev_build_en if self.dm.is_loaded else False
                    self.form.Cursor = prev_cursor
                except Exception:
                    pass

    def _on_browse_click(self, sender, args):
        dlg = WinForms.FolderBrowserDialog()
        try:
            dlg.Description = u"Оберіть кореневу папку бази стандартних виробів (яка містить папку data)"
            if IO.Directory.Exists(self.source_base_dir):
                dlg.SelectedPath = self.source_base_dir
            try:
                res = dlg.ShowDialog(self.form)
            except TypeError:
                res = dlg.ShowDialog()
            if res == WinForms.DialogResult.OK:
                self._refresh_database_from_source(dlg.SelectedPath, user_selected=True)
        finally:
            try:
                dlg.Dispose()
            except Exception:
                pass

    def _on_reload_click(self, sender, args):
        self._refresh_database_from_source(self.source_base_dir)

    def _on_build_click(self, sender, args):
        self._commit_all_steppers()
        if self._has_validation_err or (not getattr(self.btn_build, "Enabled", True)):
            return
        self._save_current_state()
        prev_cursor = self.form.Cursor
        try:
            self.form.Cursor = WinForms.Cursors.WaitCursor

            # Знімаємо snapshot усіх UI-контролів на UI-потоці ДО WriteBlock.ExecuteTask
            snap = {"kind": None, "lod": self.lod}
            if self.fastener_kit_mode:
                snap["kind"] = "fastener_kit"
                snap["fkit_opts"] = self.fkit_ctrl.snapshot_build_opts(self.lod)
            else:
                std_idx = self.cb_standard.SelectedIndex
                if std_idx < 0 or std_idx >= len(self.current_standards):
                    self._set_status(u"Оберіть стандарт.", UITheme.STATUS_ERR)
                    return
                std_meta = self.current_standards[std_idx]
                builder_key = str(std_meta.get("builder", ""))
                snap["std_meta"] = std_meta
                snap["builder_key"] = builder_key

                if builder_key == "flange":
                    row = self.current_flange_row
                    if row is None:
                        self._set_status(u"Оберіть типорозмір фланця.", UITheme.STATUS_ERR)
                        return
                    face_id = self._current_flange_face_id()
                    stub_opts = self._get_flange_pipe_stub_opts()
                    snap["row"] = row
                    snap["face_id"] = face_id
                    snap["stub_opts"] = stub_opts
                    if self.flange_joint_mode:
                        snap["kind"] = "flange_joint"
                        snap["joint_opts"] = self.joint_ctrl.snapshot_build_opts(
                            std_meta, face_id, self.lod, pipe_stub_opts=stub_opts
                        )
                    else:
                        snap["kind"] = "flange_single"
                else:
                    size_idx = self.cb_size.SelectedIndex
                    if size_idx < 0 or size_idx >= len(self.current_rows):
                        self._set_status(u"Оберіть типорозмір.", UITheme.STATUS_ERR)
                        return
                    if builder_key not in BUILDER_REGISTRY:
                        self._show_msg_box(
                            u"Будівельник '{0}' ще не реалізований.".format(to_unicode(builder_key)),
                            APP_TITLE
                        )
                        return
                    row = self.current_rows[size_idx]
                    variant_code = self._selected_variant_code()
                    length_val = resolve_effective_length(
                        builder_key, row, float(self.num_length.Value), variant_code
                    )
                    options = {
                        "length": length_val,
                        "lod": self.lod,
                        "use_d_eff": False,
                        "variant": variant_code,
                        "aux_opt1": bool(self.chk_aux1.Checked),
                        "aux_opt2": bool(self.chk_aux2.Checked),
                    }
                    if builder_key == "pipe_elbow":
                        options["angle_deg"] = self._selected_elbow_angle()
                        options["wall_t"] = float(self.num_wall_t.Value)
                    elif builder_key in ("round_pipe", "elliptical_cap", "elliptical_head", "standalone_gasket", "anchor_plate", "skirt_support"):
                        options["wall_t"] = float(self.num_wall_t.Value)
                    elif builder_key in ("concentric_reducer", "eccentric_reducer", "pipe_tee"):
                        options["wall_t"] = float(self.num_wall_t.Value)
                        options["wall_t1"] = float(self.num_wall_t1.Value)
                    snap["kind"] = "part"
                    snap["row"] = row
                    snap["options"] = options

            build_out = {"grp_name": None}

            def _do_build():
                kind = snap["kind"]
                if kind == "fastener_kit":
                    build_out["grp_name"] = self.fkit_ctrl.build_and_commit_from_opts(self.dm, snap["fkit_opts"])
                    return

                std_meta = snap["std_meta"]
                builder_key = snap["builder_key"]
                row = snap["row"]

                if kind == "flange_joint":
                    build_out["grp_name"] = self.joint_ctrl.build_and_commit_from_opts(
                        self.dm, std_meta, row, snap["joint_opts"]
                    )
                    return

                if kind == "flange_single":
                    sw = make_stopwatch()
                    stub_opts = snap["stub_opts"]
                    opts = {
                        "lod": snap["lod"],
                        "face": snap["face_id"],
                        "flange_type": to_unicode(std_meta.get("flange_type", u"flat")),
                        "has_pipe_stub": stub_opts["has_pipe_stub"],
                        "pipe_wall_t": stub_opts["pipe_wall_t"],
                        "pipe_length": stub_opts["pipe_length"],
                    }
                    built = BUILDER_REGISTRY["flange"](LocalFrame.world(), row, opts)
                    t_build = sw.ElapsedMilliseconds
                    sw.Restart()
                    grp_name = make_part_group_name("flange", std_meta, row, opts)
                    is_multi = (len(built) > 1)
                    commit_items = built if is_multi else ([(grp_name, built[0][1])] if built else [])
                    CAEHelper.commit_bodies(grp_name, commit_items, create_component=is_multi, create_ns=False, white_color=False)
                    print("[BUILD] Total: build={0} ms, commit+color={1} ms".format(t_build, sw.ElapsedMilliseconds))
                    build_out["grp_name"] = grp_name
                    return

                sw = make_stopwatch()
                options = snap["options"]
                lf_world = LocalFrame.world()
                built = BUILDER_REGISTRY[builder_key](lf_world, row, options)
                t_build = sw.ElapsedMilliseconds
                sw.Restart()

                grp_name = make_part_group_name(builder_key, std_meta, row, options)
                is_fastener = (builder_key in FASTENER_BUILDERS)
                is_multi = (len(built) > 1)
                commit_items = built if is_multi else ([(grp_name, built[0][1])] if built else [])
                pt_spec = build_standalone_pretension_spec(builder_key, lf_world, row, options, commit_items)
                dbs = CAEHelper.commit_bodies(
                    grp_name,
                    commit_items,
                    create_component=is_multi,
                    create_ns=False,
                    white_color=is_fastener,
                    pretension_spec=pt_spec,
                )
                if builder_key == "standalone_gasket" and dbs:
                    CAEHelper._set_color(dbs, Drawing.Color.FromArgb(95, 108, 124))
                print("[BUILD] Total: build={0} ms, commit+color={1} ms".format(t_build, sw.ElapsedMilliseconds))
                build_out["grp_name"] = grp_name

            if self.modeless_mode or self._need_write_block:
                _run_sc_write(_do_build)
            else:
                _do_build()

            if build_out["grp_name"] is not None:
                self._record_recent_current()
                self._set_status(u"Готово! Побудовано: {0}".format(build_out["grp_name"]), UITheme.STATUS_OK)
        except Exception as ex:
            self._set_status(u"Помилка побудови (див. консоль).", UITheme.STATUS_ERR)
            print("=== StandardParts_SC Error ===")
            print(traceback.format_exc())
            self._show_msg_box(u"Помилка побудови:\n" + exc_to_unicode(ex), APP_TITLE)
        finally:
            self.form.Cursor = prev_cursor

    def _on_form_closing(self, sender, args):
        self._save_current_state()

    def _on_close_click(self, sender, args):
        self.form.Close()


# ==============================================================================
# ТОЧКА ВХОДУ СЕСІЇ
# ==============================================================================
def run_app(default_base_dir=DEFAULT_BASE_DIR, local_base_dir=None, need_write_block=False):
    global _SESSION_DM, _SESSION_CACHE_DIR, _SESSION_DATA_SIG, _ACTIVE_MODELESS_FORM

    if _ACTIVE_MODELESS_FORM is not None:
        is_alive = False
        try:
            f_act = getattr(_ACTIVE_MODELESS_FORM, "form", None)
            if (
                f_act is not None
                and (not getattr(_ACTIVE_MODELESS_FORM, "_disposed", True))
                and (not getattr(f_act, "IsDisposed", False))
                and bool(getattr(f_act, "Visible", False))
            ):
                def _activate_existing():
                    try:
                        if getattr(f_act, "WindowState", None) == WinForms.FormWindowState.Minimized:
                            f_act.WindowState = WinForms.FormWindowState.Normal
                        if hasattr(f_act, "BringToFront"):
                            f_act.BringToFront()
                        if hasattr(f_act, "Activate"):
                            f_act.Activate()
                    except Exception:
                        pass

                if bool(getattr(f_act, "InvokeRequired", False)) and hasattr(f_act, "BeginInvoke") and hasattr(System, "Action"):
                    f_act.BeginInvoke(System.Action(_activate_existing))
                else:
                    _activate_existing()
                is_alive = True
                startup_mark("Re-activated existing modeless window")
        except Exception:
            is_alive = False
        if is_alive:
            return 0
        _ACTIVE_MODELESS_FORM = None

    saved_state = StateManager.load()
    startup_mark("State load")

    def _has_catalog_dir(base_p):
        if not base_p:
            return False
        try:
            return IO.File.Exists(IO.Path.Combine(IO.Path.Combine(to_unicode(base_p), u"data"), u"catalog.json"))
        except Exception:
            return False

    saved_dir = to_unicode(saved_state.get("base_dir", u"")).strip()
    user_selected = bool(saved_state.get("base_dir_user_selected", False))

    if user_selected and _has_catalog_dir(saved_dir):
        source_base = saved_dir
    elif local_base_dir and _has_catalog_dir(local_base_dir):
        source_base = to_unicode(local_base_dir)
    elif _has_catalog_dir(saved_dir):
        source_base = saved_dir
    elif _has_catalog_dir(default_base_dir):
        source_base = to_unicode(default_base_dir)
    else:
        source_base = to_unicode(local_base_dir or saved_dir or default_base_dir)

    active_data_base = source_base
    is_local_mode = True
    init_warning = None
    startup_mark("Direct database mode (no local disk cache)")

    cur_data_sig = _compute_data_signature(active_data_base)
    if (
        _SESSION_DM is not None
        and _SESSION_DM.is_loaded
        and _SESSION_CACHE_DIR == active_data_base
        and to_unicode(getattr(_SESSION_DM, "base_dir", u"")) == to_unicode(active_data_base)
        and cur_data_sig is not None
        and _SESSION_DATA_SIG == cur_data_sig
    ):
        dm = _SESSION_DM
        startup_mark("DataManager reused from RAM cache")
    else:
        dm = DataManager(active_data_base)
        _update_session_dm_cache(dm, active_data_base, data_sig=cur_data_sig)
        startup_mark("DataManager / catalog load")

    while True:
        cur_style = "classic" if saved_state.get("ui_style") == "classic" else "modern"
        want_modeless = bool(saved_state.get("modeless_mode", False)) and (cur_style == "modern")
        has_msg_loop = bool(getattr(WinForms.Application, "MessageLoop", False))
        host_ctrl = _get_host_ui_control()

        if want_modeless and (has_msg_loop or (host_ctrl is not None and hasattr(host_ctrl, "BeginInvoke") and hasattr(System, "Action"))):
            state_snapshot = dict(saved_state)

            def _open_modeless_on_ui():
                global _ACTIVE_MODELESS_FORM
                form = None
                try:
                    form = StandardPartsForm(
                        dm, source_base, state_snapshot, init_warning=init_warning,
                        is_local_mode=is_local_mode, need_write_block=True
                    )
                    _ACTIVE_MODELESS_FORM = form

                    def _on_modeless_closed(sender, args):
                        global _ACTIVE_MODELESS_FORM
                        reopen = False
                        next_state = None
                        try:
                            reopen = bool(getattr(form, "_reopen_requested", False))
                            if reopen:
                                if form.dm.is_loaded:
                                    next_state = form._collect_state()
                                else:
                                    next_state = dict(form.saved_state) if isinstance(form.saved_state, dict) else {}
                                    next_state["ui_style"] = form.ui_style
                                    next_state["modeless_mode"] = bool(form.modeless_mode)
                                    next_state["theme"] = form.theme
                                    next_state["topmost_pinned"] = bool(form.topmost_pinned)
                        finally:
                            if _ACTIVE_MODELESS_FORM is form:
                                _ACTIVE_MODELESS_FORM = None
                            form.dispose(dispose_form=False)
                        if reopen and next_state is not None:
                            StateManager.save(next_state)
                            h_re = _get_host_ui_control()
                            if h_re is not None and hasattr(h_re, "BeginInvoke") and hasattr(System, "Action"):
                                h_re.BeginInvoke(System.Action(
                                    lambda: run_app(
                                        default_base_dir=default_base_dir,
                                        local_base_dir=local_base_dir,
                                        need_write_block=True,
                                    )
                                ))
                            else:
                                run_app(
                                    default_base_dir=default_base_dir,
                                    local_base_dir=local_base_dir,
                                    need_write_block=True,
                                )

                    if hasattr(form.form, "FormClosed"):
                        form.form.FormClosed += _on_modeless_closed

                    owner_frm = _get_host_ui_control()
                    if owner_frm is not None and owner_frm is not form.form:
                        try:
                            form.form.Show(owner_frm)
                        except Exception:
                            form.form.TopMost = bool(form.topmost_pinned)
                            form.form.Show()
                    else:
                        try:
                            form.form.TopMost = bool(form.topmost_pinned)
                        except Exception:
                            pass
                        form.form.Show()
                except Exception as ex:
                    if _ACTIVE_MODELESS_FORM is form:
                        _ACTIVE_MODELESS_FORM = None
                    if form is not None:
                        try:
                            form.dispose()
                        except Exception:
                            pass
                    print("=== StandardParts_SC Modeless Error ===")
                    print(traceback.format_exc())
                    try:
                        WinForms.MessageBox.Show(u"Помилка відкриття вікна:\n" + exc_to_unicode(ex), APP_TITLE)
                    except Exception:
                        pass

            if has_msg_loop:
                _open_modeless_on_ui()
            else:
                host_ctrl.BeginInvoke(System.Action(_open_modeless_on_ui))
            return 0

        if want_modeless:
            # У фоновому потоці без WinForms MessageLoop і без host-форми Show() зависає — безпечно відкриваємо модально
            saved_state = dict(saved_state)
            saved_state["modeless_mode"] = False
            if init_warning is None:
                init_warning = u"Немодальний режим недоступний у цьому середовищі запуску — відкрито модально."

        form = StandardPartsForm(
            dm, source_base, saved_state, init_warning=init_warning,
            is_local_mode=is_local_mode, need_write_block=bool(need_write_block)
        )
        reopen_req = False
        try:
            res = form.show_dialog()
            reopen_req = bool(getattr(form, "_reopen_requested", False))
            if reopen_req:
                saved_state = form._collect_state()
        finally:
            form.dispose()
        if not reopen_req:
            return res
        need_write_block = bool(need_write_block)