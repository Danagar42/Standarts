# -*- coding: utf-8 -*-
"""
Контролер категорії «З'єднання кріпленням» — генератор готового кругового масиву
кріплення (шпильки/болти, гайки, шайби) без фланців для існуючих кришок і корпусів.
"""

import clr
import math

clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
import System.Windows.Forms as WinForms
import System.Drawing as Drawing

from sp_lib.core import (
    to_unicode,
    exc_to_unicode,
    fmt_num_ua,
    fmt_str_ua,
    fmt_decimal_text,
    opt_float,
    make_stopwatch,
)
from sp_lib.builders import LocalFrame, CAEHelper
from sp_lib.assembly import (
    FASTENER_KIT_ROD_PROFILES,
    FASTENER_KIT_NW_STYLES,
    get_fastener_kit_sizes,
    resolve_fastener_kit_rows,
    compute_fastener_kit_auto_length,
    validate_fastener_kit,
    build_fastener_circle,
)
from sp_lib.preview import UITheme
from sp_lib.ui_widgets import (
    WARN_COLOR,
    FontPool,
    create_card,
    update_card_theme,
    add_combo_row_pair,
    apply_combo_theme,
    make_num_box,
    make_checkbox,
    set_num_safe,
    fill_combo,
    wrap_param_tokens,
)


# Віртуальна категорія автономного кругового кріплення (без фланців)
FASTENER_KIT_CATEGORY = u"З'єднання кріпленням"


class FastenerKitController(object):
    """Інкапсулює верхні та нижні UI-контроли, валідацію і побудову кругового кріплення."""

    def __init__(self, parent_form, card_part, card_x, card_y, saved_state, tooltip,
                 on_change_cb, set_build_enabled_cb, font_pool=None):
        self._tooltip = tooltip
        self._on_change_cb = on_change_cb
        self._set_build_enabled = set_build_enabled_cb
        self._internal_update = False
        self._fonts = font_pool if font_pool is not None else FontPool()
        self._owns_fonts = (font_pool is None)
        self._disposed = False
        self._hint_level = "normal"

        self.sizes = []
        self.pack = None

        self._build_upper_controls(card_part, saved_state or {})
        self._build_lower_card(parent_form, card_x, card_y, saved_state or {})

    def dispose(self):
        if self._disposed:
            return
        self._disposed = True
        for attr in ("num_d1", "num_n", "num_h", "num_len"):
            ctrl = getattr(self, attr, None)
            if ctrl is not None and hasattr(ctrl, "dispose"):
                try:
                    ctrl.dispose()
                except Exception:
                    pass
        if self._owns_fonts:
            self._fonts.dispose()

    def _build_upper_controls(self, card_part, saved_state):
        self.lbl_rod, self.cb_rod = add_combo_row_pair(card_part, u"Стрижень:", 84)
        fill_combo(self.cb_rod, [item[1] for item in FASTENER_KIT_ROD_PROFILES])
        saved_rod = to_unicode(saved_state.get("fkit_rod_profile", u"stud_9066"))
        rod_idx = 0
        for i, item in enumerate(FASTENER_KIT_ROD_PROFILES):
            if item[0] == saved_rod:
                rod_idx = i
                break
        self.cb_rod.SelectedIndex = rod_idx

        self.lbl_size, self.cb_size = add_combo_row_pair(card_part, u"Типорозмір:", 122)

        self.lbl_nw, self.cb_nw = add_combo_row_pair(card_part, u"Гайки / шайби:", 160)
        fill_combo(self.cb_nw, [item[1] for item in FASTENER_KIT_NW_STYLES])
        saved_nw = to_unicode(saved_state.get("fkit_nw_style", u"flange"))
        nw_idx = 0
        for i, item in enumerate(FASTENER_KIT_NW_STYLES):
            if item[0] == saved_nw:
                nw_idx = i
                break
        self.cb_nw.SelectedIndex = nw_idx

        self.lbl_comp = WinForms.Label()
        self.lbl_comp.Text = u"Склад вузла:"
        self.lbl_comp.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_comp.Location = Drawing.Point(14, 201)
        self.lbl_comp.AutoSize = True
        card_part.Controls.Add(self.lbl_comp)

        self.chk_nut1 = make_checkbox(card_part, u"Гайка 1", 128, 198, checked=bool(saved_state.get("fkit_nut1", True)), font_pool=self._fonts)
        self.chk_nut2 = make_checkbox(card_part, u"Гайка 2", 278, 198, checked=bool(saved_state.get("fkit_nut2", True)), font_pool=self._fonts)
        self.chk_w1 = make_checkbox(card_part, u"Шайба 1", 128, 226, checked=bool(saved_state.get("fkit_w1", True)), font_pool=self._fonts)
        self.chk_w2 = make_checkbox(card_part, u"Шайба 2", 278, 226, checked=bool(saved_state.get("fkit_w2", True)), font_pool=self._fonts)

        self._upper_controls = [
            self.lbl_rod, self.cb_rod,
            self.lbl_size, self.cb_size,
            self.lbl_nw, self.cb_nw,
            self.lbl_comp,
            self.chk_nut1, self.chk_nut2, self.chk_w1, self.chk_w2,
        ]

        self.cb_rod.SelectedIndexChanged += self._on_rod_changed
        self.cb_size.SelectedIndexChanged += self._on_ctrl_changed
        self.cb_nw.SelectedIndexChanged += self._on_ctrl_changed
        self.chk_nut1.CheckedChanged += self._on_ctrl_changed
        self.chk_nut2.CheckedChanged += self._on_ctrl_changed
        self.chk_w1.CheckedChanged += self._on_ctrl_changed
        self.chk_w2.CheckedChanged += self._on_ctrl_changed

    def _build_lower_card(self, parent_form, card_x, card_y, saved_state):
        self.card = create_card(parent_form, card_x, card_y, 516, 204, u"РОЗТАШУВАННЯ ПО КОЛУ ТА ТОВЩИНА", font_pool=self._fonts)

        self.lbl_d1 = WinForms.Label()
        self.lbl_d1.Text = u"Діаметр кола D₁ (мм):"
        self.lbl_d1.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_d1.Location = Drawing.Point(14, 49)
        self.lbl_d1.AutoSize = True
        self.card.Controls.Add(self.lbl_d1)

        self.num_d1 = make_num_box(self.card, 206, 46, 86, 0, 5000, 1, 5, font_pool=self._fonts)
        set_num_safe(self.num_d1, float(saved_state.get("fkit_d1", 350.0)))
        self.num_d1.ValueChanged += self._on_ctrl_changed

        self.lbl_n = WinForms.Label()
        self.lbl_n.Text = u"Кількість n:"
        self.lbl_n.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_n.Location = Drawing.Point(306, 49)
        self.lbl_n.AutoSize = True
        self.card.Controls.Add(self.lbl_n)

        self.num_n = make_num_box(self.card, 404, 46, 86, 1, 200, 0, 1, font_pool=self._fonts)
        set_num_safe(self.num_n, float(saved_state.get("fkit_n", 12)))
        self.num_n.ValueChanged += self._on_ctrl_changed

        self.lbl_h = WinForms.Label()
        self.lbl_h.Text = u"Товщина пакета H (мм):"
        self.lbl_h.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_h.Location = Drawing.Point(14, 87)
        self.lbl_h.AutoSize = True
        self.card.Controls.Add(self.lbl_h)

        self.num_h = make_num_box(self.card, 206, 84, 86, 1, 1000, 1, 2, font_pool=self._fonts)
        set_num_safe(self.num_h, float(saved_state.get("fkit_h", 50.0)))
        self.num_h.ValueChanged += self._on_ctrl_changed
        h_tip = u"Відстань між опорними площинами кріплення (сумарна товщина фланців/кришки + прокладки)"
        if hasattr(self.num_h, "panel"):
            for h_sub in (self.num_h.panel, self.num_h.txt, self.num_h.btn_minus, self.num_h.btn_plus):
                if h_sub is not None:
                    self._tooltip.SetToolTip(h_sub, h_tip)
        else:
            self._tooltip.SetToolTip(self.num_h, h_tip)

        self.chk_halfstep = make_checkbox(
            self.card, u"Зсув на півкроку", 306, 86,
            checked=bool(saved_state.get("fkit_halfstep", True)), font_pool=self._fonts
        )
        self.chk_halfstep.CheckedChanged += self._on_ctrl_changed
        self._tooltip.SetToolTip(
            self.chk_halfstep.panel if hasattr(self.chk_halfstep, "panel") else self.chk_halfstep,
            u"Симетрично відносно осей X/Y (як у фланців ГОСТ 12815-80)"
        )

        self.lbl_len = WinForms.Label()
        self.lbl_len.Text = u"Довжина L (мм):"
        self.lbl_len.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_len.Location = Drawing.Point(14, 125)
        self.lbl_len.AutoSize = True
        self.card.Controls.Add(self.lbl_len)

        self.num_len = make_num_box(self.card, 206, 122, 86, 10, 2500, 0, 5, font_pool=self._fonts)
        set_num_safe(self.num_len, float(saved_state.get("fkit_len", 120.0)))
        self.num_len.ValueChanged += self._on_ctrl_changed

        self.chk_len_auto = make_checkbox(
            self.card, u"Автопідбір L", 306, 124,
            checked=bool(saved_state.get("fkit_len_auto", True)), font_pool=self._fonts
        )
        self.chk_len_auto.CheckedChanged += self._on_ctrl_changed

        self.lbl_hint = WinForms.Label()
        self.lbl_hint.Font = self._fonts.get("Segoe UI", 8.0)
        self.lbl_hint.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_hint.Location = Drawing.Point(14, 156)
        self.lbl_hint.Size = Drawing.Size(488, 36)
        self.lbl_hint.AutoEllipsis = True
        self.card.Controls.Add(self.lbl_hint)

        self.card.ResumeLayout(False)

    def _on_rod_changed(self, sender, args):
        if not self._internal_update:
            self._on_change_cb(reload_sizes=True)

    def _on_ctrl_changed(self, sender, args):
        if not self._internal_update:
            self._on_change_cb(reload_sizes=False)

    def set_visible(self, visible):
        vis = bool(visible)
        for ctrl in self._upper_controls:
            ctrl.Visible = vis
        self.card.Visible = vis

    def apply_theme(self):
        update_card_theme(self.card)
        for cb in (self.cb_rod, self.cb_size, self.cb_nw):
            apply_combo_theme(cb)
        for lbl in (self.lbl_rod, self.lbl_size, self.lbl_nw, self.lbl_comp,
                    self.lbl_d1, self.lbl_n, self.lbl_h, self.lbl_len):
            lbl.ForeColor = UITheme.TEXT_PRIMARY
        if self._hint_level == "err":
            self.lbl_hint.ForeColor = UITheme.STATUS_ERR
        elif self._hint_level == "warn":
            self.lbl_hint.ForeColor = UITheme.STATUS_WARN
        elif self._hint_level == "ok":
            self.lbl_hint.ForeColor = UITheme.STATUS_OK
        else:
            self.lbl_hint.ForeColor = UITheme.TEXT_SECONDARY
        for ctrl in (self.num_d1, self.num_n, self.num_h, self.num_len,
                     self.chk_nut1, self.chk_nut2, self.chk_w1, self.chk_w2,
                     self.chk_halfstep, self.chk_len_auto):
            if hasattr(ctrl, "apply_theme"):
                ctrl.apply_theme()
            else:
                ctrl.ForeColor = UITheme.TEXT_PRIMARY

    def selected_rod_id(self):
        idx = self.cb_rod.SelectedIndex
        if 0 <= idx < len(FASTENER_KIT_ROD_PROFILES):
            return FASTENER_KIT_ROD_PROFILES[idx][0]
        return FASTENER_KIT_ROD_PROFILES[0][0]

    def selected_nw_id(self):
        idx = self.cb_nw.SelectedIndex
        if 0 <= idx < len(FASTENER_KIT_NW_STYLES):
            return FASTENER_KIT_NW_STYLES[idx][0]
        return FASTENER_KIT_NW_STYLES[0][0]

    def sync(self, dm, saved_state, reload_sizes=False, restore_state=False):
        """Оновлює типорозміри, підбір гайок/шайб, автодовжину та геометричні перевірки."""
        self._internal_update = True
        try:
            rod_id = self.selected_rod_id()
            nw_id = self.selected_nw_id()

            ftype = u"stud"
            for item in FASTENER_KIT_ROD_PROFILES:
                if item[0] == rod_id:
                    ftype = item[2]
                    break

            if ftype in (u"bolt", u"socket_screw"):
                self.chk_nut1.Enabled = False
                self.chk_nut1.Checked = False
                self.chk_nut2.Text = u"Гайка"
            else:
                self.chk_nut1.Enabled = True
                self.chk_nut2.Text = u"Гайка 2"

            if reload_sizes or (not self.sizes):
                prev_sz = (
                    to_unicode(self.cb_size.SelectedItem)
                    if self.cb_size.SelectedIndex >= 0
                    else u""
                )
                sizes = get_fastener_kit_sizes(dm, rod_id)
                self.sizes = sizes
                fill_combo(self.cb_size, [fmt_decimal_text(s) for s in sizes])
                if sizes:
                    target_sz = to_unicode((saved_state or {}).get("fkit_size", u"")) if restore_state else prev_sz
                    sz_idx = 0
                    if target_sz in sizes:
                        sz_idx = sizes.index(target_sz)
                    else:
                        t_norm = fmt_decimal_text(target_sz)
                        for i, s in enumerate(sizes):
                            if fmt_decimal_text(s) == t_norm:
                                sz_idx = i
                                break
                        else:
                            if u"M20" in sizes:
                                sz_idx = sizes.index(u"M20")
                    self.cb_size.SelectedIndex = sz_idx

            sz_idx = self.cb_size.SelectedIndex
            if sz_idx < 0 or sz_idx >= len(self.sizes):
                self.pack = None
                self._hint_level = "err"
                self.lbl_hint.Text = u"✖ У базі відсутні типорозміри для обраного стрижня."
                self.lbl_hint.ForeColor = UITheme.STATUS_ERR
                self._set_build_enabled(False)
                return False

            size_str = self.sizes[sz_idx]
            has_n1 = bool(self.chk_nut1.Checked) if ftype == u"stud" else False
            has_n2 = bool(self.chk_nut2.Checked)
            has_w1 = bool(self.chk_w1.Checked)
            has_w2 = bool(self.chk_w2.Checked)

            pack = resolve_fastener_kit_rows(dm, size_str, rod_id, nw_id, need_nut=True, need_washer=True)
            self.pack = pack

            bolt_d = pack["d"]
            main_row = pack["main_row"]
            nut_row = pack["nut_row"]
            washer_row = pack["washer_row"]

            m_nut = opt_float(nut_row, u"m", bolt_d * 0.9, allow_zero=False) if nut_row else bolt_d * 0.9
            s_nut = (
                opt_float(nut_row, u"s", bolt_d * 1.5, allow_zero=False) if nut_row
                else opt_float(main_row, u"s", bolt_d * 1.5, allow_zero=False)
            )
            if ftype == u"socket_screw":
                d_head_out = opt_float(main_row, u"dk", bolt_d * 1.5, allow_zero=False)
            elif ftype == u"bolt":
                d_head_out = opt_float(main_row, u"s", bolt_d * 1.5, allow_zero=False) * (2.0 / math.sqrt(3.0))
            else:
                d_head_out = 0.0
            t_w = opt_float(washer_row, u"t", 0.0, allow_zero=True) if washer_row else 0.0
            d_w_out = opt_float(washer_row, u"d_out", 0.0, allow_zero=True) if washer_row else 0.0
            t_w1 = t_w if has_w1 else 0.0
            t_w2 = t_w if has_w2 else 0.0
            # Пріоритетно беремо крок різьби зі стрижня (для узгодження зі шпильками >= M48)
            pitch = opt_float(main_row, u"pitch", 0.0, allow_zero=True) if main_row else 0.0
            if pitch <= 0.0 and nut_row:
                pitch = opt_float(nut_row, u"pitch", 0.0, allow_zero=True)

            d1_val = float(self.num_d1.Value)
            n_cnt = int(round(float(self.num_n.Value)))
            clamp_h = float(self.num_h.Value)
            self.chk_halfstep.Enabled = (n_cnt > 1)

            auto_len = bool(self.chk_len_auto.Checked)
            self.num_len.Enabled = not auto_len
            if auto_len:
                f_len = compute_fastener_kit_auto_length(
                    clamp_h, ftype, has_n1, has_n2, m_nut, t_w1, t_w2, bolt_d, pitch
                )
                set_num_safe(self.num_len, f_len)
            else:
                f_len = float(self.num_len.Value)

            vres = validate_fastener_kit(
                clamp_h, d1_val, n_cnt, f_len, ftype,
                has_n1, has_n2, m_nut, s_nut, t_w1, t_w2, d_w_out, d_head_out=d_head_out
            )
            msg = vres["message"]
            level = vres["level"]
            if vres["ok"] and level == "ok" and pack.get("warnings"):
                msg = u"⚠ " + pack["warnings"][0]
                level = "warn"

            tip_txt = msg
            if pack.get("warnings"):
                extra_w = u"\n".join(pack["warnings"])
                if extra_w not in tip_txt:
                    tip_txt = tip_txt + u"\n" + extra_w

            self.lbl_hint.Text = msg
            self._tooltip.SetToolTip(self.lbl_hint, tip_txt)
            self._hint_level = level if level in ("err", "warn", "ok") else "normal"
            if level == "err":
                self.lbl_hint.ForeColor = UITheme.STATUS_ERR
            elif level == "warn":
                self.lbl_hint.ForeColor = UITheme.STATUS_WARN
            else:
                self.lbl_hint.ForeColor = UITheme.STATUS_OK

            self._set_build_enabled(vres["ok"])
            return vres["ok"]
        except Exception as ex:
            err_u = exc_to_unicode(ex)
            self.lbl_hint.Text = u"✖ " + err_u
            self.lbl_hint.ForeColor = UITheme.STATUS_ERR
            self._tooltip.SetToolTip(self.lbl_hint, err_u)
            self._set_build_enabled(False)
            return False
        finally:
            self._internal_update = False

    def format_params_text(self, label_ctrl):
        """Формує блок розмірів автономного кріпильного вузла для правої колонки."""
        pack = self.pack
        if not pack:
            return u"Розміри: —"

        ftype = pack["type"]
        n_cnt = int(round(float(self.num_n.Value)))
        d1_s = fmt_num_ua(float(self.num_d1.Value))
        h_s = fmt_num_ua(float(self.num_h.Value))
        l_s = fmt_num_ua(float(self.num_len.Value))
        has_n1 = bool(self.chk_nut1.Checked) if ftype == u"stud" else False
        has_n2 = bool(self.chk_nut2.Checked)
        n_nuts_per = (1 if has_n1 else 0) + (1 if has_n2 else 0)
        n_w_per = (1 if self.chk_w1.Checked else 0) + (1 if self.chk_w2.Checked else 0)

        f_word = u"шпилька" if ftype == u"stud" else (u"гвинт" if ftype == u"socket_screw" else u"болт")
        lines = [
            wrap_param_tokens(label_ctrl, [u"Коло: D₁ = {0} мм".format(d1_s), u"n = {0} шт.".format(n_cnt)]),
            u"Товщина затиску: H\u00a0=\u00a0{0}\u00a0мм".format(h_s),
            u"Стрижні: {0}× {1} {2}×{3}".format(n_cnt, f_word, fmt_decimal_text(pack["size"]), l_s),
            wrap_param_tokens(label_ctrl, [
                u"Гайки: {0} шт.".format(n_nuts_per * n_cnt),
                u"Шайби: {0} шт.".format(n_w_per * n_cnt)
            ]),
        ]
        if pack.get("nut_row"):
            nr = pack["nut_row"]
            lines.append(wrap_param_tokens(label_ctrl, [
                u"Гайка: S = {0}".format(fmt_str_ua(nr.get(u"s", u""))),
                u"h = {0} мм".format(fmt_str_ua(nr.get(u"m", u"")))
            ]))
        if pack.get("washer_row") and n_w_per > 0:
            wr = pack["washer_row"]
            lines.append(u"Шайба: Ø{0}×Ø{1}×{2}\u00a0мм".format(
                fmt_str_ua(wr.get(u"d_in", u"")),
                fmt_str_ua(wr.get(u"d_out", u"")),
                fmt_str_ua(wr.get(u"t", u""))
            ))
        return u"\n".join(lines)

    def get_preview_extra(self):
        """Повертає параметри кругового кріплення для 2D-рендерера PartPreviewRenderer."""
        pack = self.pack
        if not pack:
            return None
        ftype = pack["type"]
        bolt_d = pack["d"]
        main_row = pack["main_row"]
        nut_row = pack["nut_row"]
        washer_row = pack["washer_row"]
        return {
            "ftype": ftype,
            "bolt_d": bolt_d,
            "d1_circle": float(self.num_d1.Value),
            "n_count": int(round(float(self.num_n.Value))),
            "clamp_h": float(self.num_h.Value),
            "length": float(self.num_len.Value),
            "has_nut1": bool(self.chk_nut1.Checked) if ftype == u"stud" else False,
            "has_nut2": bool(self.chk_nut2.Checked),
            "has_w1": bool(self.chk_w1.Checked),
            "has_w2": bool(self.chk_w2.Checked),
            "nut_m": opt_float(nut_row, u"m", bolt_d * 0.9, allow_zero=False) if nut_row else bolt_d * 0.9,
            "nut_s": (
                opt_float(nut_row, u"s", bolt_d * 1.5, allow_zero=False) if nut_row
                else opt_float(main_row, u"s", bolt_d * 1.5, allow_zero=False)
            ),
            "bolt_k": opt_float(main_row, u"k", bolt_d * 0.65, allow_zero=False) if main_row else bolt_d * 0.65,
            "head_dk": opt_float(main_row, u"dk", bolt_d * 1.5, allow_zero=False) if main_row else bolt_d * 1.5,
            "washer_t": opt_float(washer_row, u"t", 3.0, allow_zero=True) if washer_row else 3.0,
            "washer_dout": opt_float(washer_row, u"d_out", bolt_d * 1.85, allow_zero=False) if washer_row else bolt_d * 1.85,
        }

    def collect_state(self, saved_state):
        """Повертає налаштування автономного кріплення для збереження в last_state.json."""
        sz_idx = self.cb_size.SelectedIndex
        fkit_size = (
            self.sizes[sz_idx]
            if 0 <= sz_idx < len(self.sizes)
            else to_unicode((saved_state or {}).get("fkit_size", u"M20"))
        )
        return {
            "fkit_rod_profile": self.selected_rod_id(),
            "fkit_nw_style": self.selected_nw_id(),
            "fkit_size": fkit_size,
            "fkit_d1": float(self.num_d1.Value),
            "fkit_n": int(round(float(self.num_n.Value))),
            "fkit_h": float(self.num_h.Value),
            "fkit_len": float(self.num_len.Value),
            "fkit_len_auto": bool(self.chk_len_auto.Checked),
            "fkit_halfstep": bool(self.chk_halfstep.Checked),
            "fkit_nut1": bool(self.chk_nut1.Checked),
            "fkit_nut2": bool(self.chk_nut2.Checked),
            "fkit_w1": bool(self.chk_w1.Checked),
            "fkit_w2": bool(self.chk_w2.Checked),
        }

    def snapshot_build_opts(self, lod):
        """Зчитує параметри масиву кріплення з WinForms-контролів на UI-потоці."""
        sz_idx = self.cb_size.SelectedIndex
        if sz_idx < 0 or sz_idx >= len(self.sizes):
            raise ValueError(u"Оберіть типорозмір кріплення.")
        return {
            "lod": lod,
            "rod_profile_id": self.selected_rod_id(),
            "nw_style_id": self.selected_nw_id(),
            "size": self.sizes[sz_idx],
            "d1_circle": float(self.num_d1.Value),
            "n_count": int(round(float(self.num_n.Value))),
            "clamp_h": float(self.num_h.Value),
            "half_step": bool(self.chk_halfstep.Checked),
            "len_auto": bool(self.chk_len_auto.Checked),
            "length": float(self.num_len.Value),
            "has_nut1": bool(self.chk_nut1.Checked),
            "has_nut2": bool(self.chk_nut2.Checked),
            "has_w1": bool(self.chk_w1.Checked),
            "has_w2": bool(self.chk_w2.Checked),
        }

    def build_and_commit_from_opts(self, dm, opts):
        """Будує 3D-масив кріплення по колу з готового словника параметрів та додає у SpaceClaim."""
        sw = make_stopwatch()
        res = build_fastener_circle(LocalFrame.world(), dm, opts)
        t_build = sw.ElapsedMilliseconds
        sw.Restart()

        CAEHelper.commit_bodies(
            res["group_name"],
            res["items"],
            create_component=True,
            create_ns=False,
            white_color=True,
            pretension_spec=res.get("pretension_spec"),
        )
        t_commit = sw.ElapsedMilliseconds
        print("[BUILD] Total: build={0} ms, commit+color={1} ms".format(t_build, t_commit))
        return res["group_name"]

    def build_and_commit(self, dm, lod):
        """Будує 3D-масив кріплення по колу та додає компонент у дерево SpaceClaim."""
        opts = self.snapshot_build_opts(lod)
        return self.build_and_commit_from_opts(dm, opts)