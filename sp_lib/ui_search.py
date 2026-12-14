# -*- coding: utf-8 -*-
"""
UI-контролер глобального швидкого пошуку (Ctrl+F) для StandardParts_SC (v0.15.0).
Інкапсулює поле введення, плейсхолдер, кнопку очищення, таймер дебаунсу,
спливаючу owner-drawn панель результатів та навігацію з клавіатури (↑/↓/Enter/Esc).
"""

import clr

clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
import System.Windows.Forms as WinForms
import System.Drawing as Drawing

from sp_lib.core import to_unicode
from sp_lib.preview import UITheme
from sp_lib.search import CatalogSearchIndex
from sp_lib.ui_widgets import FontPool


class SearchBarController(object):
    """Панель швидкого пошуку в рядку розділів + спливаючий список результатів."""

    def __init__(self, parent_form, host_panel, data_manager,
                 get_context_cb, on_select_cb, btn_accept, btn_cancel,
                 font_pool=None, get_empty_suggestions_cb=None):
        self._form = parent_form
        self._dm = data_manager
        self._get_context = get_context_cb
        self._on_select = on_select_cb
        self._btn_accept = btn_accept
        self._btn_cancel = btn_cancel
        self._get_empty_suggestions = get_empty_suggestions_cb

        self._index = CatalogSearchIndex(self._dm)
        self._results = []
        self._focused = False
        self._dpi_x = 1.0
        self._dpi_y = 1.0
        self._fonts = font_pool if font_pool is not None else FontPool()
        self._owns_fonts = (font_pool is None)
        self._disposed = False

        self._font_title = self._fonts.get("Segoe UI", 8.8, Drawing.FontStyle.Bold)
        self._font_sub = self._fonts.get("Segoe UI", 7.8)
        self._font_badge = self._fonts.get("Segoe UI", 7.4, Drawing.FontStyle.Bold)

        # Таймер дебаунсу швидкого пошуку (80 мс)
        self._timer = WinForms.Timer()
        self._timer.Interval = 80
        self._timer.Tick += self._on_timer_tick

        self._build_ui(host_panel)

    def _build_ui(self, host_panel):
        # Контейнер поля пошуку праворуч у панелі розділів
        self.pnl_box = WinForms.Panel()
        self.pnl_box.BackColor = UITheme.INPUT_BG
        self.pnl_box.Location = Drawing.Point(578, 7)
        self.pnl_box.Size = Drawing.Size(276, 28)
        self.pnl_box.Paint += self._paint_box_border
        host_panel.Controls.Add(self.pnl_box)

        self.txt_query = WinForms.TextBox()
        self.txt_query.BorderStyle = getattr(WinForms.BorderStyle, "None")
        self.txt_query.Font = self._fonts.get("Segoe UI", 8.8)
        self.txt_query.ForeColor = UITheme.TEXT_PRIMARY
        self.txt_query.BackColor = UITheme.INPUT_BG
        self.txt_query.Location = Drawing.Point(8, 6)
        self.txt_query.Size = Drawing.Size(242, 18)
        self.txt_query.TextChanged += self._on_text_changed
        self.txt_query.KeyDown += self._on_keydown
        self.txt_query.Enter += self._on_enter
        self.txt_query.Leave += self._on_leave
        self.pnl_box.Controls.Add(self.txt_query)

        self.lbl_placeholder = WinForms.Label()
        self.lbl_placeholder.Text = u"Пошук: ГОСТ, М20, DN100… (Ctrl+F)"
        self.lbl_placeholder.Font = self._fonts.get("Segoe UI", 8.3)
        self.lbl_placeholder.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_placeholder.BackColor = UITheme.INPUT_BG
        self.lbl_placeholder.Location = Drawing.Point(8, 6)
        self.lbl_placeholder.Size = Drawing.Size(242, 18)
        self.lbl_placeholder.Cursor = WinForms.Cursors.IBeam
        self.lbl_placeholder.Click += self._on_placeholder_click
        self.pnl_box.Controls.Add(self.lbl_placeholder)
        self.lbl_placeholder.BringToFront()

        self.btn_clear = WinForms.Button()
        self.btn_clear.Text = u"×"
        self.btn_clear.Font = self._fonts.get("Segoe UI", 9.5, Drawing.FontStyle.Bold)
        self.btn_clear.ForeColor = UITheme.TEXT_SECONDARY
        self.btn_clear.BackColor = UITheme.INPUT_BG
        self.btn_clear.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_clear.FlatAppearance.BorderSize = 0
        self.btn_clear.FlatAppearance.MouseOverBackColor = UITheme.BTN_SEC_HOVER
        self.btn_clear.Padding = WinForms.Padding(0)
        self.btn_clear.TextAlign = Drawing.ContentAlignment.MiddleCenter
        self.btn_clear.Location = Drawing.Point(251, 2)
        self.btn_clear.Size = Drawing.Size(22, 23)
        self.btn_clear.Cursor = WinForms.Cursors.Hand
        self.btn_clear.Visible = False
        self.btn_clear.Click += self._on_clear_click
        self.pnl_box.Controls.Add(self.btn_clear)

        # Спливаюча панель результатів пошуку (поверх усіх карток форми)
        self.pnl_popup = WinForms.Panel()
        self.pnl_popup.BackColor = UITheme.CARD_BG
        self.pnl_popup.Location = Drawing.Point(352, 100)
        self.pnl_popup.Size = Drawing.Size(460, 260)
        self.pnl_popup.Visible = False
        self.pnl_popup.Paint += self._paint_popup_border
        self._form.Controls.Add(self.pnl_popup)

        self.lst_results = WinForms.ListBox()
        self.lst_results.BorderStyle = getattr(WinForms.BorderStyle, "None")
        self.lst_results.DrawMode = WinForms.DrawMode.OwnerDrawFixed
        self.lst_results.ItemHeight = 38
        self.lst_results.IntegralHeight = False
        self.lst_results.Location = Drawing.Point(1, 1)
        self.lst_results.Size = Drawing.Size(458, 258)
        self.lst_results.BackColor = UITheme.CARD_BG
        self.lst_results.DrawItem += self._on_draw_item
        self.lst_results.MouseClick += self._on_list_click
        self.lst_results.MouseMove += self._on_list_mousemove
        self.lst_results.KeyDown += self._on_keydown
        self.lst_results.Leave += self._on_leave
        self.pnl_popup.Controls.Add(self.lst_results)

    # ==========================================================================
    # ПУБЛІЧНІ МЕТОДИ ДЛЯ ГОЛОВНОЇ ФОРМИ
    # ==========================================================================
    def set_form_buttons(self, btn_accept, btn_cancel):
        self._btn_accept = btn_accept
        self._btn_cancel = btn_cancel

    def layout(self, client_w, dpi_x=1.0, dpi_y=1.0):
        self._dpi_x = float(dpi_x)
        self._dpi_y = float(dpi_y)

        def _sx(v):
            return int(round(float(v) * self._dpi_x))

        def _sy(v):
            return int(round(float(v) * self._dpi_y))

        self.pnl_box.Location = Drawing.Point(int(client_w) - _sx(290), _sy(7))
        self.pnl_box.Size = Drawing.Size(_sx(276), _sy(28))
        self.txt_query.Location = Drawing.Point(_sx(8), _sy(6))
        self.txt_query.Size = Drawing.Size(_sx(242), _sy(18))
        self.lbl_placeholder.Location = Drawing.Point(_sx(8), _sy(6))
        self.lbl_placeholder.Size = Drawing.Size(_sx(242), _sy(18))
        self.btn_clear.Location = Drawing.Point(_sx(251), _sy(2))
        self.btn_clear.Size = Drawing.Size(_sx(22), _sy(23))
        self.pnl_popup.Location = Drawing.Point(int(client_w) - _sx(476), _sy(100))
        self.lst_results.ItemHeight = _sy(38)

    def apply_theme(self):
        self.pnl_box.BackColor = UITheme.INPUT_BG
        self.txt_query.BackColor = UITheme.INPUT_BG
        self.txt_query.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_placeholder.BackColor = UITheme.INPUT_BG
        self.lbl_placeholder.ForeColor = UITheme.TEXT_SECONDARY
        self.btn_clear.BackColor = UITheme.INPUT_BG
        self.btn_clear.ForeColor = UITheme.TEXT_SECONDARY
        self.btn_clear.FlatAppearance.MouseOverBackColor = UITheme.BTN_SEC_HOVER
        self.pnl_popup.BackColor = UITheme.CARD_BG
        self.lst_results.BackColor = UITheme.CARD_BG
        self.pnl_box.Invalidate()
        self.pnl_popup.Invalidate()
        self.lst_results.Invalidate()

    def bring_popup_to_front(self):
        self.pnl_popup.BringToFront()

    def invalidate_index(self):
        self._index.invalidate()
        self._results = []
        self.hide_popup()

    def focus(self):
        self.txt_query.Focus()
        self.txt_query.SelectAll()

    def clear_text(self):
        self.txt_query.Text = u""

    def focus_default_control(self):
        if self._btn_accept is not None and getattr(self._btn_accept, "Enabled", True):
            self._btn_accept.Focus()
        elif self._btn_cancel is not None:
            self._btn_cancel.Focus()

    def complete_selection(self):
        self.clear_text()
        self.hide_popup()
        self._focused = False
        if self._btn_accept is not None:
            self._form.AcceptButton = self._btn_accept
        if self._btn_cancel is not None:
            self._form.CancelButton = self._btn_cancel
        self.pnl_box.Invalidate()
        self.focus_default_control()

    def show_popup(self):
        cnt = max(1, min(7, self.lst_results.Items.Count))
        pop_w = int(round(460.0 * self._dpi_x))
        pop_h = cnt * self.lst_results.ItemHeight + 4
        self.pnl_popup.Size = Drawing.Size(pop_w, pop_h)
        self.lst_results.Location = Drawing.Point(1, 1)
        self.lst_results.Size = Drawing.Size(pop_w - 2, pop_h - 2)
        self.pnl_popup.Visible = True
        self.pnl_popup.BringToFront()

    def hide_popup(self):
        self._timer.Stop()
        if self.pnl_popup.Visible:
            self.pnl_popup.Visible = False

    def dispose(self):
        if self._disposed:
            return
        self._disposed = True
        try:
            self._timer.Stop()
        except Exception:
            pass
        try:
            self._timer.Dispose()
        except Exception:
            pass
        if self._owns_fonts:
            self._fonts.dispose()

    # ==========================================================================
    # ВНУТРІШНЯ ЛОГІКА ТА МАЛЮВАННЯ (GDI+)
    # ==========================================================================
    def _paint_box_border(self, sender, args):
        col = UITheme.ACCENT if self._focused else UITheme.BTN_SEC_BORDER
        pen = Drawing.Pen(col, 1.5 if self._focused else 1.0)
        try:
            args.Graphics.DrawRectangle(pen, 0, 0, sender.Width - 1, sender.Height - 1)
        finally:
            pen.Dispose()

    def _paint_popup_border(self, sender, args):
        pen = Drawing.Pen(UITheme.ACCENT, 1.0)
        try:
            args.Graphics.DrawRectangle(pen, 0, 0, sender.Width - 1, sender.Height - 1)
        finally:
            pen.Dispose()

    def _on_placeholder_click(self, sender, args):
        self.txt_query.Focus()

    def _on_enter(self, sender, args):
        self._focused = True
        self._form.AcceptButton = None
        self._form.CancelButton = None
        self.pnl_box.Invalidate()
        if to_unicode(self.txt_query.Text).strip():
            if self._results:
                self.show_popup()
        else:
            self._show_empty_suggestions()

    def _on_leave(self, sender, args):
        if self.txt_query.Focused or self.lst_results.Focused or self.btn_clear.Focused:
            return
        self._focused = False
        if self._btn_accept is not None:
            self._form.AcceptButton = self._btn_accept
        if self._btn_cancel is not None:
            self._form.CancelButton = self._btn_cancel
        self.pnl_box.Invalidate()
        self.hide_popup()

    def _on_clear_click(self, sender, args):
        self.txt_query.Text = u""
        self.txt_query.Focus()
        if self._focused:
            self._show_empty_suggestions()
        else:
            self.hide_popup()

    def _on_text_changed(self, sender, args):
        txt = to_unicode(self.txt_query.Text)
        self.lbl_placeholder.Visible = (len(txt) == 0)
        self.btn_clear.Visible = (len(txt) > 0)
        self._timer.Stop()
        if not txt.strip():
            if self._focused:
                self._show_empty_suggestions()
            else:
                self._results = []
                self.hide_popup()
            return
        self._timer.Start()

    def _on_timer_tick(self, sender, args):
        self._timer.Stop()
        self._run_query()

    def _populate_results(self, results, empty_placeholder=None):
        self._results = list(results)
        self.lst_results.BeginUpdate()
        try:
            self.lst_results.Items.Clear()
            if self._results:
                for entry in self._results:
                    self.lst_results.Items.Add(entry["title"])
                self.lst_results.SelectedIndex = 0
            elif empty_placeholder is not None:
                self.lst_results.Items.Add(empty_placeholder)
                self.lst_results.SelectedIndex = -1
        finally:
            self.lst_results.EndUpdate()

    def _show_empty_suggestions(self):
        if self._get_empty_suggestions is None or not self._dm.is_loaded:
            self._results = []
            self.hide_popup()
            return False
        items = self._get_empty_suggestions() or []
        if items:
            self._populate_results(items)
            self.show_popup()
            return True
        self._results = []
        self.hide_popup()
        return False

    def _run_query(self):
        query = to_unicode(self.txt_query.Text).strip()
        if not query or not self._dm.is_loaded:
            self._results = []
            self.hide_popup()
            return

        active_ctx = self._get_context() if self._get_context else {}
        results = self._index.search(query, active_ctx=active_ctx, limit=25)
        self._populate_results(results, empty_placeholder=u"Нічого не знайдено")
        self.show_popup()

    def _on_keydown(self, sender, args):
        if args.KeyCode == WinForms.Keys.Escape:
            if self.pnl_popup.Visible:
                self.hide_popup()
            elif to_unicode(self.txt_query.Text):
                self.txt_query.Text = u""
            else:
                self.focus_default_control()
            args.Handled = True
            args.SuppressKeyPress = True
            return

        if args.KeyCode == WinForms.Keys.Down:
            if not self.pnl_popup.Visible:
                if to_unicode(self.txt_query.Text).strip():
                    self._run_query()
                else:
                    self._show_empty_suggestions()
            if self._results and self.lst_results.Items.Count > 0:
                nxt = min(self.lst_results.Items.Count - 1, self.lst_results.SelectedIndex + 1)
                self.lst_results.SelectedIndex = nxt
            args.Handled = True
            args.SuppressKeyPress = True
            return

        if args.KeyCode == WinForms.Keys.Up:
            if self._results and self.lst_results.Items.Count > 0:
                prv = max(0, self.lst_results.SelectedIndex - 1)
                self.lst_results.SelectedIndex = prv
            args.Handled = True
            args.SuppressKeyPress = True
            return

        if args.KeyCode == WinForms.Keys.Enter:
            if self._timer.Enabled:
                self._timer.Stop()
                self._run_query()
            idx = self.lst_results.SelectedIndex
            if 0 <= idx < len(self._results):
                self._on_select(self._results[idx])
            args.Handled = True
            args.SuppressKeyPress = True

    def _on_list_mousemove(self, sender, args):
        idx = self.lst_results.IndexFromPoint(args.Location)
        if 0 <= idx < len(self._results) and idx != self.lst_results.SelectedIndex:
            self.lst_results.SelectedIndex = idx

    def _on_list_click(self, sender, args):
        idx = self.lst_results.IndexFromPoint(args.Location)
        if 0 <= idx < len(self._results):
            self._on_select(self._results[idx])

    def _on_draw_item(self, sender, args):
        if args.Index < 0:
            return
        g = args.Graphics
        b = args.Bounds
        is_sel = ((int(args.State) & int(WinForms.DrawItemState.Selected)) != 0) and (len(self._results) > 0)

        bg_br = Drawing.SolidBrush(UITheme.ACCENT_SOFT if is_sel else UITheme.CARD_BG)
        try:
            g.FillRectangle(bg_br, b)
        finally:
            bg_br.Dispose()

        if args.Index >= len(self._results):
            muted_br = Drawing.SolidBrush(UITheme.TEXT_SECONDARY)
            try:
                g.DrawString(
                    u"Нічого не знайдено за цим запитом",
                    self._font_sub,
                    muted_br,
                    b.X + int(round(12.0 * self._dpi_x)),
                    b.Y + int(round(11.0 * self._dpi_y)),
                )
            finally:
                muted_br.Dispose()
            return

        entry = self._results[args.Index]
        badge_txt = to_unicode(entry.get("badge", u""))
        badge_w = 0
        if badge_txt:
            tw = WinForms.TextRenderer.MeasureText(badge_txt, self._font_badge).Width
            badge_w = min(int(round(130.0 * self._dpi_x)), tw + int(round(12.0 * self._dpi_x)))
            bx = b.Right - badge_w - int(round(8.0 * self._dpi_x))
            by = b.Y + int(round(5.0 * self._dpi_y))
            pill_col = UITheme.ACCENT if is_sel else UITheme.CHIP_BG
            txt_col = Drawing.Color.White if is_sel else UITheme.TEXT_SECONDARY
            if (not is_sel) and entry.get("_quick_kind") == "favorite":
                pill_col = Drawing.Color.FromArgb(66, 48, 16) if UITheme.CURRENT_THEME == "dark" else Drawing.Color.FromArgb(255, 244, 214)
                txt_col = UITheme.FAV_STAR if UITheme.CURRENT_THEME == "dark" else Drawing.Color.FromArgb(166, 98, 0)
            p_br = Drawing.SolidBrush(pill_col)
            t_br = Drawing.SolidBrush(txt_col)
            sf_c = Drawing.StringFormat()
            sf_c.Alignment = Drawing.StringAlignment.Center
            sf_c.LineAlignment = Drawing.StringAlignment.Center
            try:
                rect_p = Drawing.RectangleF(float(bx), float(by), float(badge_w), 16.0 * self._dpi_y)
                g.FillRectangle(p_br, rect_p)
                g.DrawString(badge_txt, self._font_badge, t_br, rect_p, sf_c)
            finally:
                p_br.Dispose()
                t_br.Dispose()
                sf_c.Dispose()

        sf_ell = Drawing.StringFormat()
        sf_ell.Trimming = Drawing.StringTrimming.EllipsisCharacter
        sf_ell.FormatFlags = Drawing.StringFormatFlags.NoWrap
        title_br = Drawing.SolidBrush(UITheme.ACCENT_HOVER if is_sel else UITheme.TEXT_PRIMARY)
        sub_br = Drawing.SolidBrush(UITheme.TEXT_SECONDARY)
        div_pen = Drawing.Pen(UITheme.DIVIDER, 1.0)
        try:
            pad_x = int(round(10.0 * self._dpi_x))
            pad_div = int(round(8.0 * self._dpi_x))
            title_w = max(80.0 * self._dpi_x, float(b.Width - badge_w - int(round(24.0 * self._dpi_x))))
            g.DrawString(
                entry["title"], self._font_title, title_br,
                Drawing.RectangleF(float(b.X + pad_x), float(b.Y + int(round(4.0 * self._dpi_y))), title_w, 17.0 * self._dpi_y), sf_ell
            )
            g.DrawString(
                entry["subtitle"], self._font_sub, sub_br,
                Drawing.RectangleF(float(b.X + pad_x), float(b.Y + int(round(21.0 * self._dpi_y))), float(b.Width - 2 * pad_x), 15.0 * self._dpi_y), sf_ell
            )
            g.DrawLine(div_pen, b.X + pad_div, b.Bottom - 1, b.Right - pad_div, b.Bottom - 1)
        finally:
            sf_ell.Dispose()
            title_br.Dispose()
            sub_br.Dispose()
            div_pen.Dispose()