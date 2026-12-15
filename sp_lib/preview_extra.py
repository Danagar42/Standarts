# -*- coding: utf-8 -*-
"""
Додаткові векторні 2D-рендерери (GDI+) для стандартів StandardParts_SC (v0.19.0):
ексцентричні переходи, окремі прокладки, гнуті швелери, анкерні болти,
фланцеві болти/гайки, ковпачкові та самоконтрящі гайки, потайні та установчі гвинти,
шпонки, штифти, стопорні кільця, підшипники (із доріжками кочення), бобишки КВПіА,
хомути, вушка (із точною дотичною дугою R та розмірами), лапи та сідлові опори.
"""

import math
import clr

clr.AddReference("System.Drawing")
import System
import System.Drawing as Drawing

from sp_lib.core import to_unicode
from sp_lib.preview import UITheme
from sp_lib.builders import (
    sample_contour_2d,
    compute_steel_bent_channel_contour,
    compute_eccentric_reducer_section,
)


def render_extra(R, g, w, h, builder_key, row, lod, length_val, extra, ctx):
    """Диспетчер 2D-ескізів для всіх будівельників із builders_extra. Повертає True, якщо відмальовано."""
    if builder_key == "eccentric_reducer":
        _draw_eccentric_reducer(R, g, w, h, row, extra, ctx)
        return True
    if builder_key == "standalone_gasket":
        _draw_gasket(R, g, w, h, row, lod, extra, ctx)
        return True
    if builder_key == "steel_bent_channel":
        _draw_bent_channel(R, g, w, h, row, lod, length_val, ctx)
        return True
    if builder_key == "anchor_bolt":
        _draw_anchor_bolt(R, g, w, h, row, length_val, extra, ctx)
        return True
    if builder_key in ("flange_bolt", "countersunk_screw", "set_screw"):
        _draw_extra_screw_or_bolt(R, g, w, h, builder_key, row, lod, length_val, ctx)
        return True
    if builder_key in ("flange_nut", "cap_nut", "lock_nut"):
        _draw_extra_nut(R, g, w, h, builder_key, row, lod, ctx)
        return True
    if builder_key in ("parallel_key", "dowel_pin", "circlip"):
        _draw_shaft_part(R, g, w, h, builder_key, row, lod, length_val, extra, ctx)
        return True
    if builder_key == "rolling_bearing":
        _draw_bearing(R, g, w, h, row, extra, ctx)
        return True
    if builder_key == "instrument_boss":
        _draw_boss(R, g, w, h, row, length_val, extra, ctx)
        return True
    if builder_key == "pipe_clamp":
        _draw_pipe_clamp(R, g, w, h, row, extra, ctx)
        return True
    if builder_key == "lifting_lug":
        _draw_lifting_lug(R, g, w, h, row, extra, ctx)
        return True
    if builder_key == "vessel_lug":
        _draw_vessel_lug(R, g, w, h, row, extra, ctx)
        return True
    if builder_key == "saddle_support":
        _draw_saddle_support(R, g, w, h, row, extra, ctx)
        return True
    from sp_lib.preview_npp import render_npp
    if render_npp(R, g, w, h, builder_key, row, lod, length_val, extra, ctx):
        return True
    return False


def _draw_eccentric_reducer(R, g, w, h, row, extra, ctx):
    t_b = float(extra.get("wall_t", R._safe_num(row, u"T", 4.0)))
    t_s = float(extra.get("wall_t1", R._safe_num(row, u"T1", 3.5)))
    align = to_unicode(extra.get("variant", u"bottom")).strip().lower()
    sec = compute_eccentric_reducer_section(row, min(t_b, 0.4 * R._safe_num(row, u"D", 100.0)),
                                            min(t_s, 0.4 * R._safe_num(row, u"D1", 50.0)), align=align)
    L, D, D1, ecc = sec["L"], sec["D"], sec["D1"], sec["ecc"]

    pad_l, pad_r, pad_t, pad_b = 54.0, 50.0, 34.0, 36.0
    avail_w = max(10.0, float(w) - pad_l - pad_r)
    avail_h = max(10.0, float(h) - pad_t - pad_b)
    scale = min(avail_w / max(10.0, L), avail_h / max(10.0, D))
    x0 = pad_l + 0.5 * (avail_w - L * scale)
    cy = pad_t + 0.5 * avail_h

    def pt(z_m, y_m):
        return (x0 + z_m * scale, cy - y_m * scale)

    top_poly = R._pts([pt(z, y) for z, y in sec["top_outer"]] + [pt(z, y) for z, y in reversed(sec["top_inner"])])
    bot_poly = R._pts([pt(z, y) for z, y in sec["bot_outer"]] + [pt(z, y) for z, y in reversed(sec["bot_inner"])])
    g.FillPolygon(ctx["brush_hatch"], top_poly)
    g.DrawPolygon(ctx["pen_main"], top_poly)
    g.FillPolygon(ctx["brush_hatch"], bot_poly)
    g.DrawPolygon(ctx["pen_main"], bot_poly)

    # Торцеві лінії та осі
    g.DrawLine(ctx["pen_main"], x0, cy - 0.5 * D * scale, x0, cy + 0.5 * D * scale)
    yc_s_px = cy - sec["yc_small"] * scale
    g.DrawLine(ctx["pen_main"], x0 + L * scale, yc_s_px - 0.5 * D1 * scale, x0 + L * scale, yc_s_px + 0.5 * D1 * scale)
    g.DrawLine(ctx["pen_axis"], x0 - 8.0, cy, x0 + 0.55 * L * scale, cy)
    g.DrawLine(ctx["pen_axis"], x0 + 0.45 * L * scale, yc_s_px, x0 + L * scale + 8.0, yc_s_px)

    sf_r = Drawing.StringFormat()
    sf_r.Alignment = Drawing.StringAlignment.Far
    sf_l = Drawing.StringFormat()
    sf_l.Alignment = Drawing.StringAlignment.Near
    try:
        R._draw_dim_h(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], ctx["sf_center"],
                      x0, x0 + L * scale, 22.0, cy - 0.5 * D * scale, yc_s_px - 0.5 * D1 * scale,
                      u"L=" + R._fmt(L), text_above=True)
        R._draw_dim_v(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], sf_r,
                      cy - 0.5 * D * scale, cy + 0.5 * D * scale, x0 - 10.0, x0, x0,
                      u"Ø" + R._fmt(D), text_left=True)
        R._draw_dim_v(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], sf_l,
                      yc_s_px - 0.5 * D1 * scale, yc_s_px + 0.5 * D1 * scale, x0 + L * scale + 10.0,
                      x0 + L * scale, x0 + L * scale, u"Ø" + R._fmt(D1), text_left=False)
        align_lbl = {
            u"bottom": u"Вид YZ (-Y)",
            u"top": u"Вид YZ (+Y)",
            u"right": u"Вид XZ (+X)",
            u"left": u"Вид XZ (-X)",
        }.get(align, u"Вид YZ (-Y)")
        g.DrawString(u"{0}; e={1} мм".format(align_lbl, R._fmt(ecc)), ctx["font_sub"], ctx["brush_muted"],
                     Drawing.PointF(float(w) * 0.5, float(h) - 21.0), ctx["sf_center"])
    finally:
        sf_r.Dispose()
        sf_l.Dispose()


def _draw_gasket(R, g, w, h, row, lod, extra, ctx):
    shape = to_unicode(row.get(u"shape", u"flat")).strip().lower()
    d_in = R._safe_num(row, u"d_in", 100.0)
    d_out = R._safe_num(row, u"d_out", 160.0)
    t_val = float(extra.get("wall_t", R._safe_num(row, u"t_default", 3.0))) if shape in (u"flat", u"spiral") else R._safe_num(row, u"t_default", 14.0)

    cx1 = float(w) * 0.29
    cy = float(h) * 0.515
    ro_px = min(float(w) * 0.19, float(h) * 0.225)
    ri_px = ro_px * max(0.35, min(0.78, d_in / max(1.0, d_out)))

    g.FillEllipse(ctx["brush_fill"], cx1 - ro_px, cy - ro_px, 2.0 * ro_px, 2.0 * ro_px)
    g.DrawEllipse(ctx["pen_main"], cx1 - ro_px, cy - ro_px, 2.0 * ro_px, 2.0 * ro_px)
    bg_b = Drawing.SolidBrush(UITheme.PREVIEW_BG)
    try:
        g.FillEllipse(bg_b, cx1 - ri_px, cy - ri_px, 2.0 * ri_px, 2.0 * ri_px)
    finally:
        bg_b.Dispose()
    g.DrawEllipse(ctx["pen_main"], cx1 - ri_px, cy - ri_px, 2.0 * ri_px, 2.0 * ri_px)
    if shape == u"spiral":
        rm1 = ri_px + 0.25 * (ro_px - ri_px)
        rm2 = ro_px - 0.30 * (ro_px - ri_px)
        g.DrawEllipse(ctx["pen_thin_geo"], cx1 - rm1, cy - rm1, 2.0 * rm1, 2.0 * rm1)
        g.DrawEllipse(ctx["pen_thin_geo"], cx1 - rm2, cy - rm2, 2.0 * rm2, 2.0 * rm2)
    g.DrawLine(ctx["pen_axis"], cx1 - ro_px - 6.0, cy, cx1 + ro_px + 6.0, cy)
    g.DrawLine(ctx["pen_axis"], cx1, cy - ro_px - 6.0, cx1, cy + ro_px + 6.0)

    R._draw_dim_h(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], ctx["sf_center"],
                  cx1 - ro_px, cx1 + ro_px, 26.0, cy, cy, u"Ø" + R._fmt(d_out), text_above=True)
    R._draw_dim_h(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], ctx["sf_center"],
                  cx1 - ri_px, cx1 + ri_px, float(h) - 28.0, cy, cy, u"Ø" + R._fmt(d_in), text_above=False)

    # Переріз праворуч
    cx2 = float(w) * 0.76
    t_px = max(12.0, min(28.0, 12.0 + t_val * 0.9))
    xl, xr = cx2 - 0.5 * t_px, cx2 + 0.5 * t_px
    for sgn in (-1.0, 1.0):
        y1 = cy + sgn * ri_px
        y2 = cy + sgn * ro_px
        ya, yb = min(y1, y2), max(y1, y2)
        if shape == u"oval":
            c = min(4.0, 0.28 * t_px, 0.25 * (yb - ya))
            poly = R._pts([(xl + c, ya), (xr - c, ya), (xr, ya + c), (xr, yb - c), (xr - c, yb), (xl + c, yb), (xl, yb - c), (xl, ya + c)])
        elif shape == u"lens":
            poly = R._pts([(xl, y1), (xr, y1), (xr - 3.0, y2), (xl + 3.0, y2)])
        else:
            poly = R._pts([(xl, ya), (xr, ya), (xr, yb), (xl, yb)])
        g.FillPolygon(ctx["brush_hatch"], poly)
        g.DrawPolygon(ctx["pen_main"], poly)
    g.DrawLine(ctx["pen_axis"], xl - 10.0, cy, xr + 10.0, cy)
    R._draw_dim_h(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], ctx["sf_center"],
                  xl, xr, 26.0, cy - ro_px, cy - ro_px, u"t=" + R._fmt(t_val), text_above=True)
    lbl = {u"flat": u"плоска", u"spiral": u"СНП (3 зони)", u"oval": u"овальна RTJ", u"lens": u"лінзова 20°"}.get(shape, shape)
    g.DrawString(lbl, ctx["font_sub"], ctx["brush_muted"], Drawing.PointF(cx2, float(h) - 24.0), ctx["sf_center"])


def _draw_bent_channel(R, g, w, h, row, lod, length_val, ctx):
    contour = compute_steel_bent_channel_contour(row, lod=lod)
    pts_m = sample_contour_2d(contour, arc_steps=8)
    min_x, max_x = min(p[0] for p in pts_m), max(p[0] for p in pts_m)
    min_y, max_y = min(p[1] for p in pts_m), max(p[1] for p in pts_m)
    pad_l, pad_r, pad_t, pad_b = 58.0, 40.0, 34.0, 36.0
    avail_w = max(10.0, float(w) - pad_l - pad_r)
    avail_h = max(10.0, float(h) - pad_t - pad_b)
    scale = min(avail_w / max(5.0, max_x - min_x), avail_h / max(5.0, max_y - min_y))
    x_off = pad_l + 0.5 * (avail_w - (max_x - min_x) * scale) - min_x * scale
    y_off = float(h) - pad_b - 0.5 * (avail_h - (max_y - min_y) * scale) + min_y * scale
    poly = R._pts([(x_off + p[0] * scale, y_off - p[1] * scale) for p in pts_m])
    g.FillPolygon(ctx["brush_hatch"], poly)
    g.DrawPolygon(ctx["pen_main"], poly)
    xl, xr = x_off + min_x * scale, x_off + max_x * scale
    yt, yb = y_off - max_y * scale, y_off - min_y * scale
    g.DrawLine(ctx["pen_axis"], xl - 8.0, 0.5 * (yt + yb), xr + 8.0, 0.5 * (yt + yb))
    sf_r = Drawing.StringFormat()
    sf_r.Alignment = Drawing.StringAlignment.Far
    try:
        R._draw_dim_h(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], ctx["sf_center"],
                      xl, xr, 24.0, yt, yt, u"b=" + R._fmt(R._safe_num(row, u"b", 50.0)), text_above=True)
        R._draw_dim_v(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], sf_r,
                      yt, yb, xl - 12.0, xl, xl, u"h=" + R._fmt(R._safe_num(row, u"h", 100.0)), text_left=True)
        g.DrawString(u"s={0}; R={1}; L={2}".format(
            R._fmt(R._safe_num(row, u"s", 4.0)), R._fmt(R._safe_num(row, u"R", 6.0)), R._fmt(length_val)
        ), ctx["font_sub"], ctx["brush_muted"], Drawing.PointF(float(w) * 0.5, float(h) - 21.0), ctx["sf_center"])
    finally:
        sf_r.Dispose()


def _draw_anchor_bolt(R, g, w, h, row, length_val, extra, ctx):
    btype = to_unicode(row.get(u"bolt_type", u"straight")).strip().lower()
    d_nom = R._safe_num(row, u"d", 20.0)
    with_kit = bool(extra.get("aux_opt1", True))
    cx = float(w) * 0.44
    y_top, y_bot = 34.0, float(h) - 34.0
    y_conc = y_top + 0.28 * (y_bot - y_top)
    rw = max(5.0, min(9.0, 3.0 + d_nom * 0.14))

    # Рівень фундаменту Z = 0
    g.DrawLine(ctx["pen_hidden"], 26.0, y_conc, float(w) - 26.0, y_conc)
    g.DrawString(u"Z=0 (бетон)", ctx["font_sub"], ctx["brush_muted"],
                 Drawing.PointF(float(w) - 52.0, y_conc - 14.0), ctx["sf_center"])

    # Стержень
    g.FillRectangle(ctx["brush_fill"], cx - rw, y_top, 2.0 * rw, y_bot - y_top)
    g.DrawRectangle(ctx["pen_main"], cx - rw, y_top, 2.0 * rw, y_bot - y_top)
    if btype == u"hook":
        g.FillRectangle(ctx["brush_fill"], cx - rw, y_bot - 2.0 * rw, 44.0, 2.0 * rw)
        g.DrawRectangle(ctx["pen_main"], cx - rw, y_bot - 2.0 * rw, 44.0, 2.0 * rw)
    elif btype == u"plate":
        g.FillRectangle(ctx["brush_hatch"], cx - 28.0, y_bot - 14.0, 56.0, 10.0)
        g.DrawRectangle(ctx["pen_main"], cx - 28.0, y_bot - 14.0, 56.0, 10.0)

    if with_kit:
        g.FillRectangle(ctx["brush_fill_alt"], cx - 18.0, y_conc - 5.0, 36.0, 5.0)
        g.DrawRectangle(ctx["pen_main"], cx - 18.0, y_conc - 5.0, 36.0, 5.0)
        for k in (1, 2):
            yn = y_conc - 5.0 - k * 10.0
            g.FillRectangle(ctx["brush_fill_alt"], cx - 14.0, yn, 28.0, 10.0)
            g.DrawRectangle(ctx["pen_main"], cx - 14.0, yn, 28.0, 10.0)

    g.DrawLine(ctx["pen_axis"], cx, y_top - 8.0, cx, y_bot + 8.0)
    sf_r = Drawing.StringFormat()
    sf_r.Alignment = Drawing.StringAlignment.Far
    try:
        R._draw_dim_v(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], sf_r,
                      y_top, y_bot, cx - 34.0, cx - rw, cx - rw, u"L=" + R._fmt(length_val), text_left=True)
    finally:
        sf_r.Dispose()
    g.DrawString(u"M{0}; {1}".format(R._fmt(d_nom), {u"hook": u"Тип 1.1", u"plate": u"Тип 2.1", u"straight": u"Тип 5"}.get(btype, u"")),
                 ctx["font_sub"], ctx["brush_muted"], Drawing.PointF(float(w) * 0.5, float(h) - 20.0), ctx["sf_center"])


def _draw_extra_screw_or_bolt(R, g, w, h, bkey, row, lod, length_val, ctx):
    d_nom = R._safe_num(row, u"d", 10.0)
    s_v = R._safe_num(row, u"s", 16.0)
    k_v = R._safe_num(row, u"k", max(4.0, 0.65 * d_nom))
    dk_v = R._safe_num(row, u"dk", 2.0 * d_nom)
    is_full = (to_unicode(lod).strip().upper() == u"FULL")

    pen_main, pen_thin = ctx["pen_main"], ctx["pen_thin_geo"]
    pen_hidden, pen_dim, pen_axis = ctx["pen_hidden"], ctx["pen_dim"], ctx["pen_axis"]
    brush_fill, brush_fill_alt = ctx["brush_fill"], ctx["brush_fill_alt"]
    brush_dim, brush_muted = ctx["brush_dim"], ctx["brush_muted"]
    font_dim, font_sub, sf = ctx["font_dim"], ctx["font_sub"], ctx["sf_center"]

    cy = float(h) * 0.51
    rh = max(10.0, min(16.0, float(h) * 0.085))
    pad_l, pad_r = 54.0, 52.0
    avail_w = max(90.0, float(w) - pad_l - pad_r)
    c_tip = min(4.0, rh * 0.28) if is_full else 0.0

    sf_left = Drawing.StringFormat()
    sf_left.Alignment = Drawing.StringAlignment.Near
    sf_left.LineAlignment = Drawing.StringAlignment.Near
    sf_right = Drawing.StringFormat()
    sf_right.Alignment = Drawing.StringAlignment.Far
    sf_right.LineAlignment = Drawing.StringAlignment.Near
    try:
        if bkey == "flange_bolt":
            k_px = max(30.0, min(46.0, avail_w * 0.19))
            fl_px = max(8.0, k_px * 0.26)
            l_px = max(68.0, avail_w - k_px - fl_px)
            total_px = k_px + fl_px + l_px
            x_start = pad_l + 0.5 * (avail_w - total_px)
            x_fl0 = x_start + k_px
            x_sh = x_fl0 + fl_px
            x_end = x_sh + l_px

            r_head = rh * 1.65
            r_fl = rh * 2.15
            ch = min(5.5, r_head * 0.16) if is_full else 0.0

            head_poly = R._pts([
                (x_start + ch, cy - r_head), (x_fl0, cy - r_head),
                (x_fl0, cy + r_head), (x_start + ch, cy + r_head),
                (x_start, cy + r_head - ch), (x_start, cy - r_head + ch),
            ])
            g.FillPolygon(brush_fill_alt, head_poly)
            g.DrawPolygon(pen_main, head_poly)
            g.DrawLine(pen_main, x_start, cy - 0.5 * r_head, x_fl0, cy - 0.5 * r_head)
            g.DrawLine(pen_main, x_start, cy + 0.5 * r_head, x_fl0, cy + 0.5 * r_head)

            fl_poly = R._pts([
                (x_fl0, cy - r_head * 1.04), (x_sh - 2.0, cy - r_fl),
                (x_sh, cy - r_fl), (x_sh, cy + r_fl),
                (x_sh - 2.0, cy + r_fl), (x_fl0, cy + r_head * 1.04),
            ])
            g.FillPolygon(brush_fill_alt, fl_poly)
            g.DrawPolygon(pen_main, fl_poly)

            shank_poly = R._pts([
                (x_sh, cy - rh), (x_end - c_tip, cy - rh),
                (x_end, cy - rh + c_tip), (x_end, cy + rh - c_tip),
                (x_end - c_tip, cy + rh), (x_sh, cy + rh),
            ])
            g.FillPolygon(brush_fill, shank_poly)
            g.DrawPolygon(pen_main, shank_poly)

            if is_full:
                x_thr = x_sh + l_px * 0.38
                r_in_thr = max(3.0, rh - 2.6)
                g.DrawLine(pen_main, x_thr, cy - rh, x_thr, cy + rh)
                g.DrawLine(pen_thin, x_thr, cy - r_in_thr, x_end - c_tip, cy - r_in_thr)
                g.DrawLine(pen_thin, x_thr, cy + r_in_thr, x_end - c_tip, cy + r_in_thr)
                g.DrawLine(pen_thin, x_end - c_tip, cy - rh, x_end - c_tip, cy + rh)

            g.DrawLine(pen_axis, x_start - 10.0, cy, x_end + 10.0, cy)
            y_top_dim = max(24.0, cy - r_fl - 18.0)
            y_bot_dim = min(float(h) - 24.0, cy + r_fl + 16.0)
            R._draw_dim_h(g, pen_dim, brush_dim, font_dim, sf,
                          x_sh, x_end, y_top_dim, cy - r_fl, cy - rh,
                          u"L=" + R._fmt(length_val), text_above=True)
            R._draw_dim_h(g, pen_dim, brush_dim, font_dim, sf,
                          x_start, x_sh, y_bot_dim, cy + r_head, cy + r_fl,
                          u"k=" + R._fmt(k_v), text_above=False)
            R._draw_dim_v(g, pen_dim, brush_dim, font_dim, sf_right,
                          cy - r_head, cy + r_head, x_start - 10.0, x_start, x_start,
                          u"S=" + R._fmt(s_v), text_left=True)
            R._draw_dim_v(g, pen_dim, brush_dim, font_dim, sf_left,
                          cy - rh, cy + rh, x_end + 10.0, x_end, x_end,
                          u"M" + R._fmt(d_nom), text_left=False)

        elif bkey == "countersunk_screw":
            x_l = pad_l + 6.0
            x_r = float(w) - pad_r - 6.0
            k_px = max(22.0, min(36.0, (x_r - x_l) * 0.16))
            x_hd = x_l + k_px
            r_head = rh * 1.95
            c_lip = min(2.5, k_px * 0.12)

            x_end = x_r - c_tip
            poly = R._pts([
                (x_l, cy - r_head), (x_l + c_lip, cy - r_head),
                (x_hd, cy - rh), (x_end, cy - rh),
                (x_r, cy - rh + c_tip), (x_r, cy + rh - c_tip),
                (x_end, cy + rh), (x_hd, cy + rh),
                (x_l + c_lip, cy + r_head), (x_l, cy + r_head),
            ])
            g.FillPolygon(brush_fill, poly)
            g.DrawPolygon(pen_main, poly)

            if is_full:
                d_sock = min(k_px * 0.9, 18.0)
                r_sock = rh * 0.62
                g.DrawLine(pen_hidden, x_l, cy - r_sock, x_l + d_sock, cy - r_sock)
                g.DrawLine(pen_hidden, x_l, cy + r_sock, x_l + d_sock, cy + r_sock)
                g.DrawLine(pen_hidden, x_l + d_sock, cy - r_sock, x_l + d_sock, cy + r_sock)

                x_thr = x_hd + (x_r - x_hd) * 0.30
                r_in_thr = max(3.0, rh - 2.6)
                g.DrawLine(pen_main, x_thr, cy - rh, x_thr, cy + rh)
                g.DrawLine(pen_thin, x_thr, cy - r_in_thr, x_r - c_tip, cy - r_in_thr)
                g.DrawLine(pen_thin, x_thr, cy + r_in_thr, x_r - c_tip, cy + r_in_thr)
                g.DrawLine(pen_thin, x_r - c_tip, cy - rh, x_r - c_tip, cy + rh)

            g.DrawLine(pen_axis, x_l - 10.0, cy, x_r + 10.0, cy)
            y_top_dim = max(24.0, cy - r_head - 18.0)
            R._draw_dim_h(g, pen_dim, brush_dim, font_dim, sf,
                          x_l, x_r, y_top_dim, cy - r_head, cy - rh,
                          u"L=" + R._fmt(length_val), text_above=True)
            R._draw_dim_v(g, pen_dim, brush_dim, font_dim, sf_right,
                          cy - r_head, cy + r_head, x_l - 10.0, x_l, x_l,
                          u"Ø" + R._fmt(dk_v), text_left=True)
            R._draw_dim_v(g, pen_dim, brush_dim, font_dim, sf_left,
                          cy - rh, cy + rh, x_r + 10.0, x_r, x_r,
                          u"M" + R._fmt(d_nom), text_left=False)
            g.DrawString(u"потай 90°; L=" + R._fmt(length_val), font_sub, brush_muted,
                         Drawing.PointF(float(w) * 0.5, float(h) - 22.0), sf)

        else:
            tip = to_unicode(row.get(u"tip", u"flat")).strip().lower()
            x_l = pad_l
            x_r = float(w) - pad_r
            if tip == u"cone":
                poly = R._pts([(x_l, cy), (x_l + 18.0, cy - rh), (x_r, cy - rh), (x_r, cy + rh), (x_l + 18.0, cy + rh)])
                sub_lbl = u"M{0}; конічний".format(R._fmt(d_nom))
            elif tip == u"cup":
                poly = R._pts([
                    (x_l, cy - rh * 0.68), (x_l + 5.0, cy - rh), (x_r, cy - rh),
                    (x_r, cy + rh), (x_l + 5.0, cy + rh), (x_l, cy + rh * 0.68), (x_l + 9.0, cy),
                ])
                sub_lbl = u"M{0}; кратерний".format(R._fmt(d_nom))
            else:
                poly = R._pts([(x_l, cy - rh * 0.75), (x_l + 6.0, cy - rh), (x_r, cy - rh), (x_r, cy + rh), (x_l + 6.0, cy + rh), (x_l, cy + rh * 0.75)])
                sub_lbl = u"M{0}; плоский".format(R._fmt(d_nom))
            g.FillPolygon(brush_fill, poly)
            g.DrawPolygon(pen_main, poly)

            if is_full:
                d_sock = 20.0
                r_sock = rh * 0.58
                g.DrawLine(pen_hidden, x_r - d_sock, cy - r_sock, x_r, cy - r_sock)
                g.DrawLine(pen_hidden, x_r - d_sock, cy + r_sock, x_r, cy + r_sock)
                g.DrawLine(pen_hidden, x_r - d_sock, cy - r_sock, x_r - d_sock, cy + r_sock)
                r_in_thr = max(3.0, rh - 2.4)
                x_tl = x_l + (18.0 if tip == u"cone" else 6.0)
                g.DrawLine(pen_thin, x_tl, cy - r_in_thr, x_r, cy - r_in_thr)
                g.DrawLine(pen_thin, x_tl, cy + r_in_thr, x_r, cy + r_in_thr)

            g.DrawLine(pen_axis, x_l - 10.0, cy, x_r + 10.0, cy)
            y_top_dim = max(24.0, cy - rh - 24.0)
            R._draw_dim_h(g, pen_dim, brush_dim, font_dim, sf,
                          x_l, x_r, y_top_dim, cy - rh, cy - rh,
                          u"L=" + R._fmt(length_val), text_above=True)
            R._draw_dim_v(g, pen_dim, brush_dim, font_dim, sf_left,
                          cy - rh, cy + rh, x_r + 10.0, x_r, x_r,
                          u"M" + R._fmt(d_nom), text_left=False)
            g.DrawString(sub_lbl, font_sub, brush_muted,
                         Drawing.PointF(float(w) * 0.5, float(h) - 22.0), sf)
    finally:
        sf_left.Dispose()
        sf_right.Dispose()


def _draw_extra_nut(R, g, w, h, bkey, row, lod, ctx):
    d_v = R._safe_num(row, u"d", 10.0)
    s_v = R._safe_num(row, u"s", 17.0)
    m_v = R._safe_num(row, u"m", 8.0)
    h_v = R._safe_num(row, u"h", m_v)
    t_bore = R._safe_num(row, u"t_bore", 0.75 * h_v)
    is_full = (to_unicode(lod).strip().upper() == u"FULL")

    pen_main, pen_thin = ctx["pen_main"], ctx["pen_thin_geo"]
    pen_hidden, pen_dim, pen_axis = ctx["pen_hidden"], ctx["pen_dim"], ctx["pen_axis"]
    brush_fill, brush_fill_alt = ctx["brush_fill"], ctx["brush_fill_alt"]
    brush_dim, brush_muted = ctx["brush_dim"], ctx["brush_muted"]
    font_dim, font_sub, sf = ctx["font_dim"], ctx["font_sub"], ctx["sf_center"]

    # 1) Лівий вид: фронтальний шестигранник із отвором (як у _draw_nut)
    cx1 = float(w) * 0.27
    cy1 = float(h) * 0.53
    r_circ = min(float(w) * 0.16, float(h) * 0.24, 42.0)
    r_flat = r_circ * 0.8660254
    r_hole = r_flat * max(0.32, min(0.62, d_v / max(1.0, s_v)))

    if bkey == "flange_nut":
        r_fl = min(r_circ * 1.24, float(h) * 0.29)
        g.FillEllipse(brush_fill_alt, cx1 - r_fl, cy1 - r_fl, 2.0 * r_fl, 2.0 * r_fl)
        g.DrawEllipse(pen_main, cx1 - r_fl, cy1 - r_fl, 2.0 * r_fl, 2.0 * r_fl)

    hex_pts = R._pts([
        (cx1 + r_circ * math.cos(math.radians(30.0 + 60.0 * k)),
         cy1 + r_circ * math.sin(math.radians(30.0 + 60.0 * k)))
        for k in range(6)
    ])
    g.FillPolygon(brush_fill, hex_pts)
    g.DrawPolygon(pen_main, hex_pts)

    if is_full:
        r_ch = r_flat * 0.94
        g.DrawEllipse(pen_thin, cx1 - r_ch, cy1 - r_ch, 2.0 * r_ch, 2.0 * r_ch)

    bg_brush = Drawing.SolidBrush(UITheme.PREVIEW_BG)
    try:
        g.FillEllipse(bg_brush, cx1 - r_hole, cy1 - r_hole, 2.0 * r_hole, 2.0 * r_hole)
    finally:
        bg_brush.Dispose()
    g.DrawEllipse(pen_main, cx1 - r_hole, cy1 - r_hole, 2.0 * r_hole, 2.0 * r_hole)

    if is_full:
        r_thr = min(r_flat - 3.0, r_hole + max(2.5, r_hole * 0.16))
        if r_thr > r_hole + 1.5:
            g.DrawArc(pen_thin, cx1 - r_thr, cy1 - r_thr, 2.0 * r_thr, 2.0 * r_thr, -70.0, 270.0)

    r_ax_x = (min(r_circ * 1.24, float(h) * 0.29) if bkey == "flange_nut" else r_flat) + 7.0
    r_ax_y = (min(r_circ * 1.24, float(h) * 0.29) if bkey == "flange_nut" else r_circ) + 6.0
    g.DrawLine(pen_axis, cx1 - r_ax_x, cy1, cx1 + r_ax_x, cy1)
    g.DrawLine(pen_axis, cx1, cy1 - r_ax_y, cx1, cy1 + r_ax_y)

    y_top_ref1 = cy1 - 0.5 * r_circ
    R._draw_dim_h(g, pen_dim, brush_dim, font_dim, sf,
                  cx1 - r_flat, cx1 + r_flat, 24.0, y_top_ref1, y_top_ref1,
                  u"S=" + R._fmt(s_v), text_above=True)
    R._draw_dim_h(g, pen_dim, brush_dim, font_dim, sf,
                  cx1 - r_hole, cx1 + r_hole, float(h) - 24.0, cy1, cy1,
                  u"M" + R._fmt(d_v), text_above=False)

    # 2) Правий вид: вертикальний вигляд збоку (3 грані, фаски, штриховий отвір, H/h)
    cx2 = float(w) * 0.69
    r_hex_s = min(float(w) * 0.125, 34.0)
    max_h_px = max(56.0, float(h) - 66.0)
    tot_h = max(48.0, min(max_h_px, (r_hex_s * 2.0) * (h_v / max(1.0, s_v * 1.15)) * 1.08))
    y_bot = 0.5 * (32.0 + float(h) - 26.0) + 0.5 * tot_h
    y_top = y_bot - tot_h
    r_hole_s = r_hex_s * 0.8660254 * max(0.32, min(0.62, d_v / max(1.0, s_v)))

    if bkey == "cap_nut":
        m_ratio = max(0.35, min(0.70, m_v / max(1.0, h_v)))
        h_hex = tot_h * m_ratio
        y_hex_top = y_bot - h_hex
        ch = min(4.5, h_hex * 0.22, r_hex_s * 0.14) if is_full else 0.0

        hex_side = R._pts([
            (cx2 - r_hex_s + ch, y_hex_top), (cx2 + r_hex_s - ch, y_hex_top),
            (cx2 + r_hex_s, y_hex_top + ch), (cx2 + r_hex_s, y_bot - ch),
            (cx2 + r_hex_s - ch, y_bot), (cx2 - r_hex_s + ch, y_bot),
            (cx2 - r_hex_s, y_bot - ch), (cx2 - r_hex_s, y_hex_top + ch),
        ])
        g.FillPolygon(brush_fill_alt, hex_side)
        g.DrawPolygon(pen_main, hex_side)
        g.DrawLine(pen_main, cx2 - 0.5 * r_hex_s, y_hex_top, cx2 - 0.5 * r_hex_s, y_bot)
        g.DrawLine(pen_main, cx2 + 0.5 * r_hex_s, y_hex_top, cx2 + 0.5 * r_hex_s, y_bot)

        # Плавний напівсферичний купол без звуження донизу
        r_dome = r_hex_s * 0.80
        h_dome = tot_h - h_hex
        r_arc_h = min(h_dome * 0.88, r_dome)
        y_dome_c = y_top + r_arc_h
        dome_pts = [(cx2 - r_dome, y_hex_top)]
        n_arc = 24
        for k in range(n_arc + 1):
            ang = math.pi * (1.0 - float(k) / float(n_arc))
            dome_pts.append((cx2 + r_dome * math.cos(ang), y_dome_c - r_arc_h * math.sin(ang)))
        dome_pts.append((cx2 + r_dome, y_hex_top))
        dome_poly = R._pts(dome_pts)
        g.FillPolygon(brush_fill, dome_poly)
        g.DrawPolygon(pen_main, dome_poly)

        # Глухий отвір штриховою лінією
        bore_frac = max(0.35, min(0.82, t_bore / max(1.0, h_v)))
        y_bore_top = y_bot - tot_h * bore_frac
        g.DrawLine(pen_hidden, cx2 - r_hole_s, y_bot, cx2 - r_hole_s, y_bore_top)
        g.DrawLine(pen_hidden, cx2 + r_hole_s, y_bot, cx2 + r_hole_s, y_bore_top)
        g.DrawLine(pen_hidden, cx2 - r_hole_s, y_bore_top, cx2 + r_hole_s, y_bore_top)
        dim_lbl = u"H=" + R._fmt(h_v)

    elif bkey == "lock_nut":
        m_ratio = max(0.45, min(0.78, m_v / max(1.0, h_v)))
        h_hex = tot_h * m_ratio
        y_hex_top = y_bot - h_hex
        ch = min(4.5, h_hex * 0.22, r_hex_s * 0.14) if is_full else 0.0

        hex_side = R._pts([
            (cx2 - r_hex_s + ch, y_hex_top), (cx2 + r_hex_s - ch, y_hex_top),
            (cx2 + r_hex_s, y_hex_top + ch), (cx2 + r_hex_s, y_bot - ch),
            (cx2 + r_hex_s - ch, y_bot), (cx2 - r_hex_s + ch, y_bot),
            (cx2 - r_hex_s, y_bot - ch), (cx2 - r_hex_s, y_hex_top + ch),
        ])
        g.FillPolygon(brush_fill_alt, hex_side)
        g.DrawPolygon(pen_main, hex_side)
        g.DrawLine(pen_main, cx2 - 0.5 * r_hex_s, y_hex_top, cx2 - 0.5 * r_hex_s, y_bot)
        g.DrawLine(pen_main, cx2 + 0.5 * r_hex_s, y_hex_top, cx2 + 0.5 * r_hex_s, y_bot)

        # Конус буртика + нейлонова вставка
        r_col = r_hex_s * 0.78
        r_col_top = r_col * 0.84
        y_cham = y_top + 0.35 * (y_hex_top - y_top)
        col_poly = R._pts([
            (cx2 - r_col, y_hex_top), (cx2 - r_col, y_cham),
            (cx2 - r_col_top, y_top), (cx2 + r_col_top, y_top),
            (cx2 + r_col, y_cham), (cx2 + r_col, y_hex_top),
        ])
        g.FillPolygon(brush_fill, col_poly)
        g.DrawPolygon(pen_main, col_poly)
        g.DrawLine(pen_thin, cx2 - r_col, y_cham, cx2 + r_col, y_cham)

        g.DrawLine(pen_hidden, cx2 - r_hole_s, y_bot, cx2 - r_hole_s, y_top)
        g.DrawLine(pen_hidden, cx2 + r_hole_s, y_bot, cx2 + r_hole_s, y_top)
        dim_lbl = u"H=" + R._fmt(h_v)

    else:
        # flange_nut
        h_fl = max(7.0, min(14.0, tot_h * 0.24))
        y_fl_top = y_bot - h_fl
        r_fl_s = r_hex_s * 1.24
        ch = min(4.5, (tot_h - h_fl) * 0.22, r_hex_s * 0.14) if is_full else 0.0

        fl_poly = R._pts([
            (cx2 - r_fl_s, y_bot), (cx2 + r_fl_s, y_bot),
            (cx2 + r_fl_s, y_fl_top + 2.5), (cx2 + r_hex_s * 0.96, y_fl_top),
            (cx2 - r_hex_s * 0.96, y_fl_top), (cx2 - r_fl_s, y_fl_top + 2.5),
        ])
        g.FillPolygon(brush_fill_alt, fl_poly)
        g.DrawPolygon(pen_main, fl_poly)

        hex_side = R._pts([
            (cx2 - r_hex_s + ch, y_top), (cx2 + r_hex_s - ch, y_top),
            (cx2 + r_hex_s, y_top + ch), (cx2 + r_hex_s, y_fl_top),
            (cx2 - r_hex_s, y_fl_top), (cx2 - r_hex_s, y_top + ch),
        ])
        g.FillPolygon(brush_fill, hex_side)
        g.DrawPolygon(pen_main, hex_side)
        g.DrawLine(pen_main, cx2 - 0.5 * r_hex_s, y_top, cx2 - 0.5 * r_hex_s, y_fl_top)
        g.DrawLine(pen_main, cx2 + 0.5 * r_hex_s, y_top, cx2 + 0.5 * r_hex_s, y_fl_top)

        g.DrawLine(pen_hidden, cx2 - r_hole_s, y_bot, cx2 - r_hole_s, y_top)
        g.DrawLine(pen_hidden, cx2 + r_hole_s, y_bot, cx2 + r_hole_s, y_top)
        dim_lbl = u"h=" + R._fmt(h_v)

    g.DrawLine(pen_axis, cx2, y_top - 8.0, cx2, y_bot + 8.0)

    x_ref_max = cx2 + (r_hex_s * 1.24 if bkey == "flange_nut" else r_hex_s)
    sf_left = Drawing.StringFormat()
    sf_left.Alignment = Drawing.StringAlignment.Near
    sf_left.LineAlignment = Drawing.StringAlignment.Near
    try:
        R._draw_dim_v(g, pen_dim, brush_dim, font_dim, sf_left,
                      y_top, y_bot, min(float(w) - 42.0, x_ref_max + 10.0),
                      x_ref_max, x_ref_max, dim_lbl, text_left=False)
    finally:
        sf_left.Dispose()


def _draw_shaft_part(R, g, w, h, bkey, row, lod, length_val, extra, ctx):
    cx, cy = float(w) * 0.5, float(h) * 0.51
    if bkey == "circlip":
        rkind = to_unicode(row.get(u"ring_kind", u"external")).strip().lower()
        ro = min(float(w), float(h)) * 0.27
        ri = ro * 0.70
        g.FillEllipse(ctx["brush_fill"], cx - ro, cy - ro, 2.0 * ro, 2.0 * ro)
        g.DrawEllipse(ctx["pen_main"], cx - ro, cy - ro, 2.0 * ro, 2.0 * ro)
        bg = Drawing.SolidBrush(UITheme.PREVIEW_BG)
        try:
            g.FillEllipse(bg, cx - ri, cy - ri, 2.0 * ri, 2.0 * ri)
            g.FillRectangle(bg, cx - 8.0, cy - ro - 4.0, 16.0, ro - ri + 12.0)
            g.DrawEllipse(ctx["pen_main"], cx - ri, cy - ri, 2.0 * ri, 2.0 * ri)
            if rkind == u"external":
                r_lc, r_lug, r_h = ro + 2.5, 5.5, 2.0
                kind_lbl = u"Вал Ø{0}; s={1} мм (зовн.)"
            else:
                r_lc, r_lug, r_h = max(8.0, ri - 3.0), 5.0, 1.8
                kind_lbl = u"Отвір Ø{0}; s={1} мм (внутр.)"
            for sgn in (-1.0, 1.0):
                ang = -0.5 * math.pi + sgn * 0.38
                lx = cx + r_lc * math.cos(ang)
                ly = cy + r_lc * math.sin(ang)
                g.FillEllipse(ctx["brush_fill"], lx - r_lug, ly - r_lug, 2.0 * r_lug, 2.0 * r_lug)
                g.DrawEllipse(ctx["pen_main"], lx - r_lug, ly - r_lug, 2.0 * r_lug, 2.0 * r_lug)
                g.FillEllipse(bg, lx - r_h, ly - r_h, 2.0 * r_h, 2.0 * r_h)
                g.DrawEllipse(ctx["pen_main"], lx - r_h, ly - r_h, 2.0 * r_h, 2.0 * r_h)
        finally:
            bg.Dispose()
        g.DrawLine(ctx["pen_axis"], cx - ro - 8.0, cy, cx + ro + 8.0, cy)
        g.DrawLine(ctx["pen_axis"], cx, cy - ro - 8.0, cx, cy + ro + 8.0)
        g.DrawString(kind_lbl.format(R._fmt(R._safe_num(row, u"d_nom", 30.0)), R._fmt(R._safe_num(row, u"s", 1.5))),
                     ctx["font_sub"], ctx["brush_muted"], Drawing.PointF(cx, float(h) - 22.0), ctx["sf_center"])
    elif bkey == "parallel_key":
        b_v = R._safe_num(row, u"b", 12.0)
        h_v = R._safe_num(row, u"h", 8.0)
        var = to_unicode(extra.get("variant", u"A")).strip().upper()
        x_l, x_r = 46.0, float(w) - 46.0
        ry = 18.0
        if var == u"A":
            pts = []
            for k in range(13):
                ang = -0.5 * math.pi + math.pi * (float(k) / 12.0)
                pts.append((x_r - ry + ry * math.cos(ang), cy + ry * math.sin(ang)))
            for k in range(13):
                ang = 0.5 * math.pi + math.pi * (float(k) / 12.0)
                pts.append((x_l + ry + ry * math.cos(ang), cy + ry * math.sin(ang)))
            poly = R._pts(pts)
            g.FillPolygon(ctx["brush_fill"], poly)
            g.DrawPolygon(ctx["pen_main"], poly)
            var_tag = u"Вик. А"
        else:
            g.FillRectangle(ctx["brush_fill"], x_l, cy - ry, x_r - x_l, 2.0 * ry)
            g.DrawRectangle(ctx["pen_main"], x_l, cy - ry, x_r - x_l, 2.0 * ry)
            var_tag = u"Вик. Б"
        g.DrawLine(ctx["pen_axis"], x_l - 8.0, cy, x_r + 8.0, cy)
        R._draw_dim_h(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], ctx["sf_center"],
                      x_l, x_r, 28.0, cy - ry, cy - ry, u"L=" + R._fmt(length_val), text_above=True)
        g.DrawString(u"b×h = {0}×{1} мм; {2}".format(R._fmt(b_v), R._fmt(h_v), var_tag),
                     ctx["font_sub"], ctx["brush_muted"], Drawing.PointF(cx, float(h) - 22.0), ctx["sf_center"])
    else:
        d_v = R._safe_num(row, u"d", 10.0)
        is_full = (to_unicode(lod).strip().upper() == u"FULL")
        x_l, x_r = 46.0, float(w) - 56.0
        ry = 15.0
        ch = 3.5 if is_full else 0.0
        pin_poly = R._pts([
            (x_l + ch, cy - ry), (x_r - ch, cy - ry),
            (x_r, cy - ry + ch), (x_r, cy + ry - ch),
            (x_r - ch, cy + ry), (x_l + ch, cy + ry),
            (x_l, cy + ry - ch), (x_l, cy - ry + ch),
        ])
        g.FillPolygon(ctx["brush_fill"], pin_poly)
        g.DrawPolygon(ctx["pen_main"], pin_poly)
        if is_full:
            g.DrawLine(ctx["pen_thin_geo"], x_l + ch, cy - ry, x_l + ch, cy + ry)
            g.DrawLine(ctx["pen_thin_geo"], x_r - ch, cy - ry, x_r - ch, cy + ry)
        g.DrawLine(ctx["pen_axis"], x_l - 8.0, cy, x_r + 8.0, cy)
        y_top_dim = max(24.0, cy - ry - 22.0)
        R._draw_dim_h(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], ctx["sf_center"],
                      x_l, x_r, y_top_dim, cy - ry, cy - ry, u"L=" + R._fmt(length_val), text_above=True)
        sf_left = Drawing.StringFormat()
        sf_left.Alignment = Drawing.StringAlignment.Near
        sf_left.LineAlignment = Drawing.StringAlignment.Near
        try:
            R._draw_dim_v(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], sf_left,
                          cy - ry, cy + ry, x_r + 10.0, x_r, x_r, u"Ø" + R._fmt(d_v), text_left=False)
        finally:
            sf_left.Dispose()
        g.DrawString(u"Ø" + R._fmt(d_v) + u" мм", ctx["font_sub"], ctx["brush_muted"],
                     Drawing.PointF(cx, float(h) - 22.0), ctx["sf_center"])


def _draw_bearing(R, g, w, h, row, extra, ctx):
    """2D-розріз підшипника кочення (solid / rings_block / detailed із доріжками кочення й фасками)."""
    d_in = R._safe_num(row, u"d", 40.0)
    d_out = R._safe_num(row, u"D", 80.0)
    b_w = R._safe_num(row, u"B", 18.0)
    var = to_unicode(extra.get("variant", u"solid")).strip().lower()

    cx, cy = float(w) * 0.5, float(h) * 0.51
    ro = min(float(h) * 0.30, 64.0)
    ri = ro * max(0.32, min(0.70, d_in / max(1.0, d_out)))
    bw = max(28.0, min(58.0, ro * 2.0 * (b_w / max(1.0, d_out)) * 1.45))
    xl, xr = cx - 0.5 * bw, cx + 0.5 * bw
    dr_px = ro - ri
    ch_px = min(3.5, 0.10 * bw, 0.14 * dr_px)

    for sgn in (-1.0, 1.0):
        y1, y2 = cy + sgn * ri, cy + sgn * ro
        ya, yb = min(y1, y2), max(y1, y2)
        if var == u"solid":
            g.FillRectangle(ctx["brush_hatch"], xl, ya, bw, yb - ya)
            g.DrawRectangle(ctx["pen_main"], xl, ya, bw, yb - ya)
        elif var == u"rings_block":
            dh = (yb - ya) * 0.30
            g.FillRectangle(ctx["brush_hatch"], xl, ya, bw, dh)
            g.DrawRectangle(ctx["pen_main"], xl, ya, bw, dh)
            g.FillRectangle(ctx["brush_hatch"], xl, yb - dh, bw, dh)
            g.DrawRectangle(ctx["pen_main"], xl, yb - dh, bw, dh)
            g.FillRectangle(ctx["brush_fill_alt"], xl + 3.0, ya + dh, bw - 6.0, yb - ya - 2.0 * dh)
            g.DrawRectangle(ctx["pen_main"], xl + 3.0, ya + dh, bw - 6.0, yb - ya - 2.0 * dh)
        else:
            # Детальний: кільця з дуговими доріжками кочення + кульки
            ym = 0.5 * (ya + yb)
            rb = min(0.36 * bw, 0.29 * dr_px)
            rg = rb * 1.05
            land_off = 0.56 * rb
            half_gw = math.sqrt(max(1.0, rg * rg - land_off * land_off))
            half_gw = min(half_gw, 0.42 * bw)

            # Внутрішнє кільце (ближче до осі cy) та зовнішнє (далі від осі cy)
            y_in_edge = y1
            y_in_land = ym - sgn * land_off
            y_out_edge = y2
            y_out_land = ym + sgn * land_off

            def _draw_grooved_ring(y_edge, y_land, is_outer):
                # Напрямок від центру кульки ym до стінки кільця
                dir_y = 1.0 if (y_edge > ym) else -1.0
                # Дуга жолоба від (cx - half_gw, y_land) через дно жолоба до (cx + half_gw, y_land)
                a0 = math.atan2(y_land - ym, -half_gw)
                a1 = math.atan2(y_land - ym, half_gw)
                # Вибираємо короткий шлях дуги через сторону dir_y
                if dir_y > 0.0:
                    if a0 < 0.0:
                        a0 += 2.0 * math.pi
                    if a1 < 0.0:
                        a1 += 2.0 * math.pi
                else:
                    if a0 > 0.0:
                        a0 -= 2.0 * math.pi
                    if a1 > 0.0:
                        a1 -= 2.0 * math.pi
                pts = [
                    (xl + ch_px, y_edge),
                    (xr - ch_px, y_edge),
                    (xr, y_edge - dir_y * ch_px),
                    (xr, y_land),
                    (cx + half_gw, y_land),
                ]
                n_a = 12
                for k in range(n_a + 1):
                    ang = a1 + (a0 - a1) * (float(k) / float(n_a))
                    pts.append((cx + rg * math.cos(ang), ym + rg * math.sin(ang)))
                pts.extend([
                    (xl, y_land),
                    (xl, y_edge - dir_y * ch_px),
                ])
                poly = R._pts(pts)
                g.FillPolygon(ctx["brush_hatch"], poly)
                g.DrawPolygon(ctx["pen_main"], poly)

            _draw_grooved_ring(y_in_edge, y_in_land, False)
            _draw_grooved_ring(y_out_edge, y_out_land, True)
            g.FillEllipse(ctx["brush_fill_alt"], cx - rb, ym - rb, 2.0 * rb, 2.0 * rb)
            g.DrawEllipse(ctx["pen_main"], cx - rb, ym - rb, 2.0 * rb, 2.0 * rb)

    g.DrawLine(ctx["pen_axis"], xl - 12.0, cy, xr + 12.0, cy)
    y_top_dim = max(22.0, cy - ro - 16.0)
    R._draw_dim_h(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], ctx["sf_center"],
                  xl, xr, y_top_dim, cy - ro, cy - ro, u"B=" + R._fmt(b_w), text_above=True)
    sf_l = Drawing.StringFormat()
    sf_l.Alignment = Drawing.StringAlignment.Near
    sf_r = Drawing.StringFormat()
    sf_r.Alignment = Drawing.StringAlignment.Far
    try:
        R._draw_dim_v(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], sf_r,
                      cy - ri, cy + ri, xl - 12.0, xl, xl, u"d=" + R._fmt(d_in), text_left=True)
        R._draw_dim_v(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], sf_l,
                      cy - ro, cy + ro, xr + 12.0, xr, xr, u"D=" + R._fmt(d_out), text_left=False)
    finally:
        sf_l.Dispose()
        sf_r.Dispose()
    g.DrawString(u"d={0}; D={1}; B={2}".format(R._fmt(d_in), R._fmt(d_out), R._fmt(b_w)),
                 ctx["font_sub"], ctx["brush_muted"], Drawing.PointF(cx, float(h) - 20.0), ctx["sf_center"])


def _draw_boss(R, g, w, h, row, length_val, extra, ctx):
    cx, cy = float(w) * 0.5, float(h) * 0.52
    rw, rh = 34.0, 48.0
    var = to_unicode(extra.get("variant", u"straight")).strip().lower()
    if var == u"angled45":
        cut = 26.0
        outer = R._pts([
            (cx - rw, cy - rh), (cx + rw, cy - rh),
            (cx + rw, cy + rh - cut), (cx - rw, cy + rh),
        ])
        g.FillPolygon(ctx["brush_hatch"], outer)
        g.DrawPolygon(ctx["pen_main"], outer)

        def _yb(x):
            return cy + rh - cut * (x - (cx - rw)) / (2.0 * rw)

        bg = Drawing.SolidBrush(UITheme.PREVIEW_BG)
        try:
            g.FillRectangle(bg, cx - 16.0, cy - rh, 32.0, 40.0)
            bore_poly = R._pts([
                (cx - 9.0, cy - rh + 40.0), (cx + 9.0, cy - rh + 40.0),
                (cx + 9.0, _yb(cx + 9.0)), (cx - 9.0, _yb(cx - 9.0)),
            ])
            g.FillPolygon(bg, bore_poly)
        finally:
            bg.Dispose()
        g.DrawLine(ctx["pen_main"], cx - 16.0, cy - rh, cx - 16.0, cy - rh + 40.0)
        g.DrawLine(ctx["pen_main"], cx + 16.0, cy - rh, cx + 16.0, cy - rh + 40.0)
        g.DrawLine(ctx["pen_main"], cx - 16.0, cy - rh + 40.0, cx + 16.0, cy - rh + 40.0)
        g.DrawLine(ctx["pen_main"], cx - 9.0, cy - rh + 40.0, cx - 9.0, _yb(cx - 9.0))
        g.DrawLine(ctx["pen_main"], cx + 9.0, cy - rh + 40.0, cx + 9.0, _yb(cx + 9.0))
        ang_tag = u"45°"
    else:
        g.FillRectangle(ctx["brush_hatch"], cx - rw, cy - rh, 2.0 * rw, 2.0 * rh)
        g.DrawRectangle(ctx["pen_main"], cx - rw, cy - rh, 2.0 * rw, 2.0 * rh)
        bg = Drawing.SolidBrush(UITheme.PREVIEW_BG)
        try:
            g.FillRectangle(bg, cx - 16.0, cy - rh, 32.0, 40.0)
            g.FillRectangle(bg, cx - 9.0, cy - rh + 40.0, 18.0, 2.0 * rh - 40.0)
        finally:
            bg.Dispose()
        g.DrawLine(ctx["pen_main"], cx - 16.0, cy - rh, cx - 16.0, cy - rh + 40.0)
        g.DrawLine(ctx["pen_main"], cx + 16.0, cy - rh, cx + 16.0, cy - rh + 40.0)
        g.DrawLine(ctx["pen_main"], cx - 16.0, cy - rh + 40.0, cx + 16.0, cy - rh + 40.0)
        g.DrawLine(ctx["pen_main"], cx - 9.0, cy - rh + 40.0, cx - 9.0, cy + rh)
        g.DrawLine(ctx["pen_main"], cx + 9.0, cy - rh + 40.0, cx + 9.0, cy + rh)
        ang_tag = u"90°"
    g.DrawLine(ctx["pen_axis"], cx, cy - rh - 8.0, cx, cy + rh + 8.0)
    R._draw_dim_h(g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], ctx["sf_center"],
                  cx - rw, cx + rw, 22.0, cy - rh, cy - rh, u"Ø" + R._fmt(R._safe_num(row, u"D_out", 34.0)), text_above=True)
    g.DrawString(u"{0}; H={1} мм; {2}".format(to_unicode(row.get(u"thread_lbl", u"M20")), R._fmt(length_val), ang_tag),
                 ctx["font_sub"], ctx["brush_muted"], Drawing.PointF(cx, float(h) - 20.0), ctx["sf_center"])


def _draw_pipe_clamp(R, g, w, h, row, extra, ctx):
    cx, cy = float(w) * 0.5, float(h) * 0.44
    rp = 34.0
    with_kit = bool(extra.get("aux_opt1", True))
    g.DrawEllipse(ctx["pen_hidden"], cx - rp, cy - rp, 2.0 * rp, 2.0 * rp)
    g.DrawArc(ctx["pen_main"], cx - rp - 6.0, cy - rp - 6.0, 2.0 * (rp + 6.0), 2.0 * (rp + 6.0), 180.0, 180.0)
    g.DrawLine(ctx["pen_main"], cx - rp - 6.0, cy, cx - rp - 6.0, cy + 56.0)
    g.DrawLine(ctx["pen_main"], cx + rp + 6.0, cy, cx + rp + 6.0, cy + 56.0)
    if with_kit:
        for lx in (cx - rp - 6.0, cx + rp + 6.0):
            g.FillRectangle(ctx["brush_fill_alt"], lx - 8.0, cy + 34.0, 16.0, 3.0)
            g.DrawRectangle(ctx["pen_main"], lx - 8.0, cy + 34.0, 16.0, 3.0)
            for k in (0, 1):
                yn = cy + 37.0 + k * 6.0
                g.FillRectangle(ctx["brush_fill_alt"], lx - 6.5, yn, 13.0, 6.0)
                g.DrawRectangle(ctx["pen_main"], lx - 6.5, yn, 13.0, 6.0)
    g.DrawLine(ctx["pen_axis"], cx - rp - 16.0, cy, cx + rp + 16.0, cy)
    g.DrawLine(ctx["pen_axis"], cx, cy - rp - 14.0, cx, cy + 62.0)
    g.DrawString(u"Труба Ø{0}; M{1}".format(R._fmt(R._safe_num(row, u"D_pipe", 114.3)), R._fmt(R._safe_num(row, u"d_rod", 12.0))),
                 ctx["font_sub"], ctx["brush_muted"], Drawing.PointF(cx, float(h) - 20.0), ctx["sf_center"])


def _draw_lifting_lug(R, g, w, h, row, extra, ctx):
    """2D-ескіз монтажного вушка ГОСТ 13716-73 із точною дотичною дугою R, отвором Ø та розмірами."""
    b_base = max(10.0, R._safe_num(row, u"B_base", 90.0))
    h_c = max(10.0, R._safe_num(row, u"H_center", 55.0))
    r_top = max(5.0, R._safe_num(row, u"R_top", 32.0))
    d_eye = max(4.0, R._safe_num(row, u"d_eye", 26.0))
    s_th = R._safe_num(row, u"S_thick", 10.0)
    q_ton = R._safe_num(row, u"q_ton", 1.0)
    with_pad = bool(extra.get("aux_opt1", True))
    pad_l = max(b_base, R._safe_num(row, u"pad_L", 1.5 * b_base))
    pad_s = max(2.0, R._safe_num(row, u"pad_s", 0.6 * s_th))

    hb = 0.5 * b_base
    dist_t = math.hypot(hb, h_c)
    th = (math.atan2(-h_c, hb) + math.acos(r_top / dist_t)) if dist_t > (r_top + 1e-3) else 0.0

    # Точний контур вушка: бічні дотичні + плавна верхня дуга радіуса R_top
    n_arc = 28
    a_start = th
    a_end = math.pi - th
    contour_mm = [(-hb, 0.0), (hb, 0.0)]
    for k in range(n_arc + 1):
        ang = a_start + (a_end - a_start) * (float(k) / float(n_arc))
        contour_mm.append((r_top * math.cos(ang), h_c + r_top * math.sin(ang)))

    tot_w_mm = pad_l if with_pad else max(b_base, 2.0 * r_top)
    pad_vis_mm = max(pad_s, 0.07 * (h_c + r_top)) if with_pad else 0.0
    tot_h_mm = (h_c + r_top) + pad_vis_mm

    pad_l_px, pad_r_px, pad_t_px, pad_b_px = 46.0, 56.0, 26.0, 44.0
    avail_w = max(60.0, float(w) - pad_l_px - pad_r_px)
    avail_h = max(60.0, float(h) - pad_t_px - pad_b_px)
    scale = min(avail_w / max(10.0, tot_w_mm), avail_h / max(10.0, tot_h_mm))

    cx = pad_l_px + 0.5 * avail_w
    y_base = pad_t_px + 0.5 * (avail_h - tot_h_mm * scale) + (h_c + r_top) * scale
    yc = y_base - h_c * scale
    r_top_px = r_top * scale
    r_eye_px = max(4.0, 0.5 * d_eye * scale)
    hb_px = hb * scale

    def to_px(xm, ym):
        return (cx + xm * scale, y_base - ym * scale)

    poly = R._pts([to_px(xm, ym) for xm, ym in contour_mm])
    g.FillPolygon(ctx["brush_fill"], poly)
    g.DrawPolygon(ctx["pen_main"], poly)

    # Отвір під строп
    bg = Drawing.SolidBrush(UITheme.PREVIEW_BG)
    try:
        g.FillEllipse(bg, cx - r_eye_px, yc - r_eye_px, 2.0 * r_eye_px, 2.0 * r_eye_px)
    finally:
        bg.Dispose()
    g.DrawEllipse(ctx["pen_main"], cx - r_eye_px, yc - r_eye_px, 2.0 * r_eye_px, 2.0 * r_eye_px)

    # Підкладний лист знизу
    pad_h_px = 0.0
    if with_pad:
        pad_w_px = pad_l * scale
        pad_h_px = max(5.0, pad_vis_mm * scale)
        g.FillRectangle(ctx["brush_hatch"], cx - 0.5 * pad_w_px, y_base, pad_w_px, pad_h_px)
        g.DrawRectangle(ctx["pen_main"], cx - 0.5 * pad_w_px, y_base, pad_w_px, pad_h_px)

    # Осьові лінії
    g.DrawLine(ctx["pen_axis"], cx, yc - r_top_px - 7.0, cx, y_base + pad_h_px + 6.0)
    g.DrawLine(ctx["pen_axis"], cx - r_top_px - 6.0, yc, cx + r_top_px + 6.0, yc)

    # Стрілка радіуса R під 135°
    ang_r = math.radians(135.0)
    rx_end = cx + r_top_px * math.cos(ang_r)
    ry_end = yc - r_top_px * math.sin(ang_r)
    dx_r, dy_r = rx_end - cx, ry_end - yc
    len_r = max(1.0, math.hypot(dx_r, dy_r))
    g.DrawLine(ctx["pen_dim"], cx, yc, rx_end, ry_end)
    R._draw_arrow(g, ctx["brush_dim"], rx_end, ry_end, dx_r / len_r, dy_r / len_r)

    sf_left = Drawing.StringFormat()
    sf_left.Alignment = Drawing.StringAlignment.Near
    sf_left.LineAlignment = Drawing.StringAlignment.Near
    sf_right = Drawing.StringFormat()
    sf_right.Alignment = Drawing.StringAlignment.Far
    sf_right.LineAlignment = Drawing.StringAlignment.Near
    try:
        g.DrawString(
            u"R=" + R._fmt(r_top),
            ctx["font_dim"], ctx["brush_dim"],
            Drawing.PointF(rx_end - 4.0, ry_end - 11.0), sf_right
        )
        x_dim_h = max(cx + hb_px, cx + (0.5 * pad_l * scale if with_pad else hb_px)) + 10.0
        x_dim_h = min(float(w) - 44.0, x_dim_h)
        R._draw_dim_v(
            g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], sf_left,
            yc, y_base, x_dim_h, cx + r_top_px, cx + hb_px,
            u"H=" + R._fmt(h_c), text_left=False
        )
        y_dim_b = min(float(h) - 24.0, y_base + pad_h_px + 10.0)
        R._draw_dim_h(
            g, ctx["pen_dim"], ctx["brush_dim"], ctx["font_dim"], ctx["sf_center"],
            cx - hb_px, cx + hb_px, y_dim_b, y_base, y_base,
            u"B=" + R._fmt(b_base), text_above=False
        )
        top_txt = u"Q={0} т; Ø{1}; S={2} мм".format(R._fmt(q_ton), R._fmt(d_eye), R._fmt(s_th))
        g.DrawString(top_txt, ctx["font_sub"], ctx["brush_muted"],
                     Drawing.PointF(float(w) * 0.5, 6.0), ctx["sf_center"])
    finally:
        sf_left.Dispose()
        sf_right.Dispose()


def _draw_vessel_lug(R, g, w, h, row, extra, ctx):
    x0, y_bot = float(w) * 0.34, float(h) - 38.0
    y_top = 34.0
    l_px = 78.0
    if bool(extra.get("aux_opt1", True)):
        g.FillRectangle(ctx["brush_hatch"], x0 - 10.0, y_top - 8.0, 10.0, y_bot - y_top + 16.0)
        g.DrawRectangle(ctx["pen_main"], x0 - 10.0, y_top - 8.0, 10.0, y_bot - y_top + 16.0)
    poly = R._pts([(x0, y_bot - 10.0), (x0 + l_px, y_bot - 10.0), (x0 + l_px, y_bot - 26.0), (x0 + 26.0, y_top), (x0, y_top)])
    g.FillPolygon(ctx["brush_fill"], poly)
    g.DrawPolygon(ctx["pen_main"], poly)
    g.FillRectangle(ctx["brush_fill_alt"], x0, y_bot - 10.0, l_px, 10.0)
    g.DrawRectangle(ctx["pen_main"], x0, y_bot - 10.0, l_px, 10.0)
    g.DrawString(u"Q={0} кН; H={1}; L={2}".format(
        R._fmt(R._safe_num(row, u"load_kn", 25.0)), R._fmt(R._safe_num(row, u"H", 365.0)), R._fmt(R._safe_num(row, u"L_out", 200.0))
    ), ctx["font_sub"], ctx["brush_muted"], Drawing.PointF(float(w) * 0.5, float(h) - 20.0), ctx["sf_center"])


def _draw_saddle_support(R, g, w, h, row, extra, ctx):
    cx, y_bot = float(w) * 0.5, float(h) - 36.0
    rv = 58.0
    yc = y_bot - 78.0
    bw = rv * 1.65
    with_pad = bool(extra.get("aux_opt1", True))
    # Опорна плита та стінка
    g.FillRectangle(ctx["brush_fill"], cx - 0.5 * bw, yc + 0.48 * rv, bw, y_bot - (yc + 0.48 * rv))
    g.DrawRectangle(ctx["pen_main"], cx - 0.5 * bw, yc + 0.48 * rv, bw, y_bot - (yc + 0.48 * rv))
    bg = Drawing.SolidBrush(UITheme.PREVIEW_BG)
    try:
        g.FillEllipse(bg, cx - rv, yc - rv, 2.0 * rv, 2.0 * rv)
    finally:
        bg.Dispose()
    g.DrawEllipse(ctx["pen_hidden"], cx - rv, yc - rv, 2.0 * rv, 2.0 * rv)
    if with_pad:
        pad_pts = []
        r_pad_out = rv + 5.0
        for k in range(13):
            ang = math.radians(25.0 + (130.0 * float(k) / 12.0))
            pad_pts.append((cx + rv * math.cos(ang), yc + rv * math.sin(ang)))
        for k in range(12, -1, -1):
            ang = math.radians(25.0 + (130.0 * float(k) / 12.0))
            pad_pts.append((cx + r_pad_out * math.cos(ang), yc + r_pad_out * math.sin(ang)))
        pad_poly = R._pts(pad_pts)
        g.FillPolygon(ctx["brush_fill_alt"], pad_poly)
        g.DrawPolygon(ctx["pen_main"], pad_poly)
        lbl_pad = u" (+ підкл.)"
    else:
        g.DrawArc(ctx["pen_main"], cx - rv, yc - rv, 2.0 * rv, 2.0 * rv, 30.0, 120.0)
        lbl_pad = u""
    g.FillRectangle(ctx["brush_hatch"], cx - 0.5 * bw - 4.0, y_bot - 8.0, bw + 8.0, 8.0)
    g.DrawRectangle(ctx["pen_main"], cx - 0.5 * bw - 4.0, y_bot - 8.0, bw + 8.0, 8.0)
    g.DrawLine(ctx["pen_axis"], cx, yc - rv - 6.0, cx, y_bot + 6.0)
    g.DrawString(u"Ø{0}; H={1}; 120°{2}".format(
        R._fmt(R._safe_num(row, u"D_vessel", 1000.0)), R._fmt(R._safe_num(row, u"H_center", 700.0)), lbl_pad
    ), ctx["font_sub"], ctx["brush_muted"], Drawing.PointF(cx, float(h) - 20.0), ctx["sf_center"])