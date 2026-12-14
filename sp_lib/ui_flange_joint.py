# -*- coding: utf-8 -*-
"""
Контролер картки «ПРОКЛАДКА ТА КРІПЛЕННЯ» для режиму повного фланцевого з'єднання
(фланець + контрфланець + прокладка + болти/шпильки, гайки, шайби).
"""

import clr

clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
import System.Windows.Forms as WinForms
import System.Drawing as Drawing

from sp_lib.core import (
    to_unicode,
    exc_to_unicode,
    fmt_num_ua,
    fmt_str_ua,
    opt_float,
    extract_std_code,
    make_stopwatch,
)
from sp_lib.builders import LocalFrame, CAEHelper
from sp_lib.assembly import (
    FLANGE_FACE_SHORT,
    get_mating_face,
    get_gasket_spec,
    validate_gasket,
    compute_joint_stackup,
    resolve_fastener_rows,
    compute_auto_fastener_length,
    validate_fastener_length,
    build_flange_joint,
)
from sp_lib.preview import UITheme, PartPreviewRenderer
from sp_lib.ui_widgets import (
    WARN_COLOR,
    FontPool,
    create_card,
    update_card_theme,
    style_secondary_btn,
    add_combo_row_pair,
    apply_combo_theme,
    make_num_box,
    make_checkbox,
    set_num_safe,
    fill_combo,
    wrap_param_tokens,
)


# Варіанти кріплення у фланцевому з'єднанні
FASTENER_MODE_ITEMS = [
    (u"stud", u"Шпильки + 2 гайки (ГОСТ 9066 / 9064)"),
    (u"bolt", u"Болти + гайка (ГОСТ 7798 / 5915)"),
    (u"none", u"Без кріплення (тільки фланці)"),
]


class FlangeJointController(object):
    """Інкапсулює UI-контроли, валідацію та побудову повного фланцевого з'єднання."""

    def __init__(self, parent_form, card_x, card_y, saved_state, tooltip,
                 on_change_cb, set_build_enabled_cb, font_pool=None):
        self._tooltip = tooltip
        self._on_change_cb = on_change_cb
        self._set_build_enabled = set_build_enabled_cb
        self._internal_update = False
        self._fonts = font_pool if font_pool is not None else FontPool()
        self._owns_fonts = (font_pool is None)
        self._disposed = False

        self.face_2 = u"1"
        self.gasket_spec = None
        self.fastener_pack = None
        self._mate_ok = True
        self._hint_level = "normal"

        self._build_ui(parent_form, card_x, card_y, saved_state or {})

    def dispose(self):
        if self._disposed:
            return
        self._disposed = True
        for attr in ("num_g_din", "num_g_dout", "num_g_t", "num_fast_len"):
            ctrl = getattr(self, attr, None)
            if ctrl is not None and hasattr(ctrl, "dispose"):
                try:
                    ctrl.dispose()
                except Exception:
                    pass
        if self._owns_fonts:
            self._fonts.dispose()

    def _build_ui(self, parent_form, card_x, card_y, saved_state):
        self.card = create_card(parent_form, card_x, card_y, 516, 220, u"ПРОКЛАДКА ТА КРІПЛЕННЯ", font_pool=self._fonts)

        self.lbl_mate_badge = WinForms.Label()
        self.lbl_mate_badge.Font = self._fonts.get("Segoe UI", 8.2, Drawing.FontStyle.Bold)
        self.lbl_mate_badge.ForeColor = UITheme.ACCENT
        self.lbl_mate_badge.TextAlign = Drawing.ContentAlignment.MiddleRight
        self.lbl_mate_badge.Location = Drawing.Point(212, 8)
        self.lbl_mate_badge.Size = Drawing.Size(290, 20)
        self.lbl_mate_badge.AutoEllipsis = True
        self.card.Controls.Add(self.lbl_mate_badge)
        self.lbl_mate_badge.BringToFront()

        self.chk_gasket = make_checkbox(
            self.card, u"Прокладка між фланцями", 14, 43,
            checked=bool(saved_state.get("joint_has_gasket", True)),
            font_pool=self._fonts, bold=True
        )
        self.chk_gasket.CheckedChanged += self._on_ctrl_changed

        self.btn_gasket_auto = WinForms.Button()
        self.btn_gasket_auto.Text = u"Скинути (Авто)"
        self.btn_gasket_auto.Font = self._fonts.get("Segoe UI", 8.2)
        self.btn_gasket_auto.Location = Drawing.Point(386, 41)
        self.btn_gasket_auto.Size = Drawing.Size(116, 27)
        style_secondary_btn(self.btn_gasket_auto)
        self.btn_gasket_auto.Click += self._on_gasket_auto_click
        self.card.Controls.Add(self.btn_gasket_auto)

        self.lbl_g_din = WinForms.Label()
        self.lbl_g_din.Text = u"d вн:"
        self.lbl_g_din.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_g_din.Location = Drawing.Point(14, 75)
        self.lbl_g_din.AutoSize = True
        self.card.Controls.Add(self.lbl_g_din)

        self.num_g_din = make_num_box(self.card, 56, 72, 88, 1, 5000, 1, 1, font_pool=self._fonts)
        self.num_g_din.ValueChanged += self._on_ctrl_changed

        self.lbl_g_dout = WinForms.Label()
        self.lbl_g_dout.Text = u"d зовн:"
        self.lbl_g_dout.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_g_dout.Location = Drawing.Point(154, 75)
        self.lbl_g_dout.AutoSize = True
        self.card.Controls.Add(self.lbl_g_dout)

        self.num_g_dout = make_num_box(self.card, 210, 72, 88, 2, 5000, 1, 1, font_pool=self._fonts)
        self.num_g_dout.ValueChanged += self._on_ctrl_changed

        self.lbl_g_t = WinForms.Label()
        self.lbl_g_t.Text = u"t (мм):"
        self.lbl_g_t.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_g_t.Location = Drawing.Point(308, 75)
        self.lbl_g_t.AutoSize = True
        self.card.Controls.Add(self.lbl_g_t)

        self.num_g_t = make_num_box(self.card, 410, 72, 92, 0.5, 100, 1, 0.5, font_pool=self._fonts)
        self.num_g_t.ValueChanged += self._on_ctrl_changed

        self.lbl_gasket_hint = WinForms.Label()
        self.lbl_gasket_hint.Font = self._fonts.get("Segoe UI", 8.0)
        self.lbl_gasket_hint.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_gasket_hint.Location = Drawing.Point(14, 100)
        self.lbl_gasket_hint.Size = Drawing.Size(488, 34)
        self.lbl_gasket_hint.AutoEllipsis = True
        self.card.Controls.Add(self.lbl_gasket_hint)

        self.div_j = WinForms.Panel()
        self.div_j.BackColor = UITheme.DIVIDER
        self.div_j.Location = Drawing.Point(14, 138)
        self.div_j.Size = Drawing.Size(488, 1)
        self.card.Controls.Add(self.div_j)

        self.lbl_fast_type, self.cb_fastener_type = add_combo_row_pair(self.card, u"Кріплення:", 148)
        fill_combo(self.cb_fastener_type, [disp for _, disp in FASTENER_MODE_ITEMS])
        saved_ft = to_unicode(saved_state.get("joint_fastener_type", u"stud")).strip().lower()
        ft_idx = 0
        for i, (code, _) in enumerate(FASTENER_MODE_ITEMS):
            if code == saved_ft:
                ft_idx = i
                break
        self.cb_fastener_type.SelectedIndex = ft_idx
        self.cb_fastener_type.SelectedIndexChanged += self._on_ctrl_changed

        self.chk_washers = make_checkbox(
            self.card, u"Шайби під кріплення", 14, 184,
            checked=bool(saved_state.get("joint_has_washers", True)),
            font_pool=self._fonts
        )
        self.chk_washers.CheckedChanged += self._on_ctrl_changed

        self.lbl_fast_len = WinForms.Label()
        self.lbl_fast_len.Text = u"L (мм):"
        self.lbl_fast_len.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_fast_len.Location = Drawing.Point(216, 185)
        self.lbl_fast_len.AutoSize = True
        self.card.Controls.Add(self.lbl_fast_len)

        self.num_fast_len = make_num_box(self.card, 274, 182, 94, 20, 2000, 0, 5, font_pool=self._fonts)
        set_num_safe(self.num_fast_len, float(saved_state.get("joint_fastener_len", 100.0)))
        self.num_fast_len.ValueChanged += self._on_ctrl_changed

        self.chk_fast_len_auto = make_checkbox(
            self.card, u"Авто L", 380, 184,
            checked=bool(saved_state.get("joint_len_auto", True)),
            font_pool=self._fonts
        )
        self.chk_fast_len_auto.CheckedChanged += self._on_ctrl_changed

        self.card.ResumeLayout(False)

    def _on_ctrl_changed(self, sender, args):
        if not self._internal_update:
            self._on_change_cb(reset_gasket=False)

    def _on_gasket_auto_click(self, sender, args):
        if not self._internal_update:
            self._on_change_cb(reset_gasket=True)

    def set_visible(self, visible):
        self.card.Visible = bool(visible)

    def apply_theme(self):
        update_card_theme(self.card)
        self.div_j.BackColor = UITheme.DIVIDER
        style_secondary_btn(self.btn_gasket_auto)
        apply_combo_theme(self.cb_fastener_type)
        for lbl in (self.lbl_g_din, self.lbl_g_dout, self.lbl_g_t):
            lbl.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_mate_badge.ForeColor = UITheme.ACCENT if self._mate_ok else UITheme.STATUS_ERR
        if self._hint_level == "err":
            self.lbl_gasket_hint.ForeColor = UITheme.STATUS_ERR
        elif self._hint_level == "warn":
            self.lbl_gasket_hint.ForeColor = UITheme.STATUS_WARN
        elif self._hint_level == "ok":
            self.lbl_gasket_hint.ForeColor = UITheme.STATUS_OK
        else:
            self.lbl_gasket_hint.ForeColor = UITheme.TEXT_SECONDARY
        for lbl in (self.lbl_fast_type, self.lbl_fast_len):
            lbl.ForeColor = UITheme.TEXT_PRIMARY
        for ctrl in (self.num_g_din, self.num_g_dout, self.num_g_t, self.num_fast_len,
                     self.chk_gasket, self.chk_washers, self.chk_fast_len_auto):
            if hasattr(ctrl, "apply_theme"):
                ctrl.apply_theme()
            else:
                ctrl.ForeColor = UITheme.TEXT_PRIMARY

    def selected_fastener_code(self):
        idx = self.cb_fastener_type.SelectedIndex
        if 0 <= idx < len(FASTENER_MODE_ITEMS):
            return FASTENER_MODE_ITEMS[idx][0]
        return u"stud"

    def sync(self, dm, row, face_1, reset_gasket=False):
        """Оновлює парне виконання, прокладку, кріплення, підказки та стан кнопки «Побудувати»."""
        if row is None:
            return False

        self._internal_update = True
        try:
            face_2, mate_err = get_mating_face(row, face_1)
            if mate_err:
                self.face_2 = face_1
                self.gasket_spec = None
                self.fastener_pack = None
                self._mate_ok = False
                self._hint_level = "err"
                self.lbl_mate_badge.Text = u"Немає пари для вик. " + to_unicode(face_1)
                self.lbl_mate_badge.ForeColor = UITheme.STATUS_ERR
                self.lbl_gasket_hint.Text = u"✖ " + mate_err
                self.lbl_gasket_hint.ForeColor = UITheme.STATUS_ERR
                self._tooltip.SetToolTip(self.lbl_gasket_hint, mate_err)
                self._set_build_enabled(False)
                return False

            self._mate_ok = True
            self.face_2 = face_2
            s1 = FLANGE_FACE_SHORT.get(face_1, face_1)
            s2 = FLANGE_FACE_SHORT.get(face_2, face_2)
            badge_txt = (
                u"Вик. {0} ↔ {1} ({2})".format(face_1, face_2, s1)
                if face_1 == face_2
                else u"Вик. {0} ({1}) ↔ {2} ({3})".format(face_1, s1, face_2, s2)
            )
            self.lbl_mate_badge.Text = badge_txt
            self.lbl_mate_badge.ForeColor = UITheme.ACCENT
            self._tooltip.SetToolTip(self.lbl_mate_badge, badge_txt)

            g_spec = get_gasket_spec(row, face_1, face_2)
            self.gasket_spec = g_spec
            self.lbl_g_t.Text = g_spec["t_label"] + u":"

            if reset_gasket:
                set_num_safe(self.num_g_din, g_spec["default_din"])
                set_num_safe(self.num_g_dout, g_spec["default_dout"])
                set_num_safe(self.num_g_t, g_spec["default_t"])

            has_gasket = bool(self.chk_gasket.Checked)
            self.num_g_din.Enabled = has_gasket
            self.num_g_dout.Enabled = has_gasket
            self.num_g_t.Enabled = has_gasket
            self.btn_gasket_auto.Enabled = has_gasket

            g_din = float(self.num_g_din.Value)
            g_dout = float(self.num_g_dout.Value)
            g_t = float(self.num_g_t.Value)

            joint_ok = True
            hint_msg = u"Без прокладки (стик метал-метал)"
            hint_col = UITheme.TEXT_SECONDARY

            if has_gasket:
                vres = validate_gasket(g_spec, g_din, g_dout, g_t)
                joint_ok = vres["ok"]
                hint_msg = vres["message"]
                if vres["level"] == "err":
                    hint_col = UITheme.STATUS_ERR
                elif vres["level"] == "warn":
                    hint_col = UITheme.STATUS_WARN
                else:
                    hint_col = UITheme.STATUS_OK

            stack = compute_joint_stackup(row, face_1, face_2, has_gasket, g_t)
            if joint_ok and stack["rim_gap"] < -1e-4:
                joint_ok = False
                t_need = round(max(0.5, g_t - stack["rim_gap"]), 1)
                hint_msg = u"✖ Перекриття буртиків фланців! Збільште товщину прокладки до t ≥ {0} мм.".format(
                    fmt_num_ua(t_need)
                )
                hint_col = UITheme.STATUS_ERR

            ftype = self.selected_fastener_code()
            has_w = bool(self.chk_washers.Checked)
            use_fast = (ftype != u"none")
            self.chk_washers.Enabled = use_fast
            self.chk_fast_len_auto.Enabled = use_fast
            self.num_fast_len.Enabled = use_fast and (not bool(self.chk_fast_len_auto.Checked))

            bolt_d = opt_float(row, u"bolt", 16.0, allow_zero=False)
            f_pack = resolve_fastener_rows(dm, bolt_d, ftype, has_w)
            self.fastener_pack = f_pack

            if use_fast:
                main_row = f_pack["main_row"]
                nut_row = f_pack["nut_row"]
                washer_row = f_pack["washer_row"]
                m_nut = opt_float(nut_row, u"m", bolt_d * 0.9, allow_zero=False) if nut_row else bolt_d * 0.9
                t_w = opt_float(washer_row, u"t", 0.0, allow_zero=True) if (has_w and washer_row) else 0.0
                # Пріоритетно беремо крок різьби зі стрижня (важливо для шпильок ГОСТ 9066 >= M48)
                pitch = opt_float(main_row, u"pitch", 0.0, allow_zero=True) if main_row else 0.0
                if pitch <= 0.0 and nut_row:
                    pitch = opt_float(nut_row, u"pitch", 0.0, allow_zero=True)

                if bool(self.chk_fast_len_auto.Checked):
                    auto_l = compute_auto_fastener_length(stack["clamp_len"], ftype, m_nut, t_w, bolt_d, pitch)
                    set_num_safe(self.num_fast_len, auto_l)

                len_ok, len_err = validate_fastener_length(
                    float(self.num_fast_len.Value), stack["clamp_len"], ftype, m_nut, t_w
                )
                if not len_ok:
                    joint_ok = False
                    hint_msg = u"✖ " + len_err
                    hint_col = UITheme.STATUS_ERR
                elif joint_ok and f_pack.get("warnings") and hint_col != UITheme.STATUS_WARN:
                    hint_msg = u"⚠ " + f_pack["warnings"][0]
                    hint_col = UITheme.STATUS_WARN

            tip_txt = hint_msg
            if f_pack and f_pack.get("warnings"):
                extra_w = u"\n".join(f_pack["warnings"])
                if extra_w not in tip_txt:
                    tip_txt = tip_txt + u"\n" + extra_w
            self.lbl_gasket_hint.Text = hint_msg
            self.lbl_gasket_hint.ForeColor = hint_col
            if hint_col == UITheme.STATUS_ERR:
                self._hint_level = "err"
            elif hint_col == UITheme.STATUS_WARN:
                self._hint_level = "warn"
            elif hint_col == UITheme.STATUS_OK:
                self._hint_level = "ok"
            else:
                self._hint_level = "normal"
            self._tooltip.SetToolTip(self.lbl_gasket_hint, tip_txt)
            self._set_build_enabled(joint_ok)
            return joint_ok
        except Exception as ex:
            err_u = exc_to_unicode(ex)
            self.lbl_gasket_hint.Text = u"✖ " + err_u
            self.lbl_gasket_hint.ForeColor = UITheme.STATUS_ERR
            self._tooltip.SetToolTip(self.lbl_gasket_hint, err_u)
            self._set_build_enabled(False)
            return False
        finally:
            self._internal_update = False

    def format_params_text(self, label_ctrl, row, flange_type, pipe_stub_opts=None):
        """Формує багаторядковий блок розмірів фланцевого з'єднання для правої колонки."""
        fl_tokens = [
            u"D = {0}".format(fmt_str_ua(row.get(u"D", u""))),
            u"D₁ = {0}".format(fmt_str_ua(row.get(u"D1", u""))),
            u"b = {0}".format(fmt_str_ua(row.get(u"b", u""))),
            u"Ø отв. = {0}".format(fmt_str_ua(row.get(u"bore", u""))),
        ]
        lines = [u"Фланці (мм):\n" + wrap_param_tokens(label_ctrl, fl_tokens)]
        if flange_type == "weld_neck" and to_unicode(row.get(u"h4", u"")).strip():
            neck_tokens = [
                u"h₄ = {0}".format(fmt_str_ua(row.get(u"h4", u""))),
                u"Dm = {0}".format(fmt_str_ua(row.get(u"Dm", u""))),
                u"Dn = {0}".format(fmt_str_ua(row.get(u"Dn", u""))),
            ]
            lines.append(u"Комір: " + wrap_param_tokens(label_ctrl, neck_tokens))

        if self.chk_gasket.Checked:
            lines.append(u"Прокладка: Ø{0}×Ø{1}×{2}\u00a0мм".format(
                fmt_num_ua(float(self.num_g_din.Value)),
                fmt_num_ua(float(self.num_g_dout.Value)),
                fmt_num_ua(float(self.num_g_t.Value))
            ))
        else:
            lines.append(u"Прокладка: відсутня")

        if isinstance(pipe_stub_opts, dict) and pipe_stub_opts.get("has_pipe_stub"):
            d_p = pipe_stub_opts.get("pipe_od", 0.0)
            lines.append(u"Патрубки: 2× Ø{0}×{1}, L={2}\u00a0мм".format(
                fmt_num_ua(d_p),
                fmt_num_ua(pipe_stub_opts.get("pipe_wall_t", 4.0)),
                fmt_num_ua(pipe_stub_opts.get("pipe_length", 100.0))
            ))

        ftype = self.selected_fastener_code()
        n_str = fmt_str_ua(row.get(u"n", u""))
        bolt_str = fmt_str_ua(row.get(u"bolt", u""))
        if ftype == u"none":
            lines.append(u"Кріплення: не будується")
        else:
            f_word = u"шпилька" if ftype == u"stud" else u"болт"
            n_int = int(round(PartPreviewRenderer._safe_num(row, u"n", 4.0)))
            n_nuts = 2 * n_int if ftype == u"stud" else n_int
            n_wash = 2 * n_int if self.chk_washers.Checked else 0
            lines.append(u"Кріплення: {0}× {1} M{2}×{3}".format(
                n_str, f_word, bolt_str, fmt_num_ua(float(self.num_fast_len.Value))
            ))
            lines.append(wrap_param_tokens(label_ctrl, [
                u"Гайки: {0} шт.".format(n_nuts),
                u"Шайби: {0} шт.".format(n_wash)
            ]))
        return u"\n".join(lines)

    def get_preview_extra(self, row, face_1, pipe_stub_opts=None):
        """Повертає параметри з'єднання для 2D-рендерера PartPreviewRenderer."""
        bolt_d = opt_float(row, u"bolt", 16.0, allow_zero=False)
        pack = self.fastener_pack or {}
        main_r = pack.get("main_row")
        nut_r = pack.get("nut_row")
        wash_r = pack.get("washer_row")
        extra = {
            "face_id": face_1,
            "joint_mode": True,
            "face_2": self.face_2,
            "has_gasket": bool(self.chk_gasket.Checked),
            "gasket_d_in": float(self.num_g_din.Value),
            "gasket_d_out": float(self.num_g_dout.Value),
            "gasket_t": float(self.num_g_t.Value),
            "fastener_type": self.selected_fastener_code(),
            "has_washers": bool(self.chk_washers.Checked),
            "fastener_length": float(self.num_fast_len.Value),
            "nut_m": opt_float(nut_r, u"m", bolt_d * 0.9, allow_zero=False) if nut_r else bolt_d * 0.9,
            "nut_s": opt_float(nut_r, u"s", bolt_d * 1.5, allow_zero=False) if nut_r else bolt_d * 1.5,
            "bolt_k": opt_float(main_r, u"k", bolt_d * 0.65, allow_zero=False) if main_r else bolt_d * 0.65,
            "washer_t": opt_float(wash_r, u"t", 3.0, allow_zero=True) if wash_r else 3.0,
            "washer_dout": opt_float(wash_r, u"d_out", bolt_d * 1.85, allow_zero=False) if wash_r else bolt_d * 1.85,
        }
        if isinstance(pipe_stub_opts, dict):
            extra["has_pipe_stub"] = bool(pipe_stub_opts.get("has_pipe_stub", False))
            extra["pipe_wall_t"] = float(pipe_stub_opts.get("pipe_wall_t", 4.0))
            extra["pipe_length"] = float(pipe_stub_opts.get("pipe_length", 100.0))
        return extra

    def collect_state(self):
        """Повертає налаштування фланцевого з'єднання для збереження в last_state.json."""
        return {
            "joint_has_gasket": bool(self.chk_gasket.Checked),
            "joint_fastener_type": self.selected_fastener_code(),
            "joint_has_washers": bool(self.chk_washers.Checked),
            "joint_len_auto": bool(self.chk_fast_len_auto.Checked),
            "joint_fastener_len": float(self.num_fast_len.Value),
        }

    def snapshot_build_opts(self, std_meta, face_1, lod, pipe_stub_opts=None):
        """Зчитує параметри фланцевого з'єднання з WinForms-контролів на UI-потоці."""
        opts = {
            "lod": lod,
            "flange_type": to_unicode(std_meta.get("flange_type", u"flat")),
            "face": face_1,
            "has_gasket": bool(self.chk_gasket.Checked),
            "gasket_d_in": float(self.num_g_din.Value),
            "gasket_d_out": float(self.num_g_dout.Value),
            "gasket_t": float(self.num_g_t.Value),
            "fastener_type": self.selected_fastener_code(),
            "has_washers": bool(self.chk_washers.Checked),
            "fastener_len_auto": bool(self.chk_fast_len_auto.Checked),
            "fastener_length": float(self.num_fast_len.Value),
        }
        if isinstance(pipe_stub_opts, dict):
            opts["has_pipe_stub"] = bool(pipe_stub_opts.get("has_pipe_stub", False))
            opts["pipe_wall_t"] = float(pipe_stub_opts.get("pipe_wall_t", 4.0))
            opts["pipe_length"] = float(pipe_stub_opts.get("pipe_length", 100.0))
        return opts

    def build_and_commit_from_opts(self, dm, std_meta, row, opts):
        """Будує 3D-збірку фланцевого з'єднання з готового словника параметрів та додає у SpaceClaim."""
        sw = make_stopwatch()
        res = build_flange_joint(LocalFrame.world(), dm, row, opts)
        t_build = sw.ElapsedMilliseconds
        sw.Restart()

        std_code = extract_std_code(std_meta)
        asm_name = u"Фланцеве_з'єднання_{0}_Вик{1}-{2}_{3}".format(
            to_unicode(row["size"]),
            to_unicode(res["face_1"]),
            to_unicode(res["face_2"]),
            std_code,
        ).replace(u" ", u"_")

        CAEHelper.commit_assembly(
            asm_name,
            res["main_items"],
            res["fastener_items"],
            pretension_spec=res.get("pretension_spec"),
        )
        t_commit = sw.ElapsedMilliseconds
        print("[BUILD] Total: build={0} ms, commit+color={1} ms".format(t_build, t_commit))
        return asm_name

    def build_and_commit(self, dm, std_meta, row, face_1, lod, pipe_stub_opts=None):
        """Будує 3D-збірку фланцевого з'єднання та додає її у дерево SpaceClaim."""
        opts = self.snapshot_build_opts(std_meta, face_1, lod, pipe_stub_opts=pipe_stub_opts)
        return self.build_and_commit_from_opts(dm, std_meta, row, opts)