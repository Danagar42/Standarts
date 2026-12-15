# -*- coding: utf-8 -*-
"""
Локальна система координат (LocalFrame), 3D-примітиви в пам'яті ядра (GeoPrimitives),
будівельники стандартних деталей (болти, гвинти, шпильки з розрізанням стержня під Bolt Pretension,
гайки, шайби, фланці з патрубками, труби ГОСТ 8732/10704/EN 10220, відводи ГОСТ 17375,
переходи ГОСТ 17378, трійники ГОСТ 17376, металопрокат ГОСТ 8240 / 8239 / 26020 / 8509 / 8510 / 8639 / 8645)
та CAEHelper (v0.19.0).
"""

import math

try:
    import clr
    from System.Collections.Generic import List, ICollection
    clr.AddReference("System.Drawing")
    import System.Drawing as Drawing
    HAS_CLR = True
except Exception:
    HAS_CLR = False
    List = None
    ICollection = None
    Drawing = None

from sp_lib.core import (
    MM,
    to_unicode,
    exc_to_unicode,
    req_float,
    opt_float,
    req_int,
    get_parsed_faces,
    resolve_effective_length,
    make_stopwatch,
)


# Типи виробів, які фарбуються в білий колір (тільки кріплення)
FASTENER_BUILDERS = (
    "flat_washer",
    "spring_washer",
    "hex_nut",
    "flange_nut",
    "cap_nut",
    "lock_nut",
    "hex_bolt",
    "flange_bolt",
    "anchor_bolt",
    "seismic_anchor",
    "eye_bolt",
    "socket_cap_screw",
    "countersunk_screw",
    "set_screw",
    "stud",
    "power_stud",
    "parallel_key",
    "dowel_pin",
    "circlip",
)

# API-символи SpaceClaim V252, які підключаються з лаунчера через bind_sc_api()
_SC_API_NAMES = (
    "Point", "Direction", "Frame", "Plane", "Line", "Circle", "Arc", "Ellipse", "NurbsCurve", "Interval",
    "CurveSegment", "ITrimmedCurve", "Profile", "Body", "Matrix", "Vector",
    "GetRootPart", "Part", "Component", "DesignBody", "IDesignBody", "IDesignFace",
    "DesignCurve", "IDesignCurve", "DatumPlane", "DatumPlaneCreator",
    "RevolveFaceOptions", "ExtrudeType", "RevolveFaces", "SplitFace", "ProjectToSolid", "ProjectToSolidOptions",
    "Loft", "LoftOptions", "GeometryCommandOptions",
    "FaceSelection", "BodySelection", "ComponentSelection", "CurveSelection", "Selection",
    "Delete", "SetColorOptions", "ColorHelper", "WriteBlock", "Task",
)


def bind_sc_api(sc_globals):
    """Передає глобальні класи SpaceClaim API V252 з лаунчера в простір імен модуля."""
    g = globals()
    for name in _SC_API_NAMES:
        if name in sc_globals:
            g[name] = sc_globals[name]
    try:
        from SpaceClaim.Api.V252.Geometry import Ellipse as _ScEllipse, NurbsCurve as _ScNurbsCurve
        if "Ellipse" not in g:
            g["Ellipse"] = _ScEllipse
        if "NurbsCurve" not in g:
            g["NurbsCurve"] = _ScNurbsCurve
    except Exception:
        pass


# ==============================================================================
# 1. ЛОКАЛЬНА СИСТЕМА КООРДИНАТ (LOCALFRAME)
# ==============================================================================
def _vec_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _vec_cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _vec_norm(v):
    length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if length < 1e-12:
        raise ValueError(u"Нульовий напрямний вектор у LocalFrame.")
    return (v[0] / length, v[1] / length, v[2] / length)


class LocalFrame(object):
    """Права ортонормована локальна система координат для побудови деталей у мм."""

    def __init__(self, origin_mm=(0.0, 0.0, 0.0), z_axis=(0.0, 0.0, 1.0), x_hint=(1.0, 0.0, 0.0)):
        self.o = (float(origin_mm[0]), float(origin_mm[1]), float(origin_mm[2]))
        self.z = _vec_norm(z_axis)

        xh = _vec_norm(x_hint)
        if abs(_vec_dot(xh, self.z)) > 0.999:
            xh = (0.0, 1.0, 0.0) if abs(self.z[1]) < 0.9 else (1.0, 0.0, 0.0)

        dot_xz = _vec_dot(xh, self.z)
        x_ortho = (xh[0] - dot_xz * self.z[0], xh[1] - dot_xz * self.z[1], xh[2] - dot_xz * self.z[2])
        self.x = _vec_norm(x_ortho)
        self.y = _vec_norm(_vec_cross(self.z, self.x))

        self.x_dir = Direction.Create(self.x[0], self.x[1], self.x[2]) if "Direction" in globals() else None
        self.y_dir = Direction.Create(self.y[0], self.y[1], self.y[2]) if "Direction" in globals() else None
        self.z_dir = Direction.Create(self.z[0], self.z[1], self.z[2]) if "Direction" in globals() else None

    @staticmethod
    def world():
        return LocalFrame((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))

    def xz_plane_frame(self, origin_pt=None):
        """Return a LocalFrame for XZ-plane profiles (local X = lf.x, local Y = +lf.z, local Z = -lf.y)."""
        o = self.o if origin_pt is None else origin_pt
        return LocalFrame(o, (-self.y[0], -self.y[1], -self.y[2]), self.x)

    def pt(self, lx_mm, ly_mm, lz_mm):
        wx = self.o[0] + lx_mm * self.x[0] + ly_mm * self.y[0] + lz_mm * self.z[0]
        wy = self.o[1] + lx_mm * self.x[1] + ly_mm * self.y[1] + lz_mm * self.z[1]
        wz = self.o[2] + lx_mm * self.x[2] + ly_mm * self.y[2] + lz_mm * self.z[2]
        return Point.Create(wx * MM, wy * MM, wz * MM)

    def frame_at(self, lx_mm, ly_mm, lz_mm):
        return Frame.Create(self.pt(lx_mm, ly_mm, lz_mm), self.x_dir, self.y_dir)

    def plane_xy(self, lz_mm):
        return Plane.Create(self.frame_at(0.0, 0.0, lz_mm))

    def plane_xz(self):
        return Plane.Create(Frame.Create(self.pt(0.0, 0.0, 0.0), self.x_dir, self.z_dir))

    def axis_z(self):
        return Line.Create(self.pt(0.0, 0.0, 0.0), self.z_dir)


# ==============================================================================
# 2. ГЕОМЕТРИЧНІ ПРИМІТИВИ В ПАМ'ЯТІ ЯДРА (GEOPRIMITIVES)
# ==============================================================================
class GeoPrimitives(object):
    """Базові 3D-примітиви в пам'яті ядра (Mod.Body), усі вхідні розміри в мм."""

    @staticmethod
    def _body_list(items):
        lst = List[Body]()
        for b in items:
            lst.Add(b)
        return lst

    @staticmethod
    def cylinder(lf, radius_mm, z0_mm, z1_mm, cx_mm=0.0, cy_mm=0.0):
        if radius_mm <= 0.0:
            raise ValueError(u"Радіус циліндра має бути > 0 (отримано {0}).".format(radius_mm))
        height = z1_mm - z0_mm
        if height <= 1e-6:
            raise ValueError(u"Висота циліндра має бути > 0 (z0={0}, z1={1}).".format(z0_mm, z1_mm))

        circle = Circle.Create(lf.frame_at(cx_mm, cy_mm, z0_mm), radius_mm * MM)
        segs = List[ITrimmedCurve]()
        segs.Add(CurveSegment.Create(circle))
        return Body.ExtrudeProfile(Profile(lf.plane_xy(z0_mm), segs), height * MM)

    @staticmethod
    def hollow_cylinder(lf, r_in_mm, r_out_mm, z0_mm, z1_mm, cx_mm=0.0, cy_mm=0.0):
        if r_in_mm <= 0.0 or r_out_mm <= 0.0:
            raise ValueError(u"Радіуси кільця мають бути > 0.")
        if r_in_mm >= r_out_mm:
            raise ValueError(u"Внутрішній радіус ({0}) має бути меншим за зовнішній ({1}).".format(r_in_mm, r_out_mm))
        outer = GeoPrimitives.cylinder(lf, r_out_mm, z0_mm, z1_mm, cx_mm, cy_mm)
        inner = GeoPrimitives.cylinder(lf, r_in_mm, z0_mm - 1.0, z1_mm + 1.0, cx_mm, cy_mm)
        outer.Subtract(GeoPrimitives._body_list([inner]))
        return outer

    @staticmethod
    def hex_prism(lf, s_flats_mm, z0_mm, z1_mm, cx_mm=0.0, cy_mm=0.0, rot_rad=0.0):
        if s_flats_mm <= 0.0:
            raise ValueError(u"Розмір під ключ S має бути > 0.")
        height = z1_mm - z0_mm
        if height <= 1e-6:
            raise ValueError(u"Висота шестигранника має бути > 0.")

        r_circ = s_flats_mm / math.sqrt(3.0)
        pts = []
        for k in range(6):
            ang = rot_rad + k * (math.pi / 3.0)
            pts.append(lf.pt(cx_mm + r_circ * math.cos(ang), cy_mm + r_circ * math.sin(ang), z0_mm))

        segs = List[ITrimmedCurve]()
        for k in range(6):
            segs.Add(CurveSegment.Create(pts[k], pts[(k + 1) % 6]))
        return Body.ExtrudeProfile(Profile(lf.plane_xy(z0_mm), segs), height * MM)

    @staticmethod
    def clone_body_circle(lf, proto_body, r_circle_mm, count, half_step=True, dz_mm=0.0):
        """
        Клонує прототипне тіло в пам'яті по колу радіусом r_circle_mm (count шт.)
        у локальній системі lf зі зміщенням dz_mm уздовж осі lf.z.
        """
        step = (2.0 * math.pi) / float(count)
        start_ang = (0.5 * step) if half_step else 0.0
        result = []
        for k in range(count):
            ang = start_ang + k * step
            lx = r_circle_mm * math.cos(ang)
            ly = r_circle_mm * math.sin(ang)
            wx = (lx * lf.x[0] + ly * lf.y[0] + dz_mm * lf.z[0]) * MM
            wy = (lx * lf.x[1] + ly * lf.y[1] + dz_mm * lf.z[1]) * MM
            wz = (lx * lf.x[2] + ly * lf.y[2] + dz_mm * lf.z[2]) * MM
            clone = proto_body.Copy()
            clone.Transform(Matrix.CreateTranslation(Vector.Create(wx, wy, wz)))
            result.append(clone)
        return result

    @staticmethod
    def extrude_xy_contour(lf, contour, z0_mm, z1_mm):
        """
        Витягує замкнений 2D-контур із відрізків ('line', (x1, y1), (x2, y2)) та дуг
        ('arc', cx, cy, r, a0_rad, a1_rad) у площині lf.plane_xy(z0_mm) до z1_mm.
        """
        height = z1_mm - z0_mm
        if height <= 1e-6:
            raise ValueError(u"Довжина витягування L має бути > 0.")
        segs = List[ITrimmedCurve]()
        for seg in contour:
            if seg[0] == "line":
                p1_xy, p2_xy = seg[1], seg[2]
                if math.hypot(p2_xy[0] - p1_xy[0], p2_xy[1] - p1_xy[1]) <= 1e-5:
                    continue
                segs.Add(CurveSegment.Create(
                    lf.pt(p1_xy[0], p1_xy[1], z0_mm),
                    lf.pt(p2_xy[0], p2_xy[1], z0_mm),
                ))
            elif seg[0] == "arc":
                _, cx, cy, r, a0, a1 = seg
                da = float(a1) - float(a0)
                if r <= 1e-5 or abs(da) <= 1e-6:
                    continue
                if "Interval" in globals():
                    ca, sa = math.cos(a0), math.sin(a0)
                    u_x = ca * lf.x[0] + sa * lf.y[0]
                    u_y = ca * lf.x[1] + sa * lf.y[1]
                    u_z = ca * lf.x[2] + sa * lf.y[2]
                    sgn = 1.0 if da > 0.0 else -1.0
                    v_x = sgn * (-sa * lf.x[0] + ca * lf.y[0])
                    v_y = sgn * (-sa * lf.x[1] + ca * lf.y[1])
                    v_z = sgn * (-sa * lf.x[2] + ca * lf.y[2])
                    arc_frame = Frame.Create(
                        lf.pt(cx, cy, z0_mm),
                        Direction.Create(u_x, u_y, u_z),
                        Direction.Create(v_x, v_y, v_z),
                    )
                    arc_circle = Circle.Create(arc_frame, float(r) * MM)
                    segs.Add(CurveSegment.Create(arc_circle, Interval.Create(0.0, abs(da))))
                else:
                    p_center = lf.pt(cx, cy, z0_mm)
                    p_start = lf.pt(cx + r * math.cos(a0), cy + r * math.sin(a0), z0_mm)
                    p_end = lf.pt(cx + r * math.cos(a1), cy + r * math.sin(a1), z0_mm)
                    arc_axis = lf.z_dir if da > 0.0 else Direction.Create(-lf.z[0], -lf.z[1], -lf.z[2])
                    segs.Add(CurveSegment.CreateArc(p_center, p_start, p_end, arc_axis))
        if segs.Count < 3:
            raise ValueError(u"Вироджений 2D-контур профілю.")
        return Body.ExtrudeProfile(Profile(lf.plane_xy(z0_mm), segs), height * MM)

    @staticmethod
    def box(lf, x0_mm, x1_mm, y0_mm, y1_mm, z0_mm, z1_mm):
        """Створює прямокутний паралелепіпед [x0..x1] × [y0..y1] × [z0..z1] у локальній системі lf."""
        x0, x1 = float(x0_mm), float(x1_mm)
        y0, y1 = float(y0_mm), float(y1_mm)
        if x1 <= x0 + 1e-5 or y1 <= y0 + 1e-5:
            raise ValueError(u"Некоректні габарити паралелепіпеда.")
        contour = [
            ("line", (x0, y0), (x1, y0)),
            ("line", (x1, y0), (x1, y1)),
            ("line", (x1, y1), (x0, y1)),
            ("line", (x0, y1), (x0, y0)),
        ]
        return GeoPrimitives.extrude_xy_contour(lf, contour, z0_mm, z1_mm)

    @staticmethod
    def extrude_polygon_xy(lf, pts_xy, z0_mm, z1_mm):
        """Витягує довільний замкнений 2D-полігон [(x, y), ...] вздовж осі lf.z від z0 до z1."""
        if not pts_xy or len(pts_xy) < 3:
            raise ValueError(u"Полігон повинен містити щонайменше 3 точки.")
        n = len(pts_xy)
        contour = []
        for i in range(n):
            p1 = pts_xy[i]
            p2 = pts_xy[(i + 1) % n]
            if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) > 1e-5:
                contour.append(("line", (float(p1[0]), float(p1[1])), (float(p2[0]), float(p2[1]))))
        return GeoPrimitives.extrude_xy_contour(lf, contour, z0_mm, z1_mm)

    @staticmethod
    def annular_sector(lf, r_in_mm, r_out_mm, a0_rad, a1_rad, z0_mm, z1_mm):
        """Витягує циліндричний сектор (дугову пластину / стопорне кільце / підкладний лист) від a0 до a1."""
        ri = float(r_in_mm)
        ro = float(r_out_mm)
        a0 = float(a0_rad)
        a1 = float(a1_rad)
        if ri <= 0.0 or ro <= ri + 1e-4 or abs(a1 - a0) <= 1e-4:
            raise ValueError(u"Некоректні параметри кільцевого сектора.")
        p_in0 = (ri * math.cos(a0), ri * math.sin(a0))
        p_out0 = (ro * math.cos(a0), ro * math.sin(a0))
        p_out1 = (ro * math.cos(a1), ro * math.sin(a1))
        p_in1 = (ri * math.cos(a1), ri * math.sin(a1))
        contour = [
            ("line", p_in0, p_out0),
            ("arc", 0.0, 0.0, ro, a0, a1),
            ("line", p_out1, p_in1),
            ("arc", 0.0, 0.0, ri, a1, a0),
        ]
        return GeoPrimitives.extrude_xy_contour(lf, contour, z0_mm, z1_mm)

    @staticmethod
    def loft_circles(lf, cx1, cy1, r1, z1, cx2, cy2, r2, z2):
        """
        Створює похилий конічний перехід (лофт) між двома паралельними колами
        (cx1, cy1, r1, z1) та (cx2, cy2, r2, z2) у системі lf.
        """
        if r1 <= 0.0 or r2 <= 0.0 or abs(float(z2) - float(z1)) <= 1e-5:
            raise ValueError(u"Некоректні параметри лофту кіл.")

        c1 = Circle.Create(lf.frame_at(cx1, cy1, z1), float(r1) * MM)
        c2 = Circle.Create(lf.frame_at(cx2, cy2, z2), float(r2) * MM)
        segs1 = List[ITrimmedCurve]()
        segs1.Add(CurveSegment.Create(c1))
        segs2 = List[ITrimmedCurve]()
        segs2.Add(CurveSegment.Create(c2))

        # Спроба 1: швидка побудова в пам'яті ядра через Body.LoftProfiles
        if hasattr(Body, "LoftProfiles") and ICollection is not None:
            try:
                profs = List[ICollection[ITrimmedCurve]]()
                profs.Add(segs1)
                profs.Add(segs2)
                b_mem = Body.LoftProfiles(profs, False, True)
                if b_mem is not None and getattr(b_mem, "IsClosed", True):
                    return b_mem
            except Exception:
                pass

        # Спроба 2: Loft.Create по двох тимчасових плоских дисках (з повним очищенням)
        root = GetRootPart()
        existing = set(root.Bodies)
        temp_1 = None
        temp_2 = None
        created_temps = []
        try:
            p1_body = Body.CreatePlanarBody(lf.plane_xy(z1), segs1)
            p2_body = Body.CreatePlanarBody(lf.plane_xy(z2), segs2)
            temp_1 = DesignBody.Create(root, "_Temp_Loft_1", p1_body)
            temp_2 = DesignBody.Create(root, "_Temp_Loft_2", p2_body)

            f_list = List[IDesignFace]()
            for f in temp_1.Faces:
                f_list.Add(f)
            for f in temp_2.Faces:
                f_list.Add(f)
            sel = FaceSelection.Create(f_list)

            opts = LoftOptions()
            try:
                opts.IsRuled = True
            except Exception:
                pass
            try:
                if "GeometryCommandOptions" in globals():
                    gco = GeometryCommandOptions()
                    gco.ExtrudeType = ExtrudeType.ForceIndependent
                    opts.GeometryCommandOptions = gco
            except Exception:
                pass

            res = Loft.Create(sel, None, opts)
            loft_db = None
            if res is not None and hasattr(res, "CreatedBodies") and res.CreatedBodies.Count > 0:
                loft_db = res.CreatedBodies[0]
                for cb in res.CreatedBodies:
                    created_temps.append(cb)
            else:
                new_bodies = [b for b in root.Bodies if b not in existing and b not in (temp_1, temp_2)]
                if not new_bodies:
                    raise RuntimeError(u"Loft.Create не створив тіло ексцентричного переходу.")
                loft_db = new_bodies[-1]
                created_temps.extend(new_bodies)

            return loft_db.Shape.Copy()
        finally:
            to_delete = List[IDesignBody]()
            seen = set()
            for cand in [temp_1, temp_2] + created_temps:
                if cand is not None and cand not in seen:
                    seen.add(cand)
                    try:
                        if cand in root.Bodies:
                            to_delete.Add(cand)
                    except Exception:
                        pass
            if to_delete.Count > 0:
                try:
                    Delete.Execute(BodySelection.Create(to_delete))
                except Exception:
                    pass

    @staticmethod
    def revolve_rz_profile(lf, pts_rz_mm):
        """
        Створює тіло обертання в пам'яті ядра (Body) із замкненого (r, z) профілю.
        Використовує ExtrudeType.ForceIndependent та try/finally для повної ізоляції.
        """
        if not pts_rz_mm or len(pts_rz_mm) < 3:
            raise ValueError(u"Профіль обертання повинен містити щонайменше 3 точки.")

        clean_pts = []
        for r_val, z_val in pts_rz_mm:
            if r_val < -1e-6:
                raise ValueError(u"Радіус r у профілі обертання не може бути від'ємним.")
            r_c = max(0.0, float(r_val))
            z_c = float(z_val)
            if not clean_pts or math.hypot(r_c - clean_pts[-1][0], z_c - clean_pts[-1][1]) > 1e-5:
                clean_pts.append((r_c, z_c))
        if len(clean_pts) > 1 and math.hypot(clean_pts[0][0] - clean_pts[-1][0], clean_pts[0][1] - clean_pts[-1][1]) <= 1e-5:
            clean_pts.pop()
        if len(clean_pts) < 3:
            raise ValueError(u"Вироджений профіль обертання (менше 3 унікальних точок).")

        segs = List[ITrimmedCurve]()
        n = len(clean_pts)
        for i in range(n):
            p1 = lf.pt(clean_pts[i][0], 0.0, clean_pts[i][1])
            p2 = lf.pt(clean_pts[(i + 1) % n][0], 0.0, clean_pts[(i + 1) % n][1])
            segs.Add(CurveSegment.Create(p1, p2))

        root = GetRootPart()
        existing = set(root.Bodies)
        temp_surf = None
        created_temps = []

        try:
            planar = Body.CreatePlanarBody(lf.plane_xz(), segs)
            temp_surf = DesignBody.Create(root, "_Temp_Rev_Surf", planar)

            opts = RevolveFaceOptions()
            opts.ExtrudeType = ExtrudeType.ForceIndependent
            res = RevolveFaces.Execute(
                FaceSelection.Create(temp_surf.Faces),
                lf.axis_z(),
                2.0 * math.pi,
                opts,
            )

            rev_db = None
            if res is not None and hasattr(res, "CreatedBodies") and res.CreatedBodies.Count > 0:
                rev_db = res.CreatedBodies[0]
                for cb in res.CreatedBodies:
                    created_temps.append(cb)
            else:
                new_bodies = [b for b in root.Bodies if b not in existing and b != temp_surf]
                if not new_bodies:
                    raise RuntimeError(u"RevolveFaces не створив тіло обертання.")
                rev_db = new_bodies[-1]
                created_temps.extend(new_bodies)

            return rev_db.Shape.Copy()
        finally:
            to_delete = List[IDesignBody]()
            seen = set()
            for cand in [temp_surf] + created_temps:
                if cand is not None and cand not in seen:
                    seen.add(cand)
                    try:
                        if cand in root.Bodies:
                            to_delete.Add(cand)
                    except Exception:
                        pass
            if to_delete.Count > 0:
                try:
                    Delete.Execute(BodySelection.Create(to_delete))
                except Exception:
                    pass

    @staticmethod
    def revolve_rz_segments(lf, segments):
        """
        Створює тіло обертання в пам'яті ядра (Body) із замкненого (r, z) профілю,
        заданого аналітичними сегментами:
          - ("line", (r0, z0), (r1, z1))
          - ("arc", (rc, zc), radius, a0, a1)
          - ("ellipse", (rc, zc), a_r, b_z, a0, a1)
          - ("spline", [(r0, z0), ...])
        У тестовому середовищі без Ellipse/NurbsCurve/Interval автоматично семплює в полілінію.
        """
        if not segments:
            raise ValueError(u"Профіль обертання не може бути порожнім.")

        has_analytic_api = (
            ("Ellipse" in globals())
            and ("NurbsCurve" in globals())
            and ("Interval" in globals())
            and ("Circle" in globals())
        )
        if not has_analytic_api:
            sampled = []
            for seg in segments:
                kind = seg[0]
                if kind == "line":
                    sampled.append((max(0.0, float(seg[1][0])), float(seg[1][1])))
                    sampled.append((max(0.0, float(seg[2][0])), float(seg[2][1])))
                elif kind in ("arc", "ellipse"):
                    rc, zc = float(seg[1][0]), float(seg[1][1])
                    if kind == "arc":
                        ar, bz = float(seg[2]), float(seg[2])
                        a0, a1 = float(seg[3]), float(seg[4])
                    else:
                        ar, bz = float(seg[2]), float(seg[3])
                        a0, a1 = float(seg[4]), float(seg[5])
                    n_s = 16
                    for k in range(n_s + 1):
                        ang = a0 + (a1 - a0) * (float(k) / float(n_s))
                        sampled.append((max(0.0, rc + ar * math.cos(ang)), zc + bz * math.sin(ang)))
                elif kind == "spline":
                    for r_v, z_v in seg[1]:
                        sampled.append((max(0.0, float(r_v)), float(z_v)))
                else:
                    raise ValueError(u"Невідомий тип сегмента профілю: {0}".format(kind))
            return GeoPrimitives.revolve_rz_profile(lf, sampled)

        segs = List[ITrimmedCurve]()
        for seg in segments:
            kind = seg[0]
            if kind == "line":
                r0, z0 = max(0.0, float(seg[1][0])), float(seg[1][1])
                r1, z1 = max(0.0, float(seg[2][0])), float(seg[2][1])
                if math.hypot(r1 - r0, z1 - z0) <= 1e-5:
                    continue
                segs.Add(CurveSegment.Create(lf.pt(r0, 0.0, z0), lf.pt(r1, 0.0, z1)))
            elif kind in ("arc", "ellipse"):
                rc, zc = float(seg[1][0]), float(seg[1][1])
                if kind == "arc":
                    ar, bz = float(seg[2]), float(seg[2])
                    a0, a1 = float(seg[3]), float(seg[4])
                else:
                    ar, bz = float(seg[2]), float(seg[3])
                    a0, a1 = float(seg[4]), float(seg[5])
                if abs(a1 - a0) <= 1e-6 or ar <= 1e-5 or bz <= 1e-5:
                    continue
                if abs(ar - bz) <= 1e-4:
                    crv = Circle.Create(Frame.Create(lf.pt(rc, 0.0, zc), lf.x_dir, lf.z_dir), ar * MM)
                    iv = Interval.Create(min(a0, a1), max(a0, a1))
                    segs.Add(CurveSegment.Create(crv, iv, bool(a1 < a0)))
                elif ar > bz:
                    crv = Ellipse.Create(Frame.Create(lf.pt(rc, 0.0, zc), lf.x_dir, lf.z_dir), ar * MM, bz * MM)
                    iv = Interval.Create(min(a0, a1), max(a0, a1))
                    segs.Add(CurveSegment.Create(crv, iv, bool(a1 < a0)))
                else:
                    u0 = 0.5 * math.pi - a0
                    u1 = 0.5 * math.pi - a1
                    crv = Ellipse.Create(Frame.Create(lf.pt(rc, 0.0, zc), lf.z_dir, lf.x_dir), bz * MM, ar * MM)
                    iv = Interval.Create(min(u0, u1), max(u0, u1))
                    segs.Add(CurveSegment.Create(crv, iv, bool(u1 < u0)))
            elif kind == "spline":
                pts_rz = seg[1]
                if not pts_rz or len(pts_rz) < 2:
                    continue
                pt_list = List[Point]()
                for r_v, z_v in pts_rz:
                    pt_list.Add(lf.pt(max(0.0, float(r_v)), 0.0, float(z_v)))
                crv = NurbsCurve.CreateFromKnotPoints(False, pt_list)
                segs.Add(CurveSegment.Create(crv))
            else:
                raise ValueError(u"Невідомий тип сегмента профілю: {0}".format(kind))

        if segs.Count < 2:
            raise ValueError(u"Вироджений аналітичний профіль обертання.")

        root = GetRootPart()
        existing = set(root.Bodies)
        temp_surf = None
        created_temps = []

        try:
            planar = Body.CreatePlanarBody(lf.plane_xz(), segs)
            temp_surf = DesignBody.Create(root, "_Temp_Rev_Surf", planar)

            opts = RevolveFaceOptions()
            opts.ExtrudeType = ExtrudeType.ForceIndependent
            res = RevolveFaces.Execute(
                FaceSelection.Create(temp_surf.Faces),
                lf.axis_z(),
                2.0 * math.pi,
                opts,
            )

            rev_db = None
            if res is not None and hasattr(res, "CreatedBodies") and res.CreatedBodies.Count > 0:
                rev_db = res.CreatedBodies[0]
                for cb in res.CreatedBodies:
                    created_temps.append(cb)
            else:
                new_bodies = [b for b in root.Bodies if b not in existing and b != temp_surf]
                if not new_bodies:
                    raise RuntimeError(u"RevolveFaces не створив тіло обертання.")
                rev_db = new_bodies[-1]
                created_temps.extend(new_bodies)

            return rev_db.Shape.Copy()
        finally:
            to_delete = List[IDesignBody]()
            seen = set()
            for cand in [temp_surf] + created_temps:
                if cand is not None and cand not in seen:
                    seen.add(cand)
                    try:
                        if cand in root.Bodies:
                            to_delete.Add(cand)
                    except Exception:
                        pass
            if to_delete.Count > 0:
                try:
                    Delete.Execute(BodySelection.Create(to_delete))
                except Exception:
                    pass

    @staticmethod
    def revolve_disk_arc(lf, r_bend_mm, r_sec_mm, angle_rad):
        """
        Обертає круг радіусом r_sec_mm із центром у (r_bend_mm, 0, 0) у площині XZ
        навколо осі Z на кут angle_rad (радіани) — для побудови відводів і тороїдальних доріжок.
        """
        if r_bend_mm <= r_sec_mm + 0.1:
            raise ValueError(u"Радіус згину R ({0}) має бути більшим за радіус труби ({1}).".format(r_bend_mm, r_sec_mm))
        if angle_rad <= 1e-4 or angle_rad > 2.0 * math.pi + 1e-4:
            raise ValueError(u"Кут згину має бути в межах (0°; 360°].")

        frame_xz = Frame.Create(lf.pt(r_bend_mm, 0.0, 0.0), lf.x_dir, lf.z_dir)
        circle = Circle.Create(frame_xz, r_sec_mm * MM)
        segs = List[ITrimmedCurve]()
        segs.Add(CurveSegment.Create(circle))

        root = GetRootPart()
        existing = set(root.Bodies)
        temp_surf = None
        created_temps = []

        try:
            planar = Body.CreatePlanarBody(lf.plane_xz(), segs)
            temp_surf = DesignBody.Create(root, "_Temp_Elbow_Disk", planar)

            opts = RevolveFaceOptions()
            opts.ExtrudeType = ExtrudeType.ForceIndependent
            res = RevolveFaces.Execute(
                FaceSelection.Create(temp_surf.Faces),
                lf.axis_z(),
                float(angle_rad),
                opts,
            )

            rev_db = None
            if res is not None and hasattr(res, "CreatedBodies") and res.CreatedBodies.Count > 0:
                rev_db = res.CreatedBodies[0]
                for cb in res.CreatedBodies:
                    created_temps.append(cb)
            else:
                new_bodies = [b for b in root.Bodies if b not in existing and b != temp_surf]
                if not new_bodies:
                    raise RuntimeError(u"RevolveFaces не створив дугове тіло відводу.")
                rev_db = new_bodies[-1]
                created_temps.extend(new_bodies)

            return rev_db.Shape.Copy()
        finally:
            to_delete = List[IDesignBody]()
            seen = set()
            for cand in [temp_surf] + created_temps:
                if cand is not None and cand not in seen:
                    seen.add(cand)
                    try:
                        if cand in root.Bodies:
                            to_delete.Add(cand)
                    except Exception:
                        pass
            if to_delete.Count > 0:
                try:
                    Delete.Execute(BodySelection.Create(to_delete))
                except Exception:
                    pass

    @staticmethod
    def sphere(lf, radius_mm, cx_mm=0.0, cy_mm=0.0, cz_mm=0.0):
        """
        Створює точну аналітичну сферу (обертання істинного півкола на 360° навколо осі Z)
        без багатогранної апроксимації — одна гладка сферична грань.
        """
        r = float(radius_mm)
        if r <= 1e-4:
            raise ValueError(u"Радіус сфери має бути > 0 (отримано {0}).".format(radius_mm))

        ox = lf.o[0] + cx_mm * lf.x[0] + cy_mm * lf.y[0] + cz_mm * lf.z[0]
        oy = lf.o[1] + cx_mm * lf.x[1] + cy_mm * lf.y[1] + cz_mm * lf.z[1]
        oz = lf.o[2] + cx_mm * lf.x[2] + cy_mm * lf.y[2] + cz_mm * lf.z[2]
        lf_c = LocalFrame((ox, oy, oz), lf.z, lf.x)

        p_bot = lf_c.pt(0.0, 0.0, -r)
        p_top = lf_c.pt(0.0, 0.0, r)
        segs = List[ITrimmedCurve]()
        if "Interval" in globals():
            # У системі (u = -z, v = +x) дуга [0; pi] іде від (0, 0, -r) через (+r, 0, 0) до (0, 0, +r)
            u_dir = Direction.Create(-lf_c.z[0], -lf_c.z[1], -lf_c.z[2])
            arc_frame = Frame.Create(lf_c.pt(0.0, 0.0, 0.0), u_dir, lf_c.x_dir)
            arc_circle = Circle.Create(arc_frame, r * MM)
            segs.Add(CurveSegment.Create(arc_circle, Interval.Create(0.0, math.pi)))
        else:
            arc_axis = Direction.Create(-lf_c.y[0], -lf_c.y[1], -lf_c.y[2])
            segs.Add(CurveSegment.CreateArc(lf_c.pt(0.0, 0.0, 0.0), p_bot, p_top, arc_axis))
        segs.Add(CurveSegment.Create(p_top, p_bot))

        root = GetRootPart()
        existing = set(root.Bodies)
        temp_surf = None
        created_temps = []

        try:
            planar = Body.CreatePlanarBody(lf_c.plane_xz(), segs)
            temp_surf = DesignBody.Create(root, "_Temp_Sphere_Surf", planar)

            opts = RevolveFaceOptions()
            opts.ExtrudeType = ExtrudeType.ForceIndependent
            res = RevolveFaces.Execute(
                FaceSelection.Create(temp_surf.Faces),
                lf_c.axis_z(),
                2.0 * math.pi,
                opts,
            )

            rev_db = None
            if res is not None and hasattr(res, "CreatedBodies") and res.CreatedBodies.Count > 0:
                rev_db = res.CreatedBodies[0]
                for cb in res.CreatedBodies:
                    created_temps.append(cb)
            else:
                new_bodies = [b for b in root.Bodies if b not in existing and b != temp_surf]
                if not new_bodies:
                    raise RuntimeError(u"RevolveFaces не створив сферичне тіло.")
                rev_db = new_bodies[-1]
                created_temps.extend(new_bodies)

            return rev_db.Shape.Copy()
        finally:
            to_delete = List[IDesignBody]()
            seen = set()
            for cand in [temp_surf] + created_temps:
                if cand is not None and cand not in seen:
                    seen.add(cand)
                    try:
                        if cand in root.Bodies:
                            to_delete.Add(cand)
                    except Exception:
                        pass
            if to_delete.Count > 0:
                try:
                    Delete.Execute(BodySelection.Create(to_delete))
                except Exception:
                    pass

    @staticmethod
    def split_shank_faces(lf, mod_body, shank_radius_mm, z_splits_mm):
        """
        Розрізає циліндричну поверхню стержня (радіус shank_radius_mm) площинами Z = z_split
        у локальній системі lf — для автоматичного виділення зони Bolt Pretension в Ansys Mechanical.
        Виконується один раз на прототипі в тимчасовому DesignBody до клонування по колу.
        """
        if not z_splits_mm or "DesignBody" not in globals():
            return mod_body

        r_target_m = float(shank_radius_mm) * MM
        r_tol_m = max(0.05 * MM, 0.02 * r_target_m)
        cut_half = max(float(shank_radius_mm) * 2.5, 10.0)

        root = GetRootPart()
        temp_db = None
        temp_extras = []

        try:
            temp_db = DesignBody.Create(root, "_Temp_PT_Split", mod_body.Copy())

            for z_mm in sorted(set([float(z) for z in z_splits_mm])):
                cyl_faces = List[IDesignFace]()
                for f in temp_db.Faces:
                    try:
                        geom = f.Shape.Geometry
                        if geom.GetType().Name == "Cylinder" and abs(geom.Radius - r_target_m) <= r_tol_m:
                            ax = getattr(geom, "Axis", None)
                            if ax is not None:
                                d = getattr(ax, "Direction", None)
                                if d is not None:
                                    dot = abs(d.X * lf.z[0] + d.Y * lf.z[1] + d.Z * lf.z[2])
                                    if dot < 0.99:
                                        continue
                            cyl_faces.Add(f)
                    except Exception:
                        pass
                if cyl_faces.Count == 0:
                    continue

                before_cnt = temp_db.Faces.Count
                f_sel = FaceSelection.Create(cyl_faces)
                done = False

                # Спроба 1: плоский прямокутний різак (надійно у V241/V252)
                if "SplitFace" in globals():
                    cutter_db = None
                    try:
                        p0 = lf.pt(-cut_half, -cut_half, z_mm)
                        p1 = lf.pt(cut_half, -cut_half, z_mm)
                        p2 = lf.pt(cut_half, cut_half, z_mm)
                        p3 = lf.pt(-cut_half, cut_half, z_mm)
                        segs = List[ITrimmedCurve]()
                        segs.Add(CurveSegment.Create(p0, p1))
                        segs.Add(CurveSegment.Create(p1, p2))
                        segs.Add(CurveSegment.Create(p2, p3))
                        segs.Add(CurveSegment.Create(p3, p0))
                        c_body = Body.CreatePlanarBody(lf.plane_xy(z_mm), segs)
                        cutter_db = DesignBody.Create(root, "_Temp_PT_Cut", c_body)
                        c_faces = List[IDesignFace]()
                        for cf in cutter_db.Faces:
                            c_faces.Add(cf)
                        c_sel = FaceSelection.Create(c_faces)
                        try:
                            SplitFace.ByCutter(f_sel, c_sel)
                        except TypeError:
                            SplitFace.ByCutter(f_sel, c_sel, False)
                        done = (temp_db.Faces.Count > before_cnt)
                    except Exception:
                        done = False
                    finally:
                        if cutter_db is not None:
                            try:
                                Delete.Execute(BodySelection.Create(cutter_db))
                            except Exception:
                                temp_extras.append(cutter_db)

                # Спроба 2: вдруковування (ProjectToSolid) кільцевої кривої в циліндричну грань
                if (not done) and ("ProjectToSolid" in globals()) and ("DesignCurve" in globals()):
                    dc = None
                    try:
                        cir = Circle.Create(lf.frame_at(0.0, 0.0, z_mm), r_target_m)
                        dc = DesignCurve.Create(root, CurveSegment.Create(cir))
                        c_sel = CurveSelection.Create(dc)
                        if "ProjectToSolidOptions" in globals():
                            try:
                                ProjectToSolid.Execute(c_sel, f_sel, Selection.Empty(), ProjectToSolidOptions())
                            except TypeError:
                                ProjectToSolid.Execute(c_sel, f_sel, Selection.Create(root))
                        else:
                            try:
                                ProjectToSolid.Execute(c_sel, f_sel, Selection.Create(root))
                            except TypeError:
                                ProjectToSolid.Execute(c_sel, f_sel, Selection.Empty())
                    except Exception:
                        pass
                    finally:
                        if dc is not None:
                            try:
                                Delete.Execute(CurveSelection.Create(dc))
                            except Exception:
                                pass

            return temp_db.Shape.Copy()
        except Exception as ex:
            print(u"[WARN] split_shank_faces: " + exc_to_unicode(ex))
            return mod_body
        finally:
            to_del = List[IDesignBody]()
            for cand in [temp_db] + temp_extras:
                if cand is not None:
                    try:
                        if cand in root.Bodies:
                            to_del.Add(cand)
                    except Exception:
                        pass
            if to_del.Count > 0:
                try:
                    Delete.Execute(BodySelection.Create(to_del))
                except Exception:
                    pass


# ==============================================================================
# 3. БУДІВЕЛЬНИКИ КРІПЛЕННЯ (ШАЙБИ, ГАЙКИ, БОЛТИ, ГВИНТИ, ШПИЛЬКИ)
# ==============================================================================
def build_flat_washer(lf, row, options):
    opts = options or {}
    d_in = req_float(row, u"d_in")
    d_out = req_float(row, u"d_out")
    t_val = req_float(row, u"t")
    chamfer = opt_float(row, u"chamfer", 0.0, allow_zero=True)
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()

    if d_in >= d_out:
        raise ValueError(u"Для шайби d_in ({0}) має бути меншим за d_out ({1}).".format(d_in, d_out))

    r_in = 0.5 * d_in
    r_out = 0.5 * d_out

    if lod == "FULL" and chamfer > 1e-4:
        max_ch = min(t_val, r_out - r_in) - 0.05
        if chamfer >= max_ch:
            raise ValueError(u"Фаска ({0}) завелика для перерізу шайби (t={1}, dr={2}).".format(
                chamfer, t_val, r_out - r_in
            ))
        pts = [
            (r_in, 0.0),
            (r_out, 0.0),
            (r_out, t_val - chamfer),
            (r_out - chamfer, t_val),
            (r_in, t_val),
        ]
        body = GeoPrimitives.revolve_rz_profile(lf, pts)
    else:
        body = GeoPrimitives.hollow_cylinder(lf, r_in, r_out, 0.0, t_val)

    return [(u"Washer_" + to_unicode(row["size"]), body)]


def build_spring_washer(lf, row, options):
    """
    Пружинна шайба (Гровера) ГОСТ 6402-70 / DIN 127 B:
    - у режимі FEA: суцільне стиснуте кільце для чистої гекса-сітки;
    - у режимі FULL: кільце з косим розрізом під кутом 70° до опорної площини.
    """
    opts = options or {}
    d_in = req_float(row, u"d_in")
    d_out = req_float(row, u"d_out")
    t_val = req_float(row, u"t")
    gap = opt_float(row, u"gap", max(0.35, 0.35 * t_val), allow_zero=False)
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()

    if d_in >= d_out:
        raise ValueError(u"Для пружинної шайби d_in ({0}) має бути меншим за d_out ({1}).".format(d_in, d_out))

    r_in = 0.5 * d_in
    r_out = 0.5 * d_out
    body = GeoPrimitives.hollow_cylinder(lf, r_in, r_out, 0.0, t_val)

    if lod == "FULL":
        x0 = max(0.2, r_in - 1.5)
        x1 = r_out + 1.5
        hw = 0.5 * min(gap, 0.8 * t_val)
        skew = (t_val + 2.0) * math.tan(math.radians(20.0))
        z_bot = -1.0
        z_top = t_val + 1.0
        y_b0, y_b1 = -hw - 0.5 * skew, hw - 0.5 * skew
        y_t0, y_t1 = -hw + 0.5 * skew, hw + 0.5 * skew

        frame_yz = Frame.Create(lf.pt(x0, 0.0, 0.0), lf.y_dir, lf.z_dir)
        plane_yz = Plane.Create(frame_yz)
        p0 = lf.pt(x0, y_b0, z_bot)
        p1 = lf.pt(x0, y_b1, z_bot)
        p2 = lf.pt(x0, y_t1, z_top)
        p3 = lf.pt(x0, y_t0, z_top)
        segs = List[ITrimmedCurve]()
        segs.Add(CurveSegment.Create(p0, p1))
        segs.Add(CurveSegment.Create(p1, p2))
        segs.Add(CurveSegment.Create(p2, p3))
        segs.Add(CurveSegment.Create(p3, p0))
        cutter = Body.ExtrudeProfile(Profile(plane_yz, segs), (x1 - x0) * MM)
        body.Subtract(GeoPrimitives._body_list([cutter]))

    return [(u"SpringWasher_" + to_unicode(row["size"]), body)]


def _build_hex_chamfer_cutters(lf, s_flats, z_bot, z_top, cut_bottom=True, cut_top=True):
    r_flat = 0.5 * s_flats
    r_start = 0.97 * r_flat
    r_hex = s_flats / math.sqrt(3.0)
    r_bridge = r_hex + max(0.4, 0.02 * s_flats)
    r_out = r_bridge + max(1.0, 0.05 * s_flats)
    tan30 = math.tan(math.radians(30.0))
    dz_bridge = (r_bridge - r_start) * tan30
    dz_out = (r_out - r_start) * tan30

    if cut_bottom and cut_top and (2.0 * dz_bridge < (z_top - z_bot) - 0.2):
        pts_c = [
            (r_start, z_top),
            (r_bridge, z_top - dz_bridge),
            (r_bridge, z_bot + dz_bridge),
            (r_start, z_bot),
            (r_start, z_bot - 1.0),
            (r_out, z_bot - 1.0),
            (r_out, z_top + 1.0),
            (r_start, z_top + 1.0),
        ]
        return [GeoPrimitives.revolve_rz_profile(lf, pts_c)]

    cutters = []
    if cut_top:
        pts_top = [
            (r_start, z_top),
            (r_out, z_top - dz_out),
            (r_out, z_top + 1.0),
            (r_start, z_top + 1.0),
        ]
        cutters.append(GeoPrimitives.revolve_rz_profile(lf, pts_top))

    if cut_bottom:
        pts_bot = [
            (r_start, z_bot),
            (r_out, z_bot + dz_out),
            (r_out, z_bot - 1.0),
            (r_start, z_bot - 1.0),
        ]
        cutters.append(GeoPrimitives.revolve_rz_profile(lf, pts_bot))

    return cutters


def build_hex_nut(lf, row, options):
    opts = options or {}
    d_nom = req_float(row, u"d")
    s_flats = req_float(row, u"s")
    m_height = req_float(row, u"m")
    pitch = opt_float(row, u"pitch", 0.0, allow_zero=True)
    d_bore = opt_float(row, u"d_bore", 0.0, allow_zero=True)
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()

    if d_nom >= s_flats:
        raise ValueError(u"Для гайки діаметр d ({0}) має бути меншим за розмір під ключ S ({1}).".format(d_nom, s_flats))
    if d_bore > 0.0 and d_bore > d_nom:
        raise ValueError(u"Внутрішній діаметр отвору d_bore ({0}) не може перевищувати d ({1}).".format(d_bore, d_nom))

    nut_body = GeoPrimitives.hex_prism(lf, s_flats, 0.0, m_height)
    cutters = []

    if lod == "FULL":
        hole_d = d_bore if d_bore > 0.0 else d_nom
        r_bore = 0.5 * hole_d
        cutters.append(GeoPrimitives.cylinder(lf, r_bore, -1.0, m_height + 1.0))
        cutters.extend(_build_hex_chamfer_cutters(lf, s_flats, 0.0, m_height, cut_bottom=True, cut_top=True))

        c_in_raw = min(0.45 * pitch if pitch > 0.0 else 0.08 * d_nom, 0.5 * s_flats - r_bore - 0.3)
        c_in = min(c_in_raw, 0.15 * m_height)
        if c_in > 0.08:
            r_entry = r_bore + c_in
            r_min = max(0.2, 0.5 * r_bore)
            ext = 0.5
            pts_in_bot = [
                (r_min, -ext),
                (r_entry + ext, -ext),
                (r_bore, c_in),
                (r_min, c_in),
            ]
            pts_in_top = [
                (r_min, m_height - c_in),
                (r_bore, m_height - c_in),
                (r_entry + ext, m_height + ext),
                (r_min, m_height + ext),
            ]
            cutters.append(GeoPrimitives.revolve_rz_profile(lf, pts_in_bot))
            cutters.append(GeoPrimitives.revolve_rz_profile(lf, pts_in_top))
    else:
        cutters.append(GeoPrimitives.cylinder(lf, 0.5 * d_nom, -1.0, m_height + 1.0))

    nut_body.Subtract(GeoPrimitives._body_list(cutters))
    return [(u"Nut_" + to_unicode(row["size"]), nut_body)]


def build_hex_bolt(lf, row, options):
    opts = options or {}
    d_nom = req_float(row, u"d")
    s_flats = req_float(row, u"s")
    k_head = req_float(row, u"k")
    d_eff = opt_float(row, u"d_eff", d_nom, allow_zero=False)
    length = float(opts.get("length", 80.0))
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    use_d_eff = bool(opts.get("use_d_eff", False))
    pt_splits = opts.get("pretension_splits")

    if d_nom >= s_flats:
        raise ValueError(u"Для болта d ({0}) має бути меншим за S ({1}).".format(d_nom, s_flats))
    if length <= 0.0:
        raise ValueError(u"Довжина болта L має бути > 0.")

    d_shank = d_eff if (lod == "FEA" and use_d_eff) else d_nom
    r_shank = 0.5 * d_shank

    head = GeoPrimitives.hex_prism(lf, s_flats, -k_head, 0.0)
    if lod == "FULL":
        head_cutters = _build_hex_chamfer_cutters(lf, s_flats, -k_head, 0.0, cut_bottom=True, cut_top=False)
        head.Subtract(GeoPrimitives._body_list(head_cutters))

    overlap = min(0.5, 0.5 * k_head)
    shank = GeoPrimitives.cylinder(lf, r_shank, -overlap, length)

    if lod == "FULL":
        c_tip = min(0.1 * d_nom, 0.25 * length, 3.0)
        if c_tip > 0.1:
            r_out = r_shank + 1.0
            pts_tip = [
                (r_shank - c_tip, length),
                (r_out, length - c_tip - 1.0),
                (r_out, length + 1.0),
                (r_shank - c_tip, length + 1.0),
            ]
            tip_cutter = GeoPrimitives.revolve_rz_profile(lf, pts_tip)
            shank.Subtract(GeoPrimitives._body_list([tip_cutter]))

    head.Unite(GeoPrimitives._body_list([shank]))
    if pt_splits:
        head = GeoPrimitives.split_shank_faces(lf, head, r_shank, pt_splits)
    return [(u"Bolt_{0}x{1}".format(to_unicode(row["size"]), int(round(length))), head)]


def build_socket_cap_screw(lf, row, options):
    """
    Гвинт із циліндричною головкою та внутрішнім шестигранником (ГОСТ 11738-84 / ISO 4762 / DIN 912).
    Опорна площина головки Z = 0, головка в [-k; 0], стержень у [0; L].
    """
    opts = options or {}
    d_nom = req_float(row, u"d")
    dk = req_float(row, u"dk")
    k_head = req_float(row, u"k")
    s_sock = req_float(row, u"s")
    t_sock = req_float(row, u"t")
    d_eff = opt_float(row, u"d_eff", d_nom, allow_zero=False)
    length = float(opts.get("length", 40.0))
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    use_d_eff = bool(opts.get("use_d_eff", False))
    pt_splits = opts.get("pretension_splits")

    if dk <= d_nom or k_head <= 0.0 or length <= 0.0:
        raise ValueError(u"Некоректні розміри гвинта (d={0}, dk={1}, k={2}, L={3}).".format(d_nom, dk, k_head, length))

    d_shank = d_eff if (lod == "FEA" and use_d_eff) else d_nom
    r_shank = 0.5 * d_shank
    r_head = 0.5 * dk

    if lod == "FULL":
        c_top = min(0.08 * dk, 0.15 * k_head, 1.5)
        head = GeoPrimitives.cylinder(lf, r_head, -k_head, 0.0)
        head_cutters = []
        if c_top > 0.08:
            r_out = r_head + 1.0
            pts_hc = [
                (r_head - c_top, -k_head),
                (r_out, -k_head + c_top + 1.0),
                (r_out, -k_head - 1.0),
                (r_head - c_top, -k_head - 1.0),
            ]
            head_cutters.append(GeoPrimitives.revolve_rz_profile(lf, pts_hc))
        sock_depth = min(t_sock, k_head - 0.4)
        if sock_depth > 0.3 and s_sock < dk - 0.5:
            head_cutters.append(GeoPrimitives.hex_prism(lf, s_sock, -k_head - 1.0, -k_head + sock_depth))
        if head_cutters:
            head.Subtract(GeoPrimitives._body_list(head_cutters))
    else:
        head = GeoPrimitives.cylinder(lf, r_head, -k_head, 0.0)

    overlap = min(0.5, 0.5 * k_head)
    shank = GeoPrimitives.cylinder(lf, r_shank, -overlap, length)

    if lod == "FULL":
        c_tip = min(0.1 * d_nom, 0.25 * length, 3.0)
        if c_tip > 0.1:
            r_out = r_shank + 1.0
            pts_tip = [
                (r_shank - c_tip, length),
                (r_out, length - c_tip - 1.0),
                (r_out, length + 1.0),
                (r_shank - c_tip, length + 1.0),
            ]
            shank.Subtract(GeoPrimitives._body_list([GeoPrimitives.revolve_rz_profile(lf, pts_tip)]))

    head.Unite(GeoPrimitives._body_list([shank]))
    if pt_splits:
        head = GeoPrimitives.split_shank_faces(lf, head, r_shank, pt_splits)
    return [(u"Screw_{0}x{1}".format(to_unicode(row["size"]), int(round(length))), head)]


def build_stud(lf, row, options):
    """
    Будує шпильку:
    - фланцеву (ГОСТ 9066-75): циліндр [0; L];
    - корпусну (ГОСТ 22032..22038, з b1 > 0): угвинчуваний кінець [-b1; 0], робоча довжина [0; L].
    """
    opts = options or {}
    d_nom = req_float(row, u"d")
    d_eff = opt_float(row, u"d_eff", d_nom, allow_zero=False)
    b1_val = opt_float(row, u"b1", 0.0, allow_zero=True)
    length = float(opts.get("length", 140.0))
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    use_d_eff = bool(opts.get("use_d_eff", False))
    pt_splits = opts.get("pretension_splits")

    if length <= 0.0:
        raise ValueError(u"Довжина шпильки L має бути > 0.")

    d_val = d_eff if (lod == "FEA" and use_d_eff) else d_nom
    r_val = 0.5 * d_val
    z_start = -b1_val if b1_val > 1e-4 else 0.0
    z_end = length
    body = GeoPrimitives.cylinder(lf, r_val, z_start, z_end)

    if lod == "FULL":
        tot_len = z_end - z_start
        c_end = min(0.1 * d_nom, 0.2 * tot_len, 3.0)
        if c_end > 0.1:
            r_out = r_val + 1.0
            pts_bot = [
                (r_val - c_end, z_start),
                (r_out, z_start + c_end + 1.0),
                (r_out, z_start - 1.0),
                (r_val - c_end, z_start - 1.0),
            ]
            pts_top = [
                (r_val - c_end, z_end),
                (r_out, z_end - c_end - 1.0),
                (r_out, z_end + 1.0),
                (r_val - c_end, z_end + 1.0),
            ]
            cutters = [
                GeoPrimitives.revolve_rz_profile(lf, pts_bot),
                GeoPrimitives.revolve_rz_profile(lf, pts_top),
            ]
            body.Subtract(GeoPrimitives._body_list(cutters))

    if pt_splits:
        body = GeoPrimitives.split_shank_faces(lf, body, r_val, pt_splits)
    return [(u"Stud_{0}x{1}".format(to_unicode(row["size"]), int(round(length))), body)]


def build_eye_bolt(lf, row, options):
    """
    Рим-болт (ГОСТ 4751-73 / DIN 580):
    - опорна площина буртика Z = 0;
    - різьбовий хвостовик уздовж -Z у [-l; 0];
    - буртик і кільце (тор у площині XZ) уздовж +Z у [0; +h].
    """
    sw = make_stopwatch()
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()

    d_nom = req_float(row, u"d")
    d1 = req_float(row, u"d1")
    d2 = req_float(row, u"d2")
    d3 = req_float(row, u"d3")
    h_tot = req_float(row, u"h")
    l_sh = req_float(row, u"l")

    if d1 <= d_nom or d3 <= d2 or h_tot <= 0.5 * d3:
        raise ValueError(u"Некоректні розміри рим-болта: d={0}, d1={1}, d2={2}, d3={3}, h={4}.".format(
            d_nom, d1, d2, d3, h_tot
        ))

    r_sh = 0.5 * d_nom
    r_base = 0.5 * d1
    r_wire = 0.25 * (d3 - d2)
    r_ring = 0.25 * (d3 + d2)
    z_center = h_tot - 0.5 * d3

    # 1. Кільце (тор у площині XZ, вісь обертання паралельна lf.y)
    lf_torus = LocalFrame(
        (lf.o[0] + z_center * lf.z[0],
         lf.o[1] + z_center * lf.z[1],
         lf.o[2] + z_center * lf.z[2]),
        lf.y, lf.z
    )
    ring_body = GeoPrimitives.revolve_disk_arc(lf_torus, r_ring, r_wire, 2.0 * math.pi)

    # 2. Конічно-циліндричний буртик (від Z = 0 строго до тіла кільця, без виходу в отвір)
    z_col_top = max(2.0, z_center - r_ring)
    e_cyl = min(0.45 * z_col_top, max(1.5, 0.25 * d_nom))
    r_neck = min(0.38 * d1, 0.90 * r_wire)
    r_neck = max(min(r_base - 0.5, 0.5 * r_wire), r_neck)

    col_pts = [
        (0.0, 0.0),
        (r_base, 0.0),
        (r_base, e_cyl),
        (r_neck, z_col_top),
        (0.0, z_col_top),
    ]
    collar_body = GeoPrimitives.revolve_rz_profile(lf, col_pts)
    collar_body.Unite(GeoPrimitives._body_list([ring_body]))

    # Якщо зовнішній контур кільця трохи заходить нижче опорної площини Z = 0, підрізаємо начисто
    if (z_center - 0.5 * d3) < -1e-4:
        trim_cyl = GeoPrimitives.cylinder(lf, max(r_base, 0.5 * d3) + 5.0, -max(10.0, r_wire), 0.0)
        collar_body.Subtract(GeoPrimitives._body_list([trim_cyl]))

    # 3. Різьбовий хвостовик униз [-l; +overlap]
    overlap = min(2.0, 0.5 * z_col_top)
    shank = GeoPrimitives.cylinder(lf, r_sh, -l_sh, overlap)
    if lod == "FULL":
        c_tip = min(0.1 * d_nom, 0.25 * l_sh, 2.5)
        if c_tip > 0.1:
            r_out = r_sh + 1.0
            pts_tip = [
                (r_sh - c_tip, -l_sh),
                (r_out, -l_sh + c_tip + 1.0),
                (r_out, -l_sh - 1.0),
                (r_sh - c_tip, -l_sh - 1.0),
            ]
            shank.Subtract(GeoPrimitives._body_list([GeoPrimitives.revolve_rz_profile(lf, pts_tip)]))

    collar_body.Unite(GeoPrimitives._body_list([shank]))
    name = u"Рим-болт_{0}".format(to_unicode(row[u"size"]))
    print("[BUILD] EyeBolt {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, collar_body)]


# ==============================================================================
# 4. ФЛАНЦІ (ГОСТ 12820-80 / 12821-80 / 12815-80) ТА ПАТРУБКИ
# ==============================================================================
def get_flange_default_pipe_wall(row):
    """Автопідбір стандартної товщини стінки патрубка s (мм) для фланця."""
    if not row:
        return 4.0
    h4_val = opt_float(row, u"h4", 0.0, allow_zero=True)
    dn_val = opt_float(row, u"Dn", 0.0, allow_zero=True)
    bore = opt_float(row, u"bore", 0.0, allow_zero=True)
    pipe_od = opt_float(row, u"pipe_od", dn_val if dn_val > 0.0 else bore, allow_zero=True)
    if h4_val > 0.0 and dn_val > bore + 1.0:
        return round(max(1.5, 0.5 * (dn_val - bore)), 1)
    if pipe_od <= 45.0:
        return 3.0
    if pipe_od <= 89.0:
        return 3.5
    if pipe_od <= 133.0:
        return 4.0
    if pipe_od <= 219.0:
        return 6.0
    if pipe_od <= 377.0:
        return 8.0
    return 10.0


def compute_flange_rz_profile(row, face_id, lod="FEA", bore_override=None):
    """
    Чистий Python-розрахунок замкненого (r, z) профілю фланця ГОСТ 12820/12821/12815-80
    для всіх виконань 0..9 (без залежності від SpaceClaim — використовується і в 3D, і в 2D, і в тестах).
    Z = 0 — базова площина диска (передня межа товщини b), +Z — ущільнювальний виступ, -Z — тіло/комір.
    При пошкодженій геометрії вимаганого виконання чесно кидає ValueError (без тихого відкату на вик. 0).
    """
    d_outer = req_float(row, u"D")
    b_val = req_float(row, u"b")
    bore_raw = req_float(row, u"bore")
    bore = float(bore_override) if (bore_override is not None and float(bore_override) > 0.5) else bore_raw
    d1_val = opt_float(row, u"D1", 0.0, allow_zero=True)
    d_hole = opt_float(row, u"d", 0.0, allow_zero=True)

    r_bore = 0.5 * bore
    r_rim = 0.5 * d_outer
    r_bolt_inner = 0.5 * (d1_val - d_hole) if (d1_val > bore and d_hole > 0.0) else r_rim
    is_full = (to_unicode(lod).strip().upper() == u"FULL")

    f = to_unicode(face_id).strip()
    faces = get_parsed_faces(row)

    def _add_mirror_slope_step(pts_list, r_step, z_top, z_bot):
        """
        Зовнішній уступ з'єднувального виступу (дзеркала D2/D9 за ГОСТ 12815-80):
        - FEA: вертикальний уступ на радіусі r_step під чисту сітку;
        - FULL: зовнішній скіс 45° на повну висоту h від (r_step, z_top) до (r_step + h, z_bot)
          із збереженням номінального діаметра дзеркала D2 і гарантованим зазором до болтових отворів.
        """
        if not is_full:
            pts_list.append((r_step, z_top))
            pts_list.append((r_step, z_bot))
            return
        dz = z_top - z_bot
        max_r_clear = max(0.0, min(r_bolt_inner, r_rim) - r_step - 0.5)
        slope_r = min(dz, max_r_clear) if dz > 0.15 else 0.0
        if slope_r > 0.15:
            pts_list.append((r_step, z_top))
            pts_list.append((r_step + slope_r, z_bot))
        else:
            pts_list.append((r_step, z_top))
            pts_list.append((r_step, z_bot))

    def _add_spigot_chamfer_step(pts_list, r_step, z_top, z_bot, r_inner_lim):
        """
        Циліндрична посадкова стінка виступу/шипа (вик. 2, 4, 8 — діаметр D4 по h12):
        - FEA: вертикальний циліндр на r_step;
        - FULL: вертикальний циліндр із невеликою західною фаскою 45° всередину по верхній кромці,
          щоб не порушувати посадку у впадину/паз D6 контрфланця.
        """
        if not is_full:
            pts_list.append((r_step, z_top))
            pts_list.append((r_step, z_bot))
            return
        dz = z_top - z_bot
        ch = min(0.5, 0.25 * dz) if dz > 0.5 else 0.0
        if ch > 0.15 and (r_step - ch) > (r_inner_lim + 0.5):
            pts_list.append((r_step - ch, z_top))
            pts_list.append((r_step, z_top - ch))
            pts_list.append((r_step, z_bot))
        else:
            pts_list.append((r_step, z_top))
            pts_list.append((r_step, z_bot))

    front_pts = None

    if f == u"0":
        front_pts = [(r_bore, 0.0), (r_rim, 0.0)]

    elif f == u"1":
        if f not in faces:
            raise ValueError(u"Виконання 1 відсутнє у faces_json для '{0}'.".format(to_unicode(row.get(u"size", u"?"))))
        v = faces[f]
        r2 = 0.5 * float(v[u"D2"])
        h_v = float(v[u"h"])
        if not (r_bore < r2 < r_rim and h_v > 0.0):
            raise ValueError(u"Некоректні розміри вик. 1 (D2={0}, h={1}).".format(v[u"D2"], h_v))
        front_pts = [(r_bore, h_v)]
        _add_mirror_slope_step(front_pts, r2, h_v, 0.0)
        front_pts.append((r_rim, 0.0))

    elif f == u"2":
        if f not in faces:
            raise ValueError(u"Виконання 2 відсутнє у faces_json.")
        v = faces[f]
        r4 = 0.5 * float(v[u"D4"])
        h1 = float(v[u"h1"])
        if not (r_bore < r4 < r_rim and h1 > 0.0):
            raise ValueError(u"Некоректні розміри вик. 2 (D4={0}, h1={1}).".format(v[u"D4"], h1))
        front_pts = [(r_bore, h1)]
        _add_spigot_chamfer_step(front_pts, r4, h1, 0.0, r_bore)
        front_pts.append((r_rim, 0.0))

    elif f == u"3":
        if f not in faces:
            raise ValueError(u"Виконання 3 відсутнє у faces_json.")
        v = faces[f]
        r2 = 0.5 * float(v[u"D2"])
        r6 = 0.5 * float(v[u"D6"])
        h_v = float(v[u"h"])
        h2 = float(v[u"h2"])
        if not (r_bore < r6 < r2 < r_rim and h_v > 0.0 and h2 > 0.0):
            raise ValueError(u"Некоректні розміри вик. 3 (D6={0}, D2={1}).".format(v[u"D6"], v[u"D2"]))
        z_bot = h_v - h2
        front_pts = [(r_bore, z_bot), (r6, z_bot), (r6, h_v)]
        _add_mirror_slope_step(front_pts, r2, h_v, 0.0)
        front_pts.append((r_rim, 0.0))

    elif f in (u"4", u"8"):
        if f not in faces:
            raise ValueError(u"Виконання {0} відсутнє у faces_json.".format(f))
        v = faces[f]
        r3 = 0.5 * float(v[u"D3"])
        r4 = 0.5 * float(v[u"D4"])
        h1 = float(v[u"h1"])
        if not (r4 > r3 + 0.1 and r4 < r_rim and h1 > 0.0):
            raise ValueError(u"Некоректні розміри шипа вик. {0} (D3={1}, D4={2}, h1={3}).".format(
                f, v.get(u"D3"), v.get(u"D4"), h1
            ))
        if r3 > r_bore + 0.1:
            front_pts = [(r_bore, 0.0), (r3, 0.0), (r3, h1)]
            r_in_lim = r3
        else:
            front_pts = [(r_bore, h1)]
            r_in_lim = r_bore
        _add_spigot_chamfer_step(front_pts, r4, h1, 0.0, r_in_lim)
        front_pts.append((r_rim, 0.0))

    elif f in (u"5", u"9"):
        if f not in faces:
            raise ValueError(u"Виконання {0} відсутнє у faces_json.".format(f))
        v = faces[f]
        r2 = 0.5 * float(v[u"D2"])
        r5 = 0.5 * float(v[u"D5"])
        r6 = 0.5 * float(v[u"D6"])
        h_v = float(v[u"h"])
        h2 = float(v[u"h2"])
        if not (r6 > r5 + 0.1 and r6 < r2 < r_rim and h_v > 0.0 and h2 > 0.0):
            raise ValueError(u"Некоректні розміри паза вик. {0} (D5={1}, D6={2}, D2={3}).".format(
                f, v.get(u"D5"), v.get(u"D6"), v.get(u"D2")
            ))
        z_bot = h_v - h2
        if r5 > r_bore + 0.1:
            front_pts = [(r_bore, h_v), (r5, h_v), (r5, z_bot), (r6, z_bot), (r6, h_v)]
        else:
            front_pts = [(r_bore, z_bot), (r6, z_bot), (r6, h_v)]
        _add_mirror_slope_step(front_pts, r2, h_v, 0.0)
        front_pts.append((r_rim, 0.0))

    elif f == u"6":
        if f not in faces:
            raise ValueError(u"Виконання 6 відсутнє у faces_json.")
        v = faces[f]
        r2 = 0.5 * float(v[u"D2"])
        r7 = 0.5 * float(v[u"D7"])
        h_v = float(v[u"h"])
        if not (r_bore < r7 < r2 < r_rim and h_v > 0.0):
            raise ValueError(u"Некоректні розміри вик. 6 (D7={0}, D2={1}).".format(v[u"D7"], v[u"D2"]))
        z_cone = h_v - (r7 - r_bore) * math.tan(math.radians(20.0))
        front_pts = [(r_bore, z_cone), (r7, h_v)]
        _add_mirror_slope_step(front_pts, r2, h_v, 0.0)
        front_pts.append((r_rim, 0.0))

    elif f == u"7":
        if f not in faces:
            raise ValueError(u"Виконання 7 відсутнє у faces_json.")
        v = faces[f]
        d_mirror = v.get(u"D9", v.get(u"D2"))
        if d_mirror is None:
            raise ValueError(u"Для вик. 7 відсутній ключ зовнішнього діаметра дзеркала D9/D2.")
        r9 = 0.5 * float(d_mirror)
        r8 = 0.5 * float(v[u"D8"])
        b2 = float(v[u"b2"])
        h_v = float(v[u"h"])
        h3 = float(v[u"h3"])
        r_fil = float(v.get(u"r", 0.0))
        tan23 = math.tan(math.radians(23.0))
        dr_slope = h3 * tan23
        r_top_in = r8 - 0.5 * b2
        r_top_out = r8 + 0.5 * b2
        r_bot_in = r_top_in + dr_slope
        r_bot_out = r_top_out - dr_slope
        if not (r_bore < r_top_in < r_bot_in < r_bot_out < r_top_out < r9 < r_rim and h3 > 0.0):
            raise ValueError(u"Некоректні розміри канавки вик. 7 (D8={0}, D9={1}, b2={2}, h3={3}).".format(
                v.get(u"D8"), d_mirror, b2, h3
            ))
        z_bot = h_v - h3
        front_pts = [(r_bore, h_v), (r_top_in, h_v)]
        if is_full and r_fil > 0.1 and (r_bot_out - r_bot_in) > 0.5:
            # Апроксимація донних скруглень радіусом r у канавці 23° (3 проміжні точки на кожен кут)
            a_wall = math.radians(23.0)
            tan_half = math.tan(0.5 * (0.5 * math.pi - a_wall))
            r_fil_eff = min(r_fil, 0.45 * (r_bot_out - r_bot_in) / max(1e-6, tan_half))
            # Лівий нижній кут
            r_c1 = r_bot_in + r_fil_eff * tan_half
            z_c1 = z_bot + r_fil_eff
            for k in range(4):
                ang = (math.pi + a_wall) + (0.5 * math.pi - a_wall) * (float(k) / 3.0)
                front_pts.append((r_c1 + r_fil_eff * math.cos(ang), z_c1 + r_fil_eff * math.sin(ang)))
            # Правий нижній кут
            r_c2 = r_bot_out - r_fil_eff * tan_half
            z_c2 = z_bot + r_fil_eff
            for k in range(4):
                ang = (1.5 * math.pi) + (0.5 * math.pi - a_wall) * (float(k) / 3.0)
                front_pts.append((r_c2 + r_fil_eff * math.cos(ang), z_c2 + r_fil_eff * math.sin(ang)))
        else:
            front_pts.append((r_bot_in, z_bot))
            front_pts.append((r_bot_out, z_bot))
        front_pts.append((r_top_out, h_v))
        _add_mirror_slope_step(front_pts, r9, h_v, 0.0)
        front_pts.append((r_rim, 0.0))

    else:
        raise ValueError(u"Невідоме виконання фланця: '{0}'.".format(f))

    # Тильна сторона (плоский або комірцевий фланець)
    h4_val = opt_float(row, u"h4", 0.0, allow_zero=True)
    dm_val = opt_float(row, u"Dm", 0.0, allow_zero=True)
    dn_val = opt_float(row, u"Dn", 0.0, allow_zero=True)

    back_pts = [(r_rim, -b_val)]
    if h4_val > b_val + 0.1 and dm_val > bore and dn_val > bore:
        r_dm = 0.5 * dm_val
        r_dn = 0.5 * dn_val
        back_pts.append((r_dm, -b_val))
        back_pts.append((r_dn, -h4_val))
        back_pts.append((r_bore, -h4_val))
    else:
        back_pts.append((r_bore, -b_val))

    return front_pts + back_pts


def build_flange_pipe_stub(lf, row, options, name_prefix=u"Патрубок"):
    """
    Будує короткий приварний патрубок (трубу) до фланця в локальній системі фланця lf:
    - комірцевий фланець (h4 > 0): стикується встик на z = -h4 і тягнеться до -(h4 + L);
    - плоский фланець (h4 == 0): заходить у прохід фланця аж до дзеркала/виступу
      (z_end = pts[0][1]) із радіальним зазором 0 мм для розрахункової моделі.
    """
    opts = options or {}
    h4_val = opt_float(row, u"h4", 0.0, allow_zero=True)
    b_val = req_float(row, u"b")
    bore = req_float(row, u"bore")
    dn_val = opt_float(row, u"Dn", 0.0, allow_zero=True)
    pipe_od = opt_float(row, u"pipe_od", dn_val if dn_val > 0.0 else bore, allow_zero=True)

    s_wall = float(opts.get("pipe_wall_t", get_flange_default_pipe_wall(row)))
    p_len = float(opts.get("pipe_length", 100.0))
    if p_len < 1.0:
        raise ValueError(u"Довжина патрубка L має бути ≥ 1 мм.")

    if h4_val > 1e-4:
        d_out = dn_val if dn_val > 0.0 else pipe_od
        z1 = -h4_val
        z0 = -h4_val - p_len
    else:
        d_out = min(pipe_od, bore)
        face_id = to_unicode(opts.get("face", u"0")).strip() or u"0"
        lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
        pts = compute_flange_rz_profile(row, face_id, lod=lod, bore_override=d_out)
        z1 = pts[0][1]
        z0 = -b_val - p_len

    if s_wall <= 0.2 or (2.0 * s_wall) >= (d_out - 0.5):
        raise ValueError(u"Товщина стінки патрубка s={0} мм завелика для Ø{1} мм.".format(s_wall, d_out))

    r_out = 0.5 * d_out
    r_in = r_out - s_wall
    body = GeoPrimitives.hollow_cylinder(lf, r_in, r_out, z0, z1)

    def _f(v):
        return u"{0}".format(int(round(v))) if abs(v - round(v)) < 1e-4 else u"{0:.1f}".format(v).rstrip(u"0").rstrip(u".")

    name = u"{0}_{1}x{2}_L{3}".format(to_unicode(name_prefix), _f(d_out), _f(s_wall), _f(p_len))
    return (name, body)


def build_flange(lf, row, options):
    """Будує фланець (ГОСТ 12820-80 або 12821-80) із болтовими отворами та опційним патрубком."""
    sw = make_stopwatch()
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    face_id = to_unicode(opts.get("face", u"1")).strip() or u"0"
    has_stub = bool(opts.get("has_pipe_stub", False))
    fit_pipe_bore = bool(opts.get("fit_pipe_bore", has_stub))

    h4_val = opt_float(row, u"h4", 0.0, allow_zero=True)
    bore = req_float(row, u"bore")
    pipe_od = opt_float(row, u"pipe_od", bore, allow_zero=True)
    bore_ov = min(pipe_od, bore) if (fit_pipe_bore and h4_val <= 1e-4) else None

    pts = compute_flange_rz_profile(row, face_id, lod=lod, bore_override=bore_ov)
    if face_id == u"7" and lod == u"FULL" and len(pts) >= 12:
        faces_map = get_parsed_faces(row)
        v7 = faces_map.get(u"7", {})
        b2 = opt_float(v7, u"b2", 0.0, allow_zero=True)
        h3 = opt_float(v7, u"h3", 0.0, allow_zero=True)
        r_fil = opt_float(v7, u"r", 0.8, allow_zero=True)
        a_wall = math.radians(23.0)
        tan23 = math.tan(a_wall)
        tan_half = math.tan(0.5 * (0.5 * math.pi - a_wall))
        r_bot_in = (0.5 * req_float(v7, u"D8") - 0.5 * b2) + h3 * tan23
        r_bot_out = (0.5 * req_float(v7, u"D8") + 0.5 * b2) - h3 * tan23
        if r_fil > 0.1 and (r_bot_out - r_bot_in) > 0.5:
            r_fil_eff = min(r_fil, 0.45 * (r_bot_out - r_bot_in) / max(1e-6, tan_half))
            h_v = opt_float(row, u"h", 2.0, allow_zero=True)
            z_bot = h_v - h3
            r_c1 = r_bot_in + r_fil_eff * tan_half
            z_c1 = z_bot + r_fil_eff
            r_c2 = r_bot_out - r_fil_eff * tan_half
            z_c2 = z_bot + r_fil_eff
            # pts[2:6] — 4 точки лівої дуги, pts[6:10] — 4 точки правої дуги
            segs = [
                ("line", pts[0], pts[1]),
                ("line", pts[1], pts[2]),
                ("arc", (r_c1, z_c1), r_fil_eff, math.pi + a_wall, 1.5 * math.pi),
                ("line", pts[5], pts[6]),
                ("arc", (r_c2, z_c2), r_fil_eff, 1.5 * math.pi, 2.0 * math.pi - a_wall),
                ("line", pts[9], pts[10]),
            ]
            for i in range(10, len(pts)):
                segs.append(("line", pts[i], pts[(i + 1) % len(pts)]))
            flange_body = GeoPrimitives.revolve_rz_segments(lf, segs)
        else:
            flange_body = GeoPrimitives.revolve_rz_profile(lf, pts)
    else:
        flange_body = GeoPrimitives.revolve_rz_profile(lf, pts)

    # Болтові отвори по колу D1 (зсув на півкроку симетрично відносно осей X/Y)
    n_holes = req_int(row, u"n", min_val=1)
    d1_val = req_float(row, u"D1")
    d_hole = req_float(row, u"d")
    b_val = req_float(row, u"b")

    z_max = max([0.0] + [p[1] for p in pts]) + 2.0
    z_min = -b_val - 2.0
    hole_proto = GeoPrimitives.cylinder(lf, 0.5 * d_hole, z_min, z_max)
    holes = GeoPrimitives.clone_body_circle(lf, hole_proto, 0.5 * d1_val, n_holes, half_step=True)
    flange_body.Subtract(GeoPrimitives._body_list(holes))

    size_lbl = to_unicode(row[u"size"])
    result = [(u"Фланець_{0}_Вик{1}".format(size_lbl, face_id), flange_body)]

    if has_stub:
        result.append(build_flange_pipe_stub(lf, row, opts))

    print("[BUILD] Flange {0} (F{1}): {2} ms".format(size_lbl, face_id, sw.ElapsedMilliseconds))
    return result


# ==============================================================================
# 5. ТРУБОПРОВІДНІ ЕЛЕМЕНТИ: ТРУБИ (8732/10704/EN 10220), ВІДВОДИ, ПЕРЕХОДИ, ТРІЙНИКИ
# ==============================================================================
def build_pipe_elbow(lf, row, options):
    """Крутовигнутий відвід типу 3D (ГОСТ 17375-2001 / EN 10253) на кут θ (30°..180°)."""
    sw = make_stopwatch()
    opts = options or {}
    d_out = req_float(row, u"D")
    r_bend = req_float(row, u"R")
    t_def = opt_float(row, u"t_default", 4.0, allow_zero=False)
    t_wall = float(opts.get("wall_t", t_def))
    ang_deg = float(opts.get("angle_deg", 90.0))

    if t_wall <= 0.2 or (2.0 * t_wall) >= (d_out - 0.5):
        raise ValueError(u"Товщина стінки відводу T={0} мм завелика для Ø{1} мм.".format(t_wall, d_out))
    if ang_deg < 5.0 or ang_deg > 180.0:
        raise ValueError(u"Кут згину θ={0}° має бути в межах 5°..180°.".format(ang_deg))

    ang_rad = math.radians(ang_deg)
    r_out = 0.5 * d_out
    r_in = r_out - t_wall

    outer = GeoPrimitives.revolve_disk_arc(lf, r_bend, r_out, ang_rad)
    # Внутрішній виріз із невеликим вильотом за торці для чистого булевого віднімання
    eps = math.radians(0.8)
    lf_in = LocalFrame(
        lf.o,
        lf.z,
        (lf.x[0] * math.cos(-eps) + lf.y[0] * math.sin(-eps),
         lf.x[1] * math.cos(-eps) + lf.y[1] * math.sin(-eps),
         lf.x[2] * math.cos(-eps) + lf.y[2] * math.sin(-eps)),
    )
    inner = GeoPrimitives.revolve_disk_arc(lf_in, r_bend, r_in, ang_rad + 2.0 * eps)
    outer.Subtract(GeoPrimitives._body_list([inner]))

    def _f(v):
        return u"{0}".format(int(round(v))) if abs(v - round(v)) < 1e-4 else u"{0:.1f}".format(v).rstrip(u"0").rstrip(u".")

    name = u"Відвід_{0}deg_{1}x{2}".format(_f(ang_deg), _f(d_out), _f(t_wall))
    print("[BUILD] Elbow {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, outer)]


def compute_reducer_rz_profile(row, t_big, t_small, lod="FEA"):
    """
    Чистий Python-розрахунок (r, z) профілю концентричного переходу (ГОСТ 17378-2001).
    Великий торець у z = 0 (ØD, стінка T), малий торець у z = L (ØD₁, стінка T₁).
    """
    d_big = req_float(row, u"D")
    d_small = req_float(row, u"D1")
    l_val = req_float(row, u"L")
    t_b = float(t_big)
    t_s = float(t_small)
    is_full = (to_unicode(lod).strip().upper() == u"FULL")

    if d_big <= d_small + 0.1 or l_val <= 2.0:
        raise ValueError(u"Некоректні розміри переходу (D={0}, D1={1}, L={2}).".format(d_big, d_small, l_val))
    if t_b <= 0.2 or 2.0 * t_b >= d_big - 0.5 or t_s <= 0.2 or 2.0 * t_s >= d_small - 0.5:
        raise ValueError(u"Некоректна товщина стінки переходу (T={0}, T1={1}).".format(t_b, t_s))

    rb_o, rb_i = 0.5 * d_big, 0.5 * d_big - t_b
    rs_o, rs_i = 0.5 * d_small, 0.5 * d_small - t_s
    z_c1 = min(0.18 * l_val, max(4.0, 0.12 * d_big))
    z_c2 = l_val - min(0.18 * l_val, max(4.0, 0.12 * d_small))
    if z_c2 <= z_c1 + 2.0:
        z_c1 = 0.15 * l_val
        z_c2 = 0.85 * l_val

    if not is_full:
        return [
            (rb_i, 0.0), (rb_o, 0.0), (rb_o, z_c1),
            (rs_o, z_c2), (rs_o, l_val), (rs_i, l_val),
            (rs_i, z_c2), (rb_i, z_c1),
        ]

    # У режимі FULL — плавна кубічна S-крива на конічній ділянці
    n_seg = 8
    outer_pts = [(rb_o, 0.0), (rb_o, 0.65 * z_c1)]
    inner_pts = []
    z_a = 0.65 * z_c1
    z_b = l_val - 0.65 * (l_val - z_c2)
    for k in range(1, n_seg):
        u = float(k) / float(n_seg)
        s = u * u * (3.0 - 2.0 * u)
        zk = z_a + (z_b - z_a) * u
        outer_pts.append((rb_o + (rs_o - rb_o) * s, zk))
        inner_pts.append((rb_i + (rs_i - rb_i) * s, zk))
    outer_pts.extend([(rs_o, z_b), (rs_o, l_val)])

    full_inner = [(rs_i, l_val), (rs_i, z_b)] + list(reversed(inner_pts)) + [(rb_i, z_a), (rb_i, 0.0)]
    return outer_pts + full_inner


def build_concentric_reducer(lf, row, options):
    """Будує концентричний перехід (ГОСТ 17378-2001 / EN 10253) обертанням навколо осі Z."""
    sw = make_stopwatch()
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    d_big = req_float(row, u"D")
    d_small = req_float(row, u"D1")
    t_big = float(opts.get("wall_t", opt_float(row, u"T", 4.0, allow_zero=False)))
    t_small = float(opts.get("wall_t1", opt_float(row, u"T1", 3.5, allow_zero=False)))

    pts = compute_reducer_rz_profile(row, t_big, t_small, lod=lod)
    if lod == u"FULL" and len(pts) == 22:
        segs = [
            ("line", pts[21], pts[0]),
            ("line", pts[0], pts[1]),
            ("spline", pts[1:10]),
            ("line", pts[9], pts[10]),
            ("line", pts[10], pts[11]),
            ("line", pts[11], pts[12]),
            ("spline", pts[12:21]),
            ("line", pts[20], pts[21]),
        ]
        body = GeoPrimitives.revolve_rz_segments(lf, segs)
    else:
        body = GeoPrimitives.revolve_rz_profile(lf, pts)

    def _f(v):
        return u"{0}".format(int(round(v))) if abs(v - round(v)) < 1e-4 else u"{0:.1f}".format(v).rstrip(u"0").rstrip(u".")

    name = u"Перехід_{0}x{1}-{2}x{3}".format(_f(d_big), _f(t_big), _f(d_small), _f(t_small))
    print("[BUILD] Reducer {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, body)]


def build_round_pipe(lf, row, options):
    """
    Стандартна кругла труба (ГОСТ 8732-78, ГОСТ 10704-91, EN 10220):
    побудова вздовж осі +Z від 0 до L із заданою товщиною стінки T.
    """
    sw = make_stopwatch()
    opts = options or {}
    d_outer = req_float(row, u"D")
    t_def = opt_float(row, u"t_default", 4.0, allow_zero=False)
    t_wall = float(opts.get("wall_t", t_def))
    length = float(opts.get("length", 1000.0))

    if length < 1.0:
        raise ValueError(u"Довжина труби L має бути ≥ 1 мм.")
    if t_wall <= 0.2 or (2.0 * t_wall) >= (d_outer - 0.5):
        raise ValueError(u"Товщина стінки T={0} мм завелика для труби Ø{1} мм.".format(t_wall, d_outer))

    r_out = 0.5 * d_outer
    r_in = r_out - t_wall
    body = GeoPrimitives.hollow_cylinder(lf, r_in, r_out, 0.0, length)

    def _f(v):
        return u"{0}".format(int(round(v))) if abs(v - round(v)) < 1e-4 else u"{0:.1f}".format(v).rstrip(u"0").rstrip(u".")

    name = u"Труба_{0}x{1}_L{2}".format(_f(d_outer), _f(t_wall), _f(length))
    print("[BUILD] RoundPipe {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, body)]


def build_pipe_tee(lf, row, options):
    """
    Трійник безшовний приварний (ГОСТ 17376-2001 Вик. 1/2):
    - магістраль D×T уздовж осі Z у [-F; +F] (загальна довжина 2F);
    - відгалуження D₁×T₁ уздовж осі +X від центру (0, 0, 0) до +H.
    """
    sw = make_stopwatch()
    opts = options or {}
    d_run = req_float(row, u"D")
    d_br = req_float(row, u"D1")
    f_half = req_float(row, u"F")
    h_br = req_float(row, u"H")
    t_run = float(opts.get("wall_t", opt_float(row, u"T", 4.0, allow_zero=False)))
    t_br = float(opts.get("wall_t1", opt_float(row, u"T1", t_run, allow_zero=False)))

    if t_run <= 0.2 or (2.0 * t_run) >= (d_run - 0.5):
        raise ValueError(u"Товщина стінки магістралі T={0} мм завелика для Ø{1} мм.".format(t_run, d_run))
    if t_br <= 0.2 or (2.0 * t_br) >= (d_br - 0.5):
        raise ValueError(u"Товщина стінки відгалуження T₁={0} мм завелика для Ø{1} мм.".format(t_br, d_br))
    if f_half <= 0.5 * d_br or h_br <= 0.5 * d_run:
        raise ValueError(u"Некоректні габарити трійника: F={0}, H={1}.".format(f_half, h_br))

    r_run_out = 0.5 * d_run
    r_run_in = r_run_out - t_run
    r_br_out = 0.5 * d_br
    r_br_in = r_br_out - t_br

    lf_br = LocalFrame(lf.o, lf.x, lf.z)

    outer_body = GeoPrimitives.cylinder(lf, r_run_out, -f_half, f_half)
    branch_outer = GeoPrimitives.cylinder(lf_br, r_br_out, 0.0, h_br)
    outer_body.Unite(GeoPrimitives._body_list([branch_outer]))

    inner_run = GeoPrimitives.cylinder(lf, r_run_in, -f_half - 2.0, f_half + 2.0)
    inner_br = GeoPrimitives.cylinder(lf_br, r_br_in, 0.0, h_br + 2.0)
    outer_body.Subtract(GeoPrimitives._body_list([inner_run, inner_br]))

    def _f(v):
        return u"{0}".format(int(round(v))) if abs(v - round(v)) < 1e-4 else u"{0:.1f}".format(v).rstrip(u"0").rstrip(u".")

    if abs(d_run - d_br) < 1e-4 and abs(t_run - t_br) < 1e-4:
        name = u"Трійник_{0}x{1}".format(_f(d_run), _f(t_run))
    else:
        name = u"Трійник_{0}x{1}-{2}x{3}".format(_f(d_run), _f(t_run), _f(d_br), _f(t_br))
    print("[BUILD] PipeTee {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, outer_body)]


def _compute_elliptical_closure_params(row, wall_t, is_internal_ref=False):
    t_val = float(wall_t)
    if is_internal_ref:
        d_in = req_float(row, u"D_in")
        hv = req_float(row, u"H_v")
        h_skirt = req_float(row, u"h1")
        if t_val <= 0.5 or t_val >= 0.45 * d_in:
            raise ValueError(u"Некоректна товщина стінки днища T={0} мм для Dв={1} мм.".format(t_val, d_in))
        a_in = 0.5 * d_in
        b_in = hv
        a_out = a_in + t_val
        b_out = b_in + t_val
    else:
        d_out = req_float(row, u"D")
        k_tot = req_float(row, u"K")
        if t_val <= 0.2 or 2.0 * t_val >= d_out - 0.5:
            raise ValueError(u"Товщина стінки заглушки T={0} мм завелика для Ø{1} мм.".format(t_val, d_out))
        a_out = 0.5 * d_out
        b_out = 0.25 * d_out
        if k_tot < b_out - 1e-4:
            raise ValueError(u"Висота K={0} менша за 0,25·D ({1}).".format(k_tot, b_out))
        h_skirt = max(0.0, k_tot - b_out)
        a_in = a_out - t_val
        b_in = max(1.0, b_out - t_val)
    return a_in, b_in, a_out, b_out, h_skirt


def _build_elliptical_closure_segments(row, wall_t, is_internal_ref=False):
    a_in, b_in, a_out, b_out, h_skirt = _compute_elliptical_closure_params(row, wall_t, is_internal_ref=is_internal_ref)
    segs = [("line", (a_in, 0.0), (a_out, 0.0))]
    if h_skirt > 1e-4:
        segs.append(("line", (a_out, 0.0), (a_out, h_skirt)))
    segs.append(("ellipse", (0.0, h_skirt), a_out, b_out, 0.0, 0.5 * math.pi))
    segs.append(("line", (0.0, h_skirt + b_out), (0.0, h_skirt + b_in)))
    segs.append(("ellipse", (0.0, h_skirt), a_in, b_in, 0.5 * math.pi, 0.0))
    if h_skirt > 1e-4:
        segs.append(("line", (a_in, h_skirt), (a_in, 0.0)))
    return segs


def compute_elliptical_closure_rz_profile(row, wall_t, is_internal_ref=False, lod="FEA"):
    """
    Чистий Python-розрахунок (r, z) профілю еліптичної заглушки (ГОСТ 17379-2001)
    або еліптичного днища посудини (ГОСТ 6533-78).
    Площина приварювання Z = 0, опукла частина вздовж +Z.
    """
    is_full = (to_unicode(lod).strip().upper() == u"FULL")
    a_in, b_in, a_out, b_out, h_skirt = _compute_elliptical_closure_params(row, wall_t, is_internal_ref=is_internal_ref)

    n_seg = 24 if is_full else 16
    pts = [(a_in, 0.0), (a_out, 0.0)]
    if h_skirt > 1e-4:
        pts.append((a_out, h_skirt))

    for k in range(1, n_seg + 1):
        ang = (0.5 * math.pi) * (float(k) / float(n_seg))
        r_pt = 0.0 if k == n_seg else (a_out * math.cos(ang))
        z_pt = h_skirt + b_out * math.sin(ang)
        pts.append((r_pt, z_pt))

    for k in range(n_seg, -1, -1):
        ang = (0.5 * math.pi) * (float(k) / float(n_seg))
        r_pt = 0.0 if k == n_seg else (a_in * math.cos(ang))
        z_pt = h_skirt + b_in * math.sin(ang)
        pts.append((r_pt, z_pt))

    return pts


def build_elliptical_cap(lf, row, options):
    """Будує еліптичну приварну заглушку ГОСТ 17379-2001 обертанням навколо осі Z."""
    sw = make_stopwatch()
    opts = options or {}
    d_out = req_float(row, u"D")
    t_wall = float(opts.get("wall_t", opt_float(row, u"t_default", 4.0, allow_zero=False)))
    segs = _build_elliptical_closure_segments(row, t_wall, is_internal_ref=False)
    body = GeoPrimitives.revolve_rz_segments(lf, segs)

    def _f(v):
        return u"{0}".format(int(round(v))) if abs(v - round(v)) < 1e-4 else u"{0:.1f}".format(v).rstrip(u"0").rstrip(u".")

    name = u"Заглушка_{0}x{1}".format(_f(d_out), _f(t_wall))
    print("[BUILD] EllipticalCap {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, body)]


def build_elliptical_head(lf, row, options):
    """Будує еліптичне відбортоване днище ГОСТ 6533-78 обертанням навколо осі Z."""
    sw = make_stopwatch()
    opts = options or {}
    d_in = req_float(row, u"D_in")
    t_wall = float(opts.get("wall_t", opt_float(row, u"t_default", 8.0, allow_zero=False)))
    segs = _build_elliptical_closure_segments(row, t_wall, is_internal_ref=True)
    body = GeoPrimitives.revolve_rz_segments(lf, segs)

    def _f(v):
        return u"{0}".format(int(round(v))) if abs(v - round(v)) < 1e-4 else u"{0:.1f}".format(v).rstrip(u"0").rstrip(u".")

    name = u"Днище_D{0}x{1}".format(_f(d_in), _f(t_wall))
    print("[BUILD] EllipticalHead {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, body)]


def compute_flange_blind_rz_profile(row, lod="FEA"):
    """Чистий Python-розрахунок (r, z) профілю фланцевої заглушки АТК 24.200.02-90 (Вик. 1)."""
    d_outer = req_float(row, u"D")
    d2_val = req_float(row, u"D2")
    b_val = req_float(row, u"b")
    h_val = req_float(row, u"h")
    d1_val = opt_float(row, u"D1", 0.0, allow_zero=True)
    d_hole = opt_float(row, u"d", 0.0, allow_zero=True)
    is_full = (to_unicode(lod).strip().upper() == u"FULL")

    r_rim = 0.5 * d_outer
    r2 = 0.5 * d2_val
    if not (0.0 < r2 < r_rim and b_val > 0.0 and h_val > 0.0):
        raise ValueError(u"Некоректні розміри фланцевої заглушки (D={0}, D2={1}, b={2}, h={3}).".format(
            d_outer, d2_val, b_val, h_val
        ))

    r_bolt_in = 0.5 * (d1_val - d_hole) if (d1_val > d2_val and d_hole > 0.0) else r_rim
    pts = [(0.0, h_val)]
    max_r_clear = max(0.0, min(r_bolt_in, r_rim) - r2 - 0.5)
    slope_r = min(h_val, max_r_clear) if (is_full and h_val > 0.15) else 0.0
    if slope_r > 0.15:
        pts.extend([(r2, h_val), (r2 + slope_r, 0.0)])
    else:
        pts.extend([(r2, h_val), (r2, 0.0)])
    pts.extend([(r_rim, 0.0), (r_rim, -b_val), (0.0, -b_val)])
    return pts


def build_flange_blind(lf, row, options):
    """Будує фланцеву сталеву заглушку АТК 24.200.02-90 (Вик. 1) з болтовими отворами."""
    sw = make_stopwatch()
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    pts = compute_flange_blind_rz_profile(row, lod=lod)
    body = GeoPrimitives.revolve_rz_profile(lf, pts)

    n_holes = req_int(row, u"n", min_val=4)
    d1_val = req_float(row, u"D1")
    d_hole = req_float(row, u"d")
    b_val = req_float(row, u"b")
    h_val = req_float(row, u"h")

    hole_proto = GeoPrimitives.cylinder(lf, 0.5 * d_hole, -b_val - 2.0, h_val + 2.0)
    holes = GeoPrimitives.clone_body_circle(lf, hole_proto, 0.5 * d1_val, n_holes, half_step=True)
    body.Subtract(GeoPrimitives._body_list(holes))

    name = u"Заглушка_DN{0}_PN{1}".format(to_unicode(row[u"dn"]), to_unicode(row[u"pressure"]))
    print("[BUILD] FlangeBlind {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, body)]


# ==============================================================================
# 6. МЕТАЛОПРОКАТ: ШВЕЛЕРИ, ДВОТАВРИ, КУТИКИ, ПРОФІЛЬНІ ТРУБИ
# ==============================================================================
def sample_contour_2d(contour, arc_steps=8):
    """Перетворює список сегментів ('line' / 'arc') у полігон 2D-точок для прев'ю та тестів."""
    pts = []
    for seg in contour:
        if seg[0] == "line":
            p1, p2 = seg[1], seg[2]
            if not pts or math.hypot(p1[0] - pts[-1][0], p1[1] - pts[-1][1]) > 1e-5:
                pts.append((float(p1[0]), float(p1[1])))
            if math.hypot(p2[0] - pts[-1][0], p2[1] - pts[-1][1]) > 1e-5:
                pts.append((float(p2[0]), float(p2[1])))
        elif seg[0] == "arc":
            _, cx, cy, r, a0, a1 = seg
            for k in range(arc_steps + 1):
                ang = a0 + (a1 - a0) * (float(k) / float(arc_steps))
                px = cx + r * math.cos(ang)
                py = cy + r * math.sin(ang)
                if not pts or math.hypot(px - pts[-1][0], py - pts[-1][1]) > 1e-5:
                    pts.append((px, py))
    if len(pts) > 1 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= 1e-5:
        pts.pop()
    return pts


def _fillet_corner(p_prev, p_corner, p_next, radius):
    """
    Обчислює дугу скруглення радіуса radius у куті (p_prev -> p_corner -> p_next).
    Повертає (t1, arc_tuple, t2), де t1, t2 — точки дотику, або None якщо скруглення неможливе.
    """
    if radius <= 1e-4:
        return None
    v1x, v1y = p_prev[0] - p_corner[0], p_prev[1] - p_corner[1]
    v2x, v2y = p_next[0] - p_corner[0], p_next[1] - p_corner[1]
    l1 = math.hypot(v1x, v1y)
    l2 = math.hypot(v2x, v2y)
    if l1 <= 1e-5 or l2 <= 1e-5:
        return None
    u1x, u1y = v1x / l1, v1y / l1
    u2x, u2y = v2x / l2, v2y / l2
    dot = max(-0.999999, min(0.999999, u1x * u2x + u1y * u2y))
    theta = math.acos(dot)
    if theta <= 1e-4 or theta >= math.pi - 1e-4:
        return None
    tan_half = math.tan(0.5 * theta)
    dist = radius / tan_half
    if dist > 0.48 * min(l1, l2):
        return None
    t1 = (p_corner[0] + u1x * dist, p_corner[1] + u1y * dist)
    t2 = (p_corner[0] + u2x * dist, p_corner[1] + u2y * dist)
    bx, by = u1x + u2x, u1y + u2y
    bl = math.hypot(bx, by)
    if bl <= 1e-6:
        return None
    c_dist = radius / math.sin(0.5 * theta)
    cx = p_corner[0] + (bx / bl) * c_dist
    cy = p_corner[1] + (by / bl) * c_dist
    a0 = math.atan2(t1[1] - cy, t1[0] - cx)
    a1 = math.atan2(t2[1] - cy, t2[0] - cx)
    da = a1 - a0
    while da > math.pi:
        da -= 2.0 * math.pi
    while da < -math.pi:
        da += 2.0 * math.pi
    return (t1, ("arc", cx, cy, radius, a0, a0 + da), t2)


def _polygon_with_fillets(verts, radii):
    """Будує замкнений контур із вершин verts і списку радіусів скруглення radii (0 = гострий кут)."""
    n = len(verts)
    fillets = []
    for i in range(n):
        r = float(radii[i]) if i < len(radii) else 0.0
        fillets.append(_fillet_corner(verts[(i - 1) % n], verts[i], verts[(i + 1) % n], r) if r > 1e-4 else None)

    contour = []
    for i in range(n):
        nxt = (i + 1) % n
        p_start = fillets[i][2] if fillets[i] is not None else verts[i]
        p_end = fillets[nxt][0] if fillets[nxt] is not None else verts[nxt]
        if math.hypot(p_end[0] - p_start[0], p_end[1] - p_start[1]) > 1e-5:
            contour.append(("line", p_start, p_end))
        if fillets[nxt] is not None:
            contour.append(fillets[nxt][1])
    return contour


def compute_steel_channel_contour(row, lod="FEA"):
    """2D-контур швелера (ГОСТ 8240-97 П/У). Стінка зліва на x = 0, полички в +X, центр по Y = 0."""
    h = req_float(row, u"h")
    b = req_float(row, u"b")
    s = req_float(row, u"s")
    t = req_float(row, u"t")
    r_root = opt_float(row, u"R", 0.0, allow_zero=True)
    r_toe = opt_float(row, u"r", 0.0, allow_zero=True)
    slope = opt_float(row, u"slope", 0.0, allow_zero=True)
    is_full = (to_unicode(lod).strip().upper() == u"FULL")

    if h <= 2.0 * t or b <= s:
        raise ValueError(u"Некоректні розміри швелера (h={0}, b={1}, s={2}, t={3}).".format(h, b, s, t))

    hh = 0.5 * h
    flange_out = b - s
    dt = 0.5 * flange_out * slope
    t_root = t + dt
    t_toe = max(1.0, t - dt)

    verts = [
        (0.0, -hh),
        (b, -hh),
        (b, -hh + t_toe),
        (s, -hh + t_root),
        (s, hh - t_root),
        (b, hh - t_toe),
        (b, hh),
        (0.0, hh),
    ]
    if is_full:
        radii = [0.0, 0.0, r_toe, r_root, r_root, r_toe, 0.0, 0.0]
    else:
        radii = [0.0] * 8
    return _polygon_with_fillets(verts, radii)


def compute_steel_ibeam_contour(row, lod="FEA"):
    """2D-контур двотавра (ГОСТ 8239-89 / ГОСТ 26020-83). Центр перерізу у (0, 0)."""
    h = req_float(row, u"h")
    b = req_float(row, u"b")
    s = req_float(row, u"s")
    t = req_float(row, u"t")
    r_root = opt_float(row, u"R", 0.0, allow_zero=True)
    r_toe = opt_float(row, u"r", 0.0, allow_zero=True)
    slope = opt_float(row, u"slope", 0.0, allow_zero=True)
    is_full = (to_unicode(lod).strip().upper() == u"FULL")

    if h <= 2.0 * t or b <= s:
        raise ValueError(u"Некоректні розміри двотавра (h={0}, b={1}, s={2}, t={3}).".format(h, b, s, t))

    hh = 0.5 * h
    hb = 0.5 * b
    hs = 0.5 * s
    wing = hb - hs
    dt = 0.5 * wing * slope
    t_root = t + dt
    t_toe = max(1.0, t - dt)

    verts = [
        (-hb, -hh), (hb, -hh), (hb, -hh + t_toe), (hs, -hh + t_root),
        (hs, hh - t_root), (hb, hh - t_toe), (hb, hh), (-hb, hh),
        (-hb, hh - t_toe), (-hs, hh - t_root), (-hs, -hh + t_root), (-hb, -hh + t_toe),
    ]
    if is_full:
        radii = [0.0, 0.0, r_toe, r_root, r_root, r_toe, 0.0, 0.0, r_toe, r_root, r_root, r_toe]
    else:
        radii = [0.0] * 12
    return _polygon_with_fillets(verts, radii)


def compute_steel_angle_contour(row, lod="FEA"):
    """
    Чистий Python-розрахунок 2D-контуру рівнополичного (ГОСТ 8509-93) або
    нерівнополичного (ГОСТ 8510-86) кутика.
    Зовнішній кут обушка в (0, 0), менша поличка b вздовж +X, більша поличка B вздовж +Y.
    """
    b_x = req_float(row, u"b")
    b_y = opt_float(row, u"B", b_x, allow_zero=False)
    t = req_float(row, u"t")
    r_root = opt_float(row, u"R", 0.0, allow_zero=True)
    r_toe = opt_float(row, u"r", 0.0, allow_zero=True)
    is_full = (to_unicode(lod).strip().upper() == u"FULL")

    if b_x <= t or b_y <= t:
        raise ValueError(u"Некоректні розміри кутика: B={0}, b={1}, t={2}.".format(b_y, b_x, t))

    min_leg = min(b_x, b_y) - t
    r_t = min(r_toe, 0.45 * t, 0.42 * min_leg) if (is_full and r_toe > 1e-4) else 0.0
    if r_t < 0.1:
        r_t = 0.0
    r_r = min(r_root, 0.85 * max(0.0, min_leg - r_t - 0.15)) if (is_full and r_root > 1e-4) else 0.0
    if r_r < 0.1:
        r_r = 0.0

    c = [("line", (0.0, 0.0), (b_x, 0.0))]
    if r_t > 0.0:
        c.append(("line", (b_x, 0.0), (b_x, t - r_t)))
        c.append(("arc", b_x - r_t, t - r_t, r_t, 0.0, 0.5 * math.pi))
    else:
        c.append(("line", (b_x, 0.0), (b_x, t)))

    c.append(("line", (b_x - r_t, t), (t + r_r, t)))

    if r_r > 0.0:
        c.append(("arc", t + r_r, t + r_r, r_r, -0.5 * math.pi, -math.pi))

    c.append(("line", (t, t + r_r), (t, b_y - r_t)))

    if r_t > 0.0:
        c.append(("arc", t - r_t, b_y - r_t, r_t, 0.0, 0.5 * math.pi))
        c.append(("line", (t - r_t, b_y), (0.0, b_y)))
    else:
        c.append(("line", (t, b_y), (0.0, b_y)))

    c.append(("line", (0.0, b_y), (0.0, 0.0)))
    return c


def _rounded_rect_contour(w_mm, h_mm, r_mm):
    """Замкнений 2D-контур прямокутника [-w/2..+w/2] × [-h/2..+h/2] із радіусом кутів r_mm."""
    hw = 0.5 * float(w_mm)
    hh = 0.5 * float(h_mm)
    r = max(0.0, min(float(r_mm), hw - 0.05, hh - 0.05))
    if r < 0.1:
        return [
            ("line", (-hw, -hh), (hw, -hh)),
            ("line", (hw, -hh), (hw, hh)),
            ("line", (hw, hh), (-hw, hh)),
            ("line", (-hw, hh), (-hw, -hh)),
        ]
    c = []
    c.append(("line", (-hw + r, -hh), (hw - r, -hh)))
    c.append(("arc", hw - r, -hh + r, r, -0.5 * math.pi, 0.0))
    c.append(("line", (hw, -hh + r), (hw, hh - r)))
    c.append(("arc", hw - r, hh - r, r, 0.0, 0.5 * math.pi))
    c.append(("line", (hw - r, hh), (-hw + r, hh)))
    c.append(("arc", -hw + r, hh - r, r, 0.5 * math.pi, math.pi))
    c.append(("line", (-hw, hh - r), (-hw, -hh + r)))
    c.append(("arc", -hw + r, -hh + r, r, math.pi, 1.5 * math.pi))
    return c


def compute_steel_rect_tube_contours(row, lod="FEA"):
    """
    Чистий Python-розрахунок зовнішнього та внутрішнього 2D-контурів квадратної/прямокутної
    профільної труби (ГОСТ 8639-82 / ГОСТ 8645-68).
    Велика сторона A уздовж +Y (висота), сторона B уздовж +X (ширина), центр у (0, 0).
    """
    a_h = req_float(row, u"A")
    b_w = opt_float(row, u"B", a_h, allow_zero=False)
    t = req_float(row, u"t")
    r_out_raw = opt_float(row, u"R", min(2.0 * t, 0.35 * min(a_h, b_w)), allow_zero=True)
    is_full = (to_unicode(lod).strip().upper() == u"FULL")

    if a_h <= 2.0 * t + 0.2 or b_w <= 2.0 * t + 0.2 or t <= 0.2:
        raise ValueError(u"Некоректні розміри профільної труби: A={0}, B={1}, t={2}.".format(a_h, b_w, t))

    r_out = min(r_out_raw, 0.42 * min(a_h, b_w)) if is_full else 0.0
    r_in = max(0.0, r_out - t) if is_full else 0.0

    outer_c = _rounded_rect_contour(b_w, a_h, r_out)
    inner_c = _rounded_rect_contour(b_w - 2.0 * t, a_h - 2.0 * t, r_in)
    return (outer_c, inner_c)


def build_steel_channel(lf, row, options):
    sw = make_stopwatch()
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    length = float(opts.get("length", 1000.0))
    contour = compute_steel_channel_contour(row, lod=lod)
    body = GeoPrimitives.extrude_xy_contour(lf, contour, 0.0, length)
    name = u"Швелер_{0}_L{1}".format(to_unicode(row[u"size"]), int(round(length)))
    print("[BUILD] Channel {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, body)]


def build_steel_ibeam(lf, row, options):
    sw = make_stopwatch()
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    length = float(opts.get("length", 1000.0))
    contour = compute_steel_ibeam_contour(row, lod=lod)
    body = GeoPrimitives.extrude_xy_contour(lf, contour, 0.0, length)
    name = u"Двотавр_{0}_L{1}".format(to_unicode(row[u"size"]), int(round(length)))
    print("[BUILD] IBeam {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, body)]


def build_steel_angle(lf, row, options):
    """Будує 3D-тіло кутика ГОСТ 8509-93 / 8510-86 заданої довжини L уздовж осі +Z."""
    sw = make_stopwatch()
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    length = float(opts.get("length", 1000.0))
    contour = compute_steel_angle_contour(row, lod=lod)
    body = GeoPrimitives.extrude_xy_contour(lf, contour, 0.0, length)
    sz_clean = to_unicode(row[u"size"]).replace(u"×", u"x")
    name = u"Кутик_{0}_L{1}".format(sz_clean, int(round(length)))
    print("[BUILD] Angle {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, body)]


def build_steel_rect_tube(lf, row, options):
    """Будує 3D-тіло квадратної/прямокутної труби ГОСТ 8639-82 / 8645-68 довжиною L уздовж +Z."""
    sw = make_stopwatch()
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    length = float(opts.get("length", 1000.0))
    outer_c, inner_c = compute_steel_rect_tube_contours(row, lod=lod)
    outer_body = GeoPrimitives.extrude_xy_contour(lf, outer_c, 0.0, length)
    inner_body = GeoPrimitives.extrude_xy_contour(lf, inner_c, -1.0, length + 1.0)
    outer_body.Subtract(GeoPrimitives._body_list([inner_body]))
    sz_clean = to_unicode(row[u"size"]).replace(u"×", u"x")
    name = u"Труба_профільна_{0}_L{1}".format(sz_clean, int(round(length)))
    print("[BUILD] RectTube {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, outer_body)]


def build_steel_bar(lf, row, options):
    """Будує 3D-тіло круглого (2590), квадратного (2591), шестигранного (2879) прутка або штаби (103) довжиною L."""
    sw = make_stopwatch()
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    length = float(opts.get("length", 1000.0))
    shape = to_unicode(row.get(u"shape", u"round")).strip().lower()
    d_val = req_float(row, u"d")
    r_cor = opt_float(row, u"R", 0.0, allow_zero=True)

    if shape == u"square":
        contour = _rounded_rect_contour(d_val, d_val, r_cor if lod == u"FULL" else 0.0)
        body = GeoPrimitives.extrude_xy_contour(lf, contour, 0.0, length)
        prefix = u"Квадрат"
        dim_tag = to_unicode(row[u"d"])
    elif shape == u"hex":
        body = GeoPrimitives.hex_prism(lf, d_val, 0.0, length)
        prefix = u"Шестигранник"
        dim_tag = u"S" + to_unicode(row[u"d"])
    elif shape == u"flat":
        b_val = opt_float(row, u"b", d_val, allow_zero=False)
        t_val = req_float(row, u"t")
        contour = _rounded_rect_contour(b_val, t_val, r_cor if lod == u"FULL" else 0.0)
        body = GeoPrimitives.extrude_xy_contour(lf, contour, 0.0, length)
        prefix = u"Штаба"
        dim_tag = u"{0}x{1}".format(to_unicode(row.get(u"b", row[u"d"])), to_unicode(row[u"t"]))
    else:
        body = GeoPrimitives.cylinder(lf, 0.5 * d_val, 0.0, length)
        prefix = u"Круг"
        dim_tag = to_unicode(row[u"d"])

    name = u"{0}_{1}_L{2}".format(prefix, dim_tag, int(round(length)))
    print("[BUILD] SteelBar {0}: {1} ms".format(name, sw.ElapsedMilliseconds))
    return [(name, body)]


BUILDER_REGISTRY = {
    "flat_washer": build_flat_washer,
    "spring_washer": build_spring_washer,
    "hex_nut": build_hex_nut,
    "hex_bolt": build_hex_bolt,
    "eye_bolt": build_eye_bolt,
    "socket_cap_screw": build_socket_cap_screw,
    "stud": build_stud,
    "flange": build_flange,
    "round_pipe": build_round_pipe,
    "pipe_elbow": build_pipe_elbow,
    "concentric_reducer": build_concentric_reducer,
    "pipe_tee": build_pipe_tee,
    "elliptical_cap": build_elliptical_cap,
    "flange_blind": build_flange_blind,
    "elliptical_head": build_elliptical_head,
    "steel_channel": build_steel_channel,
    "steel_ibeam": build_steel_ibeam,
    "steel_angle": build_steel_angle,
    "steel_rect_tube": build_steel_rect_tube,
    "steel_bar": build_steel_bar,
}

from sp_lib.builders_extra import (
    EXTRA_BUILDER_REGISTRY,
    compute_steel_bent_channel_contour,
    compute_eccentric_reducer_section,
)
BUILDER_REGISTRY.update(EXTRA_BUILDER_REGISTRY)

from sp_lib.builders_npp import NPP_BUILDER_REGISTRY
BUILDER_REGISTRY.update(NPP_BUILDER_REGISTRY)

LOD_ALWAYS_SUPPORTED_BUILDERS = (
    "hex_bolt",
    "hex_nut",
    "socket_cap_screw",
    "stud",
    "eye_bolt",
    "spring_washer",
    "flange",
    "flange_blind",
    "concentric_reducer",
    "elliptical_cap",
    "elliptical_head",
    "steel_channel",
    "steel_bent_channel",
    "steel_ibeam",
    "steel_angle",
    "steel_rect_tube",
    "flange_bolt",
    "flange_nut",
    "cap_nut",
    "lock_nut",
    "countersunk_screw",
    "set_screw",
    "dowel_pin",
    "circlip",
    "rolling_bearing",
    "anchor_plate",
)


def supports_lod(builder_key, std_meta=None, row=None, options=None):
    """Повертає True, якщо для деталі/виконання реально відрізняються FEA та FULL геометрії."""
    bkey = to_unicode(builder_key or u"").strip()
    if bkey in (u"fastener_kit", u"flange_joint") or bkey in LOD_ALWAYS_SUPPORTED_BUILDERS:
        return True
    if bkey == u"flat_washer":
        return row is not None and opt_float(row, u"chamfer", 0.0, allow_zero=True) > 1e-4
    if bkey == u"steel_bar":
        if row is None:
            return False
        shape = to_unicode(row.get(u"shape", u"round")).strip().lower()
        r_cor = opt_float(row, u"R", 0.0, allow_zero=True)
        return (shape in (u"square", u"flat")) and (r_cor > 1e-4)
    if bkey == u"standalone_gasket":
        shape = to_unicode((row or {}).get(u"shape", (std_meta or {}).get("gasket_shape", u""))).strip().lower()
        return shape == u"spiral"
    if bkey == u"seismic_anchor":
        return bool((options or {}).get("aux_opt1", True))
    return False


# ==============================================================================
# 7. CAE HELPER (СТВОРЕННЯ КОМПОНЕНТІВ, КОЛЬОРІВ ТА NAMED SELECTIONS)
# ==============================================================================
class CAEHelper(object):
    """Створення тіл/збірок у дереві побудови, призначення кольорів та Named Selections."""

    @staticmethod
    def _create_design_bodies(target_part, b_name, mod_body):
        """
        Створює DesignBody з Mod.Body; якщо тіло виявилось роз'єднаним (disjoint),
        безпечно розділяє його через SeparatePieces() на окремі DesignBody.
        """
        u_name = to_unicode(b_name)
        try:
            return [DesignBody.Create(target_part, u_name, mod_body)]
        except Exception as ex:
            err_l = exc_to_unicode(ex).lower()
            if (u"disjoint" in err_l) and hasattr(mod_body, "SeparatePieces"):
                pieces = list(mod_body.SeparatePieces())
                if len(pieces) > 1:
                    dbs = []
                    for idx, piece in enumerate(pieces):
                        p_name = u_name if idx == 0 else u"{0}_{1}".format(u_name, idx + 1)
                        dbs.append(DesignBody.Create(target_part, p_name, piece))
                    return dbs
            raise

    @staticmethod
    def _set_color(design_bodies, color_obj):
        if not design_bodies or color_obj is None:
            return
        try:
            b_list = List[IDesignBody]()
            for db in design_bodies:
                b_list.Add(db)
            sel = BodySelection.Create(b_list)
            try:
                opts = SetColorOptions()
                opts.RandomColor = False
                ColorHelper.SetColor(sel, color_obj, opts)
                return
            except Exception:
                pass
            ColorHelper.SetColor(sel, color_obj)
        except Exception:
            for db in design_bodies:
                try:
                    db.SetColor(None, color_obj)
                except Exception:
                    pass

    @staticmethod
    def _set_white_color(design_bodies):
        if HAS_CLR and Drawing is not None:
            CAEHelper._set_color(design_bodies, Drawing.Color.White)

    @staticmethod
    def _face_center_world_mm(design_face):
        """Повертає приблизний центр грані у світових координатах (мм) для вибору секції Bolt Pretension."""
        mat_id = getattr(Matrix, "Identity", None) if "Matrix" in globals() else None
        shape = getattr(design_face, "Shape", None)
        if shape is not None and hasattr(shape, "GetBoundingBox"):
            try:
                box = shape.GetBoundingBox(mat_id) if mat_id is not None else shape.GetBoundingBox()
                if box is not None:
                    return (
                        (box.MinCorner.X + box.MaxCorner.X) * 500.0,
                        (box.MinCorner.Y + box.MaxCorner.Y) * 500.0,
                        (box.MinCorner.Z + box.MaxCorner.Z) * 500.0,
                    )
            except Exception:
                pass
        if hasattr(design_face, "EvalMid"):
            try:
                ev = design_face.EvalMid()
                pt = getattr(ev, "Point", None)
                if pt is not None:
                    return (pt.X * 1000.0, pt.Y * 1000.0, pt.Z * 1000.0)
            except Exception:
                pass
        if hasattr(design_face, "GetBoundingBox"):
            try:
                box = design_face.GetBoundingBox(mat_id) if mat_id is not None else design_face.GetBoundingBox()
                if box is not None:
                    return (
                        (box.MinCorner.X + box.MaxCorner.X) * 500.0,
                        (box.MinCorner.Y + box.MaxCorner.Y) * 500.0,
                        (box.MinCorner.Z + box.MaxCorner.Z) * 500.0,
                    )
            except Exception:
                pass
        return None

    @staticmethod
    def find_pretension_face(design_body, lf, shank_radius_mm, z_range_mm=None):
        """Знаходить циліндричну грань стержня під Bolt Pretension у межах z_range_mm (локальна СК lf)."""
        if design_body is None or lf is None or shank_radius_mm is None or float(shank_radius_mm) <= 0.0:
            return None
        r_target_m = float(shank_radius_mm) * MM
        r_tol_m = max(0.05 * MM, 0.02 * r_target_m)
        candidates = []
        for f in getattr(design_body, "Faces", []) or []:
            try:
                geom = f.Shape.Geometry
                if geom.GetType().Name != "Cylinder":
                    continue
                if abs(geom.Radius - r_target_m) > r_tol_m:
                    continue
                ax = getattr(geom, "Axis", None)
                if ax is not None:
                    d = getattr(ax, "Direction", None)
                    if d is not None:
                        dot = abs(d.X * lf.z[0] + d.Y * lf.z[1] + d.Z * lf.z[2])
                        if dot < 0.99:
                            continue
                candidates.append(f)
            except Exception:
                pass

        if not candidates:
            return None
        if len(candidates) == 1 or z_range_mm is None:
            return candidates[0]

        z_target = 0.5 * (float(z_range_mm[0]) + float(z_range_mm[1]))
        best_face = None
        best_dist = None
        for f in candidates:
            ctr = CAEHelper._face_center_world_mm(f)
            if ctr is None:
                continue
            z_mm = (
                (ctr[0] - lf.o[0]) * lf.z[0] +
                (ctr[1] - lf.o[1]) * lf.z[1] +
                (ctr[2] - lf.o[2]) * lf.z[2]
            )
            dist = abs(z_mm - z_target)
            if best_dist is None or dist < best_dist:
                best_dist = dist
                best_face = f
        return best_face if best_face is not None else candidates[0]

    @staticmethod
    def _resolve_occurrence_bodies(comp, fallback_dbs):
        """Повертає occurrence-тіла з Component.Content.Bodies у збірці або fallback_dbs."""
        if comp is not None:
            try:
                content = getattr(comp, "Content", None)
                bodies = getattr(content, "Bodies", None) if content is not None else None
                if bodies is not None:
                    occ_list = list(bodies)
                    if len(occ_list) > 0:
                        return occ_list
            except Exception:
                pass
        return fallback_dbs

    @staticmethod
    def create_pretension_ns(design_bodies, pretension_spec):
        """Створює Named Selection (групу граней) під Bolt Pretension для масиву або одиночного кріплення."""
        if (
            not design_bodies
            or not pretension_spec
            or "FaceSelection" not in globals()
            or "IDesignFace" not in globals()
            or List is None
        ):
            return 0

        ns_name = to_unicode(pretension_spec.get("ns_name", u"")).strip()
        lf = pretension_spec.get("lf")
        r_mm = pretension_spec.get("shank_radius_mm")
        z_range_mm = pretension_spec.get("z_range_mm")
        body_names = pretension_spec.get("body_names")
        if not ns_name or lf is None or r_mm is None or float(r_mm) <= 0.0:
            return 0

        name_set = set([to_unicode(n) for n in body_names]) if body_names is not None else None
        pt_faces = List[IDesignFace]()
        for db in design_bodies:
            if name_set is not None and to_unicode(getattr(db, "Name", u"")) not in name_set:
                continue
            face = CAEHelper.find_pretension_face(db, lf, r_mm, z_range_mm=z_range_mm)
            if face is not None:
                pt_faces.Add(face)

        if pt_faces.Count > 0:
            try:
                FaceSelection.Create(pt_faces).CreateAGroup(ns_name)
            except Exception as ex:
                print(u"[WARN] create_pretension_ns: " + exc_to_unicode(ex))
                return 0
        return pt_faces.Count

    @staticmethod
    def commit_bodies(group_name, body_items, create_component=True, create_ns=False, white_color=True, pretension_spec=None):
        """Додає список (name, Mod.Body) у дерево побудови SpaceClaim."""
        if not body_items:
            return []

        root = GetRootPart()
        target_part = root
        created_comp = None
        created_dbs = []

        try:
            if create_component:
                new_part = Part.Create(root.Document, to_unicode(group_name))
                created_comp = Component.Create(root, new_part)
                target_part = new_part

            for b_name, mod_body in body_items:
                created_dbs.extend(CAEHelper._create_design_bodies(target_part, b_name, mod_body))

            if white_color:
                CAEHelper._set_white_color(created_dbs)

            if create_ns and created_dbs:
                ns_src = CAEHelper._resolve_occurrence_bodies(created_comp, created_dbs)
                ns_list = List[IDesignBody]()
                for db in ns_src:
                    ns_list.Add(db)
                BodySelection.Create(ns_list).CreateAGroup(u"NS_" + to_unicode(group_name))

            if pretension_spec and created_dbs:
                pt_src = CAEHelper._resolve_occurrence_bodies(created_comp, created_dbs)
                CAEHelper.create_pretension_ns(pt_src, pretension_spec)

            return created_dbs
        except Exception:
            if created_comp is not None:
                try:
                    Delete.Execute(ComponentSelection.Create(created_comp))
                except Exception:
                    pass
            elif created_dbs:
                try:
                    del_list = List[IDesignBody]()
                    for db in created_dbs:
                        del_list.Add(db)
                    Delete.Execute(BodySelection.Create(del_list))
                except Exception:
                    pass
            raise

    @staticmethod
    def commit_assembly(asm_name, main_items, fastener_items, pretension_spec=None):
        """
        Створює ієрархічну збірку фланцевого з'єднання:
        - у кореневому компоненті asm_name: фланці, патрубки (стандартний колір) і прокладка (темно-сіра);
        - у підкомпоненті 'Кріплення': усі болти/шпильки, гайки та шайби (білий колір).
        """
        root = GetRootPart()
        asm_part = Part.Create(root.Document, to_unicode(asm_name))
        asm_comp = Component.Create(root, asm_part)
        created_main = []
        created_fast = []

        try:
            gasket_dbs = []
            for b_name, mod_body in (main_items or []):
                u_name = to_unicode(b_name)
                dbs = CAEHelper._create_design_bodies(asm_part, u_name, mod_body)
                created_main.extend(dbs)
                if u_name.startswith(u"Прокладка") or u_name.startswith(u"Gasket"):
                    gasket_dbs.extend(dbs)

            if gasket_dbs and HAS_CLR and Drawing is not None:
                CAEHelper._set_color(gasket_dbs, Drawing.Color.FromArgb(95, 108, 124))

            fast_comp = None
            if fastener_items:
                fast_part = Part.Create(root.Document, u"Кріплення")
                fast_comp = Component.Create(asm_part, fast_part)
                for b_name, mod_body in fastener_items:
                    created_fast.extend(CAEHelper._create_design_bodies(fast_part, b_name, mod_body))
                CAEHelper._set_white_color(created_fast)

            if pretension_spec and created_fast:
                occ_fast_comp = fast_comp
                try:
                    for ch in getattr(asm_comp, "Components", []) or []:
                        ch_tpl = getattr(ch, "Template", None)
                        ch_cnt = getattr(ch, "Content", None)
                        ch_mst = getattr(ch_cnt, "Master", None) if ch_cnt is not None else None
                        ch_name = to_unicode(getattr(ch, "Name", u""))
                        if (ch_tpl is fast_part) or (ch_mst is fast_part) or (ch_name == u"Кріплення"):
                            occ_fast_comp = ch
                            break
                except Exception:
                    pass
                pt_fast_src = CAEHelper._resolve_occurrence_bodies(occ_fast_comp, created_fast)
                CAEHelper.create_pretension_ns(pt_fast_src, pretension_spec)

            return created_main + created_fast
        except Exception:
            try:
                Delete.Execute(ComponentSelection.Create(asm_comp))
            except Exception:
                pass
            raise


_STANDALONE_PRETENSION_BUILDERS = (
    "hex_bolt",
    "socket_cap_screw",
    "countersunk_screw",
    "stud",
    "power_stud",
    "anchor_bolt",
    "seismic_anchor",
)


def build_standalone_pretension_spec(builder_key, lf, row, options, built_items):
    """Формує специфікацію Named Selection під Bolt Pretension для одиночного болта/шпильки/анкера."""
    if not built_items or builder_key not in _STANDALONE_PRETENSION_BUILDERS:
        return None

    body_name = to_unicode(built_items[0][0])
    ns_name = u"Bolt Pretension " + body_name
    opts = options or {}
    lod = to_unicode(opts.get("lod", "FEA")).strip().upper()
    use_d_eff = bool(opts.get("use_d_eff", False))
    d_nom = opt_float(row, u"d", 0.0, allow_zero=True)
    if d_nom <= 0.0:
        return None

    shank_radius_mm = 0.0
    z_range_mm = None

    if builder_key in ("hex_bolt", "socket_cap_screw", "countersunk_screw", "stud"):
        d_eff = opt_float(row, u"d_eff", d_nom, allow_zero=False)
        d_sh = d_eff if (lod == "FEA" and use_d_eff) else d_nom
        shank_radius_mm = 0.5 * d_sh
        def_len = 80.0 if builder_key != "stud" else 140.0
        length = resolve_effective_length(builder_key, row, opts.get("length", opt_float(row, u"def_len", def_len, allow_zero=False)))
        z_range_mm = (0.0, length)
    elif builder_key == "power_stud":
        d_eff = opt_float(row, u"d_eff", d_nom, allow_zero=False)
        d_waist = opt_float(row, u"d_waist", d_nom, allow_zero=False)
        r_thr = 0.5 * (d_eff if (lod == "FEA" and use_d_eff) else d_nom)
        shank_radius_mm = 0.5 * min(d_waist, 2.0 * r_thr)
        variant = to_unicode(opts.get("variant", u"default")).strip().lower()
        def_len = opt_float(row, u"def_len", 140.0, allow_zero=False)
        length = resolve_effective_length("power_stud", row, opts.get("length", def_len), variant)
        z_range_mm = (0.0, length)
    elif builder_key == "anchor_bolt":
        shank_radius_mm = 0.5 * d_nom
        wash_t = opt_float(row, u"wash_t", 6.0, allow_zero=False)
        z_range_mm = (0.0, wash_t)
    elif builder_key == "seismic_anchor":
        shank_radius_mm = 0.5 * d_nom
        t_fix = opt_float(row, u"t_fix", 20.0, allow_zero=False)
        z_range_mm = (2.0, t_fix)

    if shank_radius_mm <= 0.0:
        return None

    return {
        "ns_name": ns_name,
        "body_names": [body_name],
        "lf": lf,
        "shank_radius_mm": shank_radius_mm,
        "z_range_mm": z_range_mm,
    }