# -*- coding: utf-8 -*-
"""
Спільні фабрики та кастомні плоскі контроли WinForms для StandardParts_SC (v0.19.0):
згладжені картки (GraphicsPath + AntiAlias), векторні GDI+ іконки груп,
кастомні плоскі ComboBox (OwnerDraw), степери [-][val][+] з колесом миші,
перемикачі-тумблери (FlatToggleSwitch) та утиліти тем/форматування.
"""

import math
import clr

clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
import System
import System.Windows.Forms as WinForms
import System.Drawing as Drawing

try:
    import System.Drawing.Drawing2D as Drawing2D
except Exception:
    Drawing2D = None

from sp_lib.core import to_unicode
from sp_lib.preview import UITheme


# Колір м'яких інженерних попереджень (темно-бурштиновий)
WARN_COLOR = Drawing.Color.FromArgb(180, 95, 0)

# Службові імена дочірніх елементів картки (замість Python-атрибутів на .NET Panel)
_CARD_TITLE_NAME = u"_card_title_lbl"
_CARD_DIV_NAME = u"_card_div"


def _find_child_control(parent, name):
    """Знаходить дочірній контрол за .Name (сумісно з WinForms ControlCollection і mock-списками)."""
    if parent is None:
        return None
    ctrls = getattr(parent, "Controls", None)
    if ctrls is None:
        return None
    try:
        found = ctrls[name]
        if found is not None:
            return found
    except Exception:
        pass
    try:
        for ctrl in ctrls:
            if getattr(ctrl, "Name", None) == name:
                return ctrl
    except Exception:
        pass
    return None


class _PyEventSlot(object):
    """Легкий IronPython-сумісний слот подій із підтримкою += / -=."""

    def __init__(self):
        self._handlers = []

    def __iadd__(self, fn):
        if fn is not None and fn not in self._handlers:
            self._handlers.append(fn)
        return self

    def __isub__(self, fn):
        if fn in self._handlers:
            self._handlers.remove(fn)
        return self

    def fire(self, sender, args=None):
        for fn in list(self._handlers):
            fn(sender, args)


class FontPool(object):
    """Кешує та централізовано звільняє (Dispose) об'єкти GDI+ Drawing.Font форми."""

    def __init__(self):
        self._fonts = {}

    def get(self, family, size, style=None):
        key = (to_unicode(family), float(size), style)
        font = self._fonts.get(key)
        if font is None:
            if style is None:
                font = Drawing.Font(family, float(size))
            else:
                font = Drawing.Font(family, float(size), style)
            self._fonts[key] = font
        return font

    def dispose(self):
        for font in list(self._fonts.values()):
            try:
                font.Dispose()
            except Exception:
                pass
        self._fonts.clear()


def build_rounded_rect_path(x, y, w, h, radius):
    """Створює GraphicsPath із закругленими кутами (або None, якщо GDI+ GraphicsPath недоступний)."""
    if Drawing2D is None or not hasattr(Drawing2D, "GraphicsPath"):
        return None
    w = max(2.0, float(w))
    h = max(2.0, float(h))
    r = max(1.0, min(float(radius), 0.5 * min(w, h)))
    d = 2.0 * r
    gp = Drawing2D.GraphicsPath()
    gp.AddArc(float(x), float(y), d, d, 180.0, 90.0)
    gp.AddArc(float(x) + w - d, float(y), d, d, 270.0, 90.0)
    gp.AddArc(float(x) + w - d, float(y) + h - d, d, d, 0.0, 90.0)
    gp.AddArc(float(x), float(y) + h - d, d, d, 90.0, 90.0)
    gp.CloseFigure()
    return gp


def paint_card_border(sender, args):
    """Малює рамку навколо картки: згладжену 8 px у Modern UI або чітку прямокутну в Classic UI."""
    g = args.Graphics
    if getattr(UITheme, "UI_STYLE", "modern") == "classic":
        pen = Drawing.Pen(UITheme.CARD_BORDER, 1.0)
        try:
            g.DrawRectangle(pen, 0, 0, sender.Width - 1, sender.Height - 1)
        finally:
            pen.Dispose()
        return

    gp = build_rounded_rect_path(0.5, 0.5, sender.Width - 2.0, sender.Height - 2.0, 8.0)
    if gp is None:
        pen = Drawing.Pen(UITheme.CARD_BORDER, 1.0)
        try:
            g.DrawRectangle(pen, 0, 0, sender.Width - 1, sender.Height - 1)
        finally:
            pen.Dispose()
        return

    prev_sm = getattr(g, "SmoothingMode", None)
    pen = None
    sh_pen = None
    try:
        pen = Drawing.Pen(UITheme.CARD_BORDER, 1.0)
        sh_pen = Drawing.Pen(
            Drawing.Color.FromArgb(24, 0, 0, 0) if UITheme.CURRENT_THEME == "dark" else Drawing.Color.FromArgb(14, 15, 23, 42),
            1.0,
        )
        if Drawing2D is not None and hasattr(Drawing2D, "SmoothingMode"):
            g.SmoothingMode = Drawing2D.SmoothingMode.AntiAlias
        g.DrawLine(sh_pen, 8.0, float(sender.Height - 1), float(sender.Width - 8), float(sender.Height - 1))
        g.DrawPath(pen, gp)
    finally:
        if prev_sm is not None:
            try:
                g.SmoothingMode = prev_sm
            except Exception:
                pass
        for obj in (pen, sh_pen, gp):
            if obj is not None:
                try:
                    obj.Dispose()
                except Exception:
                    pass


def create_card(parent, x, y, w, h, title_text, font_pool=None):
    """Створює картку з заголовком та роздільною лінією (залишає SuspendLayout активним)."""
    pnl = WinForms.Panel()
    pnl.SuspendLayout()
    pnl.BackColor = UITheme.CARD_BG
    pnl.Location = Drawing.Point(x, y)
    pnl.Size = Drawing.Size(w, h)
    pnl.Paint += paint_card_border
    parent.Controls.Add(pnl)

    lbl_t = WinForms.Label()
    lbl_t.Name = _CARD_TITLE_NAME
    lbl_t.Text = to_unicode(title_text)
    lbl_t.Font = font_pool.get("Segoe UI", 8.5, Drawing.FontStyle.Bold) if font_pool is not None else Drawing.Font("Segoe UI", 8.5, Drawing.FontStyle.Bold)
    lbl_t.ForeColor = UITheme.TEXT_SECONDARY
    lbl_t.Location = Drawing.Point(14, 11)
    lbl_t.AutoSize = True
    pnl.Controls.Add(lbl_t)

    div = WinForms.Panel()
    div.Name = _CARD_DIV_NAME
    div.BackColor = UITheme.DIVIDER
    div.Location = Drawing.Point(14, 36)
    div.Size = Drawing.Size(w - 28, 1)
    pnl.Controls.Add(div)

    return pnl


def update_card_theme(pnl, inner_w=None):
    """Оновлює кольори картки та ширину роздільника при перемиканні теми або ресайзі."""
    if pnl is None:
        return
    pnl.BackColor = UITheme.CARD_BG
    lbl = _find_child_control(pnl, _CARD_TITLE_NAME)
    if lbl is not None:
        lbl.ForeColor = UITheme.TEXT_SECONDARY
    div = _find_child_control(pnl, _CARD_DIV_NAME)
    if div is not None:
        div.BackColor = UITheme.DIVIDER
        if inner_w is not None:
            div.Size = Drawing.Size(max(20, int(inner_w)), 1)
    pnl.Invalidate()


def _extract_color_rgb(color):
    """Безпечно витягує (R, G, B) з System.Drawing.Color або тестового mock-кольору."""
    if hasattr(color, "R") and hasattr(color, "G") and hasattr(color, "B"):
        return (int(color.R), int(color.G), int(color.B))
    if color == "white" or color == getattr(Drawing.Color, "White", None):
        return (255, 255, 255)
    if isinstance(color, tuple) and len(color) == 2 and color[0] == "argb":
        vals = color[1]
        if len(vals) >= 4:
            return (int(vals[1]), int(vals[2]), int(vals[3]))
        if len(vals) == 3:
            return (int(vals[0]), int(vals[1]), int(vals[2]))
    return (55, 95, 145)


def draw_group_icon(g, group_name, x, y, size, color):
    """Малює деталізовану двотонову векторну CAD-піктограму GDI+ для вкладки розділу каталогу."""
    grp = to_unicode(group_name)
    s = max(12.0, float(size))
    x0 = float(x)
    y0 = float(y)
    r_c, g_c, b_c = _extract_color_rgb(color)

    def _pt(nx, ny):
        return Drawing.PointF(x0 + float(nx) * s, y0 + float(ny) * s)

    def _pts(pairs):
        return System.Array[Drawing.PointF]([_pt(px, py) for px, py in pairs])

    pen = Drawing.Pen(color, max(1.25, s * 0.084))
    pen_thin = Drawing.Pen(color, max(0.95, s * 0.056))
    br_soft = Drawing.SolidBrush(Drawing.Color.FromArgb(46, r_c, g_c, b_c))
    br_strong = Drawing.SolidBrush(Drawing.Color.FromArgb(98, r_c, g_c, b_c))

    if Drawing2D is not None:
        if hasattr(Drawing2D, "LineJoin") and hasattr(Drawing2D.LineJoin, "Round"):
            pen.LineJoin = Drawing2D.LineJoin.Round
            pen_thin.LineJoin = Drawing2D.LineJoin.Round
        if hasattr(Drawing2D, "LineCap") and hasattr(Drawing2D.LineCap, "Round"):
            pen.StartCap = Drawing2D.LineCap.Round
            pen.EndCap = Drawing2D.LineCap.Round
            pen_thin.StartCap = Drawing2D.LineCap.Round
            pen_thin.EndCap = Drawing2D.LineCap.Round

    prev_sm = getattr(g, "SmoothingMode", None)
    try:
        if Drawing2D is not None and hasattr(Drawing2D, "SmoothingMode"):
            g.SmoothingMode = Drawing2D.SmoothingMode.AntiAlias

        if u"Кріплення" in grp:
            # Шестигранний болт у профіль: 3-гранна головка з фаскою, підголовок та різьбовий стрижень
            shank = _pts([
                (0.33, 0.34),
                (0.67, 0.34),
                (0.67, 0.84),
                (0.59, 0.92),
                (0.41, 0.92),
                (0.33, 0.84),
            ])
            g.FillPolygon(br_soft, shank)
            g.DrawPolygon(pen, shank)
            # Витки різьби + лінія фаски торця
            for ty in (0.49, 0.62, 0.75):
                g.DrawLine(pen_thin, x0 + 0.35 * s, y0 + (ty + 0.03) * s, x0 + 0.65 * s, y0 + (ty - 0.03) * s)
            g.DrawLine(pen_thin, x0 + 0.34 * s, y0 + 0.84 * s, x0 + 0.66 * s, y0 + 0.84 * s)

            head = _pts([
                (0.22, 0.08),
                (0.78, 0.08),
                (0.84, 0.14),
                (0.84, 0.33),
                (0.16, 0.33),
                (0.16, 0.14),
            ])
            g.FillPolygon(br_strong, head)
            g.DrawPolygon(pen, head)
            # Ребра граней шестигранника та опорна шайба-буртик
            g.DrawLine(pen_thin, x0 + 0.37 * s, y0 + 0.09 * s, x0 + 0.37 * s, y0 + 0.33 * s)
            g.DrawLine(pen_thin, x0 + 0.63 * s, y0 + 0.09 * s, x0 + 0.63 * s, y0 + 0.33 * s)
            g.DrawLine(pen, x0 + 0.11 * s, y0 + 0.34 * s, x0 + 0.89 * s, y0 + 0.34 * s)

        elif u"Трубопровод" in grp:
            # Крутовигнутий відвід 90° із двома приварними комірцями фланців
            acx, acy = 0.76, 0.76
            r_out, r_in, r_mid = 0.58, 0.26, 0.42
            outer_pts = []
            inner_pts = []
            mid_pts = []
            n_seg = 10
            for i in range(n_seg + 1):
                ang = math.radians(180.0 + (90.0 * i) / float(n_seg))
                ca, sa = math.cos(ang), math.sin(ang)
                outer_pts.append((acx + r_out * ca, acy + r_out * sa))
                inner_pts.append((acx + r_in * ca, acy + r_in * sa))
                if 1 <= i <= n_seg - 1:
                    mid_pts.append((acx + r_mid * ca, acy + r_mid * sa))

            elbow_poly = _pts(outer_pts + list(reversed(inner_pts)))
            g.FillPolygon(br_soft, elbow_poly)
            g.DrawLines(pen, _pts(outer_pts))
            g.DrawLines(pen, _pts(inner_pts))
            if len(mid_pts) >= 2:
                g.DrawLines(pen_thin, _pts(mid_pts))

            fl_bot = _pts([(0.10, 0.76), (0.58, 0.76), (0.58, 0.89), (0.10, 0.89)])
            fl_rgt = _pts([(0.76, 0.10), (0.89, 0.10), (0.89, 0.58), (0.76, 0.58)])
            g.FillPolygon(br_strong, fl_bot)
            g.DrawPolygon(pen, fl_bot)
            g.FillPolygon(br_strong, fl_rgt)
            g.DrawPolygon(pen, fl_rgt)

        elif u"Металопрокат" in grp:
            # Ізометричний 3D-профіль двотаврової балки (екструзія в глибину + товстостінний переріз I)
            dx, dy = 0.26, -0.18
            top_face = _pts([
                (0.08, 0.26),
                (0.08 + dx, 0.26 + dy),
                (0.64 + dx, 0.26 + dy),
                (0.64, 0.26),
            ])
            top_edge = _pts([
                (0.64, 0.26),
                (0.64 + dx, 0.26 + dy),
                (0.64 + dx, 0.39 + dy),
                (0.64, 0.39),
            ])
            web_depth = _pts([
                (0.44, 0.39),
                (0.44 + dx, 0.39 + dy),
                (0.44 + dx, 0.79 + dy),
                (0.44, 0.79),
            ])
            bot_shelf = _pts([
                (0.44, 0.79),
                (0.44 + dx, 0.79 + dy),
                (0.64 + dx, 0.79 + dy),
                (0.64 + dx, 0.92 + dy),
                (0.64, 0.92),
                (0.64, 0.79),
            ])
            for depth_poly in (web_depth, bot_shelf, top_face, top_edge):
                g.FillPolygon(br_soft, depth_poly)
            g.DrawLines(pen_thin, _pts([(0.08, 0.26), (0.08 + dx, 0.26 + dy), (0.64 + dx, 0.26 + dy), (0.64 + dx, 0.39 + dy), (0.64, 0.39)]))
            g.DrawLine(pen_thin, x0 + 0.64 * s, y0 + 0.26 * s, x0 + (0.64 + dx) * s, y0 + (0.26 + dy) * s)
            g.DrawLine(pen_thin, x0 + (0.44 + dx) * s, y0 + (0.39 + dy) * s, x0 + (0.64 + dx) * s, y0 + (0.39 + dy) * s)
            g.DrawLine(pen_thin, x0 + (0.44 + dx) * s, y0 + (0.39 + dy) * s, x0 + (0.44 + dx) * s, y0 + (0.79 + dy) * s)
            g.DrawLine(pen_thin, x0 + 0.44 * s, y0 + 0.79 * s, x0 + (0.44 + dx) * s, y0 + (0.79 + dy) * s)
            g.DrawLine(pen_thin, x0 + 0.64 * s, y0 + 0.79 * s, x0 + (0.64 + dx) * s, y0 + (0.79 + dy) * s)
            g.DrawLines(pen_thin, _pts([(0.44 + dx, 0.79 + dy), (0.64 + dx, 0.79 + dy), (0.64 + dx, 0.92 + dy), (0.64, 0.92)]))

            front_i = _pts([
                (0.08, 0.26), (0.64, 0.26), (0.64, 0.39),
                (0.44, 0.39), (0.44, 0.79),
                (0.64, 0.79), (0.64, 0.92), (0.08, 0.92), (0.08, 0.79),
                (0.28, 0.79), (0.28, 0.39),
                (0.08, 0.39),
            ])
            g.FillPolygon(br_strong, front_i)
            g.DrawPolygon(pen, front_i)

        else:
            # Вертикальний ємнісний апарат: еліптичні днища, люк, фланцевий штуцер та опорні лапи
            vcx, rx = 0.40, 0.24
            y_t, y_b, ry_h = 0.25, 0.69, 0.15
            ves_pts = []
            n_h = 8
            for i in range(n_h + 1):
                ang = math.radians(180.0 - (180.0 * i) / float(n_h))
                ves_pts.append((vcx + rx * math.cos(ang), y_t - ry_h * math.sin(ang)))
            for i in range(n_h + 1):
                ang = math.radians((180.0 * i) / float(n_h))
                ves_pts.append((vcx + rx * math.cos(ang), y_b + ry_h * math.sin(ang)))

            ves_poly = _pts(ves_pts)
            g.FillPolygon(br_soft, ves_poly)
            g.DrawPolygon(pen, ves_poly)
            # Шви днищ і центральний люк-лаз
            g.DrawLine(pen_thin, x0 + (vcx - rx + 0.02) * s, y0 + y_t * s, x0 + (vcx + rx - 0.02) * s, y0 + y_t * s)
            g.DrawLine(pen_thin, x0 + (vcx - rx + 0.02) * s, y0 + y_b * s, x0 + (vcx + rx - 0.02) * s, y0 + y_b * s)
            g.FillEllipse(br_strong, x0 + 0.31 * s, y0 + 0.38 * s, 0.18 * s, 0.18 * s)
            g.DrawEllipse(pen_thin, x0 + 0.31 * s, y0 + 0.38 * s, 0.18 * s, 0.18 * s)

            # Бічний штуцер із фланцем
            noz_neck = _pts([(0.64, 0.41), (0.81, 0.41), (0.81, 0.53), (0.64, 0.53)])
            noz_fl = _pts([(0.81, 0.34), (0.90, 0.34), (0.90, 0.60), (0.81, 0.60)])
            g.FillPolygon(br_soft, noz_neck)
            g.DrawLine(pen, x0 + 0.64 * s, y0 + 0.41 * s, x0 + 0.81 * s, y0 + 0.41 * s)
            g.DrawLine(pen, x0 + 0.64 * s, y0 + 0.53 * s, x0 + 0.81 * s, y0 + 0.53 * s)
            g.FillPolygon(br_strong, noz_fl)
            g.DrawPolygon(pen, noz_fl)

            # Дві опорні стійки з підп'ятниками
            g.DrawLine(pen, x0 + 0.26 * s, y0 + 0.80 * s, x0 + 0.21 * s, y0 + 0.93 * s)
            g.DrawLine(pen, x0 + 0.15 * s, y0 + 0.93 * s, x0 + 0.28 * s, y0 + 0.93 * s)
            g.DrawLine(pen, x0 + 0.54 * s, y0 + 0.80 * s, x0 + 0.59 * s, y0 + 0.93 * s)
            g.DrawLine(pen, x0 + 0.52 * s, y0 + 0.93 * s, x0 + 0.65 * s, y0 + 0.93 * s)
    finally:
        if prev_sm is not None:
            try:
                g.SmoothingMode = prev_sm
            except Exception:
                pass
        pen.Dispose()
        pen_thin.Dispose()
        br_soft.Dispose()
        br_strong.Dispose()


def style_secondary_btn(btn):
    """Стиль другорядної кнопки (Закрити, Скинути, Таблиця)."""
    btn.FlatStyle = WinForms.FlatStyle.Flat
    btn.BackColor = UITheme.BTN_SEC_BG
    btn.ForeColor = UITheme.TEXT_PRIMARY
    btn.FlatAppearance.BorderColor = UITheme.BTN_SEC_BORDER
    btn.FlatAppearance.BorderSize = 1
    btn.FlatAppearance.MouseOverBackColor = UITheme.BTN_SEC_HOVER
    btn.Padding = WinForms.Padding(0)
    btn.TextAlign = Drawing.ContentAlignment.MiddleCenter
    btn.Cursor = WinForms.Cursors.Hand


def style_header_btn(btn, font_pool=None):
    """Стиль темної кнопки у верхній шапці вікна."""
    btn.FlatStyle = WinForms.FlatStyle.Flat
    btn.BackColor = UITheme.BG_HEADER_BTN
    btn.ForeColor = Drawing.Color.White
    btn.FlatAppearance.BorderColor = UITheme.BORDER_HEADER_BTN
    btn.FlatAppearance.BorderSize = 1
    btn.FlatAppearance.MouseOverBackColor = UITheme.BG_HEADER_BTN_HOVER
    btn.Padding = WinForms.Padding(0)
    btn.TextAlign = Drawing.ContentAlignment.MiddleCenter
    btn.Cursor = WinForms.Cursors.Hand
    btn.Font = font_pool.get("Segoe UI", 8.5) if font_pool is not None else Drawing.Font("Segoe UI", 8.5)


def style_toggle_pair(btn_a, btn_b, second_active, font_normal, font_bold):
    """Оновлює активний/неактивний стан пари сегментних кнопок."""
    pairs = [(btn_a, not second_active), (btn_b, second_active)]
    for btn, active in pairs:
        btn.Padding = WinForms.Padding(0)
        btn.TextAlign = Drawing.ContentAlignment.MiddleCenter
        if active:
            btn.BackColor = UITheme.ACCENT
            btn.ForeColor = Drawing.Color.White
            btn.Font = font_bold
            btn.FlatAppearance.BorderColor = UITheme.ACCENT
            btn.FlatAppearance.MouseOverBackColor = UITheme.ACCENT_HOVER
        else:
            btn.BackColor = UITheme.BTN_SEC_BG
            btn.ForeColor = UITheme.TEXT_PRIMARY
            btn.Font = font_normal
            btn.FlatAppearance.BorderColor = UITheme.BTN_SEC_BORDER
            btn.FlatAppearance.MouseOverBackColor = UITheme.BTN_SEC_HOVER


def _on_flat_combo_draw_item(sender, args):
    """Owner-drawn малювання елементів плоского ComboBox із підсвіткою."""
    idx = args.Index
    g = args.Graphics
    bounds = args.Bounds
    if idx < 0 or idx >= sender.Items.Count:
        empty_br = Drawing.SolidBrush(UITheme.INPUT_BG)
        try:
            g.FillRectangle(empty_br, bounds)
        finally:
            empty_br.Dispose()
        return
    state = getattr(args, "State", 0)
    selected_flag = getattr(WinForms, "DrawItemState", None)
    is_sel = False
    is_edit = False
    if selected_flag is not None:
        if hasattr(selected_flag, "Selected"):
            is_sel = bool(int(state) & int(selected_flag.Selected))
        if hasattr(selected_flag, "ComboBoxEdit"):
            is_edit = bool(int(state) & int(selected_flag.ComboBoxEdit))

    if is_edit:
        bg_col = UITheme.INPUT_BG
        fg_col = UITheme.TEXT_PRIMARY if getattr(sender, "Enabled", True) else UITheme.TEXT_SECONDARY
    else:
        bg_col = UITheme.ACCENT_SOFT if is_sel else UITheme.INPUT_BG
        fg_col = UITheme.ACCENT if is_sel else UITheme.TEXT_PRIMARY

    bg_brush = Drawing.SolidBrush(bg_col)
    fg_brush = Drawing.SolidBrush(fg_col)
    sf = Drawing.StringFormat()
    sf.Alignment = Drawing.StringAlignment.Near
    sf.LineAlignment = Drawing.StringAlignment.Center
    if hasattr(Drawing, "StringFormatFlags") and hasattr(Drawing.StringFormatFlags, "NoWrap"):
        sf.FormatFlags = sf.FormatFlags | Drawing.StringFormatFlags.NoWrap
    if hasattr(Drawing, "StringTrimming") and hasattr(Drawing.StringTrimming, "EllipsisCharacter"):
        sf.Trimming = Drawing.StringTrimming.EllipsisCharacter
    try:
        g.FillRectangle(bg_brush, bounds)
        txt = to_unicode(sender.Items[idx])
        rect = Drawing.RectangleF(float(bounds.X) + 6.0, float(bounds.Y), max(10.0, float(bounds.Width) - 10.0), float(bounds.Height))
        g.DrawString(txt, sender.Font, fg_brush, rect, sf)
    finally:
        bg_brush.Dispose()
        fg_brush.Dispose()
        sf.Dispose()


def _paint_parent_combo_borders(sender, args):
    """Малює чіткі 1px контури навколо видимих плоских ComboBox усередині контейнера."""
    if getattr(UITheme, "UI_STYLE", "modern") == "classic":
        return
    ctrls = getattr(sender, "Controls", None)
    if ctrls is None:
        return
    g = args.Graphics
    for ctrl in ctrls:
        if not isinstance(ctrl, WinForms.ComboBox):
            continue
        if not getattr(ctrl, "Visible", True):
            continue
        if getattr(ctrl, "FlatStyle", None) != WinForms.FlatStyle.Flat:
            continue
        if not getattr(ctrl, "Enabled", True):
            col = UITheme.DIVIDER
        elif getattr(ctrl, "Focused", False):
            col = UITheme.ACCENT
        else:
            col = UITheme.INPUT_BORDER
        pen = Drawing.Pen(col, 1.0)
        try:
            g.DrawRectangle(pen, ctrl.Left - 1, ctrl.Top - 1, ctrl.Width + 1, ctrl.Height + 1)
        finally:
            pen.Dispose()


def _attach_combo_parent_border(cb):
    """Підписує батьківський контейнер ComboBox на малювання його 1px контуру."""
    parent = getattr(cb, "Parent", None)
    if parent is None or not hasattr(parent, "Paint"):
        return
    try:
        parent.Paint -= _paint_parent_combo_borders
    except Exception:
        pass
    parent.Paint += _paint_parent_combo_borders
    try:
        parent.Invalidate()
    except Exception:
        pass


def _on_combo_parent_changed(sender, args):
    _attach_combo_parent_border(sender)


def _invalidate_combo_parent(sender, args):
    parent = getattr(sender, "Parent", None)
    if parent is not None and hasattr(parent, "Invalidate"):
        try:
            parent.Invalidate()
        except Exception:
            pass


def style_flat_combo(cb):
    """Застосовує плоский owner-drawn стиль до ComboBox у Modern UI (або системний у Classic)."""
    if getattr(UITheme, "UI_STYLE", "modern") == "classic":
        cb.FlatStyle = WinForms.FlatStyle.System
        cb.BackColor = Drawing.Color.White
        cb.ForeColor = UITheme.TEXT_PRIMARY
        return

    cb.FlatStyle = WinForms.FlatStyle.Flat
    cb.BackColor = UITheme.INPUT_BG
    cb.ForeColor = UITheme.TEXT_PRIMARY
    if hasattr(WinForms, "DrawMode") and hasattr(WinForms.DrawMode, "OwnerDrawFixed"):
        cb.DrawMode = WinForms.DrawMode.OwnerDrawFixed
        dpi_y = 1.0
        if hasattr(cb, "CreateGraphics"):
            try:
                gr = cb.CreateGraphics()
                try:
                    dpi_y = max(1.0, float(getattr(gr, "DpiY", 96.0)) / 96.0)
                finally:
                    gr.Dispose()
            except Exception:
                dpi_y = 1.0
        cb.ItemHeight = max(int(round(20.0 * dpi_y)), int(getattr(cb, "ItemHeight", 20)))
        try:
            cb.DrawItem -= _on_flat_combo_draw_item
        except Exception:
            pass
        cb.DrawItem += _on_flat_combo_draw_item

    if hasattr(cb, "ParentChanged"):
        try:
            cb.ParentChanged -= _on_combo_parent_changed
        except Exception:
            pass
        cb.ParentChanged += _on_combo_parent_changed
    if hasattr(cb, "Enter"):
        try:
            cb.Enter -= _invalidate_combo_parent
        except Exception:
            pass
        cb.Enter += _invalidate_combo_parent
    if hasattr(cb, "Leave"):
        try:
            cb.Leave -= _invalidate_combo_parent
        except Exception:
            pass
        cb.Leave += _invalidate_combo_parent
    if hasattr(cb, "VisibleChanged"):
        try:
            cb.VisibleChanged -= _invalidate_combo_parent
        except Exception:
            pass
        cb.VisibleChanged += _invalidate_combo_parent
    if hasattr(cb, "LocationChanged"):
        try:
            cb.LocationChanged -= _invalidate_combo_parent
        except Exception:
            pass
        cb.LocationChanged += _invalidate_combo_parent
    if hasattr(cb, "SizeChanged"):
        try:
            cb.SizeChanged -= _invalidate_combo_parent
        except Exception:
            pass
        cb.SizeChanged += _invalidate_combo_parent
    if hasattr(cb, "EnabledChanged"):
        try:
            cb.EnabledChanged -= _invalidate_combo_parent
        except Exception:
            pass
        cb.EnabledChanged += _invalidate_combo_parent
    _attach_combo_parent_border(cb)


def apply_combo_theme(cb):
    """Оновлює кольори ComboBox при перемиканні теми."""
    if cb is None:
        return
    if getattr(UITheme, "UI_STYLE", "modern") == "classic":
        cb.BackColor = Drawing.Color.White
        cb.ForeColor = UITheme.TEXT_PRIMARY
    else:
        cb.BackColor = UITheme.INPUT_BG
        cb.ForeColor = UITheme.TEXT_PRIMARY
    cb.Invalidate()
    parent = getattr(cb, "Parent", None)
    if parent is not None and hasattr(parent, "Invalidate"):
        try:
            parent.Invalidate()
        except Exception:
            pass


def add_combo_row_pair(parent, label_text, y_pos, cb_x=128, cb_w=374):
    """Додає рядок із підписом (AutoSize) та випадаючим списком ComboBox."""
    lbl = WinForms.Label()
    lbl.Text = to_unicode(label_text)
    lbl.ForeColor = UITheme.TEXT_PRIMARY
    lbl.Location = Drawing.Point(14, y_pos + 3)
    lbl.AutoSize = True
    parent.Controls.Add(lbl)

    cb = WinForms.ComboBox()
    cb.DropDownStyle = WinForms.ComboBoxStyle.DropDownList
    cb.Location = Drawing.Point(cb_x, y_pos)
    cb.Size = Drawing.Size(cb_w, 24)
    style_flat_combo(cb)
    parent.Controls.Add(cb)
    _attach_combo_parent_border(cb)
    return (lbl, cb)


def add_combo_row(parent, label_text, y_pos, cb_x=128, cb_w=374):
    """Скорочений варіант add_combo_row_pair, що повертає лише ComboBox."""
    _, cb = add_combo_row_pair(parent, label_text, y_pos, cb_x=cb_x, cb_w=cb_w)
    return cb


class FlatStepper(object):
    """
    Сучасний плоский числовий степер [-][ значення ][+] із підтримкою колеса миші,
    повністю сумісний за API з WinForms.NumericUpDown (.Value, .Minimum, .Maximum, .ValueChanged).
    """

    def __init__(self, parent, x, y, w, min_v, max_v, decimals=1, inc=1.0, font_pool=None):
        self._min = float(min_v)
        self._max = float(max_v)
        self._decimals = int(decimals)
        self._inc = float(inc)
        self._value = self._clamp(float(min_v))
        self._internal = False
        self._hovered = False
        self._hl_cb = None
        self._repeat_timer = None
        self._repeat_dir = 0
        self._enabled = True
        self._in_relayout = False
        self.ValueChanged = _PyEventSlot()
        self.btn_minus = None
        self.btn_plus = None
        self.txt = None

        self.panel = WinForms.Panel()
        self.panel.SuspendLayout()
        self.panel.Location = Drawing.Point(int(x), int(y))
        self.panel.Size = Drawing.Size(int(w), 24)
        self.panel.BackColor = UITheme.INPUT_BG
        self.panel.Paint += self._on_paint

        btn_w = min(26, max(18, int(w // 4)))
        font_txt = font_pool.get("Segoe UI", 8.8) if font_pool is not None else Drawing.Font("Segoe UI", 8.8)
        font_btn = font_pool.get("Segoe UI", 9.0, Drawing.FontStyle.Bold) if font_pool is not None else Drawing.Font("Segoe UI", 9.0, Drawing.FontStyle.Bold)

        self.btn_minus = WinForms.Button()
        self.btn_minus.Text = u"−"
        self.btn_minus.Font = font_btn
        self.btn_minus.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_minus.FlatAppearance.BorderSize = 0
        self.btn_minus.Padding = WinForms.Padding(0)
        self.btn_minus.TextAlign = Drawing.ContentAlignment.MiddleCenter
        self.btn_minus.Cursor = WinForms.Cursors.Hand
        self.btn_minus.Location = Drawing.Point(1, 1)
        self.btn_minus.Size = Drawing.Size(btn_w, 22)
        if hasattr(self.btn_minus, "MouseDown"):
            self.btn_minus.MouseDown += lambda s, a: self._on_btn_mousedown(-1, a)
            if hasattr(self.btn_minus, "MouseUp"):
                self.btn_minus.MouseUp += self._on_btn_stop_repeat
        else:
            self.btn_minus.Click += self._on_minus
        self.panel.Controls.Add(self.btn_minus)

        self.btn_plus = WinForms.Button()
        self.btn_plus.Text = u"+"
        self.btn_plus.Font = font_btn
        self.btn_plus.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_plus.FlatAppearance.BorderSize = 0
        self.btn_plus.Padding = WinForms.Padding(0)
        self.btn_plus.TextAlign = Drawing.ContentAlignment.MiddleCenter
        self.btn_plus.Cursor = WinForms.Cursors.Hand
        self.btn_plus.Location = Drawing.Point(max(btn_w + 8, int(w) - btn_w - 1), 1)
        self.btn_plus.Size = Drawing.Size(btn_w, 22)
        if hasattr(self.btn_plus, "MouseDown"):
            self.btn_plus.MouseDown += lambda s, a: self._on_btn_mousedown(1, a)
            if hasattr(self.btn_plus, "MouseUp"):
                self.btn_plus.MouseUp += self._on_btn_stop_repeat
        else:
            self.btn_plus.Click += self._on_plus
        self.panel.Controls.Add(self.btn_plus)

        self.txt = WinForms.TextBox()
        self.txt.BorderStyle = getattr(WinForms.BorderStyle, "None")
        self.txt.Font = font_txt
        if hasattr(WinForms, "HorizontalAlignment") and hasattr(WinForms.HorizontalAlignment, "Center"):
            self.txt.TextAlign = WinForms.HorizontalAlignment.Center
        self.txt.Location = Drawing.Point(btn_w + 2, 4)
        self.txt.Size = Drawing.Size(max(18, int(w) - 2 * btn_w - 4), 16)
        self.txt.Text = self._fmt_val(self._value)
        self.txt.Leave += self._on_txt_commit
        self.txt.KeyDown += self._on_txt_keydown
        self.txt.Enter += self._on_enter_hl
        self.panel.Controls.Add(self.txt)
        self._relayout_children(int(w), 24)
        self.panel.ResumeLayout(False)
        if hasattr(self.panel, "Resize"):
            self.panel.Resize += self._on_panel_resize
        parent.Controls.Add(self.panel)

        for ctrl in (self.panel, self.btn_minus, self.btn_plus, self.txt):
            if hasattr(ctrl, "MouseWheel"):
                ctrl.MouseWheel += self._on_mouse_wheel
            if hasattr(ctrl, "MouseEnter"):
                ctrl.MouseEnter += self._on_enter_hl
            if hasattr(ctrl, "MouseLeave"):
                ctrl.MouseLeave += self._on_leave_hl

        self.apply_theme()

    def _clamp(self, val):
        v = max(self._min, min(self._max, float(val)))
        return round(v, self._decimals)

    def _fmt_val(self, val):
        if self._decimals <= 0:
            return u"{0}".format(int(round(val)))
        fmt = u"{0:." + to_unicode(self._decimals) + u"f}"
        return fmt.format(float(val))

    def _on_paint(self, sender, args):
        if self.btn_minus is not None and self.btn_plus is not None:
            sw = int(getattr(sender, "Width", 0))
            sh = int(getattr(sender, "Height", 0))
            if sw > 20 and sh > 10:
                bm_l = int(getattr(self.btn_minus, "Left", 1))
                bp_r = int(getattr(self.btn_plus, "Right", sw - 1))
                if bm_l != 1 or bp_r != sw - 1:
                    self._relayout_children(sw, sh)
        col = UITheme.ACCENT if self._hovered else UITheme.INPUT_BORDER
        pen = Drawing.Pen(col, 1.0)
        div_pen = Drawing.Pen(UITheme.DIVIDER, 1.0)
        try:
            args.Graphics.DrawRectangle(pen, 0, 0, sender.Width - 1, sender.Height - 1)
            if self.btn_minus is not None and self.btn_plus is not None:
                bm_r = getattr(self.btn_minus, "Right", None)
                if bm_r is None:
                    bm_loc = self.btn_minus.Location
                    bm_sz = self.btn_minus.Size
                    bm_r = (bm_loc.X if hasattr(bm_loc, "X") else bm_loc[0]) + (bm_sz.Width if hasattr(bm_sz, "Width") else bm_sz[0])
                bp_l = getattr(self.btn_plus, "Left", None)
                if bp_l is None:
                    bp_loc = self.btn_plus.Location
                    bp_l = bp_loc.X if hasattr(bp_loc, "X") else bp_loc[0]
                args.Graphics.DrawLine(div_pen, bm_r, 1, bm_r, sender.Height - 2)
                args.Graphics.DrawLine(div_pen, bp_l - 1, 1, bp_l - 1, sender.Height - 2)
        finally:
            pen.Dispose()
            div_pen.Dispose()

    def _on_minus(self, sender, args):
        self.Value = self._value - self._inc

    def _on_plus(self, sender, args):
        self.Value = self._value + self._inc

    def _on_btn_mousedown(self, direction, args):
        left_btn = getattr(getattr(WinForms, "MouseButtons", None), "Left", None)
        btn = getattr(args, "Button", None)
        if left_btn is not None and btn is not None and btn != left_btn:
            return
        self._start_repeat(direction)

    def _on_btn_stop_repeat(self, sender, args):
        self._stop_repeat()

    def _start_repeat(self, direction):
        if not self.Enabled:
            return
        self._stop_repeat()
        self._repeat_dir = int(direction)
        self.Value = self._value + float(self._repeat_dir) * self._inc
        if self._repeat_timer is None:
            self._repeat_timer = WinForms.Timer()
            self._repeat_timer.Tick += self._on_repeat_tick
        self._repeat_timer.Interval = 360
        self._repeat_timer.Start()

    def _on_repeat_tick(self, sender, args):
        if (not self.Enabled) or self._repeat_dir == 0:
            self._stop_repeat()
            return
        if (self._repeat_dir < 0 and self._value <= self._min + 1e-9) or (self._repeat_dir > 0 and self._value >= self._max - 1e-9):
            self._stop_repeat()
            return
        if self._repeat_timer is not None:
            self._repeat_timer.Interval = 65
        self.Value = self._value + float(self._repeat_dir) * self._inc
        if (self._repeat_dir < 0 and self._value <= self._min + 1e-9) or (self._repeat_dir > 0 and self._value >= self._max - 1e-9):
            self._stop_repeat()

    def _stop_repeat(self):
        self._repeat_dir = 0
        if self._repeat_timer is not None:
            try:
                self._repeat_timer.Stop()
            except Exception:
                pass

    def dispose(self):
        self._stop_repeat()
        if self._repeat_timer is not None:
            try:
                self._repeat_timer.Dispose()
            except Exception:
                pass
            self._repeat_timer = None

    def _on_mouse_wheel(self, sender, args):
        if not self.Enabled:
            return
        delta = getattr(args, "Delta", 0)
        if delta > 0:
            self.Value = self._value + self._inc
        elif delta < 0:
            self.Value = self._value - self._inc

    def _on_txt_commit(self, sender, args):
        if self.Enabled:
            self._commit_text()
        self._on_leave_hl(sender, args)

    def _on_txt_keydown(self, sender, args):
        if not self.Enabled:
            return
        k = getattr(args, "KeyCode", None)
        if k == WinForms.Keys.Up:
            self.Value = self._value + self._inc
            args.Handled = True
        elif k == WinForms.Keys.Down:
            self.Value = self._value - self._inc
            args.Handled = True
        elif k == WinForms.Keys.Enter:
            self._commit_text()

    def _commit_text(self):
        if not self.Enabled:
            return
        raw = to_unicode(self.txt.Text).strip().replace(u",", u".")
        try:
            parsed = float(raw)
        except Exception:
            self.txt.Text = self._fmt_val(self._value)
            return
        self.Value = parsed

    def commit(self):
        """Публічна фіксація ручного введення (наприклад, перед побудовою по Enter)."""
        self._commit_text()

    def _on_enter_hl(self, sender, args):
        self._hovered = True
        self.panel.Invalidate()
        if self._hl_cb is not None:
            self._hl_cb(True)

    def _on_leave_hl(self, sender, args):
        self._hovered = False
        self._stop_repeat()
        self.panel.Invalidate()
        if self._hl_cb is not None:
            self._hl_cb(False)

    def bind_highlight(self, cb):
        self._hl_cb = cb

    def apply_theme(self):
        bg_col = UITheme.INPUT_BG if self._enabled else UITheme.SURFACE_ALT
        self.panel.BackColor = bg_col
        self.txt.BackColor = bg_col
        self.txt.ForeColor = UITheme.TEXT_PRIMARY if self._enabled else UITheme.TEXT_SECONDARY
        for btn in (self.btn_minus, self.btn_plus):
            btn.BackColor = UITheme.BTN_SEC_BG
            btn.ForeColor = UITheme.TEXT_PRIMARY if self._enabled else UITheme.TEXT_SECONDARY
            btn.FlatAppearance.MouseOverBackColor = UITheme.BTN_SEC_HOVER
        self.panel.Invalidate()

    @property
    def Value(self):
        return self._value

    @Value.setter
    def Value(self, val):
        clamped = self._clamp(float(val))
        changed = abs(clamped - self._value) > 1e-9
        self._value = clamped
        self.txt.Text = self._fmt_val(clamped)
        if changed and (not self._internal):
            self.ValueChanged.fire(self, None)

    @property
    def Minimum(self):
        return self._min

    @Minimum.setter
    def Minimum(self, val):
        self._min = float(val)

    @property
    def Maximum(self):
        return self._max

    @Maximum.setter
    def Maximum(self, val):
        self._max = float(val)

    @property
    def DecimalPlaces(self):
        return self._decimals

    @DecimalPlaces.setter
    def DecimalPlaces(self, val):
        self._decimals = int(val)
        self.txt.Text = self._fmt_val(self._value)

    @property
    def Increment(self):
        return self._inc

    @Increment.setter
    def Increment(self, val):
        self._inc = float(val)

    @property
    def Visible(self):
        return self.panel.Visible

    @Visible.setter
    def Visible(self, val):
        self.panel.Visible = bool(val)

    @property
    def Enabled(self):
        return self._enabled

    @Enabled.setter
    def Enabled(self, val):
        en = bool(val)
        self._enabled = en
        if not en:
            self._stop_repeat()
        self.btn_minus.Enabled = en
        self.btn_plus.Enabled = en
        if hasattr(self.txt, "ReadOnly"):
            self.txt.ReadOnly = (not en)
        if hasattr(self.txt, "TabStop"):
            self.txt.TabStop = en
        self.apply_theme()

    @property
    def Location(self):
        return self.panel.Location

    @Location.setter
    def Location(self, pt):
        self.panel.Location = pt

    @property
    def Size(self):
        return self.panel.Size

    def _relayout_children(self, w, h):
        if self._in_relayout or self.btn_minus is None or self.btn_plus is None or self.txt is None:
            return
        self._in_relayout = True
        try:
            iw = int(w)
            ih = int(h)
            bh = max(18, ih - 2)
            btn_w = min(max(22, bh), max(18, int(iw // 4)))
            self.btn_minus.Location = Drawing.Point(1, 1)
            self.btn_minus.Size = Drawing.Size(btn_w, bh)
            self.btn_plus.Location = Drawing.Point(max(btn_w + 8, iw - btn_w - 1), 1)
            self.btn_plus.Size = Drawing.Size(btn_w, bh)
            pref_h = int(getattr(self.txt, "PreferredHeight", 16))
            th = min(max(14, bh - 2), max(14, pref_h))
            self.txt.Location = Drawing.Point(btn_w + 2, max(2, (ih - th) // 2))
            self.txt.Size = Drawing.Size(max(18, iw - 2 * btn_w - 4), th)
        finally:
            self._in_relayout = False

    def _on_panel_resize(self, sender, args):
        sz = self.panel.Size
        w = int(sz.Width) if hasattr(sz, "Width") else int(sz[0])
        h = int(sz.Height) if hasattr(sz, "Height") else int(sz[1])
        self._relayout_children(w, h)

    def relayout(self):
        """Примусово вирівнює [-][val][+] після AutoScaleMode.Dpi / PerformLayout."""
        self._on_panel_resize(self.panel, None)

    @Size.setter
    def Size(self, sz):
        self.panel.Size = sz
        if hasattr(sz, "Width"):
            w = int(sz.Width)
            h = int(sz.Height)
        else:
            w = int(sz[0])
            h = int(sz[1])
        self._relayout_children(w, h)

    @property
    def Width(self):
        return self.panel.Width

    @property
    def Height(self):
        return self.panel.Height

    @property
    def Tag(self):
        return self.panel.Tag

    @Tag.setter
    def Tag(self, val):
        self.panel.Tag = val

    def Invalidate(self):
        self.panel.Invalidate()

    def BringToFront(self):
        self.panel.BringToFront()

    def Focus(self):
        return self.txt.Focus()


class FlatToggleSwitch(object):
    """Сучасний перемикач-тумблер (Toggle Switch) на GDI+ із WinForms.CheckBox-сумісним API."""

    def __init__(self, parent, text, x, y, checked=False, font_pool=None, bold=False):
        self._checked = bool(checked)
        self._text = to_unicode(text)
        self.CheckedChanged = _PyEventSlot()

        style = Drawing.FontStyle.Bold if bold else None
        self._font = font_pool.get("Segoe UI", 8.8, style) if font_pool is not None else (
            Drawing.Font("Segoe UI", 8.8, Drawing.FontStyle.Bold) if bold else Drawing.Font("Segoe UI", 8.8)
        )

        self.panel = WinForms.Panel()
        self.panel.Location = Drawing.Point(int(x), int(y))
        self.panel.Size = Drawing.Size(max(44, int(round(len(self._text) * 7.0 + 48))), 22)
        self.panel.BackColor = UITheme.CARD_BG
        self.panel.Cursor = WinForms.Cursors.Hand
        self.panel.Paint += self._on_paint
        self.panel.Click += self._on_click
        parent.Controls.Add(self.panel)
        self._last_measured_key = None

    def _resize_to_text(self):
        sz = getattr(self.panel, "Size", None)
        cur_h = 22
        if sz is not None:
            raw_h = int(sz.Height) if hasattr(sz, "Height") else int(sz[1])
            if raw_h >= 18:
                cur_h = raw_h
        if not getattr(self.panel, "IsHandleCreated", False):
            # До PerformLayout() тримаємо чистий 96-DPI логічний розмір без CreateGraphics(), щоб AutoScaleMode.Dpi масштабував 1 раз
            est_w = max(44, int(round(len(self._text) * 7.0 + 48)))
            self.panel.Size = Drawing.Size(est_w, 22)
            self._last_measured_key = None
            return
        cur_scale = max(1.0, float(cur_h) / 22.0)
        raw_tw = float(WinForms.TextRenderer.MeasureText(self._text, self._font).Width)
        tw_pill = round(16.0 * cur_scale * 1.85)
        self.panel.Size = Drawing.Size(
            max(int(round(44.0 * cur_scale)), int(round(raw_tw + tw_pill + 12.0 * cur_scale))),
            cur_h,
        )
        self._last_measured_key = (self._text, cur_h)

    def _on_click(self, sender, args):
        if not self.Enabled:
            return
        self.Checked = not self._checked

    def _on_paint(self, sender, args):
        g = args.Graphics
        dpi = max(1.0, float(getattr(g, "DpiY", 96.0)) / 96.0)
        cur_key = (self._text, int(sender.Height))
        if self._last_measured_key != cur_key:
            try:
                raw_tw = float(WinForms.TextRenderer.MeasureText(g, self._text, self._font).Width)
                tw_pill_m = round(16.0 * dpi * 1.85)
                target_w = max(int(round(44.0 * dpi)), int(round(raw_tw + tw_pill_m + 12.0 * dpi)))
                target_h = int(sender.Height)
                self._last_measured_key = cur_key
                if abs(int(sender.Width) - target_w) > 2:
                    sender.Size = Drawing.Size(target_w, target_h)
            except Exception:
                pass
        prev_sm = getattr(g, "SmoothingMode", None)
        track_col = UITheme.ACCENT if self._checked else UITheme.BTN_SEC_BORDER
        if not self.Enabled:
            track_col = UITheme.DIVIDER
        track_brush = Drawing.SolidBrush(track_col)
        thumb_brush = Drawing.SolidBrush(Drawing.Color.White)
        txt_brush = Drawing.SolidBrush(UITheme.TEXT_PRIMARY if self.Enabled else UITheme.TEXT_SECONDARY)
        sf = Drawing.StringFormat()
        sf.Alignment = Drawing.StringAlignment.Near
        sf.LineAlignment = Drawing.StringAlignment.Center
        sh = float(max(20, sender.Height))
        th = round(16.0 * dpi)
        tw_pill = round(th * 1.85)
        ty = 0.5 * (sh - th)
        r_thumb = max(8.0, th - round(4.0 * dpi))
        ty_thumb = ty + 0.5 * (th - r_thumb)
        pad_thumb = round(2.0 * dpi)
        tx_thumb = (1.0 + tw_pill - r_thumb - pad_thumb) if self._checked else (1.0 + pad_thumb)
        txt_x = tw_pill + round(7.0 * dpi)
        gp = build_rounded_rect_path(1.0, ty, tw_pill, th, 0.5 * th)
        try:
            if Drawing2D is not None and hasattr(Drawing2D, "SmoothingMode"):
                g.SmoothingMode = Drawing2D.SmoothingMode.AntiAlias
            if gp is not None:
                g.FillPath(track_brush, gp)
            else:
                g.FillRectangle(track_brush, 1.0, ty, tw_pill, th)
            g.FillEllipse(thumb_brush, tx_thumb, ty_thumb, r_thumb, r_thumb)
            g.DrawString(
                self._text,
                self._font,
                txt_brush,
                Drawing.RectangleF(txt_x, 0.0, max(20.0, float(sender.Width) - txt_x - 2.0), sh),
                sf,
            )
        finally:
            if prev_sm is not None:
                try:
                    g.SmoothingMode = prev_sm
                except Exception:
                    pass
            track_brush.Dispose()
            thumb_brush.Dispose()
            txt_brush.Dispose()
            sf.Dispose()
            if gp is not None:
                gp.Dispose()

    def apply_theme(self):
        self.panel.BackColor = UITheme.CARD_BG
        self.panel.Invalidate()

    @property
    def Checked(self):
        return self._checked

    @Checked.setter
    def Checked(self, val):
        b = bool(val)
        changed = (b != self._checked)
        self._checked = b
        self.panel.Invalidate()
        if changed:
            self.CheckedChanged.fire(self, None)

    @property
    def Text(self):
        return self._text

    @Text.setter
    def Text(self, val):
        self._text = to_unicode(val)
        self._resize_to_text()
        self.panel.Invalidate()

    @property
    def Visible(self):
        return self.panel.Visible

    @Visible.setter
    def Visible(self, val):
        self.panel.Visible = bool(val)

    @property
    def Enabled(self):
        return self.panel.Enabled

    @Enabled.setter
    def Enabled(self, val):
        self.panel.Enabled = bool(val)
        self.panel.Invalidate()

    @property
    def Location(self):
        return self.panel.Location

    @Location.setter
    def Location(self, pt):
        self.panel.Location = pt

    @property
    def Size(self):
        return self.panel.Size

    @Size.setter
    def Size(self, sz):
        self.panel.Size = sz

    @property
    def ForeColor(self):
        return self.panel.ForeColor

    @ForeColor.setter
    def ForeColor(self, col):
        self.panel.ForeColor = col
        self.panel.Invalidate()

    @property
    def Font(self):
        return self._font

    @Font.setter
    def Font(self, f):
        self._font = f
        self._resize_to_text()
        self.panel.Invalidate()

    @property
    def AutoSize(self):
        return True

    @AutoSize.setter
    def AutoSize(self, _):
        pass

    def Invalidate(self):
        self.panel.Invalidate()


def make_num_box(parent, x, y, w, min_v, max_v, decimals=1, inc=1.0, font_pool=None):
    """Створює плоский FlatStepper у Modern UI або NumericUpDown у Classic UI."""
    if getattr(UITheme, "UI_STYLE", "modern") == "modern":
        return FlatStepper(parent, x, y, w, min_v, max_v, decimals=decimals, inc=inc, font_pool=font_pool)

    num = WinForms.NumericUpDown()
    num.Location = Drawing.Point(x, y)
    num.Size = Drawing.Size(w, 24)
    num.Minimum = System.Decimal(float(min_v))
    num.Maximum = System.Decimal(float(max_v))
    num.DecimalPlaces = int(decimals)
    num.Increment = System.Decimal(float(inc))
    parent.Controls.Add(num)
    return num


def make_checkbox(parent, text, x, y, checked=False, font_pool=None, bold=False):
    """Створює FlatToggleSwitch у Modern UI або WinForms.CheckBox у Classic UI."""
    if getattr(UITheme, "UI_STYLE", "modern") == "modern":
        return FlatToggleSwitch(parent, text, x, y, checked=checked, font_pool=font_pool, bold=bold)

    chk = WinForms.CheckBox()
    chk.Text = to_unicode(text)
    chk.Checked = bool(checked)
    chk.ForeColor = UITheme.TEXT_PRIMARY
    if bold and font_pool is not None:
        chk.Font = font_pool.get("Segoe UI", 9.0, Drawing.FontStyle.Bold)
    chk.Location = Drawing.Point(x, y)
    chk.AutoSize = True
    parent.Controls.Add(chk)
    return chk


def set_num_safe(num_ctrl, val):
    """Безпечно встановлює значення NumericUpDown або FlatStepper із затисканням у межах [Min; Max]."""
    try:
        min_v = float(num_ctrl.Minimum)
        max_v = float(num_ctrl.Maximum)
        clamped = max(min_v, min(max_v, float(val)))
        dec = int(num_ctrl.DecimalPlaces)
        rounded = round(clamped, dec)
        if isinstance(num_ctrl, FlatStepper):
            num_ctrl.Value = rounded
        else:
            num_ctrl.Value = System.Decimal(rounded)
    except Exception:
        pass


def fill_combo(cb, items):
    """
    Пакетне заповнення ComboBox через BeginUpdate/AddRange із автоматичним
    розширенням DropDownWidth, щоб довгі назви стандартів не обрізалися у списку.
    """
    cb.BeginUpdate()
    try:
        cb.Items.Clear()
        max_w = cb.Width
        if items:
            u_items = [to_unicode(x) for x in items]
            cb.Items.AddRange(System.Array[object](u_items))
            try:
                font = cb.Font
                for txt in u_items:
                    tw = WinForms.TextRenderer.MeasureText(txt, font).Width + 44
                    if tw > max_w:
                        max_w = tw
            except Exception:
                pass
        max_cap = max(760, int(cb.Width * 2.2))
        cb.DropDownWidth = min(max_cap, max(cb.Width, max_w))
    finally:
        cb.EndUpdate()


def wrap_param_tokens(label_ctrl, tokens):
    """
    Розкладає токени параметрів по рядках так, щоб позначення та значення
    ніколи не розривалися між рядками (наприклад, 'L' і '= 140'), а ';' не висів на краю.
    """
    max_w = max(80, label_ctrl.Width - 6)
    font = label_ctrl.Font
    sep = u";  "
    lines = []
    curr = u""
    for raw_tok in tokens:
        tok = to_unicode(raw_tok).replace(u" ", u"\u00a0")
        cand = (curr + sep + tok) if curr else tok
        try:
            too_wide = (WinForms.TextRenderer.MeasureText(cand, font).Width > max_w)
        except Exception:
            too_wide = (len(cand) > 34)
        if curr and too_wide:
            lines.append(curr)
            curr = tok
        else:
            curr = cand
    if curr:
        lines.append(curr)
    return u"\n".join(lines)