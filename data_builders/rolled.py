# -*- coding: utf-8 -*-
"""
Генерація CSV-таблиць для розділу «Металопрокат»:
швелери (ГОСТ 8240-97 П/У, EN 10365 UPN, ГОСТ 8278-83),
двотаври (ГОСТ 8239-89, ГОСТ 26020-83 Б/Ш/К, EN 10365 IPE/HEB/HEA),
кутики (ГОСТ 8509-93, ГОСТ 8510-86), профільні труби (ГОСТ 8639-82, ГОСТ 8645-68),
сортовий прокат (ГОСТ 2590, 2591, 2879, 103).
Єдине джерело правди — JSON-таблиці у `source_standards/`.
"""

from __future__ import unicode_literals

from data_builders import to_unicode, fmt_num, load_json, write_csv

CHANNEL_STANDARDS = [
    ("rolled/gost-8240-97-p.json", "gost-8240-97-p", "ГОСТ 8240-97 (Серія П) — Паралельні полички"),
    ("rolled/gost-8240-97-u.json", "gost-8240-97-u", "ГОСТ 8240-97 (Серія У) — Ухил полиць 8%"),
    ("rolled/en-10365-upn.json", "en-10365-upn", "EN 10365 (UPN) — Європейські швелери"),
]

IBEAM_STANDARDS = [
    ("rolled/gost-8239-89.json", "gost-8239-89", "ГОСТ 8239-89 — Двотаври (ухил 9%)"),
    ("rolled/gost-26020-83-b.json", "gost-26020-83-b", "ГОСТ 26020-83 (Серія Б) — Нормальні"),
    ("rolled/gost-26020-83-sh.json", "gost-26020-83-sh", "ГОСТ 26020-83 (Серія Ш) — Широкополичні"),
    ("rolled/gost-26020-83-k.json", "gost-26020-83-k", "ГОСТ 26020-83 (Серія К) — Колонні"),
    ("rolled/en-10365-ipe.json", "en-10365-ipe", "EN 10365 (IPE) — Європейські двотаври"),
    ("rolled/en-10365-heb.json", "en-10365-heb", "EN 10365 (HEB) — Європейські широкополичні"),
    ("rolled/en-10365-hea.json", "en-10365-hea", "EN 10365 (HEA) — Європейські полегшені"),
    ("rolled/gost-19425-74.json", "gost-19425-74", "ГОСТ 19425-74 — Двотаври для підвісних шляхів (монорельси 18М–45М)"),
]

BENT_CHANNEL_STANDARDS = [
    ("rolled/gost-8278-83.json", "gost-8278-83", "ГОСТ 8278-83 — Швелери гнуті рівнополичні"),
]

ANGLE_STANDARDS = [
    ("rolled/gost-8509-93.json", "gost-8509-93", "ГОСТ 8509-93 — Кутики рівнополичні"),
    ("rolled/gost-8510-86.json", "gost-8510-86", "ГОСТ 8510-86 — Кутики нерівнополичні"),
]

RECT_TUBE_STANDARDS = [
    ("rolled/gost-8639-82.json", "gost-8639-82", "ГОСТ 8639-82 — Труби квадратні"),
    ("rolled/gost-8645-68.json", "gost-8645-68", "ГОСТ 8645-68 — Труби прямокутні"),
]

BAR_STANDARDS = [
    ("rolled/gost-2590-2006.json", "gost-2590-2006", "ГОСТ 2590-2006 — Круг сталевий гарячекатаний", "round"),
    ("rolled/gost-2591-2006.json", "gost-2591-2006", "ГОСТ 2591-2006 — Квадрат сталевий гарячекатаний", "square"),
    ("rolled/gost-2879-2006.json", "gost-2879-2006", "ГОСТ 2879-2006 — Шестигранник сталевий гарячекатаний", "hex"),
    ("rolled/gost-103-2006.json", "gost-103-2006", "ГОСТ 103-2006 — Штаба (полоса) сталева гарячекатана", "flat"),
]


def _build_rolled_sections(standards_list, builder_key):
    standards_meta = []
    for rel_json, std_id, name in standards_list:
        data = load_json(rel_json)
        rows = []
        for item in data.get("items", []):
            h = float(item["h"])
            b = float(item["b"])
            s = float(item["s"])
            t = float(item["t"])
            R = float(item.get("R", 0.0))
            r = float(item.get("r", 0.0))
            sl = float(item.get("slope", 0.0))
            mass = float(item.get("mass_kg_m", 0.0))
            if h <= 2.0 * t or b <= s or s <= 0 or t <= 0:
                raise ValueError("Invalid rolled section {0}: {1}".format(std_id, item.get("size")))
            rows.append({
                "size": to_unicode(item["size"]),
                "h": fmt_num(h), "b": fmt_num(b), "s": fmt_num(s), "t": fmt_num(t),
                "R": fmt_num(R), "r": fmt_num(r), "slope": fmt_num(sl), "mass_kg_m": fmt_num(mass),
            })
        if not rows:
            raise ValueError("Empty rolled section source JSON: " + rel_json)
        csv_rel = "rolled/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "h", "b", "s", "t", "R", "r", "slope", "mass_kg_m"], rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": builder_key,
            "csv_file": csv_rel, "has_length": True, "default_length": 1000,
        })
    return standards_meta


def build_channels():
    return _build_rolled_sections(CHANNEL_STANDARDS, "steel_channel") + build_bent_channels()


def build_bent_channels():
    standards_meta = []
    for rel_json, std_id, name in BENT_CHANNEL_STANDARDS:
        data = load_json(rel_json)
        rows = []
        for item in data.get("items", []):
            h = float(item["h"])
            b = float(item["b"])
            s = float(item["s"])
            R = float(item.get("R", 1.5 * s))
            mass = float(item.get("mass_kg_m", 0.0))
            if h <= 2.0 * s or b <= s or s <= 0:
                raise ValueError("Invalid bent channel row {0}: {1}".format(std_id, item.get("size")))
            rows.append({
                "size": to_unicode(item["size"]),
                "h": fmt_num(h), "b": fmt_num(b), "s": fmt_num(s),
                "R": fmt_num(R), "mass_kg_m": fmt_num(mass),
            })
        if not rows:
            raise ValueError("Empty bent channel source JSON: " + rel_json)
        csv_rel = "rolled/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "h", "b", "s", "R", "mass_kg_m"], rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "steel_bent_channel",
            "csv_file": csv_rel, "has_length": True, "default_length": 1000,
        })
    return standards_meta


def build_ibeams():
    return _build_rolled_sections(IBEAM_STANDARDS, "steel_ibeam")


def build_angles():
    standards_meta = []
    for rel_json, std_id, name in ANGLE_STANDARDS:
        data = load_json(rel_json)
        rows = []
        for item in data.get("items", []):
            b = float(item["b"])
            B = float(item.get("B", b))
            t = float(item["t"])
            R = float(item.get("R", 0.0))
            r = float(item.get("r", 0.0))
            mass = float(item.get("mass_kg_m", 0.0))
            if b <= t or B <= t or t <= 0:
                raise ValueError("Invalid angle row {0}: {1}".format(std_id, item.get("size")))
            rows.append({
                "size": to_unicode(item["size"]),
                "B": fmt_num(B), "b": fmt_num(b), "t": fmt_num(t),
                "R": fmt_num(R), "r": fmt_num(r), "mass_kg_m": fmt_num(mass),
            })
        if not rows:
            raise ValueError("Empty angle source JSON: " + rel_json)
        csv_rel = "rolled/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "B", "b", "t", "R", "r", "mass_kg_m"], rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "steel_angle",
            "csv_file": csv_rel, "has_length": True, "default_length": 1000,
        })
    return standards_meta


def build_rect_tubes():
    standards_meta = []
    for rel_json, std_id, name in RECT_TUBE_STANDARDS:
        data = load_json(rel_json)
        rows = []
        for item in data.get("items", []):
            A = float(item["A"])
            B = float(item["B"])
            t = float(item["t"])
            R = float(item.get("R", min(2.0 * t, 0.35 * min(A, B))))
            mass = float(item.get("mass_kg_m", 0.0))
            if A <= 2.0 * t or B <= 2.0 * t or t <= 0:
                raise ValueError("Invalid rect tube row {0}: {1}".format(std_id, item.get("size")))
            rows.append({
                "size": to_unicode(item["size"]),
                "A": fmt_num(A), "B": fmt_num(B), "t": fmt_num(t),
                "R": fmt_num(R), "mass_kg_m": fmt_num(mass),
            })
        if not rows:
            raise ValueError("Empty rect tube source JSON: " + rel_json)
        csv_rel = "rolled/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "A", "B", "t", "R", "mass_kg_m"], rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "steel_rect_tube",
            "csv_file": csv_rel, "has_length": True, "default_length": 1000,
        })
    return standards_meta


def build_bars():
    standards_meta = []
    for rel_json, std_id, name, shape in BAR_STANDARDS:
        data = load_json(rel_json)
        rows = []
        for item in data.get("items", []):
            d = float(item["d"])
            b_v = float(item.get("b", 0.0))
            t_v = float(item.get("t", 0.0))
            r_cor = float(item.get("R", 0.0))
            mass = float(item.get("mass_kg_m", 0.0))
            if d <= 0:
                raise ValueError("Invalid bar row {0}: {1}".format(std_id, item.get("size")))
            rows.append({
                "size": to_unicode(item["size"]),
                "shape": to_unicode(item.get("shape", shape)),
                "d": fmt_num(d),
                "b": fmt_num(b_v) if b_v > 0 else "",
                "t": fmt_num(t_v) if t_v > 0 else "",
                "R": fmt_num(r_cor),
                "mass_kg_m": fmt_num(mass),
            })
        if not rows:
            raise ValueError("Empty bar source JSON: " + rel_json)
        csv_rel = "rolled/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "shape", "d", "b", "t", "R", "mass_kg_m"], rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "steel_bar",
            "csv_file": csv_rel, "has_length": True, "default_length": 1000,
        })
    return standards_meta
