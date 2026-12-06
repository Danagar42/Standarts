#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Компактний оркестратор генерації `data/catalog.json` та `data/**/*.csv`
із модульного пакета `data_builders/` (fasteners, piping, rolled).
Сумісний із Python 3 та IronPython 2.7 (SpaceClaim Script Editor).
"""

from __future__ import unicode_literals

import json
import os
import sys

DEFAULT_BASE_DIR = u"Y:\\Exchange\\Демиденко\\База\\Скрипти\\Стандартні вироби"


def _to_u_path(val):
    if val is None:
        return u""
    try:
        u_type = unicode
    except NameError:
        if isinstance(val, bytes):
            encs = []
            fs_enc = sys.getfilesystemencoding()
            if fs_enc:
                encs.append(fs_enc)
            encs.extend(["utf-8", "cp1251"])
            for enc in encs:
                try:
                    return val.decode(enc)
                except Exception:
                    pass
            return val.decode("utf-8", "replace")
        return str(val)
    if isinstance(val, u_type):
        return val
    if isinstance(val, bytes):
        try:
            return u_type(val)
        except Exception:
            pass
        encs = []
        fs_enc = sys.getfilesystemencoding()
        if fs_enc:
            encs.append(fs_enc)
        encs.extend(["utf-8", "cp1251"])
        for enc in encs:
            try:
                return val.decode(enc)
            except Exception:
                pass
        return val.decode("utf-8", "replace")
    return u_type(val)


def _safe_print(msg):
    txt = _to_u_path(msg)
    try:
        print(txt)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        safe_txt = txt.encode(enc, "replace").decode(enc, "replace")
        try:
            sys.stdout.write(safe_txt + "\n")
        except Exception:
            print(txt.encode("ascii", "replace").decode("ascii"))


def _bootstrap_root():
    candidates = []
    try:
        if "__file__" in globals() and __file__:
            candidates.append(os.path.dirname(os.path.abspath(_to_u_path(__file__))))
    except Exception:
        pass
    try:
        cwd = os.getcwdu() if hasattr(os, "getcwdu") else os.getcwd()
        candidates.append(os.path.abspath(_to_u_path(cwd)))
    except Exception:
        pass
    candidates.append(DEFAULT_BASE_DIR)

    for cand in candidates:
        if cand and os.path.isdir(os.path.join(cand, "data_builders")):
            if cand not in sys.path:
                sys.path.insert(0, cand)
            return cand
    return candidates[0] if candidates else DEFAULT_BASE_DIR


_bootstrap_root()

# Очищення кешу модулів data_builders у RAM (актуально при запуску в SpaceClaim Script Editor)
for _m in list(sys.modules.keys()):
    if _m == "data_builders" or _m.startswith("data_builders."):
        del sys.modules[_m]

from data_builders import (
    ROOT,
    SRC,
    OUT,
    ensure_dir,
    read_utf8,
    write_utf8,
    rel_join,
    load_pitch_map,
)
from data_builders.fasteners import (
    build_bolts,
    build_eye_bolts,
    build_screws,
    build_studs,
    build_nuts,
    build_washers,
    build_spring_washers,
)
from data_builders.fasteners_extra import (
    build_anchor_bolts,
    build_flange_bolts,
    build_extra_screws,
    build_extra_nuts,
    build_shaft_fasteners,
)
from data_builders.piping import (
    build_flanges,
    build_gaskets,
    build_pipes,
    build_elbows,
    build_reducers,
    build_tees,
    build_caps,
    build_heads,
)
from data_builders.rolled import (
    build_channels,
    build_ibeams,
    build_angles,
    build_rect_tubes,
    build_bars,
)
from data_builders.equipment import (
    build_vessel_supports,
    build_bosses_and_clamps,
    build_lifting_lugs,
    build_bearings,
)
from data_builders.npp import (
    build_power_studs,
    build_seismic_anchors,
    build_npp_branch_nozzles,
    build_npp_flat_caps,
    build_npp_anchor_plates,
    build_npp_vessel_supports,
    build_npp_nozzles_and_manways,
)


def cleanup_stale_csvs(catalog):
    """Видаляє застарілі CSV-файли в data/, на які більше не посилається catalog.json."""
    expected = set()
    for c in catalog["categories"]:
        for s in c["standards"]:
            expected.add(os.path.normcase(os.path.abspath(rel_join(OUT, s["csv_file"]))))

    removed = 0
    for dirpath, _, filenames in os.walk(OUT):
        for fn in filenames:
            if fn.lower().endswith(".csv"):
                full_p = os.path.normcase(os.path.abspath(os.path.join(dirpath, fn)))
                if full_p not in expected:
                    os.remove(full_p)
                    removed += 1
                    _safe_print("[CLEANUP] Видалено застарілий файл: " + os.path.relpath(full_p, ROOT))
    return removed


def main():
    _safe_print("Source standards dir: " + SRC)
    pitch_map = load_pitch_map()
    categories = [
        {"group": "Кріплення", "category": "Болти", "standards": build_bolts(pitch_map) + build_flange_bolts(pitch_map) + build_eye_bolts(pitch_map)},
        {"group": "Кріплення", "category": "Анкерні болти", "standards": build_anchor_bolts(pitch_map) + build_seismic_anchors(pitch_map)},
        {"group": "Кріплення", "category": "Гвинти", "standards": build_screws(pitch_map) + build_extra_screws(pitch_map)},
        {"group": "Кріплення", "category": "Шпильки", "standards": build_studs(pitch_map) + build_power_studs(pitch_map)},
        {"group": "Кріплення", "category": "Гайки", "standards": build_nuts(pitch_map) + build_extra_nuts(pitch_map)},
        {"group": "Кріплення", "category": "Шайби", "standards": build_washers() + build_spring_washers()},
        {"group": "Кріплення", "category": "Деталі валів", "standards": build_shaft_fasteners()},
        {"group": "Трубопроводи та фланці", "category": "Фланці", "standards": build_flanges()},
        {"group": "Трубопроводи та фланці", "category": "Прокладки", "standards": build_gaskets()},
        {"group": "Трубопроводи та фланці", "category": "Труби", "standards": build_pipes()},
        {"group": "Трубопроводи та фланці", "category": "Відводи", "standards": build_elbows()},
        {"group": "Трубопроводи та фланці", "category": "Переходи", "standards": build_reducers()},
        {"group": "Трубопроводи та фланці", "category": "Трійники", "standards": build_tees()},
        {"group": "Трубопроводи та фланці", "category": "Заглушки", "standards": build_caps() + build_npp_flat_caps()},
        {"group": "Трубопроводи та фланці", "category": "Штуцери", "standards": build_npp_branch_nozzles()},
        {"group": "Трубопроводи та фланці", "category": "Днища", "standards": build_heads()},
        {"group": "Металопрокат", "category": "Швелери", "standards": build_channels()},
        {"group": "Металопрокат", "category": "Двотаври", "standards": build_ibeams()},
        {"group": "Металопрокат", "category": "Кутики", "standards": build_angles()},
        {"group": "Металопрокат", "category": "Профільні труби", "standards": build_rect_tubes()},
        {"group": "Металопрокат", "category": "Сортовий прокат", "standards": build_bars()},
        {"group": "Обладнання", "category": "Опори апаратів", "standards": build_vessel_supports() + build_npp_vessel_supports()},
        {"group": "Обладнання", "category": "Опорні плити", "standards": build_npp_anchor_plates()},
        {"group": "Обладнання", "category": "Штуцери та люки", "standards": build_npp_nozzles_and_manways()},
        {"group": "Обладнання", "category": "Бобишки та хомути", "standards": build_bosses_and_clamps()},
        {"group": "Обладнання", "category": "Такелажні вушка", "standards": build_lifting_lugs()},
        {"group": "Обладнання", "category": "Підшипники кочення", "standards": build_bearings()},
    ]
    catalog = {"categories": [c for c in categories if c["standards"]]}

    ensure_dir(OUT)
    cat_path = os.path.join(OUT, "catalog.json")
    write_utf8(cat_path, json.dumps(catalog, ensure_ascii=False, indent=2) + "\n")

    cleanup_stale_csvs(catalog)

    total_stds = sum(len(c["standards"]) for c in catalog["categories"])
    for c in catalog["categories"]:
        for s in c["standards"]:
            csv_path = rel_join(OUT, s["csv_file"])
            if not os.path.isfile(csv_path) or os.path.getsize(csv_path) == 0:
                raise IOError("Missing or empty CSV: " + csv_path)
            lines = [ln for ln in read_utf8(csv_path).splitlines() if ln.strip()]
            if len(lines) < 2:
                raise ValueError("CSV has no data rows: " + csv_path)
    _safe_print("Готово! Згенеровано стандартів: {0} у папці {1}".format(total_stds, OUT))


if __name__ == "__main__" or "GetRootPart" in globals():
    _prev_trace = None
    _trace_disabled = False
    try:
        _prev_trace = sys.gettrace()
        if _prev_trace is not None:
            sys.settrace(None)
            _trace_disabled = True
    except Exception:
        pass
    try:
        main()
    finally:
        if _trace_disabled and _prev_trace is not None:
            try:
                sys.settrace(_prev_trace)
            except Exception:
                pass