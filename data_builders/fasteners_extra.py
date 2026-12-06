# -*- coding: utf-8 -*-
"""
Додаткові стандарти розділу «Кріплення»:
- Фундаментні (анкерні) болти ГОСТ 24379.1-2012 (Тип 1.1, Тип 2.1, Тип 5)
- Фланцеві болти DIN 6921 та фланцеві гайки DIN 6923
- Ковпачкові гайки ГОСТ 11860-85 / DIN 1587 та самоконтрящі гайки DIN 985
- Гвинти з потайною головкою (ГОСТ 17475-80, ISO 10642 / DIN 7991)
- Установчі гвинти без головки (DIN 913, DIN 914, DIN 916)
- Деталі валів: шпонки ГОСТ 23360-78, штифти ГОСТ 3128-70, стопорні кільця ГОСТ 13942 / 13943
Єдине джерело правди — JSON-таблиці у `source_standards/`.
"""

from __future__ import unicode_literals

import math

from data_builders import to_unicode, fmt_num, load_json, write_csv


def build_anchor_bolts(pitch_map):
    headers = [
        "size", "d", "pitch", "d_eff", "bolt_type", "l_thread", "hook_r", "hook_tail",
        "plate_b", "plate_t", "plate_d1", "nut_s", "nut_m", "wash_dout", "wash_t", "def_len",
    ]
    specs = [
        ("bolts/gost-24379-1-t1.json", "gost-24379-1-t1",
         "ГОСТ 24379.1-2012 (Тип 1.1) — Фундаментні вигнуті (з гаком)", "hook", 600),
        ("bolts/gost-24379-1-t2.json", "gost-24379-1-t2",
         "ГОСТ 24379.1-2012 (Тип 2.1) — Фундаментні з анкерною плитою", "plate", 800),
        ("bolts/gost-24379-1-t5.json", "gost-24379-1-t5",
         "ГОСТ 24379.1-2012 (Тип 5) — Фундаментні прямі", "straight", 500),
    ]
    standards_meta = []
    for rel_json, std_id, name, btype, def_l in specs:
        data = load_json(rel_json)
        rows = []
        for it in data.get("items", []):
            d = float(it["d"])
            p = float(it.get("pitch") or pitch_map.get(fmt_num(d), 2.5))
            d_eff = round(d - 0.9382 * p, 2)
            hook_r = float(it["hook_r"])
            if d <= 0 or hook_r <= 0.5 * d:
                raise ValueError("Invalid anchor bolt row {0} M{1}".format(std_id, d))
            rows.append({
                "size": "M" + fmt_num(d),
                "d": fmt_num(d), "pitch": fmt_num(p), "d_eff": fmt_num(d_eff),
                "bolt_type": btype,
                "l_thread": fmt_num(it["l_thread"]),
                "hook_r": fmt_num(hook_r), "hook_tail": fmt_num(it["hook_tail"]),
                "plate_b": fmt_num(it["plate_b"]), "plate_t": fmt_num(it["plate_t"]),
                "plate_d1": fmt_num(it["plate_d1"]),
                "nut_s": fmt_num(it["nut_s"]), "nut_m": fmt_num(it["nut_m"]),
                "wash_dout": fmt_num(it["wash_dout"]), "wash_t": fmt_num(it["wash_t"]),
                "def_len": fmt_num(it["def_len"]),
            })
        if not rows:
            raise ValueError("Empty anchor bolt source JSON: " + rel_json)
        csv_rel = "bolts/{0}.csv".format(std_id)
        write_csv(csv_rel, headers, rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "anchor_bolt",
            "csv_file": csv_rel, "has_length": True, "default_length": def_l,
        })
    return standards_meta


def build_flange_bolts(pitch_map):
    rel_json = "bolts/din-6921.json"
    std_id = "din-6921"
    name = "DIN 6921 / EN 1665 — Болти шестигранні з фланцем"
    data = load_json(rel_json)
    rows = []
    for it in data.get("items", []):
        d = float(it["d"])
        p = float(it.get("pitch") or pitch_map.get(fmt_num(d), 1.5))
        if d <= 0 or float(it["s"]) <= d or float(it["dc"]) <= float(it["s"]):
            raise ValueError("Invalid flange bolt row {0} M{1}".format(std_id, d))
        rows.append({
            "size": "M" + fmt_num(d),
            "d": fmt_num(d), "s": fmt_num(it["s"]), "k": fmt_num(it["k"]),
            "dc": fmt_num(it["dc"]), "c": fmt_num(it["c"]),
            "pitch": fmt_num(p), "d_eff": fmt_num(round(d - 0.9382 * p, 2)),
        })
    if not rows:
        raise ValueError("Empty flange bolt source JSON: " + rel_json)
    csv_rel = "bolts/{0}.csv".format(std_id)
    write_csv(csv_rel, ["size", "d", "s", "k", "dc", "c", "pitch", "d_eff"], rows)
    return [{
        "id": std_id, "name": name, "builder": "flange_bolt",
        "csv_file": csv_rel, "has_length": True, "default_length": 50,
    }]


def build_extra_screws(pitch_map):
    standards_meta = []

    csk_specs = [
        ("screws/gost-17475-80.json", "gost-17475-80", "ГОСТ 17475-80 — Гвинти з потайною головкою (90°)"),
        ("screws/iso-10642.json", "iso-10642", "ISO 10642 / DIN 7991 — Потайні з внутр. 6-гр."),
    ]
    for rel_json, std_id, name in csk_specs:
        data = load_json(rel_json)
        rows = []
        for it in data.get("items", []):
            d = float(it["d"])
            dk = float(it["dk"])
            k = float(it["k"])
            if d <= 0 or dk <= d or k <= 0:
                raise ValueError("Invalid countersunk screw row {0} M{1}".format(std_id, d))
            ang_deg = 2.0 * math.degrees(math.atan2(0.5 * (dk - d), k))
            if not (78.0 <= ang_deg <= 95.0):
                raise ValueError(
                    "Invalid countersunk head angle {0:.1f} deg for {1} M{2}".format(ang_deg, std_id, d)
                )
            p = float(it.get("pitch") or pitch_map.get(fmt_num(d), 1.0))
            rows.append({
                "size": "M" + fmt_num(d), "d": fmt_num(d),
                "dk": fmt_num(dk), "k": fmt_num(k),
                "s": fmt_num(it["s"]), "t": fmt_num(it["t"]),
                "pitch": fmt_num(p), "d_eff": fmt_num(round(d - 0.9382 * p, 2)),
            })
        if not rows:
            raise ValueError("Empty countersunk screw source JSON: " + rel_json)
        csv_rel = "screws/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "d", "dk", "k", "s", "t", "pitch", "d_eff"], rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "countersunk_screw",
            "csv_file": csv_rel, "has_length": True, "default_length": 30,
        })

    set_specs = [
        ("screws/din-913.json", "din-913", "DIN 913 / ISO 4026 — Установчі з пласким кінцем", "flat"),
        ("screws/din-914.json", "din-914", "DIN 914 / ISO 4027 — Установчі з конічним кінцем", "cone"),
        ("screws/din-916.json", "din-916", "DIN 916 / ISO 4029 — Установчі з кратерним кінцем", "cup"),
    ]
    for rel_json, std_id, name, tip in set_specs:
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
        if not rows:
            raise ValueError("Empty set screw source JSON: " + rel_json)
        csv_rel = "screws/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "d", "s", "t", "dp", "tip", "pitch"], rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "set_screw",
            "csv_file": csv_rel, "has_length": True, "default_length": 16,
        })

    return standards_meta


def build_extra_nuts(pitch_map):
    standards_meta = []

    data = load_json("nuts/din-6923.json")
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

    for rel_json, std_id, name in (
        ("nuts/gost-11860-85.json", "gost-11860-85", "ГОСТ 11860-85 / DIN 1587 — Гайки ковпачкові"),
        ("nuts/ost-26-2041-96-t2.json", "ost-26-2041-96-t2", "ОСТ 26-2041-96 (Тип 2) — Гайки ковпачкові високого тиску"),
    ):
        data = load_json(rel_json)
        rows = [
            {"size": "M" + fmt_num(it["d"]), "d": fmt_num(it["d"]), "s": fmt_num(it["s"]), "m": fmt_num(it["m"]),
             "h": fmt_num(it["h"]), "dk": fmt_num(it["dk"]), "t_bore": fmt_num(it["t_bore"]), "pitch": fmt_num(it["pitch"])}
            for it in data.get("items", [])
        ]
        csv_rel = "nuts/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "d", "s", "m", "h", "dk", "t_bore", "pitch"], rows)
        standards_meta.append({
            "id": std_id, "name": name,
            "builder": "cap_nut", "csv_file": csv_rel, "has_length": False,
        })

    data = load_json("nuts/din-985.json")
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


def build_shaft_fasteners():
    standards_meta = []

    data = load_json("shafts/gost-23360-78.json")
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

    data = load_json("shafts/gost-3128-70.json")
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

    circlip_specs = [
        ("shafts/gost-13942-86.json", "gost-13942-86",
         "ГОСТ 13942-86 / DIN 471 — Кільця стопорні зовнішні (на вал)", "external"),
        ("shafts/gost-13943-86.json", "gost-13943-86",
         "ГОСТ 13943-86 / DIN 472 — Кільця стопорні внутрішні (в отвір)", "internal"),
    ]
    for rel_json, std_id, name, rkind in circlip_specs:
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
