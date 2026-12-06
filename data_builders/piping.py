# -*- coding: utf-8 -*-
"""
Генерація CSV-таблиць для розділу «Трубопроводи та фланці»:
фланці (ГОСТ 12820/12821), труби (ГОСТ 8732/10704/EN 10220),
відводи (ГОСТ 17375/30753), переходи (ГОСТ 17378), трійники (ГОСТ 17376),
заглушки (ГОСТ 17379, АТК 24.200.02-90, EN 1092-1 Тип 05) та днища (ГОСТ 6533-78).
Єдине джерело правди — JSON-таблиці у `source_standards/`.
"""

from __future__ import unicode_literals

import json
import os

from data_builders import SRC, to_unicode, fmt_num, load_json, write_csv, write_utf8, rel_join
from data_builders.piping_extra import (
    EXTRA_ELBOW_2D_STANDARDS,
    EXTRA_BLIND_EN_STANDARDS,
    build_extra_flanges,
    build_gaskets,
)

FLANGE_STANDARDS = [
    ("12820", "gost-12820-80", "ГОСТ 12820-80 — Фланці плоскі приварні", "flat"),
    ("12821", "gost-12821-80", "ГОСТ 12821-80 — Фланці комірцеві (встик)", "weld_neck"),
]

ELBOW_STANDARDS = [
    ("fittings/gost-17375-2001-2.json", "gost-17375-2001-2", "ГОСТ 17375-2001 (Вик. 2) — Відводи 3D"),
    ("fittings/gost-17375-2001-1.json", "gost-17375-2001-1", "ГОСТ 17375-2001 (Вик. 1 / EN 10253)"),
]

REDUCER_STANDARDS = [
    ("fittings/gost-17378-2001-2.json", "gost-17378-2001-2", "ГОСТ 17378-2001 (Вик. 2) — Концентричні"),
    ("fittings/gost-17378-2001-1.json", "gost-17378-2001-1", "ГОСТ 17378-2001 (Вик. 1 / EN 10253)"),
]

PIPE_STANDARDS = [
    ("pipes/gost-8732-78.json", "gost-8732-78", "ГОСТ 8732-78 — Труби безшовні гарячодеформ."),
    ("pipes/gost-10704-91.json", "gost-10704-91", "ГОСТ 10704-91 — Труби електрозварні"),
    ("pipes/en-10220.json", "en-10220", "EN 10220 — Труби сталеві (євроряд)"),
    ("pipes/gost-9941-81.json", "gost-9941-81", "ГОСТ 9941-81 — Труби нержавіючі холоднодеформ. (08Х18Н10Т)"),
    ("pipes/gost-9940-81.json", "gost-9940-81", "ГОСТ 9940-81 — Труби нержавіючі гарячодеформ. (08Х18Н10Т)"),
]

TEE_STANDARDS = [
    ("fittings/gost-17376-2001-2.json", "gost-17376-2001-2", "ГОСТ 17376-2001 (Вик. 2) — Трійники приварні"),
    ("fittings/gost-17376-2001-1.json", "gost-17376-2001-1", "ГОСТ 17376-2001 (Вик. 1 / EN 10253)"),
    ("fittings/ost-24-125-16.json", "ost-24-125-16", "ОСТ 24.125.16-89 — Трійники точені/штамповані АЕС (08Х18Н10Т)"),
    ("fittings/ost-34-10-762.json", "ost-34-10-762", "ОСТ 34-10-762-97 — Трійники штампозварні ТЕС/АЕС"),
]

CAP_STANDARDS = [
    ("fittings/gost-17379-2001-2.json", "gost-17379-2001-2", "ГОСТ 17379-2001 (Вик. 2) — Заглушки еліптичні"),
    ("fittings/gost-17379-2001-1.json", "gost-17379-2001-1", "ГОСТ 17379-2001 (Вик. 1 / EN 10253)"),
]

FLANGE_BLIND_STANDARDS = [
    ("fittings/atk-24-200-02-90.json", "atk-24-200-02-90", "АТК 24.200.02-90 (Вик. 1) — Заглушки фланцеві"),
]

HEAD_STANDARDS = [
    ("vessels/gost-6533-78.json", "gost-6533-78", "ГОСТ 6533-78 — Днища еліптичні відбортовані"),
]


def _make_pipe_label(std_code, rec):
    dims = rec["dimensions"]
    pod = dims["pipeOD"] if std_code == "12820" else dims["Dn"]
    pipe_var = rec.get("pipe") or ""
    var_s = (" " + pipe_var) if pipe_var else ""
    return "Ø{0} мм (DN {1}{2})".format(fmt_num(pod), fmt_num(rec["dn"]), var_s)


def _validate_flange_faces(rec_id, bore, faces):
    """Жорстка перевірка інваріантів ущільнювальних поверхонь ГОСТ 12815-80."""
    if not isinstance(faces, dict) or not faces:
        raise ValueError("{0}: порожній словник faces".format(rec_id))
    for fid in ("4", "8"):
        if fid in faces:
            v = faces[fid]
            d3 = float(v.get("D3", 0))
            d4 = float(v.get("D4", 0))
            if d3 < bore:
                raise ValueError("{0} вик.{1}: D3={2} < bore={3}".format(rec_id, fid, d3, bore))
            if d3 >= d4:
                raise ValueError("{0} вик.{1}: D3={2} >= D4={3}".format(rec_id, fid, d3, d4))
    for fid in ("5", "9"):
        if fid in faces:
            v = faces[fid]
            d5 = float(v.get("D5", 0))
            d6 = float(v.get("D6", 0))
            if d5 < bore:
                raise ValueError("{0} вик.{1}: D5={2} < bore={3}".format(rec_id, fid, d5, bore))
            if d5 >= d6:
                raise ValueError("{0} вик.{1}: D5={2} >= D6={3}".format(rec_id, fid, d5, d6))
    if "7" in faces:
        v = faces["7"]
        if float(v.get("b2", 0)) <= 0 or float(v.get("h3", 0)) <= 0 or float(v.get("D8", 0)) <= bore:
            raise ValueError("{0} вик.7: некоректні D8/b2/h3".format(rec_id))


def _patch_flange_catalog_typos(records):
    """
    Автовиправлення підтверджених OCR/табличних одруківок у вихідному flange_catalog.json:
    - DN400 PN6.3 вик. 4: D3 477 -> 447
    - [C4] DN200 PN2.5 (12820/12821): bolt 27 -> 24 (отвір d=26)
    - [C5] DN1600 PN0.1/0.25 (12821): Dm 1616 -> 1646 (Dn=1628)
    - [C6] DN225 вик. 8/9: D3/D5 225 -> 255; DN300 вик. 8/9: D3/D5 242 -> 342
    """
    changed = False
    for r in records:
        rid = to_unicode(r.get("id", ""))
        dims = r.get("dimensions") or {}
        faces = r.get("faces") or {}
        dn_val = float(r.get("dn", 0))

        if rid in ("12821:6.3:400:-:1", "12821:6.3:400:-:2"):
            f4 = faces.get("4")
            if isinstance(f4, dict) and float(f4.get("D3", 0)) == 477.0 and float(f4.get("D4", 0)) == 473.0:
                f4["D3"] = 447
                changed = True
                print("[FIX] Виправлено одруківку D3: 477 -> 447 у " + rid)

        if rid in ("12820:2.5:200:-:1", "12820:2.5:200:-:2", "12821:2.5:200:-:1", "12821:2.5:200:-:2"):
            if float(dims.get("bolt", 0)) == 27.0 and float(dims.get("d", 0)) == 26.0:
                dims["bolt"] = 24
                changed = True
                print("[FIX] Виправлено C4 bolt: 27 -> 24 у " + rid)

        if rid in ("12821:0.1:1600:-:1", "12821:0.1:1600:-:2", "12821:0.25:1600:-:1", "12821:0.25:1600:-:2"):
            if float(dims.get("Dm", 0)) == 1616.0 and float(dims.get("Dn", 0)) == 1628.0:
                dims["Dm"] = 1646
                changed = True
                print("[FIX] Виправлено C5 Dm: 1616 -> 1646 у " + rid)

        if dn_val == 225.0:
            f8 = faces.get("8")
            if isinstance(f8, dict) and float(f8.get("D3", 0)) == 225.0:
                f8["D3"] = 255
                changed = True
            f9 = faces.get("9")
            if isinstance(f9, dict) and float(f9.get("D5", 0)) == 225.0:
                f9["D5"] = 255
                changed = True

        if dn_val == 300.0:
            f8 = faces.get("8")
            if isinstance(f8, dict) and float(f8.get("D3", 0)) == 242.0:
                f8["D3"] = 342
                changed = True
            f9 = faces.get("9")
            if isinstance(f9, dict) and float(f9.get("D5", 0)) == 242.0:
                f9["D5"] = 342
                changed = True

    return changed


def _extract_flange_records(raw):
    """Універсально витягує список записів фланців із flange_catalog.json незалежно від ключа-обгортки."""
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        for key in ("records", "items", "flanges", "rows", "data", "entries"):
            val = raw.get(key)
            if isinstance(val, list) and val:
                return val
        for val in raw.values():
            if isinstance(val, list) and val and isinstance(val[0], dict):
                return val
        dict_vals = [v for v in raw.values() if isinstance(v, dict) and ("dimensions" in v or "faces" in v)]
        if dict_vals:
            return dict_vals
    return []


def _matches_flange_std(rec, std_code):
    """Перевіряє належність запису до стандарту '12820' або '12821'."""
    s = to_unicode(rec.get("standard", "")).strip()
    if s == std_code or std_code in s:
        return True
    rid = to_unicode(rec.get("id", "")).strip()
    if rid.startswith(std_code + ":"):
        return True
    return False


def build_flanges():
    src_rel = "flanges/flange_catalog.json"
    src_path = rel_join(SRC, src_rel)
    if not os.path.isfile(src_path):
        raise IOError("Missing flange source JSON: " + src_path)

    raw = load_json(src_rel)
    records = _extract_flange_records(raw)
    if not records:
        top_keys = list(raw.keys()) if isinstance(raw, dict) else type(raw).__name__
        raise ValueError("flange_catalog.json не містить розпізнаних записів (структура: {0}).".format(top_keys))

    if _patch_flange_catalog_typos(records):
        write_utf8(src_path, json.dumps(raw, ensure_ascii=False, indent=2) + "\n")

    headers = [
        "size", "pipe_label", "pipe_od", "dn", "pressure", "series", "pipe",
        "D", "D1", "b", "bore", "n", "d", "bolt", "Dm", "Dn", "h4", "faces_json",
    ]

    standards_meta = []
    flange_warnings = []

    for std_code, std_id, name, flange_type in FLANGE_STANDARDS:
        sub = [r for r in records if _matches_flange_std(r, std_code)]
        if not sub:
            raise ValueError("No records found for standard {0} in flange_catalog.json".format(std_code))

        groups = {}
        for r in sub:
            key = (r["dn"], r["pressure"], r.get("pipe") or "")
            groups.setdefault(key, []).append(r)

        merged_records = []
        for _, grp in groups.items():
            if len(grp) == 2:
                a, b = grp[0], grp[1]
                if a["dimensions"] == b["dimensions"] and a["faces"] == b["faces"]:
                    merged_records.append((a, "1/2"))
                else:
                    for item in sorted(grp, key=lambda x: x.get("series") or 0):
                        merged_records.append((item, to_unicode(item.get("series") or "")))
            else:
                for item in grp:
                    s_val = item.get("series")
                    merged_records.append((item, to_unicode(s_val) if s_val is not None else ""))

        def sort_key(pair):
            r, ser = pair
            dims = r["dimensions"]
            pod = float(dims["pipeOD"] if std_code == "12820" else dims["Dn"])
            return (pod, float(r["dn"]), r.get("pipe") or "", float(r["pressure"]), ser)

        csv_rows = []
        for r, ser_lbl in sorted(merged_records, key=sort_key):
            dims = r["dimensions"]
            D = float(dims["D"])
            D1 = float(dims["D1"])
            b_val = float(dims["b"])
            bore = float(dims["bore"])
            n_val = int(dims["n"])
            d_hole = float(dims["d"])
            bolt = float(dims["bolt"])

            if not (bore < D and bore < D1 < D and b_val > 0 and n_val >= 4 and d_hole > 0):
                raise ValueError("Invalid base flange geometry: " + to_unicode(r["id"]))
            if not (0.0 < bolt < d_hole):
                raise ValueError("Invalid flange bolt clearance (bolt >= d): {0} bolt={1}, d={2}".format(r["id"], bolt, d_hole))

            if (D1 - d_hole) <= bore or (D1 + d_hole) >= D:
                flange_warnings.append(
                    "{0}: отвори D1={1}±d={2} торкаються меж [bore={3}, D={4}]".format(
                        r["id"], D1, d_hole, bore, D
                    )
                )

            if std_code == "12821":
                Dm = float(dims["Dm"])
                Dn_end = float(dims["Dn"])
                h4 = float(dims["h4"])
                if not (bore < Dn_end <= Dm < D1 - d_hole and Dm < D and h4 > b_val):
                    raise ValueError(
                        "Invalid weld-neck flange collar geometry: {0} bore={1} Dn={2} Dm={3} D1-d={4}".format(
                            r["id"], bore, Dn_end, Dm, D1 - d_hole
                        )
                    )
                pipe_od_val = Dn_end
                dm_s, dn_s, h4_s = fmt_num(Dm), fmt_num(Dn_end), fmt_num(h4)
            else:
                pipe_od_val = float(dims["pipeOD"])
                dm_s, dn_s, h4_s = "", "", ""

            _validate_flange_faces(to_unicode(r["id"]), bore, r.get("faces"))

            pipe_var = r.get("pipe") or ""
            ser_tag = ("_R" + ser_lbl) if ser_lbl else ""
            size_id = "DN{0}{1}_PN{2}{3}".format(fmt_num(r["dn"]), pipe_var, fmt_num(r["pressure"]), ser_tag)
            faces_str = json.dumps(r["faces"], ensure_ascii=False, separators=(",", ":"), sort_keys=True)
            if ";" in faces_str:
                raise ValueError("Unexpected semicolon in faces_json: " + to_unicode(r["id"]))

            csv_rows.append({
                "size": size_id,
                "pipe_label": _make_pipe_label(std_code, r),
                "pipe_od": fmt_num(pipe_od_val),
                "dn": fmt_num(r["dn"]),
                "pressure": fmt_num(r["pressure"]),
                "series": ser_lbl,
                "pipe": pipe_var,
                "D": fmt_num(D),
                "D1": fmt_num(D1),
                "b": fmt_num(b_val),
                "bore": fmt_num(bore),
                "n": to_unicode(n_val),
                "d": fmt_num(d_hole),
                "bolt": fmt_num(bolt),
                "Dm": dm_s,
                "Dn": dn_s,
                "h4": h4_s,
                "faces_json": faces_str,
            })

        csv_rel = "flanges/{0}.csv".format(std_id)
        write_csv(csv_rel, headers, csv_rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "flange",
            "flange_type": flange_type,
            "csv_file": csv_rel,
            "has_length": False,
        })

    if flange_warnings:
        print("[AUDIT] Знайдено попереджень у flange_catalog.json: {0}".format(len(flange_warnings)))
        for w in flange_warnings[:15]:
            print("  - " + w)

    standards_meta.extend(build_extra_flanges())
    return standards_meta


def build_elbows():
    standards_meta = []
    all_elbows = list(ELBOW_STANDARDS) + list(EXTRA_ELBOW_2D_STANDARDS)
    for rel_json, std_id, name in all_elbows:
        data = load_json(rel_json)
        rows = []
        for item in data.get("items", []):
            dn = int(item["dn"])
            D = float(item["D"])
            R = float(item["R"])
            t_def = float(item["t_default"])
            t_min = float(item.get("t_min", 2.0))
            t_max = float(item.get("t_max", 32.0))
            if D <= 0 or R <= 0.5 * D or t_def <= 0 or 2.0 * t_def >= D:
                raise ValueError("Invalid elbow row {0}: DN{1} D={2} R={3}".format(std_id, dn, D, R))
            rows.append({
                "size": "Ø{0} мм (DN {1})".format(fmt_num(D), dn),
                "dn": to_unicode(dn),
                "D": fmt_num(D),
                "R": fmt_num(R),
                "t_default": fmt_num(t_def),
                "t_min": fmt_num(t_min),
                "t_max": fmt_num(t_max),
            })
        if not rows:
            raise ValueError("Empty elbow source JSON: " + rel_json)
        csv_rel = "fittings/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "dn", "D", "R", "t_default", "t_min", "t_max"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "pipe_elbow",
            "csv_file": csv_rel,
            "has_length": False,
        })
    return standards_meta


def build_reducers():
    standards_meta = []
    for rel_json, std_id, name in REDUCER_STANDARDS:
        data = load_json(rel_json)
        rows = []
        for item in data.get("items", []):
            dn = int(item["dn"])
            dn1 = int(item["dn1"])
            D = float(item["D"])
            D1 = float(item["D1"])
            L = float(item["L"])
            T = float(item["T"])
            T1 = float(item["T1"])
            if D <= D1 or D1 <= 0 or L <= 0 or 2.0 * T >= D or 2.0 * T1 >= D1:
                raise ValueError("Invalid reducer row {0}: {1}x{2}".format(std_id, D, D1))
            rows.append({
                "size": "Ø{0}×Ø{1} (DN {2}→{3})".format(fmt_num(D), fmt_num(D1), dn, dn1),
                "dn": to_unicode(dn),
                "dn1": to_unicode(dn1),
                "D": fmt_num(D),
                "D1": fmt_num(D1),
                "L": fmt_num(L),
                "T": fmt_num(T),
                "T1": fmt_num(T1),
            })
        if not rows:
            raise ValueError("Empty reducer source JSON: " + rel_json)
        csv_rel = "fittings/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "dn", "dn1", "D", "D1", "L", "T", "T1"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "concentric_reducer",
            "csv_file": csv_rel,
            "has_length": False,
        })

        ecc_id = std_id + "-ecc"
        ecc_name = name.replace("Концентричні", "Ексцентричні")
        if "Ексцентричні" not in ecc_name:
            ecc_name = ecc_name + " — Ексцентричні"
        ecc_rows = []
        for r in rows:
            d_b = float(r["D"])
            d_s = float(r["D1"])
            er = dict(r)
            er["ecc"] = fmt_num(0.5 * (d_b - d_s))
            ecc_rows.append(er)
        ecc_csv = "fittings/{0}.csv".format(ecc_id)
        write_csv(ecc_csv, ["size", "dn", "dn1", "D", "D1", "L", "T", "T1", "ecc"], ecc_rows)
        standards_meta.append({
            "id": ecc_id,
            "name": ecc_name,
            "builder": "eccentric_reducer",
            "csv_file": ecc_csv,
            "has_length": False,
        })
    return standards_meta


def build_pipes():
    standards_meta = []
    for rel_json, std_id, name in PIPE_STANDARDS:
        data = load_json(rel_json)
        rows = []
        for item in data.get("items", []):
            dn = int(item["dn"])
            D = float(item["D"])
            t_def = float(item["t_default"])
            t_min = float(item.get("t_min", 1.5))
            t_max = float(item.get("t_max", 25.0))
            if D <= 0 or t_def <= 0 or 2.0 * t_def >= D:
                raise ValueError("Invalid pipe row {0}: DN{1} D={2} t={3}".format(std_id, dn, D, t_def))
            rows.append({
                "size": "Ø{0} мм (DN {1})".format(fmt_num(D), dn),
                "dn": to_unicode(dn),
                "D": fmt_num(D),
                "t_default": fmt_num(t_def),
                "t_min": fmt_num(t_min),
                "t_max": fmt_num(t_max),
            })
        if not rows:
            raise ValueError("Empty pipe source JSON: " + rel_json)
        csv_rel = "pipes/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "dn", "D", "t_default", "t_min", "t_max"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "round_pipe",
            "csv_file": csv_rel,
            "has_length": True,
            "default_length": 1000,
        })
    return standards_meta


def build_tees():
    standards_meta = []
    for rel_json, std_id, name in TEE_STANDARDS:
        data = load_json(rel_json)
        rows = []
        for item in data.get("items", []):
            dn = int(item["dn"])
            dn1 = int(item["dn1"])
            D = float(item["D"])
            D1 = float(item["D1"])
            F = float(item["F"])
            H = float(item["H"])
            T = float(item["T"])
            T1 = float(item["T1"])
            r = float(item.get("r", 0.0))
            if D <= 0 or D1 <= 0 or D1 > D + 1e-4 or F <= 0.5 * D1 or H <= 0.5 * D or 2.0 * T >= D or 2.0 * T1 >= D1:
                raise ValueError("Invalid tee row {0}: {1}x{2}".format(std_id, D, D1))
            if abs(D - D1) < 1e-4:
                sz_lbl = "Ø{0} рівнопрох. (DN {1})".format(fmt_num(D), dn)
            else:
                sz_lbl = "Ø{0}×Ø{1} (DN {2}→{3})".format(fmt_num(D), fmt_num(D1), dn, dn1)
            rows.append({
                "size": sz_lbl,
                "dn": to_unicode(dn),
                "dn1": to_unicode(dn1),
                "D": fmt_num(D),
                "D1": fmt_num(D1),
                "F": fmt_num(F),
                "H": fmt_num(H),
                "T": fmt_num(T),
                "T1": fmt_num(T1),
                "r": fmt_num(r),
            })
        if not rows:
            raise ValueError("Empty tee source JSON: " + rel_json)
        csv_rel = "fittings/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "dn", "dn1", "D", "D1", "F", "H", "T", "T1", "r"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "pipe_tee",
            "csv_file": csv_rel,
            "has_length": False,
        })
    return standards_meta


def build_caps():
    standards_meta = []
    for rel_json, std_id, name in CAP_STANDARDS:
        data = load_json(rel_json)
        rows = []
        for item in data.get("items", []):
            dn = int(item["dn"])
            D = float(item["D"])
            K = float(item["K"])
            t_def = float(item["t_default"])
            t_min = float(item.get("t_min", 2.0))
            t_max = float(item.get("t_max", 32.0))
            if D <= 0 or K < 0.25 * D or t_def <= 0 or 2.0 * t_def >= D:
                raise ValueError("Invalid elliptical cap row {0}: DN{1} D={2} K={3}".format(std_id, dn, D, K))
            rows.append({
                "size": "Ø{0} мм (DN {1})".format(fmt_num(D), dn),
                "dn": to_unicode(dn),
                "D": fmt_num(D),
                "K": fmt_num(K),
                "t_default": fmt_num(t_def),
                "t_min": fmt_num(t_min),
                "t_max": fmt_num(t_max),
            })
        if not rows:
            raise ValueError("Empty cap source JSON: " + rel_json)
        csv_rel = "fittings/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "dn", "D", "K", "t_default", "t_min", "t_max"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "elliptical_cap",
            "csv_file": csv_rel,
            "has_length": False,
        })

    all_blinds = list(FLANGE_BLIND_STANDARDS) + list(EXTRA_BLIND_EN_STANDARDS)
    for rel_json, std_id, name in all_blinds:
        data = load_json(rel_json)
        rows = []
        for item in data.get("items", []):
            dn = int(item["dn"])
            pn = float(item["pressure"])
            D = float(item["D"])
            D1 = float(item["D1"])
            D2 = float(item["D2"])
            b_val = float(item["b"])
            h_val = float(item["h"])
            n_val = int(item["n"])
            d_hole = float(item["d"])
            bolt = float(item["bolt"])
            if not (D2 < D1 - d_hole and D1 + d_hole < D and b_val > 0 and h_val > 0 and n_val >= 4 and 0 < bolt < d_hole):
                raise ValueError("Invalid flange blind row {0}: DN{1} PN{2}".format(std_id, dn, pn))
            rows.append({
                "size": "DN {0} — PN {1} МПа (Ø{2}, b={3})".format(dn, fmt_num(pn), fmt_num(D), fmt_num(b_val)),
                "dn": to_unicode(dn),
                "pressure": fmt_num(pn),
                "D": fmt_num(D),
                "D1": fmt_num(D1),
                "D2": fmt_num(D2),
                "b": fmt_num(b_val),
                "h": fmt_num(h_val),
                "n": to_unicode(n_val),
                "d": fmt_num(d_hole),
                "bolt": fmt_num(bolt),
            })
        if not rows:
            raise ValueError("Empty flange blind source JSON: " + rel_json)
        csv_rel = "fittings/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "dn", "pressure", "D", "D1", "D2", "b", "h", "n", "d", "bolt"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "flange_blind",
            "csv_file": csv_rel,
            "has_length": False,
        })
    return standards_meta


def build_heads():
    standards_meta = []
    for rel_json, std_id, name in HEAD_STANDARDS:
        data = load_json(rel_json)
        rows = []
        for item in data.get("items", []):
            d_in = float(item["D_in"])
            hv = float(item["H_v"])
            h1 = float(item["h1"])
            t_def = float(item["t_default"])
            t_min = float(item.get("t_min", 4.0))
            t_max = float(item.get("t_max", 100.0))
            if d_in <= 0 or hv <= 0 or h1 <= 0 or t_def <= 0:
                raise ValueError("Invalid elliptical head row {0}: D_in={1}".format(std_id, d_in))
            rows.append({
                "size": "Dв={0} мм (Hв={1}, h₁={2})".format(fmt_num(d_in), fmt_num(hv), fmt_num(h1)),
                "D_in": fmt_num(d_in),
                "H_v": fmt_num(hv),
                "h1": fmt_num(h1),
                "t_default": fmt_num(t_def),
                "t_min": fmt_num(t_min),
                "t_max": fmt_num(t_max),
            })
        if not rows:
            raise ValueError("Empty head source JSON: " + rel_json)
        csv_rel = "vessels/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "D_in", "H_v", "h1", "t_default", "t_min", "t_max"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "elliptical_head",
            "csv_file": csv_rel,
            "has_length": False,
        })
    return standards_meta
