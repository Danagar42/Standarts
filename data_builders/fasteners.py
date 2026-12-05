# -*- coding: utf-8 -*-
"""
Генерація CSV-таблиць для розділу «Кріплення»:
болти, гвинти з внутр. шестигранником, шпильки, гайки, шайби плоскі та пружинні.
"""

from __future__ import unicode_literals

import json
import os

from data_builders import SRC, fmt_num, load_json, write_csv, write_utf8, rel_join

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

# ГОСТ 4751-73 / DIN 580: (d, d1_collar, d2_inner, d3_outer, h_total, l_shank, pitch)
_EYE_BOLT_4751_ROWS = [
    ("8", 20.0, 20.0, 36.0, 36.0, 13.0, 1.25),
    ("10", 25.0, 25.0, 45.0, 45.0, 17.0, 1.5),
    ("12", 30.0, 30.0, 54.0, 53.0, 20.5, 1.75),
    ("16", 35.0, 35.0, 63.0, 62.0, 27.0, 2.0),
    ("20", 40.0, 40.0, 72.0, 71.0, 30.0, 2.5),
    ("24", 50.0, 50.0, 90.0, 90.0, 36.0, 3.0),
    ("30", 65.0, 60.0, 108.0, 109.0, 45.0, 3.5),
    ("36", 75.0, 70.0, 126.0, 128.0, 54.0, 4.0),
    ("42", 85.0, 80.0, 144.0, 147.0, 63.0, 4.5),
    ("48", 100.0, 90.0, 166.0, 168.0, 68.0, 5.0),
    ("56", 110.0, 100.0, 184.0, 187.0, 78.0, 5.5),
    ("64", 120.0, 110.0, 206.0, 208.0, 90.0, 6.0),
]

_EYE_BOLT_DIN580_ROWS = [
    ("8", 20.0, 20.0, 36.0, 36.0, 13.0, 1.25),
    ("10", 25.0, 25.0, 45.0, 45.0, 17.0, 1.5),
    ("12", 30.0, 30.0, 54.0, 53.0, 20.5, 1.75),
    ("14", 35.0, 35.0, 63.0, 62.0, 27.0, 2.0),
    ("16", 35.0, 35.0, 63.0, 62.0, 27.0, 2.0),
    ("20", 40.0, 40.0, 72.0, 71.0, 30.0, 2.5),
    ("22", 45.0, 45.0, 81.0, 80.5, 35.0, 2.5),
    ("24", 50.0, 50.0, 90.0, 90.0, 36.0, 3.0),
    ("27", 50.0, 50.0, 90.0, 90.0, 36.0, 3.0),
    ("30", 65.0, 60.0, 108.0, 109.0, 45.0, 3.5),
    ("36", 75.0, 70.0, 126.0, 128.0, 54.0, 4.0),
    ("42", 85.0, 80.0, 144.0, 147.0, 63.0, 4.5),
    ("48", 100.0, 90.0, 166.0, 168.0, 68.0, 5.0),
    ("56", 110.0, 100.0, 184.0, 187.0, 78.0, 5.5),
    ("64", 120.0, 110.0, 206.0, 208.0, 90.0, 6.0),
]


def _make_eye_bolt_data(std_id, doc, title, rows):
    return {
        "id": std_id,
        "document": doc,
        "title": title,
        "unit": "mm",
        "sizes": {
            d: {
                "collarDiameterMm": d1,
                "ringInnerDiameterMm": d2,
                "ringOuterDiameterMm": d3,
                "totalHeightMm": h,
                "shankLengthMm": l_sh,
                "pitchMm": p,
            }
            for d, d1, d2, d3, h, l_sh, p in rows
        },
    }


EXTRA_EYE_BOLT_DATA = {
    "gost-4751-73": _make_eye_bolt_data("gost-4751-73", "ГОСТ 4751-73", "Рим-болти ковані", _EYE_BOLT_4751_ROWS),
    "din-580": _make_eye_bolt_data("din-580", "DIN 580", "Рим-болти з буртиком", _EYE_BOLT_DIN580_ROWS),
}

SCREW_STANDARDS = [
    ("screws/gost-11738-84.json", "gost-11738-84", "ГОСТ 11738-84 — Гвинти з внутр. 6-гр.", 40),
    ("screws/iso-4762.json", "iso-4762", "ISO 4762 / DIN 912 — Гвинти з внутр. 6-гр.", 40),
]

_SOCKET_CAP_ROWS = [
    ("3", 5.5, 3.0, 2.5, 1.3, 0.5),
    ("4", 7.0, 4.0, 3.0, 2.0, 0.7),
    ("5", 8.5, 5.0, 4.0, 2.5, 0.8),
    ("6", 10.0, 6.0, 5.0, 3.0, 1.0),
    ("8", 13.0, 8.0, 6.0, 4.0, 1.25),
    ("10", 16.0, 10.0, 8.0, 5.0, 1.5),
    ("12", 18.0, 12.0, 10.0, 6.0, 1.75),
    ("14", 21.0, 14.0, 12.0, 7.0, 2.0),
    ("16", 24.0, 16.0, 14.0, 8.0, 2.0),
    ("18", 27.0, 18.0, 14.0, 9.0, 2.5),
    ("20", 30.0, 20.0, 17.0, 10.0, 2.5),
    ("22", 33.0, 22.0, 17.0, 11.0, 2.5),
    ("24", 36.0, 24.0, 19.0, 12.0, 3.0),
    ("27", 40.0, 27.0, 19.0, 13.5, 3.0),
    ("30", 45.0, 30.0, 22.0, 15.5, 3.5),
    ("33", 50.0, 33.0, 24.0, 18.0, 3.5),
    ("36", 54.0, 36.0, 27.0, 19.0, 4.0),
    ("42", 63.0, 42.0, 32.0, 24.0, 4.5),
    ("48", 72.0, 48.0, 36.0, 28.0, 5.0),
]


def _make_screw_data(std_id, doc, title, rows):
    return {
        "id": std_id,
        "document": doc,
        "title": title,
        "unit": "mm",
        "sizes": {
            d: {
                "headDiameterMm": dk,
                "headHeightMm": k,
                "socketFlatsMm": s,
                "socketDepthMm": t,
                "pitchMm": p,
            }
            for d, dk, k, s, t, p in rows
        },
    }


EXTRA_SCREW_DATA = {
    "gost-11738-84": _make_screw_data(
        "gost-11738-84", "ГОСТ 11738-84",
        "Гвинти з циліндричною головкою і шестигранним заглибленням під ключ",
        [r for r in _SOCKET_CAP_ROWS if float(r[0]) <= 36.0 and r[0] != "33"]
    ),
    "iso-4762": _make_screw_data(
        "iso-4762", "ISO 4762 / DIN 912",
        "Гвинти з циліндричною головкою і внутрішнім шестигранником",
        _SOCKET_CAP_ROWS
    ),
}

STUD_STANDARDS = [
    ("studs/gost-9066-75.json", "gost-9066-75", "ГОСТ 9066-75 (Тип А) — Фланцеві шпильки", 140),
    ("studs/gost-22032-76.json", "gost-22032-76", "ГОСТ 22032-76 — Шпильки корпусні (1d)", 60),
    ("studs/gost-22034-76.json", "gost-22034-76", "ГОСТ 22034-76 — Шпильки корпусні (1,25d)", 60),
    ("studs/gost-22036-76.json", "gost-22036-76", "ГОСТ 22036-76 — Шпильки корпусні (1,6d)", 60),
    ("studs/gost-22038-76.json", "gost-22038-76", "ГОСТ 22038-76 — Шпильки корпусні (2d)", 60),
]

DEFAULT_GOST_9066_DATA = {
    "id": "gost-9066-75",
    "document": "ГОСТ 9066-75",
    "title": "Шпильки для фланцевих з'єднань за температури середовища від 0 до 650 °C (Тип А)",
    "unit": "mm",
    "sizes": {
        "10": {"pitchMm": 1.5, "defaultLengthMm": 70},
        "12": {"pitchMm": 1.75, "defaultLengthMm": 80},
        "16": {"pitchMm": 2.0, "defaultLengthMm": 100},
        "20": {"pitchMm": 2.5, "defaultLengthMm": 120},
        "22": {"pitchMm": 2.5, "defaultLengthMm": 130},
        "24": {"pitchMm": 3.0, "defaultLengthMm": 140},
        "27": {"pitchMm": 3.0, "defaultLengthMm": 160},
        "30": {"pitchMm": 3.5, "defaultLengthMm": 180},
        "36": {"pitchMm": 4.0, "defaultLengthMm": 210},
        "42": {"pitchMm": 4.5, "defaultLengthMm": 240},
        "48": {"pitchMm": 3.0, "defaultLengthMm": 280},
        "52": {"pitchMm": 3.0, "defaultLengthMm": 300},
        "56": {"pitchMm": 4.0, "defaultLengthMm": 320},
        "60": {"pitchMm": 4.0, "defaultLengthMm": 340},
        "64": {"pitchMm": 4.0, "defaultLengthMm": 360},
        "68": {"pitchMm": 4.0, "defaultLengthMm": 380},
        "72": {"pitchMm": 4.0, "defaultLengthMm": 400},
        "76": {"pitchMm": 4.0, "defaultLengthMm": 420},
        "80": {"pitchMm": 4.0, "defaultLengthMm": 450},
        "90": {"pitchMm": 4.0, "defaultLengthMm": 500},
        "100": {"pitchMm": 4.0, "defaultLengthMm": 550},
        "110": {"pitchMm": 4.0, "defaultLengthMm": 600},
        "120": {"pitchMm": 4.0, "defaultLengthMm": 650},
        "125": {"pitchMm": 4.0, "defaultLengthMm": 680},
        "140": {"pitchMm": 4.0, "defaultLengthMm": 750},
        "160": {"pitchMm": 4.0, "defaultLengthMm": 850},
    },
}

_GOST_2203X_TABLE = [
    ("4", 0.7, 4.0, 5.0, 6.5, 8.0, 25),
    ("5", 0.8, 5.0, 6.5, 8.0, 10.0, 30),
    ("6", 1.0, 6.0, 7.5, 10.0, 12.0, 35),
    ("8", 1.25, 8.0, 10.0, 14.0, 16.0, 45),
    ("10", 1.5, 10.0, 12.0, 16.0, 20.0, 50),
    ("12", 1.75, 12.0, 15.0, 20.0, 24.0, 60),
    ("14", 2.0, 14.0, 18.0, 22.0, 28.0, 65),
    ("16", 2.0, 16.0, 20.0, 25.0, 32.0, 75),
    ("18", 2.5, 18.0, 22.0, 28.0, 36.0, 80),
    ("20", 2.5, 20.0, 25.0, 32.0, 40.0, 90),
    ("22", 2.5, 22.0, 28.0, 35.0, 44.0, 100),
    ("24", 3.0, 24.0, 30.0, 38.0, 48.0, 110),
    ("27", 3.0, 27.0, 35.0, 42.0, 54.0, 120),
    ("30", 3.5, 30.0, 38.0, 48.0, 60.0, 130),
    ("36", 4.0, 36.0, 45.0, 56.0, 72.0, 150),
    ("42", 4.5, 42.0, 52.0, 68.0, 84.0, 180),
    ("48", 5.0, 48.0, 60.0, 76.0, 95.0, 200),
]


def _make_gost_2203x_data(std_id, doc, title, col_idx):
    sizes = {}
    for row in _GOST_2203X_TABLE:
        sizes[row[0]] = {"pitchMm": row[1], "b1Mm": row[col_idx], "defaultLengthMm": row[6]}
    return {"id": std_id, "document": doc, "title": title, "unit": "mm", "sizes": sizes}


EXTRA_STUD_DATA = {
    "gost-9066-75": DEFAULT_GOST_9066_DATA,
    "gost-22032-76": _make_gost_2203x_data("gost-22032-76", "ГОСТ 22032-76", "Шпильки з угвинчуваним кінцем 1d (кл. В)", 2),
    "gost-22034-76": _make_gost_2203x_data("gost-22034-76", "ГОСТ 22034-76", "Шпильки з угвинчуваним кінцем 1,25d (кл. В)", 3),
    "gost-22036-76": _make_gost_2203x_data("gost-22036-76", "ГОСТ 22036-76", "Шпильки з угвинчуваним кінцем 1,6d (кл. В)", 4),
    "gost-22038-76": _make_gost_2203x_data("gost-22038-76", "ГОСТ 22038-76", "Шпильки з угвинчуваним кінцем 2d (кл. В)", 5),
}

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
]


def _make_nut_data(std_id, doc, title, rows):
    return {
        "id": std_id,
        "document": doc,
        "title": title,
        "unit": "mm",
        "sizes": {str(d): {"acrossFlatsMm": s, "heightMm": m} for d, s, m in rows},
    }


EXTRA_NUT_DATA = {
    "gost-5916-70": _make_nut_data(
        "gost-5916-70", "ГОСТ 5916-70", "Гайки шестигранні низькі класу точності В",
        [
            ("3", 5.5, 1.8), ("4", 7.0, 2.2), ("5", 8.0, 2.7), ("6", 10.0, 3.2),
            ("8", 13.0, 4.0), ("10", 16.0, 5.0), ("12", 18.0, 6.0), ("14", 21.0, 7.0),
            ("16", 24.0, 8.0), ("18", 27.0, 9.0), ("20", 30.0, 10.0), ("22", 34.0, 11.0),
            ("24", 36.0, 12.0), ("27", 41.0, 13.5), ("30", 46.0, 15.0),
            ("36", 55.0, 18.0), ("42", 65.0, 21.0), ("48", 75.0, 24.0),
        ]
    ),
    "iso-4035": _make_nut_data(
        "iso-4035", "ISO 4035 / DIN 439 B", "Гайки шестигранні низькі з фасками",
        [
            ("3", 5.5, 1.8), ("4", 7.0, 2.2), ("5", 8.0, 2.7), ("6", 10.0, 3.2),
            ("8", 13.0, 4.0), ("10", 16.0, 5.0), ("12", 18.0, 6.0), ("14", 21.0, 7.0),
            ("16", 24.0, 8.0), ("18", 27.0, 9.0), ("20", 30.0, 10.0), ("22", 34.0, 11.0),
            ("24", 36.0, 12.0), ("27", 41.0, 13.5), ("30", 46.0, 15.0), ("33", 50.0, 16.5),
            ("36", 55.0, 18.0), ("39", 60.0, 19.5), ("42", 65.0, 21.0), ("45", 70.0, 22.5),
            ("48", 75.0, 24.0), ("52", 80.0, 26.0), ("56", 85.0, 28.0), ("64", 95.0, 32.0),
        ]
    ),
    "gost-15523-70": _make_nut_data(
        "gost-15523-70", "ГОСТ 15523-70", "Гайки шестигранні високі класу точності В",
        [
            ("3", 5.5, 3.6), ("4", 7.0, 4.8), ("5", 8.0, 6.0), ("6", 10.0, 7.2),
            ("8", 13.0, 9.6), ("10", 16.0, 12.0), ("12", 18.0, 14.0), ("14", 21.0, 17.0),
            ("16", 24.0, 19.0), ("18", 27.0, 22.0), ("20", 30.0, 24.0), ("22", 34.0, 26.0),
            ("24", 36.0, 29.0), ("27", 41.0, 32.0), ("30", 46.0, 36.0),
            ("36", 55.0, 43.0), ("42", 65.0, 50.0), ("48", 75.0, 58.0),
        ]
    ),
    "din-6330": _make_nut_data(
        "din-6330", "DIN 6330", "Гайки шестигранні високі (висота 1,5d)",
        [
            ("6", 10.0, 9.0), ("8", 13.0, 12.0), ("10", 16.0, 15.0), ("12", 18.0, 18.0),
            ("16", 24.0, 24.0), ("20", 30.0, 30.0), ("24", 36.0, 36.0),
            ("30", 46.0, 45.0), ("36", 55.0, 54.0), ("42", 65.0, 63.0), ("48", 75.0, 72.0),
        ]
    ),
}

WASHER_STANDARDS = [
    ("washers/gost-11371-78.json", "gost-11371-78-a", "ГОСТ 11371-78 (кл. А) — Плоскі нормальні", "A"),
    ("washers/gost-11371-78.json", "gost-11371-78-c", "ГОСТ 11371-78 (кл. С) — Плоскі нормальні", "C"),
    ("washers/gost-9065-75.json", "gost-9065-75", "ГОСТ 9065-75 — Фланцеві шайби", "A"),
    ("washers/gost-6958-78.json", "gost-6958-78", "ГОСТ 6958-78 — Плоскі збільшені (кл. А)", "A"),
    ("washers/iso-7093-1.json", "iso-7093-1", "ISO 7093-1 / DIN 9021 — Збільшені (3×d)", "A"),
    ("washers/iso-7089.json", "iso-7089", "ISO 7089 / DIN 125 A — Плоскі нормальні", "A"),
]


def _make_washer_data(std_id, doc, title, rows):
    return {
        "id": std_id,
        "document": doc,
        "title": title,
        "unit": "mm",
        "sizes": {
            str(d): {
                "innerDiameterByClassMm": {"A": d_in},
                "outerDiameterMm": d_out,
                "thicknessMm": t_val,
                "chamferMm": 0.0,
            }
            for d, d_in, d_out, t_val in rows
        },
    }


EXTRA_WASHER_DATA = {
    "gost-6958-78": _make_washer_data(
        "gost-6958-78", "ГОСТ 6958-78", "Шайби плоскі збільшені (кл. А)",
        [
            ("3", 3.2, 10.0, 0.8), ("4", 4.3, 12.0, 1.0), ("5", 5.3, 16.0, 1.6),
            ("6", 6.4, 18.0, 1.6), ("8", 8.4, 24.0, 2.0), ("10", 10.5, 30.0, 2.5),
            ("12", 13.0, 36.0, 3.0), ("14", 15.0, 42.0, 3.0), ("16", 17.0, 48.0, 4.0),
            ("18", 19.0, 55.0, 4.0), ("20", 21.0, 60.0, 5.0), ("22", 23.0, 65.0, 5.0),
            ("24", 25.0, 70.0, 6.0), ("27", 28.0, 80.0, 6.0), ("30", 31.0, 90.0, 6.0),
            ("36", 37.0, 100.0, 8.0), ("42", 43.0, 120.0, 8.0), ("48", 50.0, 140.0, 8.0),
        ]
    ),
    "iso-7093-1": _make_washer_data(
        "iso-7093-1", "ISO 7093-1 / DIN 9021", "Шайби плоскі збільшені (зовнішній діаметр ~3d)",
        [
            ("3", 3.2, 9.0, 0.8), ("4", 4.3, 12.0, 1.0), ("5", 5.3, 15.0, 1.2),
            ("6", 6.4, 18.0, 1.6), ("8", 8.4, 24.0, 2.0), ("10", 10.5, 30.0, 2.5),
            ("12", 13.0, 37.0, 3.0), ("14", 15.0, 44.0, 3.0), ("16", 17.0, 50.0, 3.0),
            ("18", 20.0, 56.0, 4.0), ("20", 22.0, 60.0, 4.0), ("24", 26.0, 72.0, 5.0),
            ("30", 33.0, 92.0, 6.0), ("36", 39.0, 110.0, 8.0),
        ]
    ),
    "iso-7089": _make_washer_data(
        "iso-7089", "ISO 7089 / DIN 125 A", "Шайби плоскі нормальні без фаски (форма А)",
        [
            ("3", 3.2, 7.0, 0.5), ("4", 4.3, 9.0, 0.8), ("5", 5.3, 10.0, 1.0),
            ("6", 6.4, 12.0, 1.6), ("8", 8.4, 16.0, 1.6), ("10", 10.5, 20.0, 2.0),
            ("12", 13.0, 24.0, 2.5), ("14", 15.0, 28.0, 2.5), ("16", 17.0, 30.0, 3.0),
            ("18", 19.0, 34.0, 3.0), ("20", 21.0, 37.0, 3.0), ("22", 23.0, 39.0, 3.0),
            ("24", 25.0, 44.0, 4.0), ("27", 28.0, 50.0, 4.0), ("30", 31.0, 56.0, 4.0),
            ("33", 34.0, 60.0, 5.0), ("36", 37.0, 66.0, 5.0), ("39", 40.0, 72.0, 6.0),
            ("42", 43.0, 78.0, 7.0), ("45", 46.0, 85.0, 7.0), ("48", 50.0, 92.0, 8.0),
            ("56", 58.0, 105.0, 9.0), ("64", 66.0, 115.0, 9.0),
        ]
    ),
}

SUPPLEMENT_NUT_SIZES = {
    "gost-5915-70": {
        "39": {"acrossFlatsMm": 60.0, "heightMm": 31.0},
        "45": {"acrossFlatsMm": 70.0, "heightMm": 36.0},
    },
    "gost-iso-4032-2014": {
        "39": {"acrossFlatsMm": 60.0, "heightMm": 33.4},
        "45": {"acrossFlatsMm": 70.0, "heightMm": 36.0},
    },
}

SUPPLEMENT_WASHER_SIZES = {
    "gost-11371-78-a": {
        "39": {"innerDiameterByClassMm": {"A": 40.0, "C": 42.0}, "outerDiameterMm": 72.0, "thicknessMm": 6.0, "chamferMm": 0.0},
        "45": {"innerDiameterByClassMm": {"A": 46.0, "C": 48.0}, "outerDiameterMm": 85.0, "thicknessMm": 7.0, "chamferMm": 0.0},
    },
    "gost-11371-78-c": {
        "39": {"innerDiameterByClassMm": {"A": 40.0, "C": 42.0}, "outerDiameterMm": 72.0, "thicknessMm": 6.0, "chamferMm": 0.0},
        "45": {"innerDiameterByClassMm": {"A": 46.0, "C": 48.0}, "outerDiameterMm": 85.0, "thicknessMm": 7.0, "chamferMm": 0.0},
    },
    "iso-7089": {
        "39": {"innerDiameterByClassMm": {"A": 40.0}, "outerDiameterMm": 72.0, "thicknessMm": 6.0, "chamferMm": 0.0},
        "45": {"innerDiameterByClassMm": {"A": 46.0}, "outerDiameterMm": 85.0, "thicknessMm": 7.0, "chamferMm": 0.0},
    },
}

SPRING_WASHER_STANDARDS = [
    ("washers/gost-6402-70.json", "gost-6402-70", "ГОСТ 6402-70 (Тип Н) — Пружинні (Гровера)"),
    ("washers/din-127-b.json", "din-127-b", "DIN 127 B — Пружинні (Гровера)"),
]


def _make_spring_washer_data(std_id, doc, title, rows):
    return {
        "id": std_id,
        "document": doc,
        "title": title,
        "unit": "mm",
        "sizes": {
            d: {
                "innerDiameterMm": d_in,
                "widthMm": b,
                "outerDiameterMm": round(d_in + 2.0 * b, 2),
                "thicknessMm": t_val,
                "gapMm": round(max(0.35, 0.35 * t_val), 2),
            }
            for d, d_in, b, t_val in rows
        },
    }


EXTRA_SPRING_WASHER_DATA = {
    "gost-6402-70": _make_spring_washer_data(
        "gost-6402-70", "ГОСТ 6402-70", "Шайби пружинні нормальні (Тип Н)",
        [
            ("3", 3.1, 1.0, 0.8), ("4", 4.1, 1.2, 1.0), ("5", 5.1, 1.4, 1.2),
            ("6", 6.1, 1.6, 1.4), ("8", 8.2, 2.0, 2.0), ("10", 10.2, 2.5, 2.5),
            ("12", 12.2, 3.0, 3.0), ("14", 14.2, 3.5, 3.5), ("16", 16.2, 4.0, 4.0),
            ("18", 18.2, 4.5, 4.5), ("20", 20.2, 5.0, 5.0), ("22", 22.2, 5.5, 5.5),
            ("24", 24.5, 6.0, 6.0), ("27", 27.5, 6.5, 6.5), ("30", 30.5, 7.0, 7.0),
            ("36", 36.5, 8.0, 8.0), ("42", 42.5, 9.0, 9.0), ("48", 49.0, 10.0, 10.0),
        ]
    ),
    "din-127-b": _make_spring_washer_data(
        "din-127-b", "DIN 127 B", "Шайби пружинні з плоскими торцями (форма В)",
        [
            ("3", 3.1, 1.3, 0.8), ("4", 4.1, 1.5, 0.9), ("5", 5.1, 1.8, 1.2),
            ("6", 6.1, 2.5, 1.6), ("8", 8.1, 3.0, 2.0), ("10", 10.2, 3.5, 2.2),
            ("12", 12.2, 4.0, 2.5), ("14", 14.2, 4.5, 3.0), ("16", 16.2, 5.0, 3.5),
            ("18", 18.2, 5.0, 3.5), ("20", 20.2, 6.0, 4.0), ("22", 22.5, 6.0, 4.0),
            ("24", 24.5, 7.0, 5.0), ("27", 27.5, 7.0, 5.0), ("30", 30.5, 8.0, 6.0),
            ("36", 36.5, 10.0, 6.0), ("42", 42.5, 12.0, 7.0), ("48", 49.0, 12.0, 7.0),
        ]
    ),
}

GOST_9065_CHAMFER_MM = {
    10: 0.5, 12: 0.5, 16: 0.5,
    20: 1.0, 22: 1.0, 24: 1.0,
    27: 1.6, 30: 1.6, 36: 1.6, 42: 1.6,
    48: 2.0, 52: 2.0, 56: 2.0, 60: 2.0, 64: 2.0, 68: 2.0, 72: 2.0,
    76: 3.0, 80: 3.0, 90: 3.0, 100: 3.0, 110: 3.0, 120: 3.0, 125: 3.0,
    140: 4.0, 160: 4.0,
}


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
            print("[WARN] Пропущено порожній стандарт болтів: " + std_id)
            continue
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
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            if std_id in EXTRA_EYE_BOLT_DATA:
                write_utf8(src_path, json.dumps(EXTRA_EYE_BOLT_DATA[std_id], ensure_ascii=False, indent=2) + "\n")
                print("[INFO] Автоматично створено вихідний файл рим-болтів: " + src_path)
            else:
                continue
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
            continue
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
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            if std_id in EXTRA_SCREW_DATA:
                write_utf8(src_path, json.dumps(EXTRA_SCREW_DATA[std_id], ensure_ascii=False, indent=2) + "\n")
                print("[INFO] Автоматично створено вихідний файл гвинтів: " + src_path)
            else:
                continue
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
            continue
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
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            if std_id in EXTRA_STUD_DATA:
                write_utf8(src_path, json.dumps(EXTRA_STUD_DATA[std_id], ensure_ascii=False, indent=2) + "\n")
                print("[INFO] Автоматично створено вихідний файл шпильок: " + src_path)
            else:
                continue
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
            continue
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
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            if std_id in EXTRA_NUT_DATA:
                write_utf8(src_path, json.dumps(EXTRA_NUT_DATA[std_id], ensure_ascii=False, indent=2) + "\n")
                print("[INFO] Автоматично створено вихідний файл гайок: " + src_path)
            else:
                continue
        data = load_json(rel_json)
        sizes = dict(data.get("sizes", {}))
        for sup_k, sup_v in SUPPLEMENT_NUT_SIZES.get(std_id, {}).items():
            if sup_k not in sizes:
                sizes[sup_k] = sup_v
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
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            if std_id in EXTRA_WASHER_DATA:
                write_utf8(src_path, json.dumps(EXTRA_WASHER_DATA[std_id], ensure_ascii=False, indent=2) + "\n")
                print("[INFO] Автоматично створено вихідний файл шайб: " + src_path)
            else:
                continue
        data = load_json(rel_json)
        sizes = dict(data.get("sizes", {}))
        for sup_k, sup_v in SUPPLEMENT_WASHER_SIZES.get(std_id, {}).items():
            if sup_k not in sizes:
                sizes[sup_k] = sup_v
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

            chamfer = entry.get("chamferMm")
            if chamfer is None and std_id == "gost-9065-75":
                chamfer = GOST_9065_CHAMFER_MM.get(int(round(float(d_key))), 0.0)
            chamfer_f = float(chamfer) if chamfer is not None else 0.0

            rows.append({
                "size": "M" + fmt_num(d_key),
                "d_in": fmt_num(d_in),
                "d_out": fmt_num(d_out),
                "t": fmt_num(t_val),
                "chamfer": fmt_num(chamfer_f),
            })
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
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            if std_id in EXTRA_SPRING_WASHER_DATA:
                write_utf8(src_path, json.dumps(EXTRA_SPRING_WASHER_DATA[std_id], ensure_ascii=False, indent=2) + "\n")
                print("[INFO] Автоматично створено вихідний файл пружинних шайб: " + src_path)
            else:
                continue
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
            continue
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