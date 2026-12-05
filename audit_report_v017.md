# Детальний аудит StandardParts_SC v0.17.0

> [!IMPORTANT]
> Аудит проведено методом read-only інспекції всієї кодової бази (`spaceclaim_standard_parts_generator.py`, `build_data.py`, `data_builders/*.py`, `sp_lib/*.py`, `source_standards/**/*.json`, `data/catalog.json`, усі 103 CSV-таблиці / 2 900 рядків та `tests/*.py`) із незалежною верифікацією кожної знахідки проти коду, векторної математики та таблиць стандартів.

## Зведена статистика

| Рівень критичності | Кількість | Основні категорії |
| :--- | :---: | :--- |
| **Critical** | **8** | Інвертовані 3D-базиси, роз'єднані тіла, падіння ядра, колізії болтів і прокладок |
| **High** | **13** | Помилки пошуку, ACIS-копланарність, неавтентичні стандарти, UI/DPI/стан, 2D-ескізи |
| **Medium** | **11** | Відхилення таблиць, топологія, ліміти контролів, кешування, IronPython 2.7 / GDI+ ресурси |
| **Low** | **5** | Ранжування пошуку, Z-орієнтація прокладок, гібридизація ключів `S`, сліпі зони тестів |
| **Усього підтверджено** | **37** | **2 хибні спрацювання відхилено** верифікатором |

### Відхилені / відкалібровані зауваження під час верифікації
- **Відхилено:** припущення про відсутність `M39`/`M45` у `source_standards/washers/iso-7089.json` та `data/washers/iso-7089.csv` (обидва розміри присутні, 23 рядки).
- **Відхилено:** виступ шайби за зовнішній діаметр `D` на `gost-28759-3-90` `D2400_PN1.6` (підтверджено лише для `D600_PN4` та `D800_PN4`).
- **Перекалібровано:** баги пошуку (`0 hits`) знижено з `Critical` до **`High`** (відмова функціоналу без падіння застосунку чи пошкодження 3D-геометрії).

---

## 🔴 CRITICAL (8)

### [C1] Інвертований базис `LocalFrame(o, lf.y, lf.x)` (`y_local = -lf.z`) ламає 4 3D-білдери
- **Файли:** [builders.py](file:///d:/Розробка/StandartsBase/sp_lib/builders.py#L113), [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L559), [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L787), [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L831), [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L908-L928)
- **Суть:** У `LocalFrame.__init__` обчислюється `self.y = z × x`. Передача `z_axis = lf.y = (0,1,0)` і `x_hint = lf.x = (1,0,0)` дає `self.y = (0,0,-1) = -lf.z` (протилежно до коментарів у коді):
  - `build_saddle_support`: оббігайка (`wrap_sheet`) та підкладка (`pad`) опиняються перевернутими **над** корпусом апарата (`Z > h_c`, повітряний зазор >600 мм для `D=1200`).
  - `build_vessel_lug`: ребра (`rib1`, `rib2`) витягуються вниз у `Z ∈ [-H, -s_base]`, розриваючи опору-лапу на 3 незв'язані тіла.
  - `build_lifting_lug`: вушко витягується в `-Z` крізь підкладку (`pad`).
  - `build_parallel_key` (Вик. A): будується в `Z ∈ [-L, 0]` протилежно до Вик. B (`Z ∈ [0, +L]`).
- **Виправлення:** Додати хелпер `lf.xz_plane_frame()` → `LocalFrame(o, (-lf.y[0], -lf.y[1], -lf.y[2]), lf.x)` (тоді `y_local = (-lf.y) × lf.x = +lf.z`) і застосувати в усіх 4 білдерах.

### [C2] `build_anchor_bolt` (Тип 1.1 з гаком): згин крутиться вгору від хвоста + падіння ядра на малих `L`
- **Файли:** [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L473-L497), [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L514), [ui.py](file:///d:/Розробка/StandartsBase/sp_lib/ui.py#L339)
- **Суть:**
  - `lf_arc` має `z = +lf.y, x = -lf.x` → `y = +lf.z`. Обертання на `+π/2` (`revolve_disk_arc`) загинає дугу **вгору** до `z_bend + r_bend`, тоді як хвіст `tail_b` розташований на `z_bend - r_bend` (розрив 45 мм на M30).
  - UI дозволяє `L >= 5 мм`; при малих `L` `z_bend > l_top` (`z0=80 > z1=2` на M48 при `L=5`) викликає `ValueError` у `Geo.cylinder`, або гак/анкерна плита опиняються вище площини `Z = 0`.
- **Виправлення:** Передати `z_axis = -lf.y`, `x_hint = -lf.x` у `lf_arc`; перевіряти мінімальну довжину `L` в UI та білдері (`l_emb >= r_bend + r_sh + 2*d` для гака, `l_emb >= nut_m + pt + 2*d` для плити).

### [C3] Прогалини перед-валідації UI викликають падіння ядра на СНП-прокладках та еліптичних днищах
- **Файли:** [ui.py](file:///d:/Розробка/StandartsBase/sp_lib/ui.py#L374), [ui.py](file:///d:/Розробка/StandartsBase/sp_lib/ui.py#L875-L944), [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L151-L170), [builders.py](file:///d:/Розробка/StandartsBase/sp_lib/builders.py#L1597)
- **Суть:** `num_wall_t.Minimum = 0.5` залишає кнопку «Побудувати» активною для:
  - `standalone_gasket` (`shape="spiral"`): при `t <= 0.6` виходить `t_ring <= 0`, що викликає `ValueError` у `FULL` або самоперетинний профіль у `FEA`.
  - `elliptical_head`: при `T = 0.5` спрацьовує `if t_val <= 0.5: raise ValueError` у `builders.py:1597`.
- **Виправлення:** Додати нижні межі в `_validate_wall_thickness` (`t >= 2.0` для СНП, `T >= 2.0` для днищ) та захист `0 < t_ring < t_val` у `build_standalone_gasket`.

### [C4] `ГОСТ 12820-80` та `ГОСТ 12821-80` DN 200 PN 2.5 МПа: `bolt=27 > d=26` (інтерференція болта з отвором)
- **Файли:** [flange_catalog.json](file:///d:/Розробка/StandartsBase/source_standards/flanges/flange_catalog.json), [gost-12820-80.csv](file:///d:/Розробка/StandartsBase/data/flanges/gost-12820-80.csv#L191-L192), [gost-12821-80.csv](file:///d:/Розробка/StandartsBase/data/flanges/gost-12821-80.csv#L222-L223), [piping.py](file:///d:/Розробка/StandartsBase/data_builders/piping.py#L719), [assembly.py](file:///d:/Розробка/StandartsBase/sp_lib/assembly.py#L818-L917)
- **Суть:** 4 записи (`12820/12821:2.5:200:-:1/2`) мають `d=26, bolt=27` замість `M24` (`bolt=24`), що дає перекриття тіл 1.0 мм у збірці `build_flange_joint`.
- **Виправлення:** Виправити `bolt: 27 -> 24` у `flange_catalog.json` та `_patch_flange_catalog_typos`, додати перевірку `bolt < d_hole` у генератор даних та `build_flange_joint`.

### [C5] `ГОСТ 12821-80` DN 1600 PN 0.1 та 0.25 МПа: перевернутий комір (`Dm=1616 < Dn=1628`)
- **Файли:** [flange_catalog.json](file:///d:/Розробка/StandartsBase/source_standards/flanges/flange_catalog.json), [gost-12821-80.csv](file:///d:/Розробка/StandartsBase/data/flanges/gost-12821-80.csv#L427-L428), [piping.py](file:///d:/Розробка/StandartsBase/data_builders/piping.py#L733)
- **Суть:** Кореневий діаметр коміра (`Dm=1616`) менший за діаметр приварного кінця (`Dn=1628`) на 12 мм, утворюючи піднутрення замість конуса.
- **Виправлення:** Виправити `Dn`/`Dm` у `flange_catalog.json` та додати інваріант `bore < Dn_end <= Dm < D1 - d_hole` у `piping.py:733`.

### [C6] 32 рядки фланців з OCR-помилками Вик. 8/9 (`D3/D5 < bore`) + `get_gasket_spec` ігнорує `bore`
- **Файли:** [flange_catalog.json](file:///d:/Розробка/StandartsBase/source_standards/flanges/flange_catalog.json), [gost-12820-80.csv](file:///d:/Розробка/StandartsBase/data/flanges/gost-12820-80.csv), [gost-12821-80.csv](file:///d:/Розробка/StandartsBase/data/flanges/gost-12821-80.csv), [assembly.py](file:///d:/Розробка/StandartsBase/sp_lib/assembly.py#L239), [assembly.py](file:///d:/Розробка/StandartsBase/sp_lib/assembly.py#L353-L355)
- **Суть:** На `DN 225` (PN 0.1–0.6) записано `D3=D5=225` (замість `255`), на `DN 300` (PN 1.0–16.0) — `D3=D5=242` (замість `342`). Оскільки `assembly.py:239` обчислює `def_din = d3 if (d3 >= d5 and d3 < d6) else max(bore, d5)`, прокладка за замовчуванням перекриває прохідний отвір труби (44.6% площі на DN 300).
- **Виправлення:** Пропатчити `225 -> 255` та `242 -> 342` у `flange_catalog.json` і `_patch_flange_catalog_typos`, додати перевірку `D3/D5 >= bore`, змінити `assembly.py:239` на `max(bore, d3, d5)`.

### [C7] Окремі прокладки фізично не сідають у фланці `ГОСТ 12820/12821`
- **Файли:** [piping_extra.py](file:///d:/Розробка/StandartsBase/data_builders/piping_extra.py#L478-L522), [gost-15180-86-bg.csv](file:///d:/Розробка/StandartsBase/data/gaskets/gost-15180-86-bg.csv), [rtj-gost-12815-7.csv](file:///d:/Розробка/StandartsBase/data/gaskets/rtj-gost-12815-7.csv), [lens-gost-10493.csv](file:///d:/Розробка/StandartsBase/data/gaskets/lens-gost-10493.csv)
- **Суть:**
  - `gost-15180-86-bg.csv`: об'єднує Вик. Б (виступ-западина) і Вик. В (шип-паз) в одну таблицю; усі 17/17 рядків не входять у паз Вик. 5 (`d_in < D5`), а DN 500 PN 4.0 перевищує `D6` Вик. 3 (`583 > 576`).
  - `rtj-gost-12815-7.csv`: містить дюймові діаметри ASME B16.20 (`34.1..323.9 мм`) замість метричних `D8` ГОСТ 12815 Вик. 7 (`35..380 мм`, похибка до 12.4 мм) + 2 відсутні в каталозі рядки `DN 350/400 PN 16`.
  - `lens-gost-10493.csv`: `PN=16` (замість `PN 20..100` МПа за ГОСТ 10493-81), а `d_mid1 > D7` фланців Вик. 6 на всіх 12/12 рядках.
- **Виправлення:** Розділити `gost-15180-86-b` і `gost-15180-86-v`; привести RTJ та лінзові таблиці у відповідність до ГОСТ 12815 Вик. 7 / ГОСТ 10493-81 (або виділити ASME B16.20 окремо).

### [C8] Сідлові опори `ОСТ 26-2091-93`: база вужча за 120° хорду (11/11 рядків) + отвори під стінкою
- **Файли:** [equipment.py](file:///d:/Розробка/StandartsBase/data_builders/equipment.py#L36-L48), [ost-26-2091-93.csv](file:///d:/Розробка/StandartsBase/data/equipment/ost-26-2091-93.csv), [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L885-L905)
- **Суть:**
  - На всіх 11 рядках `B_width = 0.85 * D < 2 * (0.5*D + s_pad) * sin(60°)` — оббігайка виступає за ребра й опорну плиту в повітрі до 48.7 мм на сторону.
  - Для `D=400, 500, 600` (`n_bolts=2`) анкерні отвори на `y=0` опиняються безпосередньо під центральною стінкою `web` і частково заповнюються нею (`z >= s_base - 0.5`).
- **Виправлення:** Замінити таблицю на автентичні розміри ОСТ 26-2091-93 (`B_width > chord`) і винести анкерні отвори з площини `y=0` (4 болти або зміщення/виріз).

---

## 🟠 HIGH (13)

1. **[H1] Глобальний пошук повертає `0` результатів на 4 класах запитів** — [search.py](file:///d:/Розробка/StandartsBase/sp_lib/search.py#L69), [search.py](file:///d:/Розробка/StandartsBase/sp_lib/search.py#L267-L289), [search.py](file:///d:/Розробка/StandartsBase/sp_lib/search.py#L534-L576)
   - `«фланцеве з'єднання ду100»` / `«з'єднання en 1092 dn100 pn16»` → `0 hits` (гілка `wants_joint` у рядках 573–575 — мертвий код, оскільки токени `з'єднання/фланцеве` не відсікаються при пошуку `flange_pipe`);
   - `«круговий масив»` → `0 hits` (`fk_raw` містить лише `«кругове»` без `«круговий»`);
   - `«20b1»` → `0 hits` (`_RE_STEEL_SUFFIX` захоплює лише 1 цифру `(\d)` замість `(\d+)`);
   - `«ipe200»` / `«hea200»` / `«upn160»` → `0 hits` (немає нормалізації без пробілу).
2. **[H2] `build_eye_bolt`: комірець прорізає боки тора на всіх 27/27 рядках + копланарний зріз `Z=0`** — [builders.py](file:///d:/Розробка/StandartsBase/sp_lib/builders.py#L1038-L1056)
   - На `z_col_top` ширина тора менша за `r_neck = 0.90*r_wire`, тож верх комірця виступає на `1.49..8.96 мм` по `±Y`; на 7 рядках `trim_cyl` має нульове перекриття на `Z=0`. Фікс: `z_col_top = z_center - r_ring`, поріг `< -1e-4`.
3. **[H3] Копланарні булеві операції без перекриття та сходинки циліндрів на торах** — [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L105-L115), [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L496), [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L750-L751), [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L912-L919)
   - Нульове осьове перекриття в `build_eccentric_reducer`, збіг поверхонь `R=r_cradle` / `y=±0.5*l_base` у `build_saddle_support`, та `+1.0 мм` виступ прямих циліндрів за дотичні площини торів у `build_pipe_clamp` і `build_anchor_bolt`.
4. **[H4] `build_instrument_boss` (`angled45`): помилковий `LocalFrame`, проріз різьби та невірний стандарт** — [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L710-L730), [equipment.py](file:///d:/Розробка/StandartsBase/data_builders/equipment.py#L117-L178)
   - Рядок 724 ігнорує `lf.z[0]`/`lf.z[1]`; `h_len >= h_thr + 10` дозволяє зрізу 45° розрізати різьбовий отвір (для `G1` потрібно `>= 75.25 мм`); `АТК 26-18-5-93` — це поворотні заглушки (обтюратори), а не бобишки (правильно: `ОСТ 26.260.460-99 / ОСТ 26-2040-96`).
5. **[H5] Фланці посудин `ГОСТ 28759.2-90` / `28759.3-90`: неавтентичні таблиці, неіснуючий `PN 0.6` і виступ шайб** — [piping_extra.py](file:///d:/Розробка/StandartsBase/data_builders/piping_extra.py#L186-L258)
   - У `28759.3` є неіснуючий `PN 0.6` і відсутній `PN 1.0`; на `D600_PN4` (`760+66 > 825`) і `D800_PN4` (`980+72 > 1050`) шайби виступають за `D`; 17 рядків звертаються до відсутніх шпильок M33/M39/M45 у `gost-9066-75.csv`.
6. **[H6] Дрейф пайплайна `source_standards/*.json` vs `data_builders/*.py`** — усі модулі `data_builders/*.py`
   - Через `if not os.path.isfile(src_path):` `gost-8509-93.csv` втрачає 5 типорозмірів із Python (`62` vs `57`), тоді як у JSON є 18 автентичних ГОСТ-рядків (`26020-83`, `8240-97`, `17375-2001`), яких немає у `data_builders`.
7. **[H7] `ISO 10642` M24: кут потайної головки 56.4° замість 90°** — [fasteners_extra.py](file:///d:/Розробка/StandartsBase/data_builders/fasteners_extra.py#L157), [iso-10642.csv](file:///d:/Розробка/StandartsBase/data/screws/iso-10642.csv#L12)
   - `d=24, dk=39, k=14` дає `2*atan(7.5/14) = 56.4°`.
8. **[H8] Заглушки `АТК 24.200.02-90`: 14/28 рядків змішані з `EN 1092-1`** — [piping.py](file:///d:/Розробка/StandartsBase/data_builders/piping.py#L105-L134), [atk-24-200-02-90.csv](file:///d:/Розробка/StandartsBase/data/fittings/atk-24-200-02-90.csv)
   - Невідповідність `D` і `D2` до ГОСТ 12815-80 (помилка `D2` до 61 мм на PN 4.0 DN 200–400).
9. **[H9] Витік сирих англійських колонок CSV, дублікати `h = ...` та обрізання в «ЕСКІЗ ТА РОЗМІРИ»** — [ui.py](file:///d:/Розробка/StandartsBase/sp_lib/ui.py#L1255-L1300)
   - Усі 15 нових білдерів потрапляють у фолбек-форматер, виводячи `bolt_type`, `load_kn`, `D_vessel`, `d_mid1`, дубльоване `h = ... • h = ...` (`cap_nut`/`lock_nut`), `S` для товщини `circlip`, не оновлюючи `t` прокладки з `num_wall_t` і обрізаючи текст по висоті.
10. **[H10] Ігнорування `def_len` із CSV + тихий clamp довжини у білдерах** — [ui.py](file:///d:/Розробка/StandartsBase/sp_lib/ui.py#L1499-L1507), [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L401), [core.py](file:///d:/Розробка/StandartsBase/sp_lib/core.py#L299-L322)
    - UI не підтягує `row["def_len"]`, а `make_part_group_name` підписує компонент необрізаною довжиною UI, поки білдер тихо змінює `length` (напр., `Шпонка_50x28x45` для 3D-тіла `54 мм`).
11. **[H11] High-DPI (125% / 150%) обрізання й накладання контролів + обрізання плейсхолдера на 100% DPI** — [ui.py](file:///d:/Розробка/StandartsBase/sp_lib/ui.py#L197-L283), [ui_search.py](file:///d:/Розробка/StandartsBase/sp_lib/ui_search.py#L69-L75)
    - Відсутній `AutoScaleMode.Dpi`: 4-та вкладка `«Обладнання»` обрізається на 125% і зникає на 150% DPI; низка підписів накладається на поля вводу; `lbl_placeholder` обрізає `(Ctrl+F)` навіть на 100% DPI.
12. **[H12] Баги збереження стану UI** — [ui_flange_joint.py](file:///d:/Розробка/StandartsBase/sp_lib/ui_flange_joint.py#L174), [ui_flange_joint.py](file:///d:/Розробка/StandartsBase/sp_lib/ui_flange_joint.py#L420-L427), [ui.py](file:///d:/Розробка/StandartsBase/sp_lib/ui.py#L690-L706), [ui.py](file:///d:/Розробка/StandartsBase/sp_lib/ui.py#L1874-L1893)
    - Зняття `«Авто L»` у фланцевому з'єднанні не зберігає `joint_fastener_len` → при наступному запуску `L=20` одразу блокує «Побудувати»; `wall_t`, `variant`, `aux_opt1/2` не зберігаються; `chk_aux1/2` протікають між різними категоріями.
13. **[H13] Розбіжності 2D-ескізів із 3D-геометрією** — [preview_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/preview_extra.py#L71-L73), [preview_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/preview_extra.py#L253-L276)
    - `flange_bolt` показує розмір `L` включно з головкою (`x_l..x_r`); `eccentric_reducer` `+X`/`-X` малюється як `-Y`; `saddle_support`, `pipe_clamp`, `boss`, `parallel_key`, `circlip`, `din-916` не реагують на `variant`/`aux_opt1`/`ring_kind`/`tip`.

---

## 🟡 MEDIUM (11)

- **[M1]** `ГОСТ 8278-83` (гнуті швелери): помилкова `mass_kg_m` у 17/26 рядках (до +16.2%, копіпаст `10.21` на `180×70×4`) — [rolled.py](file:///d:/Розробка/StandartsBase/data_builders/rolled.py#L131-L158).
- **[M2]** `EN 1092-1` (Типи 01/05/11): спільна товщина `C`, `n=4` замість `8` на `DN 65 PN 16`, синтетичні ущільнювальні поверхні 2–5 — [piping_extra.py](file:///d:/Розробка/StandartsBase/data_builders/piping_extra.py#L103-L182).
- **[M3]** Відхилення від цитованих ГОСТ: `ГОСТ 24137-80` (трубні діаметри EN 10220), `ГОСТ 13716-73` (нестандартний ряд вантажопідйомностей + неіснуючий `АТК 24.200.01-90`), `ГОСТ 24379.1` (`hook_r = 2d` менший за Таблицю 2) — [equipment.py](file:///d:/Розробка/StandartsBase/data_builders/equipment.py#L133-L243), [fasteners_extra.py](file:///d:/Розробка/StandartsBase/data_builders/fasteners_extra.py#L24-L33).
- **[M4]** `build_circlip`: внутрішнє кільце `Отвір Ø16` у `FULL` зливає вушка через зазор (`0.18 мм` перекриття) — [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L610-L621).
- **[M5]** `build_lifting_lug`: нетангенціальний увігнутий злам 12.3°–14.7° у точках `(±R_top, H_center)` — [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L789-L794).
- **[M6]** `build_anchor_bolt` робить спліт під шайбу при `with_kit=False`; `split_shank_faces` не перевіряє напрямок осі циліндра — [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L501-L504), [builders.py](file:///d:/Розробка/StandartsBase/sp_lib/builders.py#L574-L580).
- **[M7]** RTJ `Вик. 7`: нульовий зазор по дну канавки (перезакріплення у FEA) + 100% мертвий код фасок канавки (`0/94` рядків) — [assembly.py](file:///d:/Розробка/StandartsBase/sp_lib/assembly.py#L142), [builders.py](file:///d:/Розробка/StandartsBase/sp_lib/builders.py#L1266-L1281).
- **[M8]** `validate_fastener_kit` ставить `d_head_out = 0` для 6-гр. болтів; одностороння шпилька має `0 мм` вкручування в корпус — [assembly.py](file:///d:/Розробка/StandartsBase/sp_lib/assembly.py#L1162), [assembly.py](file:///d:/Розробка/StandartsBase/sp_lib/assembly.py#L1287-L1290).
- **[M9]** Завузькі межі числових полів: `num_g_din/dout` макс. `2500/2600` (фланці до `2720 мм`); `num_length` мін. `5` (установчі гвинти/штифти від `3–4 мм`) — [ui_flange_joint.py](file:///d:/Розробка/StandartsBase/sp_lib/ui_flange_joint.py#L110-L120), [ui.py](file:///d:/Розробка/StandartsBase/sp_lib/ui.py#L339).
- **[M10]** Лаунчер та кешування: `required_mods` пропускає 5 обов'язкових модулів (`data.py`, `builders.py`, `preview.py`, `ui_flange_joint.py`, `ui_fastener_kit.py`), `sync_code_to_cache` завжди ставить `CODE_NEEDS_RELOAD = True`, зламаний вибір `«Папка бази...»` у локальному режимі, застарілий `_SESSION_DM` — [spaceclaim_standard_parts_generator.py](file:///d:/Розробка/StandartsBase/spaceclaim_standard_parts_generator.py#L115), [core.py](file:///d:/Розробка/StandartsBase/sp_lib/core.py#L487-L509), [ui.py](file:///d:/Розробка/StandartsBase/sp_lib/ui.py#L1907-L1932).
- **[M11]** IronPython 2.7 і ресурси WinForms: антипатерн `to_unicode(str(ex))`, ризик збою кириличних шляхів `cp1251` у [build_data.py](file:///d:/Розробка/StandartsBase/build_data.py#L21-L36), відсутність `Dispose()` для модальної форми, `ToolTip`, `Timer` і `Font` — [ui.py](file:///d:/Розробка/StandartsBase/sp_lib/ui.py#L208), [ui.py](file:///d:/Розробка/StandartsBase/sp_lib/ui.py#L2117-L2120), [ui_search.py](file:///d:/Розробка/StandartsBase/sp_lib/ui_search.py#L41).

---

## 🟢 LOW (5)

- **[L1]** Тай-брейк пошуку за ASCII піднімає `DN 250 — Ø273 (M20)` вище за болти `М20`, а `btn_build.Focus()` на неактивній кнопці скидає `AcceptButton`/`CancelButton` — [search.py](file:///d:/Розробка/StandartsBase/sp_lib/search.py#L578), [ui.py](file:///d:/Розробка/StandartsBase/sp_lib/ui.py#L1686).
- **[L2]** Різна Z-орієнтація в `build_standalone_gasket`: `[0, t]` для плоских/СНП проти `[-t/2, +t/2]` для овальних/лінзових — [builders_extra.py](file:///d:/Розробка/StandartsBase/sp_lib/builders_extra.py#L155).
- **[L3]** Гібридизація розмірів під ключ `S` (ISO vs старий ГОСТ) на `M10/M12/M14/M22` у таблицях болтів та гайок ГОСТ.
- **[L4]** `write_csv` не перевіряє комірки на наявність `;` або `\r`/`\n` — [data_builders/__init__.py](file:///d:/Розробка/StandartsBase/data_builders/__init__.py#L105-L111).
- **[L5]** Сліпі зони мок-тестів (`_FakeBody` без перевірки координат, `IsClosed=True`, відсутність `HatchStyle.ForwardDiagonal`), які пропустили всі 4 інвертовані `LocalFrame` — [mock_sc_env.py](file:///d:/Розробка/StandartsBase/tests/mock_sc_env.py#L52).
