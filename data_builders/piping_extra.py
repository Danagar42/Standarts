# -*- coding: utf-8 -*-
"""
Додаткові стандарти розділу «Трубопроводи та фланці»:
- Короткорадіусні відводи 2D (ГОСТ 30753-2001 Вик. 1/2)
- Єврофланці EN 1092-1 (Тип 01 плоскі, Тип 11 комірцеві, Тип 05 заглушки)
- Фланці посудин і апаратів (ГОСТ 28759.2-90 плоскі, ГОСТ 28759.3-90 приварні встик)
- Окремі прокладки (ГОСТ 15180-86 Вик. А/Б/В, СНП ГОСТ Р 52376, овальні ОСТ 26.260.461 / ГОСТ 12815 Вик. 7, лінзові ГОСТ 10493-81)
Єдине джерело правди — JSON-таблиці у `source_standards/`.
"""

from __future__ import unicode_literals

import json

from data_builders import to_unicode, fmt_num, load_json, write_csv

EXTRA_ELBOW_2D_STANDARDS = [
    ("fittings/gost-30753-2001-2.json", "gost-30753-2001-2", "ГОСТ 30753-2001 (Вик. 2) — Відводи 2D (R≈1DN)"),
    ("fittings/gost-30753-2001-1.json", "gost-30753-2001-1", "ГОСТ 30753-2001 (Вик. 1 / EN 10253) — Відводи 2D"),
]

EXTRA_BLIND_EN_STANDARDS = [
    ("fittings/en-1092-1-05.json", "en-1092-1-05", "EN 1092-1 (Тип 05) — Єврозаглушки фланцеві глухі"),
]


def _validate_extra_flange_faces(tag, bore, d1_bc, d_hole, faces):
    if not isinstance(faces, dict) or not faces:
        raise ValueError("{0}: порожні faces".format(tag))
    for fid in ("4", "8"):
        if fid in faces:
            v = faces[fid]
            d3, d4 = float(v.get("D3", 0)), float(v.get("D4", 0))
            if not (bore <= d3 < d4 < d1_bc - d_hole):
                raise ValueError("{0} вик.{1}: некоректні D3={2}, D4={3}".format(tag, fid, d3, d4))
    for fid in ("5", "9"):
        if fid in faces:
            v = faces[fid]
            d5, d6 = float(v.get("D5", 0)), float(v.get("D6", 0))
            if not (bore <= d5 < d6 < d1_bc - d_hole):
                raise ValueError("{0} вик.{1}: некоректні D5={2}, D6={3}".format(tag, fid, d5, d6))


def build_extra_flanges():
    """Генерує CSV для EN 1092-1 (Тип 01, Тип 11) та апаратних фланців ГОСТ 28759.2-90 / 28759.3-90."""
    headers = [
        "size", "pipe_label", "pipe_od", "dn", "pressure", "series", "pipe",
        "D", "D1", "b", "bore", "n", "d", "bolt", "Dm", "Dn", "h4", "faces_json",
    ]
    standards_meta = []

    en_specs = [
        ("flanges/en-1092-1-01.json", "en-1092-1-01", "EN 1092-1 (Тип 01) — Єврофланці плоскі приварні", "flat"),
        ("flanges/en-1092-1-11.json", "en-1092-1-11", "EN 1092-1 (Тип 11) — Єврофланці комірцеві (встик)", "weld_neck"),
    ]
    for rel_json, std_id, name, fl_type in en_specs:
        data = load_json(rel_json)
        csv_rows = []
        for it in data.get("items", []):
            dn = int(it["dn"])
            pn = float(it["pressure"])
            pod = float(it["pipe_od"])
            D = float(it["D"])
            D1 = float(it["D1"])
            b_v = float(it["b"])
            bore = float(it["bore"])
            n_v = int(it["n"])
            d_h = float(it["d"])
            bolt = float(it["bolt"])
            faces = it.get("faces", {})
            tag = "{0} DN{1} PN{2}".format(std_id, dn, pn)
            if not (bore < D1 - d_h and D1 + d_h < D and b_v > 0 and n_v >= 4 and 0 < bolt < d_h):
                raise ValueError("Invalid EN 1092-1 flange row: " + tag)
            _validate_extra_flange_faces(tag, bore, D1, d_h, faces)
            if fl_type == "weld_neck":
                dm_v = float(it["Dm"])
                dn_v = float(it["Dn"])
                h4_v = float(it["h4"])
                if not (bore < dn_v <= dm_v < D1 - d_h and h4_v > b_v):
                    raise ValueError("Invalid EN 1092-1 weld-neck collar: " + tag)
                dm_s, dn_s, h4_s = fmt_num(dm_v), fmt_num(dn_v), fmt_num(h4_v)
            else:
                dm_s, dn_s, h4_s = "", "", ""
            faces_str = json.dumps(faces, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
            csv_rows.append({
                "size": "DN{0}_PN{1}".format(dn, int(round(pn * 10))),
                "pipe_label": "Ø{0} мм (DN {1})".format(fmt_num(pod), dn),
                "pipe_od": fmt_num(pod),
                "dn": to_unicode(dn),
                "pressure": fmt_num(pn),
                "series": "",
                "pipe": "",
                "D": fmt_num(D),
                "D1": fmt_num(D1),
                "b": fmt_num(b_v),
                "bore": fmt_num(bore),
                "n": to_unicode(n_v),
                "d": fmt_num(d_h),
                "bolt": fmt_num(bolt),
                "Dm": dm_s,
                "Dn": dn_s,
                "h4": h4_s,
                "faces_json": faces_str,
            })
        if not csv_rows:
            raise ValueError("Empty EN 1092-1 source JSON: " + rel_json)
        csv_rel = "flanges/{0}.csv".format(std_id)
        write_csv(csv_rel, headers, csv_rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "flange",
            "flange_type": fl_type, "csv_file": csv_rel, "has_length": False,
        })

    vessel_specs = [
        ("flanges/gost-28759-2-90.json", "gost-28759-2-90",
         "ГОСТ 28759.2-90 — Фланці апаратів плоскі (Dв 400..2400)", "flat"),
        ("flanges/gost-28759-3-90.json", "gost-28759-3-90",
         "ГОСТ 28759.3-90 — Фланці апаратів приварні встик (Dв 400..2400)", "weld_neck"),
    ]
    for rel_json, std_id, name, fl_type in vessel_specs:
        data = load_json(rel_json)
        csv_rows = []
        for it in data.get("items", []):
            dn = int(it["dn"])
            pn = float(it["pressure"])
            pod = float(it["pipe_od"])
            D = float(it["D"])
            D1 = float(it["D1"])
            b_v = float(it["b"])
            bore = float(it["bore"])
            n_v = int(it["n"])
            d_h = float(it["d"])
            bolt = float(it["bolt"])
            faces = it.get("faces", {})
            tag = "{0} D{1} PN{2}".format(std_id, dn, pn)
            if not (bore < D1 - d_h and D1 + d_h < D and b_v > 0 and n_v >= 4 and 0 < bolt < d_h):
                raise ValueError("Invalid vessel flange row: " + tag)
            if std_id == "gost-28759-3-90" and pn < 1.0 - 1e-6:
                raise ValueError("GOST 28759.3-90 does not allow PN < 1.0 MPa: " + tag)
            _validate_extra_flange_faces(tag, bore, D1, d_h, faces)
            if fl_type == "weld_neck":
                dm_v = float(it["Dm"])
                dn_v = float(it["Dn"])
                h4_v = float(it["h4"])
                if not (bore < dn_v <= dm_v < D1 - d_h and h4_v > b_v):
                    raise ValueError("Invalid vessel weld-neck collar: " + tag)
                dm_s, dn_s, h4_s = fmt_num(dm_v), fmt_num(dn_v), fmt_num(h4_v)
            else:
                dm_s, dn_s, h4_s = "", "", ""
            faces_str = json.dumps(faces, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
            csv_rows.append({
                "size": "D{0}_PN{1}".format(dn, fmt_num(pn)),
                "pipe_label": "Dв={0} мм".format(dn),
                "pipe_od": fmt_num(pod),
                "dn": to_unicode(dn),
                "pressure": fmt_num(pn),
                "series": "",
                "pipe": "",
                "D": fmt_num(D),
                "D1": fmt_num(D1),
                "b": fmt_num(b_v),
                "bore": fmt_num(bore),
                "n": to_unicode(n_v),
                "d": fmt_num(d_h),
                "bolt": fmt_num(bolt),
                "Dm": dm_s,
                "Dn": dn_s,
                "h4": h4_s,
                "faces_json": faces_str,
            })
        if not csv_rows:
            raise ValueError("Empty vessel flange source JSON: " + rel_json)
        csv_rel = "flanges/{0}.csv".format(std_id)
        write_csv(csv_rel, headers, csv_rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "flange",
            "flange_type": fl_type, "csv_file": csv_rel, "has_length": False,
        })

    from data_builders.npp import build_hp_flanges
    standards_meta.extend(build_hp_flanges())
    return standards_meta


def build_gaskets():
    """Генерує CSV для категорії «Прокладки» (ГОСТ 15180 Вик. А/Б/В, СНП, RTJ овальні, лінзові)."""
    headers = ["size", "dn", "pressure", "shape", "d_in", "d_out", "d_mid1", "d_mid2", "t_default", "r_val"]
    standards_meta = []

    specs = [
        ("gaskets/gost-15180-86-a.json", "gost-15180-86-a",
         "ГОСТ 15180-86 (Вик. А) — Плоскі еластичні (під вик. 1)", "flat"),
        ("gaskets/gost-15180-86-b.json", "gost-15180-86-b",
         "ГОСТ 15180-86 (Вик. Б) — Плоскі (виступ-западина, вик. 2/3)", "flat"),
        ("gaskets/gost-15180-86-v.json", "gost-15180-86-v",
         "ГОСТ 15180-86 (Вик. В) — Плоскі (шип-паз, вик. 4/5)", "flat"),
        ("gaskets/snp-gost-r-52376.json", "snp-gost-r-52376",
         "ГОСТ Р 52376 (СНП) — Спірально-навиті з кільцями", "spiral"),
        ("gaskets/rtj-gost-12815-7.json", "rtj-gost-12815-7",
         "ОСТ 26.260.461-99 / ГОСТ 12815 (Вик. 7) — Овальні металеві (RTJ)", "oval"),
        ("gaskets/lens-gost-10493.json", "lens-gost-10493",
         "ГОСТ 10493-81 (Тип Ж, PN 20–100) — Прокладки лінзові (20°)", "lens"),
    ]

    for rel_json, std_id, name, shape in specs:
        data = load_json(rel_json)
        csv_rows = []
        for it in data.get("items", []):
            dn = int(it["dn"])
            pn = float(it["pressure"])
            d_in = float(it["d_in"])
            d_out = float(it["d_out"])
            t_def = float(it["t_default"])
            if d_in <= 0 or d_out <= d_in or t_def <= 0:
                raise ValueError("Invalid gasket row {0}: DN{1}".format(std_id, dn))
            if std_id == "lens-gost-10493" and pn < 20.0:
                raise ValueError("GOST 10493-81 lens gasket requires PN >= 20 MPa: DN{0} PN{1}".format(dn, pn))
            sz = "DN {0} — PN {1} МПа (Ø{2}×Ø{3})".format(dn, fmt_num(pn), fmt_num(d_in), fmt_num(d_out))
            csv_rows.append({
                "size": sz,
                "dn": to_unicode(dn),
                "pressure": fmt_num(pn),
                "shape": shape,
                "d_in": fmt_num(d_in),
                "d_out": fmt_num(d_out),
                "d_mid1": fmt_num(it.get("d_mid1", 0.0)),
                "d_mid2": fmt_num(it.get("d_mid2", 0.0)),
                "t_default": fmt_num(t_def),
                "r_val": fmt_num(it.get("r_val", 0.0)),
            })
        if not csv_rows:
            raise ValueError("Empty gasket source JSON: " + rel_json)
        csv_rel = "gaskets/{0}.csv".format(std_id)
        write_csv(csv_rel, headers, csv_rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "standalone_gasket",
            "gasket_shape": shape, "csv_file": csv_rel, "has_length": False,
        })

    return standards_meta
