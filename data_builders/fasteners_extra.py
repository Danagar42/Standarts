# -*- coding: utf-8 -*-
"""
Додаткові стандарти розділу «Кріплення» (v0.17.0):
- Фундаментні (анкерні) болти ГОСТ 24379.1-2012 (Тип 1.1, Тип 2.1, Тип 5)
- Фланцеві болти DIN 6921 та фланцеві гайки DIN 6923
- Ковпачкові гайки ГОСТ 11860-85 / DIN 1587 та самоконтрящі гайки DIN 985
- Гвинти з потайною головкою (ГОСТ 17475-80, ISO 10642 / DIN 7991)
- Установчі гвинти без головки (DIN 913, DIN 914, DIN 916)
- Деталі валів: шпонки ГОСТ 23360-78, штифти ГОСТ 3128-70, стопорні кільця ГОСТ 13942 / 13943
"""

from __future__ import unicode_literals

import json
import os

from data_builders import SRC, to_unicode, fmt_num, load_json, write_csv, write_utf8, rel_join


# ==============================================================================
# 1. ФУНДАМЕНТНІ (АНКЕРНІ) БОЛТИ ГОСТ 24379.1-2012
# ==============================================================================
# (d, pitch, l_thread, hook_r, hook_tail, plate_b, plate_t, plate_d1, nut_s, nut_m, wash_dout, wash_t, def_len)
_ANCHOR_24379_ROWS = [
    ("12", 1.75, 100.0, 24.0, 60.0, 50.0, 12.0, 16.0, 18.0, 10.8, 30.0, 4.0, 400.0),
    ("16", 2.0, 120.0, 32.0, 80.0, 65.0, 14.0, 22.0, 24.0, 14.8, 38.0, 5.0, 500.0),
    ("20", 2.5, 150.0, 40.0, 100.0, 80.0, 16.0, 26.0, 30.0, 18.0, 48.0, 6.0, 600.0),
    ("24", 3.0, 175.0, 48.0, 120.0, 100.0, 18.0, 32.0, 36.0, 21.5, 58.0, 8.0, 700.0),
    ("30", 3.5, 200.0, 60.0, 150.0, 120.0, 20.0, 38.0, 46.0, 25.6, 70.0, 10.0, 800.0),
    ("36", 4.0, 225.0, 72.0, 180.0, 150.0, 20.0, 45.0, 55.0, 31.0, 85.0, 12.0, 1000.0),
    ("42", 4.5, 250.0, 84.0, 210.0, 170.0, 25.0, 50.0, 65.0, 34.0, 100.0, 14.0, 1250.0),
    ("48", 5.0, 275.0, 96.0, 240.0, 190.0, 28.0, 60.0, 75.0, 38.0, 115.0, 16.0, 1400.0),
]


def build_anchor_bolts(pitch_map):
    headers = [
        "size", "d", "pitch", "d_eff", "bolt_type", "l_thread", "hook_r", "hook_tail",
        "plate_b", "plate_t", "plate_d1", "nut_s", "nut_m", "wash_dout", "wash_t", "def_len",
    ]
    specs = [
        ("bolts/gost-24379-1-t1.json", "gost-24379-1-t1",
         "ГОСТ 24379.1-2012 (Тип 1.1) — Фундаментні вигнуті (з гаком)", "hook", 600, 12.0),
        ("bolts/gost-24379-1-t2.json", "gost-24379-1-t2",
         "ГОСТ 24379.1-2012 (Тип 2.1) — Фундаментні з анкерною плитою", "plate", 800, 16.0),
        ("bolts/gost-24379-1-t5.json", "gost-24379-1-t5",
         "ГОСТ 24379.1-2012 (Тип 5) — Фундаментні прямі", "straight", 500, 12.0),
    ]
    standards_meta = []
    for rel_json, std_id, name, btype, def_l, min_d in specs:
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            items = []
            for rec in _ANCHOR_24379_ROWS:
                if float(rec[0]) < min_d:
                    continue
                items.append({
                    "d": float(rec[0]), "pitch": rec[1], "l_thread": rec[2],
                    "hook_r": rec[3], "hook_tail": rec[4], "plate_b": rec[5],
                    "plate_t": rec[6], "plate_d1": rec[7], "nut_s": rec[8],
                    "nut_m": rec[9], "wash_dout": rec[10], "wash_t": rec[11], "def_len": rec[12],
                })
            write_utf8(src_path, json.dumps({
                "id": std_id, "document": "ГОСТ 24379.1-2012", "title": name, "unit": "mm", "items": items
            }, ensure_ascii=False, indent=2) + "\n")

        data = load_json(rel_json)
        rows = []
        for it in data.get("items", []):
            d = float(it["d"])
            p = float(it.get("pitch") or pitch_map.get(fmt_num(d), 2.5))
            d_eff = round(d - 0.9382 * p, 2)
            rows.append({
                "size": "M" + fmt_num(d),
                "d": fmt_num(d), "pitch": fmt_num(p), "d_eff": fmt_num(d_eff),
                "bolt_type": btype,
                "l_thread": fmt_num(it["l_thread"]),
                "hook_r": fmt_num(it["hook_r"]), "hook_tail": fmt_num(it["hook_tail"]),
                "plate_b": fmt_num(it["plate_b"]), "plate_t": fmt_num(it["plate_t"]),
                "plate_d1": fmt_num(it["plate_d1"]),
                "nut_s": fmt_num(it["nut_s"]), "nut_m": fmt_num(it["nut_m"]),
                "wash_dout": fmt_num(it["wash_dout"]), "wash_t": fmt_num(it["wash_t"]),
                "def_len": fmt_num(it["def_len"]),
            })
        csv_rel = "bolts/{0}.csv".format(std_id)
        write_csv(csv_rel, headers, rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "anchor_bolt",
            "csv_file": csv_rel, "has_length": True, "default_length": def_l,
        })
    return standards_meta


# ==============================================================================
# 2. ФЛАНЦЕВІ БОЛТИ DIN 6921
# ==============================================================================
# (d, s, k, dc_flange, c_flange, pitch)
_DIN_6921_ROWS = [
    ("5", 8.0, 5.4, 11.8, 1.0, 0.8),
    ("6", 10.0, 6.6, 14.2, 1.1, 1.0),
    ("8", 13.0, 8.1, 18.0, 1.2, 1.25),
    ("10", 15.0, 9.2, 22.3, 1.5, 1.5),
    ("12", 16.0, 11.5, 26.6, 1.8, 1.75),
    ("14", 18.0, 12.8, 30.5, 2.1, 2.0),
    ("16", 21.0, 14.4, 35.0, 2.4, 2.0),
    ("20", 27.0, 17.1, 43.0, 3.0, 2.5),
]


def build_flange_bolts(pitch_map):
    rel_json = "bolts/din-6921.json"
    std_id = "din-6921"
    name = "DIN 6921 / EN 1665 — Болти шестигранні з фланцем"
    src_path = rel_join(SRC, rel_json)
    if not os.path.isfile(src_path):
        items = [
            {"d": float(d), "s": s, "k": k, "dc": dc, "c": c, "pitch": p}
            for d, s, k, dc, c, p in _DIN_6921_ROWS
        ]
        write_utf8(src_path, json.dumps({
            "id": std_id, "document": "DIN 6921", "title": name, "unit": "mm", "items": items
        }, ensure_ascii=False, indent=2) + "\n")
    data = load_json(rel_json)
    rows = []
    for it in data.get("items", []):
        d = float(it["d"])
        p = float(it.get("pitch") or pitch_map.get(fmt_num(d), 1.5))
        rows.append({
            "size": "M" + fmt_num(d),
            "d": fmt_num(d), "s": fmt_num(it["s"]), "k": fmt_num(it["k"]),
            "dc": fmt_num(it["dc"]), "c": fmt_num(it["c"]),
            "pitch": fmt_num(p), "d_eff": fmt_num(round(d - 0.9382 * p, 2)),
        })
    csv_rel = "bolts/{0}.csv".format(std_id)
    write_csv(csv_rel, ["size", "d", "s", "k", "dc", "c", "pitch", "d_eff"], rows)
    return [{
        "id": std_id, "name": name, "builder": "flange_bolt",
        "csv_file": csv_rel, "has_length": True, "default_length": 50,
    }]


# ==============================================================================
# 3. ПОТАЙНІ ГВИНТИ (ГОСТ 17475 / ISO 10642) ТА УСТАНОВЧІ (DIN 913 / 914 / 916)
# ==============================================================================
# (d, dk, k, s_hex, t_hex, pitch)
_CSK_SCREW_ROWS = [
    ("3", 6.0, 1.7, 2.0, 1.1, 0.5),
    ("4", 8.0, 2.3, 2.5, 1.5, 0.7),
    ("5", 10.0, 2.8, 3.0, 1.9, 0.8),
    ("6", 12.0, 3.3, 4.0, 2.2, 1.0),
    ("8", 16.0, 4.4, 5.0, 3.0, 1.25),
    ("10", 20.0, 5.5, 6.0, 3.6, 1.5),
    ("12", 24.0, 6.5, 8.0, 4.3, 1.75),
    ("14", 27.0, 7.0, 10.0, 4.8, 2.0),
    ("16", 30.0, 7.5, 10.0, 5.3, 2.0),
    ("20", 36.0, 8.5, 12.0, 5.9, 2.5),
    ("24", 39.0, 14.0, 14.0, 8.0, 3.0),
]

# Установчі гвинти DIN 913/914/916: (d, s_hex, t_hex, dp_tip, pitch)
_SET_SCREW_ROWS = [
    ("3", 1.5, 1.5, 2.0, 0.5),
    ("4", 2.0, 2.0, 2.5, 0.7),
    ("5", 2.5, 2.5, 3.5, 0.8),
    ("6", 3.0, 3.0, 4.0, 1.0),
    ("8", 4.0, 4.0, 5.5, 1.25),
    ("10", 5.0, 5.0, 7.0, 1.5),
    ("12", 6.0, 6.0, 8.5, 1.75),
    ("16", 8.0, 8.0, 12.0, 2.0),
    ("20", 10.0, 10.0, 15.0, 2.5),
    ("24", 12.0, 12.0, 18.0, 3.0),
]


def build_extra_screws(pitch_map):
    standards_meta = []

    # Потайні
    csk_specs = [
        ("screws/gost-17475-80.json", "gost-17475-80", "ГОСТ 17475-80 — Гвинти з потайною головкою (90°)", 20.0, False),
        ("screws/iso-10642.json", "iso-10642", "ISO 10642 / DIN 7991 — Потайні з внутр. 6-гр.", 24.0, True),
    ]
    for rel_json, std_id, name, max_d, has_hex in csk_specs:
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            items = [
                {"d": float(d), "dk": dk, "k": k, "s": (s if has_hex else 0.0), "t": (t if has_hex else 0.0), "pitch": p}
                for d, dk, k, s, t, p in _CSK_SCREW_ROWS if float(d) <= max_d
            ]
            write_utf8(src_path, json.dumps({
                "id": std_id, "document": name.split("—")[0].strip(), "title": name, "unit": "mm", "items": items
            }, ensure_ascii=False, indent=2) + "\n")
        data = load_json(rel_json)
        rows = []
        for it in data.get("items", []):
            d = float(it["d"])
            p = float(it.get("pitch") or pitch_map.get(fmt_num(d), 1.0))
            rows.append({
                "size": "M" + fmt_num(d), "d": fmt_num(d),
                "dk": fmt_num(it["dk"]), "k": fmt_num(it["k"]),
                "s": fmt_num(it["s"]), "t": fmt_num(it["t"]),
                "pitch": fmt_num(p), "d_eff": fmt_num(round(d - 0.9382 * p, 2)),
            })
        csv_rel = "screws/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "d", "dk", "k", "s", "t", "pitch", "d_eff"], rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "countersunk_screw",
            "csv_file": csv_rel, "has_length": True, "default_length": 30,
        })

    # Установчі без головки
    set_specs = [
        ("screws/din-913.json", "din-913", "DIN 913 / ISO 4026 — Установчі з пласким кінцем", "flat"),
        ("screws/din-914.json", "din-914", "DIN 914 / ISO 4027 — Установчі з конічним кінцем", "cone"),
        ("screws/din-916.json", "din-916", "DIN 916 / ISO 4029 — Установчі з кратерним кінцем", "cup"),
    ]
    for rel_json, std_id, name, tip in set_specs:
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            items = [
                {"d": float(d), "s": s, "t": t, "dp": dp, "pitch": p, "tip": tip}
                for d, s, t, dp, p in _SET_SCREW_ROWS
            ]
            write_utf8(src_path, json.dumps({
                "id": std_id, "document": name.split("—")[0].strip(), "title": name, "unit": "mm", "items": items
            }, ensure_ascii=False, indent=2) + "\n")
        data = load_json(rel_json)
        rows = []
        for it in data.get("items", []):
            d = float(it["d"])
            p = float(it.get("pitch") or pitch_map.get(fmt_num(d), 1.0))
            rows.append({
                "size": "M" + fmt_num(d), "d": fmt_num(d),
                "s": fmt_num(it["s"]), "t": fmt_num(it["t"]),
                "dp": fmt_num(it["dp"]), "tip": tip, "pitch": fmt_num(p),
            })
        csv_rel = "screws/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "d", "s", "t", "dp", "tip", "pitch"], rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "set_screw",
            "csv_file": csv_rel, "has_length": True, "default_length": 16,
        })

    return standards_meta


# ==============================================================================
# 4. ФЛАНЦЕВІ (DIN 6923), КОВПАЧКОВІ (ГОСТ 11860) ТА САМОКОНТРЯЩІ ГАЙКИ (DIN 985)
# ==============================================================================
_DIN_6923_ROWS = [
    ("5", 8.0, 5.0, 11.8, 1.0, 0.8),
    ("6", 10.0, 6.0, 14.2, 1.1, 1.0),
    ("8", 13.0, 8.0, 17.9, 1.2, 1.25),
    ("10", 15.0, 10.0, 21.8, 1.5, 1.5),
    ("12", 18.0, 12.0, 26.0, 1.8, 1.75),
    ("14", 21.0, 14.0, 29.9, 2.1, 2.0),
    ("16", 24.0, 16.0, 34.5, 2.4, 2.0),
    ("20", 30.0, 20.0, 42.8, 3.0, 2.5),
]

# ГОСТ 11860-85 / DIN 1587: (d, s, m_hex, h_tot, dk_dome, t_bore, pitch)
_CAP_NUT_ROWS = [
    ("4", 7.0, 3.2, 8.0, 6.5, 5.5, 0.7),
    ("5", 8.0, 4.0, 10.0, 7.5, 7.5, 0.8),
    ("6", 10.0, 5.0, 12.0, 9.5, 8.0, 1.0),
    ("8", 13.0, 6.5, 15.0, 12.5, 11.0, 1.25),
    ("10", 17.0, 8.0, 18.0, 16.0, 13.0, 1.5),
    ("12", 19.0, 10.0, 22.0, 18.0, 16.0, 1.75),
    ("16", 24.0, 13.0, 28.0, 23.0, 21.0, 2.0),
    ("20", 30.0, 16.0, 34.0, 28.0, 25.0, 2.5),
    ("24", 36.0, 19.0, 42.0, 34.0, 31.0, 3.0),
]

# DIN 985 / ISO 10511: (d, s, m_hex, h_tot, pitch)
_LOCK_NUT_985_ROWS = [
    ("3", 5.5, 2.4, 4.0, 0.5), ("4", 7.0, 2.9, 5.0, 0.7), ("5", 8.0, 3.2, 5.0, 0.8),
    ("6", 10.0, 4.0, 6.0, 1.0), ("8", 13.0, 5.5, 8.0, 1.25), ("10", 17.0, 6.5, 10.0, 1.5),
    ("12", 19.0, 8.0, 12.0, 1.75), ("14", 22.0, 9.5, 14.0, 2.0), ("16", 24.0, 10.5, 16.0, 2.0),
    ("18", 27.0, 13.0, 18.5, 2.5), ("20", 30.0, 14.0, 20.0, 2.5), ("22", 32.0, 15.0, 22.0, 2.5),
    ("24", 36.0, 15.0, 24.0, 3.0), ("27", 41.0, 17.0, 27.0, 3.0), ("30", 46.0, 19.0, 30.0, 3.5),
    ("36", 55.0, 25.0, 36.0, 4.0),
]


def build_extra_nuts(pitch_map):
    standards_meta = []

    # 1. DIN 6923
    rel_json = "nuts/din-6923.json"
    src_path = rel_join(SRC, rel_json)
    if not os.path.isfile(src_path):
        items = [{"d": float(d), "s": s, "m": m, "dc": dc, "c": c, "pitch": p} for d, s, m, dc, c, p in _DIN_6923_ROWS]
        write_utf8(src_path, json.dumps({
            "id": "din-6923", "document": "DIN 6923", "title": "Гайки шестигранні з фланцем", "unit": "mm", "items": items
        }, ensure_ascii=False, indent=2) + "\n")
    data = load_json(rel_json)
    rows = [
        {"size": "M" + fmt_num(it["d"]), "d": fmt_num(it["d"]), "s": fmt_num(it["s"]), "m": fmt_num(it["m"]),
         "dc": fmt_num(it["dc"]), "c": fmt_num(it["c"]), "pitch": fmt_num(it["pitch"])}
        for it in data.get("items", [])
    ]
    write_csv("nuts/din-6923.csv", ["size", "d", "s", "m", "dc", "c", "pitch"], rows)
    standards_meta.append({
        "id": "din-6923", "name": "DIN 6923 / EN 1661 — Гайки шестигранні з фланцем",
        "builder": "flange_nut", "csv_file": "nuts/din-6923.csv", "has_length": False,
    })

    # 2. ГОСТ 11860-85 / DIN 1587
    rel_json = "nuts/gost-11860-85.json"
    src_path = rel_join(SRC, rel_json)
    if not os.path.isfile(src_path):
        items = [{"d": float(d), "s": s, "m": m, "h": h, "dk": dk, "t_bore": tb, "pitch": p} for d, s, m, h, dk, tb, p in _CAP_NUT_ROWS]
        write_utf8(src_path, json.dumps({
            "id": "gost-11860-85", "document": "ГОСТ 11860-85 / DIN 1587", "title": "Гайки ковпачкові", "unit": "mm", "items": items
        }, ensure_ascii=False, indent=2) + "\n")
    data = load_json(rel_json)
    rows = [
        {"size": "M" + fmt_num(it["d"]), "d": fmt_num(it["d"]), "s": fmt_num(it["s"]), "m": fmt_num(it["m"]),
         "h": fmt_num(it["h"]), "dk": fmt_num(it["dk"]), "t_bore": fmt_num(it["t_bore"]), "pitch": fmt_num(it["pitch"])}
        for it in data.get("items", [])
    ]
    write_csv("nuts/gost-11860-85.csv", ["size", "d", "s", "m", "h", "dk", "t_bore", "pitch"], rows)
    standards_meta.append({
        "id": "gost-11860-85", "name": "ГОСТ 11860-85 / DIN 1587 — Гайки ковпачкові",
        "builder": "cap_nut", "csv_file": "nuts/gost-11860-85.csv", "has_length": False,
    })

    # 3. DIN 985
    rel_json = "nuts/din-985.json"
    src_path = rel_join(SRC, rel_json)
    if not os.path.isfile(src_path):
        items = [{"d": float(d), "s": s, "m": m, "h": h, "pitch": p} for d, s, m, h, p in _LOCK_NUT_985_ROWS]
        write_utf8(src_path, json.dumps({
            "id": "din-985", "document": "DIN 985 / ISO 10511", "title": "Гайки самоконтрящі зі вставкою", "unit": "mm", "items": items
        }, ensure_ascii=False, indent=2) + "\n")
    data = load_json(rel_json)
    rows = [
        {"size": "M" + fmt_num(it["d"]), "d": fmt_num(it["d"]), "s": fmt_num(it["s"]),
         "m": fmt_num(it["m"]), "h": fmt_num(it["h"]), "pitch": fmt_num(it["pitch"])}
        for it in data.get("items", [])
    ]
    write_csv("nuts/din-985.csv", ["size", "d", "s", "m", "h", "pitch"], rows)
    standards_meta.append({
        "id": "din-985", "name": "DIN 985 / ISO 10511 — Гайки самоконтрящі зі вставкою",
        "builder": "lock_nut", "csv_file": "nuts/din-985.csv", "has_length": False,
    })

    return standards_meta


# ==============================================================================
# 5. ДЕТАЛІ ВАЛІВ: ШПОНКИ (ГОСТ 23360), ШТИФТИ (ГОСТ 3128), СТОПОРНІ КІЛЬЦЯ (13942/13943)
# ==============================================================================
# Шпонки призматичні ГОСТ 23360-78 / DIN 6885: (b, h, t1, d_min, d_max, def_len)
_KEY_23360_ROWS = [
    (2.0, 2.0, 1.2, 6, 8, 12.0), (3.0, 3.0, 1.8, 8, 10, 16.0), (4.0, 4.0, 2.5, 10, 12, 20.0),
    (5.0, 5.0, 3.0, 12, 17, 25.0), (6.0, 6.0, 3.5, 17, 22, 28.0), (8.0, 7.0, 4.0, 22, 30, 36.0),
    (10.0, 8.0, 5.0, 30, 38, 45.0), (12.0, 8.0, 5.0, 38, 44, 50.0), (14.0, 9.0, 5.5, 44, 50, 56.0),
    (16.0, 10.0, 6.0, 50, 58, 63.0), (18.0, 11.0, 7.0, 58, 65, 70.0), (20.0, 12.0, 7.5, 65, 75, 80.0),
    (22.0, 14.0, 9.0, 75, 85, 90.0), (25.0, 14.0, 9.0, 85, 95, 100.0), (28.0, 16.0, 10.0, 95, 110, 110.0),
    (32.0, 18.0, 11.0, 110, 130, 125.0), (36.0, 20.0, 12.0, 130, 150, 140.0),
    (40.0, 22.0, 13.0, 150, 170, 160.0), (45.0, 25.0, 15.0, 170, 200, 180.0), (50.0, 28.0, 17.0, 200, 230, 200.0),
]

# Штифти циліндричні ГОСТ 3128-70 / ISO 2338: (d, chamfer_c, def_len)
_PIN_3128_ROWS = [
    (2.0, 0.3, 12.0), (3.0, 0.4, 16.0), (4.0, 0.5, 20.0), (5.0, 0.6, 24.0),
    (6.0, 0.8, 30.0), (8.0, 1.0, 36.0), (10.0, 1.2, 40.0), (12.0, 1.5, 50.0),
    (14.0, 1.6, 55.0), (16.0, 2.0, 60.0), (20.0, 2.5, 80.0), (25.0, 3.0, 90.0),
    (30.0, 3.5, 100.0), (40.0, 4.0, 120.0), (50.0, 5.0, 140.0),
]

# Стопорні кільця зовнішні ГОСТ 13942-86 / DIN 471: (d_shaft, d_in, d_out, s, b_lug, d_hole)
_CIRCLIP_EXT_ROWS = [
    (10.0, 9.3, 13.4, 1.0, 3.2, 1.2), (12.0, 11.0, 15.6, 1.0, 3.3, 1.5),
    (15.0, 13.8, 19.2, 1.0, 3.6, 1.7), (17.0, 15.7, 21.6, 1.0, 3.8, 1.7),
    (20.0, 18.5, 25.2, 1.2, 4.0, 2.0), (25.0, 23.2, 31.2, 1.2, 4.4, 2.0),
    (30.0, 27.9, 37.0, 1.5, 5.0, 2.0), (35.0, 32.2, 42.4, 1.5, 5.6, 2.5),
    (40.0, 36.5, 48.0, 1.75, 6.0, 2.5), (45.0, 41.5, 54.0, 1.75, 6.7, 2.5),
    (50.0, 45.8, 59.8, 2.0, 6.9, 2.5), (55.0, 50.8, 65.4, 2.0, 7.2, 2.5),
    (60.0, 55.8, 71.0, 2.0, 7.4, 2.5), (65.0, 60.8, 76.6, 2.5, 7.8, 3.0),
    (70.0, 65.5, 82.5, 2.5, 8.1, 3.0), (75.0, 70.5, 88.0, 2.5, 8.4, 3.0),
    (80.0, 74.5, 93.5, 2.5, 8.6, 3.0), (90.0, 84.5, 105.0, 3.0, 8.8, 3.5),
    (100.0, 94.5, 116.0, 3.0, 9.6, 3.5), (120.0, 113.0, 138.0, 4.0, 11.0, 3.5),
    (150.0, 142.0, 171.0, 4.0, 13.0, 4.0), (200.0, 190.0, 224.0, 4.0, 14.0, 4.0),
]

# Стопорні кільця внутрішні ГОСТ 13943-86 / DIN 472: (D_bore, d_in, d_out, s, b_lug, d_hole)
_CIRCLIP_INT_ROWS = [
    (16.0, 12.0, 17.3, 1.0, 3.7, 1.7), (20.0, 15.6, 21.5, 1.0, 4.0, 2.0),
    (25.0, 20.0, 26.9, 1.2, 4.5, 2.0), (30.0, 24.4, 32.1, 1.2, 4.8, 2.0),
    (35.0, 28.8, 37.8, 1.5, 5.4, 2.5), (40.0, 33.4, 43.5, 1.75, 5.8, 2.5),
    (47.0, 39.6, 50.5, 1.75, 6.4, 2.5), (52.0, 44.0, 56.2, 2.0, 6.7, 2.5),
    (62.0, 53.0, 66.2, 2.0, 7.3, 2.5), (72.0, 62.0, 76.5, 2.5, 7.8, 3.0),
    (80.0, 69.0, 85.5, 2.5, 8.5, 3.0), (90.0, 78.0, 95.5, 3.0, 8.6, 3.0),
    (100.0, 87.0, 105.5, 3.0, 9.2, 3.5), (110.0, 96.0, 117.0, 4.0, 10.4, 3.5),
    (120.0, 105.0, 127.0, 4.0, 11.0, 3.5), (150.0, 132.0, 158.0, 4.0, 13.0, 4.0),
    (180.0, 160.0, 189.0, 4.0, 14.2, 4.0), (200.0, 178.0, 210.0, 4.0, 14.2, 4.0),
]


def build_shaft_fasteners():
    standards_meta = []

    # 1. Шпонки ГОСТ 23360-78
    rel_json = "shafts/gost-23360-78.json"
    src_path = rel_join(SRC, rel_json)
    if not os.path.isfile(src_path):
        items = [
            {"b": b, "h": h, "t1": t1, "d_min": d0, "d_max": d1, "def_len": dl}
            for b, h, t1, d0, d1, dl in _KEY_23360_ROWS
        ]
        write_utf8(src_path, json.dumps({
            "id": "gost-23360-78", "document": "ГОСТ 23360-78 / DIN 6885",
            "title": "Шпонки призматичні", "unit": "mm", "items": items
        }, ensure_ascii=False, indent=2) + "\n")
    data = load_json(rel_json)
    rows = [
        {"size": "{0}×{1} (вал Ø{2}..{3})".format(fmt_num(it["b"]), fmt_num(it["h"]), it["d_min"], it["d_max"]),
         "b": fmt_num(it["b"]), "h": fmt_num(it["h"]), "t1": fmt_num(it["t1"]),
         "d_min": to_unicode(it["d_min"]), "d_max": to_unicode(it["d_max"]), "def_len": fmt_num(it["def_len"])}
        for it in data.get("items", [])
    ]
    write_csv("shafts/gost-23360-78.csv", ["size", "b", "h", "t1", "d_min", "d_max", "def_len"], rows)
    standards_meta.append({
        "id": "gost-23360-78", "name": "ГОСТ 23360-78 / DIN 6885 — Шпонки призматичні",
        "builder": "parallel_key", "csv_file": "shafts/gost-23360-78.csv",
        "has_length": True, "default_length": 45,
    })

    # 2. Штифти ГОСТ 3128-70
    rel_json = "shafts/gost-3128-70.json"
    src_path = rel_join(SRC, rel_json)
    if not os.path.isfile(src_path):
        items = [{"d": d, "c": c, "def_len": dl} for d, c, dl in _PIN_3128_ROWS]
        write_utf8(src_path, json.dumps({
            "id": "gost-3128-70", "document": "ГОСТ 3128-70 / ISO 2338",
            "title": "Штифти циліндричні", "unit": "mm", "items": items
        }, ensure_ascii=False, indent=2) + "\n")
    data = load_json(rel_json)
    rows = [
        {"size": "Ø{0}".format(fmt_num(it["d"])), "d": fmt_num(it["d"]),
         "c": fmt_num(it["c"]), "def_len": fmt_num(it["def_len"])}
        for it in data.get("items", [])
    ]
    write_csv("shafts/gost-3128-70.csv", ["size", "d", "c", "def_len"], rows)
    standards_meta.append({
        "id": "gost-3128-70", "name": "ГОСТ 3128-70 / ISO 2338 — Штифти циліндричні",
        "builder": "dowel_pin", "csv_file": "shafts/gost-3128-70.csv",
        "has_length": True, "default_length": 36,
    })

    # 3. Стопорні кільця зовнішні (13942 / DIN 471) та внутрішні (13943 / DIN 472)
    circlip_specs = [
        ("shafts/gost-13942-86.json", "gost-13942-86",
         "ГОСТ 13942-86 / DIN 471 — Кільця стопорні зовнішні (на вал)", "external", _CIRCLIP_EXT_ROWS),
        ("shafts/gost-13943-86.json", "gost-13943-86",
         "ГОСТ 13943-86 / DIN 472 — Кільця стопорні внутрішні (в отвір)", "internal", _CIRCLIP_INT_ROWS),
    ]
    for rel_json, std_id, name, rkind, raw_rows in circlip_specs:
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            items = [
                {"d_nom": dn, "d_in": d_i, "d_out": d_o, "s": s, "b_lug": bl, "d_hole": dh}
                for dn, d_i, d_o, s, bl, dh in raw_rows
            ]
            write_utf8(src_path, json.dumps({
                "id": std_id, "document": name.split("—")[0].strip(), "title": name, "unit": "mm", "items": items
            }, ensure_ascii=False, indent=2) + "\n")
        data = load_json(rel_json)
        lbl_pref = "Вал Ø" if rkind == "external" else "Отвір Ø"
        rows = [
            {"size": "{0}{1} (s={2})".format(lbl_pref, fmt_num(it["d_nom"]), fmt_num(it["s"])),
             "ring_kind": rkind, "d_nom": fmt_num(it["d_nom"]),
             "d_in": fmt_num(it["d_in"]), "d_out": fmt_num(it["d_out"]),
             "s": fmt_num(it["s"]), "b_lug": fmt_num(it["b_lug"]), "d_hole": fmt_num(it["d_hole"])}
            for it in data.get("items", [])
        ]
        csv_rel = "shafts/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "ring_kind", "d_nom", "d_in", "d_out", "s", "b_lug", "d_hole"], rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "circlip",
            "csv_file": csv_rel, "has_length": False,
        })

    return standards_meta
