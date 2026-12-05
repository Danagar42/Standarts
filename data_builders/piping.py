# -*- coding: utf-8 -*-
"""
Генерація CSV-таблиць для розділу «Трубопроводи та фланці»:
фланці (ГОСТ 12820/12821), труби (ГОСТ 8732/10704/EN 10220),
відводи (ГОСТ 17375), переходи (ГОСТ 17378) та трійники (ГОСТ 17376).
"""

from __future__ import unicode_literals

import json
import os

from data_builders import SRC, to_unicode, fmt_num, load_json, write_csv, write_utf8, rel_join
from data_builders.piping_extra import (
    EXTRA_ELBOW_2D_STANDARDS,
    EXTRA_ELBOW_2D_DATA,
    EXTRA_BLIND_EN_STANDARDS,
    EXTRA_BLIND_EN_DATA,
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
]

TEE_STANDARDS = [
    ("fittings/gost-17376-2001-2.json", "gost-17376-2001-2", "ГОСТ 17376-2001 (Вик. 2) — Трійники приварні"),
    ("fittings/gost-17376-2001-1.json", "gost-17376-2001-1", "ГОСТ 17376-2001 (Вик. 1 / EN 10253)"),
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

# ГОСТ 17379-2001 Таблиця 2 (Вик. 2): (dn, D, K, t_default, t_min, t_max)
_CAP_17379_2_ROWS = [
    (25, 32.0, 25.0, 3.0, 2.0, 4.0),
    (32, 38.0, 25.0, 3.0, 2.0, 4.0),
    (40, 45.0, 25.0, 3.5, 2.5, 5.0),
    (50, 57.0, 35.0, 3.5, 2.5, 6.0),
    (65, 76.0, 45.0, 4.0, 3.0, 8.0),
    (80, 89.0, 50.0, 4.0, 3.0, 8.0),
    (100, 108.0, 55.0, 4.5, 3.5, 10.0),
    (100, 114.0, 60.0, 5.0, 3.5, 10.0),
    (125, 133.0, 70.0, 5.0, 4.0, 12.0),
    (150, 159.0, 80.0, 6.0, 4.5, 14.0),
    (200, 219.0, 110.0, 8.0, 6.0, 18.0),
    (250, 273.0, 140.0, 8.0, 7.0, 20.0),
    (300, 325.0, 160.0, 10.0, 8.0, 24.0),
    (350, 377.0, 190.0, 10.0, 9.0, 26.0),
    (400, 426.0, 210.0, 10.0, 9.0, 28.0),
    (500, 530.0, 260.0, 12.0, 10.0, 32.0),
]

# ГОСТ 17379-2001 Таблиця 1 (Вик. 1 / EN 10253): (dn, D, K, t_default, t_min, t_max)
_CAP_17379_1_ROWS = [
    (15, 21.3, 25.0, 2.0, 2.0, 4.0),
    (20, 26.9, 25.0, 2.3, 2.0, 4.0),
    (25, 33.7, 38.0, 2.6, 2.3, 4.5),
    (32, 42.4, 38.0, 2.6, 2.6, 5.0),
    (40, 48.3, 38.0, 2.6, 2.6, 5.0),
    (50, 60.3, 38.0, 2.9, 2.9, 5.6),
    (65, 76.1, 38.0, 2.9, 2.9, 7.1),
    (80, 88.9, 51.0, 3.2, 3.2, 8.0),
    (100, 114.3, 64.0, 3.6, 3.6, 8.8),
    (125, 139.7, 76.0, 4.0, 4.0, 10.0),
    (150, 168.3, 89.0, 4.5, 4.5, 11.0),
    (200, 219.1, 102.0, 6.3, 6.3, 12.5),
    (250, 273.0, 127.0, 6.3, 6.3, 12.5),
    (300, 323.9, 152.0, 7.1, 7.1, 12.5),
    (350, 355.6, 165.0, 8.0, 8.0, 14.2),
    (400, 406.4, 178.0, 8.8, 8.8, 16.0),
    (500, 508.0, 229.0, 11.0, 11.0, 17.5),
]

# АТК 24.200.02-90 Вик. 1 (з'єднувальний виступ за ГОСТ 12815-80):
# (dn, pn_mpa, D, D1, D2, b, h, n, d_hole, bolt)
_BLIND_ATK_ROWS = [
    (15, 1.6, 95.0, 65.0, 45.0, 12.0, 2.0, 4, 14.0, 12.0),
    (20, 1.6, 105.0, 75.0, 58.0, 14.0, 2.0, 4, 14.0, 12.0),
    (25, 1.6, 115.0, 85.0, 68.0, 14.0, 2.0, 4, 14.0, 12.0),
    (32, 1.6, 135.0, 100.0, 78.0, 16.0, 2.0, 4, 18.0, 16.0),
    (40, 1.6, 145.0, 110.0, 88.0, 16.0, 3.0, 4, 18.0, 16.0),
    (50, 1.6, 160.0, 125.0, 102.0, 16.0, 3.0, 4, 18.0, 16.0),
    (50, 4.0, 160.0, 125.0, 102.0, 20.0, 3.0, 4, 18.0, 16.0),
    (65, 1.6, 180.0, 145.0, 122.0, 18.0, 3.0, 4, 18.0, 16.0),
    (65, 4.0, 180.0, 145.0, 122.0, 22.0, 3.0, 8, 18.0, 16.0),
    (80, 1.6, 195.0, 160.0, 138.0, 18.0, 3.0, 4, 18.0, 16.0),
    (80, 4.0, 195.0, 160.0, 138.0, 24.0, 3.0, 8, 18.0, 16.0),
    (100, 1.6, 215.0, 180.0, 158.0, 20.0, 3.0, 8, 18.0, 16.0),
    (100, 4.0, 230.0, 190.0, 158.0, 26.0, 3.0, 8, 22.0, 20.0),
    (125, 1.6, 245.0, 210.0, 188.0, 22.0, 3.0, 8, 18.0, 16.0),
    (125, 4.0, 270.0, 220.0, 188.0, 30.0, 3.0, 8, 26.0, 24.0),
    (150, 1.6, 280.0, 240.0, 212.0, 24.0, 3.0, 8, 22.0, 20.0),
    (150, 4.0, 300.0, 250.0, 212.0, 34.0, 3.0, 8, 26.0, 24.0),
    (200, 1.6, 335.0, 295.0, 268.0, 26.0, 3.0, 12, 22.0, 20.0),
    (200, 4.0, 375.0, 320.0, 260.0, 38.0, 3.0, 12, 30.0, 27.0),
    (250, 1.6, 405.0, 355.0, 320.0, 30.0, 3.0, 12, 26.0, 24.0),
    (250, 4.0, 450.0, 385.0, 312.0, 46.0, 3.0, 12, 33.0, 30.0),
    (300, 1.6, 460.0, 410.0, 378.0, 34.0, 4.0, 12, 26.0, 24.0),
    (300, 4.0, 515.0, 450.0, 364.0, 52.0, 4.0, 16, 33.0, 30.0),
    (350, 1.6, 520.0, 470.0, 438.0, 38.0, 4.0, 16, 26.0, 24.0),
    (350, 4.0, 580.0, 510.0, 422.0, 60.0, 4.0, 16, 36.0, 33.0),
    (400, 1.6, 580.0, 525.0, 490.0, 42.0, 4.0, 16, 30.0, 27.0),
    (400, 4.0, 660.0, 585.0, 474.0, 68.0, 4.0, 16, 39.0, 36.0),
    (500, 1.6, 710.0, 650.0, 610.0, 48.0, 4.0, 20, 33.0, 30.0),
]

# ГОСТ 6533-78 — Днища еліптичні відбортовані (Hв = 0.25*Dв):
# (D_in, H_v, h1_skirt, t_default, t_min, t_max)
_HEAD_6533_ROWS = [
    (133.0, 33.0, 25.0, 4.0, 4.0, 12.0),
    (159.0, 40.0, 25.0, 5.0, 4.0, 14.0),
    (219.0, 55.0, 25.0, 6.0, 4.0, 18.0),
    (273.0, 68.0, 25.0, 6.0, 4.0, 20.0),
    (325.0, 81.0, 25.0, 8.0, 4.0, 22.0),
    (400.0, 100.0, 25.0, 8.0, 4.0, 26.0),
    (500.0, 125.0, 40.0, 8.0, 5.0, 30.0),
    (600.0, 150.0, 40.0, 10.0, 6.0, 36.0),
    (700.0, 175.0, 40.0, 10.0, 6.0, 40.0),
    (800.0, 200.0, 40.0, 12.0, 6.0, 45.0),
    (900.0, 225.0, 40.0, 12.0, 8.0, 50.0),
    (1000.0, 250.0, 50.0, 14.0, 8.0, 60.0),
    (1200.0, 300.0, 50.0, 16.0, 10.0, 70.0),
    (1400.0, 350.0, 50.0, 18.0, 10.0, 80.0),
    (1600.0, 400.0, 50.0, 20.0, 12.0, 90.0),
    (1800.0, 450.0, 50.0, 22.0, 12.0, 100.0),
    (2000.0, 500.0, 50.0, 24.0, 14.0, 100.0),
]

_PIPE_8732_ROWS = [
    (25, 32.0, 3.0, 2.5, 8.0),
    (32, 38.0, 3.0, 2.5, 10.0),
    (32, 42.0, 3.5, 2.5, 10.0),
    (40, 45.0, 3.5, 2.5, 12.0),
    (40, 48.0, 3.5, 2.5, 12.0),
    (50, 57.0, 3.5, 2.5, 14.0),
    (50, 60.0, 4.0, 3.0, 14.0),
    (65, 76.0, 4.0, 3.0, 18.0),
    (80, 89.0, 4.0, 3.0, 20.0),
    (100, 102.0, 4.5, 3.5, 22.0),
    (100, 108.0, 4.5, 3.5, 24.0),
    (100, 114.0, 5.0, 3.5, 24.0),
    (125, 133.0, 5.0, 4.0, 28.0),
    (125, 140.0, 5.5, 4.0, 28.0),
    (150, 159.0, 6.0, 4.5, 32.0),
    (150, 168.0, 6.0, 4.5, 32.0),
    (200, 219.0, 8.0, 6.0, 40.0),
    (250, 273.0, 8.0, 7.0, 45.0),
    (300, 325.0, 10.0, 8.0, 50.0),
    (350, 377.0, 10.0, 9.0, 50.0),
    (400, 426.0, 10.0, 9.0, 55.0),
    (450, 465.0, 12.0, 10.0, 55.0),
    (500, 530.0, 12.0, 10.0, 60.0),
]

_PIPE_10704_ROWS = [
    (20, 25.0, 2.0, 1.4, 3.5),
    (25, 32.0, 2.5, 1.5, 4.0),
    (32, 38.0, 2.5, 1.5, 4.0),
    (40, 45.0, 2.5, 1.8, 4.5),
    (50, 57.0, 3.0, 2.0, 5.0),
    (65, 76.0, 3.5, 2.0, 6.0),
    (80, 89.0, 3.5, 2.5, 6.0),
    (100, 108.0, 4.0, 2.5, 7.0),
    (100, 114.0, 4.0, 2.5, 7.0),
    (125, 133.0, 4.0, 3.0, 8.0),
    (150, 159.0, 4.5, 3.0, 9.0),
    (200, 219.0, 6.0, 4.0, 10.0),
    (250, 273.0, 7.0, 4.0, 12.0),
    (300, 325.0, 8.0, 5.0, 12.0),
    (350, 377.0, 8.0, 5.0, 14.0),
    (400, 426.0, 8.0, 6.0, 14.0),
    (500, 530.0, 8.0, 6.0, 16.0),
    (600, 630.0, 9.0, 7.0, 18.0),
    (700, 720.0, 10.0, 8.0, 20.0),
    (800, 820.0, 10.0, 8.0, 20.0),
    (1000, 1020.0, 12.0, 9.0, 24.0),
]

_PIPE_EN10220_ROWS = [
    (15, 21.3, 2.0, 1.6, 5.0),
    (20, 26.9, 2.3, 1.8, 5.6),
    (25, 33.7, 2.6, 2.0, 6.3),
    (32, 42.4, 2.6, 2.0, 7.1),
    (40, 48.3, 2.6, 2.3, 8.0),
    (50, 60.3, 2.9, 2.3, 8.8),
    (65, 76.1, 2.9, 2.6, 10.0),
    (80, 88.9, 3.2, 2.9, 11.0),
    (100, 114.3, 3.6, 3.2, 14.2),
    (125, 139.7, 4.0, 3.6, 16.0),
    (150, 168.3, 4.5, 4.0, 17.5),
    (200, 219.1, 6.3, 4.5, 22.2),
    (250, 273.0, 6.3, 5.0, 25.0),
    (300, 323.9, 7.1, 5.6, 28.0),
    (350, 355.6, 8.0, 5.6, 30.0),
    (400, 406.4, 8.8, 6.3, 32.0),
    (450, 457.0, 10.0, 6.3, 36.0),
    (500, 508.0, 11.0, 6.3, 40.0),
    (600, 610.0, 12.5, 6.3, 45.0),
]

# ГОСТ 17376-2001 Таблиця 2 (Вик. 2): (dn, dn1, D, D1, F, H, T, T1, r)
_TEE_17376_2_ROWS = [
    (40, 40, 45.0, 45.0, 40.0, 40.0, 3.5, 3.5, 5.0),
    (50, 50, 57.0, 57.0, 50.0, 45.0, 4.0, 4.0, 5.0),
    (50, 40, 57.0, 45.0, 50.0, 45.0, 4.0, 3.0, 5.0),
    (65, 65, 76.0, 76.0, 65.0, 60.0, 4.0, 4.0, 5.0),
    (65, 50, 76.0, 57.0, 65.0, 60.0, 4.0, 3.5, 5.0),
    (65, 40, 76.0, 45.0, 65.0, 60.0, 4.0, 3.0, 5.0),
    (80, 80, 89.0, 89.0, 80.0, 70.0, 4.0, 4.0, 5.0),
    (80, 65, 89.0, 76.0, 80.0, 70.0, 4.0, 3.5, 5.0),
    (80, 50, 89.0, 57.0, 80.0, 70.0, 4.0, 3.5, 5.0),
    (100, 100, 108.0, 108.0, 100.0, 80.0, 4.0, 4.0, 5.0),
    (100, 80, 108.0, 89.0, 100.0, 80.0, 4.0, 4.0, 5.0),
    (100, 65, 108.0, 76.0, 100.0, 80.0, 4.0, 3.5, 5.0),
    (125, 125, 133.0, 133.0, 110.0, 95.0, 6.0, 6.0, 6.0),
    (125, 100, 133.0, 108.0, 110.0, 95.0, 6.0, 5.0, 6.0),
    (125, 80, 133.0, 89.0, 110.0, 95.0, 6.0, 5.0, 6.0),
    (150, 150, 159.0, 159.0, 130.0, 110.0, 6.0, 6.0, 8.0),
    (150, 125, 159.0, 133.0, 130.0, 110.0, 6.0, 5.0, 8.0),
    (150, 100, 159.0, 108.0, 130.0, 110.0, 6.0, 5.0, 8.0),
    (200, 200, 219.0, 219.0, 160.0, 140.0, 8.0, 8.0, 10.0),
    (200, 150, 219.0, 159.0, 160.0, 140.0, 8.0, 6.0, 10.0),
    (200, 125, 219.0, 133.0, 160.0, 140.0, 8.0, 6.0, 10.0),
    (250, 250, 273.0, 273.0, 190.0, 175.0, 8.0, 8.0, 12.0),
    (250, 200, 273.0, 219.0, 190.0, 175.0, 8.0, 8.0, 12.0),
    (250, 150, 273.0, 159.0, 190.0, 175.0, 8.0, 6.0, 12.0),
    (300, 300, 325.0, 325.0, 220.0, 200.0, 10.0, 10.0, 15.0),
    (300, 250, 325.0, 273.0, 220.0, 200.0, 10.0, 8.0, 15.0),
    (300, 200, 325.0, 219.0, 220.0, 200.0, 10.0, 8.0, 15.0),
    (350, 350, 377.0, 377.0, 240.0, 225.0, 10.0, 10.0, 15.0),
    (350, 300, 377.0, 325.0, 240.0, 225.0, 10.0, 8.0, 15.0),
    (350, 250, 377.0, 273.0, 240.0, 225.0, 10.0, 7.0, 15.0),
    (400, 400, 426.0, 426.0, 270.0, 250.0, 12.0, 12.0, 18.0),
    (400, 350, 426.0, 377.0, 270.0, 250.0, 12.0, 10.0, 18.0),
    (400, 300, 426.0, 325.0, 270.0, 250.0, 12.0, 10.0, 18.0),
]

# ГОСТ 17376-2001 Таблиця 1 (Вик. 1 / EN 10253): (dn, dn1, D, D1, F, H, T, T1, r)
_TEE_17376_1_ROWS = [
    (15, 15, 21.3, 21.3, 25.0, 25.0, 2.0, 2.0, 3.0),
    (20, 20, 26.9, 26.9, 29.0, 29.0, 2.0, 2.0, 3.0),
    (25, 25, 33.7, 33.7, 38.0, 38.0, 2.3, 2.3, 4.0),
    (25, 20, 33.7, 26.9, 38.0, 38.0, 2.3, 2.0, 4.0),
    (32, 32, 42.4, 42.4, 48.0, 48.0, 2.6, 2.6, 4.0),
    (32, 25, 42.4, 33.7, 48.0, 48.0, 2.6, 2.3, 4.0),
    (40, 40, 48.3, 48.3, 57.0, 57.0, 2.6, 2.6, 5.0),
    (40, 32, 48.3, 42.4, 57.0, 57.0, 2.6, 2.6, 5.0),
    (50, 50, 60.3, 60.3, 64.0, 64.0, 2.9, 2.9, 5.0),
    (50, 40, 60.3, 48.3, 64.0, 60.0, 2.9, 2.6, 5.0),
    (50, 32, 60.3, 42.4, 64.0, 57.0, 2.9, 2.6, 5.0),
    (65, 65, 76.1, 76.1, 76.0, 76.0, 2.9, 2.9, 5.0),
    (65, 50, 76.1, 60.3, 76.0, 70.0, 2.9, 2.9, 5.0),
    (80, 80, 88.9, 88.9, 86.0, 86.0, 3.2, 3.2, 5.0),
    (80, 65, 88.9, 76.1, 86.0, 83.0, 3.2, 2.9, 5.0),
    (80, 50, 88.9, 60.3, 86.0, 76.0, 3.2, 2.9, 5.0),
    (100, 100, 114.3, 114.3, 105.0, 105.0, 3.6, 3.6, 6.0),
    (100, 80, 114.3, 88.9, 105.0, 98.0, 3.6, 3.2, 6.0),
    (100, 65, 114.3, 76.1, 105.0, 95.0, 3.6, 2.9, 6.0),
    (125, 125, 139.7, 139.7, 124.0, 124.0, 4.0, 4.0, 6.0),
    (125, 100, 139.7, 114.3, 124.0, 117.0, 4.0, 3.6, 6.0),
    (150, 150, 168.3, 168.3, 143.0, 143.0, 4.5, 4.5, 8.0),
    (150, 125, 168.3, 139.7, 143.0, 137.0, 4.5, 4.0, 8.0),
    (150, 100, 168.3, 114.3, 143.0, 130.0, 4.5, 3.6, 8.0),
    (200, 200, 219.1, 219.1, 178.0, 178.0, 6.3, 6.3, 10.0),
    (200, 150, 219.1, 168.3, 178.0, 168.0, 6.3, 4.5, 10.0),
    (200, 125, 219.1, 139.7, 178.0, 162.0, 6.3, 4.0, 10.0),
    (250, 250, 273.0, 273.0, 216.0, 216.0, 6.3, 6.3, 12.0),
    (250, 200, 273.0, 219.1, 216.0, 203.0, 6.3, 6.3, 12.0),
    (300, 300, 323.9, 323.9, 254.0, 254.0, 7.1, 7.1, 15.0),
    (300, 250, 323.9, 273.0, 254.0, 241.0, 7.1, 6.3, 15.0),
    (350, 350, 355.6, 355.6, 279.0, 279.0, 8.0, 8.0, 15.0),
    (350, 300, 355.6, 323.9, 279.0, 270.0, 8.0, 7.1, 15.0),
    (400, 400, 406.4, 406.4, 305.0, 305.0, 8.8, 8.8, 18.0),
    (400, 350, 406.4, 355.6, 305.0, 295.0, 8.8, 8.0, 18.0),
    (500, 500, 508.0, 508.0, 381.0, 381.0, 11.0, 11.0, 20.0),
]

# ГОСТ 17375-2001 Таблиця 2 (Вик. 2): (dn, D, R, t_default, t_min, t_max)
_ELBOW_17375_2_ROWS = [
    (25, 32.0, 38.0, 3.0, 2.0, 3.5),
    (32, 38.0, 48.0, 3.0, 2.0, 4.0),
    (40, 45.0, 60.0, 3.5, 2.5, 5.0),
    (50, 57.0, 75.0, 3.5, 2.5, 6.0),
    (65, 76.0, 100.0, 4.0, 3.0, 8.0),
    (80, 89.0, 120.0, 4.0, 3.0, 8.0),
    (100, 108.0, 150.0, 4.0, 3.5, 10.0),
    (100, 114.0, 150.0, 4.5, 3.5, 10.0),
    (125, 133.0, 190.0, 5.0, 3.5, 12.0),
    (150, 159.0, 225.0, 6.0, 4.0, 14.0),
    (150, 168.0, 225.0, 6.0, 4.0, 14.0),
    (200, 219.0, 300.0, 8.0, 5.0, 18.0),
    (250, 273.0, 375.0, 8.0, 6.0, 22.0),
    (300, 325.0, 450.0, 10.0, 7.0, 28.0),
    (350, 377.0, 525.0, 10.0, 9.0, 32.0),
    (400, 426.0, 600.0, 10.0, 8.0, 34.0),
    (500, 530.0, 750.0, 12.0, 9.0, 36.0),
    (600, 630.0, 900.0, 12.0, 9.0, 32.0),
    (700, 720.0, 1000.0, 14.0, 9.0, 32.0),
    (800, 820.0, 1200.0, 16.0, 9.0, 32.0),
]

# ГОСТ 17375-2001 Таблиця 1 (Вик. 1 / EN 10253): (dn, D, R, t_default, t_min, t_max)
_ELBOW_17375_1_ROWS = [
    (15, 21.3, 28.0, 2.0, 2.0, 4.0),
    (20, 26.9, 29.0, 2.0, 2.0, 4.0),
    (25, 33.7, 38.0, 2.3, 2.3, 4.5),
    (32, 42.4, 48.0, 2.6, 2.6, 5.0),
    (40, 48.3, 57.0, 2.6, 2.6, 5.0),
    (50, 60.3, 76.0, 2.9, 2.9, 5.6),
    (65, 76.1, 95.0, 2.9, 2.9, 7.1),
    (80, 88.9, 114.0, 3.2, 3.2, 8.0),
    (100, 114.3, 152.0, 3.6, 3.6, 8.8),
    (125, 139.7, 190.0, 4.0, 4.0, 10.0),
    (150, 168.3, 229.0, 4.5, 4.5, 11.0),
    (200, 219.1, 305.0, 6.3, 6.3, 12.5),
    (250, 273.0, 381.0, 6.3, 6.3, 10.0),
    (300, 323.9, 457.0, 7.1, 7.1, 10.0),
    (350, 355.6, 533.0, 8.0, 8.0, 11.0),
    (400, 406.4, 610.0, 8.8, 8.8, 12.5),
    (450, 457.0, 686.0, 10.0, 10.0, 12.5),
    (500, 508.0, 762.0, 11.0, 11.0, 12.5),
    (600, 610.0, 914.0, 12.5, 12.5, 16.0),
]

_REDUCER_17378_2_ROWS = [
    (32, 25, 38.0, 32.0, 30.0, 3.0, 3.0),
    (40, 25, 45.0, 32.0, 45.0, 3.0, 3.0),
    (40, 32, 45.0, 38.0, 45.0, 3.0, 3.0),
    (50, 25, 57.0, 32.0, 45.0, 3.5, 3.0),
    (50, 32, 57.0, 38.0, 45.0, 3.5, 3.0),
    (50, 40, 57.0, 45.0, 45.0, 3.5, 3.0),
    (65, 32, 76.0, 38.0, 60.0, 3.5, 2.5),
    (65, 40, 76.0, 45.0, 60.0, 3.5, 2.5),
    (65, 50, 76.0, 57.0, 55.0, 3.5, 3.0),
    (80, 40, 89.0, 45.0, 70.0, 3.5, 2.5),
    (80, 50, 89.0, 57.0, 70.0, 3.5, 3.0),
    (80, 65, 89.0, 76.0, 70.0, 3.5, 3.5),
    (100, 50, 108.0, 57.0, 75.0, 4.0, 3.0),
    (100, 65, 108.0, 76.0, 75.0, 4.0, 3.5),
    (100, 80, 108.0, 89.0, 75.0, 4.0, 3.5),
    (125, 65, 133.0, 76.0, 100.0, 5.0, 3.5),
    (125, 80, 133.0, 89.0, 100.0, 5.0, 3.5),
    (125, 100, 133.0, 108.0, 100.0, 5.0, 4.0),
    (150, 80, 159.0, 89.0, 130.0, 4.5, 3.5),
    (150, 100, 159.0, 108.0, 130.0, 4.5, 4.0),
    (150, 125, 159.0, 133.0, 130.0, 4.5, 4.0),
    (200, 100, 219.0, 108.0, 150.0, 6.0, 4.0),
    (200, 125, 219.0, 133.0, 150.0, 6.0, 4.0),
    (200, 150, 219.0, 159.0, 150.0, 6.0, 4.5),
    (250, 125, 273.0, 133.0, 200.0, 7.0, 4.0),
    (250, 150, 273.0, 159.0, 200.0, 7.0, 4.5),
    (250, 200, 273.0, 219.0, 200.0, 7.0, 6.0),
    (300, 150, 325.0, 159.0, 250.0, 8.0, 4.5),
    (300, 200, 325.0, 219.0, 250.0, 8.0, 7.0),
    (300, 250, 325.0, 273.0, 250.0, 8.0, 7.0),
    (350, 200, 377.0, 219.0, 300.0, 10.0, 8.0),
    (350, 250, 377.0, 273.0, 300.0, 10.0, 7.0),
    (350, 300, 377.0, 325.0, 300.0, 10.0, 8.0),
    (400, 250, 426.0, 273.0, 350.0, 10.0, 8.0),
    (400, 300, 426.0, 325.0, 350.0, 10.0, 8.0),
    (400, 350, 426.0, 377.0, 350.0, 10.0, 10.0),
    (500, 350, 530.0, 377.0, 400.0, 12.0, 10.0),
    (500, 400, 530.0, 426.0, 400.0, 12.0, 10.0),
]

_REDUCER_17378_1_ROWS = [
    (20, 15, 26.9, 21.3, 38.0, 2.0, 2.0),
    (25, 20, 33.7, 26.9, 51.0, 2.3, 2.0),
    (32, 25, 42.4, 33.7, 51.0, 2.6, 2.3),
    (40, 25, 48.3, 33.7, 64.0, 2.6, 2.3),
    (40, 32, 48.3, 42.4, 64.0, 2.6, 2.6),
    (50, 32, 60.3, 42.4, 76.0, 2.9, 2.6),
    (50, 40, 60.3, 48.3, 76.0, 2.9, 2.6),
    (65, 40, 76.1, 48.3, 89.0, 2.9, 2.6),
    (65, 50, 76.1, 60.3, 89.0, 2.9, 2.9),
    (80, 50, 88.9, 60.3, 89.0, 3.2, 2.9),
    (80, 65, 88.9, 76.1, 89.0, 3.2, 2.9),
    (100, 65, 114.3, 76.1, 102.0, 3.6, 2.9),
    (100, 80, 114.3, 88.9, 102.0, 3.6, 3.2),
    (125, 80, 139.7, 88.9, 127.0, 4.0, 3.2),
    (125, 100, 139.7, 114.3, 127.0, 4.0, 3.6),
    (150, 100, 168.3, 114.3, 140.0, 4.5, 3.6),
    (150, 125, 168.3, 139.7, 140.0, 4.5, 4.0),
    (200, 125, 219.1, 139.7, 152.0, 6.3, 4.0),
    (200, 150, 219.1, 168.3, 152.0, 6.3, 4.5),
    (250, 150, 273.0, 168.3, 178.0, 6.3, 4.5),
    (250, 200, 273.0, 219.1, 178.0, 6.3, 6.3),
    (300, 200, 323.9, 219.1, 203.0, 7.1, 6.3),
    (300, 250, 323.9, 273.0, 203.0, 7.1, 6.3),
    (350, 250, 355.6, 273.0, 330.0, 8.0, 6.3),
    (350, 300, 355.6, 323.9, 330.0, 8.0, 7.1),
    (400, 300, 406.4, 323.9, 356.0, 8.8, 7.1),
    (400, 350, 406.4, 355.6, 356.0, 8.8, 8.0),
    (450, 350, 457.0, 355.6, 381.0, 10.0, 8.0),
    (450, 400, 457.0, 406.4, 381.0, 10.0, 8.8),
    (500, 400, 508.0, 406.4, 508.0, 11.0, 8.8),
    (500, 450, 508.0, 457.0, 508.0, 11.0, 10.0),
]


def _make_elbow_data(std_id, doc, title, rows):
    return {
        "id": std_id,
        "document": doc,
        "title": title,
        "unit": "mm",
        "items": [
            {"dn": dn, "D": D, "R": R, "t_default": t_def, "t_min": t_min, "t_max": t_max}
            for dn, D, R, t_def, t_min, t_max in rows
        ],
    }


def _make_reducer_data(std_id, doc, title, rows):
    return {
        "id": std_id,
        "document": doc,
        "title": title,
        "unit": "mm",
        "items": [
            {"dn": dn, "dn1": dn1, "D": D, "D1": D1, "L": L, "T": T, "T1": T1}
            for dn, dn1, D, D1, L, T, T1 in rows
        ],
    }


def _make_pipe_data(std_id, doc, title, rows):
    return {
        "id": std_id,
        "document": doc,
        "title": title,
        "unit": "mm",
        "items": [
            {"dn": dn, "D": D, "t_default": t_def, "t_min": t_min, "t_max": t_max}
            for dn, D, t_def, t_min, t_max in rows
        ],
    }


def _make_tee_data(std_id, doc, title, rows):
    return {
        "id": std_id,
        "document": doc,
        "title": title,
        "unit": "mm",
        "items": [
            {"dn": dn, "dn1": dn1, "D": D, "D1": D1, "F": F, "H": H, "T": T, "T1": T1, "r": r}
            for dn, dn1, D, D1, F, H, T, T1, r in rows
        ],
    }


def _make_cap_data(std_id, doc, title, rows):
    return {
        "id": std_id,
        "document": doc,
        "title": title,
        "unit": "mm",
        "items": [
            {"dn": dn, "D": D, "K": K, "t_default": t_def, "t_min": t_min, "t_max": t_max}
            for dn, D, K, t_def, t_min, t_max in rows
        ],
    }


def _make_blind_data(std_id, doc, title, rows):
    return {
        "id": std_id,
        "document": doc,
        "title": title,
        "unit": "mm",
        "items": [
            {"dn": dn, "pressure": pn, "D": D, "D1": D1, "D2": D2, "b": b, "h": h, "n": n, "d": d_h, "bolt": bolt}
            for dn, pn, D, D1, D2, b, h, n, d_h, bolt in rows
        ],
    }


def _make_head_data(std_id, doc, title, rows):
    return {
        "id": std_id,
        "document": doc,
        "title": title,
        "unit": "mm",
        "items": [
            {"D_in": d_in, "H_v": hv, "h1": h1, "t_default": t_def, "t_min": t_min, "t_max": t_max}
            for d_in, hv, h1, t_def, t_min, t_max in rows
        ],
    }


EXTRA_ELBOW_DATA = {
    "gost-17375-2001-2": _make_elbow_data(
        "gost-17375-2001-2", "ГОСТ 17375-2001", "Відводи крутовигнуті типу 3D (Вик. 2)", _ELBOW_17375_2_ROWS
    ),
    "gost-17375-2001-1": _make_elbow_data(
        "gost-17375-2001-1", "ГОСТ 17375-2001 / EN 10253", "Відводи крутовигнуті типу 3D (Вик. 1)", _ELBOW_17375_1_ROWS
    ),
}

EXTRA_REDUCER_DATA = {
    "gost-17378-2001-2": _make_reducer_data(
        "gost-17378-2001-2", "ГОСТ 17378-2001", "Переходи концентричні безшовні (Вик. 2)", _REDUCER_17378_2_ROWS
    ),
    "gost-17378-2001-1": _make_reducer_data(
        "gost-17378-2001-1", "ГОСТ 17378-2001 / EN 10253", "Переходи концентричні безшовні (Вик. 1)", _REDUCER_17378_1_ROWS
    ),
}

EXTRA_PIPE_DATA = {
    "gost-8732-78": _make_pipe_data(
        "gost-8732-78", "ГОСТ 8732-78", "Труби сталеві безшовні гарячодеформовані", _PIPE_8732_ROWS
    ),
    "gost-10704-91": _make_pipe_data(
        "gost-10704-91", "ГОСТ 10704-91", "Труби сталеві електрозварні прямошовні", _PIPE_10704_ROWS
    ),
    "en-10220": _make_pipe_data(
        "en-10220", "EN 10220", "Труби сталеві безшовні та зварні (європейський ряд)", _PIPE_EN10220_ROWS
    ),
}

EXTRA_TEE_DATA = {
    "gost-17376-2001-2": _make_tee_data(
        "gost-17376-2001-2", "ГОСТ 17376-2001", "Трійники безшовні приварні (Вик. 2)", _TEE_17376_2_ROWS
    ),
    "gost-17376-2001-1": _make_tee_data(
        "gost-17376-2001-1", "ГОСТ 17376-2001 / EN 10253", "Трійники безшовні приварні (Вик. 1)", _TEE_17376_1_ROWS
    ),
}

EXTRA_CAP_DATA = {
    "gost-17379-2001-2": _make_cap_data(
        "gost-17379-2001-2", "ГОСТ 17379-2001", "Заглушки еліптичні безшовні (Вик. 2)", _CAP_17379_2_ROWS
    ),
    "gost-17379-2001-1": _make_cap_data(
        "gost-17379-2001-1", "ГОСТ 17379-2001 / EN 10253", "Заглушки еліптичні безшовні (Вик. 1)", _CAP_17379_1_ROWS
    ),
}

EXTRA_BLIND_DATA = {
    "atk-24-200-02-90": _make_blind_data(
        "atk-24-200-02-90", "АТК 24.200.02-90", "Заглушки фланцеві сталеві (Вик. 1)", _BLIND_ATK_ROWS
    ),
}

EXTRA_HEAD_DATA = {
    "gost-6533-78": _make_head_data(
        "gost-6533-78", "ГОСТ 6533-78", "Днища еліптичні відбортовані (Hв = 0,25·Dв)", _HEAD_6533_ROWS
    ),
}


def _make_pipe_label(std_code, rec):
    dims = rec["dimensions"]
    pod = dims["pipeOD"] if std_code == "12820" else dims["Dn"]
    pipe_var = rec.get("pipe") or ""
    var_s = (" " + pipe_var) if pipe_var else ""
    return "Ø{0} мм (DN {1}{2})".format(fmt_num(pod), fmt_num(rec["dn"]), var_s)


def _audit_flange_faces(rec_id, faces):
    warnings = []
    if not isinstance(faces, dict):
        return warnings
    for fid in ("4", "8"):
        if fid in faces:
            v = faces[fid]
            if float(v.get("D3", 0)) >= float(v.get("D4", 0)):
                warnings.append("{0} вик.{1}: D3={2} >= D4={3}".format(rec_id, fid, v.get("D3"), v.get("D4")))
    for fid in ("5", "9"):
        if fid in faces:
            v = faces[fid]
            if float(v.get("D5", 0)) >= float(v.get("D6", 0)):
                warnings.append("{0} вик.{1}: D5={2} >= D6={3}".format(rec_id, fid, v.get("D5"), v.get("D6")))
    if "7" in faces:
        v = faces["7"]
        if float(v.get("b2", 0)) <= 0 or float(v.get("h3", 0)) <= 0 or float(v.get("D8", 0)) <= 0:
            warnings.append("{0} вик.7: некоректні D8/b2/h3".format(rec_id))
    return warnings


def _patch_flange_catalog_typos(records):
    """Автовиправлення відомих одруківок у вихідному flange_catalog.json (DN400 PN6.3 вик. 4: D3 477 -> 447)."""
    changed = False
    for r in records:
        rid = to_unicode(r.get("id", ""))
        if rid in ("12821:6.3:400:-:1", "12821:6.3:400:-:2"):
            f4 = (r.get("faces") or {}).get("4")
            if isinstance(f4, dict) and float(f4.get("D3", 0)) == 477.0 and float(f4.get("D4", 0)) == 473.0:
                f4["D3"] = 447
                changed = True
                print("[FIX] Виправлено одруківку D3: 477 -> 447 у " + rid)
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
    """Перевіряє належність запису до стандарту '12820' або '12821' (незалежно від формату поля standard)."""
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
        print("[WARN] Не знайдено вихідний файл фланців: " + src_path)
        return []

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
            continue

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
                if not (bore < Dn_end < D and bore < Dm < D and h4 > b_val):
                    raise ValueError("Invalid weld-neck flange geometry: " + to_unicode(r["id"]))
                pipe_od_val = Dn_end
                dm_s, dn_s, h4_s = fmt_num(Dm), fmt_num(Dn_end), fmt_num(h4)
            else:
                pipe_od_val = float(dims["pipeOD"])
                dm_s, dn_s, h4_s = "", "", ""

            flange_warnings.extend(_audit_flange_faces(r["id"], r.get("faces")))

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
        print("[AUDIT] Знайдено аномалій у flange_catalog.json: {0}".format(len(flange_warnings)))
        for w in flange_warnings[:15]:
            print("  - " + w)
        if len(flange_warnings) > 15:
            print("  ... та ще {0}".format(len(flange_warnings) - 15))

    if not standards_meta:
        sample = records[0] if records else {}
        raise ValueError(
            "Жоден запис у flange_catalog.json не підійшов під 12820/12821 (приклад: id={0}, standard={1}).".format(
                sample.get("id"), sample.get("standard")
            )
        )

    standards_meta.extend(build_extra_flanges())
    return standards_meta


def build_elbows():
    standards_meta = []
    all_elbows = list(ELBOW_STANDARDS) + list(EXTRA_ELBOW_2D_STANDARDS)
    all_extra = dict(EXTRA_ELBOW_DATA)
    all_extra.update(EXTRA_ELBOW_2D_DATA)
    for rel_json, std_id, name in all_elbows:
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            if std_id in all_extra:
                write_utf8(src_path, json.dumps(all_extra[std_id], ensure_ascii=False, indent=2) + "\n")
                print("[INFO] Автоматично створено вихідний файл відводів: " + src_path)
            else:
                continue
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
            continue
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
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            if std_id in EXTRA_REDUCER_DATA:
                write_utf8(src_path, json.dumps(EXTRA_REDUCER_DATA[std_id], ensure_ascii=False, indent=2) + "\n")
                print("[INFO] Автоматично створено вихідний файл переходів: " + src_path)
            else:
                continue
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
            continue
        csv_rel = "fittings/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "dn", "dn1", "D", "D1", "L", "T", "T1"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "concentric_reducer",
            "csv_file": csv_rel,
            "has_length": False,
        })

        # Ексцентричний перехід на тих самих таблицях ГОСТ 17378-2001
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
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            if std_id in EXTRA_PIPE_DATA:
                write_utf8(src_path, json.dumps(EXTRA_PIPE_DATA[std_id], ensure_ascii=False, indent=2) + "\n")
                print("[INFO] Автоматично створено вихідний файл труб: " + src_path)
            else:
                continue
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
            continue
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
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            if std_id in EXTRA_TEE_DATA:
                write_utf8(src_path, json.dumps(EXTRA_TEE_DATA[std_id], ensure_ascii=False, indent=2) + "\n")
                print("[INFO] Автоматично створено вихідний файл трійників: " + src_path)
            else:
                continue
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
            continue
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
    # 1. Еліптичні заглушки ГОСТ 17379-2001
    for rel_json, std_id, name in CAP_STANDARDS:
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            if std_id in EXTRA_CAP_DATA:
                write_utf8(src_path, json.dumps(EXTRA_CAP_DATA[std_id], ensure_ascii=False, indent=2) + "\n")
                print("[INFO] Автоматично створено вихідний файл заглушок: " + src_path)
            else:
                continue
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
            continue
        csv_rel = "fittings/{0}.csv".format(std_id)
        write_csv(csv_rel, ["size", "dn", "D", "K", "t_default", "t_min", "t_max"], rows)
        standards_meta.append({
            "id": std_id,
            "name": name,
            "builder": "elliptical_cap",
            "csv_file": csv_rel,
            "has_length": False,
        })

    # 2. Фланцеві заглушки АТК 24.200.02-90 (Вик. 1) та EN 1092-1 (Тип 05)
    all_blinds = list(FLANGE_BLIND_STANDARDS) + list(EXTRA_BLIND_EN_STANDARDS)
    all_blind_data = dict(EXTRA_BLIND_DATA)
    all_blind_data.update(EXTRA_BLIND_EN_DATA)
    for rel_json, std_id, name in all_blinds:
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            if std_id in all_blind_data:
                write_utf8(src_path, json.dumps(all_blind_data[std_id], ensure_ascii=False, indent=2) + "\n")
                print("[INFO] Автоматично створено вихідний файл фланцевих заглушок: " + src_path)
            else:
                continue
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
            if not (D2 < D1 - d_hole and D1 + d_hole < D and b_val > 0 and h_val > 0 and n_val >= 4):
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
            continue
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
        src_path = rel_join(SRC, rel_json)
        if not os.path.isfile(src_path):
            if std_id in EXTRA_HEAD_DATA:
                write_utf8(src_path, json.dumps(EXTRA_HEAD_DATA[std_id], ensure_ascii=False, indent=2) + "\n")
                print("[INFO] Автоматично створено вихідний файл днищ: " + src_path)
            else:
                continue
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
            continue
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