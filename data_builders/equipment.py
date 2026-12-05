# -*- coding: utf-8 -*-
"""
Генерація CSV-таблиць для розділу «Обладнання» (v0.17.0):
- Опори апаратів: лапи вертикальних апаратів (АТК 24.200.03-90 Тип 1), сідлові опори (ОСТ 26-2091-93)
- Бобишки приварні КВПіА (АТК 26-18-5-93 / ОСТ 26-2040) та хомути трубні (ГОСТ 24137-80)
- Такелажні (стропові) вушка (ГОСТ 13716-73 / АТК 24.200.01-90)
- Підшипники кочення (ГОСТ 8338-75 / ISO 15 — серії 60xx, 62xx, 63xx)
"""

from __future__ import unicode_literals

import json
import os

from data_builders import SRC, to_unicode, fmt_num, load_json, write_csv, write_utf8, rel_join


# ==============================================================================
# 1. ОПОРИ АПАРАТІВ (ЛАПИ АТК 24.200.03-90 ТА СІДЛОВІ ОСТ 26-2091-93)
# ==============================================================================
# Лапи вертикальних апаратів АТК 24.200.03-90 Тип 1:
# (load_kn, B_width, L_out, H_height, b_base, s_rib, s_base, s_pad, d_bolt, rib_gap, d_shell_def)
_VESSEL_LUG_ROWS = [
    (4, 100.0, 120.0, 220.0, 100.0, 6.0, 10.0, 6.0, 14.0, 60.0, 500.0),
    (10, 130.0, 160.0, 295.0, 130.0, 8.0, 14.0, 8.0, 18.0, 80.0, 800.0),
    (25, 160.0, 200.0, 365.0, 160.0, 10.0, 16.0, 10.0, 22.0, 100.0, 1000.0),
    (40, 200.0, 240.0, 440.0, 200.0, 12.0, 20.0, 12.0, 26.0, 120.0, 1200.0),
    (63, 230.0, 280.0, 515.0, 230.0, 14.0, 25.0, 14.0, 33.0, 140.0, 1600.0),
    (100, 290.0, 350.0, 660.0, 290.0, 16.0, 30.0, 16.0, 39.0, 180.0, 2000.0),
    (160, 390.0, 480.0, 875.0, 390.0, 20.0, 36.0, 20.0, 45.0, 240.0, 2400.0),
    (250, 500.0, 600.0, 1080.0, 500.0, 24.0, 45.0, 24.0, 52.0, 320.0, 3000.0),
]

# Сідлові опори горизонтальних апаратів ОСТ 26-2091-93 (кут обхвату 120°):
# (D_vessel, H_center, B_width, L_base, s_base, s_web, s_rib, s_pad, b_pad, d_bolt, n_bolts)
_SADDLE_SUPPORT_ROWS = [
    (400.0, 400.0, 340.0, 160.0, 12.0, 8.0, 8.0, 6.0, 200.0, 18.0, 2),
    (500.0, 450.0, 420.0, 180.0, 12.0, 8.0, 8.0, 6.0, 220.0, 18.0, 2),
    (600.0, 500.0, 510.0, 200.0, 14.0, 8.0, 8.0, 8.0, 250.0, 22.0, 2),
    (800.0, 600.0, 680.0, 220.0, 16.0, 10.0, 10.0, 8.0, 280.0, 22.0, 4),
    (1000.0, 700.0, 850.0, 250.0, 18.0, 10.0, 10.0, 10.0, 320.0, 26.0, 4),
    (1200.0, 800.0, 1020.0, 280.0, 20.0, 12.0, 10.0, 10.0, 350.0, 26.0, 4),
    (1400.0, 900.0, 1190.0, 300.0, 20.0, 12.0, 12.0, 12.0, 380.0, 30.0, 4),
    (1600.0, 1000.0, 1360.0, 320.0, 22.0, 14.0, 12.0, 12.0, 420.0, 30.0, 4),
    (2000.0, 1200.0, 1700.0, 360.0, 25.0, 16.0, 14.0, 14.0, 480.0, 33.0, 4),
    (2200.0, 1300.0, 1870.0, 380.0, 25.0, 16.0, 14.0, 16.0, 500.0, 36.0, 4),
    (2400.0, 1400.0, 2040.0, 400.0, 28.0, 18.0, 16.0, 16.0, 520.0, 36.0, 4),
]


def build_vessel_supports():
    standards_meta = []

    # 1. Лапи АТК 24.200.03-90
    rel_json = "equipment/atk-24-200-03-90.json"
    src_path = rel_join(SRC, rel_json)
    if not os.path.isfile(src_path):
        items = [
            {"load_kn": q, "B": B, "L_out": L, "H": H, "b_base": bb, "s_rib": sr,
             "s_base": sb, "s_pad": sp, "d_bolt": db, "rib_gap": rg, "d_shell_def": ds}
            for q, B, L, H, bb, sr, sb, sp, db, rg, ds in _VESSEL_LUG_ROWS
        ]
        write_utf8(src_path, json.dumps({
            "id": "atk-24-200-03-90", "document": "АТК 24.200.03-90",
            "title": "Лапи опорні вертикальних апаратів (Тип 1 зварні)", "unit": "mm", "items": items
        }, ensure_ascii=False, indent=2) + "\n")
    data = load_json(rel_json)
    rows = [
        {"size": "Q={0} кН (B={1}, H={2})".format(it["load_kn"], fmt_num(it["B"]), fmt_num(it["H"])),
         "load_kn": to_unicode(it["load_kn"]), "B": fmt_num(it["B"]), "L_out": fmt_num(it["L_out"]),
         "H": fmt_num(it["H"]), "b_base": fmt_num(it["b_base"]), "s_rib": fmt_num(it["s_rib"]),
         "s_base": fmt_num(it["s_base"]), "s_pad": fmt_num(it["s_pad"]), "d_bolt": fmt_num(it["d_bolt"]),
         "rib_gap": fmt_num(it["rib_gap"]), "d_shell_def": fmt_num(it["d_shell_def"])}
        for it in data.get("items", [])
    ]
    write_csv("equipment/atk-24-200-03-90.csv",
              ["size", "load_kn", "B", "L_out", "H", "b_base", "s_rib", "s_base", "s_pad", "d_bolt", "rib_gap", "d_shell_def"], rows)
    standards_meta.append({
        "id": "atk-24-200-03-90", "name": "АТК 24.200.03-90 (Тип 1) — Лапи вертикальних апаратів",
        "builder": "vessel_lug", "csv_file": "equipment/atk-24-200-03-90.csv", "has_length": False,
    })

    # 2. Сідлові опори ОСТ 26-2091-93
    rel_json = "equipment/ost-26-2091-93.json"
    src_path = rel_join(SRC, rel_json)
    if not os.path.isfile(src_path):
        items = [
            {"D_vessel": dv, "H_center": hc, "B_width": bw, "L_base": lb, "s_base": sb,
             "s_web": sw, "s_rib": sr, "s_pad": sp, "b_pad": bp, "d_bolt": db, "n_bolts": nb}
            for dv, hc, bw, lb, sb, sw, sr, sp, bp, db, nb in _SADDLE_SUPPORT_ROWS
        ]
        write_utf8(src_path, json.dumps({
            "id": "ost-26-2091-93", "document": "ОСТ 26-2091-93",
            "title": "Опори сідлові горизонтальних апаратів (120°)", "unit": "mm", "items": items
        }, ensure_ascii=False, indent=2) + "\n")
    data = load_json(rel_json)
    rows = [
        {"size": "Ø{0} мм (H={1}, B={2})".format(fmt_num(it["D_vessel"]), fmt_num(it["H_center"]), fmt_num(it["B_width"])),
         "D_vessel": fmt_num(it["D_vessel"]), "H_center": fmt_num(it["H_center"]),
         "B_width": fmt_num(it["B_width"]), "L_base": fmt_num(it["L_base"]),
         "s_base": fmt_num(it["s_base"]), "s_web": fmt_num(it["s_web"]), "s_rib": fmt_num(it["s_rib"]),
         "s_pad": fmt_num(it["s_pad"]), "b_pad": fmt_num(it["b_pad"]),
         "d_bolt": fmt_num(it["d_bolt"]), "n_bolts": to_unicode(it["n_bolts"])}
        for it in data.get("items", [])
    ]
    write_csv("equipment/ost-26-2091-93.csv",
              ["size", "D_vessel", "H_center", "B_width", "L_base", "s_base", "s_web", "s_rib", "s_pad", "b_pad", "d_bolt", "n_bolts"], rows)
    standards_meta.append({
        "id": "ost-26-2091-93", "name": "ОСТ 26-2091-93 — Опори сідлові горизонтальних апаратів",
        "builder": "saddle_support", "csv_file": "equipment/ost-26-2091-93.csv", "has_length": False,
    })

    return standards_meta


# ==============================================================================
# 2. БОБИШКИ КВПіА (АТК 26-18-5-93) ТА ХОМУТИ ТРУБНІ (ГОСТ 24137-80)
# ==============================================================================
# (thread_lbl, D_out, d_thread, d_bore, h_thread, def_len)
_BOSS_ROWS = [
    ("M12×1,5", 26.0, 10.5, 6.0, 18.0, 45.0),
    ("M16×1,5", 30.0, 14.5, 8.0, 20.0, 50.0),
    ("M20×1,5", 34.0, 18.5, 10.0, 24.0, 55.0),
    ("G1/2", 36.0, 19.0, 12.0, 24.0, 60.0),
    ("M27×2", 45.0, 25.0, 16.0, 28.0, 70.0),
    ("G3/4", 45.0, 24.5, 16.0, 28.0, 70.0),
    ("M33×2", 54.0, 31.0, 20.0, 32.0, 80.0),
    ("G1", 56.0, 30.5, 22.0, 32.0, 80.0),
]

# Хомути трубні (U-болти) ГОСТ 24137-80:
# (dn, D_pipe, d_rod, C_span, H_leg, l_thread, nut_s, nut_m, wash_dout, wash_t)
_PIPE_CLAMP_ROWS = [
    (15, 21.3, 8.0, 31.0, 50.0, 30.0, 13.0, 6.5, 16.0, 1.6),
    (20, 26.9, 8.0, 37.0, 55.0, 30.0, 13.0, 6.5, 16.0, 1.6),
    (25, 33.7, 8.0, 44.0, 60.0, 35.0, 13.0, 6.5, 16.0, 1.6),
    (32, 42.4, 10.0, 55.0, 70.0, 40.0, 16.0, 8.0, 20.0, 2.0),
    (40, 48.3, 10.0, 61.0, 75.0, 40.0, 16.0, 8.0, 20.0, 2.0),
    (50, 60.3, 10.0, 73.0, 85.0, 45.0, 16.0, 8.0, 20.0, 2.0),
    (65, 76.1, 12.0, 91.0, 100.0, 50.0, 18.0, 10.0, 24.0, 2.5),
    (80, 88.9, 12.0, 104.0, 110.0, 50.0, 18.0, 10.0, 24.0, 2.5),
    (100, 114.3, 12.0, 130.0, 130.0, 55.0, 18.0, 10.0, 24.0, 2.5),
    (125, 139.7, 16.0, 160.0, 155.0, 65.0, 24.0, 13.0, 30.0, 3.0),
    (150, 168.3, 16.0, 188.0, 175.0, 70.0, 24.0, 13.0, 30.0, 3.0),
    (200, 219.1, 16.0, 240.0, 210.0, 75.0, 24.0, 13.0, 30.0, 3.0),
    (250, 273.0, 20.0, 298.0, 250.0, 85.0, 30.0, 16.0, 37.0, 3.0),
    (300, 325.0, 20.0, 350.0, 285.0, 90.0, 30.0, 16.0, 37.0, 3.0),
    (400, 426.0, 24.0, 456.0, 350.0, 100.0, 36.0, 19.0, 44.0, 4.0),
    (500, 530.0, 24.0, 560.0, 415.0, 110.0, 36.0, 19.0, 44.0, 4.0),
]


def build_bosses_and_clamps():
    standards_meta = []

    # 1. Бобишки КВПіА
    rel_json = "equipment/atk-26-18-5-93.json"
    src_path = rel_join(SRC, rel_json)
    if not os.path.isfile(src_path):
        items = [
            {"thread_lbl": tl, "D_out": do, "d_thread": dt, "d_bore": db, "h_thread": ht, "def_len": dl}
            for tl, do, dt, db, ht, dl in _BOSS_ROWS
        ]
        write_utf8(src_path, json.dumps({
            "id": "atk-26-18-5-93", "document": "АТК 26-18-5-93 / ОСТ 26-2040",
            "title": "Бобишки приварні під КВПіА (манометри/термометри)", "unit": "mm", "items": items
        }, ensure_ascii=False, indent=2) + "\n")
    data = load_json(rel_json)
    rows = [
        {"size": "{0} (Ø{1})".format(it["thread_lbl"], fmt_num(it["D_out"])),
         "thread_lbl": to_unicode(it["thread_lbl"]), "D_out": fmt_num(it["D_out"]),
         "d_thread": fmt_num(it["d_thread"]), "d_bore": fmt_num(it["d_bore"]),
         "h_thread": fmt_num(it["h_thread"]), "def_len": fmt_num(it["def_len"])}
        for it in data.get("items", [])
    ]
    write_csv("equipment/atk-26-18-5-93.csv", ["size", "thread_lbl", "D_out", "d_thread", "d_bore", "h_thread", "def_len"], rows)
    standards_meta.append({
        "id": "atk-26-18-5-93", "name": "АТК 26-18-5-93 / ОСТ 26-2040 — Бобишки під КВПіА",
        "builder": "instrument_boss", "csv_file": "equipment/atk-26-18-5-93.csv",
        "has_length": True, "default_length": 60,
    })

    # 2. Хомути трубні ГОСТ 24137-80
    rel_json = "equipment/gost-24137-80.json"
    src_path = rel_join(SRC, rel_json)
    if not os.path.isfile(src_path):
        items = [
            {"dn": dn, "D_pipe": dp, "d_rod": dr, "C_span": cs, "H_leg": hl,
             "l_thread": lt, "nut_s": ns, "nut_m": nm, "wash_dout": wd, "wash_t": wt}
            for dn, dp, dr, cs, hl, lt, ns, nm, wd, wt in _PIPE_CLAMP_ROWS
        ]
        write_utf8(src_path, json.dumps({
            "id": "gost-24137-80", "document": "ГОСТ 24137-80",
            "title": "Хомути трубні (U-подібні скоби)", "unit": "mm", "items": items
        }, ensure_ascii=False, indent=2) + "\n")
    data = load_json(rel_json)
    rows = [
        {"size": "DN {0} — Ø{1} (M{2})".format(it["dn"], fmt_num(it["D_pipe"]), fmt_num(it["d_rod"])),
         "dn": to_unicode(it["dn"]), "D_pipe": fmt_num(it["D_pipe"]), "d_rod": fmt_num(it["d_rod"]),
         "C_span": fmt_num(it["C_span"]), "H_leg": fmt_num(it["H_leg"]), "l_thread": fmt_num(it["l_thread"]),
         "nut_s": fmt_num(it["nut_s"]), "nut_m": fmt_num(it["nut_m"]),
         "wash_dout": fmt_num(it["wash_dout"]), "wash_t": fmt_num(it["wash_t"])}
        for it in data.get("items", [])
    ]
    write_csv("equipment/gost-24137-80.csv",
              ["size", "dn", "D_pipe", "d_rod", "C_span", "H_leg", "l_thread", "nut_s", "nut_m", "wash_dout", "wash_t"], rows)
    standards_meta.append({
        "id": "gost-24137-80", "name": "ГОСТ 24137-80 — Хомути трубні (U-подібні скоби)",
        "builder": "pipe_clamp", "csv_file": "equipment/gost-24137-80.csv", "has_length": False,
    })

    return standards_meta


# ==============================================================================
# 3. ТАКЕЛАЖНІ ВУШКА (ГОСТ 13716-73 / АТК 24.200.01-90)
# ==============================================================================
# (q_ton, B_base, H_center, R_top, d_eye, S_thick, pad_L, pad_B, pad_s)
_LIFTING_LUG_ROWS = [
    (1.0, 90.0, 55.0, 32.0, 26.0, 14.0, 150.0, 90.0, 8.0),
    (1.6, 110.0, 65.0, 38.0, 32.0, 16.0, 170.0, 100.0, 10.0),
    (2.5, 130.0, 80.0, 46.0, 40.0, 20.0, 200.0, 120.0, 10.0),
    (4.0, 160.0, 95.0, 58.0, 50.0, 24.0, 240.0, 140.0, 12.0),
    (6.3, 200.0, 120.0, 72.0, 64.0, 30.0, 290.0, 170.0, 14.0),
    (10.0, 250.0, 150.0, 90.0, 80.0, 38.0, 350.0, 200.0, 16.0),
    (16.0, 310.0, 185.0, 112.0, 100.0, 48.0, 430.0, 240.0, 20.0),
    (25.0, 380.0, 230.0, 140.0, 125.0, 60.0, 520.0, 290.0, 24.0),
]


def build_lifting_lugs():
    rel_json = "equipment/gost-13716-73.json"
    src_path = rel_join(SRC, rel_json)
    if not os.path.isfile(src_path):
        items = [
            {"q_ton": q, "B_base": B, "H_center": H, "R_top": R, "d_eye": de,
             "S_thick": S, "pad_L": pl, "pad_B": pb, "pad_s": ps}
            for q, B, H, R, de, S, pl, pb, ps in _LIFTING_LUG_ROWS
        ]
        write_utf8(src_path, json.dumps({
            "id": "gost-13716-73", "document": "ГОСТ 13716-73 / АТК 24.200.01-90",
            "title": "Вушка монтажні стропові (Тип 3)", "unit": "mm", "items": items
        }, ensure_ascii=False, indent=2) + "\n")
    data = load_json(rel_json)
    rows = [
        {"size": "Q={0} т (Ø{1}, S={2})".format(fmt_num(it["q_ton"]), fmt_num(it["d_eye"]), fmt_num(it["S_thick"])),
         "q_ton": fmt_num(it["q_ton"]), "B_base": fmt_num(it["B_base"]), "H_center": fmt_num(it["H_center"]),
         "R_top": fmt_num(it["R_top"]), "d_eye": fmt_num(it["d_eye"]), "S_thick": fmt_num(it["S_thick"]),
         "pad_L": fmt_num(it["pad_L"]), "pad_B": fmt_num(it["pad_B"]), "pad_s": fmt_num(it["pad_s"])}
        for it in data.get("items", [])
    ]
    write_csv("equipment/gost-13716-73.csv",
              ["size", "q_ton", "B_base", "H_center", "R_top", "d_eye", "S_thick", "pad_L", "pad_B", "pad_s"], rows)
    return [{
        "id": "gost-13716-73", "name": "ГОСТ 13716-73 / АТК 24.200.01-90 — Вушка стропові приварні",
        "builder": "lifting_lug", "csv_file": "equipment/gost-13716-73.csv", "has_length": False,
    }]


# ==============================================================================
# 4. ПІДШИПНИКИ КОЧЕННЯ (ГОСТ 8338-75 / ISO 15 — 60xx, 62xx, 63xx)
# ==============================================================================
# (code, d, D, B, r)
_BEARING_60XX_ROWS = [
    ("6000", 10.0, 26.0, 8.0, 0.3), ("6001", 12.0, 28.0, 8.0, 0.3), ("6002", 15.0, 32.0, 9.0, 0.3),
    ("6003", 17.0, 35.0, 10.0, 0.3), ("6004", 20.0, 42.0, 12.0, 0.6), ("6005", 25.0, 47.0, 12.0, 0.6),
    ("6006", 30.0, 55.0, 13.0, 1.0), ("6007", 35.0, 62.0, 14.0, 1.0), ("6008", 40.0, 68.0, 15.0, 1.0),
    ("6009", 45.0, 75.0, 16.0, 1.0), ("6010", 50.0, 80.0, 16.0, 1.0), ("6011", 55.0, 90.0, 18.0, 1.1),
    ("6012", 60.0, 95.0, 18.0, 1.1), ("6013", 65.0, 100.0, 18.0, 1.1), ("6014", 70.0, 110.0, 20.0, 1.1),
    ("6015", 75.0, 115.0, 20.0, 1.1), ("6016", 80.0, 125.0, 22.0, 1.1), ("6018", 90.0, 140.0, 24.0, 1.5),
    ("6020", 100.0, 150.0, 24.0, 1.5), ("6022", 110.0, 170.0, 28.0, 2.0), ("6024", 120.0, 180.0, 28.0, 2.0),
]

_BEARING_62XX_ROWS = [
    ("6200", 10.0, 30.0, 9.0, 0.6), ("6201", 12.0, 32.0, 10.0, 0.6), ("6202", 15.0, 35.0, 11.0, 0.6),
    ("6203", 17.0, 40.0, 12.0, 0.6), ("6204", 20.0, 47.0, 14.0, 1.0), ("6205", 25.0, 52.0, 15.0, 1.0),
    ("6206", 30.0, 62.0, 16.0, 1.0), ("6207", 35.0, 72.0, 17.0, 1.1), ("6208", 40.0, 80.0, 18.0, 1.1),
    ("6209", 45.0, 85.0, 19.0, 1.1), ("6210", 50.0, 90.0, 20.0, 1.1), ("6211", 55.0, 100.0, 21.0, 1.5),
    ("6212", 60.0, 110.0, 22.0, 1.5), ("6213", 65.0, 120.0, 23.0, 1.5), ("6214", 70.0, 125.0, 24.0, 1.5),
    ("6215", 75.0, 130.0, 25.0, 1.5), ("6216", 80.0, 140.0, 26.0, 2.0), ("6218", 90.0, 160.0, 30.0, 2.0),
    ("6220", 100.0, 180.0, 34.0, 2.1), ("6222", 110.0, 200.0, 38.0, 2.1), ("6224", 120.0, 215.0, 40.0, 2.1),
]

_BEARING_63XX_ROWS = [
    ("6300", 10.0, 35.0, 11.0, 0.6), ("6301", 12.0, 37.0, 12.0, 1.0), ("6302", 15.0, 42.0, 13.0, 1.0),
    ("6303", 17.0, 47.0, 14.0, 1.0), ("6304", 20.0, 52.0, 15.0, 1.1), ("6305", 25.0, 62.0, 17.0, 1.1),
    ("6306", 30.0, 72.0, 19.0, 1.1), ("6307", 35.0, 80.0, 21.0, 1.5), ("6308", 40.0, 90.0, 23.0, 1.5),
    ("6309", 45.0, 100.0, 25.0, 1.5), ("6310", 50.0, 110.0, 27.0, 2.0), ("6311", 55.0, 120.0, 29.0, 2.0),
    ("6312", 60.0, 130.0, 31.0, 2.1), ("6313", 65.0, 140.0, 33.0, 2.1), ("6314", 70.0, 150.0, 35.0, 2.1),
    ("6315", 75.0, 160.0, 37.0, 2.1), ("6316", 80.0, 170.0, 39.0, 2.1), ("6318", 90.0, 190.0, 43.0, 3.0),
    ("6320", 100.0, 215.0, 47.0, 3.0), ("6322", 110.0, 240.0, 50.0, 3.0),
]


def build_bearings():
    standards_meta = []
    specs = [
        ("equipment/iso-15-60xx.json", "iso-15-60xx",
         "ГОСТ 8338-75 / ISO 15 (Серія 60xx) — Особливо легкі", _BEARING_60XX_ROWS),
        ("equipment/iso-15-62xx.json", "iso-15-62xx",
         "ГОСТ 8338-75 / ISO 15 (Серія 62xx) — Легкі", _BEARING_62XX_ROWS),
        ("equipment/iso-15-63xx.json", "iso-15-63xx",
         "ГОСТ 8338-75 / ISO 15 (Серія 63xx) — Середні", _BEARING_63XX_ROWS),
    ]
    for rel_json, std_id, name, raw_rows in specs:
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            items = [{"code": c, "d": d, "D": D, "B": B, "r": r} for c, d, D, B, r in raw_rows]
            write_utf8(src_path, json.dumps({
                "id": std_id, "document": "ГОСТ 8338-75 / ISO 15", "title": name, "unit": "mm", "items": items
            }, ensure_ascii=False, indent=2) + "\n")
        data = load_json(rel_json)
        rows = [
            {"size": "{0} ({1}×{2}×{3})".format(it["code"], fmt_num(it["d"]), fmt_num(it["D"]), fmt_num(it["B"])),
             "code": to_unicode(it["code"]), "d": fmt_num(it["d"]), "D": fmt_num(it["D"]),
             "B": fmt_num(it["B"]), "r": fmt_num(it["r"])}
            for it in data.get("items", [])
        ]
        csv_rel = "equipment/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "code", "d", "D", "B", "r"], rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "rolling_bearing",
            "csv_file": csv_rel, "has_length": False,
        })
    return standards_meta
