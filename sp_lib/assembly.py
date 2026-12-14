# -*- coding: utf-8 -*-
"""
Інженерна логіка та 3D-будівельник фланцевого з'єднання (фланець + контрфланець +
прокладка + кріплення: болти/шпильки, гайки, шайби) за ГОСТ 12815-80 / 12820-80 / 12821-80,
а також автономного кругового кріплення без фланців (з розрізанням стержнів під Bolt Pretension).
"""

import math

from sp_lib.core import (
    to_unicode,
    fmt_num_ua,
    req_float,
    opt_float,
    req_int,
    get_parsed_faces,
    make_stopwatch,
)
from sp_lib.builders import (
    LocalFrame,
    GeoPrimitives,
    build_flange,
    build_flange_pipe_stub,
    build_flat_washer,
    build_spring_washer,
    build_hex_nut,
    build_hex_bolt,
    build_socket_cap_screw,
    build_stud,
)


# Парні ущільнювальні поверхні за ГОСТ 12815-80
FLANGE_MATING_FACE = {
    u"0": u"0",
    u"1": u"1",
    u"2": u"3",
    u"3": u"2",
    u"4": u"5",
    u"5": u"4",
    u"6": u"6",
    u"7": u"7",
    u"8": u"9",
    u"9": u"8",
}

FLANGE_FACE_SHORT = {
    u"0": u"Гладкий",
    u"1": u"З'єдн. виступ",
    u"2": u"Виступ",
    u"3": u"Западина",
    u"4": u"Шип",
    u"5": u"Паз",
    u"6": u"Лінза",
    u"7": u"Овальна",
    u"8": u"Шип (фторопл.)",
    u"9": u"Паз (фторопл.)",
}

# Стандартні табличні S та кроки різьби (резерв, якщо типорозмір відсутній у конкретному CSV)
_STD_HEX_S_BY_D = {
    3: 5.5, 4: 7.0, 5: 8.0, 6: 10.0, 8: 13.0, 10: 16.0, 12: 18.0, 14: 21.0,
    16: 24.0, 18: 27.0, 20: 30.0, 22: 34.0, 24: 36.0, 27: 41.0, 30: 46.0,
    33: 50.0, 36: 55.0, 39: 60.0, 42: 65.0, 45: 70.0, 48: 75.0, 52: 80.0,
    56: 85.0, 60: 90.0, 64: 95.0, 68: 100.0, 72: 105.0, 76: 110.0, 80: 115.0,
    90: 130.0, 100: 145.0, 110: 160.0, 125: 180.0, 140: 200.0, 160: 230.0,
}

_STD_PITCH_BY_D = {
    3: 0.5, 4: 0.7, 5: 0.8, 6: 1.0, 8: 1.25, 10: 1.5, 12: 1.75, 14: 2.0,
    16: 2.0, 18: 2.5, 20: 2.5, 22: 2.5, 24: 3.0, 27: 3.0, 30: 3.5, 33: 3.5,
    36: 4.0, 39: 4.0, 42: 4.5, 45: 4.5, 48: 5.0, 52: 5.0, 56: 5.5, 60: 5.5,
    64: 6.0, 68: 6.0, 72: 6.0, 76: 6.0, 80: 6.0, 90: 6.0, 100: 6.0,
}


def _fallback_hex_s(d_val):
    return float(_STD_HEX_S_BY_D.get(int(round(float(d_val))), round(float(d_val) * 1.5)))


def _fallback_pitch(d_val, flange_fine=False):
    d_f = float(d_val)
    if flange_fine and d_f >= 48.0:
        return 3.0 if d_f <= 52.0 else 4.0
    return float(_STD_PITCH_BY_D.get(int(round(d_f)), 3.0))


def _fmt(val):
    return fmt_num_ua(val)


def _fmt_id(val):
    """Форматування числа з крапкою для технічних імен тіл і компонентів у SpaceClaim."""
    f = float(val)
    if abs(f - round(f)) < 1e-4:
        return u"{0}".format(int(round(f)))
    return u"{0:.2f}".format(f).rstrip(u"0").rstrip(u".")


def get_mating_face(row, face_id):
    """
    Повертає кортеж (mate_face_id, error_msg) для обраного виконання першого фланця.
    Перевіряє наявність парного виконання в faces_json цього типорозміру.
    """
    f1 = to_unicode(face_id).strip()
    if f1 not in FLANGE_MATING_FACE:
        return (None, u"Невідоме виконання фланця: '{0}'.".format(f1))
    f2 = FLANGE_MATING_FACE[f1]
    if f2 == u"0":
        return (u"0", None)
    faces = get_parsed_faces(row)
    if f2 not in faces:
        return (
            None,
            u"Для типорозміру '{0}' у базі відсутнє парне виконання {1} ({2}).".format(
                to_unicode(row.get(u"size", u"?")), f2, FLANGE_FACE_SHORT.get(f2, f2)
            )
        )
    return (f2, None)


def _rtj_groove_insertion_depth(v7, r_in, r_out, t_val):
    """Глибина занурення прокладки овального/восьмикутного перерізу в трапецієподібну канавку 23°."""
    h3 = float(v7[u"h3"])
    e_top = float(v7[u"b2"])
    tan23 = math.tan(math.radians(23.0))
    half_w = 0.5 * max(0.2, float(r_out) - float(r_in))
    bev_z = min(h3, 0.5 * float(t_val))
    ins = bev_z + (0.5 * e_top - half_w) / max(1e-6, tan23)
    return min(h3, max(0.0, ins))


def _face_seating_z(row, face_id, has_gasket=True, g_spec=None, gasket_t=None, gasket_d_in=None, gasket_d_out=None):
    """
    Повертає локальну Z-координату опорної поверхні під прокладку (або контакту без прокладки)
    у системі координат фланця (Z = 0 — базова площина диска, +Z — у бік контрфланця).
    """
    f = to_unicode(face_id).strip()
    if f == u"0":
        return 0.0
    faces = get_parsed_faces(row)
    v = faces[f]
    if f == u"1":
        return float(v[u"h"])
    if f in (u"2", u"4", u"8"):
        return float(v[u"h1"])
    if f in (u"3", u"5", u"9"):
        return float(v[u"h"]) - float(v[u"h2"])
    if f == u"6":
        return float(v[u"h"])
    if f == u"7":
        if has_gasket:
            if g_spec is not None:
                t_g = (
                    float(gasket_t)
                    if (gasket_t is not None and float(gasket_t) > 0.0)
                    else float(g_spec.get("default_t", 12.0))
                )
                din_eff = float(gasket_d_in) if (gasket_d_in is not None and float(gasket_d_in) > 0.0) else float(g_spec["default_din"])
                dout_eff = float(gasket_d_out) if (gasket_d_out is not None and float(gasket_d_out) > 0.0) else float(g_spec["default_dout"])
                ins = _rtj_groove_insertion_depth(
                    v, 0.5 * din_eff, 0.5 * dout_eff, t_g
                )
                return float(v[u"h"]) - ins
            return float(v[u"h"]) - float(v[u"h3"])
        return float(v[u"h"])
    raise ValueError(u"Непідтримуване виконання фланця: " + f)


def get_gasket_spec(row, face_1, face_2):
    """
    Визначає тип прокладки, рекомендовані розміри за замовчуванням і жорсткі/м'які обмеження
    на діаметри та товщину для конкретної пари виконань (ГОСТ 12815-80 + ГОСТ 15180-86).
    """
    f1 = to_unicode(face_1).strip()
    f2 = to_unicode(face_2).strip()
    pair = tuple(sorted([f1, f2]))

    bore = req_float(row, u"bore")
    d_outer = req_float(row, u"D")
    d1_val = req_float(row, u"D1")
    d_hole = req_float(row, u"d")
    faces = get_parsed_faces(row)

    bolt_clear_max = max(bore + 2.0, d1_val - d_hole)

    spec = {
        "pair": pair,
        "shape": "flat",
        "hard_min_din": None,
        "hard_max_din": None,
        "hard_min_dout": None,
        "hard_max_dout": bolt_clear_max,
        "soft_min_din": bore,
        "soft_max_dout": None,
        "soft_min_din_seat": None,
        "min_thickness": 0.5,
        "soft_max_thickness": None,
        "default_din": bore,
        "default_dout": min(d_outer, bolt_clear_max - 2.0),
        "default_t": 3.0,
        "t_label": u"t (мм)",
        "constraint_desc": u"",
        "face_params": {},
    }

    if pair == (u"0", u"0"):
        def_dout = max(bore + 4.0, bolt_clear_max - 2.0)
        spec["default_din"] = bore
        spec["default_dout"] = round(def_dout, 1)
        spec["default_t"] = 3.0
        spec["constraint_desc"] = u"Вільна: d зовн ≤ {0} мм (до болтів)".format(_fmt(bolt_clear_max))

    elif pair == (u"1", u"1"):
        v1 = faces[u"1"]
        d2 = float(v1[u"D2"])
        spec["hard_max_din"] = d2
        spec["soft_max_dout"] = d2
        spec["default_din"] = bore
        spec["default_dout"] = round(min(d2, bolt_clear_max), 1)
        spec["default_t"] = 3.0
        spec["constraint_desc"] = u"Дзеркало Ø{0} мм; вільно до болтів (≤ {1} мм)".format(
            _fmt(d2), _fmt(bolt_clear_max)
        )

    elif pair == (u"2", u"3"):
        v2 = faces[u"2"]
        v3 = faces[u"3"]
        d4 = float(v2[u"D4"])
        d6 = float(v3[u"D6"])
        h2 = float(v3[u"h2"])
        spec["hard_max_din"] = d4
        spec["hard_max_dout"] = min(d6, bolt_clear_max)
        spec["soft_max_dout"] = d4
        spec["soft_max_thickness"] = h2
        spec["default_din"] = bore
        spec["default_dout"] = round(min(d4, d6), 1)
        spec["default_t"] = 3.0 if h2 >= 3.0 else round(max(1.5, h2), 1)
        spec["constraint_desc"] = u"Западина Ø{0} мм: d зовн ≤ {0} мм (d вн вільний)".format(_fmt(d6))

    elif pair in ((u"4", u"5"), (u"8", u"9")):
        f_tongue = u"4" if pair == (u"4", u"5") else u"8"
        f_groove = u"5" if pair == (u"4", u"5") else u"9"
        vt = faces[f_tongue]
        vg = faces[f_groove]
        d3 = float(vt[u"D3"])
        d4 = float(vt[u"D4"])
        d5 = float(vg[u"D5"])
        d6 = float(vg[u"D6"])
        h2 = float(vg[u"h2"])

        if d5 >= d6 - 1e-4:
            raise ValueError(u"Некоректні розміри паза в базі: D5={0} >= D6={1}.".format(d5, d6))

        inner_wall = d5 if d5 > bore + 1e-4 else None
        spec["hard_min_din"] = inner_wall
        spec["hard_max_dout"] = min(d6, bolt_clear_max)
        spec["soft_min_din"] = d3 if d3 > bore else bore
        spec["soft_max_dout"] = d4 if d4 < d6 else d6
        spec["soft_max_thickness"] = h2

        def_din = d3 if (d3 >= max(bore, d5) and d3 < d6) else max(bore, d5)
        def_dout = d4 if (d4 <= d6 and d4 > def_din) else d6
        spec["default_din"] = round(def_din, 1)
        spec["default_dout"] = round(def_dout, 1)
        spec["default_t"] = 3.0 if f_tongue == u"8" else 2.0
        if inner_wall is not None:
            spec["constraint_desc"] = u"Паз Ø{0}..Ø{1} мм (жорсткі межі з обох боків)".format(
                _fmt(d5), _fmt(d6)
            )
        else:
            spec["constraint_desc"] = u"Паз до Ø{0} мм (внутрішня стінка відкрита)".format(_fmt(d6))

    elif pair == (u"6", u"6"):
        v6 = faces[u"6"]
        d7 = float(v6[u"D7"])
        d2 = float(v6[u"D2"])
        spec["shape"] = "lens"
        spec["hard_max_din"] = d7
        spec["hard_min_dout"] = bore
        spec["soft_max_dout"] = d2
        spec["default_din"] = bore
        spec["default_dout"] = round(min(d7, bolt_clear_max), 1)
        spec["default_t"] = 4.0
        spec["t_label"] = u"Зазор (мм)"
        spec["face_params"] = {"D7": d7, "D2": d2}
        spec["constraint_desc"] = u"Лінза 20.0°: конус Ø{0}..Ø{1} мм (t = зазор між торцями)".format(
            _fmt(bore), _fmt(d7)
        )

    elif pair == (u"7", u"7"):
        v7 = faces[u"7"]
        d8 = float(v7[u"D8"])
        b2 = float(v7[u"b2"])
        h3 = float(v7[u"h3"])
        r_arc = float(v7[u"r"])
        g_min = d8 - b2
        g_max = d8 + b2
        spec["shape"] = "rtj"
        spec["hard_min_din"] = max(bore, g_min)
        spec["hard_max_dout"] = min(g_max, bolt_clear_max)
        spec["soft_min_din"] = spec["hard_min_din"]
        spec["min_thickness"] = round(2.0 * h3, 2)
        spec["default_din"] = round(spec["hard_min_din"], 1)
        spec["default_dout"] = round(spec["hard_max_dout"], 1)
        spec["default_t"] = round(2.0 * h3 + 3.0, 1)
        spec["t_label"] = u"H кільця"
        spec["face_params"] = {"D8": d8, "b2": b2, "h3": h3, "r": r_arc}
        spec["constraint_desc"] = u"Канавка Ø{0}..Ø{1} мм; висота H ≥ {2} мм".format(
            _fmt(spec["hard_min_din"]), _fmt(spec["hard_max_dout"]), _fmt(2.0 * h3)
        )

    return spec


def validate_gasket(spec, d_in, d_out, thickness):
    """
    Перевіряє, чи входить прокладка в паз/западину та чи не порушує геометричні обмеження.
    Повертає словник: {"ok": bool, "level": "ok"|"warn"|"err", "errors": [...], "warnings": [...], "message": u"..."}.
    """
    errors = []
    warnings = []

    d_in = float(d_in)
    d_out = float(d_out)
    t_val = float(thickness)

    if d_in <= 0.0:
        errors.append(u"d вн має бути > 0. Задайте d вн ≥ {0} мм.".format(_fmt(spec["default_din"])))
    if d_out <= d_in + 0.5:
        errors.append(u"d зовн ({0}) ≤ d вн ({1}). Задайте d зовн ≥ {2} мм або «Скинути (Авто)».".format(
            _fmt(d_out), _fmt(d_in), _fmt(d_in + 2.0)
        ))

    if t_val < spec["min_thickness"] - 1e-4:
        if spec["shape"] == "rtj":
            errors.append(u"Висота кільця H={0} < 2·h₃={1} мм. Збільште H ≥ {1} мм (рек. {2} мм).".format(
                _fmt(t_val), _fmt(spec["min_thickness"]), _fmt(spec["default_t"])
            ))
        else:
            errors.append(u"Товщина t={0} замала. Задайте t ≥ {1} мм (рек. {2} мм).".format(
                _fmt(t_val), _fmt(spec["min_thickness"]), _fmt(spec["default_t"])
            ))

    if spec["hard_min_din"] is not None and d_in < spec["hard_min_din"] - 1e-4:
        errors.append(u"Не входить у паз: d вн ({0}) < {1} мм. Збільште d вн ≥ {1} мм.".format(
            _fmt(d_in), _fmt(spec["hard_min_din"])
        ))

    if spec["hard_max_dout"] is not None and d_out > spec["hard_max_dout"] + 1e-4:
        if spec["pair"] in ((u"2", u"3"),):
            errors.append(u"Не входить у западину: d зовн ({0}) > D₆ ({1} мм). Зменште d зовн ≤ {1} мм.".format(
                _fmt(d_out), _fmt(spec["hard_max_dout"])
            ))
        elif spec["pair"] in ((u"4", u"5"), (u"8", u"9"), (u"7", u"7")):
            errors.append(u"Не входить у паз: d зовн ({0}) > {1} мм. Зменште d зовн ≤ {1} мм.".format(
                _fmt(d_out), _fmt(spec["hard_max_dout"])
            ))
        else:
            errors.append(u"Зачіпає болти: d зовн ({0}) > D₁−d ({1} мм). Зменште d зовн ≤ {1} мм.".format(
                _fmt(d_out), _fmt(spec["hard_max_dout"])
            ))

    if spec["hard_max_din"] is not None and d_in >= spec["hard_max_din"] - 1e-4:
        errors.append(u"Не спирається на дзеркало (d вн ≥ {0} мм). Зменште d вн < {0} мм.".format(
            _fmt(spec["hard_max_din"])
        ))

    if spec["hard_min_dout"] is not None and d_out <= spec["hard_min_dout"] + 1e-4:
        errors.append(u"d зовн ({0}) не перекриває отвір ({1} мм). Збільште d зовн > {1} мм.".format(
            _fmt(d_out), _fmt(spec["hard_min_dout"])
        ))

    if not errors:
        if spec["soft_min_din"] is not None and d_in < spec["soft_min_din"] - 1e-4:
            if spec["pair"] in ((u"4", u"5"), (u"8", u"9")):
                warnings.append(u"d вн ({0}) < ширини шипа D₃ ({1} мм). Рекомендовано d вн ≥ {1} мм.".format(
                    _fmt(d_in), _fmt(spec["soft_min_din"])
                ))
            else:
                warnings.append(u"d вн ({0}) виступає у прохід ({1} мм). Рекомендовано d вн ≥ {1} мм.".format(
                    _fmt(d_in), _fmt(spec["soft_min_din"])
                ))

        if spec["soft_max_dout"] is not None and d_out > spec["soft_max_dout"] + 1e-4:
            warnings.append(u"d зовн ({0}) ширший за дзеркало ({1} мм). Рекомендовано d зовн ≤ {1} мм.".format(
                _fmt(d_out), _fmt(spec["soft_max_dout"])
            ))

        if spec["soft_max_thickness"] is not None and t_val > spec["soft_max_thickness"] + 1e-4:
            warnings.append(u"Товщина t ({0}) > глибини паза h₂ ({1} мм). Рекомендовано t ≤ {1} мм.".format(
                _fmt(t_val), _fmt(spec["soft_max_thickness"])
            ))

    if errors:
        return {
            "ok": False,
            "level": "err",
            "errors": errors,
            "warnings": warnings,
            "message": u"✖ " + errors[0],
        }
    if warnings:
        return {
            "ok": True,
            "level": "warn",
            "errors": [],
            "warnings": warnings,
            "message": u"⚠ " + warnings[0],
        }
    return {
        "ok": True,
        "level": "ok",
        "errors": [],
        "warnings": [],
        "message": u"✓ " + spec["constraint_desc"],
    }


def compute_joint_stackup(row, face_1, face_2, has_gasket, gasket_t, gasket_d_in=None, gasket_d_out=None):
    """
    Обчислює точні Z-координати обох фланців, прокладки та затискної товщини H_clamp.
    Z = 0 знаходиться рівно посередині прокладки (або на площині стику без прокладки).
    """
    b_val = req_float(row, u"b")
    h4_val = opt_float(row, u"h4", 0.0, allow_zero=True)
    f1 = to_unicode(face_1).strip()
    f2 = to_unicode(face_2).strip()
    t_eff = float(gasket_t) if has_gasket else 0.0

    g_spec = get_gasket_spec(row, f1, f2) if (has_gasket and (f1 == u"7" or f2 == u"7")) else None
    z1_seat = _face_seating_z(
        row, f1, has_gasket=has_gasket, g_spec=g_spec, gasket_t=t_eff,
        gasket_d_in=gasket_d_in, gasket_d_out=gasket_d_out,
    )
    z2_seat = _face_seating_z(
        row, f2, has_gasket=has_gasket, g_spec=g_spec, gasket_t=t_eff,
        gasket_d_in=gasket_d_in, gasket_d_out=gasket_d_out,
    )

    z_base_1 = -0.5 * t_eff - z1_seat
    z_base_2 = +0.5 * t_eff + z2_seat

    z_back_1 = z_base_1 - b_val
    z_back_2 = z_base_2 + b_val
    clamp_len = z_back_2 - z_back_1

    ext_1 = z_base_1 - (h4_val if h4_val > 0.0 else b_val)
    ext_2 = z_base_2 + (h4_val if h4_val > 0.0 else b_val)

    faces = get_parsed_faces(row)
    rim_gap = t_eff
    pair = tuple(sorted([f1, f2]))
    if pair in ((u"2", u"3"), (u"4", u"5"), (u"8", u"9")):
        f_m = pair[0]
        f_f = pair[1]
        h1_v = float(faces[f_m][u"h1"])
        h2_v = float(faces[f_f][u"h2"])
        rim_gap = t_eff + (h1_v - h2_v)
    elif pair == (u"7", u"7") and has_gasket:
        if g_spec is not None:
            din_eff = float(gasket_d_in) if (gasket_d_in is not None and float(gasket_d_in) > 0.0) else float(g_spec["default_din"])
            dout_eff = float(gasket_d_out) if (gasket_d_out is not None and float(gasket_d_out) > 0.0) else float(g_spec["default_dout"])
            ins_v = _rtj_groove_insertion_depth(
                faces[u"7"],
                0.5 * din_eff,
                0.5 * dout_eff,
                t_eff,
            )
        else:
            ins_v = float(faces[u"7"][u"h3"])
        rim_gap = max(0.0, t_eff - 2.0 * ins_v)

    return {
        "face_1": f1,
        "face_2": f2,
        "b": b_val,
        "h4": h4_val,
        "z_base_1": z_base_1,
        "z_base_2": z_base_2,
        "z_back_1": z_back_1,
        "z_back_2": z_back_2,
        "z_ext_1": ext_1,
        "z_ext_2": ext_2,
        "z_gasket_0": -0.5 * t_eff,
        "z_gasket_1": +0.5 * t_eff,
        "t_eff": t_eff,
        "clamp_len": clamp_len,
        "rim_gap": rim_gap,
    }


def _find_standard_row(dm, std_ids, target_size):
    """Шукає рядок типорозміру (наприклад 'M27') у пріоритетному списку стандартів DataManager."""
    if dm is None or not dm.is_loaded:
        return (None, None)
    target_u = to_unicode(target_size).strip().upper()

    by_id = {}
    for cat in dm.catalog.get("categories", []):
        for s in cat.get("standards", []):
            by_id[to_unicode(s.get("id", u""))] = s

    for sid in std_ids:
        meta = by_id.get(to_unicode(sid))
        if not meta:
            continue
        rows, err = dm.load_standard_rows(meta)
        if err or not rows:
            continue
        for r in rows:
            if to_unicode(r.get(u"size", u"")).strip().upper() == target_u:
                return (r, meta)
    return (None, None)


def resolve_fastener_rows(dm, bolt_d_mm, fastener_type, has_washers):
    """
    Підбирає з каталогу DataManager точні табличні рядки для шпильки/болта, гайки та шайби
    під заданий діаметр різьби фланця (bolt_d_mm). Якщо якогось розміру немає в CSV —
    синтезує геометрично коректний резервний рядок із попередженням.
    """
    d_val = float(bolt_d_mm)
    size_lbl = u"M" + _fmt(d_val)
    ftype = to_unicode(fastener_type).strip().lower()

    if ftype == u"none":
        return {
            "type": u"none",
            "size": size_lbl,
            "d": d_val,
            "main_row": None,
            "main_std": None,
            "nut_row": None,
            "nut_std": None,
            "washer_row": None,
            "washer_std": None,
            "warnings": [],
        }

    warnings = []
    if ftype == u"bolt":
        main_row, main_std = _find_standard_row(
            dm, [u"gost-7798-70", u"gost-10602-94", u"gost-7805-70", u"gost-iso-4014-2013", u"gost-iso-4017-2013"], size_lbl
        )
        nut_row, nut_std = _find_standard_row(
            dm, [u"gost-5915-70", u"gost-10605-94", u"gost-9064-75-type-a", u"gost-iso-4032-2014"], size_lbl
        )
        washer_priorities = [u"gost-11371-78-a", u"gost-9065-75", u"gost-11371-78-c"]
    else:
        ftype = u"stud"
        main_row, main_std = _find_standard_row(dm, [u"gost-9066-75"], size_lbl)
        nut_row, nut_std = _find_standard_row(
            dm, [u"gost-9064-75-type-a", u"gost-5915-70", u"gost-10605-94", u"gost-iso-4032-2014"], size_lbl
        )
        washer_priorities = [u"gost-9065-75", u"gost-11371-78-a", u"gost-11371-78-c"]

    if main_row is None:
        p_def = _fallback_pitch(d_val, flange_fine=(ftype == u"stud"))
        if ftype == u"bolt":
            main_row = {
                u"size": size_lbl,
                u"d": _fmt(d_val),
                u"s": _fmt(_fallback_hex_s(d_val)),
                u"k": _fmt(round(d_val * 0.65, 1)),
                u"pitch": _fmt(p_def),
            }
            warnings.append(u"Болт {0} відсутній у CSV — використано стандартні розрахункові розміри.".format(size_lbl))
        else:
            main_row = {u"size": size_lbl, u"d": _fmt(d_val), u"pitch": _fmt(p_def)}
            warnings.append(u"Шпилька {0} відсутня в ГОСТ 9066-75 — використано розрахунковий крок P={1} мм.".format(
                size_lbl, _fmt(p_def)
            ))

    if nut_row is None:
        p_def = _fallback_pitch(d_val, flange_fine=(ftype == u"stud"))
        nut_row = {
            u"size": size_lbl,
            u"d": _fmt(d_val),
            u"s": _fmt(_fallback_hex_s(d_val)),
            u"m": _fmt(round(d_val * (1.0 if ftype == u"stud" else 0.8), 1)),
            u"pitch": _fmt(p_def),
        }
        warnings.append(u"Гайку {0} не знайдено в CSV — використано розрахункові розміри.".format(size_lbl))

    washer_row, washer_std = (None, None)
    if has_washers:
        washer_row, washer_std = _find_standard_row(dm, washer_priorities, size_lbl)
        if washer_row is None:
            washer_row = {
                u"size": size_lbl,
                u"d_in": _fmt(round(d_val + 1.0, 1)),
                u"d_out": _fmt(round(d_val * 1.85)),
                u"t": _fmt(max(2.0, round(d_val * 0.16, 1))),
                u"chamfer": u"0",
            }
            warnings.append(u"Шайбу {0} не знайдено в CSV — використано розрахункові розміри.".format(size_lbl))

    return {
        "type": ftype,
        "size": size_lbl,
        "d": d_val,
        "main_row": main_row,
        "main_std": main_std,
        "nut_row": nut_row,
        "nut_std": nut_std,
        "washer_row": washer_row,
        "washer_std": washer_std,
        "warnings": warnings,
    }


def compute_auto_fastener_length(clamp_len, fastener_type, nut_m, washer_t, bolt_d, pitch=0.0):
    """Розраховує стандартну довжину шпильки або болта з округленням вгору до кроку 5/10 мм."""
    ftype = to_unicode(fastener_type).strip().lower()
    if ftype == u"none":
        return 0.0
    p_ext = max(3.0, 2.5 * float(pitch)) if float(pitch) > 0.0 else max(3.0, 0.25 * float(bolt_d))

    if ftype == u"bolt":
        l_min = float(clamp_len) + 2.0 * float(washer_t) + float(nut_m) + p_ext
    else:
        l_min = float(clamp_len) + 2.0 * float(washer_t) + 2.0 * float(nut_m) + 2.0 * p_ext

    step = 5.0 if l_min <= 100.0 else 10.0
    return math.ceil(l_min / step) * step


def validate_fastener_length(length, clamp_len, fastener_type, nut_m, washer_t):
    """Перевіряє, чи вистачає довжини болта/шпильки для повного накручування гайок."""
    ftype = to_unicode(fastener_type).strip().lower()
    if ftype == u"none":
        return (True, None)
    l_val = float(length)
    if ftype == u"bolt":
        l_req = float(clamp_len) + 2.0 * float(washer_t) + float(nut_m)
    else:
        l_req = float(clamp_len) + 2.0 * float(washer_t) + 2.0 * float(nut_m)
    if l_val < l_req - 1e-4:
        l_min = math.ceil(l_req)
        return (
            False,
            u"Довжина L={0} замала для гайки. Збільште L ≥ {1} мм або увімкніть «Авто L».".format(
                _fmt(l_val), _fmt(l_min)
            )
        )
    return (True, None)


def compute_pretension_splits(ftype, z_rod_0, f_len, z_back_1, z_back_2,
                              t_w1, t_w2, has_nut1, has_nut2):
    """
    Обчислює локальні Z-координати розрізів циліндричної поверхні стержня (відносно z_rod_0)
    під Bolt Pretension в Ansys Mechanical — строго між опорними площинами закріплень:
    - для болта/гвинта: головка вже обмежує стержень на z=0, розріз виконується по опорній
      площині гайки 2 (z_back_2 + t_w2) або по торцю затиску (z_back_2), якщо гайки немає;
    - для шпильки: розрізи по опорній площині гайки 1 (z_back_1 - t_w1) та гайки 2 (z_back_2 + t_w2)
      (або по торцях затиску z_back_1 / z_back_2 за відсутності відповідної гайки).
    """
    ft = to_unicode(ftype).strip().lower()
    z0 = float(z_rod_0)
    length = float(f_len)
    z_b1 = float(z_back_1)
    z_b2 = float(z_back_2)
    tw1 = float(t_w1)
    tw2 = float(t_w2)

    raw_world_z = []
    if ft in (u"bolt", u"socket_screw"):
        raw_world_z.append((z_b2 + tw2) if has_nut2 else z_b2)
    else:
        raw_world_z.append((z_b1 - tw1) if has_nut1 else z_b1)
        raw_world_z.append((z_b2 + tw2) if has_nut2 else z_b2)

    local_splits = []
    for wz in raw_world_z:
        lz = wz - z0
        if 0.35 < lz < (length - 0.35):
            if not local_splits or abs(lz - local_splits[-1]) > 0.2:
                local_splits.append(round(lz, 5))
    return sorted(local_splits)


def build_gasket_body(lf, row, face_1, face_2, d_in, d_out, thickness, z_g0, z_g1, lod="FEA"):
    """
    Будує 3D-тіло прокладки (Mod.Body) залежно від пари виконань:
    - плоске кільце (вик. 0-0, 1-1, 2-3, 4-5, 8-9);
    - лінзова прокладка з конічними ущільнювальними фасками 20.0° (вик. 6-6);
    - металеве кільце RTJ зі скосами 23° під канавку (вик. 7-7).
    """
    r_in = 0.5 * float(d_in)
    r_out = 0.5 * float(d_out)
    t_val = float(z_g1) - float(z_g0)
    z_mid = 0.5 * (float(z_g0) + float(z_g1))
    pair = tuple(sorted([to_unicode(face_1).strip(), to_unicode(face_2).strip()]))

    if pair == (u"6", u"6"):
        bore = req_float(row, u"bore")
        v6 = get_parsed_faces(row)[u"6"]
        d7 = float(v6[u"D7"])
        r_bore = 0.5 * bore
        r_d7 = 0.5 * d7
        half_gap = 0.5 * t_val
        tan_a = math.tan(math.radians(20.0))

        def z_half(r_mm):
            if r_mm >= r_d7:
                return half_gap
            r_cl = max(r_bore, r_mm)
            return half_gap + (r_d7 - r_cl) * tan_a

        pts = [(r_in, z_mid - z_half(r_in))]
        if r_in < r_bore - 1e-4 and r_out > r_bore + 1e-4:
            pts.append((r_bore, z_mid - z_half(r_bore)))
        if r_in < r_d7 - 1e-4 and r_out > r_d7 + 1e-4:
            pts.append((r_d7, z_mid - half_gap))
        pts.append((r_out, z_mid - z_half(r_out)))
        pts.append((r_out, z_mid + z_half(r_out)))
        if r_in < r_d7 - 1e-4 and r_out > r_d7 + 1e-4:
            pts.append((r_d7, z_mid + half_gap))
        if r_in < r_bore - 1e-4 and r_out > r_bore + 1e-4:
            pts.append((r_bore, z_mid + z_half(r_bore)))
        pts.append((r_in, z_mid + z_half(r_in)))
        return GeoPrimitives.revolve_rz_profile(lf, pts)

    if pair == (u"7", u"7"):
        v7 = get_parsed_faces(row)[u"7"]
        h3 = float(v7[u"h3"])
        tan23 = math.tan(math.radians(23.0))
        half_w = 0.5 * (r_out - r_in)
        r_c = 0.5 * (r_in + r_out)
        bev_z = min(h3, 0.5 * t_val)
        bev_r = min(bev_z * tan23, max(0.0, half_w - 0.35))
        if bev_r > 0.08 and bev_z > 0.08:
            if (z_g1 - bev_z) - (z_g0 + bev_z) > 1e-4:
                pts = [
                    (r_c - half_w + bev_r, z_g0),
                    (r_c + half_w - bev_r, z_g0),
                    (r_out, z_g0 + bev_z),
                    (r_out, z_g1 - bev_z),
                    (r_c + half_w - bev_r, z_g1),
                    (r_c - half_w + bev_r, z_g1),
                    (r_in, z_g1 - bev_z),
                    (r_in, z_g0 + bev_z),
                ]
            else:
                pts = [
                    (r_c - half_w + bev_r, z_g0),
                    (r_c + half_w - bev_r, z_g0),
                    (r_out, z_mid),
                    (r_c + half_w - bev_r, z_g1),
                    (r_c - half_w + bev_r, z_g1),
                    (r_in, z_mid),
                ]
            return GeoPrimitives.revolve_rz_profile(lf, pts)
        return GeoPrimitives.hollow_cylinder(lf, r_in, r_out, z_g0, z_g1)

    return GeoPrimitives.hollow_cylinder(lf, r_in, r_out, z_g0, z_g1)


def build_flange_joint(lf, dm, row, options):
    """
    Будує повну 3D-збірку фланцевого з'єднання в пам'яті ядра (Mod.Body):
    - Фланець 1 (на -Z, вісь локальна +Z)
    - Контрфланець 2 (на +Z, вісь локальна -Z, парне виконання за ГОСТ 12815-80)
    - Опційні короткі патрубки з обох боків
    - Прокладка (опційно, з урахуванням профілю виконання)
    - Масив кріплення (шпильки/болти з розрізом стержня під Bolt Pretension, гайки, шайби).
    """
    sw = make_stopwatch()

    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    flange_type = to_unicode(opts.get("flange_type", u"flat")).strip().lower()
    face_1 = to_unicode(opts.get("face", u"1")).strip()

    face_2, mate_err = get_mating_face(row, face_1)
    if mate_err:
        raise ValueError(mate_err)

    has_gasket = bool(opts.get("has_gasket", True))
    g_spec = get_gasket_spec(row, face_1, face_2)
    g_din = float(opts.get("gasket_d_in", g_spec["default_din"]))
    g_dout = float(opts.get("gasket_d_out", g_spec["default_dout"]))
    g_t = float(opts.get("gasket_t", g_spec["default_t"]))

    if has_gasket:
        val_res = validate_gasket(g_spec, g_din, g_dout, g_t)
        if not val_res["ok"]:
            raise ValueError(u"Неприпустимі розміри прокладки:\n" + u"\n".join(val_res["errors"]))

    stack = compute_joint_stackup(row, face_1, face_2, has_gasket, g_t, gasket_d_in=g_din, gasket_d_out=g_dout)
    if stack["rim_gap"] < -1e-4:
        raise ValueError(u"Геометричне перекриття буртиків фланців (зазор {0:.2f} мм). Збільште товщину прокладки.".format(
            stack["rim_gap"]
        ))

    # --- 1. Фланець 1 та Контрфланець 2 ---
    lf_1 = LocalFrame(
        (lf.o[0] + stack["z_base_1"] * lf.z[0],
         lf.o[1] + stack["z_base_1"] * lf.z[1],
         lf.o[2] + stack["z_base_1"] * lf.z[2]),
        lf.z, lf.x
    )
    lf_2 = LocalFrame(
        (lf.o[0] + stack["z_base_2"] * lf.z[0],
         lf.o[1] + stack["z_base_2"] * lf.z[1],
         lf.o[2] + stack["z_base_2"] * lf.z[2]),
        (-lf.z[0], -lf.z[1], -lf.z[2]), lf.x
    )

    has_pipe_stub = bool(opts.get("has_pipe_stub", False))
    f1_body = build_flange(lf_1, row, {
        "lod": lod, "face": face_1, "flange_type": flange_type, "fit_pipe_bore": has_pipe_stub
    })[0][1]
    f2_body = build_flange(lf_2, row, {
        "lod": lod, "face": face_2, "flange_type": flange_type, "fit_pipe_bore": has_pipe_stub
    })[0][1]

    size_lbl = to_unicode(row[u"size"])
    main_items = [
        (u"Фланець_1_{0}_Вик{1}".format(size_lbl, face_1), f1_body),
        (u"Фланець_2_{0}_Вик{1}".format(size_lbl, face_2), f2_body),
    ]

    # --- 1b. Короткі приварні патрубки з обох боків вузла (опційно) ---
    if has_pipe_stub:
        opts_p1 = dict(opts)
        opts_p1["face"] = face_1
        opts_p2 = dict(opts)
        opts_p2["face"] = face_2
        p1_name, p1_body = build_flange_pipe_stub(lf_1, row, opts_p1, name_prefix=u"Патрубок_1")
        p2_name, p2_body = build_flange_pipe_stub(lf_2, row, opts_p2, name_prefix=u"Патрубок_2")
        main_items.append((p1_name, p1_body))
        main_items.append((p2_name, p2_body))

    # --- 2. Прокладка ---
    if has_gasket:
        g_body = build_gasket_body(
            lf, row, face_1, face_2, g_din, g_dout, g_t,
            stack["z_gasket_0"], stack["z_gasket_1"], lod
        )
        g_name = u"Прокладка_{0}x{1}x{2}".format(_fmt_id(g_din), _fmt_id(g_dout), _fmt_id(g_t))
        main_items.append((g_name, g_body))

    t_flanges = sw.ElapsedMilliseconds
    sw.Restart()

    # --- 3. Кріплення (шпильки/болти + гайки + шайби) ---
    fastener_type = to_unicode(opts.get("fastener_type", u"stud")).strip().lower()
    has_washers = bool(opts.get("has_washers", True))
    fastener_items = []
    pretension_spec = None

    if fastener_type != u"none":
        n_holes = req_int(row, u"n", min_val=1)
        d1_val = req_float(row, u"D1")
        r_pitch = 0.5 * d1_val
        bolt_d = req_float(row, u"bolt")
        if u"d_hole" in row and to_unicode(row.get(u"d_hole", u"")).strip():
            d_hole = opt_float(row, u"d_hole", bolt_d + 2.0, allow_zero=False)
        else:
            d_hole = opt_float(row, u"d", bolt_d + 2.0, allow_zero=False)
        if bolt_d >= d_hole - 1e-4:
            raise ValueError(
                u"Діаметр болта/шпильки ({0} мм) не менший за отвір фланця d_hole={1} мм.".format(
                    bolt_d, d_hole
                )
            )

        f_pack = resolve_fastener_rows(dm, bolt_d, fastener_type, has_washers)
        nut_row = f_pack["nut_row"]
        main_row = f_pack["main_row"]
        washer_row = f_pack["washer_row"]

        m_nut = req_float(nut_row, u"m")
        t_w = req_float(washer_row, u"t") if (has_washers and washer_row) else 0.0
        pitch = opt_float(main_row, u"pitch", 0.0, allow_zero=True)
        if pitch <= 0.0:
            pitch = opt_float(nut_row, u"pitch", 0.0, allow_zero=True)

        if bool(opts.get("fastener_len_auto", True)):
            f_len = compute_auto_fastener_length(stack["clamp_len"], fastener_type, m_nut, t_w, bolt_d, pitch)
        else:
            f_len = float(opts.get("fastener_length", 100.0))

        len_ok, len_err = validate_fastener_length(f_len, stack["clamp_len"], fastener_type, m_nut, t_w)
        if not len_ok:
            raise ValueError(len_err)

        z_back_1 = stack["z_back_1"]
        z_back_2 = stack["z_back_2"]
        z_mid = 0.5 * (z_back_1 + z_back_2)
        f_sz = f_pack["size"]

        # 3a. Прототип та клонування болтів / шпильок (із розрізом стержня під Bolt Pretension)
        rod_names = []
        r_shank_mm = 0.5 * req_float(main_row, u"d")
        if fastener_type == u"bolt":
            z_bolt_0 = z_back_1 - t_w
            lf_bolt = LocalFrame(
                (lf.o[0] + z_bolt_0 * lf.z[0],
                 lf.o[1] + z_bolt_0 * lf.z[1],
                 lf.o[2] + z_bolt_0 * lf.z[2]),
                lf.z, lf.x
            )
            pt_splits = compute_pretension_splits(
                u"bolt", z_bolt_0, f_len, z_back_1, z_back_2, t_w, t_w, False, True
            )
            proto_main = build_hex_bolt(lf_bolt, main_row, {
                "lod": lod, "length": f_len, "pretension_splits": pt_splits
            })[0][1]
            main_clones = GeoPrimitives.clone_body_circle(lf, proto_main, r_pitch, n_holes, half_step=True)
            for idx, b in enumerate(main_clones, start=1):
                b_name = u"Болт_{0}x{1}_{2}".format(f_sz, int(round(f_len)), idx)
                rod_names.append(b_name)
                fastener_items.append((b_name, b))
            el_tag = u"Болт"
            pt_z_range = (z_bolt_0, z_back_2 + t_w)
        else:
            z_stud_0 = z_mid - 0.5 * f_len
            lf_stud = LocalFrame(
                (lf.o[0] + z_stud_0 * lf.z[0],
                 lf.o[1] + z_stud_0 * lf.z[1],
                 lf.o[2] + z_stud_0 * lf.z[2]),
                lf.z, lf.x
            )
            pt_splits = compute_pretension_splits(
                u"stud", z_stud_0, f_len, z_back_1, z_back_2, t_w, t_w, True, True
            )
            proto_main = build_stud(lf_stud, main_row, {
                "lod": lod, "length": f_len, "pretension_splits": pt_splits
            })[0][1]
            main_clones = GeoPrimitives.clone_body_circle(lf, proto_main, r_pitch, n_holes, half_step=True)
            for idx, b in enumerate(main_clones, start=1):
                b_name = u"Шпилька_{0}x{1}_{2}".format(f_sz, int(round(f_len)), idx)
                rod_names.append(b_name)
                fastener_items.append((b_name, b))
            el_tag = u"Шпилька"
            pt_z_range = (z_back_1 - t_w, z_back_2 + t_w)

        pretension_spec = {
            "ns_name": u"Bolt Pretension {0}_{1}x{2}".format(el_tag, f_sz, int(round(f_len))),
            "body_names": rod_names,
            "lf": lf,
            "shank_radius_mm": r_shank_mm,
            "z_range_mm": pt_z_range,
        }

        # 3b. Прототип та клонування гайок
        proto_nut = build_hex_nut(lf, nut_row, {"lod": lod})[0][1]
        z_nut_2 = z_back_2 + t_w
        nut2_clones = GeoPrimitives.clone_body_circle(lf, proto_nut, r_pitch, n_holes, half_step=True, dz_mm=z_nut_2)
        for idx, b in enumerate(nut2_clones, start=1):
            fastener_items.append((u"Гайка_R_{0}_{1}".format(f_sz, idx), b))

        if fastener_type == u"stud":
            z_nut_1 = z_back_1 - t_w - m_nut
            nut1_clones = GeoPrimitives.clone_body_circle(lf, proto_nut, r_pitch, n_holes, half_step=True, dz_mm=z_nut_1)
            for idx, b in enumerate(nut1_clones, start=1):
                fastener_items.append((u"Гайка_L_{0}_{1}".format(f_sz, idx), b))

        # 3c. Прототипи та клонування шайб (фасками назовні від фланців)
        if has_washers and washer_row is not None:
            lf_w2 = LocalFrame(
                (lf.o[0] + z_back_2 * lf.z[0],
                 lf.o[1] + z_back_2 * lf.z[1],
                 lf.o[2] + z_back_2 * lf.z[2]),
                lf.z, lf.x
            )
            proto_w2 = build_flat_washer(lf_w2, washer_row, {"lod": lod})[0][1]
            w2_clones = GeoPrimitives.clone_body_circle(lf, proto_w2, r_pitch, n_holes, half_step=True)
            for idx, b in enumerate(w2_clones, start=1):
                fastener_items.append((u"Шайба_R_{0}_{1}".format(f_sz, idx), b))

            lf_w1 = LocalFrame(
                (lf.o[0] + z_back_1 * lf.z[0],
                 lf.o[1] + z_back_1 * lf.z[1],
                 lf.o[2] + z_back_1 * lf.z[2]),
                (-lf.z[0], -lf.z[1], -lf.z[2]), lf.x
            )
            proto_w1 = build_flat_washer(lf_w1, washer_row, {"lod": lod})[0][1]
            w1_clones = GeoPrimitives.clone_body_circle(lf, proto_w1, r_pitch, n_holes, half_step=True)
            for idx, b in enumerate(w1_clones, start=1):
                fastener_items.append((u"Шайба_L_{0}_{1}".format(f_sz, idx), b))

    t_fast = sw.ElapsedMilliseconds
    print("[BUILD] FlangeJoint {0} ({1}<->{2}): flanges+gasket={3} ms, fasteners({4} bodies)={5} ms".format(
        size_lbl, face_1, face_2, t_flanges, len(fastener_items), t_fast
    ))

    return {
        "main_items": main_items,
        "fastener_items": fastener_items,
        "stackup": stack,
        "gasket_spec": g_spec,
        "face_1": face_1,
        "face_2": face_2,
        "pretension_spec": pretension_spec,
    }


# ==============================================================================
# АВТОНОМНИЙ КРІПИЛЬНИЙ ВУЗОЛ ПО КОЛУ (БЕЗ ФЛАНЦІВ — ДЛЯ ГОТОВИХ КРИШОК/КОРПУСІВ)
# ==============================================================================
FASTENER_KIT_ROD_PROFILES = [
    (u"stud_9066", u"Шпилька (ГОСТ 9066-75)", u"stud", [u"gost-9066-75"]),
    (u"bolt_7798", u"Болт (ГОСТ 7798-70 / 10602-94)", u"bolt", [u"gost-7798-70", u"gost-10602-94", u"gost-7805-70"]),
    (u"bolt_4014", u"Болт (ГОСТ ISO 4014-2013)", u"bolt", [u"gost-iso-4014-2013", u"gost-iso-4017-2013"]),
    (u"screw_11738", u"Гвинт з внутр. 6-гр. (ГОСТ 11738 / DIN 912)", u"socket_screw", [u"iso-4762", u"gost-11738-84"]),
]

FASTENER_KIT_NW_STYLES = [
    (
        u"flange",
        u"Фланцеві (ГОСТ 9064 / ГОСТ 9065)",
        [u"gost-9064-75-type-a", u"gost-5915-70", u"gost-10605-94", u"gost-iso-4032-2014"],
        [u"gost-9065-75", u"gost-11371-78-a", u"gost-11371-78-c"],
    ),
    (
        u"gost",
        u"Загальні (ГОСТ 5915 / ГОСТ 11371 кл. А)",
        [u"gost-5915-70", u"gost-10605-94", u"gost-9064-75-type-a", u"gost-iso-4032-2014"],
        [u"gost-11371-78-a", u"gost-9065-75", u"gost-11371-78-c"],
    ),
    (
        u"iso",
        u"ISO (ГОСТ ISO 4032 / ISO 7089)",
        [u"gost-iso-4032-2014", u"gost-5915-70", u"gost-10605-94"],
        [u"iso-7089", u"gost-11371-78-a", u"gost-9065-75", u"gost-11371-78-c"],
    ),
    (
        u"gost_spring",
        u"Пружинні шайби (ГОСТ 5915 / Гровер 6402)",
        [u"gost-5915-70", u"gost-10605-94", u"gost-iso-4032-2014"],
        [u"gost-6402-70", u"din-127-b", u"gost-11371-78-a"],
    ),
    (
        u"din_spring",
        u"Пружинні DIN (ISO 4032 / DIN 127 B)",
        [u"gost-iso-4032-2014", u"gost-5915-70", u"gost-10605-94"],
        [u"din-127-b", u"gost-6402-70", u"iso-7089"],
    ),
]


def _get_rod_profile(rod_profile_id):
    rid = to_unicode(rod_profile_id).strip()
    for item in FASTENER_KIT_ROD_PROFILES:
        if item[0] == rid:
            return item
    return FASTENER_KIT_ROD_PROFILES[0]


def _get_nw_style(nw_style_id):
    sid = to_unicode(nw_style_id).strip()
    for item in FASTENER_KIT_NW_STYLES:
        if item[0] == sid:
            return item
    return FASTENER_KIT_NW_STYLES[0]


def get_fastener_kit_sizes(dm, rod_profile_id):
    """Повертає відсортований список доступних типорозмірів (M6..M160) для обраного типу стрижня."""
    _, _, _, std_ids = _get_rod_profile(rod_profile_id)
    if dm is None or not dm.is_loaded:
        return []

    by_id = {}
    for cat in dm.catalog.get("categories", []):
        for s in cat.get("standards", []):
            by_id[to_unicode(s.get("id", u""))] = s

    size_map = {}
    for sid in std_ids:
        meta = by_id.get(sid)
        if not meta:
            continue
        rows, err = dm.load_standard_rows(meta)
        if err or not rows:
            continue
        for r in rows:
            sz = to_unicode(r.get(u"size", u"")).strip()
            if not sz or sz in size_map:
                continue
            try:
                d_val = float(to_unicode(r.get(u"d", u"0")).replace(u",", u"."))
            except Exception:
                d_val = 0.0
            size_map[sz] = d_val

    return [sz for sz, _ in sorted(size_map.items(), key=lambda kv: (kv[1], kv[0]))]


def resolve_fastener_kit_rows(dm, size_str, rod_profile_id, nw_style_id, need_nut=True, need_washer=True):
    """Підбирає рядки CSV для стрижня (шпильки/болта), гайки та шайби в автономному вузлі."""
    _, _, ftype, rod_stds = _get_rod_profile(rod_profile_id)
    _, _, nut_stds, washer_stds = _get_nw_style(nw_style_id)
    sz_u = to_unicode(size_str).strip().upper()
    warnings = []

    main_row, main_std = _find_standard_row(dm, rod_stds, sz_u)
    if main_row is not None:
        d_val = req_float(main_row, u"d")
    else:
        try:
            d_val = float(sz_u.lstrip(u"MМ").replace(u",", u"."))
        except Exception:
            d_val = 20.0
        p_def = _fallback_pitch(d_val, flange_fine=(ftype == u"stud" and nw_style_id == u"flange"))
        if ftype == u"bolt":
            main_row = {
                u"size": sz_u,
                u"d": _fmt(d_val),
                u"s": _fmt(_fallback_hex_s(d_val)),
                u"k": _fmt(round(d_val * 0.65, 1)),
                u"pitch": _fmt(p_def),
            }
        elif ftype == u"socket_screw":
            main_row = {
                u"size": sz_u,
                u"d": _fmt(d_val),
                u"dk": _fmt(round(d_val * 1.5, 1)),
                u"k": _fmt(d_val),
                u"s": _fmt(round(d_val * 0.8)),
                u"t": _fmt(round(d_val * 0.5, 1)),
                u"pitch": _fmt(p_def),
            }
        else:
            main_row = {u"size": sz_u, u"d": _fmt(d_val), u"pitch": _fmt(p_def)}
        warnings.append(u"Елемент {0} не знайдено в CSV — використано розрахункові розміри.".format(sz_u))

    nut_row, nut_std = (None, None)
    if need_nut:
        nut_row, nut_std = _find_standard_row(dm, nut_stds, sz_u)
        if nut_row is None:
            p_def = _fallback_pitch(d_val, flange_fine=(nw_style_id == u"flange"))
            nut_row = {
                u"size": sz_u,
                u"d": _fmt(d_val),
                u"s": _fmt(_fallback_hex_s(d_val)),
                u"m": _fmt(round(d_val * (1.0 if nw_style_id == u"flange" else 0.8), 1)),
                u"pitch": _fmt(p_def),
            }
            warnings.append(u"Гайку {0} не знайдено в CSV — розрахункові розміри.".format(sz_u))

    washer_row, washer_std = (None, None)
    if need_washer:
        washer_row, washer_std = _find_standard_row(dm, washer_stds, sz_u)
        if washer_row is None:
            washer_row = {
                u"size": sz_u,
                u"d_in": _fmt(round(d_val + 1.0, 1)),
                u"d_out": _fmt(round(d_val * 1.85)),
                u"t": _fmt(max(2.0, round(d_val * 0.16, 1))),
                u"chamfer": u"0",
            }
            warnings.append(u"Шайбу {0} не знайдено в CSV — розрахункові розміри.".format(sz_u))
        elif nw_style_id in (u"gost_spring", u"din_spring") and str((washer_std or {}).get("builder", "")) != "spring_washer":
            warnings.append(
                u"Пружинна шайба {0} відсутня в стандарті — замінено плоскою ({1}).".format(
                    sz_u, to_unicode((washer_std or {}).get("id", u"flat"))
                )
            )

    return {
        "type": ftype,
        "size": sz_u,
        "d": d_val,
        "main_row": main_row,
        "main_std": main_std,
        "nut_row": nut_row,
        "nut_std": nut_std,
        "washer_row": washer_row,
        "washer_std": washer_std,
        "warnings": warnings,
    }


def compute_fastener_kit_auto_length(clamp_h, ftype, has_nut1, has_nut2, m_nut, t_w1, t_w2, bolt_d, pitch=0.0):
    """Розраховує стандартну довжину стрижня для автономного кругового кріплення."""
    ft = to_unicode(ftype).strip().lower()
    p_ext = max(3.0, 2.5 * float(pitch)) if float(pitch) > 0.0 else max(3.0, 0.25 * float(bolt_d))

    if ft in (u"bolt", u"socket_screw"):
        n_nuts = 1 if has_nut2 else 0
        l_min = float(clamp_h) + float(t_w1) + float(t_w2) + n_nuts * float(m_nut) + (p_ext if n_nuts > 0 else 0.0)
    else:
        n_nuts = (1 if has_nut1 else 0) + (1 if has_nut2 else 0)
        l_min = float(clamp_h) + float(t_w1) + float(t_w2) + n_nuts * float(m_nut) + max(1, n_nuts) * p_ext

    step = 5.0 if l_min <= 100.0 else 10.0
    return math.ceil(l_min / step) * step


def validate_fastener_kit(clamp_h, d1_circle, n_count, f_len, ftype,
                          has_nut1, has_nut2, m_nut, s_nut, t_w1, t_w2, d_w_out, d_head_out=0.0):
    """
    Перевіряє довжину стрижня та відсутність перетину сусідніх гайок/шайб/головок по колу D1.
    При перетині одразу обчислює мінімальний D1 та (якщо можливо) максимальну кількість n.
    """
    errors = []
    warnings = []
    ft = to_unicode(ftype).strip().lower()

    clamp_h = float(clamp_h)
    d1_circle = float(d1_circle)
    n_count = int(round(n_count))
    f_len = float(f_len)

    if clamp_h < 1.0:
        errors.append(u"Товщина пакета H має бути ≥ 1 мм.")
    if n_count < 1:
        errors.append(u"Кількість елементів n має бути ≥ 1.")
    if n_count > 1 and d1_circle < 1.0:
        errors.append(u"Для n > 1 діаметр кола D₁ має бути > 0 мм.")

    if ft in (u"bolt", u"socket_screw"):
        l_req = clamp_h + float(t_w1) + float(t_w2) + (float(m_nut) if has_nut2 else 0.0)
    else:
        n_nuts = (1 if has_nut1 else 0) + (1 if has_nut2 else 0)
        l_req = clamp_h + float(t_w1) + float(t_w2) + n_nuts * float(m_nut)

    if f_len < l_req - 1e-4:
        errors.append(u"Довжина L={0} замала. Збільште L ≥ {1} мм або увімкніть «Автопідбір L».".format(
            _fmt(f_len), _fmt(math.ceil(l_req))
        ))

    ok_msg = u"Одиночний кріпильний вузол (L = {0} мм)".format(_fmt(f_len))
    if (not errors) and n_count > 1 and d1_circle > 0.0:
        chord = d1_circle * math.sin(math.pi / float(n_count))
        e_nut = float(s_nut) * (2.0 / math.sqrt(3.0)) if (has_nut1 or has_nut2 or ft == u"bolt") else 0.0
        d_w_eff = float(d_w_out) if (float(t_w1) > 0.0 or float(t_w2) > 0.0) else 0.0
        max_od = max(e_nut, d_w_eff, float(d_head_out))
        gap = chord - max_od
        if max_od > 0.0 and chord < max_od - 1e-4:
            d1_min = math.ceil(max_od / math.sin(math.pi / float(n_count)))
            n_max = 0
            if d1_circle > max_od + 1e-4:
                n_max = int(math.floor(math.pi / math.asin(max_od / d1_circle)))
            if n_max >= 2:
                warnings.append(
                    u"Перетин елементів (хорда {0} < {1} мм). Збільште D₁ ≥ {2} мм або зменште n ≤ {3}.".format(
                        _fmt(chord), _fmt(max_od), _fmt(d1_min), n_max
                    )
                )
            else:
                warnings.append(
                    u"Перетин елементів (хорда {0} < {1} мм). Збільште діаметр кола до D₁ ≥ {2} мм.".format(
                        _fmt(chord), _fmt(max_od), _fmt(d1_min)
                    )
                )
        else:
            ok_msg = u"Крок по хорді: {0} мм (зазор між елементами {1} мм)".format(
                _fmt(chord), _fmt(max(0.0, gap))
            )

    if errors:
        return {"ok": False, "level": "err", "errors": errors, "warnings": warnings, "message": u"✖ " + errors[0]}
    if warnings:
        return {"ok": True, "level": "warn", "errors": [], "warnings": warnings, "message": u"⚠ " + warnings[0]}
    return {"ok": True, "level": "ok", "errors": [], "warnings": [], "message": u"✓ " + ok_msg}


def build_fastener_circle(lf, dm, options):
    """
    Будує готовий круговий масив кріплення (шпильки/болти/гвинти з розрізом стержня
    під Bolt Pretension, гайки, шайби) без фланців для кришок або корпусів.
    Центр товщини затиску H розташований на Z = 0 (опорні площини на -H/2 та +H/2).
    """
    sw = make_stopwatch()
    opts = options or {}

    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    rod_profile_id = to_unicode(opts.get("rod_profile_id", u"stud_9066")).strip()
    nw_style_id = to_unicode(opts.get("nw_style_id", u"flange")).strip()
    size_str = to_unicode(opts.get("size", u"M20")).strip()
    d1_circle = float(opts.get("d1_circle", 300.0))
    n_count = int(round(opts.get("n_count", 12)))
    clamp_h = float(opts.get("clamp_h", 50.0))
    half_step = bool(opts.get("half_step", True))

    _, _, ftype, _ = _get_rod_profile(rod_profile_id)
    has_nut1 = bool(opts.get("has_nut1", True)) if ftype == u"stud" else False
    has_nut2 = bool(opts.get("has_nut2", True))
    has_w1 = bool(opts.get("has_w1", True))
    has_w2 = bool(opts.get("has_w2", True))

    pack = resolve_fastener_kit_rows(
        dm, size_str, rod_profile_id, nw_style_id,
        need_nut=(has_nut1 or has_nut2),
        need_washer=(has_w1 or has_w2),
    )
    main_row = pack["main_row"]
    nut_row = pack["nut_row"]
    washer_row = pack["washer_row"]

    bolt_d = pack["d"]
    m_nut = req_float(nut_row, u"m") if nut_row is not None else 0.0
    s_nut = (
        req_float(nut_row, u"s") if nut_row is not None
        else (req_float(main_row, u"s") if ftype == u"bolt" else bolt_d * 1.5)
    )
    if ftype == u"socket_screw":
        d_head_out = opt_float(main_row, u"dk", bolt_d * 1.5, allow_zero=False)
    elif ftype == u"bolt":
        d_head_out = opt_float(main_row, u"s", bolt_d * 1.5, allow_zero=False) * (2.0 / math.sqrt(3.0))
    else:
        d_head_out = 0.0
    t_w = req_float(washer_row, u"t") if washer_row is not None else 0.0
    d_w_out = req_float(washer_row, u"d_out") if washer_row is not None else 0.0
    t_w1 = t_w if has_w1 else 0.0
    t_w2 = t_w if has_w2 else 0.0
    pitch = opt_float(main_row, u"pitch", 0.0, allow_zero=True)
    if pitch <= 0.0 and nut_row is not None:
        pitch = opt_float(nut_row, u"pitch", 0.0, allow_zero=True)

    if bool(opts.get("len_auto", True)):
        f_len = compute_fastener_kit_auto_length(clamp_h, ftype, has_nut1, has_nut2, m_nut, t_w1, t_w2, bolt_d, pitch)
    else:
        f_len = float(opts.get("length", 100.0))

    vres = validate_fastener_kit(
        clamp_h, d1_circle, n_count, f_len, ftype,
        has_nut1, has_nut2, m_nut, s_nut, t_w1, t_w2, d_w_out, d_head_out=d_head_out
    )
    if not vres["ok"]:
        raise ValueError(u"\n".join(vres["errors"]))

    z_back_1 = -0.5 * clamp_h
    z_back_2 = +0.5 * clamp_h
    r_pitch = 0.5 * d1_circle if n_count > 1 else 0.0
    f_sz = pack["size"]
    items = []

    # 1. Стрижні (болти, гвинти або шпильки — із розрізом поверхні під Bolt Pretension)
    rod_names = []
    r_shank_mm = 0.5 * req_float(main_row, u"d")
    if ftype in (u"bolt", u"socket_screw"):
        z_bolt_0 = z_back_1 - t_w1
        lf_bolt = LocalFrame(
            (lf.o[0] + z_bolt_0 * lf.z[0],
             lf.o[1] + z_bolt_0 * lf.z[1],
             lf.o[2] + z_bolt_0 * lf.z[2]),
            lf.z, lf.x
        )
        pt_splits = compute_pretension_splits(
            ftype, z_bolt_0, f_len, z_back_1, z_back_2, t_w1, t_w2, False, has_nut2
        )
        if ftype == u"socket_screw":
            proto_main = build_socket_cap_screw(lf_bolt, main_row, {
                "lod": lod, "length": f_len, "pretension_splits": pt_splits
            })[0][1]
            el_tag = u"Гвинт"
        else:
            proto_main = build_hex_bolt(lf_bolt, main_row, {
                "lod": lod, "length": f_len, "pretension_splits": pt_splits
            })[0][1]
            el_tag = u"Болт"
        clones = GeoPrimitives.clone_body_circle(lf, proto_main, r_pitch, n_count, half_step=half_step)
        for idx, b in enumerate(clones, start=1):
            b_name = u"{0}_{1}x{2}_{3}".format(el_tag, f_sz, int(round(f_len)), idx)
            rod_names.append(b_name)
            items.append((b_name, b))
        pt_z_range = (z_bolt_0, (z_back_2 + t_w2) if has_nut2 else z_back_2)
    else:
        if has_nut2 and (not has_nut1):
            z_stud_0 = z_back_1 - t_w1
        elif has_nut1 and (not has_nut2):
            z_stud_0 = z_back_2 + t_w2 - f_len
        else:
            z_stud_0 = 0.5 * (t_w2 - t_w1) - 0.5 * f_len
        lf_stud = LocalFrame(
            (lf.o[0] + z_stud_0 * lf.z[0],
             lf.o[1] + z_stud_0 * lf.z[1],
             lf.o[2] + z_stud_0 * lf.z[2]),
            lf.z, lf.x
        )
        pt_splits = compute_pretension_splits(
            u"stud", z_stud_0, f_len, z_back_1, z_back_2, t_w1, t_w2, has_nut1, has_nut2
        )
        proto_main = build_stud(lf_stud, main_row, {
            "lod": lod, "length": f_len, "pretension_splits": pt_splits
        })[0][1]
        clones = GeoPrimitives.clone_body_circle(lf, proto_main, r_pitch, n_count, half_step=half_step)
        for idx, b in enumerate(clones, start=1):
            b_name = u"Шпилька_{0}x{1}_{2}".format(f_sz, int(round(f_len)), idx)
            rod_names.append(b_name)
            items.append((b_name, b))
        el_tag = u"Шпилька"
        pt_z_range = (
            (z_back_1 - t_w1) if has_nut1 else z_back_1,
            (z_back_2 + t_w2) if has_nut2 else z_back_2,
        )

    pretension_spec = {
        "ns_name": u"Bolt Pretension {0}_{1}x{2}".format(el_tag, f_sz, int(round(f_len))),
        "body_names": rod_names,
        "lf": lf,
        "shank_radius_mm": r_shank_mm,
        "z_range_mm": pt_z_range,
    }

    # 2. Гайки
    if (has_nut1 or has_nut2) and nut_row is not None:
        proto_nut = build_hex_nut(lf, nut_row, {"lod": lod})[0][1]
        if has_nut2:
            z_n2 = z_back_2 + t_w2
            n2_clones = GeoPrimitives.clone_body_circle(lf, proto_nut, r_pitch, n_count, half_step=half_step, dz_mm=z_n2)
            for idx, b in enumerate(n2_clones, start=1):
                items.append((u"Гайка_R_{0}_{1}".format(f_sz, idx), b))
        if has_nut1:
            z_n1 = z_back_1 - t_w1 - m_nut
            n1_clones = GeoPrimitives.clone_body_circle(lf, proto_nut, r_pitch, n_count, half_step=half_step, dz_mm=z_n1)
            for idx, b in enumerate(n1_clones, start=1):
                items.append((u"Гайка_L_{0}_{1}".format(f_sz, idx), b))

    # 3. Шайби (плоскі або пружинні Гровера, фасками назовні від опорних поверхонь)
    w_std = pack.get("washer_std")
    w_builder = (
        build_spring_washer
        if (w_std is not None and str(w_std.get("builder", "")) == "spring_washer")
        else build_flat_washer
    )
    if has_w2 and washer_row is not None:
        lf_w2 = LocalFrame(
            (lf.o[0] + z_back_2 * lf.z[0],
             lf.o[1] + z_back_2 * lf.z[1],
             lf.o[2] + z_back_2 * lf.z[2]),
            lf.z, lf.x
        )
        proto_w2 = w_builder(lf_w2, washer_row, {"lod": lod})[0][1]
        w2_clones = GeoPrimitives.clone_body_circle(lf, proto_w2, r_pitch, n_count, half_step=half_step)
        for idx, b in enumerate(w2_clones, start=1):
            items.append((u"Шайба_R_{0}_{1}".format(f_sz, idx), b))

    if has_w1 and washer_row is not None:
        lf_w1 = LocalFrame(
            (lf.o[0] + z_back_1 * lf.z[0],
             lf.o[1] + z_back_1 * lf.z[1],
             lf.o[2] + z_back_1 * lf.z[2]),
            (-lf.z[0], -lf.z[1], -lf.z[2]), lf.x
        )
        proto_w1 = w_builder(lf_w1, washer_row, {"lod": lod})[0][1]
        w1_clones = GeoPrimitives.clone_body_circle(lf, proto_w1, r_pitch, n_count, half_step=half_step)
        for idx, b in enumerate(w1_clones, start=1):
            items.append((u"Шайба_L_{0}_{1}".format(f_sz, idx), b))

    prefix = u"Шпилька" if ftype == u"stud" else (u"Гвинт" if ftype == u"socket_screw" else u"Болт")
    group_name = u"Кріплення_{0}x{1}_{2}x{3}_D{4}_H{5}".format(
        n_count, prefix, f_sz, int(round(f_len)), _fmt_id(d1_circle), _fmt_id(clamp_h)
    ).replace(u" ", u"_")

    print("[BUILD] FastenerCircle {0}: {1} bodies in {2} ms".format(
        group_name, len(items), sw.ElapsedMilliseconds
    ))

    return {
        "items": items,
        "group_name": group_name,
        "length": f_len,
        "pretension_spec": pretension_spec,
    }