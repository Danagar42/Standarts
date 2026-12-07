# -*- coding: utf-8 -*-
"""
3D-будівельники для пакету обладнання українських АЕС (v0.19.0):
- power_stud: шпильки енергетичні з проточкою та/або осьовим отвором (ГОСТ 9066-75 Б/В/ГД, ГОСТ 20700-75, ОСТ 26-2040-96)
- seismic_anchor: сейсмостійкі анкери Hilti HST3 / HDA / HIT-RE 500
- branch_nozzle: приварні штуцери відгалужень (ОСТ 24.125.11-89, ОСТ 34-10-761-97)
- ribbed_flat_cap: плоскі приварні заглушки з ребрами (ОСТ 34-10-758 / 759)
- anchor_plate: анкерні та закладні опорні плити (4/6/8 отворів, косинки, закладні анкери)
- tubular_leg_support: стійкові трубчасті опори (ОСТ 26-2092-93)
- skirt_support: циліндричні спідниці вертикальних апаратів (ОСТ 26-291-94)
- vessel_nozzle_assembly: штуцери посудин у зборі (ОСТ 26-2001)
- vessel_manway: люки-лази круглі (ОСТ 26-2003-83)
"""

import math

from sp_lib.core import (
    to_unicode,
    req_float,
    opt_float,
    req_int,
    make_stopwatch,
    resolve_effective_length,
)
from sp_lib import builders as _b


def _fmt_short(v):
    f = float(v)
    if abs(f - round(f)) < 1e-4:
        return u"{0}".format(int(round(f)))
    return u"{0:.1f}".format(f).rstrip(u"0").rstrip(u".")


def _world_mm(lf, lx, ly, lz):
    return (
        lf.o[0] + lx * lf.x[0] + ly * lf.y[0] + lz * lf.z[0],
        lf.o[1] + lx * lf.x[1] + ly * lf.y[1] + lz * lf.z[1],
        lf.o[2] + lx * lf.x[2] + ly * lf.y[2] + lz * lf.z[2],
    )


def _shift_lf(lf, dx, dy, dz):
    return _b.LocalFrame(_world_mm(lf, dx, dy, dz), lf.z, lf.x)


def _rot_z_lf(lf, ang_deg, dx=0.0, dy=0.0, dz=0.0):
    rad = math.radians(float(ang_deg))
    ca, sa = math.cos(rad), math.sin(rad)
    xh = (
        ca * lf.x[0] + sa * lf.y[0],
        ca * lf.x[1] + sa * lf.y[1],
        ca * lf.x[2] + sa * lf.y[2],
    )
    return _b.LocalFrame(_world_mm(lf, dx, dy, dz), lf.z, xh)


def _right_frame_xz(lf, ox, oy, oz):
    """Правостороння СК для екструзії профілю XZ: local_x = lf.x, local_y = +lf.z, local_z = -lf.y."""
    return lf.xz_plane_frame(_world_mm(lf, ox, oy, oz))


def _right_frame_yz(lf, ox, oy, oz):
    """Правостороння СК для екструзії профілю YZ вздовж +X: local_x = lf.y, local_y = lf.z, local_z = lf.x."""
    return _b.LocalFrame(_world_mm(lf, ox, oy, oz), lf.x, lf.y)


def _hole_cutters_xy(lf, coords_xy, r_hole, z0, z1):
    return [_b.GeoPrimitives.cylinder(_shift_lf(lf, hx, hy, 0.0), r_hole, z0, z1)
            for (hx, hy) in coords_xy]


# ==============================================================================
# 1. ЕНЕРГЕТИЧНІ ШПИЛЬКИ З ПРОТОЧКОЮ / ОСЬОВИМ ОТВОРОМ
# ==============================================================================
def build_power_stud(lf, row, options):
    sw = make_stopwatch()
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    variant = to_unicode(opts.get("variant", u"default")).strip().lower()
    use_d_eff = bool(opts.get("use_d_eff", False))
    do_split = True

    d_nom = req_float(row, u"d")
    d_eff = opt_float(row, u"d_eff", d_nom, allow_zero=False)
    d_waist = opt_float(row, u"d_waist", d_nom, allow_zero=False)
    d_hole = opt_float(row, u"d_hole", 0.0, allow_zero=True)
    b_thr = opt_float(row, u"b_thr", 2.0 * d_nom, allow_zero=False)
    def_len = opt_float(row, u"def_len", 140.0, allow_zero=False)
    length = resolve_effective_length("power_stud", row, opts.get("length", def_len), variant)

    r_thr = 0.5 * (d_eff if (lod == u"FEA" and use_d_eff) else d_nom)
    r_waist = 0.5 * min(d_waist, 2.0 * r_thr)
    if variant == u"solid":
        r_hole = 0.0
    elif variant == u"hollow":
        r_hole = 0.5 * (d_hole if d_hole > 1.0 else max(4.0, 0.25 * d_nom))
    else:
        r_hole = 0.5 * d_hole
    if r_hole >= r_waist - 1.5:
        r_hole = 0.0

    b_use = min(b_thr, 0.36 * length)
    t_trans = min(6.0, 0.08 * length) if r_waist < r_thr - 0.1 else 0.0

    pts = [
        (r_hole, 0.0),
        (r_thr, 0.0),
        (r_thr, b_use),
    ]
    if t_trans > 0.1:
        pts.append((r_waist, b_use + t_trans))
        pts.append((r_waist, length - b_use - t_trans))
        pts.append((r_thr, length - b_use))
    else:
        pts.append((r_waist, length - b_use))
    pts.append((r_thr, length))
    pts.append((r_hole, length))

    body = _b.GeoPrimitives.revolve_rz_profile(lf, pts)
    if do_split:
        z_mid1 = b_use + t_trans + 2.0
        z_mid2 = length - b_use - t_trans - 2.0
        if z_mid2 > z_mid1 + 2.0:
            body = _b.GeoPrimitives.split_shank_faces(lf, body, r_waist, (z_mid1, z_mid2))

    name = u"Шпилька_енерг_{0}x{1}".format(to_unicode(row[u"size"]), int(round(length)))
    print(u"[BUILD] PowerStud {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, body)]


# ==============================================================================
# 2. СЕЙСМОСТІЙКІ АНКЕРИ (HILTI HST3 / HDA / HIT-RE 500)
# ==============================================================================
def build_seismic_anchor(lf, row, options):
    sw = make_stopwatch()
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    with_kit = bool(opts.get("aux_opt1", True))
    do_split = True

    d_nom = req_float(row, u"d")
    d_drill = opt_float(row, u"d_drill", d_nom, allow_zero=False)
    h_ef = opt_float(row, u"h_ef", 6.0 * d_nom, allow_zero=False)
    t_fix = opt_float(row, u"t_fix", 20.0, allow_zero=False)
    d_cone = opt_float(row, u"d_cone", d_drill, allow_zero=False)
    l_slv = opt_float(row, u"l_sleeve", 2.0 * d_nom, allow_zero=False)
    nut_s = opt_float(row, u"nut_s", 1.5 * d_nom, allow_zero=False)
    nut_m = opt_float(row, u"nut_m", 0.85 * d_nom, allow_zero=False)
    wash_d = opt_float(row, u"wash_dout", 2.0 * d_nom, allow_zero=False)
    wash_t = opt_float(row, u"wash_t", 2.5, allow_zero=False)
    kind = to_unicode(row.get(u"anchor_kind", u"hst3")).strip().lower()
    def_len = opt_float(row, u"def_len", h_ef + t_fix + nut_m + 10.0, allow_zero=False)
    length = resolve_effective_length("seismic_anchor", row, opts.get("length", def_len))

    # Площина кріплення Z = 0: у бетон йде [-h_ef; 0], над бетоном [0; length - h_ef]
    z_bot = -h_ef
    z_top = max(t_fix + nut_m + wash_t + 6.0, length - h_ef)
    r_rod = 0.5 * d_nom
    r_cone = 0.5 * d_cone

    bodies_out = []
    if kind == u"hit_re":
        rod = _b.GeoPrimitives.cylinder(lf, r_rod, z_bot, z_top)
        mortar_pts = [
            (r_rod + 0.05, z_bot),
            (0.5 * d_drill, z_bot),
            (0.5 * d_drill, 0.0),
            (r_rod + 0.05, 0.0),
        ]
        mortar = _b.GeoPrimitives.revolve_rz_profile(lf, mortar_pts)
        if do_split and z_top > t_fix + 4.0:
            rod = _b.GeoPrimitives.split_shank_faces(lf, rod, r_rod, (2.0, t_fix))
        bodies_out.append((u"Стрижень_HAS_{0}x{1}".format(to_unicode(row[u"size"]), int(round(length))), rod))
        bodies_out.append((u"Розчин_HIT_RE_{0}".format(to_unicode(row[u"size"])), mortar))
    else:
        # Розпірний (HST3) або підрізний (HDA) анкер: єдиний зв'язний профіль (конус + гільза + стрижень)
        l_cone = min(1.5 * d_nom, 0.35 * h_ef)
        r_slv = 0.5 * max(d_cone, d_drill)
        z_slv_top = min(-2.0, z_bot + l_cone + l_slv)
        has_slv = (z_slv_top > z_bot + l_cone + 1.0) and (r_slv > r_rod + 0.2)

        pts = [
            (0.0, z_bot),
            (r_cone, z_bot),
            (r_rod, z_bot + l_cone),
        ]
        if has_slv:
            pts.extend([
                (r_slv, z_bot + l_cone),
                (r_slv, z_slv_top),
                (r_rod, z_slv_top),
            ])
        pts.extend([
            (r_rod, z_top),
            (0.0, z_top),
        ])
        rod = _b.GeoPrimitives.revolve_rz_profile(lf, pts)
        if do_split and z_top > 6.0:
            z_pt_top = min(t_fix, z_top - 4.0)
            if z_pt_top > 2.5:
                rod = _b.GeoPrimitives.split_shank_faces(lf, rod, r_rod, (2.0, z_pt_top))
        bodies_out.append((u"Анкер_{0}_{1}x{2}".format(kind.upper(), to_unicode(row[u"size"]), int(round(length))), rod))

    if with_kit:
        z_w = t_fix
        washer = _b.GeoPrimitives.hollow_cylinder(lf, r_rod + 0.3, 0.5 * wash_d, z_w, z_w + wash_t)
        nut_row = {u"size": row[u"size"], u"d": d_nom, u"s": nut_s, u"m": nut_m}
        _, nut_b = _b.build_hex_nut(_shift_lf(lf, 0.0, 0.0, z_w + wash_t), nut_row, {"lod": lod})[0]
        bodies_out.append((u"Шайба_{0}".format(to_unicode(row[u"size"])), washer))
        bodies_out.append((u"Гайка_{0}".format(to_unicode(row[u"size"])), nut_b))

    print(u"[BUILD] SeismicAnchor {0} {1}: {2} ms".format(kind, to_unicode(row[u"size"]), sw.ElapsedMilliseconds))
    return bodies_out


# ==============================================================================
# 3. ПРИВАРНІ ШТУЦЕРИ ВІДГАЛУЖЕНЬ (ОСТ 24.125.11 / ОСТ 34-10-761)
# ==============================================================================
def build_branch_nozzle(lf, row, options):
    sw = make_stopwatch()
    opts = options or {}
    saddle_cut = bool(opts.get("aux_opt1", True))

    d_br = req_float(row, u"D_branch")
    t_br = req_float(row, u"t_branch")
    d_base = req_float(row, u"D_base")
    d_run = req_float(row, u"D_run")
    h_col = req_float(row, u"h_collar")
    def_len = opt_float(row, u"def_len", h_col + 60.0, allow_zero=False)
    length = resolve_effective_length("branch_nozzle", row, opts.get("length", def_len))

    r_in = 0.5 * d_br - t_br
    r_br = 0.5 * d_br
    r_base = 0.5 * d_base
    if r_in <= 0.5:
        raise ValueError(u"Некоректний внутрішній радіус штуцера.")

    t_tap = min(10.0, 0.25 * (length - h_col))
    pts = [
        (r_in, 0.0),
        (r_base, 0.0),
        (r_base, h_col),
        (r_br, h_col + t_tap),
        (r_br, length),
        (r_in, length),
    ]
    body = _b.GeoPrimitives.revolve_rz_profile(lf, pts)

    if saddle_cut and d_run > d_br:
        r_run = 0.5 * d_run
        h_geom = r_run - math.sqrt(max(0.0, r_run * r_run - min(r_base, 0.95 * r_run) ** 2))
        h_sad = max(3.0, min(0.45 * h_col, h_geom if h_geom > 1.0 else 3.0))
        lf_x = _right_frame_yz(lf, -0.6 * d_base, 0.0, h_sad - r_run)
        cutter = _b.GeoPrimitives.cylinder(lf_x, r_run, 0.0, 1.2 * d_base)
        try:
            body.Subtract(_b.GeoPrimitives._body_list([cutter]))
        except Exception:
            pass

    name = u"Штуцер_відгалуж_DN{0}_L{1}".format(to_unicode(row[u"dn_branch"]), int(round(length)))
    print(u"[BUILD] BranchNozzle {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, body)]


# ==============================================================================
# 4. ПЛОСКІ ПРИВАРНІ ЗАГЛУШКИ З РЕБРАМИ (ОСТ 34-10-758 / 759)
# ==============================================================================
def build_ribbed_flat_cap(lf, row, options):
    sw = make_stopwatch()
    opts = options or {}
    variant = to_unicode(opts.get("variant", u"cross")).strip().lower()

    d_out = req_float(row, u"D")
    s_cap = req_float(row, u"s")
    d_lip = opt_float(row, u"d_lip", 0.85 * d_out, allow_zero=True)
    h_lip = opt_float(row, u"h_lip", 0.0, allow_zero=True)
    n_ribs = req_int(row, u"n_ribs", min_val=0) if u"n_ribs" in row else 0
    h_rib = opt_float(row, u"h_rib", 0.0, allow_zero=True)
    s_rib = opt_float(row, u"s_rib", 0.0, allow_zero=True)

    r_out = 0.5 * d_out
    r_lip = 0.5 * d_lip
    if h_lip > 0.1 and 0.0 < r_lip < r_out - 0.5:
        pts = [
            (0.0, -h_lip),
            (r_lip, -h_lip),
            (r_lip, 0.0),
            (r_out, 0.0),
            (r_out, s_cap),
            (0.0, s_cap),
        ]
    else:
        pts = [(0.0, 0.0), (r_out, 0.0), (r_out, s_cap), (0.0, s_cap)]

    body = _b.GeoPrimitives.revolve_rz_profile(lf, pts)

    if n_ribs > 0 and h_rib > 1.0 and s_rib > 1.0:
        rib_len = max(10.0, d_out - 12.0)
        angles = [0.0, 90.0] if variant != u"radial4" else [0.0, 45.0, 90.0, 135.0]
        rib_bodies = []
        for ang in angles:
            rx = _rot_z_lf(lf, ang)
            rib_c = _b._rounded_rect_contour(rib_len, s_rib, 0.0)
            rib_bodies.append(_b.GeoPrimitives.extrude_xy_contour(rx, rib_c, s_cap - 0.5, s_cap + h_rib))
        if rib_bodies:
            body.Unite(_b.GeoPrimitives._body_list(rib_bodies))

    name = u"Заглушка_плоска_DN{0}".format(to_unicode(row[u"dn"]))
    print(u"[BUILD] RibbedFlatCap {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, body)]


# ==============================================================================
# 5. АНКЕРНІ ТА ЗАКЛАДНІ ОПОРНІ ПЛИТИ (4 / 6 / 8 ОТВОРІВ)
# ==============================================================================
def build_anchor_plate(lf, row, options):
    sw = make_stopwatch()
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    variant = to_unicode(opts.get("variant", u"4")).strip()
    with_gussets = bool(opts.get("aux_opt1", False))
    with_studs = bool(opts.get("aux_opt2", False))

    b_w = req_float(row, u"B")
    l_len = req_float(row, u"L")
    t_def = opt_float(row, u"t_default", 16.0, allow_zero=False)
    t_val = float(opts.get("wall_t", t_def))
    a_x = req_float(row, u"a_x")
    a_y = req_float(row, u"a_y")
    d_hole = req_float(row, u"d_hole")
    s_rib = opt_float(row, u"s_rib", 10.0, allow_zero=False)
    h_rib = opt_float(row, u"h_rib", 60.0, allow_zero=False)
    d_stud = opt_float(row, u"d_stud", 16.0, allow_zero=False)
    l_stud = opt_float(row, u"l_stud", 180.0, allow_zero=False)

    if t_val < 2.0:
        raise ValueError(u"Товщина плити t={0} мм замала.".format(t_val))

    plate_c = _b._rounded_rect_contour(b_w, l_len, min(10.0, 0.1 * min(b_w, l_len)) if lod == u"FULL" else 0.0)
    plate = _b.GeoPrimitives.extrude_xy_contour(lf, plate_c, 0.0, t_val)

    hx = 0.5 * a_x
    hy = 0.5 * a_y
    holes = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    if variant == u"6":
        holes.extend([(-hx, 0.0), (hx, 0.0)])
    elif variant == u"8":
        holes.extend([(-hx, 0.0), (hx, 0.0), (0.0, -hy), (0.0, hy)])

    cutters = [_b.GeoPrimitives.cylinder(_shift_lf(lf, cx, cy, 0.0), 0.5 * d_hole, -1.0, t_val + 1.0) for cx, cy in holes]
    plate.Subtract(_b.GeoPrimitives._body_list(cutters))

    if with_gussets:
        x_off = 0.20 * b_w
        y_off = 0.20 * l_len
        rib_span = max(18.0, min(0.28 * b_w, 0.28 * l_len))
        xz_pts = [(0.0, t_val - 0.5), (rib_span, t_val - 0.5), (rib_span, t_val + 10.0), (10.0, t_val + h_rib), (0.0, t_val + h_rib)]
        gussets = []
        for sign_x in (-1.0, 1.0):
            for sign_y in (-1.0, 1.0):
                rf = _right_frame_xz(lf, sign_x * x_off, sign_y * y_off, 0.0)
                if sign_x < 0.0:
                    pts_u = list(reversed([(-px, py) for px, py in xz_pts]))
                    gussets.append(_b.GeoPrimitives.extrude_polygon_xy(rf, pts_u, -0.5 * s_rib, 0.5 * s_rib))
                else:
                    gussets.append(_b.GeoPrimitives.extrude_polygon_xy(rf, xz_pts, -0.5 * s_rib, 0.5 * s_rib))
        plate.Unite(_b.GeoPrimitives._body_list(gussets))

    if with_studs:
        r_st = 0.5 * d_stud
        r_h = 0.5 * d_hole
        sx = max(max(1.8 * r_st, 12.0), min(0.25 * b_w, hx - r_h - r_st - 6.0))
        sy = max(max(1.8 * r_st, 12.0), min(0.25 * l_len, hy - r_h - r_st - 6.0))
        r_hd = 1.6 * r_st
        h_hd = max(6.0, 0.7 * d_stud)
        studs = []
        for cx, cy in ((-sx, -sy), (sx, -sy), (sx, sy), (-sx, sy)):
            lf_s = _shift_lf(lf, cx, cy, 0.0)
            st_b = _b.GeoPrimitives.cylinder(lf_s, r_st, -l_stud, 0.5)
            hd_b = _b.GeoPrimitives.cylinder(lf_s, r_hd, -l_stud - h_hd, -l_stud + 0.5)
            st_b.Unite(_b.GeoPrimitives._body_list([hd_b]))
            studs.append(st_b)
        plate.Unite(_b.GeoPrimitives._body_list(studs))

    name = u"Плита_опорна_{0}x{1}x{2}_{3}отв".format(int(round(b_w)), int(round(l_len)), _fmt_short(t_val), variant)
    print(u"[BUILD] AnchorPlate {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, plate)]


# ==============================================================================
# 6. СТІЙКОВІ ТРУБЧАСТІ ОПОРИ (ОСТ 26-2092-93)
# ==============================================================================
def build_tubular_leg_support(lf, row, options):
    sw = make_stopwatch()
    opts = options or {}
    with_ribs = bool(opts.get("aux_opt1", True))
    with_pad = bool(opts.get("aux_opt2", True))

    d_pipe = req_float(row, u"D_pipe")
    s_pipe = req_float(row, u"s_pipe")
    b_base = req_float(row, u"B_base")
    s_base = req_float(row, u"s_base")
    d_bolt = req_float(row, u"d_bolt")
    s_rib = opt_float(row, u"s_rib", 10.0, allow_zero=False)
    h_rib = opt_float(row, u"h_rib", 90.0, allow_zero=False)
    d_pad = opt_float(row, u"D_pad", b_base, allow_zero=False)
    s_pad = opt_float(row, u"s_pad", 10.0, allow_zero=False)
    def_len = opt_float(row, u"def_len", 700.0, allow_zero=False)
    h_tot = resolve_effective_length("tubular_leg_support", row, opts.get("length", def_len))

    # Опорна плита [0; s_base]
    base_c = _b._rounded_rect_contour(b_base, b_base, 8.0)
    body = _b.GeoPrimitives.extrude_xy_contour(lf, base_c, 0.0, s_base)
    bc_off = 0.5 * (b_base - max(2.2 * d_bolt, 36.0))
    if bc_off > 0.5 * d_pipe + 0.6 * d_bolt:
        holes = [(-bc_off, -bc_off), (bc_off, -bc_off), (bc_off, bc_off), (-bc_off, bc_off)]
        cutters = [_b.GeoPrimitives.cylinder(_shift_lf(lf, hx, hy, 0.0), 0.5 * d_bolt, -1.0, s_base + 1.0) for hx, hy in holes]
        body.Subtract(_b.GeoPrimitives._body_list(cutters))

    # Трубна стійка [s_base; h_top]
    h_top = h_tot - (s_pad if with_pad else 0.0)
    if h_top <= s_base + 10.0:
        h_top = s_base + 20.0
    r_out = 0.5 * d_pipe
    r_in = r_out - s_pipe
    leg = _b.GeoPrimitives.hollow_cylinder(lf, r_in, r_out, s_base - 0.5, h_top)
    body.Unite(_b.GeoPrimitives._body_list([leg]))

    unite_list = []
    if with_pad:
        pad = _b.GeoPrimitives.cylinder(lf, 0.5 * d_pad, h_top - 0.5, h_top + s_pad)
        unite_list.append(pad)

    if with_ribs:
        rib_w = max(15.0, 0.5 * b_base - r_out - 6.0)
        h_r = min(h_rib, h_top - s_base - 5.0)
        if rib_w > 5.0 and h_r > 10.0:
            pts_r = [(r_out - 1.0, s_base - 0.5), (r_out + rib_w, s_base - 0.5), (r_out + rib_w, s_base + 10.0), (r_out - 1.0, s_base + h_r)]
            for ang in (0.0, 90.0, 180.0, 270.0):
                lf_rot = _rot_z_lf(lf, ang)
                rf_r = lf_rot.xz_plane_frame()
                unite_list.append(_b.GeoPrimitives.extrude_polygon_xy(rf_r, pts_r, -0.5 * s_rib, 0.5 * s_rib))

    if unite_list:
        body.Unite(_b.GeoPrimitives._body_list(unite_list))
    name = u"Опора_стійка_Q{0}кН_H{1}".format(_fmt_short(row[u"load_kn"]), int(round(h_tot)))
    print(u"[BUILD] TubularLeg {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, body)]


# ==============================================================================
# 7. ЦИЛІНДРИЧНІ ОПОРИ-СПІДНИЦІ (ОСТ 26-291-94)
# ==============================================================================
def build_skirt_support(lf, row, options):
    sw = make_stopwatch()
    opts = options or {}
    with_chairs = bool(opts.get("aux_opt1", True))
    with_manhole = bool(opts.get("aux_opt2", True))

    d_ves = req_float(row, u"D_vessel")
    t_def = opt_float(row, u"t_default", 12.0, allow_zero=False)
    s_skirt = float(opts.get("wall_t", t_def))
    d_ring_out = req_float(row, u"D_ring_out")
    d_ring_in = req_float(row, u"D_ring_in")
    s_ring = req_float(row, u"s_ring")
    d_bc = req_float(row, u"D_bc")
    n_bolts = req_int(row, u"n_bolts", min_val=4)
    d_bolt = req_float(row, u"d_bolt")
    h_chair = opt_float(row, u"h_chair", 220.0, allow_zero=False)
    s_gus = opt_float(row, u"s_gusset", 12.0, allow_zero=False)
    d_manhole = opt_float(row, u"d_manhole", 450.0, allow_zero=False)
    def_len = opt_float(row, u"def_len", 1400.0, allow_zero=False)
    h_tot = resolve_effective_length("skirt_support", row, opts.get("length", def_len))

    r_ves_out = 0.5 * d_ves
    r_ves_in = r_ves_out - s_skirt
    if r_ves_in <= 10.0:
        raise ValueError(u"Товщина стінки спідниці завелика для D={0} мм.".format(d_ves))

    # Опорне кільце [0; s_ring] + циліндрична обичайка [s_ring; h_tot]
    ring = _b.GeoPrimitives.hollow_cylinder(lf, 0.5 * d_ring_in, 0.5 * d_ring_out, 0.0, s_ring)
    shell = _b.GeoPrimitives.hollow_cylinder(lf, r_ves_in, r_ves_out, s_ring - 0.5, h_tot)
    ring.Unite(_b.GeoPrimitives._body_list([shell]))

    if with_chairs and h_tot > s_ring + h_chair + 20.0:
        chair_ring = _b.GeoPrimitives.hollow_cylinder(
            lf, r_ves_out - 0.5, 0.5 * d_ring_out, s_ring + h_chair - s_ring, s_ring + h_chair
        )
        half_clear = 0.5 * d_bolt + 4.0
        y_outer = half_clear + s_gus
        x_in = max(r_ves_in + 1.0, math.sqrt(max(1.0, r_ves_out * r_ves_out - y_outer * y_outer)) - 2.0)
        gus_pts = [(x_in, s_ring - 0.5), (0.5 * d_ring_out - 2.0, s_ring - 0.5),
                   (0.5 * d_ring_out - 2.0, s_ring + h_chair - 0.5), (x_in, s_ring + h_chair - 0.5)]
        gus_list = [chair_ring]
        for k in range(n_bolts):
            ang_deg = (360.0 * k) / float(n_bolts)
            lf_rot = _rot_z_lf(lf, ang_deg)
            rf_g = lf_rot.xz_plane_frame()
            gus_list.append(_b.GeoPrimitives.extrude_polygon_xy(rf_g, gus_pts, half_clear, half_clear + s_gus))
            gus_list.append(_b.GeoPrimitives.extrude_polygon_xy(rf_g, gus_pts, -half_clear - s_gus, -half_clear))
        ring.Unite(_b.GeoPrimitives._body_list(gus_list))

    # Анкерні отвори по колу D_bc
    r_bc = 0.5 * d_bc
    z_hole_top = (s_ring + h_chair + 2.0) if with_chairs else (s_ring + 2.0)
    bolt_cutters = []
    for k in range(n_bolts):
        ang = (2.0 * math.pi * k) / float(n_bolts)
        bolt_cutters.append(_b.GeoPrimitives.cylinder(
            _shift_lf(lf, r_bc * math.cos(ang), r_bc * math.sin(ang), 0.0), 0.5 * d_bolt, -2.0, z_hole_top
        ))
    ring.Subtract(_b.GeoPrimitives._body_list(bolt_cutters))

    # Оглядовий лаз у стінці спідниці
    if with_manhole and h_tot > d_manhole + s_ring + 150.0:
        z_mh = max(s_ring + h_chair + 0.5 * d_manhole + 60.0, 0.5 * h_tot)
        if z_mh + 0.5 * d_manhole < h_tot - 40.0:
            lf_mh = _right_frame_yz(lf, 0.0, 0.0, z_mh)
            mh_cut = _b.GeoPrimitives.cylinder(lf_mh, 0.5 * d_manhole, 0.0, r_ves_out + 20.0)
            ring.Subtract(_b.GeoPrimitives._body_list([mh_cut]))

    name = u"Опора_спідниця_D{0}x{1}_H{2}".format(int(round(d_ves)), _fmt_short(s_skirt), int(round(h_tot)))
    print(u"[BUILD] SkirtSupport {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, ring)]


# ==============================================================================
# 8. ШТУЦЕРИ ПОСУДИН У ЗБОРІ (ОСТ 26-2001..2013)
# ==============================================================================
def build_vessel_nozzle_assembly(lf, row, options):
    sw = make_stopwatch()
    opts = options or {}
    with_pad = bool(opts.get("aux_opt1", True))
    with_blind = bool(opts.get("aux_opt2", False))

    dn = to_unicode(row[u"dn"])
    d_pipe = req_float(row, u"D_pipe")
    s_pipe = req_float(row, u"s_pipe")
    d_fl = req_float(row, u"D_fl")
    d1 = req_float(row, u"D1")
    b_fl = req_float(row, u"b_fl")
    n_bolts = req_int(row, u"n_bolts", min_val=4)
    d_hole = req_float(row, u"d_hole")
    d_pad = opt_float(row, u"D_pad", 1.8 * d_pipe, allow_zero=False)
    s_pad = opt_float(row, u"s_pad", 10.0, allow_zero=False)
    b_blind = opt_float(row, u"b_blind", b_fl, allow_zero=False)
    def_len = opt_float(row, u"def_len", 240.0, allow_zero=False)
    length = resolve_effective_length("vessel_nozzle_assembly", row, opts.get("length", def_len))

    r_out = 0.5 * d_pipe
    r_in = r_out - s_pipe
    z_fl0 = max(s_pad + 10.0, length - b_fl)

    # Патрубок + приварний фланець
    pipe_b = _b.GeoPrimitives.hollow_cylinder(lf, r_in, r_out, 0.0, length)
    fl_b = _b.GeoPrimitives.hollow_cylinder(lf, r_in, 0.5 * d_fl, z_fl0, length)
    cutters = []
    for k in range(n_bolts):
        ang = (2.0 * math.pi * k) / float(n_bolts)
        cutters.append(_b.GeoPrimitives.cylinder(
            _shift_lf(lf, 0.5 * d1 * math.cos(ang), 0.5 * d1 * math.sin(ang), 0.0), 0.5 * d_hole, z_fl0 - 1.0, length + 1.0
        ))
    fl_b.Subtract(_b.GeoPrimitives._body_list(cutters))
    pipe_b.Unite(_b.GeoPrimitives._body_list([fl_b]))

    bodies_out = [(u"Штуцер_DN{0}_L{1}".format(dn, int(round(length))), pipe_b)]
    if with_pad:
        pad_b = _b.GeoPrimitives.hollow_cylinder(lf, r_out + 0.05, 0.5 * d_pad, 0.0, s_pad)
        bodies_out.append((u"Накладка_DN{0}".format(dn), pad_b))

    if with_blind:
        z_bl0 = length + 3.0
        blind_b = _b.GeoPrimitives.cylinder(lf, 0.5 * d_fl, z_bl0, z_bl0 + b_blind)
        bl_cuts = []
        for k in range(n_bolts):
            ang = (2.0 * math.pi * k) / float(n_bolts)
            bl_cuts.append(_b.GeoPrimitives.cylinder(
                _shift_lf(lf, 0.5 * d1 * math.cos(ang), 0.5 * d1 * math.sin(ang), 0.0), 0.5 * d_hole, z_bl0 - 1.0, z_bl0 + b_blind + 1.0
            ))
        blind_b.Subtract(_b.GeoPrimitives._body_list(bl_cuts))
        bodies_out.append((u"Заглушка_DN{0}".format(dn), blind_b))

    print(u"[BUILD] VesselNozzle DN{0}: {1} ms".format(dn, sw.ElapsedMilliseconds))
    return bodies_out


# ==============================================================================
# 9. ЛЮКИ-ЛАЗИ КРУГЛІ (ОСТ 26-2003-83)
# ==============================================================================
def build_vessel_manway(lf, row, options):
    sw = make_stopwatch()
    opts = options or {}
    variant = to_unicode(opts.get("variant", u"elliptical")).strip().lower()
    with_pad = bool(opts.get("aux_opt1", True))
    with_gasket = bool(opts.get("aux_opt2", True))

    dn = to_unicode(row[u"dn"])
    d_neck = req_float(row, u"D_neck")
    s_neck = req_float(row, u"s_neck")
    d_fl = req_float(row, u"D_fl")
    d1 = req_float(row, u"D1")
    b_fl = req_float(row, u"b_fl")
    n_bolts = req_int(row, u"n_bolts", min_val=8)
    d_hole = req_float(row, u"d_hole")
    s_cov = req_float(row, u"s_cover")
    h_ellip = req_float(row, u"h_ellip")
    d_pad = opt_float(row, u"D_pad", 1.4 * d_neck, allow_zero=False)
    s_pad = opt_float(row, u"s_pad", 14.0, allow_zero=False)
    t_gask = opt_float(row, u"t_gasket", 4.0, allow_zero=False)
    def_len = opt_float(row, u"def_len", 340.0, allow_zero=False)
    length = resolve_effective_length("vessel_manway", row, opts.get("length", def_len))

    r_out = 0.5 * d_neck
    r_in = r_out - s_neck
    z_fl0 = max(s_pad + 15.0, length - b_fl)

    neck_b = _b.GeoPrimitives.hollow_cylinder(lf, r_in, r_out, 0.0, length)
    fl_b = _b.GeoPrimitives.hollow_cylinder(lf, r_in, 0.5 * d_fl, z_fl0, length)
    fl_cuts = []
    for k in range(n_bolts):
        ang = (2.0 * math.pi * k) / float(n_bolts)
        fl_cuts.append(_b.GeoPrimitives.cylinder(
            _shift_lf(lf, 0.5 * d1 * math.cos(ang), 0.5 * d1 * math.sin(ang), 0.0), 0.5 * d_hole, z_fl0 - 1.0, length + 1.0
        ))
    fl_b.Subtract(_b.GeoPrimitives._body_list(fl_cuts))
    neck_b.Unite(_b.GeoPrimitives._body_list([fl_b]))
    bodies_out = [(u"Корпус_люка_DN{0}".format(dn), neck_b)]

    if with_pad:
        pad_b = _b.GeoPrimitives.hollow_cylinder(lf, r_out + 0.05, 0.5 * d_pad, 0.0, s_pad)
        bodies_out.append((u"Накладка_люка_DN{0}".format(dn), pad_b))

    z_cov0 = length + (t_gask if with_gasket else 0.0)
    if with_gasket:
        r_g_out = 0.5 * (d1 - d_hole - 4.0)
        gask_b = _b.GeoPrimitives.hollow_cylinder(lf, r_in + 1.0, r_g_out, length, z_cov0)
        bodies_out.append((u"Прокладка_люка_DN{0}".format(dn), gask_b))

    if variant == u"flat":
        cov_b = _b.GeoPrimitives.cylinder(lf, 0.5 * d_fl, z_cov0, z_cov0 + s_cov)
    else:
        # Фланець кришки + еліптична опукла кришка без самоперетину
        z_dome0 = z_cov0 + b_fl
        h_in = max(10.0, h_ellip - s_cov)
        n_seg = 12
        pts_cov = [(0.0, z_dome0 + h_in)]
        for i in range(1, n_seg + 1):
            ang = 0.5 * math.pi * (float(i) / float(n_seg))
            pts_cov.append((r_in * math.sin(ang), z_dome0 + h_in * math.cos(ang)))
        pts_cov.append((r_in, z_cov0))
        pts_cov.append((0.5 * d_fl, z_cov0))
        pts_cov.append((0.5 * d_fl, z_dome0))
        pts_cov.append((r_out, z_dome0))
        for i in range(n_seg - 1, -1, -1):
            ang = 0.5 * math.pi * (float(i) / float(n_seg))
            pts_cov.append((r_out * math.sin(ang), z_dome0 + h_ellip * math.cos(ang)))
        cov_b = _b.GeoPrimitives.revolve_rz_profile(lf, pts_cov)

    cov_cuts = []
    for k in range(n_bolts):
        ang = (2.0 * math.pi * k) / float(n_bolts)
        cov_cuts.append(_b.GeoPrimitives.cylinder(
            _shift_lf(lf, 0.5 * d1 * math.cos(ang), 0.5 * d1 * math.sin(ang), 0.0),
            0.5 * d_hole, z_cov0 - 1.0, z_cov0 + max(s_cov, b_fl) + 2.0
        ))
    cov_b.Subtract(_b.GeoPrimitives._body_list(cov_cuts))
    bodies_out.append((u"Кришка_люка_DN{0}".format(dn), cov_b))

    print(u"[BUILD] VesselManway DN{0}: {1} ms".format(dn, sw.ElapsedMilliseconds))
    return bodies_out


NPP_BUILDER_REGISTRY = {
    "power_stud": build_power_stud,
    "seismic_anchor": build_seismic_anchor,
    "branch_nozzle": build_branch_nozzle,
    "ribbed_flat_cap": build_ribbed_flat_cap,
    "anchor_plate": build_anchor_plate,
    "tubular_leg_support": build_tubular_leg_support,
    "skirt_support": build_skirt_support,
    "vessel_nozzle_assembly": build_vessel_nozzle_assembly,
    "vessel_manway": build_vessel_manway,
}