# -*- coding: utf-8 -*-
"""
Додаткові 3D-будівельники стандартних деталей для StandardParts_SC (v0.19.0):
- Ексцентричні переходи (ГОСТ 17378-2001)
- Окремі прокладки (ГОСТ 15180-86, СНП, овальні RTJ, лінзові)
- Гнуті швелери (ГОСТ 8278-83)
- Нове кріплення: анкерні болти ГОСТ 24379.1, фланцеві болти/гайки DIN 6921/6923,
  ковпачкові та самоконтрящі гайки, потайні та установчі гвинти, шпонки, штифти, стопорні кільця
- Обладнання: підшипники кочення (з тороїдальними доріжками та точними сферами),
  бобишки КВПіА, хомути трубні, вушка стропові, лапи вертикальних апаратів, сідлові опори.

УВАГА: Усі класи SpaceClaim API викликаються через LocalFrame / GeoPrimitives
(які беруть їх із простору імен sp_lib.builders після bind_sc_api()).
"""

import math

from sp_lib.core import (
    to_unicode,
    req_float,
    opt_float,
    req_int,
    make_stopwatch,
    resolve_effective_length,
)
from sp_lib import builders as _b


def _fmt_short(v):
    f = float(v)
    if abs(f - round(f)) < 1e-4:
        return u"{0}".format(int(round(f)))
    return u"{0:.1f}".format(f).rstrip(u"0").rstrip(u".")


# ==============================================================================
# 1. ЕКСЦЕНТРИЧНІ ПЕРЕХОДИ (ГОСТ 17378-2001)
# ==============================================================================
def compute_eccentric_reducer_section(row, t_big, t_small, align="bottom"):
    """
    Чистий Python-розрахунок поздовжнього перерізу ексцентричного переходу (для 2D-прев'ю і тестів).
    Повертає словник з точками верхньої/нижньої твірних та ексцентриситетом e.
    """
    d_big = req_float(row, u"D")
    d_small = req_float(row, u"D1")
    l_val = req_float(row, u"L")
    t_b = float(t_big)
    t_s = float(t_small)
    if d_big <= d_small + 0.1 or l_val <= 2.0:
        raise ValueError(u"Некоректні розміри переходу (D={0}, D1={1}, L={2}).".format(d_big, d_small, l_val))
    if t_b <= 0.2 or 2.0 * t_b >= d_big - 0.5 or t_s <= 0.2 or 2.0 * t_s >= d_small - 0.5:
        raise ValueError(u"Некоректна товщина стінки переходу (T={0}, T1={1}).".format(t_b, t_s))

    rb_o, rb_i = 0.5 * d_big, 0.5 * d_big - t_b
    rs_o, rs_i = 0.5 * d_small, 0.5 * d_small - t_s
    ecc = 0.5 * (d_big - d_small)
    al = to_unicode(align).strip().lower()
    sgn = 1.0 if al in (u"top", u"right") else -1.0
    yc_s = sgn * ecc

    z_c1 = min(0.18 * l_val, max(4.0, 0.12 * d_big))
    z_c2 = l_val - min(0.18 * l_val, max(4.0, 0.12 * d_small))
    if z_c2 <= z_c1 + 2.0:
        z_c1 = 0.15 * l_val
        z_c2 = 0.85 * l_val

    return {
        "L": l_val, "D": d_big, "D1": d_small, "ecc": ecc, "yc_small": yc_s,
        "plane": u"XZ" if al in (u"right", u"left") else u"YZ",
        "align": al,
        "z_c1": z_c1, "z_c2": z_c2,
        "top_outer": [(0.0, rb_o), (z_c1, rb_o), (z_c2, yc_s + rs_o), (l_val, yc_s + rs_o)],
        "top_inner": [(0.0, rb_i), (z_c1, rb_i), (z_c2, yc_s + rs_i), (l_val, yc_s + rs_i)],
        "bot_outer": [(0.0, -rb_o), (z_c1, -rb_o), (z_c2, yc_s - rs_o), (l_val, yc_s - rs_o)],
        "bot_inner": [(0.0, -rb_i), (z_c1, -rb_i), (z_c2, yc_s - rs_i), (l_val, yc_s - rs_i)],
    }


def build_eccentric_reducer(lf, row, options):
    """Будує ексцентричний перехід ГОСТ 17378-2001 (по нижній/верхній/бічній твірній)."""
    sw = make_stopwatch()
    opts = options or {}
    d_big = req_float(row, u"D")
    d_small = req_float(row, u"D1")
    t_big = float(opts.get("wall_t", opt_float(row, u"T", 4.0, allow_zero=False)))
    t_small = float(opts.get("wall_t1", opt_float(row, u"T1", 3.5, allow_zero=False)))
    align = to_unicode(opts.get("variant", u"bottom")).strip().lower()

    sec = compute_eccentric_reducer_section(row, t_big, t_small, align=align)
    l_val = sec["L"]
    ecc = sec["ecc"]
    z_c1 = sec["z_c1"]
    z_c2 = sec["z_c2"]

    cx_s, cy_s = 0.0, -ecc
    if align == u"top":
        cx_s, cy_s = 0.0, ecc
    elif align == u"right":
        cx_s, cy_s = ecc, 0.0
    elif align == u"left":
        cx_s, cy_s = -ecc, 0.0

    rb_o, rb_i = 0.5 * d_big, 0.5 * d_big - t_big
    rs_o, rs_i = 0.5 * d_small, 0.5 * d_small - t_small
    Geo = _b.GeoPrimitives

    # Зовнішнє тіло: 2 циліндричні пояски + похилий конічний лофт (стик по точних торцях без 0.15 мм перекриття)
    c1_out = Geo.cylinder(lf, rb_o, 0.0, z_c1, 0.0, 0.0)
    cone_out = Geo.loft_circles(lf, 0.0, 0.0, rb_o, z_c1, cx_s, cy_s, rs_o, z_c2)
    c2_out = Geo.cylinder(lf, rs_o, z_c2, l_val, cx_s, cy_s)
    c1_out.Unite(Geo._body_list([cone_out]))
    c1_out.Unite(Geo._body_list([c2_out]))

    # Внутрішній виріз: 2 циліндри + внутрішній лофт (стик по точних торцях)
    c1_in = Geo.cylinder(lf, rb_i, -1.0, z_c1, 0.0, 0.0)
    cone_in = Geo.loft_circles(lf, 0.0, 0.0, rb_i, z_c1, cx_s, cy_s, rs_i, z_c2)
    c2_in = Geo.cylinder(lf, rs_i, z_c2, l_val + 1.0, cx_s, cy_s)
    c1_in.Unite(Geo._body_list([cone_in]))
    c1_in.Unite(Geo._body_list([c2_in]))
    c1_out.Subtract(Geo._body_list([c1_in]))

    name = u"Перехід_ексц_{0}x{1}-{2}x{3}".format(
        _fmt_short(d_big), _fmt_short(t_big), _fmt_short(d_small), _fmt_short(t_small)
    )
    print("[BUILD] EccReducer {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, c1_out)]


# ==============================================================================
# 2. ОКРЕМІ ПРОКЛАДКИ (ГОСТ 15180-86, СНП, ОВАЛЬНІ RTJ, ЛІНЗОВІ)
# ==============================================================================
def build_standalone_gasket(lf, row, options):
    """Будує окрему прокладку для швидкої вставки в імпортовані фланцеві збірки."""
    sw = make_stopwatch()
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    shape = to_unicode(row.get(u"shape", u"flat")).strip().lower()
    d_in = req_float(row, u"d_in")
    d_out = req_float(row, u"d_out")
    t_def = req_float(row, u"t_default")
    t_val = float(opts.get("wall_t", t_def)) if shape in (u"flat", u"spiral") else t_def

    if d_out <= d_in + 0.5 or t_val <= 0.2:
        raise ValueError(u"Некоректні розміри прокладки: d_in={0}, d_out={1}, t={2}.".format(d_in, d_out, t_val))

    Geo = _b.GeoPrimitives
    r_in = 0.5 * d_in
    r_out = 0.5 * d_out
    dn_s = to_unicode(row.get(u"dn", u""))

    if shape == u"spiral":
        d_m1 = opt_float(row, u"d_mid1", d_in + 0.15 * (d_out - d_in), allow_zero=False)
        d_m2 = opt_float(row, u"d_mid2", d_out - 0.25 * (d_out - d_in), allow_zero=False)
        r_m1 = 0.5 * d_m1
        r_m2 = 0.5 * d_m2
        t_ring = min(t_val * 0.85, max(0.2, 0.72 * t_val))
        dz = max(0.0, 0.5 * (t_val - t_ring))
        if lod == u"FULL" and r_in < r_m1 < r_m2 < r_out:
            b_in = Geo.hollow_cylinder(lf, r_in, r_m1, dz, dz + t_ring)
            b_mid = Geo.hollow_cylinder(lf, r_m1, r_m2, 0.0, t_val)
            b_out = Geo.hollow_cylinder(lf, r_m2, r_out, dz, dz + t_ring)
            return [
                (u"Прокладка_СНП_внутр_DN" + dn_s, b_in),
                (u"Прокладка_СНП_спіраль_DN" + dn_s, b_mid),
                (u"Прокладка_СНП_зовн_DN" + dn_s, b_out),
            ]
        # FEA — єдине ступінчасте тіло
        if r_in < r_m1 < r_m2 < r_out:
            pts = [
                (r_in, dz), (r_m1, dz), (r_m1, 0.0), (r_m2, 0.0), (r_m2, dz), (r_out, dz),
                (r_out, dz + t_ring), (r_m2, dz + t_ring), (r_m2, t_val),
                (r_m1, t_val), (r_m1, dz + t_ring), (r_in, dz + t_ring),
            ]
            body = Geo.revolve_rz_profile(lf, pts)
        else:
            body = Geo.hollow_cylinder(lf, r_in, r_out, 0.0, t_val)
        return [(u"Прокладка_СНП_DN" + dn_s, body)]

    if shape == u"oval":
        hw = 0.5 * (r_out - r_in)
        r_c = 0.5 * (r_in + r_out)
        bev_z = min(0.32 * t_val, hw * 0.85)
        bev_r = min(bev_z * math.tan(math.radians(23.0)), max(0.3, hw - 0.5))
        pts = [
            (r_c - hw + bev_r, 0.0),
            (r_c + hw - bev_r, 0.0),
            (r_out, bev_z),
            (r_out, t_val - bev_z),
            (r_c + hw - bev_r, t_val),
            (r_c - hw + bev_r, t_val),
            (r_in, t_val - bev_z),
            (r_in, bev_z),
        ]
        body = Geo.revolve_rz_profile(lf, pts)
        return [(u"Прокладка_RTJ_DN" + dn_s, body)]

    if shape == u"lens":
        h_half = 0.5 * t_val
        r_c = 0.5 * opt_float(row, u"d_mid1", 0.5 * (d_in + d_out), allow_zero=False)
        tan20 = math.tan(math.radians(20.0))
        z_edge = max(0.2, min(h_half - 0.2, h_half - (r_out - r_in) * 0.5 * tan20))
        pts = [
            (r_in, 0.0),
            (r_c, 0.5 * (h_half - z_edge)),
            (r_out, h_half - z_edge),
            (r_out, h_half + z_edge),
            (r_c, t_val - 0.5 * (h_half - z_edge)),
            (r_in, t_val),
        ]
        body = Geo.revolve_rz_profile(lf, pts)
        return [(u"Прокладка_лінзова_DN" + dn_s, body)]

    body = Geo.hollow_cylinder(lf, r_in, r_out, 0.0, t_val)
    print("[BUILD] Gasket DN{0}: {1} ms".format(dn_s, sw.ElapsedMilliseconds))
    return [(u"Прокладка_DN{0}_{1}x{2}x{3}".format(dn_s, _fmt_short(d_in), _fmt_short(d_out), _fmt_short(t_val)), body)]


# ==============================================================================
# 3. ГНУТІ ШВЕЛЕРИ (ГОСТ 8278-83)
# ==============================================================================
def compute_steel_bent_channel_contour(row, lod="FEA"):
    """
    2D-контур гнутого рівнополичного швелера ГОСТ 8278-83 постійної товщини s:
    у режимі FULL має концентричні радіуси згину R_in = R та R_out = R + s.
    """
    h = req_float(row, u"h")
    b = req_float(row, u"b")
    s = req_float(row, u"s")
    r_in_raw = opt_float(row, u"R", 1.5 * s, allow_zero=True)
    is_full = (to_unicode(lod).strip().upper() == u"FULL")

    if h <= 2.0 * s + 0.5 or b <= s + 0.5:
        raise ValueError(u"Некоректні розміри гнутого швелера (h={0}, b={1}, s={2}).".format(h, b, s))

    hh = 0.5 * h
    verts = [
        (0.0, -hh),
        (b, -hh),
        (b, -hh + s),
        (s, -hh + s),
        (s, hh - s),
        (b, hh - s),
        (b, hh),
        (0.0, hh),
    ]
    if is_full and r_in_raw > 0.2:
        r_in = min(r_in_raw, 0.42 * (h - 2.0 * s), 0.45 * (b - s))
        r_out = r_in + s
        radii = [r_out, 0.0, 0.0, r_in, r_in, 0.0, 0.0, r_out]
    else:
        radii = [0.0] * 8
    return _b._polygon_with_fillets(verts, radii)


def build_steel_bent_channel(lf, row, options):
    sw = make_stopwatch()
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    length = float(opts.get("length", 1000.0))
    contour = compute_steel_bent_channel_contour(row, lod=lod)
    body = _b.GeoPrimitives.extrude_xy_contour(lf, contour, 0.0, length)
    sz_clean = to_unicode(row[u"size"]).replace(u"×", u"x")
    name = u"Швелер_гнутий_{0}_L{1}".format(sz_clean, int(round(length)))
    print("[BUILD] BentChannel {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, body)]


# ==============================================================================
# 4. НОВЕ КРІПЛЕННЯ: ФЛАНЦЕВІ, КОВПАЧКОВІ, САМОКОНТРЯЩІ, ПОТАЙНІ, УСТАНОВЧІ, АНКЕРИ
# ==============================================================================
def build_flange_bolt(lf, row, options):
    """Болт шестигранний з фланцем DIN 6921 (опорна площина Z=0, головка в [-k;0], стержень [0;L])."""
    opts = options or {}
    d_nom = req_float(row, u"d")
    s_flats = req_float(row, u"s")
    k_head = req_float(row, u"k")
    dc = req_float(row, u"dc")
    c_fl = req_float(row, u"c")
    length = float(opts.get("length", 50.0))
    if length <= 0.0:
        raise ValueError(u"Довжина болта L має бути > 0.")
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    Geo = _b.GeoPrimitives

    r_fl = 0.5 * dc
    r_hex_in = 0.5 * s_flats
    h_cone = min(k_head - c_fl - 0.5, max(0.8, 0.4 * (r_fl - r_hex_in)))
    fl_pts = [
        (0.0, 0.0), (r_fl, 0.0), (r_fl, -c_fl),
        (min(r_fl - 0.2, r_hex_in), -(c_fl + h_cone)), (0.0, -(c_fl + h_cone)),
    ]
    flange_disk = Geo.revolve_rz_profile(lf, fl_pts)
    hex_head = Geo.hex_prism(lf, s_flats, -k_head, -0.5 * c_fl)
    if lod == u"FULL":
        cutters = _b._build_hex_chamfer_cutters(lf, s_flats, -k_head, -0.5 * c_fl, cut_bottom=True, cut_top=False)
        hex_head.Subtract(Geo._body_list(cutters))
    shank = Geo.cylinder(lf, 0.5 * d_nom, -min(0.5, 0.5 * c_fl), length)
    flange_disk.Unite(Geo._body_list([hex_head, shank]))
    return [(u"Болт_фланц_{0}x{1}".format(to_unicode(row[u"size"]), int(round(length))), flange_disk)]


def build_flange_nut(lf, row, options):
    """Гайка шестигранна з фланцем DIN 6923 (опорна площина Z=0, висота [0; m])."""
    opts = options or {}
    d_nom = req_float(row, u"d")
    s_flats = req_float(row, u"s")
    m_h = req_float(row, u"m")
    dc = req_float(row, u"dc")
    c_fl = req_float(row, u"c")
    pitch = opt_float(row, u"pitch", 0.0, allow_zero=True)
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    Geo = _b.GeoPrimitives

    r_fl = 0.5 * dc
    r_hex_in = 0.5 * s_flats
    h_cone = min(m_h - c_fl - 0.5, max(0.8, 0.4 * (r_fl - r_hex_in)))
    fl_pts = [
        (0.0, 0.0), (r_fl, 0.0), (r_fl, c_fl),
        (min(r_fl - 0.2, r_hex_in), c_fl + h_cone), (0.0, c_fl + h_cone),
    ]
    body = Geo.revolve_rz_profile(lf, fl_pts)
    hex_b = Geo.hex_prism(lf, s_flats, 0.5 * c_fl, m_h)
    body.Unite(Geo._body_list([hex_b]))

    hole_d = max(0.5 * d_nom, d_nom - 1.0825 * pitch) if (lod == u"FULL" and pitch > 0) else d_nom
    cutters = [Geo.cylinder(lf, 0.5 * hole_d, -1.0, m_h + 1.0)]
    if lod == u"FULL":
        cutters.extend(_b._build_hex_chamfer_cutters(lf, s_flats, 0.0, m_h, cut_bottom=False, cut_top=True))
    body.Subtract(Geo._body_list(cutters))
    return [(u"Гайка_фланц_" + to_unicode(row[u"size"]), body)]


def build_cap_nut(lf, row, options):
    """Гайка ковпачкова ГОСТ 11860-85 / DIN 1587 (опорна площина Z=0, глухий купол до Z=h)."""
    opts = options or {}
    d_nom = req_float(row, u"d")
    s_flats = req_float(row, u"s")
    m_h = req_float(row, u"m")
    h_tot = req_float(row, u"h")
    dk = req_float(row, u"dk")
    t_bore = req_float(row, u"t_bore")
    pitch = opt_float(row, u"pitch", 0.0, allow_zero=True)
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    Geo = _b.GeoPrimitives

    r_dome = 0.5 * dk
    z_dome_c = max(m_h, h_tot - r_dome)
    n_arc = 10 if lod == u"FULL" else 6
    dome_pts = [(0.0, 0.5 * m_h), (r_dome, 0.5 * m_h), (r_dome, z_dome_c)]
    for k in range(1, n_arc + 1):
        ang = (0.5 * math.pi) * (float(k) / float(n_arc))
        r_p = 0.0 if k == n_arc else r_dome * math.cos(ang)
        z_p = z_dome_c + (h_tot - z_dome_c) * math.sin(ang)
        dome_pts.append((r_p, z_p))
    dome = Geo.revolve_rz_profile(lf, dome_pts)
    hex_b = Geo.hex_prism(lf, s_flats, 0.0, m_h)
    if lod == u"FULL":
        hex_b.Subtract(Geo._body_list(_b._build_hex_chamfer_cutters(lf, s_flats, 0.0, m_h, cut_bottom=True, cut_top=True)))
    hex_b.Unite(Geo._body_list([dome]))

    hole_d = max(0.5 * d_nom, d_nom - 1.0825 * pitch) if (lod == u"FULL" and pitch > 0) else d_nom
    bore = Geo.cylinder(lf, 0.5 * hole_d, -1.0, min(t_bore, h_tot - 1.5))
    hex_b.Subtract(Geo._body_list([bore]))
    return [(u"Гайка_ковп_" + to_unicode(row[u"size"]), hex_b)]


def build_lock_nut(lf, row, options):
    """Гайка самоконтряща з нейлоновим кільцем DIN 985 / ISO 10511."""
    opts = options or {}
    d_nom = req_float(row, u"d")
    s_flats = req_float(row, u"s")
    m_h = req_float(row, u"m")
    h_tot = req_float(row, u"h")
    pitch = opt_float(row, u"pitch", 0.0, allow_zero=True)
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    Geo = _b.GeoPrimitives

    r_col = 0.48 * s_flats
    z_cham = max(m_h, h_tot - 0.35 * (h_tot - m_h))
    col_pts = [
        (0.0, 0.5 * m_h), (r_col, 0.5 * m_h), (r_col, z_cham),
        (max(0.5 * d_nom + 0.5, r_col - 0.35 * (h_tot - m_h)), h_tot), (0.0, h_tot),
    ]
    collar = Geo.revolve_rz_profile(lf, col_pts)
    hex_b = Geo.hex_prism(lf, s_flats, 0.0, m_h)
    if lod == u"FULL":
        hex_b.Subtract(Geo._body_list(_b._build_hex_chamfer_cutters(lf, s_flats, 0.0, m_h, cut_bottom=True, cut_top=True)))
    hex_b.Unite(Geo._body_list([collar]))

    hole_d = max(0.5 * d_nom, d_nom - 1.0825 * pitch) if (lod == u"FULL" and pitch > 0) else d_nom
    hex_b.Subtract(Geo._body_list([Geo.cylinder(lf, 0.5 * hole_d, -1.0, h_tot + 1.0)]))
    return [(u"Гайка_самоконтр_" + to_unicode(row[u"size"]), hex_b)]


def build_countersunk_screw(lf, row, options):
    """Гвинт із потайною головкою 90° (ГОСТ 17475-80 / ISO 10642). Торець Z=0, довжина [0; L]."""
    opts = options or {}
    d_nom = req_float(row, u"d")
    dk = req_float(row, u"dk")
    k_head = req_float(row, u"k")
    s_sock = opt_float(row, u"s", 0.0, allow_zero=True)
    t_sock = opt_float(row, u"t", 0.0, allow_zero=True)
    d_eff = opt_float(row, u"d_eff", d_nom, allow_zero=False)
    length = resolve_effective_length("countersunk_screw", row, opts.get("length", 30.0))
    if length <= 0.0:
        raise ValueError(u"Довжина гвинта L має бути > 0.")
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    use_d_eff = bool(opts.get("use_d_eff", False))
    Geo = _b.GeoPrimitives
    r_head = 0.5 * dk
    r_sh = 0.5 * (d_eff if (lod == u"FEA" and use_d_eff) else d_nom)
    c_lip = min(0.3, 0.12 * k_head)
    pts = [
        (0.0, 0.0), (r_head, 0.0), (r_head, c_lip),
        (r_sh, k_head), (r_sh, length), (0.0, length),
    ]
    body = Geo.revolve_rz_profile(lf, pts)
    if lod == u"FULL" and s_sock > 0.5 and t_sock > 0.4:
        sock = Geo.hex_prism(lf, s_sock, -0.5, min(t_sock, k_head + 1.0))
        body.Subtract(Geo._body_list([sock]))
    return [(u"Гвинт_потайн_{0}x{1}".format(to_unicode(row[u"size"]), int(round(length))), body)]


def build_set_screw(lf, row, options):
    """Установчий гвинт без головки DIN 913 (плаский) / DIN 914 (конічний) / DIN 916 (кратерний)."""
    opts = options or {}
    d_nom = req_float(row, u"d")
    s_sock = req_float(row, u"s")
    t_sock = req_float(row, u"t")
    dp = opt_float(row, u"dp", 0.7 * d_nom, allow_zero=False)
    tip = to_unicode(row.get(u"tip", u"flat")).strip().lower()
    length = float(opts.get("length", 16.0))
    if length <= 0.0:
        raise ValueError(u"Довжина гвинта L має бути > 0.")
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    Geo = _b.GeoPrimitives

    r_out = 0.5 * d_nom
    r_tip = min(r_out - 0.2, 0.5 * dp)
    if tip == u"cone":
        h_cone = min(0.5 * length, r_out)
        pts = [(0.0, 0.0), (r_out, h_cone), (r_out, length), (0.0, length)]
        body = Geo.revolve_rz_profile(lf, pts)
    elif tip == u"cup" and lod == u"FULL":
        h_ch = min(0.2 * length, r_out - r_tip)
        pts = [
            (0.0, min(0.3 * d_nom, 0.25 * length)),
            (r_tip, 0.0), (r_out, h_ch), (r_out, length), (0.0, length),
        ]
        body = Geo.revolve_rz_profile(lf, pts)
    else:
        h_ch = min(0.18 * length, max(0.2, r_out - r_tip))
        pts = [(0.0, 0.0), (r_tip, 0.0), (r_out, h_ch), (r_out, length), (0.0, length)]
        body = Geo.revolve_rz_profile(lf, pts)

    if lod == u"FULL" and s_sock < d_nom - 0.4:
        d_sock = min(t_sock, 0.55 * length)
        if d_sock > 0.5:
            body.Subtract(Geo._body_list([Geo.hex_prism(lf, s_sock, length - d_sock, length + 0.5)]))
    return [(u"Гвинт_устан_{0}x{1}".format(to_unicode(row[u"size"]), int(round(length))), body)]


def build_anchor_bolt(lf, row, options):
    """
    Фундаментний (анкерний) болт ГОСТ 24379.1-2012:
    Z = 0 — верх фундаменту; вільний різьбовий виліт у [0; +l_top], заглиблена частина в [-l_emb; 0].
    Опції: with_kit (гайки + шайба), split_pretension (розріз стержня для Bolt Pretension).
    """
    sw = make_stopwatch()
    opts = options or {}
    d_nom = req_float(row, u"d")
    btype = to_unicode(row.get(u"bolt_type", u"straight")).strip().lower()
    raw_len = opts.get("length", opt_float(row, u"def_len", 600.0, allow_zero=False))
    l_tot = resolve_effective_length("anchor_bolt", row, raw_len)
    l_thr = opt_float(row, u"l_thread", 150.0, allow_zero=False)
    with_kit = bool(opts.get("aux_opt1", True))
    split_pt = True

    Geo = _b.GeoPrimitives
    LF = _b.LocalFrame
    r_sh = 0.5 * d_nom
    l_top = min(l_thr, 0.40 * l_tot)
    l_emb = max(40.0, l_tot - l_top)

    items = []
    if btype == u"hook":
        r_bend = max(r_sh + 2.0, opt_float(row, u"hook_r", 2.0 * d_nom, allow_zero=False))
        tail = opt_float(row, u"hook_tail", 4.0 * d_nom, allow_zero=False)
        l_emb = max(l_emb, r_bend + r_sh + 2.0 * d_nom)
        z_bend = -(l_emb - r_bend - r_sh)
        rod = Geo.cylinder(lf, r_sh, z_bend - 0.1, l_top)
        # 90-градусний згин у площині XZ в бік +X (z_local=-lf.y, x_local=-lf.x, y_local=-lf.z)
        lf_arc = LF(
            (lf.o[0] + r_bend * lf.x[0] + z_bend * lf.z[0],
             lf.o[1] + r_bend * lf.x[1] + z_bend * lf.z[1],
             lf.o[2] + r_bend * lf.x[2] + z_bend * lf.z[2]),
            (-lf.y[0], -lf.y[1], -lf.y[2]), (-lf.x[0], -lf.x[1], -lf.x[2])
        )
        bend = Geo.revolve_disk_arc(lf_arc, r_bend, r_sh, 0.5 * math.pi)
        lf_tail = LF(
            (lf.o[0] + r_bend * lf.x[0] + (z_bend - r_bend) * lf.z[0],
             lf.o[1] + r_bend * lf.x[1] + (z_bend - r_bend) * lf.z[1],
             lf.o[2] + r_bend * lf.x[2] + (z_bend - r_bend) * lf.z[2]),
            lf.x, lf.z
        )
        tail_b = Geo.cylinder(lf_tail, r_sh, -0.2, tail)
        rod.Unite(Geo._body_list([bend, tail_b]))
    else:
        rod = Geo.cylinder(lf, r_sh, -l_emb, l_top)

    # Розріз верхньої вільної частини стержня під Bolt Pretension (на Z = 0 і на рівні шайби)
    wash_t = opt_float(row, u"wash_t", 6.0, allow_zero=False)
    if split_pt and l_top > wash_t + 10.0:
        rod = Geo.split_shank_faces(lf, rod, r_sh, [0.0, wash_t])

    items.append((u"Анкер_{0}x{1}".format(to_unicode(row[u"size"]), int(round(l_tot))), rod))

    if btype == u"plate":
        pb = opt_float(row, u"plate_b", 4.0 * d_nom, allow_zero=False)
        pt = opt_float(row, u"plate_t", 16.0, allow_zero=False)
        pd1 = opt_float(row, u"plate_d1", d_nom + 6.0, allow_zero=False)
        nut_s = opt_float(row, u"nut_s", 1.5 * d_nom, allow_zero=False)
        nut_m = opt_float(row, u"nut_m", 0.85 * d_nom, allow_zero=False)
        l_emb_p = max(l_emb, nut_m + pt + 2.0 * d_nom)
        z_plate_bot = -l_emb_p + nut_m + 5.0
        plate = Geo.box(lf, -0.5 * pb, 0.5 * pb, -0.5 * pb, 0.5 * pb, z_plate_bot, z_plate_bot + pt)
        plate.Subtract(Geo._body_list([Geo.cylinder(lf, 0.5 * pd1, z_plate_bot - 1.0, z_plate_bot + pt + 1.0)]))
        items.append((u"Плита_анкерна_{0}x{1}".format(_fmt_short(pb), _fmt_short(pt)), plate))
        # Нижня гайка під плитою
        nut_lo = Geo.hex_prism(lf, nut_s, z_plate_bot - nut_m, z_plate_bot)
        nut_lo.Subtract(Geo._body_list([Geo.cylinder(lf, r_sh, z_plate_bot - nut_m - 1.0, z_plate_bot + 1.0)]))
        items.append((u"Гайка_нижня_" + to_unicode(row[u"size"]), nut_lo))

    if with_kit:
        w_dout = opt_float(row, u"wash_dout", 2.4 * d_nom, allow_zero=False)
        nut_s = opt_float(row, u"nut_s", 1.5 * d_nom, allow_zero=False)
        nut_m = opt_float(row, u"nut_m", 0.85 * d_nom, allow_zero=False)
        washer = Geo.hollow_cylinder(lf, 0.5 * (d_nom + 2.0), 0.5 * w_dout, 0.0, wash_t)
        items.append((u"Шайба_фунд_" + to_unicode(row[u"size"]), washer))
        for idx, z_n in enumerate((wash_t, wash_t + nut_m), start=1):
            nb = Geo.hex_prism(lf, nut_s, z_n, z_n + nut_m)
            nb.Subtract(Geo._body_list([Geo.cylinder(lf, r_sh, z_n - 1.0, z_n + nut_m + 1.0)]))
            items.append((u"Гайка_{0}_{1}".format(idx, to_unicode(row[u"size"])), nb))

    print("[BUILD] AnchorBolt {0}: {1} ms".format(to_unicode(row[u"size"]), sw.ElapsedMilliseconds))
    return items


# ==============================================================================
# 5. ДЕТАЛІ ВАЛІВ: ШПОНКИ, ШТИФТИ, СТОПОРНІ КІЛЬЦЯ
# ==============================================================================
def build_parallel_key(lf, row, options):
    """Шпонка призматична ГОСТ 23360-78 / DIN 6885 (Вик. А скруглені торці / Вик. Б плоскі)."""
    opts = options or {}
    b_w = req_float(row, u"b")
    h_v = req_float(row, u"h")
    length = resolve_effective_length("parallel_key", row, opts.get("length", opt_float(row, u"def_len", 45.0, allow_zero=False)))
    variant = to_unicode(opts.get("variant", u"A")).strip().upper()
    Geo = _b.GeoPrimitives

    if variant == u"B":
        body = Geo.box(lf, -0.5 * b_w, 0.5 * b_w, -0.5 * h_v, 0.5 * h_v, 0.0, length)
    else:
        # Стадіонний контур у площині XZ (X ∈ [-b/2..b/2], Z ∈ [0..L]), витягнутий уздовж Y ∈ [-h/2..+h/2]
        r = 0.5 * b_w
        lf_xz = lf.xz_plane_frame()  # local X=lf.x, local Y=lf.z, local Z=-lf.y
        contour = [
            ("line", (r, r), (r, length - r)),
            ("arc", 0.0, length - r, r, 0.0, math.pi),
            ("line", (-r, length - r), (-r, r)),
            ("arc", 0.0, r, r, math.pi, 2.0 * math.pi),
        ]
        body = Geo.extrude_xy_contour(lf_xz, contour, -0.5 * h_v, 0.5 * h_v)

    name = u"Шпонка_{0}x{1}x{2}".format(_fmt_short(b_w), _fmt_short(h_v), int(round(length)))
    return [(name, body)]


def build_dowel_pin(lf, row, options):
    """Штифт циліндричний ГОСТ 3128-70 / ISO 2338."""
    opts = options or {}
    d_nom = req_float(row, u"d")
    c_val = opt_float(row, u"c", 0.12 * d_nom, allow_zero=True)
    length = float(opts.get("length", opt_float(row, u"def_len", 36.0, allow_zero=False)))
    if length <= 0.0:
        raise ValueError(u"Довжина штифта L має бути > 0.")
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    Geo = _b.GeoPrimitives

    r = 0.5 * d_nom
    if lod == u"FULL" and c_val > 0.1 and 2.0 * c_val < length - 0.5 and c_val < r - 0.1:
        pts = [
            (0.0, 0.0), (r - c_val, 0.0), (r, c_val),
            (r, length - c_val), (r - c_val, length), (0.0, length),
        ]
        body = Geo.revolve_rz_profile(lf, pts)
    else:
        body = Geo.cylinder(lf, r, 0.0, length)
    return [(u"Штифт_{0}x{1}".format(_fmt_short(d_nom), int(round(length))), body)]


def build_circlip(lf, row, options):
    """Стопорне кільце ГОСТ 13942 (DIN 471 зовнішнє) / ГОСТ 13943 (DIN 472 внутрішнє)."""
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    rkind = to_unicode(row.get(u"ring_kind", u"external")).strip().lower()
    d_in = req_float(row, u"d_in")
    d_out = req_float(row, u"d_out")
    s_th = req_float(row, u"s")
    b_lug = opt_float(row, u"b_lug", 4.0, allow_zero=False)
    d_hole = opt_float(row, u"d_hole", 2.0, allow_zero=False)
    Geo = _b.GeoPrimitives

    r_in = 0.5 * d_in
    r_out = 0.5 * d_out
    gap_half = math.radians(14.0)
    body = Geo.annular_sector(lf, r_in, r_out, gap_half, 2.0 * math.pi - gap_half, 0.0, s_th)

    if lod == u"FULL":
        r_lug = max(0.5 * d_hole + 0.8, 0.55 * b_lug)
        r_lc = (r_out + 0.15 * r_lug) if rkind == u"external" else max(r_lug + 0.5, r_in - 0.15 * r_lug)
        min_half_ang = math.asin(min(0.95, (r_lug + 0.75) / max(r_lc, r_lug + 1.0)))
        ang_off = max(gap_half + math.radians(6.0), min_half_ang)
        for sgn in (1.0, -1.0):
            ang = sgn * ang_off
            lx = r_lc * math.cos(ang)
            ly = r_lc * math.sin(ang)
            lug = Geo.cylinder(lf, r_lug, 0.0, s_th, lx, ly)
            body.Unite(Geo._body_list([lug]))
            hole = Geo.cylinder(lf, 0.5 * d_hole, -0.5, s_th + 0.5, lx, ly)
            body.Subtract(Geo._body_list([hole]))

    tag = u"зовн" if rkind == u"external" else u"внутр"
    return [(u"Кільце_стоп_{0}_Ø{1}".format(tag, _fmt_short(req_float(row, u"d_nom"))), body)]


# ==============================================================================
# 6. ОБЛАДНАННЯ: ПІДШИПНИКИ, БОБИШКИ, ХОМУТИ, ВУШКА, ЛАПИ, СІДЛОВІ ОПОРИ
# ==============================================================================
def build_rolling_bearing(lf, row, options):
    """
    Підшипник кочення кульковий радіальний (ГОСТ 8338-75 / ISO 15):
    - variant='solid': суцільне розрахункове кільце d×D×B (під Ansys Rotor/Joint);
    - variant='rings_block': 3 тіла (внутр. кільце + еквівалентний блок кочення + зовн. кільце);
    - variant='detailed': внутр. і зовн. кільця з тороїдальними доріжками кочення й фасками r
      та масив точних аналітичних кульок (без фасетування).
    """
    sw = make_stopwatch()
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    variant = to_unicode(opts.get("variant", u"solid")).strip().lower()
    code = to_unicode(row.get(u"code", u"6208"))
    d_in = req_float(row, u"d")
    d_out = req_float(row, u"D")
    b_w = req_float(row, u"B")
    r_ch = opt_float(row, u"r", 1.0, allow_zero=True)
    Geo = _b.GeoPrimitives

    r_i = 0.5 * d_in
    r_o = 0.5 * d_out
    dr = r_o - r_i

    def _ring_body(ri, ro, ch_in=0.0, ch_out=0.0):
        c_in = min(float(ch_in), 0.30 * b_w, 0.35 * (ro - ri)) if ch_in > 0.12 else 0.0
        c_out = min(float(ch_out), 0.30 * b_w, 0.35 * (ro - ri)) if ch_out > 0.12 else 0.0
        if c_in <= 0.0 and c_out <= 0.0:
            return Geo.hollow_cylinder(lf, ri, ro, 0.0, b_w)
        pts = []
        if c_in > 0.0:
            pts.append((ri + c_in, 0.0))
        else:
            pts.append((ri, 0.0))
        if c_out > 0.0:
            pts.extend([(ro - c_out, 0.0), (ro, c_out), (ro, b_w - c_out), (ro - c_out, b_w)])
        else:
            pts.extend([(ro, 0.0), (ro, b_w)])
        if c_in > 0.0:
            pts.extend([(ri + c_in, b_w), (ri, b_w - c_in), (ri, c_in)])
        else:
            pts.extend([(ri, b_w)])
        return Geo.revolve_rz_profile(lf, pts)

    ch_mount = r_ch if (lod == u"FULL" and r_ch > 0.15) else 0.0

    if variant == u"solid":
        return [(u"Підшипник_" + code, _ring_body(r_i, r_o, ch_in=ch_mount, ch_out=ch_mount))]

    if variant == u"rings_block":
        r_m1 = r_i + 0.30 * dr
        r_m2 = r_o - 0.30 * dr
        inner_ring = _ring_body(r_i, r_m1, ch_in=ch_mount, ch_out=0.0)
        outer_ring = _ring_body(r_m2, r_o, ch_in=0.0, ch_out=ch_mount)
        mid_block = Geo.hollow_cylinder(lf, r_m1, r_m2, 0.10 * b_w, 0.90 * b_w)
        return [
            (u"Кільце_внутр_" + code, inner_ring),
            (u"Блок_кочення_" + code, mid_block),
            (u"Кільце_зовн_" + code, outer_ring),
        ]

    # Detailed: реалістичні кільця з тороїдальними доріжками кочення + гладкі сферичні кульки
    r_pitch = 0.5 * (r_i + r_o)
    r_ball = min(0.36 * b_w, 0.29 * dr)
    r_groove = r_ball * 1.02

    # Бортики доріжок кочення (залишаємо достатню товщину стінки під дном жолоба)
    r_in_land = min(r_pitch - 0.56 * r_ball, r_o - 0.5 * dr - 0.5 * r_ball)
    r_in_land = max(r_i + 0.28 * dr, r_in_land)
    r_out_land = max(r_pitch + 0.56 * r_ball, r_i + 0.5 * dr + 0.5 * r_ball)
    r_out_land = min(r_o - 0.28 * dr, r_out_land)

    ch_det = min(r_ch, 0.22 * b_w, 0.16 * dr) if r_ch > 0.15 else 0.0
    ch_shld = (0.35 * ch_det) if (lod == u"FULL" and ch_det > 0.3) else 0.0
    inner_ring = _ring_body(r_i, r_in_land, ch_in=ch_det, ch_out=ch_shld)
    outer_ring = _ring_body(r_out_land, r_o, ch_in=ch_shld, ch_out=ch_det)

    # Виріз тороїдальних доріжок кочення на обох кільцях
    if r_pitch > r_groove + 0.2 and (r_pitch - r_groove) > (r_i + 0.3) and (r_pitch + r_groove) < (r_o - 0.3):
        lf_mid = _b.LocalFrame(
            (lf.o[0] + 0.5 * b_w * lf.z[0],
             lf.o[1] + 0.5 * b_w * lf.z[1],
             lf.o[2] + 0.5 * b_w * lf.z[2]),
            lf.z, lf.x
        )
        groove_torus = Geo.revolve_disk_arc(lf_mid, r_pitch, r_groove, 2.0 * math.pi)
        inner_ring.Subtract(Geo._body_list([groove_torus.Copy()]))
        outer_ring.Subtract(Geo._body_list([groove_torus]))

    # Точні сферичні кульки (без фасетування)
    n_balls = max(7, min(14, int(round(2.0 * math.pi * r_pitch / max(1.0, 3.3 * r_ball)))))
    ball_proto = Geo.sphere(lf, r_ball, 0.0, 0.0, 0.5 * b_w)
    balls = Geo.clone_body_circle(lf, ball_proto, r_pitch, n_balls, half_step=False)

    res = [
        (u"Кільце_внутр_" + code, inner_ring),
        (u"Кільце_зовн_" + code, outer_ring),
    ]
    for idx, bb in enumerate(balls, start=1):
        res.append((u"Кулька_{0}_{1}".format(code, idx), bb))
    print("[BUILD] Bearing {0} ({1}, {2} balls): {3} ms".format(code, variant, n_balls, sw.ElapsedMilliseconds))
    return res


def build_instrument_boss(lf, row, options):
    """Бобишка приварна під КВПіА (АТК 26-18-5-93 / ОСТ 26-2040). Пряма 90° або скошена 45°."""
    opts = options or {}
    d_out = req_float(row, u"D_out")
    d_thr = req_float(row, u"d_thread")
    d_bore = req_float(row, u"d_bore")
    h_thr = req_float(row, u"h_thread")
    variant = to_unicode(opts.get("variant", u"straight")).strip().lower()
    raw_len = opts.get("length", opt_float(row, u"def_len", 60.0, allow_zero=False))
    h_len = resolve_effective_length("instrument_boss", row, raw_len, variant)
    Geo = _b.GeoPrimitives
    r_o = 0.5 * d_out
    r_t = 0.5 * d_thr
    r_b = 0.5 * d_bore
    pts = [
        (r_b, 0.0), (r_o, 0.0), (r_o, h_len),
        (r_t, h_len), (r_t, h_len - h_thr), (r_b, h_len - h_thr - 2.0),
    ]
    body = Geo.revolve_rz_profile(lf, pts)

    if variant == u"angled45":
        # Зріз основи під 45° для похилого монтажу термометра
        lf_cut = _b.LocalFrame(
            (lf.o[0] + 0.5 * d_out * lf.z[0],
             lf.o[1] + 0.5 * d_out * lf.z[1],
             lf.o[2] + 0.5 * d_out * lf.z[2]),
            (lf.z[0] - lf.x[0], lf.z[1] - lf.x[1], lf.z[2] - lf.x[2]),
            lf.y
        )
        cutter = Geo.box(lf_cut, -d_out, d_out, -d_out, d_out, -2.0 * d_out, 0.0)
        body.Subtract(Geo._body_list([cutter]))

    th_lbl = to_unicode(row.get(u"thread_lbl", u"M20")).replace(u"/", u"-")
    return [(u"Бобишка_{0}_L{1}".format(th_lbl, int(round(h_len))), body)]


def build_pipe_clamp(lf, row, options):
    """Хомут трубний (U-подібна скоба) ГОСТ 24137-80. Центр труби в (0,0,0), вісь труби вздовж Y."""
    opts = options or {}
    d_rod = req_float(row, u"d_rod")
    c_span = req_float(row, u"C_span")
    h_leg = req_float(row, u"H_leg")
    with_kit = bool(opts.get("aux_opt1", True))
    Geo = _b.GeoPrimitives

    r_bend = 0.5 * c_span
    r_wire = 0.5 * d_rod
    # Верхня дуга 180° у площині XZ (навколо осі +Y від +X через +Z до -X)
    lf_arc = lf.xz_plane_frame()
    u_body = Geo.revolve_disk_arc(lf_arc, r_bend, r_wire, math.pi)
    leg_r = Geo.cylinder(lf, r_wire, -h_leg, 0.2, r_bend, 0.0)
    leg_l = Geo.cylinder(lf, r_wire, -h_leg, 0.2, -r_bend, 0.0)
    u_body.Unite(Geo._body_list([leg_r, leg_l]))

    dn_s = to_unicode(row.get(u"dn", u""))
    items = [(u"Хомут_DN{0}_M{1}".format(dn_s, _fmt_short(d_rod)), u_body)]

    if with_kit:
        nut_s = opt_float(row, u"nut_s", 1.5 * d_rod, allow_zero=False)
        nut_m = opt_float(row, u"nut_m", 0.8 * d_rod, allow_zero=False)
        w_dout = opt_float(row, u"wash_dout", 2.0 * d_rod, allow_zero=False)
        w_t = opt_float(row, u"wash_t", 2.0, allow_zero=False)
        z_w = -h_leg + 2.0 * nut_m + 6.0
        for side_i, cx in enumerate((-r_bend, r_bend), start=1):
            wb = Geo.hollow_cylinder(lf, 0.5 * (d_rod + 1.0), 0.5 * w_dout, z_w, z_w + w_t, cx, 0.0)
            items.append((u"Шайба_{0}".format(side_i), wb))
            for ni, zn in enumerate((z_w - nut_m, z_w - 2.0 * nut_m), start=1):
                nb = Geo.hex_prism(lf, nut_s, zn, zn + nut_m, cx, 0.0)
                nb.Subtract(Geo._body_list([Geo.cylinder(lf, r_wire, zn - 1.0, zn + nut_m + 1.0, cx, 0.0)]))
                items.append((u"Гайка_{0}_{1}".format(side_i, ni), nb))

    return items


def build_lifting_lug(lf, row, options):
    """Монтажне стропове вушко ГОСТ 13716-73 / АТК 24.200.01-90 (основа Z=0, вушко в +Z)."""
    opts = options or {}
    b_base = req_float(row, u"B_base")
    h_c = req_float(row, u"H_center")
    r_top = req_float(row, u"R_top")
    d_eye = req_float(row, u"d_eye")
    s_th = req_float(row, u"S_thick")
    with_pad = bool(opts.get("aux_opt1", True))
    Geo = _b.GeoPrimitives

    # Контур вушка в площині XZ (витягуємо вздовж Y ∈ [-S/2; +S/2])
    lf_xz = lf.xz_plane_frame()
    hb = 0.5 * b_base
    dist_t = math.hypot(hb, h_c)
    th = (math.atan2(-h_c, hb) + math.acos(r_top / dist_t)) if dist_t > (r_top + 1e-3) else 0.0
    tx = r_top * math.cos(th)
    ty = h_c + r_top * math.sin(th)
    contour = [
        ("line", (-hb, 0.0), (hb, 0.0)),
        ("line", (hb, 0.0), (tx, ty)),
        ("arc", 0.0, h_c, r_top, th, math.pi - th),
        ("line", (-tx, ty), (-hb, 0.0)),
    ]
    ear = Geo.extrude_xy_contour(lf_xz, contour, -0.5 * s_th, 0.5 * s_th)
    hole = Geo.cylinder(lf_xz, 0.5 * d_eye, -0.5 * s_th - 2.0, 0.5 * s_th + 2.0, 0.0, h_c)
    ear.Subtract(Geo._body_list([hole]))

    q_s = _fmt_short(req_float(row, u"q_ton"))
    items = [(u"Вушко_Q{0}т".format(q_s), ear)]
    if with_pad:
        pl = opt_float(row, u"pad_L", 1.5 * b_base, allow_zero=False)
        pb = opt_float(row, u"pad_B", 0.9 * b_base, allow_zero=False)
        ps = opt_float(row, u"pad_s", 0.6 * s_th, allow_zero=False)
        pad = Geo.box(lf, -0.5 * pl, 0.5 * pl, -0.5 * pb, 0.5 * pb, -ps, 0.0)
        items.append((u"Підкладний_лист_Q{0}т".format(q_s), pad))
    return items


def build_vessel_lug(lf, row, options):
    """Опорна лапа вертикального апарата АТК 24.200.03-90 (Тип 1 зварна, основа Z=0, стінка X=0)."""
    opts = options or {}
    B = req_float(row, u"B")
    L_out = req_float(row, u"L_out")
    H = req_float(row, u"H")
    s_rib = req_float(row, u"s_rib")
    s_base = req_float(row, u"s_base")
    s_pad = req_float(row, u"s_pad")
    d_bolt = req_float(row, u"d_bolt")
    rib_gap = req_float(row, u"rib_gap")
    with_pad = bool(opts.get("aux_opt1", True))
    Geo = _b.GeoPrimitives

    # 1. Опорна плита Z ∈ [0; s_base], X ∈ [0; L_out], Y ∈ [-B/2; +B/2]
    base = Geo.box(lf, 0.0, L_out, -0.5 * B, 0.5 * B, 0.0, s_base)
    bolt_x = 0.55 * L_out
    base.Subtract(Geo._body_list([Geo.cylinder(lf, 0.5 * d_bolt, -1.0, s_base + 1.0, bolt_x, 0.0)]))

    # 2. Два вертикальні ребра (косинки) в площині XZ
    lf_xz = lf.xz_plane_frame()
    rib_pts = [(0.0, s_base - 0.5), (L_out, s_base - 0.5), (L_out, s_base + 0.15 * H), (0.28 * L_out, H), (0.0, H)]
    y_rib = min(0.5 * B - s_rib, 0.5 * rib_gap)
    rib1 = Geo.extrude_polygon_xy(lf_xz, rib_pts, y_rib, y_rib + s_rib)
    rib2 = Geo.extrude_polygon_xy(lf_xz, rib_pts, -(y_rib + s_rib), -y_rib)
    base.Unite(Geo._body_list([rib1, rib2]))

    # 3. Верхня полка
    top_shelf = Geo.box(lf, 0.0, 0.30 * L_out, -(y_rib + s_rib), y_rib + s_rib, H - s_rib, H)
    base.Unite(Geo._body_list([top_shelf]))

    q_s = to_unicode(row.get(u"load_kn", u""))
    items = [(u"Опора_лапа_Q{0}кН".format(q_s), base)]

    if with_pad:
        pad_h = H + 60.0
        pad_b = B + 60.0
        pad = Geo.box(lf, -s_pad, 0.0, -0.5 * pad_b, 0.5 * pad_b, -20.0, pad_h - 20.0)
        items.append((u"Підкладний_лист_Q{0}кН".format(q_s), pad))
    return items


def build_saddle_support(lf, row, options):
    """
    Сідлова опора горизонтального апарата ОСТ 26-2091-93 (кут обхвату 120°):
    - Z = 0: опорна плита; вісь апарата паралельна Y на висоті Z = H_center.
    - Опція aux_opt1: радіусний підкладний лист на корпус як окреме тіло для FEA-контакту.
    """
    opts = options or {}
    d_ves = req_float(row, u"D_vessel")
    h_c = req_float(row, u"H_center")
    b_w = req_float(row, u"B_width")
    l_base = req_float(row, u"L_base")
    s_base = req_float(row, u"s_base")
    s_web = req_float(row, u"s_web")
    s_rib = req_float(row, u"s_rib")
    s_pad = req_float(row, u"s_pad")
    b_pad = req_float(row, u"b_pad")
    d_bolt = req_float(row, u"d_bolt")
    n_bolts = req_int(row, u"n_bolts", min_val=2)
    with_pad = bool(opts.get("aux_opt1", True))
    Geo = _b.GeoPrimitives

    r_ves = 0.5 * d_ves
    r_cradle = r_ves + (s_pad if with_pad else 0.0)
    r_wrap_out = r_cradle + s_web
    h_top = h_c - r_cradle * math.cos(math.radians(60.0))

    # 1. Опорна плита Z ∈ [0; s_base] з отворами під фундаментні болти
    saddle = Geo.box(lf, -0.5 * b_w, 0.5 * b_w, -0.5 * l_base, 0.5 * l_base, 0.0, s_base)
    bx_off = 0.5 * b_w - max(30.0, 1.5 * d_bolt)
    by_off = 0.5 * l_base - max(25.0, 1.3 * d_bolt)
    bolt_cutters = []
    if n_bolts <= 2:
        by_2 = min(by_off, 0.5 * s_web + 0.5 * d_bolt + 10.0)
        for sx in (-1.0, 1.0):
            bolt_cutters.append(Geo.cylinder(lf, 0.5 * d_bolt, -1.0, s_base + 1.0, sx * bx_off, sx * by_2))
    else:
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                bolt_cutters.append(Geo.cylinder(lf, 0.5 * d_bolt, -1.0, s_base + 1.0, sx * bx_off, sy * by_off))
    saddle.Subtract(Geo._body_list(bolt_cutters))

    # 2. Центральна вертикальна стінка + бічні ребра, підрізані циліндром обичайки
    h_web_top = h_top + 0.5 * s_web
    x_wrap_out = r_wrap_out * math.sin(math.radians(60.0))
    rib_rx = min(0.5 * b_w - 0.5 * s_rib, max(s_rib, x_wrap_out - 0.5 * s_rib))
    web_half = min(0.5 * b_w, x_wrap_out)
    web = Geo.box(lf, -web_half, web_half, -0.5 * s_web, 0.5 * s_web, s_base - 0.5, h_web_top)
    ribs = [web]
    for sx in (-1.0, 1.0):
        rx = sx * rib_rx
        ribs.append(Geo.box(lf, rx - 0.5 * s_rib, rx + 0.5 * s_rib, -0.5 * l_base, 0.5 * l_base, s_base - 0.5, h_web_top))
    if d_ves >= 1000.0:
        for sx in (-0.33, 0.33):
            rx = sx * min(b_w, 2.0 * x_wrap_out)
            ribs.append(Geo.box(lf, rx - 0.5 * s_rib, rx + 0.5 * s_rib, -0.5 * l_base, 0.5 * l_base, s_base - 0.5, h_web_top))

    saddle.Unite(Geo._body_list(ribs))

    # Підрізка сідла по радіусу обичайки (вісь циліндра паралельна Y, центр у (0, 0, h_c))
    lf_ves = lf.xz_plane_frame(
        (lf.o[0] + h_c * lf.z[0], lf.o[1] + h_c * lf.z[1], lf.o[2] + h_c * lf.z[2])
    )
    ves_cut = Geo.cylinder(lf_ves, r_cradle, -b_pad, b_pad)
    saddle.Subtract(Geo._body_list([ves_cut]))

    # 3. Дуговий опорний пояс сідла (120°, кут навколо -Z = -pi/2 в площині XZ)
    a0 = -0.5 * math.pi - math.radians(60.0)
    a1 = -0.5 * math.pi + math.radians(60.0)
    wrap_sheet = Geo.annular_sector(lf_ves, r_cradle, r_wrap_out, a0, a1, -0.5 * l_base, 0.5 * l_base)
    saddle.Unite(Geo._body_list([wrap_sheet]))

    d_s = _fmt_short(d_ves)
    items = [(u"Опора_сідлова_D" + d_s, saddle)]

    if with_pad:
        a0_p = -0.5 * math.pi - math.radians(65.0)
        a1_p = -0.5 * math.pi + math.radians(65.0)
        pad = Geo.annular_sector(lf_ves, r_ves, r_ves + s_pad, a0_p, a1_p, -0.5 * b_pad, 0.5 * b_pad)
        items.append((u"Підкладний_лист_D" + d_s, pad))

    return items


EXTRA_BUILDER_REGISTRY = {
    "eccentric_reducer": build_eccentric_reducer,
    "standalone_gasket": build_standalone_gasket,
    "steel_bent_channel": build_steel_bent_channel,
    "flange_bolt": build_flange_bolt,
    "flange_nut": build_flange_nut,
    "cap_nut": build_cap_nut,
    "lock_nut": build_lock_nut,
    "countersunk_screw": build_countersunk_screw,
    "set_screw": build_set_screw,
    "anchor_bolt": build_anchor_bolt,
    "parallel_key": build_parallel_key,
    "dowel_pin": build_dowel_pin,
    "circlip": build_circlip,
    "rolling_bearing": build_rolling_bearing,
    "instrument_boss": build_instrument_boss,
    "pipe_clamp": build_pipe_clamp,
    "lifting_lug": build_lifting_lug,
    "vessel_lug": build_vessel_lug,
    "saddle_support": build_saddle_support,
}