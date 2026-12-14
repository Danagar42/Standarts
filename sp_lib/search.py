# -*- coding: utf-8 -*-
"""
Глобальний швидкий пошук по каталогу StandardParts_SC (v0.19.2).
Підтримує пошук за номером стандарту (ГОСТ/ISO/DIN/EN/АТК), типом виробу,
типорозміром (M20, DN100, 24П, 80×40, Ø159, IPE 200 тощо), тиском PN фланців,
а також синонімами та змішаною розкладкою (кирилиця/латиниця).
Повністю незалежний від WinForms і SpaceClaim API (сумісний з IronPython 2.7).
"""

import re

from sp_lib.core import to_unicode, fmt_decimal_text


FASTENER_KIT_CATEGORY = u"З'єднання кріпленням"

# Синоніми та типові інженерні запити (українська + російська + латиниця)
_BUILDER_SYNONYMS = {
    "hex_bolt": u"болт болти шестигранний шестигранный кріплення крепеж",
    "flange_bolt": u"болт болти фланцевий фланцевый din6921 en1665 буртик",
    "anchor_bolt": u"анкер анкерний фундаментний фундаментный болт 24379 гак плита",
    "eye_bolt": u"рим-болт римболт рым-болт рымболт рим рым болт кільце кольцо такелаж підйом подъем din580",
    "socket_cap_screw": u"гвинт гвинти винт винты циліндричний шестигранник лунка імбус имбус din912",
    "countersunk_screw": u"гвинт винт потайний потайной 17475 10642 din7991 90",
    "set_screw": u"гвинт винт установчий установочный гужон без головки din913 din914 din916",
    "stud": u"шпилька шпильки фланцева корпусна різьбова",
    "power_stud": u"шпилька енергетична проточка осьовий отвір аес тес 9066 20700 26-2040",
    "seismic_anchor": u"анкер анкери сейсмічний сейсмостійкий хімічний розпірний підрізний hilti hst3 hda hit-re",
    "hex_nut": u"гайка гайки шестигранна низька висока фланцева",
    "flange_nut": u"гайка гайки фланцева фланцевая буртик din6923 en1661",
    "cap_nut": u"гайка гайки ковпачкова колпачковая купол 11860 din1587",
    "lock_nut": u"гайка гайки самоконтряща самоконтрящаяся нейлон стопорна din985 iso10511",
    "flat_washer": u"шайба шайби плоска плоская збільшена увеличенная фланцева",
    "spring_washer": u"шайба шайби пружинна пружинная гровер гровера",
    "parallel_key": u"шпонка шпонки призматична призматическая вал 23360 din6885",
    "dowel_pin": u"штифт штифти циліндричний цилиндрический палець 3128 iso2338",
    "circlip": u"кільце кольцо стопорне стопорное зегера seeger 13942 13943 din471 din472",
    "flange": u"фланець фланці фланец фланцы плоский комірцевий воротниковый приварний єврофланець апаратний 1092 28759 9399 22790 лінзова",
    "standalone_gasket": u"прокладка прокладки паронит пароніт снп спіральна спиральная овальна лінзова линзовая rtj 15180 52376 10493",
    "round_pipe": u"труба труби трубы кругла круглая безшовна бесшовная електрозварна электросварная",
    "pipe_elbow": u"відвід відводи отвод отводы коліно колено згин 3d 2d 30753 17375",
    "concentric_reducer": u"перехід переходи переход переходы концентричний концентрический редуктор",
    "eccentric_reducer": u"перехід переходи переход переходы ексцентричний эксцентрический редуктор 17378",
    "pipe_tee": u"трійник трійники тройник тройники відгалуження приварний",
    "elliptical_cap": u"заглушка заглушки еліптична эллиптическая приварна торець колпак 17379",
    "flange_blind": u"заглушка заглушки фланцева фланцевая блін блин диск глухий атк atk 24.200 1092",
    "elliptical_head": u"днище днища еліптичне эллиптическое відбортоване посудина сосуд апарат аппарат 6533",
    "steel_channel": u"швелер швелери швеллер швеллеры прокат балка п-профіль upn",
    "steel_bent_channel": u"швелер швеллер гнутий гнутый холодногнутий 8278 прокат",
    "steel_ibeam": u"двотавр двотаври двутавр двутавры балка балки прокат ipe heb hea монорельс 19425 підвісний",
    "steel_angle": u"кутик кутики кутник уголок уголки рівнополичний нерівнополичний прокат",
    "steel_rect_tube": u"труба профільна профильная квадратна квадратная прямокутна прямоугольная профтруба прокат",
    "steel_bar": u"круг пруток прут стержень вал квадрат шестигранник штаба полоса смуга сортовий прокат 2590 2591 2879 103",
    "rolling_bearing": u"підшипник підшипники подшипник подшипники кульковий шариковый 8338 iso15 6000 6200 6300",
    "instrument_boss": u"бобишка бобышка манометр термометр квпіа кипиа штуцер приварна 260.460 26-260-460 26-2040 2040",
    "pipe_clamp": u"хомут скоба u-болт у-болт кріплення труби 24137",
    "lifting_lug": u"вушко ушко провушина проушина строп такелаж підйом 13716 24.200.01",
    "vessel_lug": u"лапа лапи опора стойка стійка вертикальний апарат посудина 24.200.03",
    "saddle_support": u"сідлова седловая опора горизонтальний апарат посудина ємність 26-2091",
    "branch_nozzle": u"штуцер відгалуження приварний аес тес 24.125.11 34-10-761",
    "ribbed_flat_cap": u"заглушка плоска приварна ребра 34-10-758 34-10-759",
    "anchor_plate": u"плита опорна закладна закладная отвори 4 6 8 аес 1.400-15",
    "tubular_leg_support": u"опора стійка стійкова трубчаста вертикальний апарат 26-2092",
    "skirt_support": u"опора спідниця юбка обичайка вертикальний апарат 26-291",
    "vessel_nozzle_assembly": u"штуцер посудина апарат збірка фланець накладка 26-2001",
    "vessel_manway": u"люк лаз люк-лаз посудина апарат кришка 26-2003",
}

_RE_MULTI_SPACE = re.compile(u"[\\s/\\\\,;:\\(\\)\\[\\]\\u2014\\u2013]+")
_RE_DEC_COMMA = re.compile(u"(\\d),(\\d)")
_RE_DIM_CROSS = re.compile(u"(\\d)\\s*[\\u00d7\\*\\u0445x]\\s*(\\d)")
_RE_CYR_M_NUM = re.compile(u"(^|\\s)[\\u043cm]\\s*(\\d)")
_RE_DN_NUM = re.compile(u"(^|\\s)(?:dn|\\u0434\\u0443|\\u0434\\u043d)\\s*(\\d)")
_RE_PN_NUM = re.compile(u"(^|\\s)(?:pn|\\u0440\\u0443|\\u043f\\u043d)\\s*(\\d)")
_RE_DIAM_SYM = re.compile(u"[\\u00f8\\u00d8]")
_RE_HAS_DIGIT = re.compile(u"\\d")
_RE_ONLY_DIGITS = re.compile(u"^\\d+(?:\\.\\d+)?$")
_RE_STEEL_SUFFIX = re.compile(u"(?:^|\\s)(\\d+(?:\\.\\d+)?)([\\u043f\\u0443\\u0431\\u0448\\u043a])(\\d*)(?=\\s|$)")
_RE_APOSTROPHE = re.compile(u"[\\u2019\\u2018\\u02bc`]")
_RE_EU_PROFILE = re.compile(u"(^|\\s)(ipe|hea|heb|upn)(\\d)")

_JOINT_INTENT_TOKENS = frozenset([
    u"з'єднання", u"зєднання", u"соединение", u"збірка", u"сборка",
])
_JOINT_STRIP_TOKENS = frozenset([
    u"з'єднання", u"зєднання", u"соединение", u"збірка", u"сборка",
    u"фланцеве", u"фланцевое", u"фланцевий", u"фланцевый", u"комплект",
])

_STEEL_LAT_MAP = {
    u"\u043f": u"p",   # п -> p (24П)
    u"\u0443": u"u",   # у -> u (16У)
    u"\u0431": u"b",   # б -> b (20Б1)
    u"\u0448": u"sh",  # ш -> sh (25Ш1)
    u"\u043a": u"k",   # к -> k (30К1)
}


def normalize_search_text(text):
    """
    Приводить довільний текст або запит до уніфікованого нижнього регістру:
    - '6,5' -> '6.5', '80×40' / '80х40' / '80*40' -> '80x40';
    - 'М20' / 'м 20' -> 'm20', 'ДУ 100' / 'ДН100' -> 'dn100', 'РУ 16' / 'ПН4' -> 'pn16' / 'pn4';
    - 'ГОСТ' -> 'gost', 'ДИН'/'ДІН' -> 'din', 'ИСО'/'ІСО' -> 'iso', 'ЕН' -> 'en';
    - прибирає значок Ø та зайві роздільники.
    """
    s = to_unicode(text).lower().strip()
    if not s:
        return u""

    s = _RE_APOSTROPHE.sub(u"'", s)

    s = _RE_DIAM_SYM.sub(u" ", s)
    s = s.replace(u"\u2192", u"x")  # стрілка → у переходах/трійниках
    s = _RE_DEC_COMMA.sub(u"\\1.\\2", s)

    # Повторюємо двічі для потрійних розмірів виду 80×40×4
    s = _RE_DIM_CROSS.sub(u"\\1x\\2", s)
    s = _RE_DIM_CROSS.sub(u"\\1x\\2", s)

    s = _RE_MULTI_SPACE.sub(u" ", s).strip()
    s = _RE_CYR_M_NUM.sub(u"\\1m\\2", s)
    s = _RE_DN_NUM.sub(u"\\1dn\\2", s)
    s = _RE_PN_NUM.sub(u"\\1pn\\2", s)

    s = s.replace(u"\u0433\u043e\u0441\u0442", u"gost")
    s = s.replace(u"\u0434\u0456\u043d", u"din")
    s = s.replace(u"\u0434\u0438\u043d", u"din")
    s = s.replace(u"\u0456\u0441\u043e", u"iso")
    s = s.replace(u"\u0438\u0441\u043e", u"iso")
    s = re.sub(u"(^|\\s)\u0435\u043d(\\s|$)", u"\\1en\\2", s)
    s = _RE_EU_PROFILE.sub(u"\\1\\2 \\3", s)

    s = _RE_MULTI_SPACE.sub(u" ", s).strip()
    return s


def _with_profile_aliases(norm_text):
    """Додає альтернативне написання індексів профілів (24п <-> 24p, 20б1 <-> 20b1)."""
    extras = []
    for m in _RE_STEEL_SUFFIX.finditer(norm_text):
        lat = _STEEL_LAT_MAP.get(m.group(2))
        if lat:
            extras.append(m.group(1) + lat + m.group(3))
    if extras:
        return norm_text + u" " + u" ".join(extras)
    return norm_text


def tokenize_query(query):
    """Розбиває нормалізований пошуковий запит на непорожні токени."""
    norm = normalize_search_text(query)
    if not norm:
        return []
    tokens = []
    for raw in norm.split(u" "):
        tok = raw.strip(u"-.")
        if tok:
            tokens.append(tok)
    return tokens


def _token_matches_words(tok, full_text, words):
    """
    Перевіряє збіг одного токена зі словами запису і повертає бал (0 = не збіглось):
    - точний збіг слова: 40;
    - збіг після дефіса (наприклад '7798' у 'gost-7798-70'): 28;
    - збіг на початку слова: 26;
    - довільний підрядок: 12.
    """
    variants = [tok]
    if len(tok) >= 2 and _RE_HAS_DIGIT.search(tok):
        for cyr_ch, lat_ch in _STEEL_LAT_MAP.items():
            if tok.endswith(lat_ch):
                variants.append(tok[:-len(lat_ch)] + cyr_ch)
            elif cyr_ch in tok:
                variants.append(tok.replace(cyr_ch, lat_ch))

    best = 0
    for v in variants:
        if v not in full_text:
            continue
        for w in words:
            if w == v:
                return 40
            if w.startswith(v):
                if best < 26:
                    best = 26
            elif (u"-" + v) in w:
                if best < 28:
                    best = 28
            elif v in w:
                if best < 12:
                    best = 12
        if best == 0:
            best = 10
    return best


class CatalogSearchIndex(object):
    """
    Дворівневий пошуковий індекс каталогу:
    1) Миттєвий індекс стандартів та віртуальних режимів (із catalog.json).
    2) Лінивий індекс усіх типорозмірів (завантажується один раз при першому запиті).
    """

    def __init__(self, data_manager):
        self.dm = data_manager
        self._std_entries = None
        self._item_entries = None
        self._flange_std_entries = []

    def invalidate(self):
        """Скидає кеш індексу (викликати після оновлення або зміни папки бази)."""
        self._std_entries = None
        self._item_entries = None
        self._flange_std_entries = []

    def _ensure_std_index(self):
        if self._std_entries is not None:
            return
        self._std_entries = []
        self._flange_std_entries = []
        if self.dm is None or not self.dm.is_loaded:
            return

        order_idx = 0
        groups = self.dm.get_groups()
        for grp in groups:
            cats = self.dm.get_categories(grp)
            for cat in cats:
                stds = self.dm.get_standards(cat)
                for std_meta in stds:
                    std_id = to_unicode(std_meta.get("id", u""))
                    std_name = to_unicode(std_meta.get("name", std_id))
                    bkey = str(std_meta.get("builder", ""))
                    syns = _BUILDER_SYNONYMS.get(bkey, u"")

                    raw_text = u" ".join([grp, cat, std_name, std_id, syns])
                    norm_text = _with_profile_aliases(normalize_search_text(raw_text))
                    entry = {
                        "kind": "standard",
                        "group": grp,
                        "category": cat,
                        "std_id": std_id,
                        "std_meta": std_meta,
                        "builder": bkey,
                        "title": std_name,
                        "subtitle": u"{0}  •  {1}".format(cat, grp),
                        "badge": cat,
                        "size": u"",
                        "pipe_label": u"",
                        "pn_label": u"",
                        "joint_mode": False,
                        "_norm": norm_text,
                        "_words": norm_text.split(u" "),
                        "_size_norm": u"",
                        "_order": order_idx,
                    }
                    order_idx += 1
                    self._std_entries.append(entry)

                    if bkey == "flange":
                        self._flange_std_entries.append(entry)
                        j_title = u"Фланцеве з'єднання — " + std_name.split(u"—")[0].strip()
                        j_raw = u" ".join([
                            grp, cat, std_name, std_id, syns,
                            u"фланцеве фланцевое фланцевий фланцевый з'єднання зєднання соединение збірка сборка прокладка кріплення комплект"
                        ])
                        j_norm = normalize_search_text(j_raw)
                        self._std_entries.append({
                            "kind": "flange_joint_std",
                            "group": grp,
                            "category": cat,
                            "std_id": std_id,
                            "std_meta": std_meta,
                            "builder": bkey,
                            "title": j_title,
                            "subtitle": u"Збірка (2 фланці + прокладка + кріплення)  •  " + grp,
                            "badge": u"Збірка",
                            "size": u"",
                            "pipe_label": u"",
                            "pn_label": u"",
                            "joint_mode": True,
                            "_norm": j_norm,
                            "_words": j_norm.split(u" "),
                            "_size_norm": u"",
                            "_order": order_idx,
                        })
                        order_idx += 1

        # Віртуальна категорія «З'єднання кріпленням» (круговий масив)
        if u"Кріплення" in groups:
            fk_raw = (
                u"Кріплення З'єднання кріпленням зєднання соединение крепеж круговий круговой кругове круговое "
                u"по колу масив массив шпильки болти гвинти гайки шайби кришка фланець без фланців"
            )
            fk_norm = normalize_search_text(fk_raw)
            self._std_entries.append({
                "kind": "fastener_kit",
                "group": u"Кріплення",
                "category": FASTENER_KIT_CATEGORY,
                "std_id": u"__fastener_kit__",
                "std_meta": None,
                "builder": "fastener_circle",
                "title": u"З'єднання кріпленням (круговий масив)",
                "subtitle": u"Шпильки / болти / гвинти + гайки + шайби по колу D₁  •  Кріплення",
                "badge": u"Збірка",
                "size": u"",
                "pipe_label": u"",
                "pn_label": u"",
                "joint_mode": False,
                "_norm": fk_norm,
                "_words": fk_norm.split(u" "),
                "_size_norm": u"",
                "_order": order_idx,
            })

    def _ensure_item_index(self):
        self._ensure_std_index()
        if self._item_entries is not None:
            return
        self._item_entries = []
        if self.dm is None or not self.dm.is_loaded:
            return

        item_order = 0
        for std_entry in self._std_entries:
            if std_entry["kind"] != "standard":
                continue
            std_meta = std_entry["std_meta"]
            bkey = std_entry["builder"]
            grp = std_entry["group"]
            cat = std_entry["category"]
            std_id = std_entry["std_id"]
            std_name = std_entry["title"]
            std_short = std_name.split(u"—")[0].strip()
            std_norm = std_entry["_norm"]

            if bkey == "flange":
                pipes, err = self.dm.load_flange_lazy(std_meta)
                if err or not pipes:
                    continue
                for pipe_lbl in pipes:
                    disp_pipe = fmt_decimal_text(pipe_lbl)
                    p_norm = normalize_search_text(pipe_lbl)
                    full_norm = std_norm + u" " + p_norm
                    self._item_entries.append({
                        "kind": "flange_pipe",
                        "group": grp,
                        "category": cat,
                        "std_id": std_id,
                        "std_meta": std_meta,
                        "builder": bkey,
                        "title": u"Фланець {0}".format(disp_pipe),
                        "subtitle": u"{0}  •  {1}".format(std_name, grp),
                        "badge": u"Фланці",
                        "size": u"",
                        "pipe_label": pipe_lbl,
                        "pn_label": u"",
                        "joint_mode": False,
                        "_norm": full_norm,
                        "_words": full_norm.split(u" "),
                        "_size_norm": p_norm,
                        "_primary_norm": p_norm,
                        "_primary_words": p_norm.split(u" "),
                        "_exact_primary": False,
                        "_order": item_order,
                    })
                    item_order += 1
                continue

            rows, err = self.dm.load_standard_rows(std_meta)
            if err or not rows:
                continue

            for row in rows:
                raw_sz = to_unicode(row.get(u"size", u"")).strip()
                if not raw_sz:
                    continue
                disp_sz = fmt_decimal_text(raw_sz)
                extra_bits = [raw_sz]

                if bkey in ("round_pipe", "pipe_elbow", "concentric_reducer", "eccentric_reducer", "pipe_tee", "elliptical_cap", "flange_blind", "standalone_gasket", "pipe_clamp"):
                    dn_v = to_unicode(row.get(u"dn", u"")).strip()
                    d_v = to_unicode(row.get(u"D", row.get(u"D_pipe", u""))).strip()
                    d1_v = to_unicode(row.get(u"D1", u"")).strip()
                    pn_v = to_unicode(row.get(u"pressure", u"")).strip()
                    if dn_v:
                        extra_bits.append(u"dn" + dn_v)
                    if d_v:
                        extra_bits.append(d_v)
                    if d1_v and d1_v != d_v:
                        extra_bits.append(d1_v)
                    if pn_v:
                        extra_bits.append(u"pn" + pn_v)
                elif bkey == "elliptical_head":
                    din_v = to_unicode(row.get(u"D_in", u"")).strip()
                    if din_v:
                        extra_bits.append(din_v)
                        extra_bits.append(u"dn" + din_v)
                elif bkey == "rolling_bearing":
                    code_v = to_unicode(row.get(u"code", u"")).strip()
                    if code_v:
                        extra_bits.append(code_v)
                elif bkey == "parallel_key":
                    b_v = to_unicode(row.get(u"b", u"")).strip()
                    h_v = to_unicode(row.get(u"h", u"")).strip()
                    if b_v and h_v:
                        extra_bits.append(b_v + u"x" + h_v)
                elif bkey == "saddle_support":
                    dv = to_unicode(row.get(u"D_vessel", u"")).strip()
                    if dv:
                        extra_bits.append(dv)
                        extra_bits.append(u"d" + dv)
                elif bkey == "steel_rect_tube":
                    a_v = to_unicode(row.get(u"A", u"")).strip()
                    b_v = to_unicode(row.get(u"B", a_v)).strip()
                    if a_v and b_v:
                        extra_bits.append(a_v + u"x" + b_v)
                elif bkey == "steel_angle":
                    b_big = to_unicode(row.get(u"B", u"")).strip()
                    b_sm = to_unicode(row.get(u"b", u"")).strip()
                    if b_big and b_sm:
                        extra_bits.append(b_big + u"x" + b_sm)
                elif bkey == "steel_bar":
                    d_v = to_unicode(row.get(u"d", u"")).strip()
                    b_v = to_unicode(row.get(u"b", u"")).strip()
                    t_v = to_unicode(row.get(u"t", u"")).strip()
                    if d_v:
                        extra_bits.append(d_v)
                    if b_v and t_v:
                        extra_bits.append(b_v + u"x" + t_v)

                sz_norm = _with_profile_aliases(normalize_search_text(u" ".join(extra_bits)))
                full_norm = std_norm + u" " + sz_norm
                raw_head = raw_sz.split(u"(")[0].split(u"\u2014")[0].strip()
                primary_norm = _with_profile_aliases(normalize_search_text(raw_head))
                self._item_entries.append({
                    "kind": "item",
                    "group": grp,
                    "category": cat,
                    "std_id": std_id,
                    "std_meta": std_meta,
                    "builder": bkey,
                    "title": u"{0}  ({1})".format(disp_sz, std_short),
                    "subtitle": u"{0}  •  {1}".format(std_name, grp),
                    "badge": cat,
                    "size": raw_sz,
                    "pipe_label": u"",
                    "pn_label": u"",
                    "joint_mode": False,
                    "_norm": full_norm,
                    "_words": full_norm.split(u" "),
                    "_size_norm": sz_norm,
                    "_primary_norm": primary_norm,
                    "_primary_words": primary_norm.split(u" ") if primary_norm else [],
                    "_exact_primary": (raw_head == raw_sz),
                    "_order": item_order,
                })
                item_order += 1

    def _search_flange_pn_candidates(self, tokens, pipe_matches):
        """
        Якщо у запиті є токен тиску (наприклад 'pn4', 'pn1.6', '1.6', '6.3'),
        підтягує конкретні рядки PN лише для знайдених фланцевих труб (миттєво через lazy-кеш).
        """
        pn_entries = []
        for entry in pipe_matches[:12]:
            pn_opts = self.dm.get_flange_pn_options_lazy(entry["std_meta"], entry["pipe_label"])
            for pn_lbl, row in pn_opts:
                pn_val = to_unicode(row.get(u"pressure", u"")).strip()
                bolt_val = to_unicode(row.get(u"bolt", u"")).strip()
                pn_bar_s = u""
                try:
                    pn_bar_s = u" pn{0}".format(int(round(float(pn_val.replace(u",", u".")) * 10.0)))
                except Exception:
                    pass
                pn_extra = u"pn{0}{1} {0} m{2} {3}".format(pn_val, pn_bar_s, bolt_val, pn_lbl)
                pn_norm = normalize_search_text(pn_extra)
                full_norm = entry["_norm"] + u" " + pn_norm
                words = full_norm.split(u" ")

                score = 0
                ok = True
                for tok in tokens:
                    sc = _token_matches_words(tok, full_norm, words)
                    if sc <= 0:
                        ok = False
                        break
                    score += sc
                if ok:
                    disp_pipe = fmt_decimal_text(entry["pipe_label"])
                    pn_entries.append((score + 35, {
                        "kind": "flange_pn",
                        "group": entry["group"],
                        "category": entry["category"],
                        "std_id": entry["std_id"],
                        "std_meta": entry["std_meta"],
                        "builder": "flange",
                        "title": u"Фланець {0} — {1}".format(disp_pipe, pn_lbl),
                        "subtitle": entry["subtitle"],
                        "badge": u"Фланці",
                        "size": to_unicode(row.get(u"size", u"")),
                        "pipe_label": entry["pipe_label"],
                        "pn_label": pn_lbl,
                        "joint_mode": False,
                        "_order": entry.get("_order", 0),
                    }))
        return pn_entries

    def search(self, query, active_ctx=None, limit=25):
        """
        Виконує ранжований пошук по стандартах та типорозмірах.
        active_ctx: опційний словник {"std_id": ..., "category": ..., "group": ...} для легкого бусту контексту.
        Повертає список словників результатів (відсортованих за релевантністю).
        """
        tokens = tokenize_query(query)
        if not tokens:
            return []

        self._ensure_item_index()
        ctx = active_ctx or {}
        act_std = to_unicode(ctx.get("std_id", u""))
        act_cat = to_unicode(ctx.get("category", u""))

        has_size_hint = any(
            (_RE_HAS_DIGIT.search(t) is not None)
            and (not (len(t) >= 4 and _RE_ONLY_DIGITS.match(t)))
            for t in tokens
        )
        has_pn_hint = any(t.startswith(u"pn") for t in tokens)
        wants_joint = any(t in _JOINT_INTENT_TOKENS for t in tokens)
        wants_joint_std = wants_joint or (u"прокладка" in tokens)
        flange_tokens = [t for t in tokens if t not in _JOINT_STRIP_TOKENS] if wants_joint else tokens
        flange_non_pn_tokens = [t for t in flange_tokens if not t.startswith(u"pn")]
        stripped_joint_bonus = ((len(tokens) - len(flange_tokens)) * 40 + 30) if wants_joint else 0

        scored = []

        # 1. Пошук серед стандартів та віртуальних збірок
        for entry in self._std_entries:
            norm = entry["_norm"]
            words = entry["_words"]
            total = 0
            matched_all = True
            for tok in tokens:
                sc = _token_matches_words(tok, norm, words)
                if sc <= 0:
                    matched_all = False
                    break
                total += sc
            if not matched_all:
                continue

            if not has_size_hint:
                total += 45
            if entry["kind"] in ("flange_joint_std", "fastener_kit") and wants_joint_std:
                total += 30
            if act_std and entry["std_id"] == act_std:
                total += 12
            elif act_cat and entry["category"] == act_cat:
                total += 6

            scored.append((total, 0, entry))

        # 2. Пошук серед типорозмірів (усіх CSV + фланцевих труб)
        flange_pipe_hits = []
        non_pn_tokens = [t for t in tokens if not t.startswith(u"pn")]

        for entry in self._item_entries:
            norm = entry["_norm"]
            words = entry["_words"]
            sz_norm = entry["_size_norm"]
            sz_words = sz_norm.split(u" ")
            primary_norm = entry.get("_primary_norm", u"")
            primary_words = entry.get("_primary_words", [])

            if entry["kind"] == "flange_pipe":
                if wants_joint:
                    if not flange_tokens:
                        continue
                    check_tokens = flange_non_pn_tokens if (has_pn_hint and flange_non_pn_tokens) else flange_tokens
                else:
                    check_tokens = non_pn_tokens if (has_pn_hint and non_pn_tokens) else tokens
            else:
                check_tokens = tokens

            total = 0
            size_hit_score = 0
            primary_exact_hits = 0
            matched_all = True
            for tok in check_tokens:
                sc = _token_matches_words(tok, norm, words)
                if sc <= 0:
                    matched_all = False
                    break
                total += sc
                if tok in sz_norm or _token_matches_words(tok, sz_norm, sz_words) > 0:
                    sz_sc = _token_matches_words(tok, sz_norm, sz_words)
                    size_hit_score += sz_sc
                if primary_norm and _token_matches_words(tok, primary_norm, primary_words) == 40:
                    primary_exact_hits += 1

            if not matched_all:
                continue

            if entry["kind"] == "flange_pipe":
                flange_pipe_hits.append(entry)
                if has_pn_hint:
                    continue

            if size_hit_score > 0:
                total += 35 + min(40, size_hit_score // 2)
                if primary_exact_hits > 0:
                    total += 25 if entry.get("_exact_primary") else 15
            else:
                if not has_size_hint:
                    continue

            if act_std and entry["std_id"] == act_std:
                total += 18
            elif act_cat and entry["category"] == act_cat:
                total += 8

            emit_entry = entry
            if entry["kind"] == "flange_pipe" and wants_joint:
                emit_entry = dict(entry)
                emit_entry["joint_mode"] = True
                emit_entry["badge"] = u"Збірка"
                if emit_entry["title"].startswith(u"Фланець "):
                    emit_entry["title"] = u"Фланцеве з'єднання " + emit_entry["title"][len(u"Фланець "):]
                total += stripped_joint_bonus

            scored.append((total, 1, emit_entry))

        # 3. Уточнений пошук фланців по тиску PN
        pn_tokens = flange_tokens if wants_joint else tokens
        if flange_pipe_hits and pn_tokens and (has_pn_hint or len(pn_tokens) >= 2):
            pn_scored = self._search_flange_pn_candidates(pn_tokens, flange_pipe_hits)
            for sc_pn, pn_entry in pn_scored:
                if wants_joint:
                    pn_entry["joint_mode"] = True
                    pn_entry["badge"] = u"Збірка"
                    if pn_entry["title"].startswith(u"Фланець "):
                        pn_entry["title"] = u"Фланцеве з'єднання " + pn_entry["title"][len(u"Фланець "):]
                    sc_pn += stripped_joint_bonus
                scored.append((sc_pn + (25 if has_pn_hint else 0), 0, pn_entry))

        scored.sort(key=lambda item: (-item[0], item[1], item[2].get("_order", 999999)))

        limit_i = int(limit)
        if limit_i <= 0:
            return []
        results = []
        seen_keys = set()
        for _, _, entry in scored:
            dedup_key = (
                entry["kind"],
                entry["std_id"],
                entry.get("size", u""),
                entry.get("pipe_label", u""),
                entry.get("pn_label", u""),
                bool(entry.get("joint_mode", False)),
            )
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)
            results.append(entry)
            if len(results) >= limit_i:
                break

        return results


MAX_RECENT_ITEMS = 8
MAX_FAVORITE_ITEMS = 15


def make_quick_item_key(entry):
    """Формує канонічний ключ елемента для списків Нещодавніх та Обраних."""
    if not isinstance(entry, dict):
        return u""
    kind = to_unicode(entry.get("kind", u"")).strip()
    builder = to_unicode(entry.get("builder", u"")).strip()
    std_id = to_unicode(entry.get("std_id", u"")).strip()
    if kind == u"fastener_kit":
        return u"fastener_kit"
    if not std_id:
        return u""
    if kind in (u"flange_pn", u"flange_pipe") or builder == u"flange":
        pipe_lbl = to_unicode(entry.get("pipe_label", u"")).strip()
        pn_lbl = to_unicode(entry.get("pn_label", u"")).strip()
        face_id = to_unicode(entry.get("face_id", u"")).strip()
        mode_tag = u"joint" if bool(entry.get("joint_mode", False)) else u"single"
        return u"flange|{0}|{1}|{2}|{3}|{4}".format(std_id, pipe_lbl, pn_lbl, face_id, mode_tag)
    size_u = to_unicode(entry.get("size", u"")).strip()
    if builder:
        return u"item|{0}|{1}|{2}".format(std_id, builder, size_u)
    return u"item|{0}|{1}".format(std_id, size_u)


def normalize_quick_items(raw_list, max_items):
    """Очищає, дедуплікує та обмежує список збережених елементів швидкого доступу."""
    max_i = int(max_items)
    if not isinstance(raw_list, (list, tuple)) or max_i <= 0:
        return []
    out = []
    seen = set()
    for raw in raw_list:
        if not isinstance(raw, dict):
            continue
        kind = to_unicode(raw.get("kind", u"")).strip()
        title = to_unicode(raw.get("title", u"")).strip()
        if not kind or not title:
            continue
        item = dict(raw)
        key = to_unicode(item.get("key", u"")).strip() or make_quick_item_key(item)
        if not key or key in seen:
            continue
        item["key"] = key
        seen.add(key)
        out.append(item)
        if len(out) >= max_i:
            break
    return out


def push_recent_item(recents, entry, max_items=MAX_RECENT_ITEMS):
    """Додає елемент на початок списку Нещодавніх із дедуплікацією та обмеженням довжини."""
    max_i = int(max_items)
    if max_i <= 0:
        return []
    if not isinstance(entry, dict):
        return normalize_quick_items(recents, max_i)
    kind = to_unicode(entry.get("kind", u"")).strip()
    title = to_unicode(entry.get("title", u"")).strip()
    if not kind or not title:
        return normalize_quick_items(recents, max_i)
    item = dict(entry)
    key = make_quick_item_key(item)
    if not key:
        return normalize_quick_items(recents, max_i)
    item["key"] = key
    cleaned = [it for it in normalize_quick_items(recents, max_i) if it.get("key") != key]
    cleaned.insert(0, item)
    return cleaned[:max_i]


def is_favorite_item(favorites, key):
    """Перевіряє, чи є елемент із канонічним ключем у списку Обраних."""
    k = to_unicode(key).strip()
    if not k or not isinstance(favorites, (list, tuple)):
        return False
    for it in favorites:
        if isinstance(it, dict) and to_unicode(it.get("key", u"")).strip() == k:
            return True
    return False


def toggle_favorite_item(favorites, entry, max_items=MAX_FAVORITE_ITEMS):
    """Додає або прибирає елемент зі списку Обраних. Повертає (new_list, is_added)."""
    base_list = normalize_quick_items(favorites, max_items)
    if not isinstance(entry, dict):
        return (base_list, False)
    item = dict(entry)
    key = make_quick_item_key(item)
    if not key:
        return (base_list, False)
    item["key"] = key
    if is_favorite_item(base_list, key):
        new_list = [it for it in base_list if it.get("key") != key]
        return (new_list, False)
    new_list = [item] + base_list
    return (new_list[:int(max_items)], True)


def build_empty_search_suggestions(favorites, recents, dm=None):
    """Формує об'єднаний список (спочатку ★ Обрані, потім Нещодавні) для порожнього пошуку."""
    valid_stds = None
    if dm is not None and getattr(dm, "is_loaded", False) and getattr(dm, "catalog", None):
        valid_stds = set()
        for cat in dm.catalog.get("categories", []):
            for std_meta in cat.get("standards", []):
                sid = to_unicode(std_meta.get("id", u"")).strip()
                if sid:
                    valid_stds.add(sid)

    def _is_valid(item):
        if valid_stds is None:
            return True
        if to_unicode(item.get("kind", u"")).strip() == u"fastener_kit":
            return True
        return to_unicode(item.get("std_id", u"")).strip() in valid_stds

    out = []
    seen = set()
    for fav in normalize_quick_items(favorites, MAX_FAVORITE_ITEMS):
        if not _is_valid(fav):
            continue
        k = fav["key"]
        if k in seen:
            continue
        seen.add(k)
        emit = dict(fav)
        emit["badge"] = u"★ Обране"
        emit["_quick_kind"] = "favorite"
        out.append(emit)

    for rec in normalize_quick_items(recents, MAX_RECENT_ITEMS):
        if not _is_valid(rec):
            continue
        k = rec["key"]
        if k in seen:
            continue
        seen.add(k)
        emit = dict(rec)
        emit["badge"] = u"Нещодавнє"
        emit["_quick_kind"] = "recent"
        out.append(emit)

    return out