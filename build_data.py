#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generates SpaceClaim-ready `data/catalog.json` and `data/**/*.csv`
from the digitized JSON standards in `source_standards/`.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "source_standards"
OUT = ROOT / "data"

BOLT_STANDARDS = [
    ("7798", "gost-7798-70", "ГОСТ 7798-70 — Болти з шестигранною головкою (кл. В)"),
    ("7805", "gost-7805-70", "ГОСТ 7805-70 — Болти з шестигранною головкою (кл. А)"),
    ("10602", "gost-10602-94", "ГОСТ 10602-94 — Болти з шестигранною головкою (> М48)"),
    ("4014", "gost-iso-4014-2013", "ГОСТ ISO 4014-2013 — Болти з неповною різьбою"),
    ("4017", "gost-iso-4017-2013", "ГОСТ ISO 4017-2013 — Болти з повною різьбою"),
]

NUT_STANDARDS = [
    ("nuts/gost-5915-70.json", "gost-5915-70", "ГОСТ 5915-70 — Гайки шестигранні (кл. В)", "standard"),
    ("nuts/gost-5927-70.json", "gost-5927-70", "ГОСТ 5927-70 — Гайки шестигранні (кл. А)", "standard"),
    ("nuts/gost-10605-94.json", "gost-10605-94", "ГОСТ 10605-94 — Гайки шестигранні (> М48)", "standard"),
    ("nuts/gost-iso-4032-2014.json", "gost-iso-4032-2014", "ГОСТ ISO 4032-2014 — Гайки шестигранні (тип 1)", "standard"),
    ("nuts/gost-9064-75.json", "gost-9064-75-type-a", "ГОСТ 9064-75 (Тип А) — Гайки для фланцевих з'єднань", "flange_type_a"),
]

WASHER_STANDARDS = [
    ("washers/gost-11371-78.json", "gost-11371-78-a", "ГОСТ 11371-78 (кл. А) — Шайби плоскі", "A"),
    ("washers/gost-11371-78.json", "gost-11371-78-c", "ГОСТ 11371-78 (кл. С) — Шайби плоскі", "C"),
    ("washers/gost-9065-75.json", "gost-9065-75", "ГОСТ 9065-75 — Шайби для фланцевих з'єднань", "A"),
]


def fmt_num(val):
    f = float(val)
    if abs(f - round(f)) < 1e-9:
        return str(int(round(f)))
    return f"{f:.6f}".rstrip("0").rstrip(".")


def load_json(rel_path):
    return json.loads((SRC / rel_path).read_text(encoding="utf-8"))


def write_csv(rel_path, headers, rows):
    target = OUT / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [";".join(headers)]
    for row in rows:
        lines.append(";".join(str(row[h]) for h in headers))
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_pitch_map():
    data = load_json("threads/gost-24705-2004.json")
    pitches = {}
    for k, entry in data.get("sizes", {}).items():
        coarse = entry.get("coarsePitchMm")
        if coarse is not None:
            pitches[fmt_num(k)] = float(coarse)
    return pitches


def build_bolts():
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
                raise ValueError(f"Invalid bolt row {std_id} M{d_key}: d={d}, s={s}, k={k}")
            rows.append({
                "size": f"M{fmt_num(d)}",
                "d": fmt_num(d),
                "s": fmt_num(s),
                "k": fmt_num(k),
            })
        if not rows:
            continue
        csv_rel = f"bolts/{std_id}.csv"
        write_csv(csv_rel, ["size", "d", "s", "k"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "hex_bolt",
            "csv_file": csv_rel,
            "has_length": True,
            "default_length": 80,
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
                raise ValueError(f"Invalid nut row {std_id} M{d_key}: d={d}, s={s}, m={m}")
            pitch = pitch_map.get(fmt_num(d))
            rows.append({
                "size": f"M{fmt_num(d)}",
                "d": fmt_num(d),
                "s": fmt_num(s),
                "m": fmt_num(m),
                "pitch": fmt_num(pitch) if pitch is not None else "",
            })
        csv_rel = f"nuts/{std_id}.csv"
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
                raise ValueError(f"Invalid washer row {std_id} M{d_key}: d_in={d_in}, d_out={d_out}, t={t_val}")
            rows.append({
                "size": f"M{fmt_num(d_key)}",
                "d_in": fmt_num(d_in),
                "d_out": fmt_num(d_out),
                "t": fmt_num(t_val),
            })
        csv_rel = f"washers/{std_id}.csv"
        write_csv(csv_rel, ["size", "d_in", "d_out", "t"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "flat_washer",
            "csv_file": csv_rel,
            "has_length": False,
        })
    return standards_meta


def main():
    pitch_map = load_pitch_map()
    catalog = {
        "categories": [
            {"category": "Болти", "standards": build_bolts()},
            {"category": "Гайки", "standards": build_nuts(pitch_map)},
            {"category": "Шайби", "standards": build_washers()},
        ]
    }
    OUT.mkdir(parents=True, exist_ok=True)
    cat_path = OUT / "catalog.json"
    cat_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    total_stds = sum(len(c["standards"]) for c in catalog["categories"])
    for c in catalog["categories"]:
        for s in c["standards"]:
            csv_path = OUT / s["csv_file"]
            if not csv_path.is_file() or csv_path.stat().st_size == 0:
                raise FileNotFoundError(f"Missing or empty CSV: {csv_path}")
            lines = [ln for ln in csv_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if len(lines) < 2:
                raise ValueError(f"CSV has no data rows: {csv_path}")
    print(f"Generated {total_stds} standards in {OUT}")


if __name__ == "__main__":
    main()
