# -*- coding: utf-8 -*-
"""
Генерація CSV-таблиць для розділу «Обладнання»:
- Опори апаратів: лапи вертикальних апаратів (АТК 24.200.03-90 Тип 1), сідлові опори (ОСТ 26-2091-93)
- Бобишки приварні КВПіА (ОСТ 26.260.460-99) та хомути трубні (ГОСТ 24137-80)
- Такелажні (стропові) вушка (ГОСТ 13716-73 Тип 3)
- Підшипники кочення (ГОСТ 8338-75 / ISO 15 — серії 60xx, 62xx, 63xx)
Єдине джерело правди — JSON-таблиці у `source_standards/`.
"""

from __future__ import unicode_literals

import math

from data_builders import to_unicode, fmt_num, load_json, write_csv


def build_vessel_supports():
    standards_meta = []

    data = load_json("equipment/atk-24-200-03-90.json")
    rows = [
        {"size": "Q={0} кН (B={1}, H={2})".format(it["load_kn"], fmt_num(it["B"]), fmt_num(it["H"])),
         "load_kn": to_unicode(it["load_kn"]), "B": fmt_num(it["B"]), "L_out": fmt_num(it["L_out"]),
         "H": fmt_num(it["H"]), "b_base": fmt_num(it["b_base"]), "s_rib": fmt_num(it["s_rib"]),
         "s_base": fmt_num(it["s_base"]), "s_pad": fmt_num(it["s_pad"]), "d_bolt": fmt_num(it["d_bolt"]),
         "rib_gap": fmt_num(it["rib_gap"]), "d_shell_def": fmt_num(it["d_shell_def"])}
        for it in data.get("items", [])
    ]
    if not rows:
        raise ValueError("Empty vessel lug source JSON")
    write_csv("equipment/atk-24-200-03-90.csv",
              ["size", "load_kn", "B", "L_out", "H", "b_base", "s_rib", "s_base", "s_pad", "d_bolt", "rib_gap", "d_shell_def"], rows)
    standards_meta.append({
        "id": "atk-24-200-03-90", "name": "АТК 24.200.03-90 (Тип 1) — Лапи вертикальних апаратів",
        "builder": "vessel_lug", "csv_file": "equipment/atk-24-200-03-90.csv", "has_length": False,
    })

    data = load_json("equipment/ost-26-2091-93.json")
    rows = []
    for it in data.get("items", []):
        d_ves = float(it["D_vessel"])
        s_pad = float(it["s_pad"])
        b_w = float(it["B_width"])
        chord = 2.0 * (0.5 * d_ves + s_pad) * math.sin(math.radians(60.0))
        if b_w < chord:
            raise ValueError("Saddle support B_width={0} < 120-deg chord={1:.2f} for D={2}".format(b_w, chord, d_ves))
        rows.append({
            "size": "Ø{0} мм (H={1}, B={2})".format(fmt_num(d_ves), fmt_num(it["H_center"]), fmt_num(b_w)),
            "D_vessel": fmt_num(d_ves), "H_center": fmt_num(it["H_center"]),
            "B_width": fmt_num(b_w), "L_base": fmt_num(it["L_base"]),
            "s_base": fmt_num(it["s_base"]), "s_web": fmt_num(it["s_web"]), "s_rib": fmt_num(it["s_rib"]),
            "s_pad": fmt_num(s_pad), "b_pad": fmt_num(it["b_pad"]),
            "d_bolt": fmt_num(it["d_bolt"]), "n_bolts": to_unicode(it["n_bolts"]),
        })
    if not rows:
        raise ValueError("Empty saddle support source JSON")
    write_csv("equipment/ost-26-2091-93.csv",
              ["size", "D_vessel", "H_center", "B_width", "L_base", "s_base", "s_web", "s_rib", "s_pad", "b_pad", "d_bolt", "n_bolts"], rows)
    standards_meta.append({
        "id": "ost-26-2091-93", "name": "ОСТ 26-2091-93 — Опори сідлові горизонтальних апаратів",
        "builder": "saddle_support", "csv_file": "equipment/ost-26-2091-93.csv", "has_length": False,
    })

    return standards_meta


def build_bosses_and_clamps():
    standards_meta = []

    data = load_json("equipment/ost-26-260-460-99.json")
    rows = []
    for it in data.get("items", []):
        d_out = float(it["D_out"])
        d_thr = float(it["d_thread"])
        d_bore = float(it["d_bore"])
        h_thr = float(it["h_thread"])
        def_len = float(it["def_len"])
        if not (0 < d_bore < d_thr < d_out and def_len > h_thr):
            raise ValueError("Invalid instrument boss row: {0}".format(it.get("thread_lbl")))
        rows.append({
            "size": "{0} (Ø{1})".format(it["thread_lbl"], fmt_num(d_out)),
            "thread_lbl": to_unicode(it["thread_lbl"]), "D_out": fmt_num(d_out),
            "d_thread": fmt_num(d_thr), "d_bore": fmt_num(d_bore),
            "h_thread": fmt_num(h_thr), "def_len": fmt_num(def_len),
        })
    if not rows:
        raise ValueError("Empty instrument boss source JSON")
    write_csv("equipment/ost-26-260-460-99.csv",
              ["size", "thread_lbl", "D_out", "d_thread", "d_bore", "h_thread", "def_len"], rows)
    standards_meta.append({
        "id": "ost-26-260-460-99", "name": "ОСТ 26.260.460-99 — Бобишки приварні під КВПіА",
        "builder": "instrument_boss", "csv_file": "equipment/ost-26-260-460-99.csv",
        "has_length": True, "default_length": 70,
    })

    data = load_json("equipment/gost-24137-80.json")
    rows = [
        {"size": "DN {0} — Ø{1} (M{2})".format(it["dn"], fmt_num(it["D_pipe"]), fmt_num(it["d_rod"])),
         "dn": to_unicode(it["dn"]), "D_pipe": fmt_num(it["D_pipe"]), "d_rod": fmt_num(it["d_rod"]),
         "C_span": fmt_num(it["C_span"]), "H_leg": fmt_num(it["H_leg"]), "l_thread": fmt_num(it["l_thread"]),
         "nut_s": fmt_num(it["nut_s"]), "nut_m": fmt_num(it["nut_m"]),
         "wash_dout": fmt_num(it["wash_dout"]), "wash_t": fmt_num(it["wash_t"])}
        for it in data.get("items", [])
    ]
    if not rows:
        raise ValueError("Empty pipe clamp source JSON")
    write_csv("equipment/gost-24137-80.csv",
              ["size", "dn", "D_pipe", "d_rod", "C_span", "H_leg", "l_thread", "nut_s", "nut_m", "wash_dout", "wash_t"], rows)
    standards_meta.append({
        "id": "gost-24137-80", "name": "ГОСТ 24137-80 — Хомути трубні (U-подібні скоби)",
        "builder": "pipe_clamp", "csv_file": "equipment/gost-24137-80.csv", "has_length": False,
    })

    return standards_meta


def build_lifting_lugs():
    data = load_json("equipment/gost-13716-73.json")
    rows = [
        {"size": "Q={0} т (Ø{1}, S={2})".format(fmt_num(it["q_ton"]), fmt_num(it["d_eye"]), fmt_num(it["S_thick"])),
         "q_ton": fmt_num(it["q_ton"]), "B_base": fmt_num(it["B_base"]), "H_center": fmt_num(it["H_center"]),
         "R_top": fmt_num(it["R_top"]), "d_eye": fmt_num(it["d_eye"]), "S_thick": fmt_num(it["S_thick"]),
         "pad_L": fmt_num(it["pad_L"]), "pad_B": fmt_num(it["pad_B"]), "pad_s": fmt_num(it["pad_s"])}
        for it in data.get("items", [])
    ]
    if not rows:
        raise ValueError("Empty lifting lug source JSON")
    write_csv("equipment/gost-13716-73.csv",
              ["size", "q_ton", "B_base", "H_center", "R_top", "d_eye", "S_thick", "pad_L", "pad_B", "pad_s"], rows)
    return [{
        "id": "gost-13716-73", "name": "ГОСТ 13716-73 (Тип 3) — Вушка стропові приварні",
        "builder": "lifting_lug", "csv_file": "equipment/gost-13716-73.csv", "has_length": False,
    }]


def build_bearings():
    standards_meta = []
    specs = [
        ("equipment/iso-15-60xx.json", "iso-15-60xx",
         "ГОСТ 8338-75 / ISO 15 (Серія 60xx) — Особливо легкі"),
        ("equipment/iso-15-62xx.json", "iso-15-62xx",
         "ГОСТ 8338-75 / ISO 15 (Серія 62xx) — Легкі"),
        ("equipment/iso-15-63xx.json", "iso-15-63xx",
         "ГОСТ 8338-75 / ISO 15 (Серія 63xx) — Середні"),
    ]
    for rel_json, std_id, name in specs:
        data = load_json(rel_json)
        rows = [
            {"size": "{0} ({1}×{2}×{3})".format(it["code"], fmt_num(it["d"]), fmt_num(it["D"]), fmt_num(it["B"])),
             "code": to_unicode(it["code"]), "d": fmt_num(it["d"]), "D": fmt_num(it["D"]),
             "B": fmt_num(it["B"]), "r": fmt_num(it["r"])}
            for it in data.get("items", [])
        ]
        if not rows:
            raise ValueError("Empty bearing source JSON: " + rel_json)
        csv_rel = "equipment/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "code", "d", "D", "B", "r"], rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "rolling_bearing",
            "csv_file": csv_rel, "has_length": False,
        })
    return standards_meta
