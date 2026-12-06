# -*- coding: utf-8 -*-
"""
Менеджер каталогу (catalog.json + CSV), ліниве індексування фланців
та інженерне форматування списку тиску PN (кріплення M..., товщина b, діаметр D).
"""

import json
import os

from sp_lib.core import (
    HAS_CLR,
    IO,
    to_unicode,
    exc_to_unicode,
    fmt_str_ua,
    read_text_smart,
    get_parsed_faces,
)


FLANGE_FACE_LABELS = {
    u"0": u"0 — Гладкий (без виступу)",
    u"1": u"1 — З'єднувальний виступ",
    u"2": u"2 — Виступ",
    u"3": u"3 — Западина",
    u"4": u"4 — Шип",
    u"5": u"5 — Паз",
    u"6": u"6 — Під лінзову прокладку",
    u"7": u"7 — Під прокладку овального перерізу",
    u"8": u"8 — Шип під фторопластову прокладку",
    u"9": u"9 — Паз під фторопластову прокладку",
}

DEFAULT_GROUP_BY_CATEGORY = {
    u"Болти": u"Кріплення",
    u"Анкерні болти": u"Кріплення",
    u"Гвинти": u"Кріплення",
    u"Шпильки": u"Кріплення",
    u"Гайки": u"Кріплення",
    u"Шайби": u"Кріплення",
    u"Деталі валів": u"Кріплення",
    u"Фланці": u"Трубопроводи та фланці",
    u"Прокладки": u"Трубопроводи та фланці",
    u"Труби": u"Трубопроводи та фланці",
    u"Відводи": u"Трубопроводи та фланці",
    u"Переходи": u"Трубопроводи та фланці",
    u"Трійники": u"Трубопроводи та фланці",
    u"Заглушки": u"Трубопроводи та фланці",
    u"Штуцери": u"Трубопроводи та фланці",
    u"Днища": u"Трубопроводи та фланці",
    u"Швелери": u"Металопрокат",
    u"Двотаври": u"Металопрокат",
    u"Кутики": u"Металопрокат",
    u"Профільні труби": u"Металопрокат",
    u"Сортовий прокат": u"Металопрокат",
    u"Опори апаратів": u"Обладнання",
    u"Опорні плити": u"Обладнання",
    u"Штуцери та люки": u"Обладнання",
    u"Бобишки та хомути": u"Обладнання",
    u"Такелажні вушка": u"Обладнання",
    u"Підшипники кочення": u"Обладнання",
}


def _infer_category_group(cat_entry):
    """Повертає назву розділу (group) для категорії з підтримкою старих catalog.json."""
    g = to_unicode(cat_entry.get("group", u"")).strip()
    if g:
        return g
    cat_name = to_unicode(cat_entry.get("category", u"")).strip()
    return DEFAULT_GROUP_BY_CATEGORY.get(cat_name, u"Кріплення")


def _path_join(a, b):
    if HAS_CLR and IO is not None:
        return IO.Path.Combine(to_unicode(a), to_unicode(b))
    return os.path.join(to_unicode(a), to_unicode(b))


def _file_exists(p):
    if HAS_CLR and IO is not None:
        return IO.File.Exists(p)
    return os.path.isfile(p)


def _format_flange_pn_base(row):
    """
    Формує зрозумілий інженерний підпис для вибору тиску фланця замість неінформативного 'Ряд 1/2':
    наприклад: '4 МПа — 12×M27, b=36, D=375'
    """
    pn_str = fmt_str_ua(row.get(u"pressure", u""))
    n_str = fmt_str_ua(row.get(u"n", u""))
    bolt_str = fmt_str_ua(row.get(u"bolt", u""))
    b_str = fmt_str_ua(row.get(u"b", u""))
    d_str = fmt_str_ua(row.get(u"D", u""))

    details = []
    if n_str and bolt_str:
        details.append(u"{0}×M{1}".format(n_str, bolt_str))
    elif n_str:
        d_hole = fmt_str_ua(row.get(u"d", u""))
        if d_hole:
            details.append(u"{0}×Ø{1}".format(n_str, d_hole))
    if b_str:
        details.append(u"b={0}".format(b_str))
    if d_str:
        details.append(u"D={0}".format(d_str))

    if details:
        return u"{0} МПа — {1}".format(pn_str, u", ".join(details))
    return u"{0} МПа".format(pn_str)


def _build_flange_pn_options_from_rows(matched_rows):
    """
    Перетворює список рядків однієї труби в [(display_label, row), ...].
    Якщо два рядки мають однаковий базовий підпис (рідкісний випадок відмінності лише за h4 або D1),
    автоматично додає уточнення, щоб у списку не було однакових пунктів.
    """
    base_labels = [_format_flange_pn_base(r) for r in matched_rows]
    counts = {}
    for lbl in base_labels:
        counts[lbl] = counts.get(lbl, 0) + 1

    opts = []
    used = set()
    for lbl, row in zip(base_labels, matched_rows):
        final_lbl = lbl
        if counts.get(lbl, 0) > 1:
            h4_str = fmt_str_ua(row.get(u"h4", u""))
            d1_str = fmt_str_ua(row.get(u"D1", u""))
            bore_str = fmt_str_ua(row.get(u"bore", u""))
            cand = u"{0}, h₄={1}".format(lbl, h4_str) if h4_str else u""
            if cand and cand not in used:
                final_lbl = cand
            elif d1_str and (u"{0}, D₁={1}".format(lbl, d1_str) not in used):
                final_lbl = u"{0}, D₁={1}".format(lbl, d1_str)
            elif bore_str:
                final_lbl = u"{0}, Ø{1}".format(lbl, bore_str)
        used.add(final_lbl)
        opts.append((final_lbl, row))
    return opts


def get_flange_pipe_options(rows):
    """Повертає впорядкований список унікальних міток труб (pipe_label) з рядків каталогу фланців."""
    pipes = []
    seen = set()
    for row in (rows or []):
        lbl = to_unicode(row.get(u"pipe_label", u"")).strip()
        if lbl and lbl not in seen:
            seen.add(lbl)
            pipes.append(lbl)
    return pipes


def get_flange_pn_options(rows, pipe_label):
    """Повертає список кортежів (display_label, row_dict) для обраної труби."""
    target = to_unicode(pipe_label).strip()
    matched = [r for r in (rows or []) if to_unicode(r.get(u"pipe_label", u"")).strip() == target]
    return _build_flange_pn_options_from_rows(matched)


def get_flange_face_options(row):
    """Повертає список доступних виконань ущільнювальної поверхні: [(face_id, display_label), ...]."""
    opts = [(u"0", FLANGE_FACE_LABELS[u"0"])]
    if not row:
        return opts
    faces_dict = get_parsed_faces(row)
    if isinstance(faces_dict, dict):
        for fid in sorted(faces_dict.keys(), key=lambda k: int(k)):
            fid_str = to_unicode(fid).strip()
            if fid_str == u"0":
                continue
            opts.append((fid_str, FLANGE_FACE_LABELS.get(fid_str, fid_str)))
    return opts


def resolve_flange_row(rows, pipe_label, pn_label=None):
    """Знаходить рядок фланця за міткою труби та опційною міткою тиску."""
    pn_opts = get_flange_pn_options(rows, pipe_label)
    if not pn_opts:
        return None
    if pn_label is None or to_unicode(pn_label).strip() == u"":
        return pn_opts[0][1]
    target_pn = to_unicode(pn_label).strip()
    for lbl, row in pn_opts:
        if lbl == target_pn:
            return row
    return None


class DataManager(object):
    def __init__(self, base_dir):
        self.base_dir = to_unicode(base_dir)
        self.data_dir = _path_join(self.base_dir, u"data")
        self.catalog = {}
        self.is_loaded = False
        self.status_message = u""
        self._csv_cache = {}
        self._csv_headers = {}
        self._flange_lazy_cache = {}
        self.reload(self.base_dir)

    def reload(self, new_base_dir=None):
        if new_base_dir is not None:
            self.base_dir = to_unicode(new_base_dir)
        self.data_dir = _path_join(self.base_dir, u"data")
        self.catalog = {}
        self.is_loaded = False
        self._csv_cache = {}
        self._csv_headers = {}
        self._flange_lazy_cache = {}

        cat_path = _path_join(self.data_dir, u"catalog.json")
        if not _file_exists(cat_path):
            self.status_message = u"Не знайдено файл каталогу: " + cat_path
            return

        try:
            txt = read_text_smart(cat_path)
            parsed = json.loads(txt)
            if not isinstance(parsed, dict) or "categories" not in parsed:
                self.status_message = u"Некоректна структура catalog.json (відсутнє поле categories)."
                return
            self.catalog = parsed
            self.is_loaded = True
            self.status_message = u"Каталог завантажено."
        except Exception as ex:
            self.status_message = u"Помилка читання catalog.json: " + exc_to_unicode(ex)

    def get_groups(self):
        """Повертає впорядкований список унікальних розділів (груп) каталогу."""
        if not self.is_loaded:
            return []
        groups = []
        seen = set()
        for c in self.catalog.get("categories", []):
            g = _infer_category_group(c)
            if g and g not in seen:
                seen.add(g)
                groups.append(g)
        return groups

    def get_categories(self, group_name=None):
        """Повертає категорії каталогу (усі або відфільтровані за розділом group_name)."""
        if not self.is_loaded:
            return []
        target_g = to_unicode(group_name).strip() if group_name is not None else u""
        result = []
        for c in self.catalog.get("categories", []):
            if target_g and _infer_category_group(c) != target_g:
                continue
            result.append(to_unicode(c.get("category", u"")))
        return result

    def get_group_for_category(self, cat_name):
        """Знаходить назву розділу для вказаної категорії."""
        target = to_unicode(cat_name).strip()
        if self.is_loaded:
            for c in self.catalog.get("categories", []):
                if to_unicode(c.get("category", u"")).strip() == target:
                    return _infer_category_group(c)
        return DEFAULT_GROUP_BY_CATEGORY.get(target, u"Кріплення")

    def get_standards(self, cat_name):
        if not self.is_loaded:
            return []
        target = to_unicode(cat_name)
        for c in self.catalog.get("categories", []):
            if to_unicode(c.get("category", u"")) == target:
                return c.get("standards", [])
        return []

    def _resolve_csv_path(self, std_meta):
        rel_csv = to_unicode(std_meta.get("csv_file", u"")).replace(u"/", os.sep).replace(u"\\", os.sep)
        if not rel_csv:
            return (u"", u"")
        return (rel_csv, _path_join(self.data_dir, rel_csv))

    def get_standard_headers(self, std_meta):
        _, csv_path = self._resolve_csv_path(std_meta)
        return self._csv_headers.get(csv_path, [])

    def load_standard_rows(self, std_meta):
        rel_csv, csv_path = self._resolve_csv_path(std_meta)
        if not rel_csv:
            return ([], u"У catalog.json не вказано csv_file для стандарту.")

        if csv_path in self._csv_cache:
            return (self._csv_cache[csv_path], None)

        if not _file_exists(csv_path):
            return ([], u"Не знайдено таблицю стандарту: " + rel_csv)

        try:
            txt = read_text_smart(csv_path)
            raw_lines = txt.splitlines()

            header_line = None
            data_start = 0
            for idx, ln in enumerate(raw_lines):
                s = ln.strip()
                if s and not s.startswith(u"#"):
                    header_line = s
                    data_start = idx + 1
                    break

            if header_line is None:
                return ([], u"Таблиця стандарту порожня: " + rel_csv)

            delim = u";" if u";" in header_line else u","
            headers = [h.strip() for h in header_line.split(delim)]
            if u"size" not in headers:
                return ([], u"У таблиці {0} відсутня обов'язкова колонка 'size'.".format(rel_csv))

            num_headers = len(headers)
            strip_fn = type(header_line).strip
            rows = []
            for line_num, ln in enumerate(raw_lines[data_start:], start=data_start + 1):
                s = ln.strip()
                if not s or s.startswith(u"#"):
                    continue
                vals = list(map(strip_fn, s.split(delim)))
                if len(vals) < num_headers:
                    return ([], u"Неповний рядок #{0} у файлі {1}.".format(line_num, rel_csv))
                row = dict(zip(headers, vals))
                if not row.get(u"size", u""):
                    continue
                rows.append(row)

            if not rows:
                return ([], u"Таблиця стандарту не містить рядків: " + rel_csv)

            self._csv_headers[csv_path] = headers
            self._csv_cache[csv_path] = rows
            return (rows, None)
        except Exception as ex:
            return ([], u"Помилка читання CSV ({0}): {1}".format(rel_csv, exc_to_unicode(ex)))

    def load_flange_lazy(self, std_meta):
        """
        Ліниве індексування каталогу фланців: один прохід із мінімальними алокаціями,
        розбір у dict виконується лише для 4-12 рядків обраної труби.
        """
        rel_csv, csv_path = self._resolve_csv_path(std_meta)
        if not rel_csv:
            return ([], u"У catalog.json не вказано csv_file для стандарту.")

        cached = self._flange_lazy_cache.get(csv_path)
        if cached is not None:
            return (cached["pipes"], None)

        if not _file_exists(csv_path):
            return ([], u"Не знайдено таблицю стандарту: " + rel_csv)

        try:
            txt = read_text_smart(csv_path)
            raw_lines = txt.splitlines()

            header_line = None
            data_start = 0
            for idx, ln in enumerate(raw_lines):
                s = ln.strip()
                if s and not s.startswith(u"#"):
                    header_line = s
                    data_start = idx + 1
                    break

            if header_line is None:
                return ([], u"Таблиця стандарту порожня: " + rel_csv)

            delim = u";" if u";" in header_line else u","
            headers = [h.strip() for h in header_line.split(delim)]
            if u"size" not in headers or u"pipe_label" not in headers:
                return ([], u"У таблиці {0} відсутні обов'язкові колонки 'size'/'pipe_label'.".format(rel_csv))

            pipe_col = headers.index(u"pipe_label")
            pipes = []
            raw_by_pipe = {}

            if pipe_col == 1:
                # Швидкий шлях без створення тимчасового списку split() на кожному рядку
                for ln in raw_lines[data_start:]:
                    if not ln or ln[0] == u"#":
                        continue
                    i1 = ln.find(delim)
                    if i1 < 0:
                        continue
                    i2 = ln.find(delim, i1 + 1)
                    lbl = (ln[i1 + 1:i2] if i2 >= 0 else ln[i1 + 1:]).strip()
                    if not lbl:
                        continue
                    grp = raw_by_pipe.get(lbl)
                    if grp is None:
                        pipes.append(lbl)
                        raw_by_pipe[lbl] = [ln]
                    else:
                        grp.append(ln)
            else:
                max_split = pipe_col + 1
                for ln in raw_lines[data_start:]:
                    if not ln or ln[0] == u"#":
                        continue
                    parts = ln.split(delim, max_split)
                    if len(parts) <= pipe_col:
                        continue
                    lbl = parts[pipe_col].strip()
                    if not lbl:
                        continue
                    grp = raw_by_pipe.get(lbl)
                    if grp is None:
                        pipes.append(lbl)
                        raw_by_pipe[lbl] = [ln]
                    else:
                        grp.append(ln)

            if not pipes:
                return ([], u"Таблиця фланців не містить коректних рядків: " + rel_csv)

            self._csv_headers[csv_path] = headers
            self._flange_lazy_cache[csv_path] = {
                "headers": headers,
                "delim": delim,
                "strip_fn": type(header_line).strip,
                "pipes": pipes,
                "raw_by_pipe": raw_by_pipe,
                "parsed_by_pipe": {}
            }
            return (pipes, None)
        except Exception as ex:
            return ([], u"Помилка читання CSV фланців ({0}): {1}".format(rel_csv, exc_to_unicode(ex)))

    def get_flange_pn_options_lazy(self, std_meta, pipe_label):
        """Розбирає й кешує рядки PN тільки для однієї обраної труби."""
        _, csv_path = self._resolve_csv_path(std_meta)
        entry = self._flange_lazy_cache.get(csv_path)
        if entry is None:
            return []

        target = to_unicode(pipe_label).strip()
        parsed_cache = entry["parsed_by_pipe"]
        if target in parsed_cache:
            return parsed_cache[target]

        raw_lines = entry["raw_by_pipe"].get(target, [])
        headers = entry["headers"]
        num_headers = len(headers)
        delim = entry["delim"]
        strip_fn = entry["strip_fn"]

        matched = []
        for ln in raw_lines:
            vals = list(map(strip_fn, ln.strip().split(delim)))
            if len(vals) < num_headers:
                continue
            matched.append(dict(zip(headers, vals)))

        opts = _build_flange_pn_options_from_rows(matched)
        parsed_cache[target] = opts
        return opts