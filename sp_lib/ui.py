# -*- coding: utf-8 -*-
"""
Головне вікно (StandardPartsForm) та точка входу сесії (run_app) для StandardParts_SC (v0.16.0).
Координує розділи каталогу, глобальний швидкий пошук (Ctrl+F), одиночні стандартні вироби
(кріплення, фланці з патрубками, труби, відводи, переходи, трійники, заглушки, днища, металопрокат),
контролер фланцевого з'єднання (ui_flange_joint) та контролер кругового кріплення (ui_fastener_kit).
"""

import math
import traceback
import clr

clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
import System
import System.IO as IO
import System.Windows.Forms as WinForms
import System.Drawing as Drawing

from sp_lib import core as _core
from sp_lib.core import (
    APP_TITLE,
    DEFAULT_BASE_DIR,
    to_unicode,
    fmt_num_ua,
    fmt_str_ua,
    fmt_decimal_text,
    opt_float,
    make_part_group_name,
    startup_mark,
    make_stopwatch,
    get_cache_dir,
    sync_data_to_cache,
    StateManager,
)
from sp_lib.data import DataManager, get_flange_face_options
from sp_lib.builders import (
    LocalFrame,
    FASTENER_BUILDERS,
    BUILDER_REGISTRY,
    CAEHelper,
    get_flange_default_pipe_wall,
)
from sp_lib.preview import UITheme, PartPreviewRenderer
from sp_lib.ui_widgets import (
    create_card,
    style_secondary_btn,
    style_header_btn,
    style_toggle_pair,
    add_combo_row_pair,
    make_num_box,
    set_num_safe,
    fill_combo,
    wrap_param_tokens,
)
from sp_lib.ui_flange_joint import FlangeJointController
from sp_lib.ui_fastener_kit import FASTENER_KIT_CATEGORY, FastenerKitController
from sp_lib.ui_search import SearchBarController


# Кеш DataManager у пам'яті сесії SpaceClaim (миттєвий повторний запуск вікна)
_SESSION_DM = None
_SESSION_CACHE_DIR = None

ELBOW_ANGLE_ITEMS = [
    (90.0, u"90°"),
    (45.0, u"45°"),
    (60.0, u"60°"),
    (30.0, u"30°"),
    (180.0, u"180°"),
]

ROLLED_BUILDERS = ("steel_channel", "steel_bent_channel", "steel_ibeam", "steel_angle", "steel_rect_tube", "steel_bar")
SINGLE_WALL_BUILDERS = ("elliptical_cap", "elliptical_head", "standalone_gasket")

VARIANT_OPTIONS_BY_BUILDER = {
    "eccentric_reducer": (u"Вирівнювання:", [
        (u"bottom", u"По нижній твірній (-Y)"),
        (u"top", u"По верхній твірній (+Y)"),
        (u"right", u"По осі +X"),
        (u"left", u"По осі -X"),
    ]),
    "parallel_key": (u"Виконання:", [
        (u"A", u"Вик. А — Скруглені торці"),
        (u"B", u"Вик. Б — Плоскі торці"),
    ]),
    "rolling_bearing": (u"Модель МСЕ:", [
        (u"solid", u"Суцільний блок (МСЕ / Joint)"),
        (u"rings_block", u"Кільця + блок кочення (3 тіла)"),
        (u"detailed", u"Детальний (кільця + кульки)"),
    ]),
    "instrument_boss": (u"Основа:", [
        (u"straight", u"Пряма (90°)"),
        (u"angled45", u"Скошена (45°)"),
    ]),
}

AUX_CHECKBOX_BY_BUILDER = {
    "anchor_bolt": (u"Комплект гайок і шайби", u"Розріз під Bolt Pretension"),
    "pipe_clamp": (u"Комплект гайок і шайб", None),
    "lifting_lug": (u"Підкладний лист", None),
    "vessel_lug": (u"Підкладний лист на корпус", None),
    "saddle_support": (u"Підкладний лист на обичайку", None),
}


class StandardPartsForm(object):
    def __init__(self, data_manager, source_base_dir, saved_state, init_warning=None, is_local_mode=False):
        self.dm = data_manager
        self.source_base_dir = to_unicode(source_base_dir)
        self.saved_state = saved_state or {}
        self._init_warning = init_warning
        self._is_local_mode = bool(is_local_mode)
        self._default_status_text = (
            u"Локальний режим бази: " + self.source_base_dir
            if self._is_local_mode
            else u"Локальний кеш активний (натисніть 'Оновити' для синхронізації з базою)"
        )

        self.current_group = u""
        self._group_buttons = []
        self.current_standards = []
        self.current_std_meta = None
        self.current_rows = []
        self.current_flange_pipes = []
        self.current_flange_pn_options = []
        self.current_flange_face_options = []
        self.current_flange_row = None

        self.flange_joint_mode = bool(self.saved_state.get("flange_joint_mode", False))
        self.fastener_kit_mode = False
        self.lod = "FULL" if self.saved_state.get("lod") == "FULL" else "FEA"
        self._is_loading = True
        self._initial_populated = False

        self.form = WinForms.Form()
        startup_mark("WinForms.Form() instance")

        self._init_ui()
        startup_mark("UI controls build")
        self.form.Shown += self._on_form_shown

    def show_dialog(self):
        return self.form.ShowDialog()

    def _set_status(self, text, color=None):
        self.lbl_status.ForeColor = color if color is not None else UITheme.TEXT_SECONDARY
        self.lbl_status.Text = to_unicode(text)

    def _set_build_enabled(self, enabled):
        self.btn_build.Enabled = bool(enabled)

    def _update_combo_tooltip(self, cb):
        """Призначає ToolTip із повним текстом вибраного пункту для вузького ComboBox."""
        try:
            txt = to_unicode(cb.SelectedItem) if cb.SelectedIndex >= 0 else u""
            self.tooltip.SetToolTip(cb, txt)
        except Exception:
            pass

    def _current_flange_face_id(self):
        idx = self.cb_flange_face.SelectedIndex
        if 0 <= idx < len(self.current_flange_face_options):
            return self.current_flange_face_options[idx][0]
        return u"0"

    def _selected_elbow_angle(self):
        idx = self.cb_elbow_angle.SelectedIndex
        if 0 <= idx < len(ELBOW_ANGLE_ITEMS):
            return float(ELBOW_ANGLE_ITEMS[idx][0])
        return 90.0

    def _get_flange_pipe_stub_opts(self):
        """Повертає словник параметрів короткого патрубка до фланця."""
        row = self.current_flange_row
        d_out = 0.0
        if row is not None:
            h4_val = opt_float(row, u"h4", 0.0, allow_zero=True)
            dn_val = opt_float(row, u"Dn", 0.0, allow_zero=True)
            bore = opt_float(row, u"bore", 0.0, allow_zero=True)
            pipe_od = opt_float(row, u"pipe_od", dn_val if dn_val > 0.0 else bore, allow_zero=True)
            d_out = (dn_val if dn_val > 0.0 else pipe_od) if h4_val > 0.0 else min(pipe_od, bore)
        return {
            "has_pipe_stub": bool(self.chk_fl_pipe.Checked),
            "pipe_wall_t": float(self.num_fl_pipe_s.Value),
            "pipe_length": float(self.num_fl_pipe_l.Value),
            "pipe_od": d_out,
        }

    # ==========================================================================
    # ІНІЦІАЛІЗАЦІЯ ІНТЕРФЕЙСУ (WINFORMS)
    # ==========================================================================
    def _init_ui(self):
        f = self.form
        f.SuspendLayout()
        f.Text = APP_TITLE
        f.ClientSize = Drawing.Size(828, 546)
        f.BackColor = UITheme.BG_APP
        f.FormBorderStyle = WinForms.FormBorderStyle.FixedDialog
        f.MaximizeBox = False
        f.MinimizeBox = False
        f.StartPosition = WinForms.FormStartPosition.CenterScreen
        f.Font = Drawing.Font("Segoe UI", 9.0)
        f.KeyPreview = True
        f.KeyDown += self._on_form_keydown
        f.FormClosing += self._on_form_closing

        self.tooltip = WinForms.ToolTip()
        self._font_lod_normal = Drawing.Font("Segoe UI", 9.0)
        self._font_lod_bold = Drawing.Font("Segoe UI", 9.0, Drawing.FontStyle.Bold)
        self._font_mode_normal = Drawing.Font("Segoe UI", 8.2)
        self._font_mode_bold = Drawing.Font("Segoe UI", 8.2, Drawing.FontStyle.Bold)
        self._font_grp_normal = Drawing.Font("Segoe UI", 8.6)
        self._font_grp_bold = Drawing.Font("Segoe UI", 8.6, Drawing.FontStyle.Bold)

        # --- 1. Верхня шапка (Header) ---
        self.pnl_hdr = WinForms.Panel()
        self.pnl_hdr.SuspendLayout()
        self.pnl_hdr.BackColor = UITheme.BG_HEADER
        self.pnl_hdr.Location = Drawing.Point(0, 0)
        self.pnl_hdr.Size = Drawing.Size(828, 58)
        f.Controls.Add(self.pnl_hdr)

        lbl_brand = WinForms.Label()
        lbl_brand.Text = u"StandardParts SC"
        lbl_brand.Font = Drawing.Font("Segoe UI", 12.5, Drawing.FontStyle.Bold)
        lbl_brand.ForeColor = Drawing.Color.White
        lbl_brand.Location = Drawing.Point(16, 8)
        lbl_brand.AutoSize = True
        self.pnl_hdr.Controls.Add(lbl_brand)

        lbl_sub = WinForms.Label()
        lbl_sub.Text = u"Генератор стандартних виробів для Ansys SpaceClaim"
        lbl_sub.Font = Drawing.Font("Segoe UI", 8.2)
        lbl_sub.ForeColor = UITheme.TEXT_HEADER_SUB
        lbl_sub.Location = Drawing.Point(17, 34)
        lbl_sub.AutoSize = True
        self.pnl_hdr.Controls.Add(lbl_sub)

        self.btn_browse = WinForms.Button()
        self.btn_browse.Text = u"Папка бази..."
        self.btn_browse.Location = Drawing.Point(592, 15)
        self.btn_browse.Size = Drawing.Size(118, 28)
        style_header_btn(self.btn_browse)
        self.btn_browse.Click += self._on_browse_click
        self.pnl_hdr.Controls.Add(self.btn_browse)

        self.btn_reload = WinForms.Button()
        self.btn_reload.Text = u"Оновити"
        self.btn_reload.Location = Drawing.Point(718, 15)
        self.btn_reload.Size = Drawing.Size(94, 28)
        style_header_btn(self.btn_reload)
        self.btn_reload.Click += self._on_reload_click
        self.pnl_hdr.Controls.Add(self.btn_reload)
        self.pnl_hdr.ResumeLayout(False)

        self.accent_bar = WinForms.Panel()
        self.accent_bar.BackColor = UITheme.ACCENT
        self.accent_bar.Location = Drawing.Point(0, 58)
        self.accent_bar.Size = Drawing.Size(828, 3)
        f.Controls.Add(self.accent_bar)

        # --- 1b. Панель розділів (Кріплення / Трубопроводи та фланці / Металопрокат) + Пошук ---
        self.pnl_groups = WinForms.Panel()
        self.pnl_groups.SuspendLayout()
        self.pnl_groups.BackColor = Drawing.Color.White
        self.pnl_groups.Location = Drawing.Point(0, 61)
        self.pnl_groups.Size = Drawing.Size(828, 42)
        f.Controls.Add(self.pnl_groups)

        self.grp_bot = WinForms.Panel()
        self.grp_bot.BackColor = UITheme.CARD_BORDER
        self.grp_bot.Location = Drawing.Point(0, 41)
        self.grp_bot.Size = Drawing.Size(828, 1)
        self.pnl_groups.Controls.Add(self.grp_bot)

        self.flp_groups = WinForms.FlowLayoutPanel()
        self.flp_groups.FlowDirection = WinForms.FlowDirection.LeftToRight
        self.flp_groups.WrapContents = False
        self.flp_groups.Location = Drawing.Point(12, 5)
        self.flp_groups.Size = Drawing.Size(520, 34)
        self.flp_groups.BackColor = Drawing.Color.White
        self.pnl_groups.Controls.Add(self.flp_groups)

        # Контролер глобального пошуку праворуч у панелі розділів (Ctrl+F)
        self.search_ctrl = SearchBarController(
            f, self.pnl_groups, self.dm,
            self._get_search_context, self._apply_search_result,
            None, None
        )
        self.pnl_groups.ResumeLayout(False)

        # --- 2. Прокручувана центральна область (під 125–150% DPI) ---
        self.pnl_scroll = WinForms.Panel()
        self.pnl_scroll.SuspendLayout()
        self.pnl_scroll.BackColor = UITheme.BG_APP
        self.pnl_scroll.Location = Drawing.Point(0, 103)
        self.pnl_scroll.Size = Drawing.Size(828, 385)
        self.pnl_scroll.AutoScroll = True
        f.Controls.Add(self.pnl_scroll)

        # --- 2a. Ліва колонка: Картка параметрів виробу ---
        self.card_part = create_card(self.pnl_scroll, 16, 12, 492, 268, u"ПАРАМЕТРИ ВИРОБУ")

        # Перемикач режиму фланців (Одиночний / З'єднання) у шапці картки
        self.btn_flange_single = WinForms.Button()
        self.btn_flange_single.Text = u"Одиночний"
        self.btn_flange_single.Location = Drawing.Point(264, 5)
        self.btn_flange_single.Size = Drawing.Size(104, 28)
        self.btn_flange_single.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_flange_single.Cursor = WinForms.Cursors.Hand
        self.btn_flange_single.Visible = False
        self.btn_flange_single.Click += self._on_flange_single_click
        self.card_part.Controls.Add(self.btn_flange_single)

        self.btn_flange_joint = WinForms.Button()
        self.btn_flange_joint.Text = u"З'єднання"
        self.btn_flange_joint.Location = Drawing.Point(374, 5)
        self.btn_flange_joint.Size = Drawing.Size(104, 28)
        self.btn_flange_joint.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_flange_joint.Cursor = WinForms.Cursors.Hand
        self.btn_flange_joint.Visible = False
        self.btn_flange_joint.Click += self._on_flange_joint_click
        self.card_part.Controls.Add(self.btn_flange_joint)
        self._update_flange_mode_buttons()

        self.lbl_category, self.cb_category = add_combo_row_pair(self.card_part, u"Категорія:", 46)
        self.lbl_standard, self.cb_standard = add_combo_row_pair(self.card_part, u"Стандарт:", 84)
        self.lbl_size, self.cb_size = add_combo_row_pair(self.card_part, u"Типорозмір:", 122)

        # Довжина (для болтів, гвинтів, шпильок, труб, металопрокату)
        self.lbl_len = WinForms.Label()
        self.lbl_len.Text = u"Довжина L (мм):"
        self.lbl_len.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_len.Location = Drawing.Point(14, 163)
        self.lbl_len.AutoSize = True
        self.card_part.Controls.Add(self.lbl_len)

        self.num_length = make_num_box(self.card_part, 150, 160, 124, 5, 20000, 1, 5)
        set_num_safe(self.num_length, 80.0)
        self.num_length.ValueChanged += self._on_length_changed

        # Параметри відводів / труб / переходів / трійників / заглушок / днищ
        self.lbl_elbow_ang = WinForms.Label()
        self.lbl_elbow_ang.Text = u"Кут згину θ:"
        self.lbl_elbow_ang.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_elbow_ang.Location = Drawing.Point(14, 163)
        self.lbl_elbow_ang.AutoSize = True
        self.card_part.Controls.Add(self.lbl_elbow_ang)

        self.cb_elbow_angle = WinForms.ComboBox()
        self.cb_elbow_angle.DropDownStyle = WinForms.ComboBoxStyle.DropDownList
        self.cb_elbow_angle.FlatStyle = WinForms.FlatStyle.System
        self.cb_elbow_angle.Location = Drawing.Point(122, 160)
        self.cb_elbow_angle.Size = Drawing.Size(112, 24)
        fill_combo(self.cb_elbow_angle, [disp for _, disp in ELBOW_ANGLE_ITEMS])
        saved_ang = float(self.saved_state.get("elbow_angle", 90.0))
        ang_idx = 0
        for i, (val_a, _) in enumerate(ELBOW_ANGLE_ITEMS):
            if abs(val_a - saved_ang) < 0.1:
                ang_idx = i
                break
        self.cb_elbow_angle.SelectedIndex = ang_idx
        self.cb_elbow_angle.SelectedIndexChanged += self._on_fitting_param_changed
        self.card_part.Controls.Add(self.cb_elbow_angle)

        self.lbl_wall_t = WinForms.Label()
        self.lbl_wall_t.Text = u"Стінка T (мм):"
        self.lbl_wall_t.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_wall_t.Location = Drawing.Point(252, 163)
        self.lbl_wall_t.AutoSize = True
        self.card_part.Controls.Add(self.lbl_wall_t)

        self.num_wall_t = make_num_box(self.card_part, 366, 160, 88, 0.5, 100, 1, 0.5)
        set_num_safe(self.num_wall_t, 4.0)
        self.num_wall_t.ValueChanged += self._on_fitting_param_changed

        self.lbl_wall_t1 = WinForms.Label()
        self.lbl_wall_t1.Text = u"Стінка T₁ (мм):"
        self.lbl_wall_t1.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_wall_t1.Location = Drawing.Point(252, 163)
        self.lbl_wall_t1.AutoSize = True
        self.card_part.Controls.Add(self.lbl_wall_t1)

        self.num_wall_t1 = make_num_box(self.card_part, 374, 160, 88, 0.5, 100, 1, 0.5)
        set_num_safe(self.num_wall_t1, 3.5)
        self.num_wall_t1.ValueChanged += self._on_fitting_param_changed

        self.lbl_wall_hint = WinForms.Label()
        self.lbl_wall_hint.Font = Drawing.Font("Segoe UI", 8.0)
        self.lbl_wall_hint.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_wall_hint.Location = Drawing.Point(14, 196)
        self.lbl_wall_hint.Size = Drawing.Size(464, 22)
        self.lbl_wall_hint.AutoEllipsis = True
        self.card_part.Controls.Add(self.lbl_wall_hint)

        # Універсальний вибір варіанту виконання (ексцентричний перехід, шпонка, підшипник, бобишка)
        self.lbl_variant, self.cb_variant = add_combo_row_pair(self.card_part, u"Виконання:", 196)
        self.cb_variant.SelectedIndexChanged += self._on_fitting_param_changed
        self._current_variant_items = []

        # Універсальні прапорці (комплект гайок/шайб, Bolt Pretension, підкладний лист)
        self.chk_aux1 = WinForms.CheckBox()
        self.chk_aux1.Checked = True
        self.chk_aux1.ForeColor = UITheme.TEXT_PRIMARY
        self.chk_aux1.Location = Drawing.Point(14, 198)
        self.chk_aux1.AutoSize = True
        self.chk_aux1.CheckedChanged += self._on_fitting_param_changed
        self.card_part.Controls.Add(self.chk_aux1)

        self.chk_aux2 = WinForms.CheckBox()
        self.chk_aux2.Checked = True
        self.chk_aux2.ForeColor = UITheme.TEXT_PRIMARY
        self.chk_aux2.Location = Drawing.Point(242, 198)
        self.chk_aux2.AutoSize = True
        self.chk_aux2.CheckedChanged += self._on_fitting_param_changed
        self.card_part.Controls.Add(self.chk_aux2)

        # Контроли фланців (Труба/DN, Тиск/болти, Виконання, Патрубок)
        self.lbl_flange_pipe, self.cb_flange_pipe = add_combo_row_pair(self.card_part, u"Труба / DN:", 122)
        self.lbl_flange_pn, self.cb_flange_pn = add_combo_row_pair(self.card_part, u"Тиск / болти:", 160)
        self.lbl_flange_face, self.cb_flange_face = add_combo_row_pair(self.card_part, u"Виконання:", 198)

        self.chk_fl_pipe = WinForms.CheckBox()
        self.chk_fl_pipe.Text = u"Патрубок"
        self.chk_fl_pipe.Checked = bool(self.saved_state.get("flange_has_pipe_stub", False))
        self.chk_fl_pipe.ForeColor = UITheme.TEXT_PRIMARY
        self.chk_fl_pipe.Location = Drawing.Point(14, 236)
        self.chk_fl_pipe.AutoSize = True
        self.chk_fl_pipe.CheckedChanged += self._on_flange_pipe_stub_changed
        self.card_part.Controls.Add(self.chk_fl_pipe)

        self.lbl_fl_pipe_s = WinForms.Label()
        self.lbl_fl_pipe_s.Text = u"s (мм):"
        self.lbl_fl_pipe_s.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_fl_pipe_s.Location = Drawing.Point(136, 237)
        self.lbl_fl_pipe_s.AutoSize = True
        self.card_part.Controls.Add(self.lbl_fl_pipe_s)

        self.num_fl_pipe_s = make_num_box(self.card_part, 192, 234, 74, 0.5, 100, 1, 0.5)
        set_num_safe(self.num_fl_pipe_s, float(self.saved_state.get("flange_pipe_wall", 4.0)))
        self.num_fl_pipe_s.ValueChanged += self._on_flange_pipe_stub_changed

        self.lbl_fl_pipe_l = WinForms.Label()
        self.lbl_fl_pipe_l.Text = u"L (мм):"
        self.lbl_fl_pipe_l.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_fl_pipe_l.Location = Drawing.Point(282, 237)
        self.lbl_fl_pipe_l.AutoSize = True
        self.card_part.Controls.Add(self.lbl_fl_pipe_l)

        self.num_fl_pipe_l = make_num_box(self.card_part, 340, 234, 86, 5, 5000, 0, 10)
        set_num_safe(self.num_fl_pipe_l, float(self.saved_state.get("flange_pipe_len", 100.0)))
        self.num_fl_pipe_l.ValueChanged += self._on_flange_pipe_stub_changed

        self.num_fl_pipe_s.Enabled = bool(self.chk_fl_pipe.Checked)
        self.num_fl_pipe_l.Enabled = bool(self.chk_fl_pipe.Checked)

        # Підмодуль кругового кріплення (додає верхні контроли в card_part і нижню картку)
        self.fkit_ctrl = FastenerKitController(
            self.pnl_scroll, self.card_part, 16, 292, self.saved_state, self.tooltip,
            self._on_fkit_changed, self._set_build_enabled
        )

        self.lbl_base_path = WinForms.Label()
        self.lbl_base_path.Font = Drawing.Font("Segoe UI", 7.8)
        self.lbl_base_path.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_base_path.Location = Drawing.Point(14, 238)
        self.lbl_base_path.Size = Drawing.Size(464, 20)
        self.lbl_base_path.AutoEllipsis = True
        self.card_part.Controls.Add(self.lbl_base_path)
        self.card_part.ResumeLayout(False)

        self.cb_category.SelectedIndexChanged += self._on_category_changed
        self.cb_standard.SelectedIndexChanged += self._on_standard_changed
        self.cb_size.SelectedIndexChanged += self._on_size_changed
        self.cb_flange_pipe.SelectedIndexChanged += self._on_flange_pipe_changed
        self.cb_flange_pn.SelectedIndexChanged += self._on_flange_pn_changed
        self.cb_flange_face.SelectedIndexChanged += self._on_flange_face_changed

        # Підмодуль фланцевого з'єднання (картка «ПРОКЛАДКА ТА КРІПЛЕННЯ»)
        self.joint_ctrl = FlangeJointController(
            self.pnl_scroll, 16, 316, self.saved_state, self.tooltip,
            self._on_joint_changed, self._set_build_enabled
        )

        # --- 3. Картка вибору вигляду моделі ---
        self.card_view = create_card(self.pnl_scroll, 16, 292, 492, 86, u"ВИГЛЯД МОДЕЛІ")

        self.btn_lod_fea = WinForms.Button()
        self.btn_lod_fea.Text = u"Спрощений"
        self.btn_lod_fea.Location = Drawing.Point(14, 44)
        self.btn_lod_fea.Size = Drawing.Size(228, 30)
        self.btn_lod_fea.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_lod_fea.Cursor = WinForms.Cursors.Hand
        self.btn_lod_fea.Click += self._on_lod_fea_click
        self.tooltip.SetToolTip(
            self.btn_lod_fea,
            u"Для розрахунків МСЕ (FEA): без дрібних фасок і радіусів, чиста геометрія під сітку"
        )
        self.card_view.Controls.Add(self.btn_lod_fea)

        self.btn_lod_full = WinForms.Button()
        self.btn_lod_full.Text = u"Детальний"
        self.btn_lod_full.Location = Drawing.Point(250, 44)
        self.btn_lod_full.Size = Drawing.Size(228, 30)
        self.btn_lod_full.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_lod_full.Cursor = WinForms.Cursors.Hand
        self.btn_lod_full.Click += self._on_lod_full_click
        self.tooltip.SetToolTip(
            self.btn_lod_full,
            u"Для візуалізації та перевірки збиральності: із фасками, скругленнями та лунками"
        )
        self.card_view.Controls.Add(self.btn_lod_full)
        self.card_view.ResumeLayout(False)
        self._update_lod_buttons()

        # --- 4. Права колонка: Картка ескізу та розмірів ---
        self.card_prev = create_card(self.pnl_scroll, 520, 12, 292, 366, u"ЕСКІЗ ТА РОЗМІРИ")

        self.pb_preview = WinForms.PictureBox()
        self.pb_preview.Location = Drawing.Point(12, 42)
        self.pb_preview.Size = Drawing.Size(268, 202)
        self.pb_preview.BackColor = UITheme.PREVIEW_BG
        self.pb_preview.BorderStyle = WinForms.BorderStyle.FixedSingle
        self.pb_preview.Paint += self._on_preview_paint
        self.card_prev.Controls.Add(self.pb_preview)

        self.lbl_params_info = WinForms.Label()
        self.lbl_params_info.Location = Drawing.Point(12, 252)
        self.lbl_params_info.Size = Drawing.Size(268, 102)
        self.lbl_params_info.Font = Drawing.Font("Segoe UI", 8.3)
        self.lbl_params_info.ForeColor = UITheme.TEXT_PRIMARY
        self.lbl_params_info.Text = u"Розміри: —"
        self.card_prev.Controls.Add(self.lbl_params_info)
        self.card_prev.ResumeLayout(False)
        self.pnl_scroll.ResumeLayout(False)

        # --- 5. Нижня панель дій (Footer — завжди закріплена внизу вікна) ---
        self.pnl_foot = WinForms.Panel()
        self.pnl_foot.SuspendLayout()
        self.pnl_foot.BackColor = Drawing.Color.White
        self.pnl_foot.Location = Drawing.Point(0, 488)
        self.pnl_foot.Size = Drawing.Size(828, 58)
        f.Controls.Add(self.pnl_foot)

        self.foot_top = WinForms.Panel()
        self.foot_top.BackColor = UITheme.CARD_BORDER
        self.foot_top.Location = Drawing.Point(0, 0)
        self.foot_top.Size = Drawing.Size(828, 1)
        self.pnl_foot.Controls.Add(self.foot_top)

        self.lbl_status = WinForms.Label()
        self.lbl_status.Location = Drawing.Point(16, 19)
        self.lbl_status.Size = Drawing.Size(524, 22)
        self.lbl_status.Font = Drawing.Font("Segoe UI", 8.6)
        self.lbl_status.ForeColor = UITheme.TEXT_SECONDARY
        self.lbl_status.AutoEllipsis = True
        self.lbl_status.Text = u"Завантаження каталогу..."
        self.pnl_foot.Controls.Add(self.lbl_status)

        self.btn_close = WinForms.Button()
        self.btn_close.Text = u"Закрити"
        self.btn_close.Location = Drawing.Point(554, 13)
        self.btn_close.Size = Drawing.Size(104, 33)
        style_secondary_btn(self.btn_close)
        self.btn_close.Click += self._on_close_click
        self.pnl_foot.Controls.Add(self.btn_close)

        self.btn_build = WinForms.Button()
        self.btn_build.Text = u"Побудувати"
        self.btn_build.Location = Drawing.Point(668, 13)
        self.btn_build.Size = Drawing.Size(144, 33)
        self.btn_build.Font = Drawing.Font("Segoe UI", 9.5, Drawing.FontStyle.Bold)
        self.btn_build.BackColor = UITheme.ACCENT
        self.btn_build.ForeColor = Drawing.Color.White
        self.btn_build.FlatStyle = WinForms.FlatStyle.Flat
        self.btn_build.FlatAppearance.BorderSize = 0
        self.btn_build.FlatAppearance.MouseOverBackColor = UITheme.ACCENT_HOVER
        self.btn_build.Padding = WinForms.Padding(0)
        self.btn_build.TextAlign = Drawing.ContentAlignment.MiddleCenter
        self.btn_build.Cursor = WinForms.Cursors.Hand
        self.btn_build.Enabled = False
        self.btn_build.Click += self._on_build_click
        self.pnl_foot.Controls.Add(self.btn_build)
        self.pnl_foot.ResumeLayout(False)

        self.search_ctrl.set_form_buttons(self.btn_build, self.btn_close)
        self.search_ctrl.bring_popup_to_front()
        self._apply_mode_visibility(is_flange=False, is_fkit=False, has_len=False)
        f.AcceptButton = self.btn_build
        f.CancelButton = self.btn_close
        f.ResumeLayout(False)

    # ==========================================================================
    # КЕРУВАННЯ ВІДОБРАЖЕННЯМ РЕЖИМІВ ТА РОЗДІЛІВ
    # ==========================================================================
    def _update_lod_buttons(self):
        style_toggle_pair(
            self.btn_lod_fea, self.btn_lod_full, self.lod == "FULL",
            self._font_lod_normal, self._font_lod_bold
        )

    def _update_flange_mode_buttons(self):
        style_toggle_pair(
            self.btn_flange_single, self.btn_flange_joint, self.flange_joint_mode,
            self._font_mode_normal, self._font_mode_bold
        )

    def _rebuild_group_tabs(self, groups, active_group):
        self.flp_groups.SuspendLayout()
        try:
            self.flp_groups.Controls.Clear()
            self._group_buttons = []
            for grp in groups:
                btn = WinForms.Button()
                btn.Text = grp
                btn.Tag = grp
                btn.FlatStyle = WinForms.FlatStyle.Flat
                btn.FlatAppearance.BorderSize = 1
                btn.Padding = WinForms.Padding(0)
                btn.TextAlign = Drawing.ContentAlignment.MiddleCenter
                btn.Cursor = WinForms.Cursors.Hand
                btn.Margin = WinForms.Padding(0, 0, 5, 0)
                tw = WinForms.TextRenderer.MeasureText(grp, self._font_grp_bold).Width
                btn.Size = Drawing.Size(max(84, tw + 18), 31)
                btn.Click += self._on_group_btn_click
                self.flp_groups.Controls.Add(btn)
                self._group_buttons.append(btn)
            self._style_group_buttons(active_group)
        finally:
            self.flp_groups.ResumeLayout(True)

    def _style_group_buttons(self, active_group):
        for btn in self._group_buttons:
            active = (to_unicode(btn.Tag) == to_unicode(active_group))
            if active:
                btn.BackColor = UITheme.ACCENT
                btn.ForeColor = Drawing.Color.White
                btn.Font = self._font_grp_bold
                btn.FlatAppearance.BorderColor = UITheme.ACCENT
                btn.FlatAppearance.MouseOverBackColor = UITheme.ACCENT_HOVER
            else:
                btn.BackColor = UITheme.BTN_SEC_BG
                btn.ForeColor = UITheme.TEXT_PRIMARY
                btn.Font = self._font_grp_normal
                btn.FlatAppearance.BorderColor = UITheme.BTN_SEC_BORDER
                btn.FlatAppearance.MouseOverBackColor = UITheme.BTN_SEC_HOVER

    def _selected_variant_code(self):
        idx = self.cb_variant.SelectedIndex
        if 0 <= idx < len(self._current_variant_items):
            return self._current_variant_items[idx][0]
        return u""

    def _apply_mode_visibility(self, is_flange, is_fkit=False, has_len=False, builder_key="", std_meta=None):
        is_pipe = (not is_flange) and (not is_fkit) and (builder_key == "round_pipe")
        is_elbow = (not is_flange) and (not is_fkit) and (builder_key == "pipe_elbow")
        gasket_shape = to_unicode((std_meta or {}).get("gasket_shape", u"")).strip().lower()
        is_gasket_t = (builder_key == "standalone_gasket") and (gasket_shape in (u"flat", u"spiral"))
        is_single_wall = (not is_flange) and (not is_fkit) and (
            (builder_key in ("elliptical_cap", "elliptical_head")) or is_gasket_t
        )
        is_dual_wall = (not is_flange) and (not is_fkit) and (builder_key in ("concentric_reducer", "eccentric_reducer", "pipe_tee"))
        show_std_part = (not is_flange) and (not is_fkit)
        show_joint = bool(is_flange and self.flange_joint_mode)

        has_variant = show_std_part and (builder_key in VARIANT_OPTIONS_BY_BUILDER)
        aux_pair = AUX_CHECKBOX_BY_BUILDER.get(builder_key) if show_std_part else None
        has_aux1 = bool(aux_pair and aux_pair[0])
        has_aux2 = bool(aux_pair and aux_pair[1])

        self.lbl_standard.Visible = not is_fkit
        self.cb_standard.Visible = not is_fkit

        self.lbl_size.Visible = show_std_part
        self.cb_size.Visible = show_std_part

        self.lbl_len.Visible = show_std_part and bool(has_len)
        self.num_length.Visible = show_std_part and bool(has_len)

        self.lbl_elbow_ang.Visible = is_elbow
        self.cb_elbow_angle.Visible = is_elbow
        self.lbl_wall_t.Text = u"Товщина t (мм):" if is_gasket_t else u"Стінка T (мм):"
        self.lbl_wall_t.Visible = is_pipe or is_elbow or is_single_wall or is_dual_wall
        self.num_wall_t.Visible = is_pipe or is_elbow or is_single_wall or is_dual_wall
        self.lbl_wall_t1.Visible = is_dual_wall
        self.num_wall_t1.Visible = is_dual_wall
        self.lbl_wall_hint.Visible = (is_pipe or is_elbow or is_single_wall or is_dual_wall) and (not has_variant)

        self.lbl_variant.Visible = has_variant
        self.cb_variant.Visible = has_variant
        if has_variant:
            v_lbl, v_items = VARIANT_OPTIONS_BY_BUILDER[builder_key]
            self.lbl_variant.Text = v_lbl
            if self._current_variant_items != v_items:
                self._current_variant_items = v_items
                fill_combo(self.cb_variant, [disp for _, disp in v_items])
                self.cb_variant.SelectedIndex = 0

        self.chk_aux1.Visible = has_aux1
        self.chk_aux2.Visible = has_aux2
        if has_aux1:
            self.chk_aux1.Text = aux_pair[0]
        if has_aux2:
            self.chk_aux2.Text = aux_pair[1]

        row4_used = bool(has_len) or is_elbow or is_single_wall or is_dual_wall
        y_aux = 196 if row4_used else 160
        self.lbl_variant.Location = Drawing.Point(14, y_aux + 3)
        self.cb_variant.Location = Drawing.Point(122, y_aux)
        self.chk_aux1.Location = Drawing.Point(14, y_aux + 2)
        self.chk_aux2.Location = Drawing.Point(242, y_aux + 2)
        has_row5 = row4_used and (has_variant or has_aux1 or has_aux2)

        if is_pipe:
            self.lbl_len.Location = Drawing.Point(14, 163)
            self.num_length.Location = Drawing.Point(136, 160)
            self.num_length.Size = Drawing.Size(96, 24)
            self.lbl_wall_t.Location = Drawing.Point(248, 163)
            self.num_wall_t.Location = Drawing.Point(362, 160)
        elif is_single_wall:
            self.lbl_wall_t.Location = Drawing.Point(14, 163)
            self.num_wall_t.Location = Drawing.Point(136, 160)
        elif is_dual_wall:
            self.lbl_wall_t.Location = Drawing.Point(14, 163)
            self.num_wall_t.Location = Drawing.Point(136, 160)
            self.lbl_wall_t1.Location = Drawing.Point(252, 163)
            self.num_wall_t1.Location = Drawing.Point(374, 160)
        elif is_elbow:
            self.lbl_wall_t.Location = Drawing.Point(252, 163)
            self.num_wall_t.Location = Drawing.Point(366, 160)
        else:
            self.lbl_len.Location = Drawing.Point(14, 163)
            self.num_length.Location = Drawing.Point(150, 160)
            self.num_length.Size = Drawing.Size(124, 24)

        self.btn_flange_single.Visible = is_flange
        self.btn_flange_joint.Visible = is_flange
        self.lbl_flange_pipe.Visible = is_flange
        self.cb_flange_pipe.Visible = is_flange
        self.lbl_flange_pn.Visible = is_flange
        self.cb_flange_pn.Visible = is_flange
        self.lbl_flange_face.Visible = is_flange
        self.cb_flange_face.Visible = is_flange
        self.chk_fl_pipe.Visible = is_flange
        self.lbl_fl_pipe_s.Visible = is_flange
        self.num_fl_pipe_s.Visible = is_flange
        self.lbl_fl_pipe_l.Visible = is_flange
        self.num_fl_pipe_l.Visible = is_flange

        self.joint_ctrl.set_visible(show_joint)
        self.fkit_ctrl.set_visible(is_fkit)

        self.form.SuspendLayout()
        self.pnl_scroll.SuspendLayout()
        try:
            self.pnl_scroll.AutoScrollPosition = Drawing.Point(0, 0)
            if is_flange or has_row5:
                self.card_part.Size = Drawing.Size(492, 294)
                self.lbl_base_path.Location = Drawing.Point(14, 266)
                self.joint_ctrl.card.Location = Drawing.Point(16, 316)
            else:
                self.card_part.Size = Drawing.Size(492, 268)
                self.lbl_base_path.Location = Drawing.Point(14, 238)

            if show_joint:
                self.card_view.Location = Drawing.Point(16, 546)
                self.card_prev.Size = Drawing.Size(292, 620)
                self.pb_preview.Size = Drawing.Size(268, 334)
                self.lbl_params_info.Location = Drawing.Point(12, 384)
                self.lbl_params_info.Size = Drawing.Size(268, 224)
                content_h = 644
            elif is_flange or has_row5:
                self.card_view.Location = Drawing.Point(16, 316)
                self.card_prev.Size = Drawing.Size(292, 390)
                self.pb_preview.Size = Drawing.Size(268, 224)
                self.lbl_params_info.Location = Drawing.Point(12, 272)
                self.lbl_params_info.Size = Drawing.Size(268, 108)
                content_h = 414
            elif is_fkit:
                self.fkit_ctrl.card.Location = Drawing.Point(16, 292)
                self.card_view.Location = Drawing.Point(16, 508)
                self.card_prev.Size = Drawing.Size(292, 582)
                self.pb_preview.Size = Drawing.Size(268, 310)
                self.lbl_params_info.Location = Drawing.Point(12, 360)
                self.lbl_params_info.Size = Drawing.Size(268, 210)
                content_h = 606
            else:
                self.card_view.Location = Drawing.Point(16, 292)
                self.card_prev.Size = Drawing.Size(292, 366)
                self.pb_preview.Size = Drawing.Size(268, 204)
                self.lbl_params_info.Location = Drawing.Point(12, 252)
                self.lbl_params_info.Size = Drawing.Size(268, 102)
                content_h = 390

            # Адаптація висоти під WorkingArea (захист кнопок футера на 1366x768 і 125–150% DPI)
            wa = WinForms.Screen.FromControl(self.form).WorkingArea
            chrome_h = max(32, self.form.Height - self.form.ClientSize.Height) if self.form.IsHandleCreated else 42
            max_client_h = max(380, wa.Height - chrome_h - 16)
            desired_client_h = 103 + content_h + 58
            need_scroll = (desired_client_h > max_client_h)
            client_h = min(desired_client_h, max_client_h)
            scroll_pad = WinForms.SystemInformation.VerticalScrollBarWidth if need_scroll else 0
            client_w = 828 + scroll_pad

            self.pnl_hdr.Size = Drawing.Size(client_w, 58)
            self.btn_reload.Location = Drawing.Point(client_w - 110, 15)
            self.btn_browse.Location = Drawing.Point(client_w - 236, 15)
            self.accent_bar.Size = Drawing.Size(client_w, 3)
            self.pnl_groups.Size = Drawing.Size(client_w, 42)
            self.grp_bot.Size = Drawing.Size(client_w, 1)
            self.flp_groups.Size = Drawing.Size(client_w - 280, 34)
            self.search_ctrl.layout(client_w)

            self.pnl_scroll.Size = Drawing.Size(client_w, client_h - 103 - 58)
            self.pnl_scroll.AutoScrollMinSize = Drawing.Size(0, content_h if need_scroll else 0)

            self.pnl_foot.Location = Drawing.Point(0, client_h - 58)
            self.pnl_foot.Size = Drawing.Size(client_w, 58)
            self.foot_top.Size = Drawing.Size(client_w, 1)
            self.btn_build.Location = Drawing.Point(client_w - 160, 13)
            self.btn_close.Location = Drawing.Point(client_w - 274, 13)
            self.lbl_status.Size = Drawing.Size(client_w - 304, 22)

            self.form.ClientSize = Drawing.Size(client_w, client_h)
            if self.form.IsHandleCreated and (self.form.Top + self.form.Height > wa.Bottom):
                self.form.Top = max(wa.Top, wa.Bottom - self.form.Height)

            self.card_part.Invalidate()
            self.card_prev.Invalidate()
        finally:
            self.pnl_scroll.ResumeLayout(True)
            self.form.ResumeLayout(True)

    # ==========================================================================
    # ВАЛІДАЦІЯ СТІНОК ТА АВТОПІДСТАНОВКА ДЕФОЛТІВ
    # ==========================================================================
    def _sync_flange_pipe_defaults(self, row):
        if row is None:
            return
        set_num_safe(self.num_fl_pipe_s, get_flange_default_pipe_wall(row))

    def _sync_fitting_wall_defaults(self, builder_key, row):
        if row is None:
            return
        if builder_key in ("pipe_elbow", "round_pipe", "elliptical_cap", "elliptical_head"):
            set_num_safe(self.num_wall_t, opt_float(row, u"t_default", 4.0, allow_zero=False))
            t_min = fmt_str_ua(row.get(u"t_min", u"2"))
            t_max = fmt_str_ua(row.get(u"t_max", u"20"))
            self.lbl_wall_hint.Text = u"Стандартний діапазон стінок T: {0} .. {1} мм".format(t_min, t_max)
        elif builder_key == "standalone_gasket":
            set_num_safe(self.num_wall_t, opt_float(row, u"t_default", 3.0, allow_zero=False))
            self.lbl_wall_hint.Text = u"Ø вн = {0} мм  •  Ø зовн = {1} мм".format(
                fmt_str_ua(row.get(u"d_in", u"")), fmt_str_ua(row.get(u"d_out", u""))
            )
        elif builder_key in ("concentric_reducer", "eccentric_reducer"):
            t_def = opt_float(row, u"T", 4.0, allow_zero=False)
            t1_def = opt_float(row, u"T1", 3.5, allow_zero=False)
            set_num_safe(self.num_wall_t, t_def)
            set_num_safe(self.num_wall_t1, t1_def)
            self.lbl_wall_hint.Text = u"Будівельна довжина L = {0} мм (Т = {1}, Т₁ = {2} мм)".format(
                fmt_str_ua(row.get(u"L", u"")), fmt_num_ua(t_def), fmt_num_ua(t1_def)
            )
        elif builder_key == "pipe_tee":
            t_def = opt_float(row, u"T", 4.0, allow_zero=False)
            t1_def = opt_float(row, u"T1", t_def, allow_zero=False)
            f_val = opt_float(row, u"F", 50.0, allow_zero=False)
            h_val = opt_float(row, u"H", 45.0, allow_zero=False)
            set_num_safe(self.num_wall_t, t_def)
            set_num_safe(self.num_wall_t1, t1_def)
            self.lbl_wall_hint.Text = u"Довжина 2F = {0} мм  •  Висота відводу H = {1} мм".format(
                fmt_num_ua(2.0 * f_val), fmt_num_ua(h_val)
            )

    def _validate_wall_thickness(self):
        """
        Превентивна перевірка товщини стінки (2·s < D) для патрубків фланців, труб,
        відводів, переходів, трійників, еліптичних заглушок і днищ.
        Повертає (is_ok, err_msg).
        """
        if self.fastener_kit_mode:
            return (True, None)
        std_idx = self.cb_standard.SelectedIndex
        if std_idx < 0 or std_idx >= len(self.current_standards):
            return (True, None)
        bkey = str(self.current_standards[std_idx].get("builder", ""))

        if bkey == "flange" and self.current_flange_row is not None and bool(self.chk_fl_pipe.Checked):
            stub = self._get_flange_pipe_stub_opts()
            d_p = float(stub.get("pipe_od", 0.0))
            s_p = float(stub.get("pipe_wall_t", 0.0))
            if d_p > 0.0 and (2.0 * s_p >= d_p - 0.5):
                return (
                    False,
                    u"Стінка патрубка s={0} мм завелика для Ø{1} мм (має бути s < {2} мм).".format(
                        fmt_num_ua(s_p), fmt_num_ua(d_p), fmt_num_ua(0.5 * d_p - 0.25)
                    ),
                )
        elif bkey in ("pipe_elbow", "round_pipe", "elliptical_cap"):
            sz_idx = self.cb_size.SelectedIndex
            if 0 <= sz_idx < len(self.current_rows):
                d_out = opt_float(self.current_rows[sz_idx], u"D", 0.0, allow_zero=True)
                t_val = float(self.num_wall_t.Value)
                if d_out > 0.0 and (2.0 * t_val >= d_out - 0.5):
                    tag = u"труби" if bkey == "round_pipe" else (u"заглушки" if bkey == "elliptical_cap" else u"відводу")
                    return (
                        False,
                        u"Стінка {0} T={1} мм завелика для Ø{2} мм (має бути T < {3} мм).".format(
                            tag, fmt_num_ua(t_val), fmt_num_ua(d_out), fmt_num_ua(0.5 * d_out - 0.25)
                        ),
                    )
        elif bkey == "elliptical_head":
            sz_idx = self.cb_size.SelectedIndex
            if 0 <= sz_idx < len(self.current_rows):
                d_in = opt_float(self.current_rows[sz_idx], u"D_in", 0.0, allow_zero=True)
                t_val = float(self.num_wall_t.Value)
                if d_in > 0.0 and t_val >= 0.45 * d_in:
                    return (
                        False,
                        u"Стінка днища T={0} мм завелика для Dв={1} мм.".format(fmt_num_ua(t_val), fmt_num_ua(d_in)),
                    )
        elif bkey in ("concentric_reducer", "eccentric_reducer", "pipe_tee"):
            sz_idx = self.cb_size.SelectedIndex
            if 0 <= sz_idx < len(self.current_rows):
                row = self.current_rows[sz_idx]
                d_big = opt_float(row, u"D", 0.0, allow_zero=True)
                d_small = opt_float(row, u"D1", 0.0, allow_zero=True)
                t_big = float(self.num_wall_t.Value)
                t_small = float(self.num_wall_t1.Value)
                if d_big > 0.0 and (2.0 * t_big >= d_big - 0.5):
                    return (
                        False,
                        u"Стінка T={0} мм завелика для Ø{1} мм (має бути T < {2} мм).".format(
                            fmt_num_ua(t_big), fmt_num_ua(d_big), fmt_num_ua(0.5 * d_big - 0.25)
                        ),
                    )
                if d_small > 0.0 and (2.0 * t_small >= d_small - 0.5):
                    return (
                        False,
                        u"Стінка T₁={0} мм завелика для Ø{1} мм (має бути T₁ < {2} мм).".format(
                            fmt_num_ua(t_small), fmt_num_ua(d_small), fmt_num_ua(0.5 * d_small - 0.25)
                        ),
                    )
        return (True, None)

    def _apply_wall_validation(self, base_ok=True):
        w_ok, w_err = self._validate_wall_thickness()
        if not w_ok:
            self._set_status(u"✖ " + w_err, UITheme.STATUS_ERR)
            self._set_build_enabled(False)
            return False
        if self.lbl_status.ForeColor == UITheme.STATUS_ERR and self.lbl_status.Text.startswith(u"✖ Стінка"):
            self._set_status(self._default_status_text)
        self._set_build_enabled(base_ok)
        return base_ok

    # ==========================================================================
    # 2D-ПРЕВ'Ю ТА ПІДПИС РОЗМІРІВ
    # ==========================================================================
    def _on_preview_paint(self, sender, args):
        w = sender.ClientSize.Width
        h = sender.ClientSize.Height
        if self.fastener_kit_mode:
            extra = self.fkit_ctrl.get_preview_extra()
            PartPreviewRenderer.render(args.Graphics, w, h, "fastener_circle", None, self.lod, 0.0, extra=extra)
            return

        std_idx = self.cb_standard.SelectedIndex
        if std_idx < 0 or std_idx >= len(self.current_standards):
            PartPreviewRenderer.render(args.Graphics, w, h, "", None, self.lod, 0.0)
            return

        std_meta = self.current_standards[std_idx]
        bkey = str(std_meta.get("builder", ""))

        if bkey == "flange":
            row = self.current_flange_row
            face_id = self._current_flange_face_id()
            stub_opts = self._get_flange_pipe_stub_opts()
            if self.flange_joint_mode and row is not None:
                extra = self.joint_ctrl.get_preview_extra(row, face_id, pipe_stub_opts=stub_opts)
            else:
                extra = {
                    "face_id": face_id,
                    "joint_mode": False,
                    "has_pipe_stub": stub_opts["has_pipe_stub"],
                    "pipe_wall_t": stub_opts["pipe_wall_t"],
                    "pipe_length": stub_opts["pipe_length"],
                }
            PartPreviewRenderer.render(args.Graphics, w, h, "flange", row, self.lod, 0.0, extra=extra)
            return

        sz_idx = self.cb_size.SelectedIndex
        row = self.current_rows[sz_idx] if 0 <= sz_idx < len(self.current_rows) else None
        extra = {
            "variant": self._selected_variant_code(),
            "aux_opt1": bool(self.chk_aux1.Checked),
            "aux_opt2": bool(self.chk_aux2.Checked),
        }
        if bkey == "pipe_elbow":
            extra["angle_deg"] = self._selected_elbow_angle()
            extra["wall_t"] = float(self.num_wall_t.Value)
        elif bkey in ("round_pipe", "elliptical_cap", "elliptical_head", "standalone_gasket"):
            extra["wall_t"] = float(self.num_wall_t.Value)
        elif bkey in ("concentric_reducer", "eccentric_reducer", "pipe_tee"):
            extra["wall_t"] = float(self.num_wall_t.Value)
            extra["wall_t1"] = float(self.num_wall_t1.Value)

        PartPreviewRenderer.render(
            args.Graphics, w, h, bkey, row, self.lod, float(self.num_length.Value), extra=extra
        )

    def _update_params_label(self, idx):
        if self.fastener_kit_mode:
            self.lbl_params_info.Text = self.fkit_ctrl.format_params_text(self.lbl_params_info)
            return

        std_idx = self.cb_standard.SelectedIndex
        if std_idx < 0 or std_idx >= len(self.current_standards):
            self.lbl_params_info.Text = u"Розміри: —"
            return

        std_meta = self.current_standards[std_idx]
        bkey = str(std_meta.get("builder", ""))
        has_len = bool(std_meta.get("has_length", False))

        # 1. Фланці (одиночний або з'єднання)
        if bkey == "flange":
            row = self.current_flange_row
            if row is None:
                self.lbl_params_info.Text = u"Розміри: —"
                return
            fl_type = to_unicode(std_meta.get("flange_type", u"flat"))
            stub_opts = self._get_flange_pipe_stub_opts()
            if self.flange_joint_mode:
                self.lbl_params_info.Text = self.joint_ctrl.format_params_text(
                    self.lbl_params_info, row, fl_type, pipe_stub_opts=stub_opts
                )
                return

            tokens = [
                u"D = {0}".format(fmt_str_ua(row.get(u"D", u""))),
                u"D₁ = {0}".format(fmt_str_ua(row.get(u"D1", u""))),
                u"b = {0}".format(fmt_str_ua(row.get(u"b", u""))),
                u"Ø отв. = {0}".format(fmt_str_ua(row.get(u"bore", u""))),
                u"{0}×Ø{1}".format(fmt_str_ua(row.get(u"n", u"")), fmt_str_ua(row.get(u"d", u""))),
                u"болт M{0}".format(fmt_str_ua(row.get(u"bolt", u""))),
            ]
            if fl_type == "weld_neck" and to_unicode(row.get(u"h4", u"")).strip():
                tokens.extend([
                    u"h₄ = {0}".format(fmt_str_ua(row.get(u"h4", u""))),
                    u"Dm = {0}".format(fmt_str_ua(row.get(u"Dm", u""))),
                    u"Dn = {0}".format(fmt_str_ua(row.get(u"Dn", u""))),
                ])
            lines = [u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)]
            if stub_opts["has_pipe_stub"]:
                lines.append(u"Патрубок: Ø{0}×{1}, L={2}\u00a0мм".format(
                    fmt_num_ua(stub_opts["pipe_od"]),
                    fmt_num_ua(stub_opts["pipe_wall_t"]),
                    fmt_num_ua(stub_opts["pipe_length"]),
                ))
            self.lbl_params_info.Text = u"\n".join(lines)
            return

        if idx < 0 or idx >= len(self.current_rows):
            self.lbl_params_info.Text = u"Розміри: —"
            return

        row = self.current_rows[idx]

        # 2. Круглі труби
        if bkey == "round_pipe":
            d_out = opt_float(row, u"D", 0.0, allow_zero=True)
            t_v = float(self.num_wall_t.Value)
            l_v = float(self.num_length.Value)
            d_in = max(0.0, d_out - 2.0 * t_v)
            m_pm = math.pi * max(0.0, d_out - t_v) * t_v * 0.00785 if d_out > 2.0 * t_v else 0.0
            m_tot = m_pm * (l_v / 1000.0)
            tokens = [
                u"DN = {0}".format(fmt_str_ua(row.get(u"dn", u""))),
                u"ØD = {0}".format(fmt_num_ua(d_out)),
                u"T = {0}".format(fmt_num_ua(t_v)),
                u"Ø вн = {0}".format(fmt_num_ua(d_in)),
                u"L = {0}".format(fmt_num_ua(l_v)),
            ]
            txt = u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
            if m_pm > 0.0:
                txt += u"\nМаса: {0}\u00a0кг/м  (≈\u00a0{1}\u00a0кг)".format(
                    fmt_num_ua(m_pm, 2), fmt_num_ua(m_tot, 2)
                )
            self.lbl_params_info.Text = txt
            return

        # 3. Відводи, переходи, трійники, заглушки, днища
        if bkey == "pipe_elbow":
            tokens = [
                u"DN = {0}".format(fmt_str_ua(row.get(u"dn", u""))),
                u"ØD = {0}".format(fmt_str_ua(row.get(u"D", u""))),
                u"R = {0}".format(fmt_str_ua(row.get(u"R", u""))),
                u"T = {0}".format(fmt_num_ua(float(self.num_wall_t.Value))),
                u"θ = {0}°".format(fmt_num_ua(self._selected_elbow_angle())),
            ]
            self.lbl_params_info.Text = u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
            return

        if bkey in ("concentric_reducer", "eccentric_reducer"):
            tokens = [
                u"ØD = {0}".format(fmt_str_ua(row.get(u"D", u""))),
                u"ØD₁ = {0}".format(fmt_str_ua(row.get(u"D1", u""))),
                u"L = {0}".format(fmt_str_ua(row.get(u"L", u""))),
                u"T = {0}".format(fmt_num_ua(float(self.num_wall_t.Value))),
                u"T₁ = {0}".format(fmt_num_ua(float(self.num_wall_t1.Value))),
            ]
            if bkey == "eccentric_reducer" and row.get(u"ecc"):
                tokens.append(u"e = {0}".format(fmt_str_ua(row.get(u"ecc", u""))))
            self.lbl_params_info.Text = u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
            return

        if bkey == "pipe_tee":
            f_v = opt_float(row, u"F", 0.0, allow_zero=True)
            tokens = [
                u"ØD = {0}".format(fmt_str_ua(row.get(u"D", u""))),
                u"ØD₁ = {0}".format(fmt_str_ua(row.get(u"D1", u""))),
                u"2F = {0}".format(fmt_num_ua(2.0 * f_v)),
                u"H = {0}".format(fmt_str_ua(row.get(u"H", u""))),
                u"T = {0}".format(fmt_num_ua(float(self.num_wall_t.Value))),
                u"T₁ = {0}".format(fmt_num_ua(float(self.num_wall_t1.Value))),
            ]
            self.lbl_params_info.Text = u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
            return

        if bkey == "elliptical_cap":
            d_out = opt_float(row, u"D", 0.0, allow_zero=True)
            k_v = opt_float(row, u"K", 0.0, allow_zero=True)
            t_v = float(self.num_wall_t.Value)
            d_mid = max(1.0, d_out - t_v)
            h_sk = max(0.0, k_v - 0.25 * d_out)
            area_mm2 = 1.084 * d_mid * d_mid + math.pi * d_mid * h_sk
            mass_kg = area_mm2 * t_v * 7.85e-6
            tokens = [
                u"DN = {0}".format(fmt_str_ua(row.get(u"dn", u""))),
                u"ØD = {0}".format(fmt_num_ua(d_out)),
                u"K = {0}".format(fmt_num_ua(k_v)),
                u"T = {0}".format(fmt_num_ua(t_v)),
            ]
            self.lbl_params_info.Text = (
                u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
                + u"\nМаса: ≈\u00a0{0}\u00a0кг".format(fmt_num_ua(mass_kg, 2))
            )
            return

        if bkey == "elliptical_head":
            d_in = opt_float(row, u"D_in", 0.0, allow_zero=True)
            hv = opt_float(row, u"H_v", 0.0, allow_zero=True)
            h1 = opt_float(row, u"h1", 0.0, allow_zero=True)
            t_v = float(self.num_wall_t.Value)
            d_mid = d_in + t_v
            area_mm2 = 1.084 * d_mid * d_mid + math.pi * d_mid * h1
            mass_kg = area_mm2 * t_v * 7.85e-6
            tokens = [
                u"Dв = {0}".format(fmt_num_ua(d_in)),
                u"Hв = {0}".format(fmt_num_ua(hv)),
                u"h₁ = {0}".format(fmt_num_ua(h1)),
                u"T = {0}".format(fmt_num_ua(t_v)),
                u"H = {0}".format(fmt_num_ua(h1 + hv + t_v)),
            ]
            self.lbl_params_info.Text = (
                u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
                + u"\nМаса: ≈\u00a0{0}\u00a0кг".format(fmt_num_ua(mass_kg, 1))
            )
            return

        if bkey == "flange_blind":
            tokens = [
                u"DN = {0}".format(fmt_str_ua(row.get(u"dn", u""))),
                u"PN = {0} МПа".format(fmt_str_ua(row.get(u"pressure", u""))),
                u"D = {0}".format(fmt_str_ua(row.get(u"D", u""))),
                u"D₁ = {0}".format(fmt_str_ua(row.get(u"D1", u""))),
                u"D₂ = {0}".format(fmt_str_ua(row.get(u"D2", u""))),
                u"b = {0}".format(fmt_str_ua(row.get(u"b", u""))),
                u"h = {0}".format(fmt_str_ua(row.get(u"h", u""))),
                u"{0}×Ø{1}".format(fmt_str_ua(row.get(u"n", u"")), fmt_str_ua(row.get(u"d", u""))),
                u"болт M{0}".format(fmt_str_ua(row.get(u"bolt", u""))),
            ]
            self.lbl_params_info.Text = u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
            return

        # 4. Металопрокат (швелери, двотаври, кутики, профільні труби, сортовий прокат)
        if bkey in ROLLED_BUILDERS:
            l_v = float(self.num_length.Value)
            mass_pm = opt_float(row, u"mass_kg_m", 0.0, allow_zero=True)
            if bkey == "steel_bar":
                shp = to_unicode(row.get(u"shape", u"round")).strip().lower()
                if shp == u"flat":
                    tokens = [
                        u"b = {0}".format(fmt_str_ua(row.get(u"b", row.get(u"d", u"")))),
                        u"t = {0}".format(fmt_str_ua(row.get(u"t", u""))),
                        u"L = {0}".format(fmt_num_ua(l_v)),
                    ]
                else:
                    dim_k = u"a" if shp == u"square" else (u"S" if shp == u"hex" else u"Ø")
                    tokens = [
                        u"{0} = {1}".format(dim_k, fmt_str_ua(row.get(u"d", u""))),
                        u"L = {0}".format(fmt_num_ua(l_v)),
                    ]
            elif bkey == "steel_bent_channel":
                tokens = [
                    u"h = {0}".format(fmt_str_ua(row.get(u"h", u""))),
                    u"b = {0}".format(fmt_str_ua(row.get(u"b", u""))),
                    u"s = {0}".format(fmt_str_ua(row.get(u"s", u""))),
                    u"R = {0}".format(fmt_str_ua(row.get(u"R", u""))),
                    u"L = {0}".format(fmt_num_ua(l_v)),
                ]
            elif bkey == "steel_rect_tube":
                a_s = fmt_str_ua(row.get(u"A", u""))
                b_s = fmt_str_ua(row.get(u"B", a_s))
                tokens = [
                    u"A = {0}".format(a_s),
                    u"B = {0}".format(b_s),
                    u"t = {0}".format(fmt_str_ua(row.get(u"t", u""))),
                    u"R = {0}".format(fmt_str_ua(row.get(u"R", u""))),
                    u"L = {0}".format(fmt_num_ua(l_v)),
                ]
            elif bkey == "steel_angle":
                b_sm = fmt_str_ua(row.get(u"b", u""))
                b_big = fmt_str_ua(row.get(u"B", b_sm))
                if b_big and b_big != b_sm:
                    tokens = [u"B = {0}".format(b_big), u"b = {0}".format(b_sm)]
                else:
                    tokens = [u"b = {0}".format(b_sm)]
                tokens.extend([
                    u"t = {0}".format(fmt_str_ua(row.get(u"t", u""))),
                    u"R = {0}".format(fmt_str_ua(row.get(u"R", u""))),
                    u"L = {0}".format(fmt_num_ua(l_v)),
                ])
            else:
                tokens = [
                    u"h = {0}".format(fmt_str_ua(row.get(u"h", u""))),
                    u"b = {0}".format(fmt_str_ua(row.get(u"b", u""))),
                    u"s = {0}".format(fmt_str_ua(row.get(u"s", u""))),
                    u"t = {0}".format(fmt_str_ua(row.get(u"t", u""))),
                    u"R = {0}".format(fmt_str_ua(row.get(u"R", u""))),
                    u"L = {0}".format(fmt_num_ua(l_v)),
                ]
            txt = u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)
            if mass_pm > 0.0:
                m_tot = mass_pm * (l_v / 1000.0)
                txt += u"\nМаса: {0}\u00a0кг/м  (≈\u00a0{1}\u00a0кг)".format(
                    fmt_num_ua(mass_pm, 2), fmt_num_ua(m_tot, 2)
                )
            self.lbl_params_info.Text = txt
            return

        # 5. Стандартне кріплення (болти, рим-болти, гвинти, шпильки, гайки, шайби)
        label_map = {
            u"d_out": u"Ø зовн.",
            u"d_in": u"Ø отв.",
            u"t": u"t",
            u"chamfer": u"c",
            u"s": u"S",
            u"m": u"h",
            u"k": u"k",
            u"dk": u"Ø гол.",
            u"d1": u"Ø бурт.",
            u"d2": u"Ø вн.",
            u"d3": u"Ø кільц.",
            u"h": u"h",
            u"l": u"l",
            u"pitch": u"P",
            u"d_bore": u"Ø отв.",
            u"d_eff": u"d_eff",
            u"b1": u"b₁",
            u"b": u"b",
            u"gap": u"зазор",
            u"d": u"d",
        }

        headers = self.dm.get_standard_headers(std_meta) or list(row.keys())
        tokens = []
        for k in headers:
            if k == u"size" or k.startswith(u"_"):
                continue
            v = row.get(k, u"")
            if to_unicode(v).strip() == u"":
                continue
            if bkey in ("flat_washer", "spring_washer") and k == u"d":
                continue
            if k == u"chamfer":
                try:
                    if float(to_unicode(v).replace(u",", u".")) <= 1e-6:
                        continue
                except Exception:
                    pass
            disp_k = label_map.get(k, to_unicode(k))
            tokens.append(u"{0} = {1}".format(disp_k, fmt_str_ua(v)))

        if has_len:
            tokens.append(u"L = {0}".format(fmt_num_ua(float(self.num_length.Value))))

        self.lbl_params_info.Text = u"Розміри (мм):\n" + wrap_param_tokens(self.lbl_params_info, tokens)

    # ==========================================================================
    # ЗАВАНТАЖЕННЯ ДАНИХ У СПИСКИ
    # ==========================================================================
    def _on_form_shown(self, sender, args):
        if self._initial_populated:
            return
        self._initial_populated = True
        try:
            self._refresh_from_data_manager(restore_state=True)
            startup_mark("Initial CSV + dropdowns fill")
            if self._init_warning:
                self._set_status(to_unicode(self._init_warning), UITheme.STATUS_ERR)
        finally:
            self._is_loading = False

    def _refresh_from_data_manager(self, restore_state=False):
        prev_loading = self._is_loading
        self._is_loading = True
        try:
            self.search_ctrl.invalidate_index()
            self.lbl_base_path.Text = u"База: " + self.source_base_dir
            self.tooltip.SetToolTip(self.lbl_base_path, self.source_base_dir)

            fill_combo(self.cb_category, [])
            fill_combo(self.cb_standard, [])
            fill_combo(self.cb_size, [])
            fill_combo(self.cb_flange_pipe, [])
            fill_combo(self.cb_flange_pn, [])
            fill_combo(self.cb_flange_face, [])

            self.current_standards = []
            self.current_std_meta = None
            self.current_rows = []
            self.current_flange_pipes = []
            self.current_flange_pn_options = []
            self.current_flange_face_options = []
            self.current_flange_row = None
            self.fastener_kit_mode = False

            self.lbl_params_info.Text = u"Розміри: —"
            self._apply_mode_visibility(is_flange=False, is_fkit=False, has_len=False)
            self._set_build_enabled(False)

            if not self.dm.is_loaded:
                self._set_status(self.dm.status_message, UITheme.STATUS_ERR)
                self.pb_preview.Invalidate()
                return

            self._set_status(self._default_status_text)
            groups = list(self.dm.get_groups())
            if not groups:
                self._set_status(u"Каталог порожній.", UITheme.STATUS_ERR)
                self.pb_preview.Invalidate()
                return

            target_group = groups[0]
            if restore_state:
                saved_cat = to_unicode(self.saved_state.get("category", u"")).strip()
                saved_grp = to_unicode(self.saved_state.get("group", u"")).strip()
                if saved_cat == FASTENER_KIT_CATEGORY:
                    target_group = u"Кріплення" if u"Кріплення" in groups else groups[0]
                elif saved_cat:
                    inferred = self.dm.get_group_for_category(saved_cat)
                    if inferred in groups:
                        target_group = inferred
                elif saved_grp in groups:
                    target_group = saved_grp

            self.current_group = target_group
            self._rebuild_group_tabs(groups, target_group)
            self._load_group_categories(target_group, restore_state=restore_state)
            self.pb_preview.Invalidate()
        finally:
            self._is_loading = prev_loading

    def _load_group_categories(self, group_name, restore_state=False):
        self.current_group = to_unicode(group_name)
        self._style_group_buttons(self.current_group)

        cats = list(self.dm.get_categories(self.current_group))
        if self.current_group == u"Кріплення":
            cats.append(FASTENER_KIT_CATEGORY)

        fill_combo(self.cb_category, cats)
        if not cats:
            self._apply_mode_visibility(is_flange=False, is_fkit=False, has_len=False)
            self._set_build_enabled(False)
            return

        cat_idx = 0
        saved_cat = to_unicode(self.saved_state.get("category", u"")).strip()
        if restore_state and saved_cat in cats:
            cat_idx = cats.index(saved_cat)
        self.cb_category.SelectedIndex = cat_idx
        self._update_combo_tooltip(self.cb_category)
        self._load_category_standards(cats[cat_idx], restore_state=restore_state)

    def _load_category_standards(self, cat_name, restore_state=False):
        cat_u = to_unicode(cat_name).strip()
        if cat_u == FASTENER_KIT_CATEGORY:
            self.fastener_kit_mode = True
            self.current_standards = []
            self.current_std_meta = None
            self.current_rows = []
            self.current_flange_row = None
            self._apply_mode_visibility(is_flange=False, is_fkit=True, has_len=False)
            self.fkit_ctrl.sync(self.dm, self.saved_state, reload_sizes=True, restore_state=restore_state)
            self._update_params_label(-1)
            self.pb_preview.Invalidate()
            return

        self.fastener_kit_mode = False
        self.current_standards = self.dm.get_standards(cat_u)
        self.current_std_meta = None
        self.current_rows = []
        self.current_flange_row = None
        self._set_build_enabled(False)

        fill_combo(self.cb_standard, [to_unicode(s.get("name", s.get("id", u""))) for s in self.current_standards])
        fill_combo(self.cb_size, [])

        if self.current_standards:
            std_idx = 0
            saved_std = to_unicode(self.saved_state.get("standard_id", u""))
            if restore_state and saved_std:
                for i, s in enumerate(self.current_standards):
                    if to_unicode(s.get("id", u"")) == saved_std:
                        std_idx = i
                        break
            self.cb_standard.SelectedIndex = std_idx
            self._update_combo_tooltip(self.cb_standard)
            self._load_standard_sizes(std_idx, restore_state=restore_state)
        else:
            self._apply_mode_visibility(is_flange=False, is_fkit=False, has_len=False)
            self.lbl_params_info.Text = u"Розміри: —"

    def _load_standard_sizes(self, idx, restore_state=False):
        if idx < 0 or idx >= len(self.current_standards):
            return
        std_meta = self.current_standards[idx]
        self.current_std_meta = std_meta
        builder_key = str(std_meta.get("builder", ""))
        is_flange = (builder_key == "flange")
        has_len = bool(std_meta.get("has_length", False))

        self._apply_mode_visibility(
            is_flange=is_flange, is_fkit=False, has_len=has_len, builder_key=builder_key, std_meta=std_meta
        )

        if is_flange:
            pipes, err = self.dm.load_flange_lazy(std_meta)
            self.current_rows = []
            self.current_flange_pipes = []
            self.current_flange_pn_options = []
            self.current_flange_face_options = []
            self.current_flange_row = None
            fill_combo(self.cb_flange_pipe, [])
            fill_combo(self.cb_flange_pn, [])
            fill_combo(self.cb_flange_face, [])

            if err:
                self.lbl_params_info.Text = u"Розміри: —"
                self._set_status(err, UITheme.STATUS_ERR)
                self._set_build_enabled(False)
                self.pb_preview.Invalidate()
                return

            self.current_flange_pipes = pipes
            fill_combo(self.cb_flange_pipe, [fmt_decimal_text(p) for p in pipes])
            self._set_status(self._default_status_text)

            if pipes:
                pipe_idx = 0
                saved_pipe = to_unicode(self.saved_state.get("flange_pipe_label", u""))
                if restore_state and saved_pipe:
                    if saved_pipe in pipes:
                        pipe_idx = pipes.index(saved_pipe)
                    else:
                        saved_norm = fmt_decimal_text(saved_pipe)
                        for i, p in enumerate(pipes):
                            if fmt_decimal_text(p) == saved_norm:
                                pipe_idx = i
                                break
                self.cb_flange_pipe.SelectedIndex = pipe_idx
                self._update_combo_tooltip(self.cb_flange_pipe)
                self._load_flange_pns(pipes[pipe_idx], restore_state=restore_state)
            else:
                self.lbl_params_info.Text = u"Розміри: —"
                self._set_build_enabled(False)
            self.pb_preview.Invalidate()
            return

        # Звичайні одиночні вироби (кріплення, труби, відводи, переходи, трійники, заглушки, днища, прокат)
        rows, err = self.dm.load_standard_rows(std_meta)
        self.current_rows = rows
        self.current_flange_row = None

        if has_len:
            is_long = (builder_key in ROLLED_BUILDERS) or (builder_key == "round_pipe")
            self.num_length.Maximum = System.Decimal(20000.0 if is_long else 2500.0)
            self.num_length.Increment = System.Decimal(50.0 if is_long else 5.0)
            self.num_length.DecimalPlaces = 0 if is_long else 1
            target_len = self.saved_state.get("length") if restore_state else None
            if target_len is None:
                target_len = std_meta.get("default_length", 1000.0 if is_long else 80.0)
            set_num_safe(self.num_length, float(target_len))

        if err:
            fill_combo(self.cb_size, [])
            self.lbl_params_info.Text = u"Розміри: —"
            self._set_status(err, UITheme.STATUS_ERR)
            self._set_build_enabled(False)
            self.pb_preview.Invalidate()
            return

        sizes = [to_unicode(r["size"]) for r in self.current_rows]
        fill_combo(self.cb_size, [fmt_decimal_text(s) for s in sizes])
        self._set_status(self._default_status_text)

        if sizes:
            size_idx = 0
            saved_size = to_unicode(self.saved_state.get("size", u""))
            if restore_state and saved_size:
                if saved_size in sizes:
                    size_idx = sizes.index(saved_size)
                else:
                    saved_norm = fmt_decimal_text(saved_size)
                    for i, s in enumerate(sizes):
                        if fmt_decimal_text(s) == saved_norm:
                            size_idx = i
                            break
            self.cb_size.SelectedIndex = size_idx
            self._update_combo_tooltip(self.cb_size)
            self._sync_fitting_wall_defaults(builder_key, self.current_rows[size_idx])
            self._update_params_label(size_idx)
            self._apply_wall_validation(True)
        else:
            self.lbl_params_info.Text = u"Розміри: —"
            self._set_build_enabled(False)
        self.pb_preview.Invalidate()

    def _load_flange_pns(self, pipe_label, restore_state=False):
        self.current_flange_pn_options = self.dm.get_flange_pn_options_lazy(self.current_std_meta, pipe_label)
        self.current_flange_face_options = []
        self.current_flange_row = None

        fill_combo(self.cb_flange_pn, [lbl for lbl, _ in self.current_flange_pn_options])
        fill_combo(self.cb_flange_face, [])

        if self.current_flange_pn_options:
            pn_idx = 0
            saved_pn = to_unicode(self.saved_state.get("flange_pn_label", u""))
            if restore_state and saved_pn:
                saved_norm = fmt_decimal_text(saved_pn)
                for i, (lbl, _) in enumerate(self.current_flange_pn_options):
                    if lbl == saved_pn or fmt_decimal_text(lbl) == saved_norm:
                        pn_idx = i
                        break
            self.cb_flange_pn.SelectedIndex = pn_idx
            self._update_combo_tooltip(self.cb_flange_pn)
            self._load_flange_faces(self.current_flange_pn_options[pn_idx][1], restore_state=restore_state)
        else:
            self.lbl_params_info.Text = u"Розміри: —"
            self._set_build_enabled(False)

    def _load_flange_faces(self, row, restore_state=False):
        self.current_flange_row = row
        self.current_flange_face_options = get_flange_face_options(row)
        fill_combo(self.cb_flange_face, [lbl for _, lbl in self.current_flange_face_options])

        if self.current_flange_face_options:
            face_ids = [fid for fid, _ in self.current_flange_face_options]
            face_idx = 1 if len(face_ids) > 1 and face_ids[1] == u"1" else 0
            saved_face = to_unicode(self.saved_state.get("flange_face", u"")).strip()
            if restore_state and saved_face in face_ids:
                face_idx = face_ids.index(saved_face)
            self.cb_flange_face.SelectedIndex = face_idx
            self._update_combo_tooltip(self.cb_flange_face)
            self._sync_flange_pipe_defaults(row)
            if self.flange_joint_mode:
                j_ok = self.joint_ctrl.sync(self.dm, row, face_ids[face_idx], reset_gasket=True)
                self._apply_wall_validation(j_ok)
            else:
                self._apply_wall_validation(True)
            self._update_params_label(-1)
        else:
            self.lbl_params_info.Text = u"Розміри: —"
            self._set_build_enabled(False)

    # ==========================================================================
    # ГЛОБАЛЬНИЙ ШВИДКИЙ ПОШУК (CTRL+F)
    # ==========================================================================
    def _on_form_keydown(self, sender, args):
        if args.Control and args.KeyCode == WinForms.Keys.F:
            self.search_ctrl.focus()
            args.Handled = True
            args.SuppressKeyPress = True

    def _get_search_context(self):
        std_id = u""
        if (not self.fastener_kit_mode) and self.current_std_meta:
            std_id = to_unicode(self.current_std_meta.get("id", u""))
        cat = to_unicode(self.cb_category.SelectedItem) if self.cb_category.SelectedIndex >= 0 else u""
        return {"std_id": std_id, "category": cat, "group": self.current_group}

    def _apply_search_result(self, entry):
        """Миттєво переводить форму до знайденого розділу, категорії, стандарту й типорозміру."""
        self.search_ctrl.hide_popup()
        self._is_loading = True
        try:
            grp = to_unicode(entry.get("group", u""))
            cat = to_unicode(entry.get("category", u""))
            std_id = to_unicode(entry.get("std_id", u""))
            kind = entry.get("kind", "")

            if grp and grp != self.current_group:
                self._load_group_categories(grp, restore_state=False)

            cat_idx = -1
            for i in range(self.cb_category.Items.Count):
                if to_unicode(self.cb_category.Items[i]) == cat:
                    cat_idx = i
                    break
            if cat_idx >= 0:
                if self.cb_category.SelectedIndex != cat_idx or (cat == FASTENER_KIT_CATEGORY and not self.fastener_kit_mode):
                    self.cb_category.SelectedIndex = cat_idx
                    self._update_combo_tooltip(self.cb_category)
                    self._load_category_standards(cat, restore_state=False)

            if kind == "fastener_kit":
                self.pb_preview.Invalidate()
                self._set_status(u"Перехід: " + entry["title"], UITheme.STATUS_INFO)
                return

            std_idx = -1
            for i, s in enumerate(self.current_standards):
                if to_unicode(s.get("id", u"")) == std_id:
                    std_idx = i
                    break
            if std_idx >= 0:
                if entry.get("builder") == "flange":
                    want_joint = bool(entry.get("joint_mode", False))
                    if self.flange_joint_mode != want_joint:
                        self.flange_joint_mode = want_joint
                        self._update_flange_mode_buttons()

                self.cb_standard.SelectedIndex = std_idx
                self._update_combo_tooltip(self.cb_standard)
                self._load_standard_sizes(std_idx, restore_state=False)

                if kind == "item" and entry.get("size"):
                    target_sz = to_unicode(entry["size"])
                    for i, r in enumerate(self.current_rows):
                        if to_unicode(r.get(u"size", u"")) == target_sz:
                            self.cb_size.SelectedIndex = i
                            self._update_combo_tooltip(self.cb_size)
                            self._sync_fitting_wall_defaults(entry.get("builder", ""), r)
                            self._update_params_label(i)
                            self._apply_wall_validation(True)
                            break

                elif kind in ("flange_pipe", "flange_pn") and entry.get("pipe_label"):
                    target_pipe = to_unicode(entry["pipe_label"])
                    if target_pipe in self.current_flange_pipes:
                        p_idx = self.current_flange_pipes.index(target_pipe)
                        self.cb_flange_pipe.SelectedIndex = p_idx
                        self._update_combo_tooltip(self.cb_flange_pipe)
                        self._load_flange_pns(target_pipe, restore_state=False)

                        target_pn = to_unicode(entry.get("pn_label", u""))
                        if target_pn:
                            for i, (pn_lbl, pn_row) in enumerate(self.current_flange_pn_options):
                                if pn_lbl == target_pn:
                                    self.cb_flange_pn.SelectedIndex = i
                                    self._update_combo_tooltip(self.cb_flange_pn)
                                    self._load_flange_faces(pn_row, restore_state=False)
                                    break

            self.pb_preview.Invalidate()
            self._set_status(u"Перехід: " + entry["title"], UITheme.STATUS_INFO)
        finally:
            self._is_loading = False

        self.search_ctrl.clear_text()
        self.btn_build.Focus()

    # ==========================================================================
    # ОБРОБНИКИ ПОДІЙ UI
    # ==========================================================================
    def _on_group_btn_click(self, sender, args):
        if self._is_loading:
            return
        grp = to_unicode(sender.Tag)
        if grp == self.current_group:
            return
        self._is_loading = True
        try:
            self._load_group_categories(grp, restore_state=False)
            self.pb_preview.Invalidate()
        finally:
            self._is_loading = False

    def _on_lod_fea_click(self, sender, args):
        if self.lod != "FEA":
            self.lod = "FEA"
            self._update_lod_buttons()
            self.pb_preview.Invalidate()

    def _on_lod_full_click(self, sender, args):
        if self.lod != "FULL":
            self.lod = "FULL"
            self._update_lod_buttons()
            self.pb_preview.Invalidate()

    def _on_flange_single_click(self, sender, args):
        if self.flange_joint_mode:
            self.flange_joint_mode = False
            self._update_flange_mode_buttons()
            self._apply_mode_visibility(is_flange=True, is_fkit=False, has_len=False, builder_key="flange")
            self._apply_wall_validation(self.current_flange_row is not None)
            self._update_params_label(-1)
            self.pb_preview.Invalidate()

    def _on_flange_joint_click(self, sender, args):
        if not self.flange_joint_mode:
            self.flange_joint_mode = True
            self._update_flange_mode_buttons()
            self._apply_mode_visibility(is_flange=True, is_fkit=False, has_len=False, builder_key="flange")
            j_ok = self.joint_ctrl.sync(self.dm, self.current_flange_row, self._current_flange_face_id(), reset_gasket=True)
            self._apply_wall_validation(j_ok)
            self._update_params_label(-1)
            self.pb_preview.Invalidate()

    def _on_length_changed(self, sender, args):
        if not self._is_loading:
            self._update_params_label(self.cb_size.SelectedIndex)
            self.pb_preview.Invalidate()

    def _on_category_changed(self, sender, args):
        if self._is_loading:
            return
        self._is_loading = True
        try:
            self._update_combo_tooltip(self.cb_category)
            self._load_category_standards(self.cb_category.SelectedItem, restore_state=False)
        finally:
            self._is_loading = False

    def _on_standard_changed(self, sender, args):
        if self._is_loading:
            return
        self._is_loading = True
        try:
            self._update_combo_tooltip(self.cb_standard)
            self._load_standard_sizes(self.cb_standard.SelectedIndex, restore_state=False)
        finally:
            self._is_loading = False

    def _on_size_changed(self, sender, args):
        if not self._is_loading:
            self._update_combo_tooltip(self.cb_size)
            std_idx = self.cb_standard.SelectedIndex
            bkey = str(self.current_standards[std_idx].get("builder", "")) if 0 <= std_idx < len(self.current_standards) else ""
            sz_idx = self.cb_size.SelectedIndex
            if 0 <= sz_idx < len(self.current_rows) and bkey in (
                "round_pipe", "pipe_elbow", "concentric_reducer", "eccentric_reducer",
                "pipe_tee", "elliptical_cap", "elliptical_head", "standalone_gasket"
            ):
                self._is_loading = True
                try:
                    self._sync_fitting_wall_defaults(bkey, self.current_rows[sz_idx])
                finally:
                    self._is_loading = False
            self._update_params_label(sz_idx)
            self._apply_wall_validation(sz_idx >= 0)
            self.pb_preview.Invalidate()

    def _on_flange_pipe_stub_changed(self, sender, args):
        stub_on = bool(self.chk_fl_pipe.Checked)
        self.num_fl_pipe_s.Enabled = stub_on
        self.num_fl_pipe_l.Enabled = stub_on
        if not self._is_loading:
            base_ok = (
                self.joint_ctrl.sync(self.dm, self.current_flange_row, self._current_flange_face_id(), reset_gasket=False)
                if self.flange_joint_mode
                else (self.current_flange_row is not None)
            )
            self._apply_wall_validation(base_ok)
            self._update_params_label(-1)
            self.pb_preview.Invalidate()

    def _on_fitting_param_changed(self, sender, args):
        if not self._is_loading:
            self._update_params_label(self.cb_size.SelectedIndex)
            self._apply_wall_validation(self.cb_size.SelectedIndex >= 0)
            self.pb_preview.Invalidate()

    def _on_flange_pipe_changed(self, sender, args):
        if self._is_loading:
            return
        self._is_loading = True
        try:
            self._update_combo_tooltip(self.cb_flange_pipe)
            idx = self.cb_flange_pipe.SelectedIndex
            if 0 <= idx < len(self.current_flange_pipes):
                self._load_flange_pns(self.current_flange_pipes[idx], restore_state=False)
            self.pb_preview.Invalidate()
        finally:
            self._is_loading = False

    def _on_flange_pn_changed(self, sender, args):
        if self._is_loading:
            return
        self._is_loading = True
        try:
            self._update_combo_tooltip(self.cb_flange_pn)
            idx = self.cb_flange_pn.SelectedIndex
            if 0 <= idx < len(self.current_flange_pn_options):
                self._load_flange_faces(self.current_flange_pn_options[idx][1], restore_state=False)
            self.pb_preview.Invalidate()
        finally:
            self._is_loading = False

    def _on_flange_face_changed(self, sender, args):
        if self._is_loading:
            return
        self._update_combo_tooltip(self.cb_flange_face)
        if self.flange_joint_mode:
            j_ok = self.joint_ctrl.sync(self.dm, self.current_flange_row, self._current_flange_face_id(), reset_gasket=True)
            self._apply_wall_validation(j_ok)
        self._update_params_label(-1)
        self.pb_preview.Invalidate()

    def _on_joint_changed(self, reset_gasket=False):
        if self._is_loading or (not self.flange_joint_mode):
            return
        j_ok = self.joint_ctrl.sync(self.dm, self.current_flange_row, self._current_flange_face_id(), reset_gasket=reset_gasket)
        self._apply_wall_validation(j_ok)
        self._update_params_label(-1)
        self.pb_preview.Invalidate()

    def _on_fkit_changed(self, reload_sizes=False):
        if self._is_loading or (not self.fastener_kit_mode):
            return
        self.fkit_ctrl.sync(self.dm, self.saved_state, reload_sizes=reload_sizes, restore_state=False)
        self._update_params_label(-1)
        self.pb_preview.Invalidate()

    # ==========================================================================
    # ЗБЕРЕЖЕННЯ СТАНУ, ОНОВЛЕННЯ БАЗИ ТА ПОБУДОВА 3D
    # ==========================================================================
    def _collect_state(self):
        std_id = u""
        idx_s = self.cb_standard.SelectedIndex
        if (not self.fastener_kit_mode) and 0 <= idx_s < len(self.current_standards):
            std_id = to_unicode(self.current_standards[idx_s].get("id", u""))

        pipe_lbl = u""
        p_idx = self.cb_flange_pipe.SelectedIndex
        if 0 <= p_idx < len(self.current_flange_pipes):
            pipe_lbl = self.current_flange_pipes[p_idx]

        pn_lbl = u""
        pn_idx = self.cb_flange_pn.SelectedIndex
        if 0 <= pn_idx < len(self.current_flange_pn_options):
            pn_lbl = self.current_flange_pn_options[pn_idx][0]

        sz_val = u""
        sz_idx = self.cb_size.SelectedIndex
        if 0 <= sz_idx < len(self.current_rows):
            sz_val = to_unicode(self.current_rows[sz_idx].get(u"size", u""))

        state = {
            "base_dir": self.source_base_dir,
            "group": self.current_group,
            "category": to_unicode(self.cb_category.SelectedItem) if self.cb_category.SelectedIndex >= 0 else u"",
            "standard_id": std_id,
            "size": sz_val,
            "length": float(self.num_length.Value),
            "lod": self.lod,
            "flange_pipe_label": pipe_lbl,
            "flange_pn_label": pn_lbl,
            "flange_face": self._current_flange_face_id(),
            "flange_joint_mode": bool(self.flange_joint_mode),
            "flange_has_pipe_stub": bool(self.chk_fl_pipe.Checked),
            "flange_pipe_wall": float(self.num_fl_pipe_s.Value),
            "flange_pipe_len": float(self.num_fl_pipe_l.Value),
            "elbow_angle": self._selected_elbow_angle(),
        }
        state.update(self.joint_ctrl.collect_state())
        state.update(self.fkit_ctrl.collect_state(self.saved_state))
        return state

    def _save_current_state(self):
        if self.dm.is_loaded:
            StateManager.save(self._collect_state())

    def _refresh_database_from_source(self, source_dir):
        prev_cursor = self.form.Cursor
        try:
            self.form.Cursor = WinForms.Cursors.WaitCursor
            self._set_status(u"Синхронізація бази...", UITheme.STATUS_INFO)
            WinForms.Application.DoEvents()

            src_u = to_unicode(source_dir)
            if self._is_local_mode and IO.File.Exists(IO.Path.Combine(IO.Path.Combine(src_u, u"data"), u"catalog.json")):
                self.source_base_dir = src_u
                self._default_status_text = u"Локальний режим бази: " + self.source_base_dir
                self.saved_state = self._collect_state()
                self.dm.reload(src_u)
                self._refresh_from_data_manager(restore_state=True)
                self._save_current_state()
                self._set_status(u"Локальну базу перечитано: " + src_u, UITheme.STATUS_OK)
                return

            copied = sync_data_to_cache(src_u, get_cache_dir())
            self._is_local_mode = False
            self.source_base_dir = src_u
            self._default_status_text = u"Локальний кеш активний (натисніть 'Оновити' для синхронізації з базою)"
            self.saved_state = self._collect_state()
            self.dm.reload(get_cache_dir())
            self._refresh_from_data_manager(restore_state=True)
            self._save_current_state()

            if getattr(_core, "CODE_NEEDS_RELOAD", False):
                self._set_status(
                    u"Базу ({0} ф.) і код оновлено! Закрийте та відкрийте вікно ще раз.".format(copied),
                    UITheme.STATUS_OK
                )
            else:
                self._set_status(u"Базу оновлено! Скопійовано файлів: {0}".format(copied), UITheme.STATUS_OK)
        except Exception as ex:
            self._set_status(u"Помилка синхронізації бази.", UITheme.STATUS_ERR)
            print(traceback.format_exc())
            WinForms.MessageBox.Show(u"Не вдалося оновити базу:\n" + to_unicode(str(ex)), APP_TITLE)
        finally:
            self.form.Cursor = prev_cursor

    def _on_browse_click(self, sender, args):
        dlg = WinForms.FolderBrowserDialog()
        dlg.Description = u"Оберіть кореневу папку бази стандартних виробів (яка містить папку data)"
        if IO.Directory.Exists(self.source_base_dir):
            dlg.SelectedPath = self.source_base_dir
        if dlg.ShowDialog() == WinForms.DialogResult.OK:
            self._refresh_database_from_source(dlg.SelectedPath)

    def _on_reload_click(self, sender, args):
        self._refresh_database_from_source(self.source_base_dir)

    def _on_build_click(self, sender, args):
        self._save_current_state()
        prev_cursor = self.form.Cursor
        try:
            self.form.Cursor = WinForms.Cursors.WaitCursor

            # 1. Автономне кругове кріплення без фланців
            if self.fastener_kit_mode:
                grp_name = self.fkit_ctrl.build_and_commit(self.dm, self.lod)
                self._set_status(u"Готово! Побудовано: {0}".format(grp_name), UITheme.STATUS_OK)
                return

            std_idx = self.cb_standard.SelectedIndex
            if std_idx < 0 or std_idx >= len(self.current_standards):
                self._set_status(u"Оберіть стандарт.", UITheme.STATUS_ERR)
                return

            std_meta = self.current_standards[std_idx]
            builder_key = str(std_meta.get("builder", ""))

            # 2. Фланці (одиночний або повне з'єднання)
            if builder_key == "flange":
                row = self.current_flange_row
                if row is None:
                    self._set_status(u"Оберіть типорозмір фланця.", UITheme.STATUS_ERR)
                    return
                face_id = self._current_flange_face_id()
                stub_opts = self._get_flange_pipe_stub_opts()

                if self.flange_joint_mode:
                    asm_name = self.joint_ctrl.build_and_commit(
                        self.dm, std_meta, row, face_id, self.lod, pipe_stub_opts=stub_opts
                    )
                    self._set_status(u"Готово! Побудовано: {0}".format(asm_name), UITheme.STATUS_OK)
                    return

                sw = make_stopwatch()
                opts = {
                    "lod": self.lod,
                    "face": face_id,
                    "flange_type": to_unicode(std_meta.get("flange_type", u"flat")),
                    "has_pipe_stub": stub_opts["has_pipe_stub"],
                    "pipe_wall_t": stub_opts["pipe_wall_t"],
                    "pipe_length": stub_opts["pipe_length"],
                }
                built = BUILDER_REGISTRY["flange"](LocalFrame.world(), row, opts)
                t_build = sw.ElapsedMilliseconds
                sw.Restart()
                grp_name = make_part_group_name("flange", std_meta, row, opts)
                CAEHelper.commit_bodies(grp_name, built, create_component=True, create_ns=False, white_color=False)
                print("[BUILD] Total: build={0} ms, commit+color={1} ms".format(t_build, sw.ElapsedMilliseconds))
                self._set_status(u"Готово! Побудовано: {0}".format(grp_name), UITheme.STATUS_OK)
                return

            # 3. Усі інші одиночні вироби (кріплення, труби, відводи, переходи, трійники, заглушки, днища, прокат)
            size_idx = self.cb_size.SelectedIndex
            if size_idx < 0 or size_idx >= len(self.current_rows):
                self._set_status(u"Оберіть типорозмір.", UITheme.STATUS_ERR)
                return

            if builder_key not in BUILDER_REGISTRY:
                WinForms.MessageBox.Show(
                    u"Будівельник '{0}' ще не реалізований.".format(to_unicode(builder_key)),
                    APP_TITLE
                )
                return

            row = self.current_rows[size_idx]
            length_val = float(self.num_length.Value)
            options = {
                "length": length_val,
                "lod": self.lod,
                "use_d_eff": False,
                "variant": self._selected_variant_code(),
                "aux_opt1": bool(self.chk_aux1.Checked),
                "aux_opt2": bool(self.chk_aux2.Checked),
            }
            if builder_key == "pipe_elbow":
                options["angle_deg"] = self._selected_elbow_angle()
                options["wall_t"] = float(self.num_wall_t.Value)
            elif builder_key in ("round_pipe", "elliptical_cap", "elliptical_head", "standalone_gasket"):
                options["wall_t"] = float(self.num_wall_t.Value)
            elif builder_key in ("concentric_reducer", "eccentric_reducer", "pipe_tee"):
                options["wall_t"] = float(self.num_wall_t.Value)
                options["wall_t1"] = float(self.num_wall_t1.Value)

            sw = make_stopwatch()
            built = BUILDER_REGISTRY[builder_key](LocalFrame.world(), row, options)
            t_build = sw.ElapsedMilliseconds
            sw.Restart()

            grp_name = make_part_group_name(builder_key, std_meta, row, options)
            is_fastener = (builder_key in FASTENER_BUILDERS)
            dbs = CAEHelper.commit_bodies(grp_name, built, create_component=True, create_ns=False, white_color=is_fastener)
            if builder_key == "standalone_gasket" and dbs:
                CAEHelper._set_color(dbs, Drawing.Color.FromArgb(95, 108, 124))
            print("[BUILD] Total: build={0} ms, commit+color={1} ms".format(t_build, sw.ElapsedMilliseconds))
            self._set_status(u"Готово! Побудовано: {0}".format(grp_name), UITheme.STATUS_OK)
        except Exception as ex:
            self._set_status(u"Помилка побудови (див. консоль).", UITheme.STATUS_ERR)
            print("=== StandardParts_SC Error ===")
            print(traceback.format_exc())
            WinForms.MessageBox.Show(u"Помилка побудови:\n" + to_unicode(str(ex)), APP_TITLE)
        finally:
            self.form.Cursor = prev_cursor

    def _on_form_closing(self, sender, args):
        self._save_current_state()

    def _on_close_click(self, sender, args):
        self.form.Close()


# ==============================================================================
# ТОЧКА ВХОДУ СЕСІЇ
# ==============================================================================
def run_app(default_base_dir=DEFAULT_BASE_DIR, local_base_dir=None):
    global _SESSION_DM, _SESSION_CACHE_DIR

    saved_state = StateManager.load()
    startup_mark("State load")

    is_local_mode = False
    if local_base_dir:
        local_cat = IO.Path.Combine(IO.Path.Combine(to_unicode(local_base_dir), u"data"), u"catalog.json")
        if IO.File.Exists(local_cat):
            is_local_mode = True

    init_warning = None
    if is_local_mode:
        source_base = to_unicode(local_base_dir)
        active_data_base = source_base
        startup_mark("Local workspace data/ active (no %LOCALAPPDATA% override)")
    else:
        source_base = saved_state.get("base_dir", default_base_dir) or default_base_dir
        active_data_base = get_cache_dir()
        cache_catalog = IO.Path.Combine(IO.Path.Combine(active_data_base, u"data"), u"catalog.json")

        if not IO.File.Exists(cache_catalog):
            try:
                sync_data_to_cache(source_base, active_data_base)
                startup_mark("Initial sync Y: -> local cache")
            except Exception as ex:
                init_warning = u"Не вдалося створити кеш: " + to_unicode(str(ex))
                print(traceback.format_exc())
                startup_mark("Initial sync FAILED")
        else:
            startup_mark("Local cache ready (no Y: access)")

    if _SESSION_DM is not None and _SESSION_CACHE_DIR == active_data_base and _SESSION_DM.is_loaded:
        dm = _SESSION_DM
        startup_mark("DataManager reused from RAM cache")
    else:
        dm = DataManager(active_data_base)
        if (not dm.is_loaded) and (not is_local_mode) and init_warning is None:
            try:
                sync_data_to_cache(source_base, active_data_base)
                dm.reload(active_data_base)
                startup_mark("Cache recovery sync")
            except Exception as ex:
                init_warning = u"Кеш пошкоджено, відновлення не вдалося: " + to_unicode(str(ex))
                print(traceback.format_exc())
        _SESSION_DM = dm
        _SESSION_CACHE_DIR = active_data_base
        startup_mark("DataManager / catalog load")

    form = StandardPartsForm(
        dm, source_base, saved_state, init_warning=init_warning, is_local_mode=is_local_mode
    )
    form.show_dialog()