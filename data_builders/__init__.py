# -*- coding: utf-8 -*-
"""
Спільні утиліти та шляхи для модульної генерації бази стандартних виробів (data_builders).
Сумісно з Python 3 та IronPython 2.7 (SpaceClaim Script Editor).
"""

from __future__ import unicode_literals

import io
import json
import os
import sys

DEFAULT_BASE_DIR = u"Y:\\Exchange\\Демиденко\\База\\Скрипти\\Стандартні вироби"

# Резервна таблиця крупних кроків метричної різьби (ГОСТ 8724 / ISO 261)
_FALLBACK_COARSE_PITCH = {
    "1.6": 0.35, "2": 0.4, "2.5": 0.45, "3": 0.5, "3.5": 0.6, "4": 0.7, "5": 0.8,
    "6": 1.0, "8": 1.25, "10": 1.5, "12": 1.75, "14": 2.0, "16": 2.0, "18": 2.5,
    "20": 2.5, "22": 2.5, "24": 3.0, "27": 3.0, "30": 3.5, "33": 3.5, "36": 4.0,
    "39": 4.0, "42": 4.5, "45": 4.5, "48": 5.0, "52": 5.0, "56": 5.5, "60": 5.5,
    "64": 6.0, "68": 6.0, "72": 6.0, "76": 6.0, "80": 6.0, "90": 6.0, "100": 6.0,
    "110": 6.0, "120": 6.0, "125": 6.0, "140": 6.0, "160": 6.0,
}


def to_unicode(val):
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
    try:
        return u_type(val)
    except Exception:
        return str(val).decode("utf-8", "replace")


def resolve_root_dir(hint_file=None):
    """Визначає кореневу папку проєкту (де лежить папка source_standards/)."""
    candidates = []
    if hint_file:
        try:
            d = os.path.dirname(os.path.abspath(to_unicode(hint_file)))
            candidates.append(d)
            candidates.append(os.path.dirname(d))
        except Exception:
            pass
    try:
        pkg_dir = os.path.dirname(os.path.abspath(to_unicode(__file__)))
        candidates.append(os.path.dirname(pkg_dir))
    except Exception:
        pass
    try:
        cwd = os.getcwdu() if hasattr(os, "getcwdu") else os.getcwd()
        candidates.append(os.path.abspath(to_unicode(cwd)))
    except Exception:
        pass
    candidates.append(DEFAULT_BASE_DIR)

    for cand in candidates:
        if cand and os.path.isdir(os.path.join(cand, "source_standards")):
            return cand
    return candidates[0] if candidates else DEFAULT_BASE_DIR


ROOT = resolve_root_dir()
SRC = os.path.join(ROOT, "source_standards")
OUT = os.path.join(ROOT, "data")


def ensure_dir(path):
    if path and not os.path.isdir(path):
        os.makedirs(path)


def read_utf8(path):
    with io.open(path, "r", encoding="utf-8-sig") as f:
        return f.read()


def write_utf8(path, text):
    ensure_dir(os.path.dirname(path))
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(to_unicode(text))


def rel_join(base, rel):
    parts = to_unicode(rel).replace("\\", "/").split("/")
    return os.path.join(base, *parts)


def fmt_num(val):
    f = float(val)
    if abs(f - round(f)) < 1e-6:
        return to_unicode(int(round(f)))
    return u"{0:.4f}".format(f).rstrip(u"0").rstrip(u".")


def load_json(rel_path):
    return json.loads(read_utf8(rel_join(SRC, rel_path)))


def write_csv(rel_path, fieldnames, rows):
    if not fieldnames:
        raise ValueError(u"Empty CSV fieldnames in {0}".format(to_unicode(rel_path)))
    rel_u = to_unicode(rel_path)
    clean_headers = []
    for col in fieldnames:
        col_u = to_unicode(col)
        if not col_u or u";" in col_u or u"\r" in col_u or u"\n" in col_u:
            raise ValueError(u"Invalid CSV header '{0}' in {1}".format(col_u, rel_u))
        clean_headers.append(col_u)

    full_path = rel_join(OUT, rel_path)
    lines = [u";".join(clean_headers)]
    for row_idx, row in enumerate(rows, start=1):
        vals = []
        for col in fieldnames:
            val_u = to_unicode(row.get(col, u""))
            if u";" in val_u or u"\r" in val_u or u"\n" in val_u:
                raise ValueError(
                    u"Invalid character (';' or newline) in CSV {0}, row {1}, column '{2}': {3!r}".format(
                        rel_u, row_idx, to_unicode(col), val_u
                    )
                )
            vals.append(val_u)
        lines.append(u";".join(vals))
    write_utf8(full_path, u"\n".join(lines) + u"\n")


def load_pitch_map():
    pitches = dict(_FALLBACK_COARSE_PITCH)
    threads_dir = os.path.join(SRC, "threads")
    if os.path.isdir(threads_dir):
        for fn in sorted(os.listdir(threads_dir)):
            if not fn.lower().endswith(".json"):
                continue
            try:
                data = load_json("threads/" + fn)
            except Exception:
                continue
            for k, entry in data.get("sizes", {}).items():
                coarse = entry.get("coarsePitchMm") if isinstance(entry, dict) else None
                if coarse is not None:
                    pitches[fmt_num(k)] = float(coarse)
    return pitches