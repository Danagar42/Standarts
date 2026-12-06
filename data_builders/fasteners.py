# -*- coding: utf-8 -*-
"""
Генерація CSV-таблиць для розділу «Кріплення»:
болти, рим-болти, гвинти з внутр. шестигранником, шпильки, гайки, шайби плоскі та пружинні.
Єдине джерело правди — JSON-таблиці у `source_standards/`.
"""

from __future__ import unicode_literals

from data_builders import fmt_num, load_json, write_csv

BOLT_STANDARDS = [
    ("7798", "gost-7798-70", "ГОСТ 7798-70 — Болти шестигранні (кл. В)"),
    ("7805", "gost-7805-70", "ГОСТ 7805-70 — Болти шестигранні (кл. А)"),
    ("10602", "gost-10602-94", "ГОСТ 10602-94 — Болти 6-гр. (> М48)"),
    ("4014", "gost-iso-4014-2013", "ГОСТ ISO 4014-2013 — Неповна різьба"),
    ("4017", "gost-iso-4017-2013", "ГОСТ ISO 4017-2013 — Повна різьба"),
]

EYE_BOLT_STANDARDS = [
    ("bolts/gost-4751-73.json", "gost-4751-73", "ГОСТ 4751-73 — Рим-болти"),
    ("bolts/din-580.json", "din-580", "DIN 580 — Рим-болти (євростандарт)"),
]

SCREW_STANDARDS = [
    ("screws/gost-11738-84.json", "gost-11738-84", "ГОСТ 11738-84 — Гвинти з внутр. 6-гр.", 40),
    ("screws/iso-4762.json", "iso-4762", "ISO 4762 / DIN 912 — Гвинти з внутр. 6-гр.", 40),
]

STUD_STANDARDS = [
    ("studs/gost-9066-75.json", "gost-9066-75", "ГОСТ 9066-75 (Тип А) — Фланцеві шпильки", 140),
    ("studs/gost-22032-76.json", "gost-22032-76", "ГОСТ 22032-76 — Шпильки корпусні (1d)", 60),
    ("studs/gost-22034-76.json", "gost-22034-76", "ГОСТ 22034-76 — Шпильки корпусні (1,25d)", 60),
    ("studs/gost-22036-76.json", "gost-22036-76", "ГОСТ 22036-76 — Шпильки корпусні (1,6d)", 60),
    ("studs/gost-22038-76.json", "gost-22038-76", "ГОСТ 22038-76 — Шпильки корпусні (2d)", 60),
]

NUT_STANDARDS = [
    ("nuts/gost-5915-70.json", "gost-5915-70", "ГОСТ 5915-70 — Гайки 6-гр. (кл. В)", "standard"),
    ("nuts/gost-5927-70.json", "gost-5927-70", "ГОСТ 5927-70 — Гайки 6-гр. (кл. А)", "standard"),
    ("nuts/gost-10605-94.json", "gost-10605-94", "ГОСТ 10605-94 — Гайки 6-гр. (> М48)", "standard"),
    ("nuts/gost-iso-4032-2014.json", "gost-iso-4032-2014", "ГОСТ ISO 4032-2014 — Гайки 6-гр. (тип 1)", "standard"),
    ("nuts/gost-9064-75.json", "gost-9064-75-type-a", "ГОСТ 9064-75 (Тип А) — Фланцеві гайки", "flange_type_a"),
    ("nuts/gost-5916-70.json", "gost-5916-70", "ГОСТ 5916-70 — Гайки низькі (кл. В)", "standard"),
    ("nuts/iso-4035.json", "iso-4035", "ISO 4035 / DIN 439 B — Гайки низькі", "standard"),
    ("nuts/gost-15523-70.json", "gost-15523-70", "ГОСТ 15523-70 — Гайки високі (кл. В)", "standard"),
    ("nuts/din-6330.json", "din-6330", "DIN 6330 — Гайки високі (1,5d)", "standard"),
    ("nuts/gost-20700-75.json", "gost-20700-75", "ГОСТ 20700-75 — Гайки енергетичні (t > 300 °C)", "standard"),
    ("nuts/ost-26-2041-96-t1.json", "ost-26-2041-96-t1", "ОСТ 26-2041-96 (Тип 1) — Гайки високого тиску", "standard"),
]

WASHER_STANDARDS = [
    ("washers/gost-11371-78.json", "gost-11371-78-a", "ГОСТ 11371-78 (кл. А) — Плоскі нормальні", "A"),
    ("washers/gost-11371-78.json", "gost-11371-78-c", "ГОСТ 11371-78 (кл. С) — Плоскі нормальні", "C"),
    ("washers/gost-9065-75.json", "gost-9065-75", "ГОСТ 9065-75 — Фланцеві шайби", "A"),
    ("washers/gost-6958-78.json", "gost-6958-78", "ГОСТ 6958-78 — Плоскі збільшені (кл. А)", "A"),
    ("washers/iso-7093-1.json", "iso-7093-1", "ISO 7093-1 / DIN 9021 — Збільшені (3×d)", "A"),
    ("washers/iso-7089.json", "iso-7089", "ISO 7089 / DIN 125 A — Плоскі нормальні", "A"),
]

SPRING_WASHER_STANDARDS = [
    ("washers/gost-6402-70.json", "gost-6402-70", "ГОСТ 6402-70 (Тип Н) — Пружинні (Гровера)"),
    ("washers/din-127-b.json", "din-127-b", "DIN 127 B — Пружинні (Гровера)"),
]


def build_bolts(pitch_map):
    raw = load_json("bolts/bolts_extracted.json")
    standards_meta = []
    for key, std_id, name in BOLT_STANDARDS:
        sizes = raw.get(key, {})
        rows = []
        for d_key in sorted(sizes.keys(), key=lambda x: float(x)):
            entry = sizes[d_key]
            d = float(d_key)
            s = float(entry["acrossFlatsMm"])
            k = float(entry["headHeightMm"])
            if d <= 0 or s <= 0 or k <= 0 or d >= s:
                raise ValueError("Invalid bolt row {0} M{1}: d={2}, s={3}, k={4}".format(std_id, d_key, d, s, k))
            pitch = pitch_map.get(fmt_num(d))
            d_eff = round(d - 0.9382 * pitch, 2) if pitch is not None else d
            rows.append({
                "size": "M" + fmt_num(d),
                "d": fmt_num(d),
                "s": fmt_num(s),
                "k": fmt_num(k),
                "d_eff": fmt_num(d_eff),
            })
        if not rows:
            raise ValueError("Empty bolt standard in bolts_extracted.json: " + std_id)
        csv_rel = "bolts/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "d", "s", "k", "d_eff"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "hex_bolt",
            "csv_file": csv_rel,
            "has_length": True,
            "default_length": 80,
        })
    return standards_meta


def build_eye_bolts(pitch_map):
    standards_meta = []
    for rel_json, std_id, name in EYE_BOLT_STANDARDS:
        data = load_json(rel_json)
        sizes = data.get("sizes", {})
        rows = []
        for d_key in sorted(sizes.keys(), key=lambda x: float(x)):
            entry = sizes[d_key]
            d = float(d_key)
            d1 = float(entry["collarDiameterMm"])
            d2 = float(entry["ringInnerDiameterMm"])
            d3 = float(entry["ringOuterDiameterMm"])
            h = float(entry["totalHeightMm"])
            l_sh = float(entry["shankLengthMm"])
            pitch = entry.get("pitchMm")
            if pitch is None:
                pitch = pitch_map.get(fmt_num(d))
            if d <= 0 or d1 <= d or d3 <= d2 or h <= 0.5 * d3 or l_sh <= 0:
                raise ValueError("Invalid eye bolt row {0} M{1}".format(std_id, d_key))
            rows.append({
                "size": "M" + fmt_num(d),
                "d": fmt_num(d),
                "d1": fmt_num(d1),
                "d2": fmt_num(d2),
                "d3": fmt_num(d3),
                "h": fmt_num(h),
                "l": fmt_num(l_sh),
                "pitch": fmt_num(pitch) if pitch is not None else "",
            })
        if not rows:
            raise ValueError("Empty eye bolt source JSON: " + rel_json)
        csv_rel = "bolts/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "d", "d1", "d2", "d3", "h", "l", "pitch"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "eye_bolt",
            "csv_file": csv_rel,
            "has_length": False,
        })
    return standards_meta


def build_screws(pitch_map):
    standards_meta = []
    for rel_json, std_id, name, def_len in SCREW_STANDARDS:
        data = load_json(rel_json)
        sizes = data.get("sizes", {})
        rows = []
        for d_key in sorted(sizes.keys(), key=lambda x: float(x)):
            entry = sizes[d_key]
            d = float(d_key)
            dk = float(entry["headDiameterMm"])
            k = float(entry["headHeightMm"])
            s = float(entry["socketFlatsMm"])
            t = float(entry["socketDepthMm"])
            pitch = entry.get("pitchMm")
            if pitch is None:
                pitch = pitch_map.get(fmt_num(d))
            if d <= 0 or dk <= d or k <= 0 or s <= 0 or s >= dk or t <= 0 or t >= k:
                raise ValueError("Invalid screw row {0} M{1}".format(std_id, d_key))
            d_eff = round(d - 0.9382 * float(pitch), 2) if pitch is not None else d
            rows.append({
                "size": "M" + fmt_num(d),
                "d": fmt_num(d),
                "dk": fmt_num(dk),
                "k": fmt_num(k),
                "s": fmt_num(s),
                "t": fmt_num(t),
                "pitch": fmt_num(pitch) if pitch is not None else "",
                "d_eff": fmt_num(d_eff),
            })
        if not rows:
            raise ValueError("Empty screw source JSON: " + rel_json)
        csv_rel = "screws/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "d", "dk", "k", "s", "t", "pitch", "d_eff"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "socket_cap_screw",
            "csv_file": csv_rel,
            "has_length": True,
            "default_length": def_len,
        })
    return standards_meta


def build_studs(pitch_map):
    standards_meta = []
    for rel_json, std_id, name, def_len in STUD_STANDARDS:
        data = load_json(rel_json)
        sizes = data.get("sizes", {})
        rows = []
        has_b1 = False
        for d_key in sorted(sizes.keys(), key=lambda x: float(x)):
            entry = sizes[d_key]
            d = float(d_key)
            pitch = entry.get("pitchMm")
            if pitch is None:
                pitch = pitch_map.get(fmt_num(d))
            if d <= 0:
                raise ValueError("Invalid stud row {0} M{1}: d={2}".format(std_id, d_key, d))
            d_eff = round(d - 0.9382 * float(pitch), 2) if pitch is not None else d
            b1_val = entry.get("b1Mm")
            if b1_val is not None and float(b1_val) > 0:
                has_b1 = True
            rows.append({
                "size": "M" + fmt_num(d),
                "d": fmt_num(d),
                "pitch": fmt_num(pitch) if pitch is not None else "",
                "d_eff": fmt_num(d_eff),
                "b1": fmt_num(b1_val) if b1_val is not None else "",
            })
        if not rows:
            raise ValueError("Empty stud source JSON: " + rel_json)
        csv_rel = "studs/{0}.csv".format(std_id)
        cols = ["size", "d", "pitch", "d_eff", "b1"] if has_b1 else ["size", "d", "pitch", "d_eff"]
        write_csv(csv_rel, cols, rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "stud",
            "csv_file": csv_rel,
            "has_length": True,
            "default_length": def_len,
        })
    return standards_meta


def build_nuts(pitch_map):
    standards_meta = []
    for rel_json, std_id, name, mode in NUT_STANDARDS:
        data = load_json(rel_json)
        sizes = data.get("sizes", {})
        rows = []
        for d_key in sorted(sizes.keys(), key=lambda x: float(x)):
            entry = sizes[d_key]
            d = float(d_key)
            if mode == "flange_type_a":
                m_val = entry.get("heightsByTypeMm", {}).get("A")
                s_val = entry.get("acrossFlatsByTypeMm", {}).get("A")
                if m_val is None or s_val is None:
                    continue
            else:
                m_val = entry.get("heightMm")
                s_val = entry.get("acrossFlatsMm")
            m = float(m_val)
            s = float(s_val)
            if d <= 0 or s <= 0 or m <= 0 or d >= s:
                raise ValueError("Invalid nut row {0} M{1}: d={2}, s={3}, m={4}".format(std_id, d_key, d, s, m))
            if mode == "flange_type_a" and d >= 48.0:
                pitch = 3.0 if d <= 52.0 else 4.0
            else:
                pitch = pitch_map.get(fmt_num(d))
            rows.append({
                "size": "M" + fmt_num(d),
                "d": fmt_num(d),
                "s": fmt_num(s),
                "m": fmt_num(m),
                "pitch": fmt_num(pitch) if pitch is not None else "",
            })
        if not rows:
            raise ValueError("Empty nut source JSON: " + rel_json)
        csv_rel = "nuts/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "d", "s", "m", "pitch"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "hex_nut",
            "csv_file": csv_rel,
            "has_length": False,
        })
    return standards_meta


def build_washers():
    standards_meta = []
    for rel_json, std_id, name, acc_class in WASHER_STANDARDS:
        data = load_json(rel_json)
        sizes = data.get("sizes", {})
        rows = []
        for d_key in sorted(sizes.keys(), key=lambda x: float(x)):
            entry = sizes[d_key]
            d_in_val = entry.get("innerDiameterByClassMm", {}).get(acc_class)
            if d_in_val is None:
                continue
            d_in = float(d_in_val)
            d_out = float(entry["outerDiameterMm"])
            t_val = float(entry["thicknessMm"])
            if d_in <= 0 or d_out <= 0 or t_val <= 0 or d_in >= d_out:
                raise ValueError("Invalid washer row {0} M{1}".format(std_id, d_key))
            chamfer = entry.get("chamferMm", 0.0)
            chamfer_f = float(chamfer) if chamfer is not None else 0.0
            rows.append({
                "size": "M" + fmt_num(d_key),
                "d_in": fmt_num(d_in),
                "d_out": fmt_num(d_out),
                "t": fmt_num(t_val),
                "chamfer": fmt_num(chamfer_f),
            })
        if not rows:
            raise ValueError("Empty washer source JSON: " + rel_json)
        csv_rel = "washers/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "d_in", "d_out", "t", "chamfer"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "flat_washer",
            "csv_file": csv_rel,
            "has_length": False,
        })
    return standards_meta


def build_spring_washers():
    standards_meta = []
    for rel_json, std_id, name in SPRING_WASHER_STANDARDS:
        data = load_json(rel_json)
        sizes = data.get("sizes", {})
        rows = []
        for d_key in sorted(sizes.keys(), key=lambda x: float(x)):
            entry = sizes[d_key]
            d_in = float(entry["innerDiameterMm"])
            b_val = float(entry["widthMm"])
            d_out = float(entry.get("outerDiameterMm", d_in + 2.0 * b_val))
            t_val = float(entry["thicknessMm"])
            gap_val = float(entry.get("gapMm", max(0.35, 0.35 * t_val)))
            if d_in <= 0 or b_val <= 0 or d_out <= d_in or t_val <= 0:
                raise ValueError("Invalid spring washer row {0} M{1}".format(std_id, d_key))
            rows.append({
                "size": "M" + fmt_num(d_key),
                "d_in": fmt_num(d_in),
                "d_out": fmt_num(d_out),
                "b": fmt_num(b_val),
                "t": fmt_num(t_val),
                "gap": fmt_num(gap_val),
            })
        if not rows:
            raise ValueError("Empty spring washer source JSON: " + rel_json)
        csv_rel = "washers/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "d_in", "d_out", "b", "t", "gap"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "spring_washer",
            "csv_file": csv_rel,
            "has_length": False,
        })
    return standards_meta
