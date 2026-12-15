# -*- coding: utf-8 -*-
"""
Векторні 2D-рендерери (GDI+) для нових стандартів обладнання АЕС (v0.18.0):
power_stud, seismic_anchor, branch_nozzle, ribbed_flat_cap, anchor_plate,
tubular_leg_support, skirt_support, vessel_nozzle_assembly, vessel_manway.
"""

import math
import clr

clr.AddReference("System.Drawing")
import System.Drawing as Drawing

from sp_lib.core import to_unicode, fmt_num_ua, resolve_effective_length
from sp_lib.preview import UITheme


def _draw_badge(g, ctx, text, x_pt, y_pt):
    g.DrawString(to_unicode(text), ctx["font_sub"], ctx["brush_muted"], Drawing.PointF(float(x_pt), float(y_pt)), ctx["sf_center"])


def _dim_h(R, g, ctx, x1, x2, y_dim, y_ref, text, text_above=True):
    R._draw_dim_h(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], ctx["sf_center"],
                  x1, x2, y_dim, y_ref, y_ref, text, text_above=text_above)


def _dim_v(R, g, ctx, x_dim, y1, y2, x_ref, text, text_left=False):
    sf = Drawing.StringFormat()
    sf.Alignment = Drawing.StringAlignment.Far if text_left else Drawing.StringAlignment.Near
    try:
        R._draw_dim_v(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], sf,
                      y1, y2, x_dim, x_ref, x_ref, text, text_left=text_left)
    finally:
        sf.Dispose()


def render_npp(R, g, w, h, builder_key, row, lod, length_val, extra, ctx):
    """Диспетчер 2D-ескізів для білдерів із builders_npp. Повертає True, якщо відмальовано."""
    if builder_key == "power_stud":
        _draw_power_stud(R, g, w, h, row, length_val, extra, ctx)
        return True
    if builder_key == "seismic_anchor":
        _draw_seismic_anchor(R, g, w, h, row, length_val, extra, ctx)
        return True
    if builder_key == "branch_nozzle":
        _draw_branch_nozzle(R, g, w, h, row, length_val, extra, ctx)
        return True
    if builder_key == "ribbed_flat_cap":
        _draw_ribbed_flat_cap(R, g, w, h, row, extra, ctx)
        return True
    if builder_key == "anchor_plate":
        _draw_anchor_plate(R, g, w, h, row, extra, ctx)
        return True
    if builder_key == "tubular_leg_support":
        _draw_tubular_leg_support(R, g, w, h, row, length_val, extra, ctx)
        return True
    if builder_key == "skirt_support":
        _draw_skirt_support(R, g, w, h, row, length_val, extra, ctx)
        return True
    if builder_key == "vessel_nozzle_assembly":
        _draw_vessel_nozzle_assembly(R, g, w, h, row, length_val, extra, ctx)
        return True
    if builder_key == "vessel_manway":
        _draw_vessel_manway(R, g, w, h, row, length_val, extra, ctx)
        return True
    return False


def _draw_power_stud(R, g, w, h, row, length_val, extra, ctx):
    d_nom = R._safe_num(row, u"d", 24.0)
    d_waist = R._safe_num(row, u"d_waist", d_nom)
    d_hole = R._safe_num(row, u"d_hole", 0.0)
    b_thr = R._safe_num(row, u"b_thr", 2.0 * d_nom)
    variant = to_unicode(extra.get("variant", u"default")).strip().lower()
    eff_l = resolve_effective_length("power_stud", row, length_val if length_val > 0 else R._safe_num(row, u"def_len", 140.0), variant)

    if variant == u"solid":
        d_hole = 0.0
    elif variant == u"hollow" and d_hole <= 0.1:
        d_hole = max(4.0, 0.25 * d_nom)
    if d_hole >= d_waist - 2.0:
        d_hole = 0.0

    cy = 0.54 * float(h)
    x_l = 42.0
    x_r = float(w) - 36.0
    span = max(80.0, x_r - x_l)
    sc_y = min(1.5, (float(h) * 0.34) / max(10.0, d_nom))
    hr_nom = 0.5 * d_nom * sc_y
    hr_w = 0.5 * d_waist * sc_y
    hr_h = 0.5 * d_hole * sc_y
    b_px = min(0.32 * span, (b_thr / max(1.0, eff_l)) * span)
    t_px = 7.0 if d_waist < d_nom - 0.1 else 0.0

    pts_out = R._pts([
        (x_l, cy - hr_nom),
        (x_l + b_px, cy - hr_nom),
        (x_l + b_px + t_px, cy - hr_w),
        (x_r - b_px - t_px, cy - hr_w),
        (x_r - b_px, cy - hr_nom),
        (x_r, cy - hr_nom),
        (x_r, cy + hr_nom),
        (x_r - b_px, cy + hr_nom),
        (x_r - b_px - t_px, cy + hr_w),
        (x_l + b_px + t_px, cy + hr_w),
        (x_l + b_px, cy + hr_nom),
        (x_l, cy + hr_nom),
    ])
    g.FillPolygon(ctx["brush_fill"], pts_out)
    g.DrawPolygon(ctx["pen_main"], pts_out)
    g.DrawLine(ctx["pen_thin_geo"], x_l + b_px, cy - hr_nom, x_l + b_px, cy + hr_nom)
    g.DrawLine(ctx["pen_thin_geo"], x_r - b_px, cy - hr_nom, x_r - b_px, cy + hr_nom)

    if hr_h > 1.0:
        g.DrawLine(ctx["pen_hidden"], x_l, cy - hr_h, x_r, cy - hr_h)
        g.DrawLine(ctx["pen_hidden"], x_l, cy + hr_h, x_r, cy + hr_h)

    g.DrawLine(ctx["pen_axis"], x_l - 12.0, cy, x_r + 12.0, cy)
    _dim_h(R, g, ctx, x_l, x_r, 28.0, cy - hr_nom, u"L = {0}".format(fmt_num_ua(eff_l)))
    _draw_badge(g, ctx, u"d₀={0}".format(fmt_num_ua(d_waist)) + (u", Øотв={0}".format(fmt_num_ua(d_hole)) if d_hole > 0 else u""),
                0.5 * float(w), float(h) - 18.0)


def _draw_seismic_anchor(R, g, w, h, row, length_val, extra, ctx):
    d_nom = R._safe_num(row, u"d", 16.0)
    h_ef = R._safe_num(row, u"h_ef", 85.0)
    d_drill = R._safe_num(row, u"d_drill", d_nom)
    kind = to_unicode(row.get(u"anchor_kind", u"hst3")).strip().lower()
    with_kit = bool(extra.get("aux_opt1", True))
    eff_l = resolve_effective_length("seismic_anchor", row, length_val if length_val > 0 else R._safe_num(row, u"def_len", 140.0))

    cx = 0.50 * float(w)
    y_conc = 0.44 * float(h)
    y_bot = float(h) - 24.0
    y_top = 34.0
    hr_rod = min(14.0, max(5.0, 0.45 * d_nom))
    hr_dr = max(hr_rod + 2.0, hr_rod * (d_drill / max(1.0, d_nom)))

    # Штриховка бетону нижче Z=0
    bg_b = Drawing.SolidBrush(UITheme.PREVIEW_FILL_ALT)
    try:
        g.FillRectangle(bg_b, 22.0, y_conc, float(w) - 44.0, float(h) - y_conc - 10.0)
    finally:
        bg_b.Dispose()
    g.DrawLine(ctx["pen_main"], 22.0, y_conc, float(w) - 22.0, y_conc)

    if kind == u"hit_re":
        g.FillRectangle(ctx["brush_hatch"], cx - hr_dr, y_conc, 2.0 * hr_dr, y_bot - y_conc)
        g.DrawRectangle(ctx["pen_thin_geo"], cx - hr_dr, y_conc, 2.0 * hr_dr, y_bot - y_conc)

    g.FillRectangle(ctx["brush_fill"], cx - hr_rod, y_top, 2.0 * hr_rod, y_bot - y_top)
    g.DrawRectangle(ctx["pen_main"], cx - hr_rod, y_top, 2.0 * hr_rod, y_bot - y_top)

    if kind != u"hit_re":
        cone_pts = R._pts([
            (cx - hr_dr - 2.0, y_bot),
            (cx + hr_dr + 2.0, y_bot),
            (cx + hr_rod, y_bot - 14.0),
            (cx - hr_rod, y_bot - 14.0),
        ])
        g.FillPolygon(ctx["brush_fill_alt"], cone_pts)
        g.DrawPolygon(ctx["pen_main"], cone_pts)

    if with_kit:
        g.FillRectangle(ctx["brush_fill_alt"], cx - 1.9 * hr_rod, y_conc - 5.0, 3.8 * hr_rod, 5.0)
        g.DrawRectangle(ctx["pen_main"], cx - 1.9 * hr_rod, y_conc - 5.0, 3.8 * hr_rod, 5.0)
        g.FillRectangle(ctx["brush_fill"], cx - 1.6 * hr_rod, y_conc - 19.0, 3.2 * hr_rod, 14.0)
        g.DrawRectangle(ctx["pen_main"], cx - 1.6 * hr_rod, y_conc - 19.0, 3.2 * hr_rod, 14.0)

    g.DrawLine(ctx["pen_axis"], cx, y_top - 8.0, cx, y_bot + 8.0)
    _dim_v(R, g, ctx, min(float(w) - 66.0, cx + hr_dr + 24.0), y_conc, y_bot, cx + hr_dr, u"h_ef={0}".format(fmt_num_ua(h_ef)), text_left=False)
    _draw_badge(g, ctx, u"{0}; L={1}".format(kind.upper(), fmt_num_ua(eff_l)), 0.5 * float(w), 10.0)


def _draw_branch_nozzle(R, g, w, h, row, length_val, extra, ctx):
    d_br = R._safe_num(row, u"D_branch", 57.0)
    t_br = R._safe_num(row, u"t_branch", 5.0)
    d_base = R._safe_num(row, u"D_base", 80.0)
    h_col = R._safe_num(row, u"h_collar", 45.0)
    saddle_cut = bool(extra.get("aux_opt1", True))
    eff_l = resolve_effective_length("branch_nozzle", row, length_val if length_val > 0 else R._safe_num(row, u"def_len", 135.0))

    cx = 0.44 * float(w)
    y_bot = float(h) - 28.0
    y_top = 34.0
    sc = min(max(10.0, float(h) - 56.0) / max(10.0, eff_l), max(10.0, float(w) * 0.40) / max(10.0, d_base))
    rb = 0.5 * d_base * sc
    ro = 0.5 * d_br * sc
    ri = max(3.0, (0.5 * d_br - t_br) * sc)
    yc = y_bot - h_col * sc

    for sign in (-1.0, 1.0):
        poly = R._pts([
            (cx + sign * ri, y_bot),
            (cx + sign * rb, y_bot),
            (cx + sign * rb, yc),
            (cx + sign * ro, yc - 8.0),
            (cx + sign * ro, y_top),
            (cx + sign * ri, y_top),
        ])
        g.FillPolygon(ctx["brush_hatch"], poly)
        g.DrawPolygon(ctx["pen_main"], poly)

    g.DrawLine(ctx["pen_main"], cx - ri, y_top, cx + ri, y_top)
    g.DrawLine(ctx["pen_axis"], cx, y_top - 8.0, cx, y_bot + 10.0)
    _dim_v(R, g, ctx, float(w) - 62.0, y_top, y_bot, cx + rb, u"L={0}".format(fmt_num_ua(eff_l)))
    _draw_badge(g, ctx, u"Підрізка під магістраль" if saddle_cut else u"Прямий торець", 0.5 * float(w), 10.0)


def _draw_ribbed_flat_cap(R, g, w, h, row, extra, ctx):
    d_out = R._safe_num(row, u"D", 219.0)
    s_cap = R._safe_num(row, u"s", 12.0)
    h_lip = R._safe_num(row, u"h_lip", 0.0)
    n_ribs = int(R._safe_num(row, u"n_ribs", 0.0))
    h_rib = R._safe_num(row, u"h_rib", 0.0)
    variant = to_unicode(extra.get("variant", u"cross")).strip().lower()

    cx = 0.50 * float(w)
    y_mid = 0.54 * float(h)
    sc = min(max(10.0, float(w) - 90.0) / max(10.0, d_out), max(10.0, float(h) - 72.0) / max(20.0, s_cap + h_lip + h_rib + 20.0))
    ro = 0.5 * d_out * sc
    rl = 0.42 * d_out * sc
    hs = max(6.0, s_cap * sc)
    hl = h_lip * sc
    hr = h_rib * sc

    g.FillRectangle(ctx["brush_hatch"], cx - ro, y_mid - hs, 2.0 * ro, hs)
    g.DrawRectangle(ctx["pen_main"], cx - ro, y_mid - hs, 2.0 * ro, hs)
    if hl > 1.0:
        g.FillRectangle(ctx["brush_fill"], cx - rl, y_mid, 2.0 * rl, hl)
        g.DrawRectangle(ctx["pen_main"], cx - rl, y_mid, 2.0 * rl, hl)
    if n_ribs > 0 and hr > 2.0:
        g.FillRectangle(ctx["brush_fill_alt"], cx - 0.9 * ro, y_mid - hs - hr, 1.8 * ro, hr)
        g.DrawRectangle(ctx["pen_main"], cx - 0.9 * ro, y_mid - hs - hr, 1.8 * ro, hr)
        g.FillRectangle(ctx["brush_fill"], cx - 4.0, y_mid - hs - hr, 8.0, hr)
        g.DrawRectangle(ctx["pen_main"], cx - 4.0, y_mid - hs - hr, 8.0, hr)

    g.DrawLine(ctx["pen_axis"], cx, y_mid - hs - hr - 8.0, cx, y_mid + hl + 8.0)
    _dim_h(R, g, ctx, cx - ro, cx + ro, float(h) - 24.0, y_mid + hl, u"Ø{0}".format(fmt_num_ua(d_out)), text_above=False)
    if n_ribs > 0:
        _draw_badge(g, ctx, u"4 ребра" if variant == u"radial4" else u"Хрест (2 ребра)", 0.5 * float(w), 10.0)


def _draw_anchor_plate(R, g, w, h, row, extra, ctx):
    b_w = R._safe_num(row, u"B", 300.0)
    l_len = R._safe_num(row, u"L", 300.0)
    a_x = R._safe_num(row, u"a_x", 210.0)
    a_y = R._safe_num(row, u"a_y", 210.0)
    d_hole = R._safe_num(row, u"d_hole", 22.0)
    t_val = float(extra.get("wall_t", R._safe_num(row, u"t_default", 20.0)))
    variant = to_unicode(extra.get("variant", u"4")).strip()
    with_gus = bool(extra.get("aux_opt1", False))
    with_st = bool(extra.get("aux_opt2", False))

    cx = 0.50 * float(w)
    cy = 0.50 * float(h)
    sc = min(max(10.0, float(w) - 110.0) / max(10.0, b_w), max(10.0, float(h) - 74.0) / max(10.0, l_len))
    pw = b_w * sc
    ph = l_len * sc
    g.FillRectangle(ctx["brush_fill"], cx - 0.5 * pw, cy - 0.5 * ph, pw, ph)
    g.DrawRectangle(ctx["pen_main"], cx - 0.5 * pw, cy - 0.5 * ph, pw, ph)

    hx = 0.5 * a_x * sc
    hy = 0.5 * a_y * sc
    rh = max(3.0, 0.5 * d_hole * sc)
    pts = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    if variant == u"6":
        pts.extend([(-hx, 0.0), (hx, 0.0)])
    elif variant == u"8":
        pts.extend([(-hx, 0.0), (hx, 0.0), (0.0, -hy), (0.0, hy)])

    bg = Drawing.SolidBrush(UITheme.PREVIEW_BG)
    try:
        for px, py in pts:
            g.FillEllipse(bg, cx + px - rh, cy + py - rh, 2.0 * rh, 2.0 * rh)
            g.DrawEllipse(ctx["pen_main"], cx + px - rh, cy + py - rh, 2.0 * rh, 2.0 * rh)
    finally:
        bg.Dispose()

    if with_gus:
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                g.DrawRectangle(ctx["pen_dim"], cx + sx * 0.20 * pw - 6.0, cy + sy * 0.20 * ph - 2.0, 12.0, 4.0)
    if with_st:
        d_stud_val = R._safe_num(row, u"d_stud", 16.0)
        r_st_mm = 0.5 * d_stud_val
        r_h_mm = 0.5 * d_hole
        sx_mm = max(max(1.8 * r_st_mm, 12.0), min(0.25 * b_w, 0.5 * a_x - r_h_mm - r_st_mm - 6.0))
        sy_mm = max(max(1.8 * r_st_mm, 12.0), min(0.25 * l_len, 0.5 * a_y - r_h_mm - r_st_mm - 6.0))
        stx = sx_mm * sc
        sty = sy_mm * sc
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                g.DrawEllipse(ctx["pen_hidden"], cx + sx * stx - 4.0, cy + sy * sty - 4.0, 8.0, 8.0)

    g.DrawLine(ctx["pen_axis"], cx - 0.5 * pw - 8.0, cy, cx + 0.5 * pw + 8.0, cy)
    g.DrawLine(ctx["pen_axis"], cx, cy - 0.5 * ph - 8.0, cx, cy + 0.5 * ph + 8.0)
    _dim_h(R, g, ctx, cx - 0.5 * pw, cx + 0.5 * pw, float(h) - 24.0, cy + 0.5 * ph, u"B={0}".format(fmt_num_ua(b_w)), text_above=False)
    _draw_badge(g, ctx, u"{0} отв.; t={1}".format(variant, fmt_num_ua(t_val)), 0.5 * float(w), 10.0)


def _draw_tubular_leg_support(R, g, w, h, row, length_val, extra, ctx):
    b_base = R._safe_num(row, u"B_base", 240.0)
    d_pipe = R._safe_num(row, u"D_pipe", 133.0)
    with_ribs = bool(extra.get("aux_opt1", True))
    with_pad = bool(extra.get("aux_opt2", True))
    eff_l = resolve_effective_length("tubular_leg_support", row, length_val if length_val > 0 else R._safe_num(row, u"def_len", 700.0))

    cx = 0.44 * float(w)
    y_bot = float(h) - 26.0
    y_top = 34.0
    sc_x = min(0.45, (float(w) * 0.38) / max(50.0, b_base))
    hb = 0.5 * b_base * sc_x
    hp = 0.5 * d_pipe * sc_x

    g.FillRectangle(ctx["brush_fill_alt"], cx - hb, y_bot - 10.0, 2.0 * hb, 10.0)
    g.DrawRectangle(ctx["pen_main"], cx - hb, y_bot - 10.0, 2.0 * hb, 10.0)
    y_leg0 = y_top + (9.0 if with_pad else 0.0)
    g.FillRectangle(ctx["brush_fill"], cx - hp, y_leg0, 2.0 * hp, y_bot - 10.0 - y_leg0)
    g.DrawRectangle(ctx["pen_main"], cx - hp, y_leg0, 2.0 * hp, y_bot - 10.0 - y_leg0)

    if with_pad:
        g.FillRectangle(ctx["brush_fill_alt"], cx - hb * 0.92, y_top, 1.84 * hb, 9.0)
        g.DrawRectangle(ctx["pen_main"], cx - hb * 0.92, y_top, 1.84 * hb, 9.0)
    if with_ribs:
        for s in (-1.0, 1.0):
            poly = R._pts([(cx + s * hp, y_bot - 10.0), (cx + s * hb * 0.9, y_bot - 10.0), (cx + s * hp, y_bot - 36.0)])
            g.FillPolygon(ctx["brush_fill_alt"], poly)
            g.DrawPolygon(ctx["pen_main"], poly)

    g.DrawLine(ctx["pen_axis"], cx, y_top - 8.0, cx, y_bot + 8.0)
    _dim_v(R, g, ctx, float(w) - 62.0, y_top, y_bot, cx + hb, u"H={0}".format(fmt_num_ua(eff_l)))


def _draw_skirt_support(R, g, w, h, row, length_val, extra, ctx):
    d_ves = R._safe_num(row, u"D_vessel", 1200.0)
    d_ring = R._safe_num(row, u"D_ring_out", 1480.0)
    d_mh = R._safe_num(row, u"d_manhole", 450.0)
    with_chairs = bool(extra.get("aux_opt1", True))
    with_mh = bool(extra.get("aux_opt2", True))
    eff_l = resolve_effective_length("skirt_support", row, length_val if length_val > 0 else R._safe_num(row, u"def_len", 1400.0))

    cx = 0.44 * float(w)
    y_bot = float(h) - 26.0
    y_top = 34.0
    sc_x = (float(w) * 0.50) / max(100.0, d_ring)
    rv = 0.5 * d_ves * sc_x
    rr = 0.5 * d_ring * sc_x

    g.FillRectangle(ctx["brush_fill"], cx - rv, y_top, 2.0 * rv, y_bot - 10.0 - y_top)
    g.DrawRectangle(ctx["pen_main"], cx - rv, y_top, 2.0 * rv, y_bot - 10.0 - y_top)
    g.FillRectangle(ctx["brush_fill_alt"], cx - rr, y_bot - 10.0, 2.0 * rr, 10.0)
    g.DrawRectangle(ctx["pen_main"], cx - rr, y_bot - 10.0, 2.0 * rr, 10.0)

    if with_chairs:
        g.DrawRectangle(ctx["pen_main"], cx - rr, y_bot - 28.0, rr - rv, 18.0)
        g.DrawRectangle(ctx["pen_main"], cx + rv, y_bot - 28.0, rr - rv, 18.0)
    if with_mh:
        rmh = min(18.0, 0.35 * rv)
        bg = Drawing.SolidBrush(UITheme.PREVIEW_BG)
        try:
            g.FillEllipse(bg, cx - rmh, 0.5 * (y_top + y_bot) - rmh, 2.0 * rmh, 2.0 * rmh)
            g.DrawEllipse(ctx["pen_main"], cx - rmh, 0.5 * (y_top + y_bot) - rmh, 2.0 * rmh, 2.0 * rmh)
        finally:
            bg.Dispose()

    g.DrawLine(ctx["pen_axis"], cx, y_top - 8.0, cx, y_bot + 8.0)
    _dim_v(R, g, ctx, float(w) - 62.0, y_top, y_bot, cx + rr, u"H={0}".format(fmt_num_ua(eff_l)))
    _draw_badge(g, ctx, u"D={0}".format(fmt_num_ua(d_ves)) + (u", лаз Ø{0}".format(fmt_num_ua(d_mh)) if with_mh else u""), 0.5 * float(w), 10.0)


def _draw_vessel_nozzle_assembly(R, g, w, h, row, length_val, extra, ctx):
    d_pipe = R._safe_num(row, u"D_pipe", 108.0)
    d_fl = R._safe_num(row, u"D_fl", 215.0)
    d_pad = R._safe_num(row, u"D_pad", 200.0)
    with_pad = bool(extra.get("aux_opt1", True))
    with_blind = bool(extra.get("aux_opt2", False))
    eff_l = resolve_effective_length("vessel_nozzle_assembly", row, length_val if length_val > 0 else R._safe_num(row, u"def_len", 240.0))

    cx = 0.44 * float(w)
    y_bot = float(h) - 26.0
    y_top = 42.0 if with_blind else 28.0
    sc_x = (float(w) * 0.50) / max(50.0, max(d_fl, d_pad))
    rp = 0.5 * d_pipe * sc_x
    rfl = 0.5 * d_fl * sc_x
    rpad = 0.5 * d_pad * sc_x

    g.FillRectangle(ctx["brush_fill"], cx - rp, y_top + 14.0, 2.0 * rp, y_bot - (y_top + 14.0))
    g.DrawRectangle(ctx["pen_main"], cx - rp, y_top + 14.0, 2.0 * rp, y_bot - (y_top + 14.0))
    g.FillRectangle(ctx["brush_fill_alt"], cx - rfl, y_top, 2.0 * rfl, 14.0)
    g.DrawRectangle(ctx["pen_main"], cx - rfl, y_top, 2.0 * rfl, 14.0)
    if with_pad:
        g.FillRectangle(ctx["brush_fill_alt"], cx - rpad, y_bot - 9.0, 2.0 * rpad, 9.0)
        g.DrawRectangle(ctx["pen_main"], cx - rpad, y_bot - 9.0, 2.0 * rpad, 9.0)
    if with_blind:
        g.FillRectangle(ctx["brush_fill"], cx - rfl, y_top - 15.0, 2.0 * rfl, 12.0)
        g.DrawRectangle(ctx["pen_main"], cx - rfl, y_top - 15.0, 2.0 * rfl, 12.0)

    g.DrawLine(ctx["pen_axis"], cx, y_top - 20.0, cx, y_bot + 8.0)
    _dim_v(R, g, ctx, float(w) - 62.0, y_top, y_bot, cx + rfl, u"L={0}".format(fmt_num_ua(eff_l)))


def _draw_vessel_manway(R, g, w, h, row, length_val, extra, ctx):
    d_fl = R._safe_num(row, u"D_fl", 665.0)
    d_neck = R._safe_num(row, u"D_neck", 530.0)
    variant = to_unicode(extra.get("variant", u"elliptical")).strip().lower()
    with_pad = bool(extra.get("aux_opt1", True))
    with_gask = bool(extra.get("aux_opt2", True))
    eff_l = resolve_effective_length("vessel_manway", row, length_val if length_val > 0 else R._safe_num(row, u"def_len", 340.0))

    cx = 0.44 * float(w)
    y_bot = float(h) - 26.0
    y_fl = 76.0
    sc_x = (float(w) * 0.48) / max(100.0, d_fl * 1.15)
    rn = 0.5 * d_neck * sc_x
    rfl = 0.5 * d_fl * sc_x

    g.FillRectangle(ctx["brush_fill"], cx - rn, y_fl + 12.0, 2.0 * rn, y_bot - (y_fl + 12.0))
    g.DrawRectangle(ctx["pen_main"], cx - rn, y_fl + 12.0, 2.0 * rn, y_bot - (y_fl + 12.0))
    g.FillRectangle(ctx["brush_fill_alt"], cx - rfl, y_fl, 2.0 * rfl, 12.0)
    g.DrawRectangle(ctx["pen_main"], cx - rfl, y_fl, 2.0 * rfl, 12.0)
    if with_pad:
        g.FillRectangle(ctx["brush_fill_alt"], cx - 1.15 * rfl, y_bot - 9.0, 2.3 * rfl, 9.0)
        g.DrawRectangle(ctx["pen_main"], cx - 1.15 * rfl, y_bot - 9.0, 2.3 * rfl, 9.0)

    y_cov = y_fl - (5.0 if with_gask else 0.0)
    if variant == u"flat":
        g.FillRectangle(ctx["brush_fill"], cx - rfl, y_cov - 12.0, 2.0 * rfl, 12.0)
        g.DrawRectangle(ctx["pen_main"], cx - rfl, y_cov - 12.0, 2.0 * rfl, 12.0)
    else:
        g.FillRectangle(ctx["brush_fill_alt"], cx - rfl, y_cov - 10.0, 2.0 * rfl, 10.0)
        g.DrawRectangle(ctx["pen_main"], cx - rfl, y_cov - 10.0, 2.0 * rfl, 10.0)
        dome_pts = [(cx - rn, y_cov - 10.0)]
        n_arc = 24
        for k in range(n_arc + 1):
            ang = math.pi * (1.0 - float(k) / float(n_arc))
            dome_pts.append((cx + rn * math.cos(ang), (y_cov - 10.0) - 24.0 * math.sin(ang)))
        dome_pts.append((cx + rn, y_cov - 10.0))
        dome_poly = R._pts(dome_pts)
        g.FillPolygon(ctx["brush_fill"], dome_poly)
        g.DrawPolygon(ctx["pen_main"], dome_poly)

    g.DrawLine(ctx["pen_axis"], cx, 26.0, cx, y_bot + 8.0)
    _dim_v(R, g, ctx, float(w) - 62.0, y_fl, y_bot, cx + rfl, u"H={0}".format(fmt_num_ua(eff_l)))
    _draw_badge(g, ctx, u"Плоска кришка" if variant == u"flat" else u"Еліптична кришка", 0.5 * float(w), 10.0)
