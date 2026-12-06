# -*- coding: utf-8 -*-
"""
Генерація CSV-таблиць для пакету обладнання українських АЕС (v0.18.0):
- Фланці високого тиску під лінзові прокладки (ГОСТ 9399-81, ГОСТ 22790-89)
- Енергетичні шпильки з проточкою та осьовим отвором (ГОСТ 9066-75 Б/В/ГД, ГОСТ 20700-75, ОСТ 26-2040-96)
- Сейсмостійкі анкери (Hilti HST3, HDA, HIT-RE 500 + HAS-U)
- Приварні штуцери відгалужень (ОСТ 24.125.11-89, ОСТ 34-10-761-97)
- Плоскі приварні заглушки (ОСТ 34-10-758-97, ОСТ 34-10-759-97 з ребрами)
- Опорні/закладні плити з отворами, стійкові опори ОСТ 26-2092-93, спідниці ОСТ 26-291-94
- Штуцери посудин у зборі (ОСТ 26-2001) та люки-лази (ОСТ 26-2003-83)
"""

from __future__ import unicode_literals

import json
import math

from data_builders import to_unicode, fmt_num, load_json, write_csv


def build_hp_flanges():
    """Генерує CSV для фланців високого тиску ГОСТ 9399-81 та ГОСТ 22790-89."""
    headers = [
        "size", "pipe_label", "pipe_od", "dn", "pressure", "series", "pipe",
        "D", "D1", "b", "bore", "n", "d", "bolt", "Dm", "Dn", "h4", "faces_json",
    ]
    specs = [
        ("flanges/gost-9399-81.json", "gost-9399-81",
         "ГОСТ 9399-81 — Фланці приварні під лінзові прокладки (PN 20–100 МПа)", "weld_neck"),
        ("flanges/gost-22790-89.json", "gost-22790-89",
         "ГОСТ 22790-89 — Фланці високого тиску (PN 20–64 МПа)", "weld_neck"),
    ]
    standards_meta = []
    for rel_json, std_id, name, fl_type in specs:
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
            dm_v = float(it["Dm"])
            dn_v = float(it["Dn"])
            h4_v = float(it["h4"])
            faces = it.get("faces", {})
            tag = "{0} DN{1} PN{2}".format(std_id, dn, fmt_num(pn))
            if not (bore < dn_v <= dm_v < D1 - d_h and D1 + d_h < D and h4_v > b_v and n_v >= 4 and 0 < bolt < d_h):
                raise ValueError("Invalid HP flange geometry: " + tag)
            if "6" not in faces or "1" not in faces:
                raise ValueError("Missing face 1/6 in HP flange: " + tag)
            f6 = faces["6"]
            d7 = float(f6.get("D7", 0.0))
            d2 = float(f6.get("D2", 0.0))
            h_f = float(f6.get("h", 0.0))
            z_cone = h_f - 0.5 * (d7 - bore) * math.tan(math.radians(20.5))
            if not (bore < d7 < d2 < D1 - d_h and z_cone > -b_v + 1.5):
                raise ValueError("Invalid lens face 6 in HP flange: " + tag)

            faces_str = json.dumps(faces, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
            csv_rows.append({
                "size": "DN{0}_PN{1}".format(dn, fmt_num(pn)),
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
                "Dm": fmt_num(dm_v),
                "Dn": fmt_num(dn_v),
                "h4": fmt_num(h4_v),
                "faces_json": faces_str,
            })
        if not csv_rows:
            raise ValueError("Empty HP flange JSON: " + rel_json)
        csv_rel = "flanges/{0}.csv".format(std_id)
        write_csv(csv_rel, headers, csv_rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "flange",
            "flange_type": fl_type, "csv_file": csv_rel, "has_length": False,
        })
    return standards_meta


def build_power_studs(pitch_map):
    """Генерує CSV для енергетичних шпильок ГОСТ 9066-75 Б/В/ГД, ГОСТ 20700-75 та ОСТ 26-2040-96."""
    headers = ["size", "d", "pitch", "d_eff", "d_waist", "d_hole", "b_thr", "def_len", "stud_kind"]
    specs = [
        ("studs/gost-9066-75-b.json", "gost-9066-75-b",
         "ГОСТ 9066-75 (Тип Б) — Шпильки з осьовим отвором", 210),
        ("studs/gost-9066-75-v.json", "gost-9066-75-v",
         "ГОСТ 9066-75 (Тип В) — Шпильки з проточкою тіла (>300 °C)", 140),
        ("studs/gost-9066-75-gd.json", "gost-9066-75-gd",
         "ГОСТ 9066-75 (Типи Г/Д) — Шпильки з проточкою і отвором", 210),
        ("studs/gost-20700-75.json", "gost-20700-75",
         "ГОСТ 20700-75 — Шпильки енергообладнання (t > 300 °C)", 140),
        ("studs/ost-26-2040-96.json", "ost-26-2040-96",
         "ОСТ 26-2040-96 — Шпильки високого тиску (PN 10–100)", 140),
    ]
    standards_meta = []
    for rel_json, std_id, name, def_l in specs:
        data = load_json(rel_json)
        rows = []
        for it in data.get("items", []):
            d = float(it["d"])
            p = float(it.get("pitch") or pitch_map.get(fmt_num(d), 2.5))
            d_w = float(it["d_waist"])
            d_h = float(it["d_hole"])
            b_thr = float(it["b_thr"])
            dl = float(it["def_len"])
            if d <= 0 or d_w <= 0 or d_w > d or d_h < 0 or (d_h > 0 and d_h >= d_w - 2.0) or dl <= 2.0 * b_thr:
                raise ValueError("Invalid power stud row {0} M{1}".format(std_id, d))
            rows.append({
                "size": "M" + fmt_num(d),
                "d": fmt_num(d),
                "pitch": fmt_num(p),
                "d_eff": fmt_num(round(d - 0.9382 * p, 2)),
                "d_waist": fmt_num(d_w),
                "d_hole": fmt_num(d_h),
                "b_thr": fmt_num(b_thr),
                "def_len": fmt_num(dl),
                "stud_kind": to_unicode(it["stud_kind"]),
            })
        if not rows:
            raise ValueError("Empty power stud JSON: " + rel_json)
        csv_rel = "studs/{0}.csv".format(std_id)
        write_csv(csv_rel, headers, rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "power_stud",
            "csv_file": csv_rel, "has_length": True, "default_length": def_l,
        })
    return standards_meta


def build_seismic_anchors(pitch_map):
    """Генерує CSV для сейсмостійких анкерів Hilti HST3, HDA та HIT-RE 500."""
    headers = [
        "size", "d", "pitch", "d_eff", "d_drill", "h_ef", "t_fix",
        "d_cone", "l_sleeve", "nut_s", "nut_m", "wash_dout", "wash_t",
        "def_len", "anchor_kind",
    ]
    specs = [
        ("bolts/hilti-hst3.json", "hilti-hst3",
         "Hilti HST3 (ETA C1/C2) — Анкери розпірні сейсмостійкі", 115),
        ("bolts/hilti-hda.json", "hilti-hda",
         "Hilti HDA — Анкери підрізні для динамічних і сейсмічних навантажень", 180),
        ("bolts/hilti-hit-re500.json", "hilti-hit-re500",
         "Hilti HIT-RE 500 + HAS-U — Анкери хімічні сейсмостійкі", 185),
    ]
    standards_meta = []
    for rel_json, std_id, name, def_l in specs:
        data = load_json(rel_json)
        rows = []
        for it in data.get("items", []):
            d = float(it["d"])
            p = float(it.get("pitch") or pitch_map.get(fmt_num(d), 2.0))
            h_ef = float(it["h_ef"])
            t_fix = float(it["t_fix"])
            dl = float(it["def_len"])
            if d <= 0 or h_ef <= 2.0 * d or dl <= h_ef:
                raise ValueError("Invalid seismic anchor {0} M{1}".format(std_id, d))
            rows.append({
                "size": "M" + fmt_num(d),
                "d": fmt_num(d),
                "pitch": fmt_num(p),
                "d_eff": fmt_num(round(d - 0.9382 * p, 2)),
                "d_drill": fmt_num(it["d_drill"]),
                "h_ef": fmt_num(h_ef),
                "t_fix": fmt_num(t_fix),
                "d_cone": fmt_num(it["d_cone"]),
                "l_sleeve": fmt_num(it["l_sleeve"]),
                "nut_s": fmt_num(it["nut_s"]),
                "nut_m": fmt_num(it["nut_m"]),
                "wash_dout": fmt_num(it["wash_dout"]),
                "wash_t": fmt_num(it["wash_t"]),
                "def_len": fmt_num(dl),
                "anchor_kind": to_unicode(it["anchor_kind"]),
            })
        if not rows:
            raise ValueError("Empty seismic anchor JSON: " + rel_json)
        csv_rel = "bolts/{0}.csv".format(std_id)
        write_csv(csv_rel, headers, rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "seismic_anchor",
            "csv_file": csv_rel, "has_length": True, "default_length": def_l,
        })
    return standards_meta


def build_npp_branch_nozzles():
    """Генерує CSV для приварних штуцерів відгалужень ОСТ 24.125.11 та ОСТ 34-10-761."""
    headers = ["size", "dn_branch", "dn_run", "D_branch", "t_branch", "D_base", "D_run", "h_collar", "def_len"]
    specs = [
        ("fittings/ost-24-125-11.json", "ost-24-125-11",
         "ОСТ 24.125.11-89 — Штуцери приварні АЕС (08Х18Н10Т)", 135),
        ("fittings/ost-34-10-761.json", "ost-34-10-761",
         "ОСТ 34-10-761-97 — Штуцери приварні ТЕС/АЕС", 170),
    ]
    standards_meta = []
    for rel_json, std_id, name, def_l in specs:
        data = load_json(rel_json)
        rows = []
        for it in data.get("items", []):
            db = float(it["D_branch"])
            tb = float(it["t_branch"])
            dbase = float(it["D_base"])
            drun = float(it["D_run"])
            hcol = float(it["h_collar"])
            dl = float(it["def_len"])
            if db <= 2.0 * tb + 1.0 or dbase <= db or drun <= db or dl <= hcol + 10.0:
                raise ValueError("Invalid branch nozzle row in {0}: DN{1}".format(std_id, it["dn_branch"]))
            rows.append({
                "size": "DN{0} → Ø{1} (магістраль DN{2})".format(it["dn_branch"], fmt_num(db), it["dn_run"]),
                "dn_branch": to_unicode(it["dn_branch"]),
                "dn_run": to_unicode(it["dn_run"]),
                "D_branch": fmt_num(db),
                "t_branch": fmt_num(tb),
                "D_base": fmt_num(dbase),
                "D_run": fmt_num(drun),
                "h_collar": fmt_num(hcol),
                "def_len": fmt_num(dl),
            })
        if not rows:
            raise ValueError("Empty branch nozzle JSON: " + rel_json)
        csv_rel = "fittings/{0}.csv".format(std_id)
        write_csv(csv_rel, headers, rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "branch_nozzle",
            "csv_file": csv_rel, "has_length": True, "default_length": def_l,
        })
    return standards_meta


def build_npp_flat_caps():
    """Генерує CSV для плоских приварних заглушок ОСТ 34-10-758 та ОСТ 34-10-759."""
    headers = ["size", "dn", "D", "s", "d_lip", "h_lip", "n_ribs", "h_rib", "s_rib"]
    specs = [
        ("fittings/ost-34-10-758.json", "ost-34-10-758",
         "ОСТ 34-10-758-97 — Заглушки плоскі приварні ТЕС/АЕС"),
        ("fittings/ost-34-10-759.json", "ost-34-10-759",
         "ОСТ 34-10-759-97 — Заглушки плоскі приварні з ребрами ТЕС/АЕС"),
    ]
    standards_meta = []
    for rel_json, std_id, name in specs:
        data = load_json(rel_json)
        rows = []
        for it in data.get("items", []):
            D = float(it["D"])
            s = float(it["s"])
            d_lip = float(it["d_lip"])
            h_lip = float(it["h_lip"])
            n_ribs = int(it["n_ribs"])
            h_rib = float(it["h_rib"])
            s_rib = float(it["s_rib"])
            if D <= 0 or s <= 0 or not (0.0 < d_lip < D - 1.0):
                raise ValueError("Invalid flat cap row in {0}: DN{1}".format(std_id, it["dn"]))
            if n_ribs > 0 and (h_rib <= 0 or s_rib <= 0):
                raise ValueError("Invalid ribbed flat cap ribs in {0}: DN{1}".format(std_id, it["dn"]))
            rows.append({
                "size": "Ø{0} мм (DN {1})".format(fmt_num(D), it["dn"]),
                "dn": to_unicode(it["dn"]),
                "D": fmt_num(D),
                "s": fmt_num(s),
                "d_lip": fmt_num(d_lip),
                "h_lip": fmt_num(h_lip),
                "n_ribs": to_unicode(n_ribs),
                "h_rib": fmt_num(h_rib),
                "s_rib": fmt_num(s_rib),
            })
        if not rows:
            raise ValueError("Empty flat cap JSON: " + rel_json)
        csv_rel = "fittings/{0}.csv".format(std_id)
        write_csv(csv_rel, headers, rows)
        standards_meta.append({
            "id": std_id, "name": name, "builder": "ribbed_flat_cap",
            "csv_file": csv_rel, "has_length": False,
        })
    return standards_meta


def build_npp_anchor_plates():
    """Генерує CSV для анкерних та закладних опорних плит."""
    data = load_json("equipment/npp-anchor-plates.json")
    headers = ["size", "B", "L", "t_default", "t_min", "t_max", "a_x", "a_y", "d_hole", "s_rib", "h_rib", "d_stud", "l_stud"]
    rows = []
    for it in data.get("items", []):
        B = float(it["B"])
        L = float(it["L"])
        ax = float(it["a_x"])
        ay = float(it["a_y"])
        dh = float(it["d_hole"])
        if not (0 < ax < B - dh and 0 < ay < L - dh):
            raise ValueError("Invalid anchor plate hole pitch: {0}x{1}".format(B, L))
        rows.append({
            "size": "{0}×{1}×{2} мм (Ø{3})".format(fmt_num(B), fmt_num(L), fmt_num(it["t_default"]), fmt_num(dh)),
            "B": fmt_num(B),
            "L": fmt_num(L),
            "t_default": fmt_num(it["t_default"]),
            "t_min": fmt_num(it["t_min"]),
            "t_max": fmt_num(it["t_max"]),
            "a_x": fmt_num(ax),
            "a_y": fmt_num(ay),
            "d_hole": fmt_num(dh),
            "s_rib": fmt_num(it["s_rib"]),
            "h_rib": fmt_num(it["h_rib"]),
            "d_stud": fmt_num(it["d_stud"]),
            "l_stud": fmt_num(it["l_stud"]),
        })
    if not rows:
        raise ValueError("Empty anchor plates JSON")
    csv_rel = "equipment/npp-anchor-plates.csv"
    write_csv(csv_rel, headers, rows)
    return [{
        "id": "npp-anchor-plates",
        "name": "Серія 1.400-15 / АЕС — Плити анкерні та закладні опорні",
        "builder": "anchor_plate",
        "csv_file": csv_rel,
        "has_length": False,
    }]


def build_npp_vessel_supports():
    """Генерує CSV для стійкових опор ОСТ 26-2092-93 та циліндричних спідниць ОСТ 26-291-94."""
    standards_meta = []

    data = load_json("equipment/ost-26-2092-93.json")
    rows = []
    for it in data.get("items", []):
        dp = float(it["D_pipe"])
        sp = float(it["s_pipe"])
        bb = float(it["B_base"])
        if dp <= 2.0 * sp or bb <= dp + 2.0 * float(it["d_bolt"]):
            raise ValueError("Invalid tubular leg row: Q={0}".format(it["load_kn"]))
        rows.append({
            "size": "Q={0} кН (Ø{1}×{2}, B={3})".format(fmt_num(it["load_kn"]), fmt_num(dp), fmt_num(sp), fmt_num(bb)),
            "load_kn": fmt_num(it["load_kn"]),
            "D_pipe": fmt_num(dp),
            "s_pipe": fmt_num(sp),
            "B_base": fmt_num(bb),
            "s_base": fmt_num(it["s_base"]),
            "d_bolt": fmt_num(it["d_bolt"]),
            "s_rib": fmt_num(it["s_rib"]),
            "h_rib": fmt_num(it["h_rib"]),
            "D_pad": fmt_num(it["D_pad"]),
            "s_pad": fmt_num(it["s_pad"]),
            "def_len": fmt_num(it["def_len"]),
        })
    write_csv("equipment/ost-26-2092-93.csv",
              ["size", "load_kn", "D_pipe", "s_pipe", "B_base", "s_base", "d_bolt", "s_rib", "h_rib", "D_pad", "s_pad", "def_len"],
              rows)
    standards_meta.append({
        "id": "ost-26-2092-93",
        "name": "ОСТ 26-2092-93 — Опори стійкові трубчасті вертикальних апаратів",
        "builder": "tubular_leg_support",
        "csv_file": "equipment/ost-26-2092-93.csv",
        "has_length": True,
        "default_length": 700,
    })

    data = load_json("equipment/ost-26-291-94.json")
    rows = []
    for it in data.get("items", []):
        dv = float(it["D_vessel"])
        dro = float(it["D_ring_out"])
        dri = float(it["D_ring_in"])
        dbc = float(it["D_bc"])
        db = float(it["d_bolt"])
        if not (dri < dv < dbc < dro and dbc - dv > db):
            raise ValueError("Invalid skirt support row: D={0}".format(dv))
        rows.append({
            "size": "D={0} мм ({1}×Ø{2})".format(fmt_num(dv), it["n_bolts"], fmt_num(db)),
            "D_vessel": fmt_num(dv),
            "t_default": fmt_num(it["t_default"]),
            "t_min": fmt_num(it["t_min"]),
            "t_max": fmt_num(it["t_max"]),
            "D_ring_out": fmt_num(dro),
            "D_ring_in": fmt_num(dri),
            "s_ring": fmt_num(it["s_ring"]),
            "D_bc": fmt_num(dbc),
            "n_bolts": to_unicode(it["n_bolts"]),
            "d_bolt": fmt_num(db),
            "h_chair": fmt_num(it["h_chair"]),
            "s_gusset": fmt_num(it["s_gusset"]),
            "d_manhole": fmt_num(it["d_manhole"]),
            "def_len": fmt_num(it["def_len"]),
        })
    write_csv("equipment/ost-26-291-94.csv",
              ["size", "D_vessel", "t_default", "t_min", "t_max", "D_ring_out", "D_ring_in", "s_ring",
               "D_bc", "n_bolts", "d_bolt", "h_chair", "s_gusset", "d_manhole", "def_len"],
              rows)
    standards_meta.append({
        "id": "ost-26-291-94",
        "name": "ОСТ 26-291-94 — Опори циліндричні (спідниці) вертикальних апаратів",
        "builder": "skirt_support",
        "csv_file": "equipment/ost-26-291-94.csv",
        "has_length": True,
        "default_length": 1400,
    })

    return standards_meta


def build_npp_nozzles_and_manways():
    """Генерує CSV для штуцерів посудин у зборі (ОСТ 26-2001) та люків-лазів (ОСТ 26-2003-83)."""
    standards_meta = []

    data = load_json("equipment/ost-26-2001-nozzles.json")
    rows = []
    for it in data.get("items", []):
        dp = float(it["D_pipe"])
        sp = float(it["s_pipe"])
        dfl = float(it["D_fl"])
        d1 = float(it["D1"])
        dh = float(it["d_hole"])
        if not (dp - 2.0 * sp > 5.0 and dp < d1 - dh and d1 + dh < dfl):
            raise ValueError("Invalid nozzle assembly row: DN{0}".format(it["dn"]))
        rows.append({
            "size": "DN {0} (Ø{1}×{2}, PN {3})".format(it["dn"], fmt_num(dp), fmt_num(sp), fmt_num(it["pn"])),
            "dn": to_unicode(it["dn"]),
            "pn": fmt_num(it["pn"]),
            "D_pipe": fmt_num(dp),
            "s_pipe": fmt_num(sp),
            "D_fl": fmt_num(dfl),
            "D1": fmt_num(d1),
            "b_fl": fmt_num(it["b_fl"]),
            "n_bolts": to_unicode(it["n_bolts"]),
            "d_hole": fmt_num(dh),
            "D_pad": fmt_num(it["D_pad"]),
            "s_pad": fmt_num(it["s_pad"]),
            "b_blind": fmt_num(it["b_blind"]),
            "def_len": fmt_num(it["def_len"]),
        })
    write_csv("equipment/ost-26-2001-nozzles.csv",
              ["size", "dn", "pn", "D_pipe", "s_pipe", "D_fl", "D1", "b_fl",
               "n_bolts", "d_hole", "D_pad", "s_pad", "b_blind", "def_len"],
              rows)
    standards_meta.append({
        "id": "ost-26-2001-nozzles",
        "name": "ОСТ 26-2001..2013 — Штуцери посудин у зборі (з фланцем і заглушкою)",
        "builder": "vessel_nozzle_assembly",
        "csv_file": "equipment/ost-26-2001-nozzles.csv",
        "has_length": True,
        "default_length": 240,
    })

    data = load_json("equipment/ost-26-2003-83.json")
    rows = []
    for it in data.get("items", []):
        dnk = float(it["D_neck"])
        snk = float(it["s_neck"])
        dfl = float(it["D_fl"])
        d1 = float(it["D1"])
        dh = float(it["d_hole"])
        if not (dnk - 2.0 * snk > 20.0 and dnk < d1 - dh and d1 + dh < dfl):
            raise ValueError("Invalid manway row: DN{0}".format(it["dn"]))
        rows.append({
            "size": "DN {0} (Ø{1}×{2}, PN {3})".format(it["dn"], fmt_num(dnk), fmt_num(snk), fmt_num(it["pn"])),
            "dn": to_unicode(it["dn"]),
            "pn": fmt_num(it["pn"]),
            "D_neck": fmt_num(dnk),
            "s_neck": fmt_num(snk),
            "D_fl": fmt_num(dfl),
            "D1": fmt_num(d1),
            "b_fl": fmt_num(it["b_fl"]),
            "n_bolts": to_unicode(it["n_bolts"]),
            "d_hole": fmt_num(dh),
            "s_cover": fmt_num(it["s_cover"]),
            "h_ellip": fmt_num(it["h_ellip"]),
            "D_pad": fmt_num(it["D_pad"]),
            "s_pad": fmt_num(it["s_pad"]),
            "t_gasket": fmt_num(it["t_gasket"]),
            "def_len": fmt_num(it["def_len"]),
        })
    write_csv("equipment/ost-26-2003-83.csv",
              ["size", "dn", "pn", "D_neck", "s_neck", "D_fl", "D1", "b_fl",
               "n_bolts", "d_hole", "s_cover", "h_ellip", "D_pad", "s_pad", "t_gasket", "def_len"],
              rows)
    standards_meta.append({
        "id": "ost-26-2003-83",
        "name": "ОСТ 26-2003-83 — Люки-лази круглі для посудин та апаратів",
        "builder": "vessel_manway",
        "csv_file": "equipment/ost-26-2003-83.csv",
        "has_length": True,
        "default_length": 340,
    })

    return standards_meta
