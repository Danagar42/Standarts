# -*- coding: utf-8 -*-
"""
Табличний оглядач стандарту (⊞ Таблиця розмірів) для StandardParts_SC (v0.19.0).
Забезпечує чисті функції фільтрації (підрядок або порівняння >100, <=12) та сортування,
а також темуємо-адаптивне діалогове вікно DataGridView із вибором подвійним кліком.
"""

import re
import clr

clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
import System
import System.Windows.Forms as WinForms
import System.Drawing as Drawing

from sp_lib.core import to_unicode, fmt_str_ua
from sp_lib.preview import UITheme
from sp_lib.ui_widgets import FontPool, style_secondary_btn


COLUMN_LABELS_UA = {
    u"size": u"Типорозмір",
    u"dn": u"DN",
    u"D": u"Ø D, мм",
    u"D1": u"Ø D₁, мм",
    u"d": u"d / Ø, мм",
    u"d_in": u"Ø вн, мм",
    u"d_out": u"Ø зовн, мм",
    u"d_bore": u"Ø прох., мм",
    u"d_hole": u"Ø отв., мм",
    u"d_bolt": u"Болт, мм",
    u"d_waist": u"d прот., мм",
    u"d_drill": u"Ø бура, мм",
    u"t_min": u"T min, мм",
    u"t_default": u"T ном., мм",
    u"t_max": u"T max, мм",
    u"T": u"T, мм",
    u"T1": u"T₁, мм",
    u"s": u"s / S, мм",
    u"t": u"t, мм",
    u"h": u"h, мм",
    u"b": u"b, мм",
    u"R": u"R, мм",
    u"L": u"L, мм",
    u"H": u"H, мм",
    u"def_len": u"L ном., мм",
    u"pitch": u"Крок P, мм",
    u"m": u"Висота m, мм",
    u"k": u"Гол. k, мм",
    u"dk": u"Ø гол., мм",
    u"mass_kg_m": u"Маса, кг/м",
    u"pressure": u"PN, МПа",
    u"pn": u"PN",
    u"n_bolts": u"Болтів, шт",
    u"n": u"Отв., шт",
    u"bore": u"Ø отв. фл.",
    u"bolt": u"Болт",
    u"load_kn": u"Q, кН",
    u"q_ton": u"Q, т",
    u"D_vessel": u"Ø апар., мм",
    u"D_pipe": u"Ø труби, мм",
    u"D_fl": u"Ø фланця, мм",
    u"D_neck": u"Ø горл., мм",
    u"s_neck": u"s горл., мм",
    u"B": u"B, мм",
    u"H_center": u"H осі, мм",
    u"h_ef": u"h_ef, мм",
    u"b_thr": u"b різ., мм",
}

_CMP_RE = re.compile(r"^\s*(>=|<=|>|<|=)\s*(\d+(?:[.,]\d+)?)\s*$")


def _try_parse_num(val):
    if val is None:
        return None
    s = to_unicode(val).strip().replace(u",", u".")
    if not s:
        return None
    try:
        return float(s)
    except Exception:
        pass
    m = re.match(r"^[MmМм]?\s*(\d+(?:\.\d+)?)$", s)
    if m:
        try:
            return float(m.group(1))
        except Exception:
            return None
    return None


def extract_visible_headers(rows, preferred_headers=None):
    """Повертає впорядкований список непустих колонок таблиці без службових '_' полів."""
    if not rows:
        return []
    candidates = list(preferred_headers) if preferred_headers else list(rows[0].keys())
    visible = []
    for h in candidates:
        hu = to_unicode(h)
        if not hu or hu.startswith(u"_"):
            continue
        has_val = False
        for r in rows:
            if to_unicode(r.get(h, u"")).strip() != u"":
                has_val = True
                break
        if has_val:
            visible.append(hu)
    return visible


def filter_table_rows(rows, headers, query):
    """
    Фільтрує рядки стандарту за підрядком або числовим порівнянням (>100, >=6, <=12, =108).
    Повертає список кортежів (orig_index, row).
    """
    q = to_unicode(query).strip()
    if not q:
        return [(i, r) for i, r in enumerate(rows)]

    m = _CMP_RE.match(q)
    if m:
        op = m.group(1)
        target = float(m.group(2).replace(",", "."))
        matched = []
        for idx, r in enumerate(rows):
            hit = False
            for h in headers:
                num = _try_parse_num(r.get(h, u""))
                if num is None:
                    continue
                if op == ">" and num > target:
                    hit = True
                    break
                if op == "<" and num < target:
                    hit = True
                    break
                if op == ">=" and num >= target:
                    hit = True
                    break
                if op == "<=" and num <= target:
                    hit = True
                    break
                if op == "=" and abs(num - target) < 1e-6:
                    hit = True
                    break
            if hit:
                matched.append((idx, r))
        return matched

    ql = q.lower()
    matched = []
    for idx, r in enumerate(rows):
        for h in headers:
            txt = to_unicode(r.get(h, u"")).lower()
            if ql in txt:
                matched.append((idx, r))
                break
    return matched


def sort_table_rows(indexed_rows, col_key, ascending=True):
    """Сортує список (orig_index, row) за колонкою (числа першими, далі текст)."""
    def _sort_key(item):
        val = item[1].get(col_key, u"")
        num = _try_parse_num(val)
        if num is not None:
            return (0, num, u"")
        return (1, 0.0, to_unicode(val).lower())

    return sorted(indexed_rows, key=_sort_key, reverse=(not bool(ascending)))


class StandardTableDialog(object):
    """Модальне вікно табличного оглядача всіх типорозмірів обраного стандарту."""

    def __init__(self, title_text, rows, headers=None, current_index=0, dpi_x=1.0, dpi_y=1.0):
        self._rows = list(rows or [])
        self._headers = extract_visible_headers(self._rows, headers)
        self._filtered = [(i, r) for i, r in enumerate(self._rows)]
        self._sort_col = None
        self._sort_asc = True
        self._dpi_x = float(dpi_x)
        self._dpi_y = float(dpi_y)
        self._fonts = FontPool()
        self._disposed = False
        self.selected_index = int(current_index) if 0 <= int(current_index) < len(self._rows) else -1

        self.form = WinForms.Form()
        self._build_ui(to_unicode(title_text))
        self._populate_grid()

    def _sx(self, px):
        return int(round(float(px) * self._dpi_x))

    def _sy(self, px):
        return int(round(float(px) * self._dpi_y))

    def _build_ui(self, title_text):
        f = self.form
        f.Text = u"Таблиця розмірів — " + title_text
        f.ClientSize = Drawing.Size(self._sx(740), self._sy(480))
        f.MinimumSize = Drawing.Size(self._sx(560), self._sy(360))
        f.BackColor = UITheme.BG_APP
        f.ForeColor = UITheme.TEXT_PRIMARY
        f.FormBorderStyle = getattr(WinForms.FormBorderStyle, "Sizable", WinForms.FormBorderStyle.FixedDialog)
        f.StartPosition = WinForms.FormStartPosition.CenterParent if hasattr(WinForms.FormStartPosition, "CenterParent") else WinForms.FormStartPosition.CenterScreen
        f.Font = self._fonts.get("Segoe UI", 9.0)
        f.KeyPreview = True
        f.KeyDown += self._on_keydown

        # Верхня панель фільтра
        pnl_top = WinForms.Panel()
        pnl_top.Location = Drawing.Point(0, 0)
        pnl_top.Size = Drawing.Size(f.ClientSize.Width, self._sy(52))
        pnl_top.BackColor = UITheme.CARD_BG
        if hasattr(WinForms, "AnchorStyles"):
            pnl_top.Anchor = WinForms.AnchorStyles.Top | WinForms.AnchorStyles.Left | WinForms.AnchorStyles.Right
        f.Controls.Add(pnl_top)

        lbl_f = WinForms.Label()
        lbl_f.Text = u"Фільтр (напр. 108 або >100):"
        lbl_f.ForeColor = UITheme.TEXT_SECONDARY
        lbl_f.Location = Drawing.Point(self._sx(14), self._sy(16))
        lbl_f.AutoSize = True
        pnl_top.Controls.Add(lbl_f)

        self.txt_filter = WinForms.TextBox()
        self.txt_filter.Location = Drawing.Point(self._sx(208), self._sy(13))
        self.txt_filter.Size = Drawing.Size(self._sx(410), self._sy(24))
        self.txt_filter.BackColor = UITheme.INPUT_BG
        self.txt_filter.ForeColor = UITheme.TEXT_PRIMARY
        if hasattr(WinForms, "AnchorStyles"):
            self.txt_filter.Anchor = WinForms.AnchorStyles.Top | WinForms.AnchorStyles.Left | WinForms.AnchorStyles.Right
        self.txt_filter.TextChanged += self._on_filter_changed
        if hasattr(self.txt_filter, "KeyDown"):
            self.txt_filter.KeyDown += self._on_filter_keydown
        pnl_top.Controls.Add(self.txt_filter)

        self.lbl_count = WinForms.Label()
        self.lbl_count.Location = Drawing.Point(self._sx(626), self._sy(16))
        self.lbl_count.Size = Drawing.Size(self._sx(100), self._sy(20))
        self.lbl_count.TextAlign = Drawing.ContentAlignment.MiddleRight
        self.lbl_count.ForeColor = UITheme.TEXT_SECONDARY
        if hasattr(WinForms, "AnchorStyles"):
            self.lbl_count.Anchor = WinForms.AnchorStyles.Top | WinForms.AnchorStyles.Right
        pnl_top.Controls.Add(self.lbl_count)

        # Таблиця (DataGridView або ListBox fallback у моках)
        grid_y = self._sy(56)
        grid_h = f.ClientSize.Height - grid_y - self._sy(56)
        if hasattr(WinForms, "DataGridView"):
            dgv = WinForms.DataGridView()
            dgv.Location = Drawing.Point(self._sx(12), grid_y)
            dgv.Size = Drawing.Size(f.ClientSize.Width - self._sx(24), grid_h)
            dgv.BackgroundColor = UITheme.CARD_BG
            dgv.GridColor = UITheme.DIVIDER
            dgv.BorderStyle = getattr(WinForms.BorderStyle, "FixedSingle", 1)
            dgv.AllowUserToAddRows = False
            dgv.AllowUserToDeleteRows = False
            dgv.AllowUserToResizeRows = False
            dgv.ReadOnly = True
            dgv.RowHeadersVisible = False
            dgv.MultiSelect = False
            if hasattr(dgv, "RowTemplate") and dgv.RowTemplate is not None:
                dgv.RowTemplate.Height = self._sy(24)
            if hasattr(dgv, "ColumnHeadersHeight"):
                dgv.ColumnHeadersHeight = self._sy(28)
            if hasattr(WinForms, "DataGridViewSelectionMode"):
                dgv.SelectionMode = WinForms.DataGridViewSelectionMode.FullRowSelect
            if hasattr(WinForms, "DataGridViewAutoSizeColumnsMode"):
                dgv.AutoSizeColumnsMode = WinForms.DataGridViewAutoSizeColumnsMode.Fill
            dgv.EnableHeadersVisualStyles = False
            if hasattr(WinForms, "DataGridViewHeaderBorderStyle"):
                dgv.ColumnHeadersBorderStyle = WinForms.DataGridViewHeaderBorderStyle.Single
            dgv.ColumnHeadersDefaultCellStyle.BackColor = UITheme.SURFACE_ALT
            dgv.ColumnHeadersDefaultCellStyle.ForeColor = UITheme.TEXT_PRIMARY
            dgv.ColumnHeadersDefaultCellStyle.SelectionBackColor = UITheme.SURFACE_ALT
            dgv.ColumnHeadersDefaultCellStyle.SelectionForeColor = UITheme.TEXT_PRIMARY
            dgv.ColumnHeadersDefaultCellStyle.Font = self._fonts.get("Segoe UI", 8.5, Drawing.FontStyle.Bold)
            dgv.DefaultCellStyle.BackColor = UITheme.CARD_BG
            dgv.DefaultCellStyle.ForeColor = UITheme.TEXT_PRIMARY
            dgv.DefaultCellStyle.SelectionBackColor = UITheme.ACCENT_SOFT
            dgv.DefaultCellStyle.SelectionForeColor = UITheme.ACCENT
            if hasattr(WinForms, "AnchorStyles"):
                dgv.Anchor = WinForms.AnchorStyles.Top | WinForms.AnchorStyles.Bottom | WinForms.AnchorStyles.Left | WinForms.AnchorStyles.Right
            dgv.CellDoubleClick += self._on_grid_double_click
            dgv.ColumnHeaderMouseClick += self._on_header_click
            if hasattr(dgv, "KeyDown"):
                dgv.KeyDown += self._on_grid_keydown
            if hasattr(dgv, "PreviewKeyDown"):
                dgv.PreviewKeyDown += self._on_grid_preview_keydown
            f.Controls.Add(dgv)
            self.grid = dgv
        else:
            lb = WinForms.ListBox()
            lb.Location = Drawing.Point(self._sx(12), grid_y)
            lb.Size = Drawing.Size(f.ClientSize.Width - self._sx(24), grid_h)
            f.Controls.Add(lb)
            self.grid = lb

        # Футер з кнопками
        pnl_foot = WinForms.Panel()
        pnl_foot.Location = Drawing.Point(0, f.ClientSize.Height - self._sy(50))
        pnl_foot.Size = Drawing.Size(f.ClientSize.Width, self._sy(50))
        pnl_foot.BackColor = UITheme.CARD_BG
        if hasattr(WinForms, "AnchorStyles"):
            pnl_foot.Anchor = WinForms.AnchorStyles.Bottom | WinForms.AnchorStyles.Left | WinForms.AnchorStyles.Right
        f.Controls.Add(pnl_foot)

        self.btn_cancel = WinForms.Button()
        self.btn_cancel.Text = u"Скасувати"
        self.btn_cancel.Size = Drawing.Size(self._sx(100), self._sy(30))
        self.btn_cancel.Location = Drawing.Point(f.ClientSize.Width - self._sx(236), self._sy(10))
        style_secondary_btn(self.btn_cancel)
        if hasattr(WinForms, "AnchorStyles"):
            self.btn_cancel.Anchor = WinForms.AnchorStyles.Bottom | WinForms.AnchorStyles.Right
        self.btn_cancel.Click += self._on_cancel
        pnl_foot.Controls.Add(self.btn_cancel)

        self.btn_select = WinForms.Button()
        self.btn_select.Text = u"Обрати"
        self.btn_select.Size = Drawing.Size(self._sx(112), self._sy(30))
        self.btn_select.Location = Drawing.Point(f.ClientSize.Width - self._sx(126), self._sy(10))
        self.btn_select.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_select.FlatAppearance.BorderSize = 0
        self.btn_select.BackColor = UITheme.ACCENT
        self.btn_select.ForeColor = Drawing.Color.White
        self.btn_select.Font = self._fonts.get("Segoe UI", 9.0, Drawing.FontStyle.Bold)
        self.btn_select.Cursor = WinForms.Cursors.Hand
        if hasattr(WinForms, "AnchorStyles"):
            self.btn_select.Anchor = WinForms.AnchorStyles.Bottom | WinForms.AnchorStyles.Right
        self.btn_select.Click += self._on_accept
        pnl_foot.Controls.Add(self.btn_select)

        f.AcceptButton = self.btn_select
        f.CancelButton = self.btn_cancel

    def _populate_grid(self):
        q = to_unicode(self.txt_filter.Text)
        filtered = filter_table_rows(self._rows, self._headers, q)
        if self._sort_col:
            filtered = sort_table_rows(filtered, self._sort_col, self._sort_asc)
        self._filtered = filtered
        self.lbl_count.Text = u"{0} із {1}".format(len(filtered), len(self._rows))

        if hasattr(self.grid, "Columns"):
            dgv = self.grid
            dgv.Columns.Clear()
            dgv.Rows.Clear()
            for h in self._headers:
                hdr_txt = COLUMN_LABELS_UA.get(h, h)
                if self._sort_col == h:
                    hdr_txt += (u" ▲" if self._sort_asc else u" ▼")
                col_idx = dgv.Columns.Add(h, hdr_txt)
                dgv.Columns[col_idx].SortMode = WinForms.DataGridViewColumnSortMode.Programmatic if hasattr(WinForms, "DataGridViewColumnSortMode") else 0

            sel_grid_row = -1
            for g_idx, (orig_idx, row) in enumerate(filtered):
                vals = System.Array[object]([fmt_str_ua(row.get(h, u"")) for h in self._headers])
                dgv.Rows.Add(vals)
                if orig_idx == self.selected_index:
                    sel_grid_row = g_idx

            if sel_grid_row >= 0 and sel_grid_row < dgv.Rows.Count:
                dgv.ClearSelection()
                dgv.Rows[sel_grid_row].Selected = True
                try:
                    if dgv.Columns.Count > 0:
                        dgv.CurrentCell = dgv.Rows[sel_grid_row].Cells[0]
                except Exception:
                    pass
                try:
                    dgv.FirstDisplayedScrollingRowIndex = max(0, sel_grid_row - 3)
                except Exception:
                    pass
        else:
            self.grid.Items.Clear()
            for _, row in filtered:
                self.grid.Items.Add(to_unicode(row.get(u"size", u"")))

    def _on_filter_changed(self, sender, args):
        self._populate_grid()

    def _on_header_click(self, sender, args):
        c_idx = getattr(args, "ColumnIndex", -1)
        if 0 <= c_idx < len(self._headers):
            col_key = self._headers[c_idx]
            if self._sort_col == col_key:
                self._sort_asc = not self._sort_asc
            else:
                self._sort_col = col_key
                self._sort_asc = True
            self._populate_grid()

    def _commit_selection(self):
        if hasattr(self.grid, "SelectedRows") and self.grid.SelectedRows.Count > 0:
            r_idx = self.grid.SelectedRows[0].Index
            if 0 <= r_idx < len(self._filtered):
                self.selected_index = self._filtered[r_idx][0]
                self.form.DialogResult = WinForms.DialogResult.OK
                self.form.Close()
                return
        if self._filtered:
            self.selected_index = self._filtered[0][0]
            self.form.DialogResult = WinForms.DialogResult.OK
            self.form.Close()

    def _on_grid_double_click(self, sender, args):
        if getattr(args, "RowIndex", -1) >= 0:
            self._commit_selection()

    def _move_grid_selection(self, delta):
        if hasattr(self.grid, "Rows") and self.grid.Rows.Count > 0:
            cur = self.grid.SelectedRows[0].Index if (hasattr(self.grid, "SelectedRows") and self.grid.SelectedRows.Count > 0) else 0
            nxt = max(0, min(self.grid.Rows.Count - 1, cur + delta))
            self.grid.ClearSelection()
            self.grid.Rows[nxt].Selected = True
            try:
                if self.grid.Columns.Count > 0:
                    self.grid.CurrentCell = self.grid.Rows[nxt].Cells[0]
            except Exception:
                pass
            try:
                self.grid.FirstDisplayedScrollingRowIndex = max(0, nxt - 3)
            except Exception:
                pass
        elif hasattr(self.grid, "Items") and self.grid.Items.Count > 0:
            cur = getattr(self.grid, "SelectedIndex", 0)
            if cur < 0:
                cur = 0
            self.grid.SelectedIndex = max(0, min(self.grid.Items.Count - 1, cur + delta))

    def _on_grid_preview_keydown(self, sender, args):
        if getattr(args, "KeyCode", None) == WinForms.Keys.Enter:
            if hasattr(args, "IsInputKey"):
                args.IsInputKey = True

    def _on_grid_keydown(self, sender, args):
        k = getattr(args, "KeyCode", None)
        if k == WinForms.Keys.Enter:
            args.Handled = True
            args.SuppressKeyPress = True
            self._commit_selection()

    def _on_filter_keydown(self, sender, args):
        k = getattr(args, "KeyCode", None)
        if k == WinForms.Keys.Down:
            args.Handled = True
            args.SuppressKeyPress = True
            self._move_grid_selection(1)
        elif k == WinForms.Keys.Up:
            args.Handled = True
            args.SuppressKeyPress = True
            self._move_grid_selection(-1)
        elif k == WinForms.Keys.Enter:
            args.Handled = True
            args.SuppressKeyPress = True
            self._commit_selection()

    def _on_accept(self, sender, args):
        self._commit_selection()

    def _on_cancel(self, sender, args):
        self.form.DialogResult = WinForms.DialogResult.Cancel
        self.form.Close()

    def _on_keydown(self, sender, args):
        if args.KeyCode == WinForms.Keys.Escape:
            self._on_cancel(sender, args)

    def show_dialog(self, owner=None):
        if owner is not None:
            return self.form.ShowDialog(owner)
        return self.form.ShowDialog()

    def dispose(self):
        if self._disposed:
            return
        self._disposed = True
        try:
            self.form.Dispose()
        except Exception:
            pass
        try:
            self._fonts.dispose()
        except Exception:
            pass
