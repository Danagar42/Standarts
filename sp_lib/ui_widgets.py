# -*- coding: utf-8 -*-
"""
Спільні фабрики та утиліти WinForms для StandardParts_SC (v0.12.1):
картки, стилізовані кнопки, перемикачі, числові поля, пакетне заповнення ComboBox
із динамічним DropDownWidth та нерозривне форматування підписів параметрів.
"""

import clr

clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
import System
import System.Windows.Forms as WinForms
import System.Drawing as Drawing

from sp_lib.core import to_unicode
from sp_lib.preview import UITheme


# Колір м'яких інженерних попереджень (темно-бурштиновий)
WARN_COLOR = Drawing.Color.FromArgb(180, 95, 0)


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


def paint_card_border(sender, args):
    """Малює тонку рамку навколо білої картки WinForms."""
    pen = Drawing.Pen(UITheme.CARD_BORDER, 1.0)
    try:
        args.Graphics.DrawRectangle(pen, 0, 0, sender.Width - 1, sender.Height - 1)
    finally:
        pen.Dispose()


def create_card(parent, x, y, w, h, title_text, font_pool=None):
    """Створює білу картку з заголовком та роздільною лінією (залишає SuspendLayout активним)."""
    pnl = WinForms.Panel()
    pnl.SuspendLayout()
    pnl.BackColor = UITheme.CARD_BG
    pnl.Location = Drawing.Point(x, y)
    pnl.Size = Drawing.Size(w, h)
    pnl.Paint += paint_card_border
    parent.Controls.Add(pnl)

    lbl_t = WinForms.Label()
    lbl_t.Text = to_unicode(title_text)
    lbl_t.Font = font_pool.get("Segoe UI", 8.5, Drawing.FontStyle.Bold) if font_pool is not None else Drawing.Font("Segoe UI", 8.5, Drawing.FontStyle.Bold)
    lbl_t.ForeColor = UITheme.TEXT_SECONDARY
    lbl_t.Location = Drawing.Point(14, 11)
    lbl_t.AutoSize = True
    pnl.Controls.Add(lbl_t)

    div = WinForms.Panel()
    div.BackColor = UITheme.DIVIDER
    div.Location = Drawing.Point(14, 36)
    div.Size = Drawing.Size(w - 28, 1)
    pnl.Controls.Add(div)
    return pnl


def style_secondary_btn(btn):
    """Стиль другорядної світлої кнопки (Закрити, Скинути)."""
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
    cb.FlatStyle = WinForms.FlatStyle.System
    cb.Location = Drawing.Point(cb_x, y_pos)
    cb.Size = Drawing.Size(cb_w, 24)
    parent.Controls.Add(cb)
    return (lbl, cb)


def add_combo_row(parent, label_text, y_pos, cb_x=128, cb_w=374):
    """Скорочений варіант add_combo_row_pair, що повертає лише ComboBox."""
    _, cb = add_combo_row_pair(parent, label_text, y_pos, cb_x=cb_x, cb_w=cb_w)
    return cb


def make_num_box(parent, x, y, w, min_v, max_v, decimals=1, inc=1.0):
    """Створює налаштований NumericUpDown із безпечними межами Decimal."""
    num = WinForms.NumericUpDown()
    num.Location = Drawing.Point(x, y)
    num.Size = Drawing.Size(w, 24)
    num.Minimum = System.Decimal(float(min_v))
    num.Maximum = System.Decimal(float(max_v))
    num.DecimalPlaces = int(decimals)
    num.Increment = System.Decimal(float(inc))
    parent.Controls.Add(num)
    return num


def set_num_safe(num_ctrl, val):
    """Безпечно встановлює значення NumericUpDown із затисканням у межах [Min; Max]."""
    try:
        min_v = float(num_ctrl.Minimum)
        max_v = float(num_ctrl.Maximum)
        clamped = max(min_v, min(max_v, float(val)))
        dec = int(num_ctrl.DecimalPlaces)
        num_ctrl.Value = System.Decimal(round(clamped, dec))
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
        cb.DropDownWidth = min(760, max(cb.Width, max_w))
    finally:
        cb.EndUpdate()


def wrap_param_tokens(label_ctrl, tokens):
    """
    Розкладає токени параметрів по рядках так, щоб позначення та значення
    ніколи не розривалися між рядками (наприклад, 'L' і '= 140'), а '•' не висів на краю.
    """
    max_w = max(80, label_ctrl.Width - 6)
    font = label_ctrl.Font
    sep = u"  •  "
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