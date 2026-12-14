# -*- coding: utf-8 -*-
"""
Кольорова тема інтерфейсу (UITheme) та векторний 2D-рендерер креслень деталей (GDI+) v0.19.0.
Підтримує: плоскі та пружинні шайби, гайки, болти, гвинти з внутр. шестигранником,
шпильки (фланцеві та корпусні), фланці (з патрубками), повні фланцеві з'єднання,
кругові кріпильні вузли без фланців, крутовигнуті відводи, концентричні переходи
та металопрокат (швелери, двотаври, кутики).
"""

import math
import clr

clr.AddReference("System.Drawing")
import System
import System.Drawing as Drawing
import System.Drawing.Drawing2D as Drawing2D
import System.Drawing.Text as DrawingText

from sp_lib.core import to_unicode, opt_float, fmt_num_ua
from sp_lib.builders import (
    compute_flange_rz_profile,
    compute_flange_blind_rz_profile,
    compute_elliptical_closure_rz_profile,
    compute_reducer_rz_profile,
    sample_contour_2d,
    compute_steel_channel_contour,
    compute_steel_ibeam_contour,
    compute_steel_angle_contour,
    compute_steel_rect_tube_contours,
)
from sp_lib.assembly import compute_joint_stackup


class UITheme(object):
    """Палітра кольорів і шрифтів у стилі сучасних CAD-інструментів (Світла / Темна / Класична)."""
    CURRENT_THEME = "light"
    UI_STYLE = "modern"

    BG_APP = Drawing.Color.FromArgb(242, 245, 249)
    BG_HEADER = Drawing.Color.FromArgb(26, 36, 51)
    BG_HEADER_BTN = Drawing.Color.FromArgb(40, 54, 74)
    BG_HEADER_BTN_HOVER = Drawing.Color.FromArgb(56, 74, 100)
    BORDER_HEADER_BTN = Drawing.Color.FromArgb(78, 97, 124)

    CARD_BG = Drawing.Color.White
    CARD_BORDER = Drawing.Color.FromArgb(204, 214, 226)
    DIVIDER = Drawing.Color.FromArgb(224, 230, 238)
    SURFACE_ALT = Drawing.Color.FromArgb(248, 250, 252)
    INPUT_BG = Drawing.Color.White
    INPUT_BORDER = Drawing.Color.FromArgb(178, 192, 209)
    CHIP_BG = Drawing.Color.FromArgb(241, 245, 249)
    CHIP_BORDER = Drawing.Color.FromArgb(196, 208, 222)

    ACCENT = Drawing.Color.FromArgb(0, 114, 206)
    ACCENT_HOVER = Drawing.Color.FromArgb(0, 94, 174)
    ACCENT_SOFT = Drawing.Color.FromArgb(232, 243, 252)

    BTN_SEC_BG = Drawing.Color.FromArgb(245, 247, 250)
    BTN_SEC_HOVER = Drawing.Color.FromArgb(231, 237, 244)
    BTN_SEC_BORDER = Drawing.Color.FromArgb(192, 203, 216)

    TEXT_PRIMARY = Drawing.Color.FromArgb(28, 37, 48)
    TEXT_SECONDARY = Drawing.Color.FromArgb(95, 109, 126)
    TEXT_HEADER_SUB = Drawing.Color.FromArgb(164, 180, 200)

    STATUS_OK = Drawing.Color.FromArgb(22, 128, 61)
    STATUS_ERR = Drawing.Color.FromArgb(185, 28, 28)
    STATUS_WARN = Drawing.Color.FromArgb(180, 95, 0)
    STATUS_INFO = Drawing.Color.FromArgb(3, 105, 161)
    FAV_STAR = Drawing.Color.FromArgb(217, 119, 6)

    PREVIEW_BG = Drawing.Color.FromArgb(250, 252, 255)
    PREVIEW_GRID = Drawing.Color.FromArgb(236, 241, 247)
    PREVIEW_FILL = Drawing.Color.FromArgb(223, 234, 246)
    PREVIEW_FILL_ALT = Drawing.Color.FromArgb(238, 244, 250)
    PREVIEW_LINE = Drawing.Color.FromArgb(35, 53, 74)
    PREVIEW_AXIS = Drawing.Color.FromArgb(210, 82, 82)
    PREVIEW_DIM = Drawing.Color.FromArgb(0, 102, 184)
    PREVIEW_THIN = Drawing.Color.FromArgb(100, 118, 140)
    PREVIEW_HIDDEN = Drawing.Color.FromArgb(120, 136, 156)
    PREVIEW_HATCH = Drawing.Color.FromArgb(152, 178, 206)
    PREVIEW_HIGHLIGHT = Drawing.Color.FromArgb(234, 88, 12)

    @classmethod
    def apply(cls, theme="light", ui_style="modern"):
        """Перемикає активну палітру UITheme (light / dark / classic)."""
        c_rgb = Drawing.Color.FromArgb
        style_norm = "classic" if str(ui_style).lower() == "classic" else "modern"
        cls.UI_STYLE = style_norm
        if style_norm == "classic":
            theme_norm = "light"
        else:
            theme_norm = "dark" if str(theme).lower() == "dark" else "light"

        cls.CURRENT_THEME = theme_norm

        if theme_norm == "dark":
            cls.BG_APP = c_rgb(30, 36, 43)
            cls.BG_HEADER = c_rgb(19, 24, 30)
            cls.BG_HEADER_BTN = c_rgb(35, 44, 55)
            cls.BG_HEADER_BTN_HOVER = c_rgb(49, 61, 76)
            cls.BORDER_HEADER_BTN = c_rgb(65, 80, 99)

            cls.CARD_BG = c_rgb(37, 45, 55)
            cls.CARD_BORDER = c_rgb(60, 73, 89)
            cls.DIVIDER = c_rgb(54, 66, 80)
            cls.SURFACE_ALT = c_rgb(43, 52, 64)
            cls.INPUT_BG = c_rgb(27, 33, 41)
            cls.INPUT_BORDER = c_rgb(76, 92, 112)
            cls.CHIP_BG = c_rgb(29, 36, 45)
            cls.CHIP_BORDER = c_rgb(68, 83, 102)

            cls.ACCENT = c_rgb(14, 165, 233)
            cls.ACCENT_HOVER = c_rgb(2, 132, 199)
            cls.ACCENT_SOFT = c_rgb(28, 54, 74)

            cls.BTN_SEC_BG = c_rgb(44, 53, 66)
            cls.BTN_SEC_HOVER = c_rgb(55, 67, 83)
            cls.BTN_SEC_BORDER = c_rgb(74, 89, 110)

            cls.TEXT_PRIMARY = c_rgb(232, 238, 245)
            cls.TEXT_SECONDARY = c_rgb(154, 168, 186)
            cls.TEXT_HEADER_SUB = c_rgb(148, 163, 184)

            cls.STATUS_OK = c_rgb(74, 222, 128)
            cls.STATUS_ERR = c_rgb(248, 113, 113)
            cls.STATUS_WARN = c_rgb(245, 158, 11)
            cls.STATUS_INFO = c_rgb(56, 189, 248)
            cls.FAV_STAR = c_rgb(245, 158, 11)

            cls.PREVIEW_BG = c_rgb(22, 27, 34)
            cls.PREVIEW_GRID = c_rgb(33, 40, 50)
            cls.PREVIEW_FILL = c_rgb(38, 53, 71)
            cls.PREVIEW_FILL_ALT = c_rgb(46, 64, 86)
            cls.PREVIEW_LINE = c_rgb(208, 226, 245)
            cls.PREVIEW_AXIS = c_rgb(248, 113, 113)
            cls.PREVIEW_DIM = c_rgb(56, 189, 248)
            cls.PREVIEW_THIN = c_rgb(118, 144, 172)
            cls.PREVIEW_HIDDEN = c_rgb(128, 150, 176)
            cls.PREVIEW_HATCH = c_rgb(74, 104, 138)
            cls.PREVIEW_HIGHLIGHT = c_rgb(245, 158, 11)
        else:
            cls.BG_APP = c_rgb(242, 245, 249)
            cls.BG_HEADER = c_rgb(26, 36, 51)
            cls.BG_HEADER_BTN = c_rgb(40, 54, 74)
            cls.BG_HEADER_BTN_HOVER = c_rgb(56, 74, 100)
            cls.BORDER_HEADER_BTN = c_rgb(78, 97, 124)

            cls.CARD_BG = Drawing.Color.White
            cls.CARD_BORDER = c_rgb(204, 214, 226)
            cls.DIVIDER = c_rgb(224, 230, 238)
            cls.SURFACE_ALT = c_rgb(248, 250, 252)
            cls.INPUT_BG = Drawing.Color.White
            cls.INPUT_BORDER = c_rgb(178, 192, 209)
            cls.CHIP_BG = c_rgb(241, 245, 249)
            cls.CHIP_BORDER = c_rgb(196, 208, 222)

            cls.ACCENT = c_rgb(0, 114, 206)
            cls.ACCENT_HOVER = c_rgb(0, 94, 174)
            cls.ACCENT_SOFT = c_rgb(232, 243, 252)

            cls.BTN_SEC_BG = c_rgb(245, 247, 250)
            cls.BTN_SEC_HOVER = c_rgb(231, 237, 244)
            cls.BTN_SEC_BORDER = c_rgb(192, 203, 216)

            cls.TEXT_PRIMARY = c_rgb(28, 37, 48)
            cls.TEXT_SECONDARY = c_rgb(95, 109, 126)
            cls.TEXT_HEADER_SUB = c_rgb(164, 180, 200)

            cls.STATUS_OK = c_rgb(22, 128, 61)
            cls.STATUS_ERR = c_rgb(185, 28, 28)
            cls.STATUS_WARN = c_rgb(180, 95, 0)
            cls.STATUS_INFO = c_rgb(3, 105, 161)
            cls.FAV_STAR = c_rgb(217, 119, 6)

            cls.PREVIEW_BG = c_rgb(250, 252, 255)
            cls.PREVIEW_GRID = c_rgb(236, 241, 247)
            cls.PREVIEW_FILL = c_rgb(223, 234, 246)
            cls.PREVIEW_FILL_ALT = c_rgb(238, 244, 250)
            cls.PREVIEW_LINE = c_rgb(35, 53, 74)
            cls.PREVIEW_AXIS = c_rgb(210, 82, 82)
            cls.PREVIEW_DIM = c_rgb(0, 102, 184)
            cls.PREVIEW_THIN = c_rgb(100, 118, 140)
            cls.PREVIEW_HIDDEN = c_rgb(120, 136, 156)
            cls.PREVIEW_HATCH = c_rgb(152, 178, 206)
            cls.PREVIEW_HIGHLIGHT = c_rgb(234, 88, 12)


class PartPreviewRenderer(object):
    """Малює інженерний 2D-ескіз обраної деталі з розмірними лініями та штриховкою засобами GDI+."""

    _ACTIVE_HIGHLIGHT_DIM = None

    @staticmethod
    def _dim_matches_highlight(text, hl_key):
        if not hl_key or not text:
            return False
        t = to_unicode(text)
        if hl_key == "length":
            for tok in (u"L=", u"L =", u"H=", u"H =", u"l=", u"l ="):
                if tok in t:
                    return True
            return False
        if hl_key == "wall_t1":
            for tok in (u"T₁", u"T1", u"t₁", u"t1"):
                if tok in t:
                    return True
            return False
        if hl_key == "wall_t":
            if u"T₁" in t or u"T1" in t or u"t₁" in t or u"t1" in t:
                return False
            for tok in (u"T=", u"T =", u"s=", u"s =", u"t=", u"t ="):
                if tok in t:
                    return True
            return False
        if hl_key == "angle":
            return (u"θ" in t) or (u"°" in t)
        if hl_key == "size":
            for tok in (u"Ø", u"D=", u"D =", u"D₁", u"d=", u"d =", u"M", u"S=", u"S =",
                        u"h=", u"b=", u"DN", u"B=", u"A=", u"a=", u"×", u"Dв=", u"K=", u"k=", u"2F=", u"h_ef="):
                if tok in t:
                    return True
            return False
        return False

    @staticmethod
    def _draw_hl_sub_label(g, font_sub, brush_muted, text, pt, sf, hl_keys):
        if PartPreviewRenderer._ACTIVE_HIGHLIGHT_DIM in hl_keys:
            hl_br = Drawing.SolidBrush(UITheme.PREVIEW_HIGHLIGHT)
            try:
                g.DrawString(text, font_sub, hl_br, pt, sf)
            finally:
                hl_br.Dispose()
        else:
            g.DrawString(text, font_sub, brush_muted, pt, sf)

    @staticmethod
    def _pts(coords):
        return System.Array[Drawing.PointF]([Drawing.PointF(float(x), float(y)) for x, y in coords])

    @staticmethod
    def _fmt(val):
        return fmt_num_ua(val)

    @staticmethod
    def _safe_num(row, key, default=0.0):
        try:
            return opt_float(row, key, default, allow_zero=True)
        except Exception:
            return float(default)

    @staticmethod
    def _draw_arrow(g, brush, tip_x, tip_y, dir_x, dir_y, length=5.5, half_w=2.0):
        bx = tip_x - dir_x * length
        by = tip_y - dir_y * length
        px = -dir_y * half_w
        py = dir_x * half_w
        pts = PartPreviewRenderer._pts([
            (tip_x, tip_y),
            (bx + px, by + py),
            (bx - px, by - py),
        ])
        g.FillPolygon(brush, pts)

    @staticmethod
    def _draw_dim_h(g, pen_dim, brush_dim, font_dim, sf_center,
                    x1, x2, y_dim, y_ref1, y_ref2, text, text_above=True):
        x1, x2 = float(x1), float(x2)
        y_dim, y_ref1, y_ref2 = float(y_dim), float(y_ref1), float(y_ref2)
        if x1 > x2:
            x1, x2 = x2, x1
            y_ref1, y_ref2 = y_ref2, y_ref1

        is_hl = PartPreviewRenderer._dim_matches_highlight(text, PartPreviewRenderer._ACTIVE_HIGHLIGHT_DIM)
        hl_pen = None
        hl_brush = None
        use_pen = pen_dim
        use_brush = brush_dim
        try:
            if is_hl:
                hl_pen = Drawing.Pen(UITheme.PREVIEW_HIGHLIGHT, 2.0)
                hl_brush = Drawing.SolidBrush(UITheme.PREVIEW_HIGHLIGHT)
                use_pen = hl_pen
                use_brush = hl_brush

            for rx, ry in ((x1, y_ref1), (x2, y_ref2)):
                sgn = -1.0 if y_dim < ry else 1.0
                g.DrawLine(use_pen, rx, ry + sgn * 1.5, rx, y_dim + sgn * 3.5)

            if (x2 - x1) >= 22.0:
                g.DrawLine(use_pen, x1, y_dim, x2, y_dim)
                PartPreviewRenderer._draw_arrow(g, use_brush, x1, y_dim, -1.0, 0.0)
                PartPreviewRenderer._draw_arrow(g, use_brush, x2, y_dim, 1.0, 0.0)
            else:
                ext = 9.0
                g.DrawLine(use_pen, x1 - ext, y_dim, x2 + ext, y_dim)
                PartPreviewRenderer._draw_arrow(g, use_brush, x1, y_dim, 1.0, 0.0)
                PartPreviewRenderer._draw_arrow(g, use_brush, x2, y_dim, -1.0, 0.0)

            cx = 0.5 * (x1 + x2)
            font_h = 16.0
            try:
                if hasattr(font_dim, "GetHeight"):
                    font_h = max(14.0, float(font_dim.GetHeight(g)) + 2.0)
            except Exception:
                font_h = 16.0
            ty = (y_dim - font_h) if text_above else (y_dim + 3.0)
            g.DrawString(text, font_dim, use_brush, Drawing.PointF(cx, ty), sf_center)
        finally:
            if hl_pen is not None:
                try:
                    hl_pen.Dispose()
                except Exception:
                    pass
            if hl_brush is not None:
                try:
                    hl_brush.Dispose()
                except Exception:
                    pass

    @staticmethod
    def _draw_dim_v(g, pen_dim, brush_dim, font_dim, sf_text,
                    y1, y2, x_dim, x_ref1, x_ref2, text, text_left=True):
        y1, y2 = float(y1), float(y2)
        x_dim, x_ref1, x_ref2 = float(x_dim), float(x_ref1), float(x_ref2)
        if y1 > y2:
            y1, y2 = y2, y1
            x_ref1, x_ref2 = x_ref2, x_ref1

        is_hl = PartPreviewRenderer._dim_matches_highlight(text, PartPreviewRenderer._ACTIVE_HIGHLIGHT_DIM)
        hl_pen = None
        hl_brush = None
        use_pen = pen_dim
        use_brush = brush_dim
        try:
            if is_hl:
                hl_pen = Drawing.Pen(UITheme.PREVIEW_HIGHLIGHT, 2.0)
                hl_brush = Drawing.SolidBrush(UITheme.PREVIEW_HIGHLIGHT)
                use_pen = hl_pen
                use_brush = hl_brush

            for rx, ry in ((x_ref1, y1), (x_ref2, y2)):
                sgn = -1.0 if x_dim < rx else 1.0
                g.DrawLine(use_pen, rx + sgn * 1.5, ry, x_dim + sgn * 3.5, ry)

            if (y2 - y1) >= 22.0:
                g.DrawLine(use_pen, x_dim, y1, x_dim, y2)
                PartPreviewRenderer._draw_arrow(g, use_brush, x_dim, y1, 0.0, -1.0)
                PartPreviewRenderer._draw_arrow(g, use_brush, x_dim, y2, 0.0, 1.0)
            else:
                ext = 9.0
                g.DrawLine(use_pen, x_dim, y1 - ext, x_dim, y2 + ext)
                PartPreviewRenderer._draw_arrow(g, use_brush, x_dim, y1, 0.0, 1.0)
                PartPreviewRenderer._draw_arrow(g, use_brush, x_dim, y2, 0.0, -1.0)

            cy = 0.5 * (y1 + y2)
            tx = (x_dim - 3.5) if text_left else (x_dim + 3.5)
            g.DrawString(text, font_dim, use_brush, Drawing.PointF(tx, cy - 6.5), sf_text)
        finally:
            if hl_pen is not None:
                try:
                    hl_pen.Dispose()
                except Exception:
                    pass
            if hl_brush is not None:
                try:
                    hl_brush.Dispose()
                except Exception:
                    pass

    @staticmethod
    def render(g, width, height, builder_key, row, lod, length_val, extra=None):
        if width <= 4 or height <= 4:
            return
        g.SmoothingMode = Drawing2D.SmoothingMode.AntiAlias
        g.PixelOffsetMode = Drawing2D.PixelOffsetMode.HighQuality
        g.TextRenderingHint = DrawingText.TextRenderingHint.ClearTypeGridFit
        g.Clear(UITheme.PREVIEW_BG)

        dpi_s = max(1.0, float(getattr(g, "DpiX", 96.0)) / 96.0)
        use_dpi_tx = (dpi_s > 1.01 and hasattr(g, "ScaleTransform"))
        lw = int(round(float(width) / dpi_s)) if use_dpi_tx else int(width)
        lh = int(round(float(height) / dpi_s)) if use_dpi_tx else int(height)

        pen_grid = pen_main = pen_thin_geo = pen_hidden = pen_dim = pen_axis = None
        brush_fill = brush_fill_alt = brush_hatch = brush_dim = brush_muted = None
        font_dim = font_sub = sf_center = None

        hl_key = extra.get("highlight_dim") if isinstance(extra, dict) else None
        PartPreviewRenderer._ACTIVE_HIGHLIGHT_DIM = hl_key

        try:
            if use_dpi_tx:
                g.ScaleTransform(float(dpi_s), float(dpi_s))

            pen_grid = Drawing.Pen(UITheme.PREVIEW_GRID, 1.0)
            pen_main = Drawing.Pen(UITheme.PREVIEW_LINE, 1.5)
            pen_thin_geo = Drawing.Pen(UITheme.PREVIEW_THIN, 0.9)
            pen_hidden = Drawing.Pen(UITheme.PREVIEW_HIDDEN, 0.95)
            pen_hidden.DashStyle = Drawing2D.DashStyle.Dash
            pen_dim = Drawing.Pen(UITheme.PREVIEW_DIM, 0.95)
            pen_axis = Drawing.Pen(UITheme.PREVIEW_AXIS, 0.95)
            pen_axis.DashStyle = Drawing2D.DashStyle.DashDot

            brush_fill = Drawing.SolidBrush(UITheme.PREVIEW_FILL)
            brush_fill_alt = Drawing.SolidBrush(UITheme.PREVIEW_FILL_ALT)
            brush_hatch = Drawing2D.HatchBrush(
                Drawing2D.HatchStyle.BackwardDiagonal,
                UITheme.PREVIEW_HATCH,
                UITheme.PREVIEW_FILL
            )
            brush_dim = Drawing.SolidBrush(UITheme.PREVIEW_DIM)
            brush_muted = Drawing.SolidBrush(UITheme.TEXT_SECONDARY)
            g_unit_world = getattr(getattr(Drawing, "GraphicsUnit", None), "World", None)
            if use_dpi_tx and g_unit_world is not None:
                font_dim = Drawing.Font("Segoe UI", 10.2, Drawing.FontStyle.Bold, g_unit_world)
                font_sub = Drawing.Font("Segoe UI", 9.6, Drawing.FontStyle.Regular, g_unit_world)
            else:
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
                "sf_center": sf_center,
            }

            step = 18
            for x in range(step, lw, step):
                g.DrawLine(pen_grid, float(x), 0.0, float(x), float(lh))
            for y in range(step, lh, step):
                g.DrawLine(pen_grid, 0.0, float(y), float(lw), float(y))

            if not row and builder_key != "fastener_circle":
                g.DrawString(
                    u"Оберіть деталь для перегляду",
                    font_sub, brush_muted,
                    Drawing.PointF(lw * 0.5, lh * 0.45), sf_center
                )
                return

            if builder_key == "flat_washer":
                PartPreviewRenderer._draw_washer(g, lw, lh, row, lod, res_ctx)
            elif builder_key == "spring_washer":
                PartPreviewRenderer._draw_spring_washer(g, lw, lh, row, lod, res_ctx)
            elif builder_key == "hex_nut":
                PartPreviewRenderer._draw_nut(g, lw, lh, row, lod, res_ctx)
            elif builder_key == "hex_bolt":
                PartPreviewRenderer._draw_bolt(g, lw, lh, row, lod, length_val, res_ctx)
            elif builder_key == "eye_bolt":
                PartPreviewRenderer._draw_eye_bolt(g, lw, lh, row, lod, res_ctx)
            elif builder_key == "socket_cap_screw":
                PartPreviewRenderer._draw_socket_cap_screw(g, lw, lh, row, lod, length_val, res_ctx)
            elif builder_key == "stud":
                PartPreviewRenderer._draw_stud(g, lw, lh, row, lod, length_val, res_ctx)
            elif builder_key == "fastener_circle":
                PartPreviewRenderer._draw_fastener_circle(g, lw, lh, lod, extra or {}, res_ctx)
            elif builder_key == "pipe_elbow":
                PartPreviewRenderer._draw_pipe_elbow(g, lw, lh, row, lod, extra or {}, res_ctx)
            elif builder_key == "concentric_reducer":
                PartPreviewRenderer._draw_concentric_reducer(g, lw, lh, row, lod, extra or {}, res_ctx)
            elif builder_key == "round_pipe":
                PartPreviewRenderer._draw_round_pipe(g, lw, lh, row, lod, length_val, extra or {}, res_ctx)
            elif builder_key == "pipe_tee":
                PartPreviewRenderer._draw_pipe_tee(g, lw, lh, row, lod, extra or {}, res_ctx)
            elif builder_key == "elliptical_cap":
                PartPreviewRenderer._draw_elliptical_closure(g, lw, lh, row, lod, extra or {}, False, res_ctx)
            elif builder_key == "elliptical_head":
                PartPreviewRenderer._draw_elliptical_closure(g, lw, lh, row, lod, extra or {}, True, res_ctx)
            elif builder_key == "flange_blind":
                PartPreviewRenderer._draw_flange_blind(g, lw, lh, row, lod, res_ctx)
            elif builder_key == "steel_channel":
                PartPreviewRenderer._draw_steel_section(g, lw, lh, "channel", row, lod, length_val, res_ctx)
            elif builder_key == "steel_ibeam":
                PartPreviewRenderer._draw_steel_section(g, lw, lh, "ibeam", row, lod, length_val, res_ctx)
            elif builder_key == "steel_angle":
                PartPreviewRenderer._draw_steel_section(g, lw, lh, "angle", row, lod, length_val, res_ctx)
            elif builder_key == "steel_rect_tube":
                PartPreviewRenderer._draw_steel_section(g, lw, lh, "rect_tube", row, lod, length_val, res_ctx)
            elif builder_key == "steel_bar":
                PartPreviewRenderer._draw_steel_bar(g, lw, lh, row, lod, length_val, res_ctx)
            elif builder_key == "flange":
                face_id = u"0"
                if isinstance(extra, dict) and extra.get("face_id") is not None:
                    face_id = to_unicode(extra.get("face_id")).strip() or u"0"
                if isinstance(extra, dict) and extra.get("joint_mode"):
                    PartPreviewRenderer._draw_flange_joint(g, lw, lh, row, lod, extra, res_ctx)
                else:
                    PartPreviewRenderer._draw_flange(g, lw, lh, row, lod, face_id, extra or {}, res_ctx)
            else:
                from sp_lib import preview_extra
                if not preview_extra.render_extra(
                    PartPreviewRenderer, g, lw, lh, builder_key, row, lod, length_val, extra or {}, res_ctx
                ):
                    g.DrawString(
                        u"Ескіз для цього типу відсутній",
                        font_sub, brush_muted,
                        Drawing.PointF(lw * 0.5, lh * 0.45), sf_center
                    )
        except Exception:
            g.DrawString(
                u"Помилка відображення ескізу",
                font_sub, brush_muted,
                Drawing.PointF(lw * 0.5, lh * 0.45), sf_center
            )
        finally:
            if use_dpi_tx and hasattr(g, "ResetTransform"):
                try:
                    g.ResetTransform()
                except Exception:
                    pass
            PartPreviewRenderer._ACTIVE_HIGHLIGHT_DIM = None
            for obj in (
                pen_grid, pen_main, pen_thin_geo, pen_hidden, pen_dim, pen_axis,
                brush_fill, brush_fill_alt, brush_hatch, brush_dim, brush_muted,
                font_dim, font_sub, sf_center
            ):
                if obj is not None:
                    try:
                        obj.Dispose()
                    except Exception:
                        pass

    # ==========================================================================
    # КРІПЛЕННЯ: ШАЙБИ (ПЛОСКІ / ГРОВЕРА), ГАЙКИ, БОЛТИ, ГВИНТИ, ШПИЛЬКИ
    # ==========================================================================
    @staticmethod
    def _draw_washer(g, w, h, row, lod, ctx):
        d_in = PartPreviewRenderer._safe_num(row, u"d_in", 20.0)
        d_out = PartPreviewRenderer._safe_num(row, u"d_out", 40.0)
        t_val = PartPreviewRenderer._safe_num(row, u"t", 4.0)
        ch_val = PartPreviewRenderer._safe_num(row, u"chamfer", 0.0)
        has_ch = (lod == "FULL" and ch_val > 1e-4)

        pen_main, pen_thin = ctx["pen_main"], ctx["pen_thin_geo"]
        pen_dim, pen_axis = ctx["pen_dim"], ctx["pen_axis"]
        brush_fill, brush_hatch = ctx["brush_fill"], ctx["brush_hatch"]
        brush_dim, brush_muted = ctx["brush_dim"], ctx["brush_muted"]
        font_dim, font_sub, sf = ctx["font_dim"], ctx["font_sub"], ctx["sf_center"]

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
            (x_r, cy - r_in_px),
        ])
        bot_poly = PartPreviewRenderer._pts([
            (x_l, cy + r_in_px),
            (x_l, cy + r_out_px),
            (x_r - ch_px, cy + r_out_px),
            (x_r, cy + r_out_px - ch_px),
            (x_r, cy + r_in_px),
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
            g.DrawString(u"без фаски", font_sub, brush_muted, Drawing.PointF(cx2, float(h) - 26.0), sf)

    @staticmethod
    def _draw_spring_washer(g, w, h, row, lod, ctx):
        d_in = PartPreviewRenderer._safe_num(row, u"d_in", 12.2)
        d_out = PartPreviewRenderer._safe_num(row, u"d_out", 18.2)
        t_val = PartPreviewRenderer._safe_num(row, u"t", 3.0)
        is_full = (lod == "FULL")

        pen_main = ctx["pen_main"]
        pen_dim, pen_axis = ctx["pen_dim"], ctx["pen_axis"]
        brush_fill, brush_hatch = ctx["brush_fill"], ctx["brush_hatch"]
        brush_dim, brush_muted = ctx["brush_dim"], ctx["brush_muted"]
        font_dim, font_sub, sf = ctx["font_dim"], ctx["font_sub"], ctx["sf_center"]

        cx1 = float(w) * 0.29
        cy = float(h) * 0.515
        r_out_px = min(float(w) * 0.19, float(h) * 0.225)
        ratio = max(0.35, min(0.72, d_in / d_out if d_out > 0 else 0.6))
        r_in_px = r_out_px * ratio

        g.FillEllipse(brush_fill, cx1 - r_out_px, cy - r_out_px, 2.0 * r_out_px, 2.0 * r_out_px)
        g.DrawEllipse(pen_main, cx1 - r_out_px, cy - r_out_px, 2.0 * r_out_px, 2.0 * r_out_px)

        bg_brush = Drawing.SolidBrush(UITheme.PREVIEW_BG)
        try:
            g.FillEllipse(bg_brush, cx1 - r_in_px, cy - r_in_px, 2.0 * r_in_px, 2.0 * r_in_px)
            if is_full:
                gap_px = max(3.5, (r_out_px - r_in_px) * 0.30)
                slot = PartPreviewRenderer._pts([
                    (cx1 + r_in_px - 2.0, cy - gap_px * 0.55 - 1.5),
                    (cx1 + r_out_px + 2.0, cy - gap_px * 0.55 + 1.5),
                    (cx1 + r_out_px + 2.0, cy + gap_px * 0.55 + 1.5),
                    (cx1 + r_in_px - 2.0, cy + gap_px * 0.55 - 1.5),
                ])
                g.FillPolygon(bg_brush, slot)
                g.DrawLine(pen_main, cx1 + r_in_px, cy - gap_px * 0.55 - 1.2, cx1 + r_out_px, cy - gap_px * 0.55 + 1.2)
                g.DrawLine(pen_main, cx1 + r_in_px, cy + gap_px * 0.55 - 1.2, cx1 + r_out_px, cy + gap_px * 0.55 + 1.2)
        finally:
            bg_brush.Dispose()
        g.DrawEllipse(pen_main, cx1 - r_in_px, cy - r_in_px, 2.0 * r_in_px, 2.0 * r_in_px)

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
        t_px = max(14.0, min(28.0, r_out_px * 2.0 * (t_val / d_out if d_out > 0 else 0.16) * 1.4))
        x_l = cx2 - t_px * 0.5
        x_r = cx2 + t_px * 0.5

        top_poly = PartPreviewRenderer._pts([
            (x_l, cy - r_in_px), (x_l, cy - r_out_px), (x_r, cy - r_out_px), (x_r, cy - r_in_px)
        ])
        bot_poly = PartPreviewRenderer._pts([
            (x_l, cy + r_in_px), (x_l, cy + r_out_px), (x_r, cy + r_out_px), (x_r, cy + r_in_px)
        ])
        g.FillPolygon(brush_hatch, top_poly)
        g.DrawPolygon(pen_main, top_poly)
        g.FillPolygon(brush_hatch, bot_poly)
        g.DrawPolygon(pen_main, bot_poly)
        g.DrawLine(pen_main, x_l, cy - r_in_px, x_l, cy + r_in_px)
        g.DrawLine(pen_main, x_r, cy - r_in_px, x_r, cy + r_in_px)

        if is_full:
            g.DrawLine(pen_main, x_l + 2.0, cy - 7.0, x_r - 2.0, cy + 7.0)
            g.DrawLine(pen_main, x_l + 5.5, cy - 7.0, x_r + 1.5, cy + 7.0)

        g.DrawLine(pen_axis, x_l - 11.0, cy, x_r + 11.0, cy)

        PartPreviewRenderer._draw_dim_h(
            g, pen_dim, brush_dim, font_dim, sf,
            x_l, x_r, 28.0, cy - r_out_px, cy - r_out_px,
            u"t=" + PartPreviewRenderer._fmt(t_val), text_above=True
        )
        g.DrawString(
            u"розріз 70°" if is_full else u"стиснуте кільце",
            font_sub, brush_muted, Drawing.PointF(cx2, float(h) - 26.0), sf
        )

    @staticmethod
    def _draw_nut(g, w, h, row, lod, ctx):
        d_val = PartPreviewRenderer._safe_num(row, u"d", 24.0)
        s_val = PartPreviewRenderer._safe_num(row, u"s", 36.0)
        h_val = PartPreviewRenderer._safe_num(row, u"m", 19.0)
        is_full = (lod == "FULL")

        pen_main, pen_thin, pen_hidden = ctx["pen_main"], ctx["pen_thin_geo"], ctx["pen_hidden"]
        pen_dim, pen_axis = ctx["pen_dim"], ctx["pen_axis"]
        brush_fill, brush_fill_alt = ctx["brush_fill"], ctx["brush_fill_alt"]
        brush_dim, brush_muted = ctx["brush_dim"], ctx["brush_muted"]
        font_dim, font_sub, sf = ctx["font_dim"], ctx["font_sub"], ctx["sf_center"]

        cx1 = float(w) * 0.29
        cy = float(h) * 0.515
        r_circ = min(float(w) * 0.19, float(h) * 0.225)
        r_flat = r_circ * math.cos(math.pi / 6.0)

        hex_coords = [
            (cx1 + r_circ * math.cos(k * math.pi / 3.0 + math.pi / 6.0),
             cy + r_circ * math.sin(k * math.pi / 3.0 + math.pi / 6.0))
            for k in range(6)
        ]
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
            (x_l + ch, cy - r_circ), (x_r - ch, cy - r_circ),
            (x_r, cy - r_circ + ch), (x_r, cy + r_circ - ch),
            (x_r - ch, cy + r_circ), (x_l + ch, cy + r_circ),
            (x_l, cy + r_circ - ch), (x_l, cy - r_circ + ch),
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

        pen_main, pen_thin = ctx["pen_main"], ctx["pen_thin_geo"]
        pen_dim, pen_axis = ctx["pen_dim"], ctx["pen_axis"]
        brush_fill, brush_fill_alt = ctx["brush_fill"], ctx["brush_fill_alt"]
        brush_dim, font_dim, sf = ctx["brush_dim"], ctx["font_dim"], ctx["sf_center"]

        pad_l, pad_r = 56.0, 50.0
        avail_w = max(110.0, float(w) - pad_l - pad_r)
        k_px = max(36.0, min(58.0, avail_w * 0.21))
        len_frac = max(0.0, min(1.0, (float(length_val) - 20.0) / 220.0))
        l_px = max(72.0, min(avail_w - k_px, avail_w * (0.55 + 0.24 * len_frac)))
        total_px = k_px + l_px

        x_start = pad_l + 0.5 * (avail_w - total_px)
        x_sh = x_start + k_px
        x_end = x_sh + l_px
        cy = float(h) * 0.51
        r_head = min(float(h) * 0.215, 52.0)
        r_shank = r_head * max(0.32, min(0.62, d_val / (s_val * 1.15) if s_val > 0 else 0.50))
        ch = min(6.0, r_head * 0.14) if is_full else 0.0
        c_tip = min(4.5, r_shank * 0.28) if is_full else 0.0

        head_poly = PartPreviewRenderer._pts([
            (x_start + ch, cy - r_head), (x_sh, cy - r_head),
            (x_sh, cy + r_head), (x_start + ch, cy + r_head),
            (x_start, cy + r_head - ch), (x_start, cy - r_head + ch),
        ])
        g.FillPolygon(brush_fill_alt, head_poly)
        g.DrawPolygon(pen_main, head_poly)
        g.DrawLine(pen_main, x_start, cy - r_head * 0.5, x_sh, cy - r_head * 0.5)
        g.DrawLine(pen_main, x_start, cy + r_head * 0.5, x_sh, cy + r_head * 0.5)

        shank_poly = PartPreviewRenderer._pts([
            (x_sh, cy - r_shank), (x_end - c_tip, cy - r_shank),
            (x_end, cy - r_shank + c_tip), (x_end, cy + r_shank - c_tip),
            (x_end - c_tip, cy + r_shank), (x_sh, cy + r_shank),
        ])
        g.FillPolygon(brush_fill, shank_poly)
        g.DrawPolygon(pen_main, shank_poly)

        if is_full:
            x_thr = x_sh + l_px * 0.38
            r_in_thr = max(3.0, r_shank - 2.8)
            g.DrawLine(pen_main, x_thr, cy - r_shank, x_thr, cy + r_shank)
            g.DrawLine(pen_thin, x_thr, cy - r_in_thr, x_end - c_tip, cy - r_in_thr)
            g.DrawLine(pen_thin, x_thr, cy + r_in_thr, x_end - c_tip, cy + r_in_thr)
            g.DrawLine(pen_thin, x_end - c_tip, cy - r_shank, x_end - c_tip, cy + r_shank)

        g.DrawLine(pen_axis, x_start - 10.0, cy, x_end + 10.0, cy)

        y_top_dim = max(24.0, cy - r_head - 20.0)
        y_bot_dim = min(float(h) - 24.0, cy + r_head + 18.0)

        sf_left = Drawing.StringFormat()
        sf_left.Alignment = Drawing.StringAlignment.Near
        sf_left.LineAlignment = Drawing.StringAlignment.Near
        sf_right = Drawing.StringFormat()
        sf_right.Alignment = Drawing.StringAlignment.Far
        sf_right.LineAlignment = Drawing.StringAlignment.Near
        try:
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                x_sh, x_end, y_top_dim, cy - r_head, cy - r_shank,
                u"L=" + PartPreviewRenderer._fmt(length_val), text_above=True
            )
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                x_start, x_sh, y_bot_dim, cy + r_head, cy + r_head,
                u"k=" + PartPreviewRenderer._fmt(k_val), text_above=False
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_right,
                cy - r_head, cy + r_head, x_start - 11.0, x_start, x_start,
                u"S=" + PartPreviewRenderer._fmt(s_val), text_left=True
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_left,
                cy - r_shank, cy + r_shank, x_end + 11.0, x_end, x_end,
                u"M" + PartPreviewRenderer._fmt(d_val), text_left=False
            )
        finally:
            for sf_obj in (sf_left, sf_right):
                try:
                    sf_obj.Dispose()
                except Exception:
                    pass

    @staticmethod
    def _draw_eye_bolt(g, w, h, row, lod, ctx):
        """2D-ескіз рим-болта (ГОСТ 4751-73 / DIN 580): кільце d3/d2, буртик d1, хвостовик M/l, висота h."""
        d_val = PartPreviewRenderer._safe_num(row, u"d", 16.0)
        d1_val = PartPreviewRenderer._safe_num(row, u"d1", 35.0)
        d2_val = PartPreviewRenderer._safe_num(row, u"d2", 35.0)
        d3_val = PartPreviewRenderer._safe_num(row, u"d3", 63.0)
        h_val = PartPreviewRenderer._safe_num(row, u"h", 62.0)
        l_val = PartPreviewRenderer._safe_num(row, u"l", 27.0)

        pen_main = ctx["pen_main"]
        pen_dim = ctx["pen_dim"]
        pen_axis = ctx["pen_axis"]
        brush_fill = ctx["brush_fill"]
        brush_fill_alt = ctx["brush_fill_alt"]
        brush_dim = ctx["brush_dim"]
        font_dim = ctx["font_dim"]
        sf = ctx["sf_center"]

        tot_h = h_val + l_val
        pad_t, pad_b, pad_l, pad_r = 28.0, 26.0, 56.0, 56.0
        avail_w = max(10.0, float(w) - pad_l - pad_r)
        avail_h = max(10.0, float(h) - pad_t - pad_b)
        scale = min(avail_h / max(10.0, tot_h), avail_w / max(10.0, d3_val))
        cx = float(w) * 0.5
        y_base = float(h) - pad_b - l_val * scale

        r3 = 0.5 * d3_val * scale
        r2 = 0.5 * d2_val * scale
        r1 = 0.5 * d1_val * scale
        r_sh = max(2.5, 0.5 * d_val * scale)
        yc_ring = y_base - (h_val - 0.5 * d3_val) * scale
        y_top = y_base - h_val * scale
        y_bot = y_base + l_val * scale
        col_h = max(4.0, (y_base - (yc_ring + r2)) * 0.9)

        # Кільце
        g.FillEllipse(brush_fill, cx - r3, yc_ring - r3, 2.0 * r3, 2.0 * r3)
        g.DrawEllipse(pen_main, cx - r3, yc_ring - r3, 2.0 * r3, 2.0 * r3)
        bg_br = Drawing.SolidBrush(UITheme.PREVIEW_BG)
        try:
            g.FillEllipse(bg_br, cx - r2, yc_ring - r2, 2.0 * r2, 2.0 * r2)
        finally:
            bg_br.Dispose()
        g.DrawEllipse(pen_main, cx - r2, yc_ring - r2, 2.0 * r2, 2.0 * r2)

        # Буртик і різьбовий стержень
        g.FillRectangle(brush_fill_alt, cx - r1, y_base - col_h, 2.0 * r1, col_h)
        g.DrawRectangle(pen_main, cx - r1, y_base - col_h, 2.0 * r1, col_h)
        g.FillRectangle(brush_fill, cx - r_sh, y_base, 2.0 * r_sh, l_val * scale)
        g.DrawRectangle(pen_main, cx - r_sh, y_base, 2.0 * r_sh, l_val * scale)

        g.DrawLine(pen_axis, cx, y_top - 7.0, cx, y_bot + 7.0)
        g.DrawLine(pen_axis, cx - r3 - 7.0, yc_ring, cx + r3 + 7.0, yc_ring)

        sf_left = Drawing.StringFormat()
        sf_left.Alignment = Drawing.StringAlignment.Near
        sf_right = Drawing.StringFormat()
        sf_right.Alignment = Drawing.StringAlignment.Far
        try:
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                cx - r3, cx + r3, 21.0, yc_ring, yc_ring,
                u"Ø" + PartPreviewRenderer._fmt(d3_val), text_above=True
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_left,
                y_top, y_base, cx + r3 + 10.0, cx, cx + r1,
                u"h=" + PartPreviewRenderer._fmt(h_val), text_left=False
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_right,
                y_base, y_bot, cx - max(r1, r3) - 10.0, cx - r_sh, cx - r_sh,
                u"l=" + PartPreviewRenderer._fmt(l_val), text_left=True
            )
            g.DrawString(
                u"M{0}; Øвн={1}".format(PartPreviewRenderer._fmt(d_val), PartPreviewRenderer._fmt(d2_val)),
                font_dim, brush_dim, Drawing.PointF(cx, float(h) - 22.0), sf
            )
        finally:
            sf_left.Dispose()
            sf_right.Dispose()

    @staticmethod
    def _draw_socket_cap_screw(g, w, h, row, lod, length_val, ctx):
        d_val = PartPreviewRenderer._safe_num(row, u"d", 10.0)
        dk_val = PartPreviewRenderer._safe_num(row, u"dk", 16.0)
        k_val = PartPreviewRenderer._safe_num(row, u"k", 10.0)
        s_val = PartPreviewRenderer._safe_num(row, u"s", 8.0)
        t_val = PartPreviewRenderer._safe_num(row, u"t", 5.0)
        is_full = (lod == "FULL")

        pen_main, pen_thin, pen_hidden = ctx["pen_main"], ctx["pen_thin_geo"], ctx["pen_hidden"]
        pen_dim, pen_axis = ctx["pen_dim"], ctx["pen_axis"]
        brush_fill, brush_fill_alt = ctx["brush_fill"], ctx["brush_fill_alt"]
        brush_dim, brush_muted = ctx["brush_dim"], ctx["brush_muted"]
        font_dim, font_sub, sf = ctx["font_dim"], ctx["font_sub"], ctx["sf_center"]

        pad_l, pad_r = 56.0, 50.0
        avail_w = max(110.0, float(w) - pad_l - pad_r)
        k_px = max(38.0, min(60.0, avail_w * 0.22))
        len_frac = max(0.0, min(1.0, (float(length_val) - 20.0) / 200.0))
        l_px = max(72.0, min(avail_w - k_px, avail_w * (0.54 + 0.24 * len_frac)))
        total_px = k_px + l_px

        x_start = pad_l + 0.5 * (avail_w - total_px)
        x_sh = x_start + k_px
        x_end = x_sh + l_px
        cy = float(h) * 0.50
        r_head = min(float(h) * 0.205, 48.0)
        r_shank = r_head * max(0.35, min(0.70, d_val / dk_val if dk_val > 0 else 0.62))
        ch = min(4.5, r_head * 0.11) if is_full else 0.0
        c_tip = min(4.5, r_shank * 0.28) if is_full else 0.0

        head_poly = PartPreviewRenderer._pts([
            (x_start + ch, cy - r_head), (x_sh, cy - r_head),
            (x_sh, cy + r_head), (x_start + ch, cy + r_head),
            (x_start, cy + r_head - ch), (x_start, cy - r_head + ch),
        ])
        g.FillPolygon(brush_fill_alt, head_poly)
        g.DrawPolygon(pen_main, head_poly)

        if is_full:
            r_sock = r_head * max(0.28, min(0.62, s_val / dk_val if dk_val > 0 else 0.5))
            d_sock = k_px * max(0.32, min(0.68, t_val / k_val if k_val > 0 else 0.5))
            g.DrawLine(pen_hidden, x_start, cy - r_sock, x_start + d_sock, cy - r_sock)
            g.DrawLine(pen_hidden, x_start, cy + r_sock, x_start + d_sock, cy + r_sock)
            g.DrawLine(pen_hidden, x_start + d_sock, cy - r_sock, x_start + d_sock, cy + r_sock)

        shank_poly = PartPreviewRenderer._pts([
            (x_sh, cy - r_shank), (x_end - c_tip, cy - r_shank),
            (x_end, cy - r_shank + c_tip), (x_end, cy + r_shank - c_tip),
            (x_end - c_tip, cy + r_shank), (x_sh, cy + r_shank),
        ])
        g.FillPolygon(brush_fill, shank_poly)
        g.DrawPolygon(pen_main, shank_poly)

        if is_full:
            x_thr = x_sh + l_px * 0.35
            r_in_thr = max(3.0, r_shank - 2.6)
            g.DrawLine(pen_main, x_thr, cy - r_shank, x_thr, cy + r_shank)
            g.DrawLine(pen_thin, x_thr, cy - r_in_thr, x_end - c_tip, cy - r_in_thr)
            g.DrawLine(pen_thin, x_thr, cy + r_in_thr, x_end - c_tip, cy + r_in_thr)

        g.DrawLine(pen_axis, x_start - 10.0, cy, x_end + 10.0, cy)

        y_top_dim = max(24.0, cy - r_head - 20.0)
        y_bot_dim = min(float(h) - 26.0, cy + r_head + 16.0)

        sf_left = Drawing.StringFormat()
        sf_left.Alignment = Drawing.StringAlignment.Near
        sf_left.LineAlignment = Drawing.StringAlignment.Near
        sf_right = Drawing.StringFormat()
        sf_right.Alignment = Drawing.StringAlignment.Far
        sf_right.LineAlignment = Drawing.StringAlignment.Near
        try:
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                x_sh, x_end, y_top_dim, cy - r_head, cy - r_shank,
                u"L=" + PartPreviewRenderer._fmt(length_val), text_above=True
            )
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                x_start, x_sh, y_bot_dim, cy + r_head, cy + r_head,
                u"k=" + PartPreviewRenderer._fmt(k_val), text_above=False
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_right,
                cy - r_head, cy + r_head, x_start - 11.0, x_start, x_start,
                u"Ø" + PartPreviewRenderer._fmt(dk_val), text_left=True
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_left,
                cy - r_shank, cy + r_shank, x_end + 11.0, x_end, x_end,
                u"M" + PartPreviewRenderer._fmt(d_val), text_left=False
            )
            g.DrawString(
                u"ключ S=" + PartPreviewRenderer._fmt(s_val),
                font_sub, brush_muted, Drawing.PointF(x_sh + l_px * 0.5, min(float(h) - 21.0, y_bot_dim + 2.0)), sf
            )
        finally:
            for sf_obj in (sf_left, sf_right):
                try:
                    sf_obj.Dispose()
                except Exception:
                    pass

    @staticmethod
    def _draw_stud(g, w, h, row, lod, length_val, ctx):
        d_val = PartPreviewRenderer._safe_num(row, u"d", 24.0)
        b1_val = PartPreviewRenderer._safe_num(row, u"b1", 0.0)
        is_full = (lod == "FULL")

        pen_main, pen_thin = ctx["pen_main"], ctx["pen_thin_geo"]
        pen_dim, pen_axis = ctx["pen_dim"], ctx["pen_axis"]
        brush_fill, brush_dim, brush_muted = ctx["brush_fill"], ctx["brush_dim"], ctx["brush_muted"]
        font_dim, font_sub, sf = ctx["font_dim"], ctx["font_sub"], ctx["sf_center"]

        cy = float(h) * 0.52
        margin_x = max(28.0, float(w) * 0.09)
        x0 = margin_x
        l_px = max(100.0, float(w) - 2.0 * margin_x)
        x1 = x0 + l_px
        r_sh = min(float(h) * 0.135, 28.0)
        c = 4.5 if is_full else 0.0
        y_top_dim = max(24.0, cy - r_sh - 26.0)

        stud_poly = PartPreviewRenderer._pts([
            (x0 + c, cy - r_sh), (x1 - c, cy - r_sh),
            (x1, cy - r_sh + c), (x1, cy + r_sh - c),
            (x1 - c, cy + r_sh), (x0 + c, cy + r_sh),
            (x0, cy + r_sh - c), (x0, cy - r_sh + c),
        ])
        g.FillPolygon(brush_fill, stud_poly)
        g.DrawPolygon(pen_main, stud_poly)

        if b1_val > 1e-4:
            tot_mm = max(1.0, b1_val + length_val)
            b1_px = max(24.0, min(l_px * 0.42, l_px * (b1_val / tot_mm)))
            x_datum = x0 + b1_px
            g.DrawLine(pen_main, x_datum, cy - r_sh - 4.0, x_datum, cy + r_sh + 4.0)
            if is_full:
                r_in_thr = max(3.0, r_sh - 2.6)
                g.DrawLine(pen_thin, x0 + c, cy - r_in_thr, x_datum, cy - r_in_thr)
                g.DrawLine(pen_thin, x0 + c, cy + r_in_thr, x_datum, cy + r_in_thr)
                x_r_thr = max(x_datum + 8.0, x1 - (x1 - x_datum) * 0.42)
                g.DrawLine(pen_main, x_r_thr, cy - r_sh, x_r_thr, cy + r_sh)
                g.DrawLine(pen_thin, x_r_thr, cy - r_in_thr, x1 - c, cy - r_in_thr)
                g.DrawLine(pen_thin, x_r_thr, cy + r_in_thr, x1 - c, cy + r_in_thr)
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                x0, x_datum, y_top_dim, cy - r_sh, cy - r_sh,
                u"b₁=" + PartPreviewRenderer._fmt(b1_val), text_above=True
            )
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                x_datum, x1, y_top_dim, cy - r_sh, cy - r_sh,
                u"L=" + PartPreviewRenderer._fmt(length_val), text_above=True
            )
        else:
            if is_full:
                thr_len = l_px * 0.28
                r_in_thr = max(3.0, r_sh - 2.6)
                for xa, xb, x_lim in ((x0 + c, x0 + thr_len, x0 + thr_len), (x1 - thr_len, x1 - c, x1 - thr_len)):
                    g.DrawLine(pen_main, x_lim, cy - r_sh, x_lim, cy + r_sh)
                    g.DrawLine(pen_thin, xa, cy - r_in_thr, xb, cy - r_in_thr)
                    g.DrawLine(pen_thin, xa, cy + r_in_thr, xb, cy + r_in_thr)
                g.DrawLine(pen_thin, x0 + c, cy - r_sh, x0 + c, cy + r_sh)
                g.DrawLine(pen_thin, x1 - c, cy - r_sh, x1 - c, cy + r_sh)
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                x0, x1, y_top_dim, cy - r_sh, cy - r_sh,
                u"L=" + PartPreviewRenderer._fmt(length_val), text_above=True
            )

        g.DrawLine(pen_axis, x0 - 11.0, cy, x1 + 11.0, cy)
        g.DrawString(u"M" + PartPreviewRenderer._fmt(d_val), font_dim, brush_dim, Drawing.PointF(float(w) * 0.5, cy + r_sh + 14.0), sf)
        g.DrawString(
            u"фаски 45° на торцях" if is_full else u"гладкий циліндр",
            font_sub, brush_muted, Drawing.PointF(float(w) * 0.5, float(h) - 25.0), sf
        )

    # ==========================================================================
    # ФЛАНЦІ (ОДИНОЧНИЙ + ПАТРУБОК ТА ПОВНЕ З'ЄДНАННЯ)
    # ==========================================================================
    @staticmethod
    def _draw_flange(g, w, h, row, lod, face_id, extra, ctx):
        bore = PartPreviewRenderer._safe_num(row, u"bore", 50.0)
        d_outer = PartPreviewRenderer._safe_num(row, u"D", 140.0)
        d1_val = PartPreviewRenderer._safe_num(row, u"D1", 110.0)
        b_val = PartPreviewRenderer._safe_num(row, u"b", 16.0)
        h4_val = PartPreviewRenderer._safe_num(row, u"h4", 0.0)
        dn_val = PartPreviewRenderer._safe_num(row, u"Dn", 0.0)
        pipe_od = PartPreviewRenderer._safe_num(row, u"pipe_od", dn_val if dn_val > 0.0 else bore)
        n_val = PartPreviewRenderer._safe_num(row, u"n", 4.0)
        d_hole = PartPreviewRenderer._safe_num(row, u"d", 14.0)

        has_stub = bool(extra.get("has_pipe_stub", False)) if isinstance(extra, dict) else False
        stub_s = float(extra.get("pipe_wall_t", 4.0)) if isinstance(extra, dict) else 4.0
        stub_l = float(extra.get("pipe_length", 100.0)) if isinstance(extra, dict) else 100.0

        eff_bore = min(pipe_od, bore) if (has_stub and h4_val <= 1e-4) else bore
        pts = compute_flange_rz_profile(row, face_id, lod, bore_override=eff_bore)

        pen_main, pen_hidden = ctx["pen_main"], ctx["pen_hidden"]
        pen_dim, pen_axis = ctx["pen_dim"], ctx["pen_axis"]
        brush_hatch, brush_dim, brush_muted = ctx["brush_hatch"], ctx["brush_dim"], ctx["brush_muted"]
        font_dim, font_sub, sf = ctx["font_dim"], ctx["font_sub"], ctx["sf_center"]

        cy = float(h) * 0.48
        r_max_px = min(float(h) * 0.265, 72.0)
        r_bore = 0.5 * eff_bore
        r_rim = 0.5 * d_outer
        r_span = max(1e-4, r_rim - r_bore)

        bore_ratio = (r_bore / r_rim) if r_rim > 0.0 else 0.4
        r_bore_px = r_max_px * max(0.14, min(0.72, bore_ratio))
        scale_r = (r_max_px - r_bore_px) / r_span

        def r_to_py(r_mm):
            if r_mm <= r_bore:
                return max(2.0, r_bore_px * (r_mm / r_bore if r_bore > 0.0 else 1.0))
            return r_bore_px + (r_mm - r_bore) * scale_r

        r_d1_px = r_to_py(0.5 * d1_val)
        max_rd = max(1.8, min(r_d1_px - r_bore_px - 1.5, r_max_px - r_d1_px - 1.5))
        r_d_px = max(1.8, min(4.5, max_rd, 0.5 * d_hole * scale_r))

        z_min_body = -h4_val if h4_val > 1e-4 else -b_val
        total_body_mm = max(1e-3, -z_min_body)
        if h4_val > 1e-4:
            body_px = max(54.0, min(92.0, 48.0 + h4_val * 0.24))
        else:
            body_px = max(26.0, min(48.0, 22.0 + b_val * 0.46))
        scale_z_body = body_px / total_body_mm

        z_face_max = max([0.0] + [p[1] for p in pts])
        if z_face_max > 1e-5:
            face_px = max(5.5, min(11.0, z_face_max * scale_z_body))
            scale_z_face = face_px / z_face_max
        else:
            face_px = 0.0
            scale_z_face = scale_z_body

        stub_px = max(24.0, min(44.0, 22.0 + stub_l * 0.09)) if has_stub else 0.0
        x_prof_left = 68.0
        x_prof_right = float(w) - 66.0
        x_center = 0.5 * (x_prof_left + x_prof_right)
        total_px = stub_px + body_px + face_px
        x_stub_left = x_center - 0.5 * total_px
        x_body_left = x_stub_left + stub_px
        x_base = x_body_left + body_px
        x_disc_left = x_base - b_val * scale_z_body
        x_face_max = x_base + face_px

        def z_to_x(z_mm):
            if z_mm > 0.0:
                return x_base + z_mm * scale_z_face
            return x_base + z_mm * scale_z_body

        top_poly = PartPreviewRenderer._pts([(z_to_x(z_mm), cy - r_to_py(r_mm)) for r_mm, z_mm in pts])
        bot_poly = PartPreviewRenderer._pts([(z_to_x(z_mm), cy + r_to_py(r_mm)) for r_mm, z_mm in pts])

        g.FillPolygon(brush_hatch, top_poly)
        g.DrawPolygon(pen_main, top_poly)
        g.FillPolygon(brush_hatch, bot_poly)
        g.DrawPolygon(pen_main, bot_poly)

        if has_stub:
            d_pipe = (dn_val if dn_val > 0.0 else pipe_od) if h4_val > 1e-4 else eff_bore
            r_p_out_px = r_to_py(0.5 * d_pipe)
            r_p_in_px = max(2.0, min(r_p_out_px - 2.2, r_to_py(max(0.5, 0.5 * d_pipe - stub_s))))
            x_p_end = x_body_left if h4_val > 1e-4 else z_to_x(pts[0][1])
            pw = max(3.0, x_p_end - x_stub_left)
            ph = max(2.0, r_p_out_px - r_p_in_px)
            brush_stub = Drawing2D.HatchBrush(
                Drawing2D.HatchStyle.ForwardDiagonal,
                UITheme.PREVIEW_HATCH,
                UITheme.PREVIEW_FILL_ALT
            )
            try:
                g.FillRectangle(brush_stub, x_stub_left, cy - r_p_out_px, pw, ph)
                g.DrawRectangle(pen_main, x_stub_left, cy - r_p_out_px, pw, ph)
                g.FillRectangle(brush_stub, x_stub_left, cy + r_p_in_px, pw, ph)
                g.DrawRectangle(pen_main, x_stub_left, cy + r_p_in_px, pw, ph)
                g.DrawLine(pen_main, x_stub_left, cy - r_p_in_px, x_stub_left, cy + r_p_in_px)
            finally:
                brush_stub.Dispose()

        x_bore_r = z_to_x(pts[0][1])
        if not has_stub:
            g.DrawLine(pen_main, x_body_left, cy - r_bore_px, x_body_left, cy + r_bore_px)
        g.DrawLine(pen_main, x_bore_r, cy - r_bore_px, x_bore_r, cy + r_bore_px)
        g.DrawLine(pen_axis, x_stub_left - 8.0, cy, x_face_max + 8.0, cy)

        for y_c in (cy - r_d1_px, cy + r_d1_px):
            g.DrawLine(pen_hidden, x_disc_left, y_c - r_d_px, x_base, y_c - r_d_px)
            g.DrawLine(pen_hidden, x_disc_left, y_c + r_d_px, x_base, y_c + r_d_px)
            g.DrawLine(pen_axis, x_disc_left - 5.0, y_c, x_base + 5.0, y_c)

        x_dim_l = max(58.0, x_stub_left - 14.0)
        x_dim_r = min(float(w) - 54.0, x_face_max + 16.0)
        y_top_dim = max(22.0, cy - r_max_px - 18.0)

        sf_left = Drawing.StringFormat()
        sf_left.Alignment = Drawing.StringAlignment.Near
        sf_left.LineAlignment = Drawing.StringAlignment.Near
        sf_right = Drawing.StringFormat()
        sf_right.Alignment = Drawing.StringAlignment.Far
        sf_right.LineAlignment = Drawing.StringAlignment.Near
        try:
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                x_disc_left, x_base, y_top_dim, cy - r_max_px, cy - r_max_px,
                u"b=" + PartPreviewRenderer._fmt(b_val), text_above=True
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_right,
                cy - r_d1_px, cy + r_d1_px, x_dim_l, x_disc_left, x_disc_left,
                u"D₁=" + PartPreviewRenderer._fmt(d1_val), text_left=True
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_left,
                cy - r_max_px, cy + r_max_px, x_dim_r, x_base, x_base,
                u"D=" + PartPreviewRenderer._fmt(d_outer), text_left=False
            )
            if has_stub:
                PartPreviewRenderer._draw_dim_h(
                    g, pen_dim, brush_dim, font_dim, sf,
                    x_stub_left, x_body_left, float(h) - 46.0, cy + r_bore_px, cy + r_bore_px,
                    u"L=" + PartPreviewRenderer._fmt(stub_l), text_above=False
                )
            elif h4_val > 1e-4:
                r_dn_px = r_to_py(0.5 * dn_val) if dn_val > bore else r_bore_px
                PartPreviewRenderer._draw_dim_h(
                    g, pen_dim, brush_dim, font_dim, sf,
                    x_body_left, x_base, float(h) - 46.0, cy + r_dn_px, cy + r_max_px,
                    u"h₄=" + PartPreviewRenderer._fmt(h4_val), text_above=False
                )
            if n_val > 0.0 and d_hole > 0.0:
                holes_lbl = u"{0}×Ø{1}".format(int(round(n_val)), PartPreviewRenderer._fmt(d_hole))
                if has_stub:
                    holes_lbl += u"; s={0}".format(PartPreviewRenderer._fmt(stub_s))
                PartPreviewRenderer._draw_hl_sub_label(
                    g, font_sub, brush_muted, holes_lbl, Drawing.PointF(x_center, float(h) - 20.0), sf,
                    ("wall_t",) if has_stub else ()
                )
        finally:
            for sf_obj in (sf_left, sf_right):
                try:
                    sf_obj.Dispose()
                except Exception:
                    pass

    @staticmethod
    def _draw_flange_joint(g, w, h, row, lod, extra, ctx):
        """2D-розріз повного фланцевого з'єднання (2 фланці, прокладка, кріплення, патрубки)."""
        bore = PartPreviewRenderer._safe_num(row, u"bore", 50.0)
        d_outer = PartPreviewRenderer._safe_num(row, u"D", 140.0)
        d1_val = PartPreviewRenderer._safe_num(row, u"D1", 110.0)
        b_val = PartPreviewRenderer._safe_num(row, u"b", 16.0)
        h4_val = PartPreviewRenderer._safe_num(row, u"h4", 0.0)
        dn_val = PartPreviewRenderer._safe_num(row, u"Dn", 0.0)
        pipe_od = PartPreviewRenderer._safe_num(row, u"pipe_od", dn_val if dn_val > 0.0 else bore)
        bolt_d = PartPreviewRenderer._safe_num(row, u"bolt", 16.0)
        n_val = PartPreviewRenderer._safe_num(row, u"n", 4.0)

        face_1 = to_unicode(extra.get("face_id", u"1")).strip() or u"0"
        face_2 = to_unicode(extra.get("face_2", face_1)).strip() or u"0"
        has_gasket = bool(extra.get("has_gasket", True))
        g_din = float(extra.get("gasket_d_in", bore))
        g_dout = float(extra.get("gasket_d_out", min(d_outer, d1_val - bolt_d)))
        g_t = float(extra.get("gasket_t", 3.0))
        ftype = to_unicode(extra.get("fastener_type", u"stud")).strip().lower()
        has_washers = bool(extra.get("has_washers", True))
        f_len = float(extra.get("fastener_length", 100.0))
        nut_m = float(extra.get("nut_m", bolt_d * 0.9))
        nut_s = float(extra.get("nut_s", bolt_d * 1.5))
        bolt_k = float(extra.get("bolt_k", bolt_d * 0.65))
        w_t = float(extra.get("washer_t", 3.0)) if has_washers else 0.0
        w_dout = float(extra.get("washer_dout", bolt_d * 1.85))
        has_stub = bool(extra.get("has_pipe_stub", False))
        stub_s = float(extra.get("pipe_wall_t", 4.0))
        stub_l = float(extra.get("pipe_length", 100.0))

        eff_bore = min(pipe_od, bore) if (has_stub and h4_val <= 1e-4) else bore
        pts_1 = compute_flange_rz_profile(row, face_1, lod, bore_override=eff_bore)
        pts_2 = compute_flange_rz_profile(row, face_2, lod, bore_override=eff_bore)
        stack = compute_joint_stackup(row, face_1, face_2, has_gasket, g_t)

        z_ext_1 = stack["z_ext_1"]
        z_ext_2 = stack["z_ext_2"]
        z_back_1 = stack["z_back_1"]
        z_back_2 = stack["z_back_2"]
        z_mid_b = 0.5 * (z_back_1 + z_back_2)

        stub_vis = min(stub_l, max(20.0, 0.55 * (z_ext_2 - z_ext_1))) if has_stub else 0.0
        z_min_vis = z_ext_1 - stub_vis
        z_max_vis = z_ext_2 + stub_vis
        if ftype == u"bolt":
            z_b0 = z_back_1 - w_t
            z_min_vis = min(z_min_vis, z_b0 - bolt_k)
            z_max_vis = max(z_max_vis, z_b0 + f_len, z_back_2 + w_t + nut_m)
        elif ftype == u"stud":
            z_s0 = z_mid_b - 0.5 * f_len
            z_min_vis = min(z_min_vis, z_s0, z_back_1 - w_t - nut_m)
            z_max_vis = max(z_max_vis, z_s0 + f_len, z_back_2 + w_t + nut_m)

        pen_main = ctx["pen_main"]
        pen_dim = ctx["pen_dim"]
        pen_axis = ctx["pen_axis"]
        brush_hatch = ctx["brush_hatch"]
        brush_fill_alt = ctx["brush_fill_alt"]
        brush_dim = ctx["brush_dim"]
        brush_muted = ctx["brush_muted"]
        font_dim = ctx["font_dim"]
        font_sub = ctx["font_sub"]
        sf = ctx["sf_center"]

        cy = float(h) * 0.50
        r_max_px = min(float(h) * 0.31, 110.0)
        r_bore = 0.5 * eff_bore
        r_rim = 0.5 * d_outer
        r_span = max(1e-4, r_rim - r_bore)
        bore_ratio = (r_bore / r_rim) if r_rim > 0.0 else 0.4
        r_bore_px = r_max_px * max(0.14, min(0.68, bore_ratio))
        scale_r = (r_max_px - r_bore_px) / r_span

        def r_to_py(r_mm):
            if r_mm <= r_bore:
                return max(2.0, r_bore_px * (r_mm / r_bore if r_bore > 0.0 else 1.0))
            return r_bore_px + (r_mm - r_bore) * scale_r

        pad_l, pad_r = 22.0, 56.0
        avail_w = max(80.0, float(w) - pad_l - pad_r)
        span_z = max(10.0, z_max_vis - z_min_vis)
        scale_z = avail_w / span_z
        x_off = pad_l + 0.5 * (avail_w - span_z * scale_z) - z_min_vis * scale_z

        def z_to_x(z_mm):
            return x_off + z_mm * scale_z

        if has_stub:
            d_pipe = (dn_val if dn_val > 0.0 else pipe_od) if h4_val > 1e-4 else eff_bore
            r_po_px = r_to_py(0.5 * d_pipe)
            r_pi_px = max(2.0, min(r_po_px - 2.0, r_to_py(max(0.5, 0.5 * d_pipe - stub_s))))
            ph = max(2.0, r_po_px - r_pi_px)
            brush_stub = Drawing2D.HatchBrush(
                Drawing2D.HatchStyle.ForwardDiagonal,
                UITheme.PREVIEW_HATCH,
                UITheme.PREVIEW_FILL_ALT
            )
            try:
                x1_a = z_to_x(z_ext_1 - stub_vis)
                x1_b = z_to_x(z_ext_1 if h4_val > 1e-4 else (stack["z_base_1"] + pts_1[0][1]))
                x2_a = z_to_x(z_ext_2 if h4_val > 1e-4 else (stack["z_base_2"] - pts_2[0][1]))
                x2_b = z_to_x(z_ext_2 + stub_vis)
                for xa, xb in ((x1_a, x1_b), (x2_a, x2_b)):
                    pw = max(2.0, xb - xa)
                    g.FillRectangle(brush_stub, xa, cy - r_po_px, pw, ph)
                    g.DrawRectangle(pen_main, xa, cy - r_po_px, pw, ph)
                    g.FillRectangle(brush_stub, xa, cy + r_pi_px, pw, ph)
                    g.DrawRectangle(pen_main, xa, cy + r_pi_px, pw, ph)
            finally:
                brush_stub.Dispose()

        brush_hatch_2 = Drawing2D.HatchBrush(
            Drawing2D.HatchStyle.ForwardDiagonal,
            UITheme.PREVIEW_HATCH,
            UITheme.PREVIEW_FILL_ALT
        )
        try:
            poly1_t = PartPreviewRenderer._pts([(z_to_x(stack["z_base_1"] + z_m), cy - r_to_py(r_m)) for r_m, z_m in pts_1])
            poly1_b = PartPreviewRenderer._pts([(z_to_x(stack["z_base_1"] + z_m), cy + r_to_py(r_m)) for r_m, z_m in pts_1])
            poly2_t = PartPreviewRenderer._pts([(z_to_x(stack["z_base_2"] - z_m), cy - r_to_py(r_m)) for r_m, z_m in pts_2])
            poly2_b = PartPreviewRenderer._pts([(z_to_x(stack["z_base_2"] - z_m), cy + r_to_py(r_m)) for r_m, z_m in pts_2])

            g.FillPolygon(brush_hatch, poly1_t)
            g.DrawPolygon(pen_main, poly1_t)
            g.FillPolygon(brush_hatch, poly1_b)
            g.DrawPolygon(pen_main, poly1_b)
            g.FillPolygon(brush_hatch_2, poly2_t)
            g.DrawPolygon(pen_main, poly2_t)
            g.FillPolygon(brush_hatch_2, poly2_b)
            g.DrawPolygon(pen_main, poly2_b)
        finally:
            brush_hatch_2.Dispose()

        if has_gasket and g_dout > g_din + 0.1 and g_t > 0.1:
            xg0 = z_to_x(stack["z_gasket_0"])
            xg1 = z_to_x(stack["z_gasket_1"])
            gw = max(2.2, xg1 - xg0)
            xc_g = 0.5 * (xg0 + xg1)
            r_gi_px = r_to_py(0.5 * g_din)
            r_go_px = r_to_py(0.5 * g_dout)
            gh = max(2.0, r_go_px - r_gi_px)
            brush_gask = Drawing.SolidBrush(Drawing.Color.FromArgb(95, 108, 124))
            try:
                g.FillRectangle(brush_gask, xc_g - 0.5 * gw, cy - r_go_px, gw, gh)
                g.FillRectangle(brush_gask, xc_g - 0.5 * gw, cy + r_gi_px, gw, gh)
            finally:
                brush_gask.Dispose()

        r_d1_px = r_to_py(0.5 * d1_val)
        if ftype != u"none":
            r_sh_px = max(2.2, min(6.5, 0.5 * bolt_d * scale_r))
            r_nut_px = max(r_sh_px + 2.2, min(11.0, 0.5 * (nut_s * 1.15) * scale_r))
            r_w_px = max(r_nut_px + 1.0, min(12.5, 0.5 * w_dout * scale_r))
            pen_fast = Drawing.Pen(UITheme.PREVIEW_LINE, 1.15)
            brush_fast = Drawing.SolidBrush(UITheme.PREVIEW_FILL)
            try:
                for y_c in (cy - r_d1_px, cy + r_d1_px):
                    if ftype == u"bolt":
                        zb0 = z_back_1 - w_t
                        x_hd0, x_hd1 = z_to_x(zb0 - bolt_k), z_to_x(zb0)
                        x_sh0, x_sh1 = x_hd1, z_to_x(zb0 + f_len)
                        g.FillRectangle(brush_fast, x_sh0, y_c - r_sh_px, max(2.0, x_sh1 - x_sh0), 2.0 * r_sh_px)
                        g.DrawRectangle(pen_fast, x_sh0, y_c - r_sh_px, max(2.0, x_sh1 - x_sh0), 2.0 * r_sh_px)
                        g.FillRectangle(brush_fill_alt, x_hd0, y_c - r_nut_px, max(2.5, x_hd1 - x_hd0), 2.0 * r_nut_px)
                        g.DrawRectangle(pen_fast, x_hd0, y_c - r_nut_px, max(2.5, x_hd1 - x_hd0), 2.0 * r_nut_px)
                    else:
                        zs0 = z_mid_b - 0.5 * f_len
                        x_sh0, x_sh1 = z_to_x(zs0), z_to_x(zs0 + f_len)
                        g.FillRectangle(brush_fast, x_sh0, y_c - r_sh_px, max(2.0, x_sh1 - x_sh0), 2.0 * r_sh_px)
                        g.DrawRectangle(pen_fast, x_sh0, y_c - r_sh_px, max(2.0, x_sh1 - x_sh0), 2.0 * r_sh_px)

                    if has_washers and w_t > 0.0:
                        for zw0, zw1 in ((z_back_1 - w_t, z_back_1), (z_back_2, z_back_2 + w_t)):
                            xw0, xw1 = z_to_x(zw0), z_to_x(zw1)
                            g.FillRectangle(brush_fast, xw0, y_c - r_w_px, max(1.8, xw1 - xw0), 2.0 * r_w_px)
                            g.DrawRectangle(pen_fast, xw0, y_c - r_w_px, max(1.8, xw1 - xw0), 2.0 * r_w_px)

                    nut_spans = [(z_back_2 + w_t, z_back_2 + w_t + nut_m)]
                    if ftype == u"stud":
                        nut_spans.append((z_back_1 - w_t - nut_m, z_back_1 - w_t))
                    for zn0, zn1 in nut_spans:
                        xn0, xn1 = z_to_x(zn0), z_to_x(zn1)
                        g.FillRectangle(brush_fill_alt, xn0, y_c - r_nut_px, max(2.5, xn1 - xn0), 2.0 * r_nut_px)
                        g.DrawRectangle(pen_fast, xn0, y_c - r_nut_px, max(2.5, xn1 - xn0), 2.0 * r_nut_px)

                    g.DrawLine(pen_axis, z_to_x(z_min_vis) - 4.0, y_c, z_to_x(z_max_vis) + 4.0, y_c)
            finally:
                pen_fast.Dispose()
                brush_fast.Dispose()

        g.DrawLine(pen_axis, z_to_x(z_min_vis) - 6.0, cy, z_to_x(z_max_vis) + 6.0, cy)

        sf_left = Drawing.StringFormat()
        sf_left.Alignment = Drawing.StringAlignment.Near
        sf_left.LineAlignment = Drawing.StringAlignment.Near
        try:
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_left,
                cy - r_max_px, cy + r_max_px, float(w) - 60.0, z_to_x(z_back_2), z_to_x(z_back_2),
                u"D=" + PartPreviewRenderer._fmt(d_outer), text_left=False
            )
            if ftype != u"none":
                if ftype == u"bolt":
                    xl0, xl1 = z_to_x(z_back_1 - w_t), z_to_x(z_back_1 - w_t + f_len)
                else:
                    xl0, xl1 = z_to_x(z_mid_b - 0.5 * f_len), z_to_x(z_mid_b + 0.5 * f_len)
                PartPreviewRenderer._draw_dim_h(
                    g, pen_dim, brush_dim, font_dim, sf,
                    xl0, xl1, 24.0, cy - r_d1_px, cy - r_d1_px,
                    u"L=" + PartPreviewRenderer._fmt(f_len), text_above=True
                )
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                z_to_x(z_back_1), z_to_x(z_back_2), float(h) - 44.0, cy + r_max_px, cy + r_max_px,
                u"H=" + PartPreviewRenderer._fmt(stack["clamp_len"]), text_above=False
            )
            sub_txt = u"Вик. {0} ↔ {1}; {2}×M{3}".format(
                face_1, face_2, int(round(n_val)), PartPreviewRenderer._fmt(bolt_d)
            )
            g.DrawString(sub_txt, font_sub, brush_muted, Drawing.PointF(float(w) * 0.5, float(h) - 18.0), sf)
        finally:
            try:
                sf_left.Dispose()
            except Exception:
                pass

    @staticmethod
    def _draw_fastener_circle(g, w, h, lod, extra, ctx):
        """2D-ескіз автономного кругового масиву кріплення без фланців (шпильки/болти/гвинти)."""
        ftype = to_unicode(extra.get("ftype", u"stud")).strip().lower()
        bolt_d = float(extra.get("bolt_d", 20.0))
        d1_val = float(extra.get("d1_circle", 300.0))
        n_cnt = int(round(extra.get("n_count", 12)))
        clamp_h = float(extra.get("clamp_h", 50.0))
        l_val = float(extra.get("length", 120.0))
        has_n1 = bool(extra.get("has_nut1", True)) if ftype == u"stud" else False
        has_n2 = bool(extra.get("has_nut2", True))
        has_w1 = bool(extra.get("has_w1", True))
        has_w2 = bool(extra.get("has_w2", True))
        nut_m = float(extra.get("nut_m", bolt_d * 0.9))
        nut_s = float(extra.get("nut_s", bolt_d * 1.5))
        bolt_k = float(extra.get("bolt_k", bolt_d * 0.65))
        head_dk = float(extra.get("head_dk", bolt_d * 1.5))
        w_t = float(extra.get("washer_t", 3.0))
        w_dout = float(extra.get("washer_dout", bolt_d * 1.85))
        t_w1 = w_t if has_w1 else 0.0
        t_w2 = w_t if has_w2 else 0.0

        z_back_1 = -0.5 * clamp_h
        z_back_2 = +0.5 * clamp_h

        if ftype in (u"bolt", u"socket_screw"):
            z_sh0 = z_back_1 - t_w1
            z_sh1 = z_sh0 + l_val
            z_min_vis = min(z_sh0 - bolt_k, z_back_1 - t_w1)
            z_max_vis = max(z_sh1, z_back_2 + t_w2 + (nut_m if has_n2 else 0.0))
        else:
            if has_n2 and (not has_n1):
                z_sh0 = z_back_1 - t_w1
            elif has_n1 and (not has_n2):
                z_sh0 = z_back_2 + t_w2 - l_val
            else:
                z_sh0 = 0.5 * (t_w2 - t_w1) - 0.5 * l_val
            z_sh1 = z_sh0 + l_val
            z_min_vis = min(z_sh0, z_back_1 - t_w1 - (nut_m if has_n1 else 0.0))
            z_max_vis = max(z_sh1, z_back_2 + t_w2 + (nut_m if has_n2 else 0.0))

        pen_main = ctx["pen_main"]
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

        pad_l, pad_r = 22.0, 62.0
        avail_w = max(80.0, float(w) - pad_l - pad_r)
        span_z = max(10.0, z_max_vis - z_min_vis)
        scale_z = avail_w / span_z
        x_off = pad_l + 0.5 * (avail_w - span_z * scale_z) - z_min_vis * scale_z

        def z_to_x(z_mm):
            return x_off + z_mm * scale_z

        cy = float(h) * 0.49
        show_pair = (n_cnt > 1 and d1_val > 0.5)
        r_d1_px = min(float(h) * 0.255, 64.0) if show_pair else 0.0
        y_axes = [cy - r_d1_px, cy + r_d1_px] if show_pair else [cy]

        xh0, xh1 = z_to_x(z_back_1), z_to_x(z_back_2)
        pack_top = (cy - r_d1_px - 22.0) if show_pair else (cy - 34.0)
        pack_bot = (cy + r_d1_px + 22.0) if show_pair else (cy + 34.0)
        brush_pkg = Drawing.SolidBrush(UITheme.PREVIEW_FILL_ALT)
        try:
            g.FillRectangle(brush_pkg, xh0, pack_top, max(2.0, xh1 - xh0), pack_bot - pack_top)
            g.DrawRectangle(pen_hidden, xh0, pack_top, max(2.0, xh1 - xh0), pack_bot - pack_top)
        finally:
            brush_pkg.Dispose()

        if show_pair:
            g.DrawLine(pen_axis, xh0 - 12.0, cy, xh1 + 12.0, cy)

        r_sh_px = max(3.0, min(8.0, 0.5 * bolt_d * scale_z * 0.9))
        head_r_mm = 0.5 * head_dk if ftype == u"socket_screw" else 0.5 * nut_s * 1.15
        r_head_px = max(r_sh_px + 2.5, min(14.0, head_r_mm * scale_z * 0.9))
        r_nut_px = max(r_sh_px + 2.5, min(14.0, 0.5 * nut_s * 1.15 * scale_z * 0.9))
        r_w_px = max(r_nut_px + 1.5, min(16.0, 0.5 * w_dout * scale_z * 0.9))

        for y_c in y_axes:
            xs0, xs1 = z_to_x(z_sh0), z_to_x(z_sh1)
            g.FillRectangle(brush_fill, xs0, y_c - r_sh_px, max(2.0, xs1 - xs0), 2.0 * r_sh_px)
            g.DrawRectangle(pen_main, xs0, y_c - r_sh_px, max(2.0, xs1 - xs0), 2.0 * r_sh_px)

            if ftype in (u"bolt", u"socket_screw"):
                xhd0, xhd1 = z_to_x(z_sh0 - bolt_k), xs0
                g.FillRectangle(brush_fill_alt, xhd0, y_c - r_head_px, max(2.5, xhd1 - xhd0), 2.0 * r_head_px)
                g.DrawRectangle(pen_main, xhd0, y_c - r_head_px, max(2.5, xhd1 - xhd0), 2.0 * r_head_px)

            if has_w1 and t_w1 > 0.0:
                xw0, xw1 = z_to_x(z_back_1 - t_w1), xh0
                g.FillRectangle(brush_fill_alt, xw0, y_c - r_w_px, max(2.0, xw1 - xw0), 2.0 * r_w_px)
                g.DrawRectangle(pen_main, xw0, y_c - r_w_px, max(2.0, xw1 - xw0), 2.0 * r_w_px)

            if has_w2 and t_w2 > 0.0:
                xw0, xw1 = xh1, z_to_x(z_back_2 + t_w2)
                g.FillRectangle(brush_fill_alt, xw0, y_c - r_w_px, max(2.0, xw1 - xw0), 2.0 * r_w_px)
                g.DrawRectangle(pen_main, xw0, y_c - r_w_px, max(2.0, xw1 - xw0), 2.0 * r_w_px)

            if has_n1:
                xn0, xn1 = z_to_x(z_back_1 - t_w1 - nut_m), z_to_x(z_back_1 - t_w1)
                g.FillRectangle(brush_fill_alt, xn0, y_c - r_nut_px, max(2.5, xn1 - xn0), 2.0 * r_nut_px)
                g.DrawRectangle(pen_main, xn0, y_c - r_nut_px, max(2.5, xn1 - xn0), 2.0 * r_nut_px)

            if has_n2:
                xn0, xn1 = z_to_x(z_back_2 + t_w2), z_to_x(z_back_2 + t_w2 + nut_m)
                g.FillRectangle(brush_fill_alt, xn0, y_c - r_nut_px, max(2.5, xn1 - xn0), 2.0 * r_nut_px)
                g.DrawRectangle(pen_main, xn0, y_c - r_nut_px, max(2.5, xn1 - xn0), 2.0 * r_nut_px)

            g.DrawLine(pen_axis, z_to_x(z_min_vis) - 6.0, y_c, z_to_x(z_max_vis) + 6.0, y_c)

        sf_left = Drawing.StringFormat()
        sf_left.Alignment = Drawing.StringAlignment.Near
        sf_left.LineAlignment = Drawing.StringAlignment.Near
        try:
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                z_to_x(z_sh0), z_to_x(z_sh1), 24.0, y_axes[0], y_axes[0],
                u"L=" + PartPreviewRenderer._fmt(l_val), text_above=True
            )
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                xh0, xh1, float(h) - 44.0, pack_bot, pack_bot,
                u"H=" + PartPreviewRenderer._fmt(clamp_h), text_above=False
            )
            if show_pair:
                PartPreviewRenderer._draw_dim_v(
                    g, pen_dim, brush_dim, font_dim, sf_left,
                    y_axes[0], y_axes[1], float(w) - 60.0, z_to_x(z_max_vis), z_to_x(z_max_vis),
                    u"D₁=" + PartPreviewRenderer._fmt(d1_val), text_left=False
                )
            f_word = u"шпилька" if ftype == u"stud" else (u"гвинт" if ftype == u"socket_screw" else u"болт")
            lbl = u"{0}× {1} M{2} (без фланців)".format(n_cnt, f_word, PartPreviewRenderer._fmt(bolt_d))
            g.DrawString(lbl, font_sub, brush_muted, Drawing.PointF(float(w) * 0.5, float(h) - 18.0), sf)
        finally:
            try:
                sf_left.Dispose()
            except Exception:
                pass

    # ==========================================================================
    # ФІТИНГИ ТРУБОПРОВОДІВ: ВІДВОДИ (ГОСТ 17375) ТА ПЕРЕХОДИ (ГОСТ 17378)
    # ==========================================================================
    @staticmethod
    def _draw_pipe_elbow(g, w, h, row, lod, extra, ctx):
        """2D-ескіз крутовигнутого відводу в площині згину (R, D, T, θ)."""
        d_out = PartPreviewRenderer._safe_num(row, u"D", 108.0)
        r_bend = PartPreviewRenderer._safe_num(row, u"R", 150.0)
        t_wall = float(extra.get("wall_t", PartPreviewRenderer._safe_num(row, u"t_default", 4.0)))
        ang_deg = max(15.0, min(180.0, float(extra.get("angle_deg", 90.0))))

        r_p = 0.5 * d_out
        r_out_arc = r_bend + r_p
        r_in_arc = max(2.0, r_bend - r_p)
        t_vis = min(0.42 * r_p, max(t_wall, 0.08 * r_p))
        r_w_out = r_bend + (r_p - t_vis)
        r_w_in = max(1.0, r_bend - (r_p - t_vis))

        n_seg = max(16, int(round(ang_deg / 4.0)))
        ang_rad = math.radians(ang_deg)

        def arc_pts(rad, rev=False):
            idxs = range(n_seg, -1, -1) if rev else range(n_seg + 1)
            pts = []
            for k in idxs:
                phi = math.pi - ang_rad * (float(k) / float(n_seg))
                pts.append((rad * math.cos(phi), rad * math.sin(phi)))
            return pts

        outer_chain = arc_pts(r_out_arc, False)
        inner_chain = arc_pts(r_in_arc, True)
        all_m = outer_chain + inner_chain
        min_x = min(p[0] for p in all_m)
        max_x = max(p[0] for p in all_m)
        min_y = min(p[1] for p in all_m)
        max_y = max(p[1] for p in all_m)

        pad_l, pad_r, pad_t, pad_b = 30.0, 30.0, 28.0, 34.0
        avail_w = max(50.0, float(w) - pad_l - pad_r)
        avail_h = max(50.0, float(h) - pad_t - pad_b)
        scale = min(avail_w / max(5.0, max_x - min_x), avail_h / max(5.0, max_y - min_y))

        x_off = pad_l + 0.5 * (avail_w - (max_x - min_x) * scale) - min_x * scale
        y_off = float(h) - pad_b - 0.5 * (avail_h - (max_y - min_y) * scale) + min_y * scale

        def to_px(pt):
            return (x_off + pt[0] * scale, y_off - pt[1] * scale)

        pen_main = ctx["pen_main"]
        pen_dim = ctx["pen_dim"]
        pen_axis = ctx["pen_axis"]
        brush_hatch = ctx["brush_hatch"]
        brush_dim = ctx["brush_dim"]
        brush_muted = ctx["brush_muted"]
        font_dim = ctx["font_dim"]
        font_sub = ctx["font_sub"]
        sf = ctx["sf_center"]

        # 2D-розріз відводу: штрихуємо лише дві стінки, внутрішній прохід (канал) лишається порожнім
        w_out_chain = arc_pts(r_w_out, False)
        w_out_rev = arc_pts(r_w_out, True)
        w_in_chain = arc_pts(r_w_in, False)
        outer_wall_poly = PartPreviewRenderer._pts([to_px(p) for p in (outer_chain + w_out_rev)])
        inner_wall_poly = PartPreviewRenderer._pts([to_px(p) for p in (w_in_chain + inner_chain)])
        g.FillPolygon(brush_hatch, outer_wall_poly)
        g.DrawPolygon(pen_main, outer_wall_poly)
        g.FillPolygon(brush_hatch, inner_wall_poly)
        g.DrawPolygon(pen_main, inner_wall_poly)

        # Торцеві лінії отвору на обох кінцях відводу
        p_wo_0, p_wi_0 = to_px(w_out_chain[0]), to_px(w_in_chain[0])
        p_wo_1, p_wi_1 = to_px(w_out_chain[-1]), to_px(w_in_chain[-1])
        g.DrawLine(pen_main, p_wo_0[0], p_wo_0[1], p_wi_0[0], p_wi_0[1])
        g.DrawLine(pen_main, p_wo_1[0], p_wo_1[1], p_wi_1[0], p_wi_1[1])

        mid_chain = arc_pts(r_bend, False)
        g.DrawLines(pen_axis, PartPreviewRenderer._pts([to_px(p) for p in mid_chain]))

        cx_px, cy_px = to_px((0.0, 0.0))
        mid_pt = mid_chain[len(mid_chain) // 2]
        mx_px, my_px = to_px(mid_pt)
        dx, dy = mx_px - cx_px, my_px - cy_px
        d_len = max(1.0, math.hypot(dx, dy))
        g.DrawLine(pen_dim, cx_px, cy_px, mx_px, my_px)
        PartPreviewRenderer._draw_arrow(g, brush_dim, mx_px, my_px, dx / d_len, dy / d_len)
        g.DrawString(
            u"R=" + PartPreviewRenderer._fmt(r_bend),
            font_dim, brush_dim, Drawing.PointF(0.5 * (cx_px + mx_px) + 6.0, 0.5 * (cy_px + my_px) - 6.0), sf
        )

        top_lbl = u"Ø{0} × {1}; θ={2}°".format(
            PartPreviewRenderer._fmt(d_out), PartPreviewRenderer._fmt(t_wall), PartPreviewRenderer._fmt(ang_deg)
        )
        if PartPreviewRenderer._ACTIVE_HIGHLIGHT_DIM in ("angle", "wall_t", "size"):
            hl_top_brush = Drawing.SolidBrush(UITheme.PREVIEW_HIGHLIGHT)
            try:
                g.DrawString(top_lbl, font_dim, hl_top_brush, Drawing.PointF(float(w) * 0.5, 8.0), sf)
            finally:
                hl_top_brush.Dispose()
        else:
            g.DrawString(top_lbl, font_dim, brush_dim, Drawing.PointF(float(w) * 0.5, 8.0), sf)
        dn_val = PartPreviewRenderer._safe_num(row, u"dn", 100.0)
        ratio_r = (r_bend / dn_val) if dn_val > 1e-4 else 1.5
        g.DrawString(
            u"DN {0}; R≈{1}·DN".format(PartPreviewRenderer._fmt(dn_val), PartPreviewRenderer._fmt(round(ratio_r, 1))),
            font_sub, brush_muted, Drawing.PointF(float(w) * 0.5, float(h) - 20.0), sf
        )

    @staticmethod
    def _draw_concentric_reducer(g, w, h, row, lod, extra, ctx):
        """2D-розріз концентричного переходу (ГОСТ 17378-2001) із розмірами ØD, ØD₁, L, T/T₁."""
        d_big = PartPreviewRenderer._safe_num(row, u"D", 159.0)
        d_small = PartPreviewRenderer._safe_num(row, u"D1", 108.0)
        l_val = PartPreviewRenderer._safe_num(row, u"L", 130.0)
        t_big = float(extra.get("wall_t", PartPreviewRenderer._safe_num(row, u"T", 4.5)))
        t_small = float(extra.get("wall_t1", PartPreviewRenderer._safe_num(row, u"T1", 4.0)))

        t_b_safe = min(max(0.5, t_big), 0.45 * d_big)
        t_s_safe = min(max(0.5, t_small), 0.45 * d_small)
        pts = compute_reducer_rz_profile(row, t_b_safe, t_s_safe, lod=lod)

        pen_main = ctx["pen_main"]
        pen_dim = ctx["pen_dim"]
        pen_axis = ctx["pen_axis"]
        brush_hatch = ctx["brush_hatch"]
        brush_dim = ctx["brush_dim"]
        brush_muted = ctx["brush_muted"]
        font_dim = ctx["font_dim"]
        font_sub = ctx["font_sub"]
        sf = ctx["sf_center"]

        pad_l, pad_r, pad_t, pad_b = 58.0, 56.0, 34.0, 36.0
        avail_w = max(50.0, float(w) - pad_l - pad_r)
        avail_h = max(40.0, float(h) - pad_t - pad_b)
        scale_z = avail_w / max(5.0, l_val)
        scale_r = (0.5 * avail_h) / max(2.5, 0.5 * d_big)
        scale = min(scale_z, scale_r)
        scale_z_eff = max(scale, min(scale_z, scale * 1.6))
        scale_r_eff = max(scale, min(scale_r, scale * 1.35))

        x0 = pad_l + 0.5 * (avail_w - l_val * scale_z_eff)
        cy = pad_t + 0.5 * avail_h

        top_poly = PartPreviewRenderer._pts([(x0 + z_m * scale_z_eff, cy - r_m * scale_r_eff) for r_m, z_m in pts])
        bot_poly = PartPreviewRenderer._pts([(x0 + z_m * scale_z_eff, cy + r_m * scale_r_eff) for r_m, z_m in pts])

        g.FillPolygon(brush_hatch, top_poly)
        g.DrawPolygon(pen_main, top_poly)
        g.FillPolygon(brush_hatch, bot_poly)
        g.DrawPolygon(pen_main, bot_poly)

        x1 = x0 + l_val * scale_z_eff
        rb_px = 0.5 * d_big * scale_r_eff
        rs_px = 0.5 * d_small * scale_r_eff
        g.DrawLine(pen_main, x0, cy - (0.5 * d_big - t_b_safe) * scale_r_eff, x0, cy + (0.5 * d_big - t_b_safe) * scale_r_eff)
        g.DrawLine(pen_main, x1, cy - (0.5 * d_small - t_s_safe) * scale_r_eff, x1, cy + (0.5 * d_small - t_s_safe) * scale_r_eff)
        g.DrawLine(pen_axis, x0 - 10.0, cy, x1 + 10.0, cy)

        sf_left = Drawing.StringFormat()
        sf_left.Alignment = Drawing.StringAlignment.Near
        sf_left.LineAlignment = Drawing.StringAlignment.Near
        sf_right = Drawing.StringFormat()
        sf_right.Alignment = Drawing.StringAlignment.Far
        sf_right.LineAlignment = Drawing.StringAlignment.Near
        try:
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                x0, x1, 22.0, cy - rb_px, cy - rs_px,
                u"L=" + PartPreviewRenderer._fmt(l_val), text_above=True
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_right,
                cy - rb_px, cy + rb_px, x0 - 10.0, x0, x0,
                u"Ø" + PartPreviewRenderer._fmt(d_big), text_left=True
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_left,
                cy - rs_px, cy + rs_px, x1 + 10.0, x1, x1,
                u"Ø" + PartPreviewRenderer._fmt(d_small), text_left=False
            )
            sub_lbl = u"T={0} / T₁={1} мм".format(
                PartPreviewRenderer._fmt(t_big), PartPreviewRenderer._fmt(t_small)
            )
            PartPreviewRenderer._draw_hl_sub_label(
                g, font_sub, brush_muted, sub_lbl, Drawing.PointF(float(w) * 0.5, float(h) - 20.0), sf,
                ("wall_t", "wall_t1")
            )
        finally:
            for sf_obj in (sf_left, sf_right):
                try:
                    sf_obj.Dispose()
                except Exception:
                    pass

    @staticmethod
    def _draw_round_pipe(g, w, h, row, lod, length_val, extra, ctx):
        """2D-ескіз круглої труби: ліворуч поперечний переріз (ØD, T), праворуч поздовжній розріз (L)."""
        d_out = PartPreviewRenderer._safe_num(row, u"D", 108.0)
        t_wall = float(extra.get("wall_t", PartPreviewRenderer._safe_num(row, u"t_default", 4.5)))
        t_safe = min(max(0.5, t_wall), 0.45 * d_out)
        d_in = max(1.0, d_out - 2.0 * t_safe)

        pen_main = ctx["pen_main"]
        pen_dim = ctx["pen_dim"]
        pen_axis = ctx["pen_axis"]
        brush_hatch = ctx["brush_hatch"]
        brush_dim = ctx["brush_dim"]
        brush_muted = ctx["brush_muted"]
        font_dim = ctx["font_dim"]
        font_sub = ctx["font_sub"]
        sf = ctx["sf_center"]

        cy = float(h) * 0.515
        cx1 = float(w) * 0.28
        r_out_px = min(float(w) * 0.18, float(h) * 0.23)
        r_in_px = max(r_out_px * 0.35, min(r_out_px - 3.5, r_out_px * (d_in / d_out if d_out > 0 else 0.85)))

        g.FillEllipse(brush_hatch, cx1 - r_out_px, cy - r_out_px, 2.0 * r_out_px, 2.0 * r_out_px)
        g.DrawEllipse(pen_main, cx1 - r_out_px, cy - r_out_px, 2.0 * r_out_px, 2.0 * r_out_px)
        bg_brush = Drawing.SolidBrush(UITheme.PREVIEW_BG)
        try:
            g.FillEllipse(bg_brush, cx1 - r_in_px, cy - r_in_px, 2.0 * r_in_px, 2.0 * r_in_px)
        finally:
            bg_brush.Dispose()
        g.DrawEllipse(pen_main, cx1 - r_in_px, cy - r_in_px, 2.0 * r_in_px, 2.0 * r_in_px)
        g.DrawLine(pen_axis, cx1 - r_out_px - 7.0, cy, cx1 + r_out_px + 7.0, cy)
        g.DrawLine(pen_axis, cx1, cy - r_out_px - 7.0, cx1, cy + r_out_px + 7.0)

        PartPreviewRenderer._draw_dim_h(
            g, pen_dim, brush_dim, font_dim, sf,
            cx1 - r_out_px, cx1 + r_out_px, 26.0, cy, cy,
            u"Ø" + PartPreviewRenderer._fmt(d_out), text_above=True
        )
        PartPreviewRenderer._draw_dim_h(
            g, pen_dim, brush_dim, font_dim, sf,
            cx1 - r_in_px, cx1 + r_in_px, float(h) - 30.0, cy, cy,
            u"Ø" + PartPreviewRenderer._fmt(d_in), text_above=False
        )

        # Праворуч: поздовжній розріз
        x_l = float(w) * 0.56
        x_r = float(w) - 18.0
        wall_px = max(3.5, r_out_px - r_in_px)
        g.FillRectangle(brush_hatch, x_l, cy - r_out_px, x_r - x_l, wall_px)
        g.DrawRectangle(pen_main, x_l, cy - r_out_px, x_r - x_l, wall_px)
        g.FillRectangle(brush_hatch, x_l, cy + r_in_px, x_r - x_l, wall_px)
        g.DrawRectangle(pen_main, x_l, cy + r_in_px, x_r - x_l, wall_px)
        g.DrawLine(pen_main, x_l, cy - r_in_px, x_l, cy + r_in_px)
        g.DrawLine(pen_main, x_r, cy - r_in_px, x_r, cy + r_in_px)
        g.DrawLine(pen_axis, x_l - 8.0, cy, x_r + 8.0, cy)

        PartPreviewRenderer._draw_dim_h(
            g, pen_dim, brush_dim, font_dim, sf,
            x_l, x_r, 26.0, cy - r_out_px, cy - r_out_px,
            u"L=" + PartPreviewRenderer._fmt(length_val), text_above=True
        )
        PartPreviewRenderer._draw_hl_sub_label(
            g, font_sub, brush_muted, u"T=" + PartPreviewRenderer._fmt(t_wall) + u" мм",
            Drawing.PointF(0.5 * (x_l + x_r), float(h) - 24.0), sf, ("wall_t",)
        )

    @staticmethod
    def _draw_pipe_tee(g, w, h, row, lod, extra, ctx):
        """2D-розріз трійника (ГОСТ 17376-2001): магістраль 2F, відгалуження H, ØD, ØD₁, T/T₁."""
        d_run = PartPreviewRenderer._safe_num(row, u"D", 108.0)
        d_br = PartPreviewRenderer._safe_num(row, u"D1", d_run)
        f_half = PartPreviewRenderer._safe_num(row, u"F", 100.0)
        h_br = PartPreviewRenderer._safe_num(row, u"H", 80.0)
        t_run = float(extra.get("wall_t", PartPreviewRenderer._safe_num(row, u"T", 4.0)))
        t_br = float(extra.get("wall_t1", PartPreviewRenderer._safe_num(row, u"T1", t_run)))

        r_run = 0.5 * d_run
        r_br = 0.5 * d_br
        t_r_vis = min(0.35 * r_run, max(t_run, 0.08 * r_run))
        t_b_vis = min(0.35 * r_br, max(t_br, 0.08 * r_br))

        pad_l, pad_r, pad_t, pad_b = 52.0, 52.0, 34.0, 34.0
        avail_w = max(50.0, float(w) - pad_l - pad_r)
        avail_h = max(40.0, float(h) - pad_t - pad_b)
        span_x = 2.0 * f_half
        span_y = h_br + r_run
        scale = min(avail_w / max(5.0, span_x), avail_h / max(5.0, span_y))

        cx = pad_l + 0.5 * avail_w
        y_axis = float(h) - pad_b - r_run * scale

        def to_px(xm, ym):
            return (cx + xm * scale, y_axis - ym * scale)

        pen_main = ctx["pen_main"]
        pen_dim = ctx["pen_dim"]
        pen_axis = ctx["pen_axis"]
        brush_hatch = ctx["brush_hatch"]
        brush_dim = ctx["brush_dim"]
        brush_muted = ctx["brush_muted"]
        font_dim = ctx["font_dim"]
        font_sub = ctx["font_sub"]
        sf = ctx["sf_center"]

        # 3 стінки перерізу трійника: нижня суцільна, ліва верхня з переходом у відвід, права верхня
        bot_wall = PartPreviewRenderer._pts([
            to_px(-f_half, -r_run), to_px(f_half, -r_run),
            to_px(f_half, -(r_run - t_r_vis)), to_px(-f_half, -(r_run - t_r_vis)),
        ])
        left_top = PartPreviewRenderer._pts([
            to_px(-f_half, r_run), to_px(-r_br, r_run),
            to_px(-r_br, h_br), to_px(-(r_br - t_b_vis), h_br),
            to_px(-(r_br - t_b_vis), r_run - t_r_vis), to_px(-f_half, r_run - t_r_vis),
        ])
        right_top = PartPreviewRenderer._pts([
            to_px(f_half, r_run), to_px(r_br, r_run),
            to_px(r_br, h_br), to_px(r_br - t_b_vis, h_br),
            to_px(r_br - t_b_vis, r_run - t_r_vis), to_px(f_half, r_run - t_r_vis),
        ])

        for poly in (bot_wall, left_top, right_top):
            g.FillPolygon(brush_hatch, poly)
            g.DrawPolygon(pen_main, poly)

        # Торцеві твірні
        p_lt, p_lb = to_px(-f_half, r_run - t_r_vis), to_px(-f_half, -(r_run - t_r_vis))
        p_rt, p_rb = to_px(f_half, r_run - t_r_vis), to_px(f_half, -(r_run - t_r_vis))
        p_bl, p_br = to_px(-(r_br - t_b_vis), h_br), to_px(r_br - t_b_vis, h_br)
        g.DrawLine(pen_main, p_lt[0], p_lt[1], p_lb[0], p_lb[1])
        g.DrawLine(pen_main, p_rt[0], p_rt[1], p_rb[0], p_rb[1])
        g.DrawLine(pen_main, p_bl[0], p_bl[1], p_br[0], p_br[1])

        # Осьові лінії
        g.DrawLine(pen_axis, to_px(-f_half, 0.0)[0] - 8.0, y_axis, to_px(f_half, 0.0)[0] + 8.0, y_axis)
        g.DrawLine(pen_axis, cx, to_px(0.0, h_br)[1] - 7.0, cx, to_px(0.0, -r_run)[1] + 7.0)

        sf_left = Drawing.StringFormat()
        sf_left.Alignment = Drawing.StringAlignment.Near
        sf_left.LineAlignment = Drawing.StringAlignment.Near
        sf_right = Drawing.StringFormat()
        sf_right.Alignment = Drawing.StringAlignment.Far
        sf_right.LineAlignment = Drawing.StringAlignment.Near
        try:
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                to_px(-f_half, 0.0)[0], to_px(f_half, 0.0)[0], float(h) - 26.0,
                to_px(-f_half, -r_run)[1], to_px(f_half, -r_run)[1],
                u"2F=" + PartPreviewRenderer._fmt(2.0 * f_half), text_above=False
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_right,
                to_px(0.0, r_run)[1], to_px(0.0, -r_run)[1], to_px(-f_half, 0.0)[0] - 10.0,
                to_px(-f_half, 0.0)[0], to_px(-f_half, 0.0)[0],
                u"Ø" + PartPreviewRenderer._fmt(d_run), text_left=True
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_left,
                to_px(0.0, h_br)[1], y_axis, to_px(f_half, 0.0)[0] + 10.0,
                to_px(r_br, h_br)[0], to_px(f_half, 0.0)[0],
                u"H=" + PartPreviewRenderer._fmt(h_br), text_left=False
            )
            top_lbl = u"ØD₁={0}; T={1} / T₁={2}".format(
                PartPreviewRenderer._fmt(d_br), PartPreviewRenderer._fmt(t_run), PartPreviewRenderer._fmt(t_br)
            )
            PartPreviewRenderer._draw_hl_sub_label(
                g, font_sub, brush_muted, top_lbl, Drawing.PointF(float(w) * 0.5, 6.0), sf,
                ("wall_t", "wall_t1", "size")
            )
        finally:
            for sf_obj in (sf_left, sf_right):
                try:
                    sf_obj.Dispose()
                except Exception:
                    pass

    @staticmethod
    def _draw_elliptical_closure(g, w, h, row, lod, extra, is_internal_ref, ctx):
        """2D-розріз еліптичної заглушки (ГОСТ 17379-2001) або днища посудини (ГОСТ 6533-78)."""
        t_wall = float(extra.get("wall_t", PartPreviewRenderer._safe_num(row, u"t_default", 6.0)))
        if is_internal_ref:
            d_ref = PartPreviewRenderer._safe_num(row, u"D_in", 600.0)
            t_safe = min(max(1.0, t_wall), 0.35 * d_ref)
            d_outer = d_ref + 2.0 * t_safe
            h_tot = PartPreviewRenderer._safe_num(row, u"h1", 40.0) + PartPreviewRenderer._safe_num(row, u"H_v", 150.0) + t_safe
        else:
            d_outer = PartPreviewRenderer._safe_num(row, u"D", 159.0)
            t_safe = min(max(0.5, t_wall), 0.42 * d_outer)
            h_tot = PartPreviewRenderer._safe_num(row, u"K", 80.0)

        pts = compute_elliptical_closure_rz_profile(row, t_safe, is_internal_ref=is_internal_ref, lod=lod)
        pen_main = ctx["pen_main"]
        pen_dim = ctx["pen_dim"]
        pen_axis = ctx["pen_axis"]
        brush_hatch = ctx["brush_hatch"]
        brush_dim = ctx["brush_dim"]
        brush_muted = ctx["brush_muted"]
        font_dim = ctx["font_dim"]
        font_sub = ctx["font_sub"]
        sf = ctx["sf_center"]

        pad_l, pad_r, pad_t, pad_b = 58.0, 26.0, 32.0, 32.0
        avail_w = max(50.0, float(w) - pad_l - pad_r)
        avail_h = max(50.0, float(h) - pad_t - pad_b)
        scale = min(avail_w / max(5.0, h_tot), avail_h / max(5.0, d_outer))

        x0 = pad_l + 0.5 * (avail_w - h_tot * scale)
        cy = pad_t + 0.5 * avail_h
        r_out_px = 0.5 * d_outer * scale

        # Повний симетричний розріз (верхня та нижня дуги без центрального шва)
        pole_idx = 0
        for i, p in enumerate(pts):
            if p[0] <= 1e-6:
                pole_idx = i
                break
        outer_half = pts[1:pole_idx + 1]
        inner_half = pts[pole_idx + 1:] + [pts[0]]

        full_r_z = (
            [(r, z) for r, z in outer_half]
            + [(-r, z) for r, z in reversed(outer_half[:-1])]
            + [(-r, z) for r, z in reversed(inner_half)]
            + [(r, z) for r, z in inner_half[1:]]
        )
        poly = PartPreviewRenderer._pts([(x0 + z_m * scale, cy - r_m * scale) for r_m, z_m in full_r_z])
        g.FillPolygon(brush_hatch, poly)
        g.DrawPolygon(pen_main, poly)

        g.DrawLine(pen_axis, x0 - 10.0, cy, x0 + h_tot * scale + 10.0, cy)

        sf_right = Drawing.StringFormat()
        sf_right.Alignment = Drawing.StringAlignment.Far
        try:
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                x0, x0 + h_tot * scale, 22.0, cy - r_out_px, cy,
                (u"H=" if is_internal_ref else u"K=") + PartPreviewRenderer._fmt(h_tot), text_above=True
            )
            d_lbl = (u"Dв=" + PartPreviewRenderer._fmt(d_ref)) if is_internal_ref else (u"Ø" + PartPreviewRenderer._fmt(d_outer))
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_right,
                cy - r_out_px, cy + r_out_px, x0 - 10.0, x0, x0,
                d_lbl, text_left=True
            )
            PartPreviewRenderer._draw_hl_sub_label(
                g, font_sub, brush_muted, u"T=" + PartPreviewRenderer._fmt(t_wall) + u" мм",
                Drawing.PointF(float(w) * 0.5, float(h) - 20.0), sf, ("wall_t",)
            )
        finally:
            sf_right.Dispose()

    @staticmethod
    def _draw_flange_blind(g, w, h, row, lod, ctx):
        """2D-розріз фланцевої заглушки АТК 24.200.02-90 (Вик. 1)."""
        d_outer = PartPreviewRenderer._safe_num(row, u"D", 215.0)
        d1_val = PartPreviewRenderer._safe_num(row, u"D1", 180.0)
        d2_val = PartPreviewRenderer._safe_num(row, u"D2", 158.0)
        b_val = PartPreviewRenderer._safe_num(row, u"b", 20.0)
        h_val = PartPreviewRenderer._safe_num(row, u"h", 3.0)
        n_val = PartPreviewRenderer._safe_num(row, u"n", 8.0)
        d_hole = PartPreviewRenderer._safe_num(row, u"d", 18.0)

        pen_main, pen_hidden = ctx["pen_main"], ctx["pen_hidden"]
        pen_dim, pen_axis = ctx["pen_dim"], ctx["pen_axis"]
        brush_hatch, brush_dim, brush_muted = ctx["brush_hatch"], ctx["brush_dim"], ctx["brush_muted"]
        font_dim, font_sub, sf = ctx["font_dim"], ctx["font_sub"], ctx["sf_center"]

        cy = float(h) * 0.49
        r_max_px = min(float(h) * 0.28, 64.0)
        scale_r = r_max_px / max(1.0, 0.5 * d_outer)
        r2_px = 0.5 * d2_val * scale_r
        r1_px = 0.5 * d1_val * scale_r
        rd_px = max(2.0, min(5.0, 0.5 * d_hole * scale_r))

        b_px = max(24.0, min(44.0, 20.0 + b_val * 0.45))
        h_px = max(5.0, min(10.0, h_val * 1.6))
        xc = float(w) * 0.5
        x_back = xc - 0.5 * (b_px + h_px)
        x_base = x_back + b_px
        x_face = x_base + h_px

        poly = PartPreviewRenderer._pts([
            (x_back, cy - r_max_px), (x_base, cy - r_max_px),
            (x_base, cy - r2_px), (x_face, cy - r2_px),
            (x_face, cy + r2_px), (x_base, cy + r2_px),
            (x_base, cy + r_max_px), (x_back, cy + r_max_px),
        ])
        g.FillPolygon(brush_hatch, poly)
        g.DrawPolygon(pen_main, poly)

        g.DrawLine(pen_axis, x_back - 10.0, cy, x_face + 10.0, cy)
        for yc_h in (cy - r1_px, cy + r1_px):
            g.DrawLine(pen_hidden, x_back, yc_h - rd_px, x_base, yc_h - rd_px)
            g.DrawLine(pen_hidden, x_back, yc_h + rd_px, x_base, yc_h + rd_px)
            g.DrawLine(pen_axis, x_back - 5.0, yc_h, x_base + 5.0, yc_h)

        sf_left = Drawing.StringFormat()
        sf_left.Alignment = Drawing.StringAlignment.Near
        sf_right = Drawing.StringFormat()
        sf_right.Alignment = Drawing.StringAlignment.Far
        try:
            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                x_back, x_base, max(22.0, cy - r_max_px - 18.0), cy - r_max_px, cy - r_max_px,
                u"b=" + PartPreviewRenderer._fmt(b_val), text_above=True
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_right,
                cy - r1_px, cy + r1_px, x_back - 12.0, x_back, x_back,
                u"D₁=" + PartPreviewRenderer._fmt(d1_val), text_left=True
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_left,
                cy - r_max_px, cy + r_max_px, x_face + 12.0, x_base, x_base,
                u"D=" + PartPreviewRenderer._fmt(d_outer), text_left=False
            )
            g.DrawString(
                u"{0}×Ø{1}; D₂={2}".format(
                    int(round(n_val)), PartPreviewRenderer._fmt(d_hole), PartPreviewRenderer._fmt(d2_val)
                ),
                font_sub, brush_muted, Drawing.PointF(xc, float(h) - 20.0), sf
            )
        finally:
            sf_left.Dispose()
            sf_right.Dispose()

    @staticmethod
    def _draw_steel_bar(g, w, h, row, lod, length_val, ctx):
        """2D-ескіз круглого (ГОСТ 2590) або квадратного (ГОСТ 2591) прутка."""
        d_val = PartPreviewRenderer._safe_num(row, u"d", 40.0)
        shape = to_unicode(row.get(u"shape", u"round")).strip().lower()

        pen_main = ctx["pen_main"]
        pen_dim = ctx["pen_dim"]
        pen_axis = ctx["pen_axis"]
        brush_hatch = ctx["brush_hatch"]
        brush_dim = ctx["brush_dim"]
        brush_muted = ctx["brush_muted"]
        font_dim = ctx["font_dim"]
        font_sub = ctx["font_sub"]
        sf = ctx["sf_center"]

        cy = float(h) * 0.515
        cx1 = float(w) * 0.28
        r_px = min(float(w) * 0.17, float(h) * 0.22)

        if shape == u"square":
            g.FillRectangle(brush_hatch, cx1 - r_px, cy - r_px, 2.0 * r_px, 2.0 * r_px)
            g.DrawRectangle(pen_main, cx1 - r_px, cy - r_px, 2.0 * r_px, 2.0 * r_px)
            dim_lbl = u"a=" + PartPreviewRenderer._fmt(d_val)
            kind_lbl = u"квадрат"
        elif shape == u"hex":
            r_hex = r_px * 1.12
            hex_pts = []
            for k in range(6):
                ang = k * (math.pi / 3.0)
                hex_pts.append((cx1 + r_hex * math.cos(ang), cy + r_hex * math.sin(ang)))
            poly_h = PartPreviewRenderer._pts(hex_pts)
            g.FillPolygon(brush_hatch, poly_h)
            g.DrawPolygon(pen_main, poly_h)
            dim_lbl = u"S=" + PartPreviewRenderer._fmt(d_val)
            kind_lbl = u"шестигранник"
        elif shape == u"flat":
            b_v = PartPreviewRenderer._safe_num(row, u"b", d_val)
            t_v = PartPreviewRenderer._safe_num(row, u"t", 8.0)
            rw = r_px * 1.15
            rh = max(6.0, rw * min(0.85, t_v / max(1.0, b_v)))
            g.FillRectangle(brush_hatch, cx1 - rw, cy - rh, 2.0 * rw, 2.0 * rh)
            g.DrawRectangle(pen_main, cx1 - rw, cy - rh, 2.0 * rw, 2.0 * rh)
            dim_lbl = u"{0}×{1}".format(PartPreviewRenderer._fmt(b_v), PartPreviewRenderer._fmt(t_v))
            kind_lbl = u"штаба"
        else:
            g.FillEllipse(brush_hatch, cx1 - r_px, cy - r_px, 2.0 * r_px, 2.0 * r_px)
            g.DrawEllipse(pen_main, cx1 - r_px, cy - r_px, 2.0 * r_px, 2.0 * r_px)
            dim_lbl = u"Ø" + PartPreviewRenderer._fmt(d_val)
            kind_lbl = u"круг"

        g.DrawLine(pen_axis, cx1 - r_px - 7.0, cy, cx1 + r_px + 7.0, cy)
        g.DrawLine(pen_axis, cx1, cy - r_px - 7.0, cx1, cy + r_px + 7.0)
        PartPreviewRenderer._draw_dim_h(
            g, pen_dim, brush_dim, font_dim, sf,
            cx1 - r_px, cx1 + r_px, 26.0, cy - r_px, cy - r_px,
            dim_lbl, text_above=True
        )

        x_l = float(w) * 0.56
        x_r = float(w) - 18.0
        g.FillRectangle(ctx["brush_fill"], x_l, cy - r_px, x_r - x_l, 2.0 * r_px)
        g.DrawRectangle(pen_main, x_l, cy - r_px, x_r - x_l, 2.0 * r_px)
        g.DrawLine(pen_axis, x_l - 8.0, cy, x_r + 8.0, cy)
        PartPreviewRenderer._draw_dim_h(
            g, pen_dim, brush_dim, font_dim, sf,
            x_l, x_r, 26.0, cy - r_px, cy - r_px,
            u"L=" + PartPreviewRenderer._fmt(length_val), text_above=True
        )
        g.DrawString(
            kind_lbl,
            font_sub, brush_muted, Drawing.PointF(0.5 * (x_l + x_r), float(h) - 24.0), sf
        )

    # ==========================================================================
    # МЕТАЛОПРОКАТ: ПЕРЕРІЗИ ШВЕЛЕРА, ДВОТАВРА, КУТИКА ТА ПРОФІЛЬНОЇ ТРУБИ
    # ==========================================================================
    @staticmethod
    def _draw_steel_section(g, w, h, kind, row, lod, length_val, ctx):
        """Малює заштрихований 2D-переріз швелера, двотавра, кутика або профільної труби."""
        inner_contour = None
        if kind == "channel":
            contour = compute_steel_channel_contour(row, lod=lod)
            h_mm = PartPreviewRenderer._safe_num(row, u"h", 160.0)
            b_mm = PartPreviewRenderer._safe_num(row, u"b", 64.0)
            s_mm = PartPreviewRenderer._safe_num(row, u"s", 5.0)
            t_mm = PartPreviewRenderer._safe_num(row, u"t", 8.4)
        elif kind == "ibeam":
            contour = compute_steel_ibeam_contour(row, lod=lod)
            h_mm = PartPreviewRenderer._safe_num(row, u"h", 200.0)
            b_mm = PartPreviewRenderer._safe_num(row, u"b", 100.0)
            s_mm = PartPreviewRenderer._safe_num(row, u"s", 5.2)
            t_mm = PartPreviewRenderer._safe_num(row, u"t", 8.4)
        elif kind == "rect_tube":
            contour, inner_contour = compute_steel_rect_tube_contours(row, lod=lod)
            h_mm = PartPreviewRenderer._safe_num(row, u"A", 60.0)
            b_mm = PartPreviewRenderer._safe_num(row, u"B", h_mm)
            s_mm = 0.0
            t_mm = PartPreviewRenderer._safe_num(row, u"t", 3.0)
        else:
            contour = compute_steel_angle_contour(row, lod=lod)
            b_mm = PartPreviewRenderer._safe_num(row, u"b", 63.0)
            h_mm = PartPreviewRenderer._safe_num(row, u"B", b_mm)
            s_mm = 0.0
            t_mm = PartPreviewRenderer._safe_num(row, u"t", 6.0)

        pts_m = sample_contour_2d(contour, arc_steps=8)
        min_x = min(p[0] for p in pts_m)
        max_x = max(p[0] for p in pts_m)
        min_y = min(p[1] for p in pts_m)
        max_y = max(p[1] for p in pts_m)

        span_x = max(5.0, max_x - min_x)
        span_y = max(5.0, max_y - min_y)

        pad_l, pad_r, pad_t, pad_b = 58.0, 44.0, 34.0, 38.0
        avail_w = max(40.0, float(w) - pad_l - pad_r)
        avail_h = max(40.0, float(h) - pad_t - pad_b)
        scale = min(avail_w / span_x, avail_h / span_y)

        x_off = pad_l + 0.5 * (avail_w - span_x * scale) - min_x * scale
        y_off = float(h) - pad_b - 0.5 * (avail_h - span_y * scale) + min_y * scale

        def to_px(pt):
            return (x_off + pt[0] * scale, y_off - pt[1] * scale)

        pen_main = ctx["pen_main"]
        pen_dim = ctx["pen_dim"]
        pen_axis = ctx["pen_axis"]
        brush_hatch = ctx["brush_hatch"]
        brush_dim = ctx["brush_dim"]
        brush_muted = ctx["brush_muted"]
        font_dim = ctx["font_dim"]
        font_sub = ctx["font_sub"]
        sf = ctx["sf_center"]

        poly = PartPreviewRenderer._pts([to_px(p) for p in pts_m])
        g.FillPolygon(brush_hatch, poly)
        g.DrawPolygon(pen_main, poly)

        if inner_contour is not None:
            in_pts_m = sample_contour_2d(inner_contour, arc_steps=8)
            in_poly = PartPreviewRenderer._pts([to_px(p) for p in in_pts_m])
            bg_brush = Drawing.SolidBrush(UITheme.PREVIEW_BG)
            try:
                g.FillPolygon(bg_brush, in_poly)
            finally:
                bg_brush.Dispose()
            g.DrawPolygon(pen_main, in_poly)

        x_l, y_b = to_px((min_x, min_y))
        x_r, y_t = to_px((max_x, max_y))
        cx_px = 0.5 * (x_l + x_r)
        cy_px = 0.5 * (y_t + y_b)

        if kind in ("ibeam", "rect_tube"):
            g.DrawLine(pen_axis, cx_px, y_t - 7.0, cx_px, y_b + 7.0)
            g.DrawLine(pen_axis, x_l - 7.0, cy_px, x_r + 7.0, cy_px)
        elif kind == "channel":
            g.DrawLine(pen_axis, x_l - 8.0, cy_px, x_r + 8.0, cy_px)

        sf_right = Drawing.StringFormat()
        sf_right.Alignment = Drawing.StringAlignment.Far
        sf_right.LineAlignment = Drawing.StringAlignment.Near
        try:
            if kind == "rect_tube":
                top_dim_txt = (u"A=" if abs(h_mm - b_mm) < 1e-4 else u"B=") + PartPreviewRenderer._fmt(b_mm)
                left_dim_txt = u"A=" + PartPreviewRenderer._fmt(h_mm)
            elif kind == "angle":
                top_dim_txt = u"b=" + PartPreviewRenderer._fmt(b_mm)
                left_dim_txt = (u"B=" if abs(h_mm - b_mm) > 1e-4 else u"b=") + PartPreviewRenderer._fmt(h_mm)
            else:
                top_dim_txt = u"b=" + PartPreviewRenderer._fmt(b_mm)
                left_dim_txt = u"h=" + PartPreviewRenderer._fmt(h_mm)

            PartPreviewRenderer._draw_dim_h(
                g, pen_dim, brush_dim, font_dim, sf,
                x_l, x_r, 24.0, y_t, y_t,
                top_dim_txt, text_above=True
            )
            PartPreviewRenderer._draw_dim_v(
                g, pen_dim, brush_dim, font_dim, sf_right,
                y_t, y_b, x_l - 12.0, x_l, x_l,
                left_dim_txt, text_left=True
            )

            if kind in ("angle", "rect_tube"):
                sub = u"t={0}; L={1} мм".format(
                    PartPreviewRenderer._fmt(t_mm), PartPreviewRenderer._fmt(length_val)
                )
            else:
                sub = u"s={0}; t={1}; L={2} мм".format(
                    PartPreviewRenderer._fmt(s_mm),
                    PartPreviewRenderer._fmt(t_mm),
                    PartPreviewRenderer._fmt(length_val),
                )
            g.DrawString(sub, font_sub, brush_muted, Drawing.PointF(float(w) * 0.5, float(h) - 21.0), sf)
        finally:
            try:
                sf_right.Dispose()
            except Exception:
                pass