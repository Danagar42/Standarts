# -*- coding: utf-8 -*-
"""
Легкі CPython-моки для clr / System.Drawing / SpaceClaim Modeler API,
що дозволяють тестувати всі 3D-будівельники та 2D-прев'ю sp_lib без запуску SpaceClaim,
включно з обчисленням світових 3D-координат, bounding box (мм) та перевіркою зв'язності тіл.
"""

import math
import sys
import types


def _v_add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _v_scale(v, s):
    return (v[0] * s, v[1] * s, v[2] * s)


def _v_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _v_cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _v_norm(v):
    ln = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if ln < 1e-12:
        return (0.0, 0.0, 0.0)
    return (v[0] / ln, v[1] / ln, v[2] / ln)


def _rot_pt_around_axis(pt, origin, axis_dir, theta):
    u = _v_norm(axis_dir)
    v = _v_sub(pt, origin)
    c = math.cos(theta)
    s = math.sin(theta)
    uv = _v_dot(u, v)
    uxv = _v_cross(u, v)
    return (
        origin[0] + v[0] * c + uxv[0] * s + u[0] * uv * (1.0 - c),
        origin[1] + v[1] * c + uxv[1] * s + u[1] * uv * (1.0 - c),
        origin[2] + v[2] * c + uxv[2] * s + u[2] * uv * (1.0 - c),
    )


def _sample_seg_pts_m(seg):
    if not isinstance(seg, tuple) or len(seg) != 2:
        return []
    kind, args = seg
    if kind == "seg":
        if len(args) == 2 and isinstance(args[0], tuple) and len(args[0]) == 3 and isinstance(args[0][0], (int, float)):
            p0 = (float(args[0][0]), float(args[0][1]), float(args[0][2]))
            p1 = (float(args[1][0]), float(args[1][1]), float(args[1][2]))
            return [p0, p1]
        if len(args) == 1:
            frame, r_m = args[0]
            origin, x_dir, y_dir = frame
            r_m = float(r_m)
            pts = []
            for k in range(24):
                ang = (2.0 * math.pi * k) / 24.0
                ca, sa = math.cos(ang), math.sin(ang)
                pts.append((
                    origin[0] + r_m * (ca * x_dir[0] + sa * y_dir[0]),
                    origin[1] + r_m * (ca * x_dir[1] + sa * y_dir[1]),
                    origin[2] + r_m * (ca * x_dir[2] + sa * y_dir[2]),
                ))
            return pts
        if len(args) == 2:
            arc_circle, interval = args
            frame, r_m = arc_circle
            origin, u_dir, v_dir = frame
            t0, t1 = float(interval[0]), float(interval[1])
            r_m = float(r_m)
            pts = []
            steps = 16
            for k in range(steps + 1):
                t = t0 + (t1 - t0) * (float(k) / float(steps))
                ct, st = math.cos(t), math.sin(t)
                pts.append((
                    origin[0] + r_m * (ct * u_dir[0] + st * v_dir[0]),
                    origin[1] + r_m * (ct * u_dir[1] + st * v_dir[1]),
                    origin[2] + r_m * (ct * u_dir[2] + st * v_dir[2]),
                ))
            return pts
    elif kind == "arc":
        p_center, p_start, p_end, arc_axis = args
        r_vec = _v_sub(p_start, p_center)
        r = math.sqrt(_v_dot(r_vec, r_vec))
        if r <= 1e-12:
            return [p_start, p_end]
        u = _v_scale(r_vec, 1.0 / r)
        ax = _v_norm(arc_axis)
        v = _v_cross(ax, u)
        end_vec = _v_sub(p_end, p_center)
        ang = math.atan2(_v_dot(end_vec, v), _v_dot(end_vec, u))
        if ang <= 1e-9:
            ang += 2.0 * math.pi
        pts = []
        steps = 16
        for k in range(steps + 1):
            t = ang * (float(k) / float(steps))
            ct, st = math.cos(t), math.sin(t)
            pts.append((
                p_center[0] + r * (ct * u[0] + st * v[0]),
                p_center[1] + r * (ct * u[1] + st * v[1]),
                p_center[2] + r * (ct * u[2] + st * v[2]),
            ))
        return pts
    return []


def _pts_to_bbox_mm(pts_m):
    if not pts_m:
        return None
    xs = [p[0] * 1000.0 for p in pts_m]
    ys = [p[1] * 1000.0 for p in pts_m]
    zs = [p[2] * 1000.0 for p in pts_m]
    return (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))


def _union_bbox(b1, b2):
    if b1 is None:
        return b2
    if b2 is None:
        return b1
    return (
        min(b1[0], b2[0]), min(b1[1], b2[1]), min(b1[2], b2[2]),
        max(b1[3], b2[3]), max(b1[4], b2[4]), max(b1[5], b2[5]),
    )


def _shift_bbox_mm(bbox, dx_mm, dy_mm, dz_mm):
    if bbox is None:
        return None
    return (
        bbox[0] + dx_mm, bbox[1] + dy_mm, bbox[2] + dz_mm,
        bbox[3] + dx_mm, bbox[4] + dy_mm, bbox[5] + dz_mm,
    )


def _boxes_overlap(a, b, tol_mm):
    return (
        a[0] - tol_mm <= b[3] and b[0] - tol_mm <= a[3] and
        a[1] - tol_mm <= b[4] and b[1] - tol_mm <= a[4] and
        a[2] - tol_mm <= b[5] and b[2] - tol_mm <= a[5]
    )


class _FakeList(list):
    @property
    def Count(self):
        return len(self)

    def Add(self, item):
        self.append(item)

    def __class_getitem__(cls, item):
        return cls


class _FakeDisposable(object):
    def __init__(self, kind, *args):
        self.kind = kind
        self.args = args
        self.disposed = False

    def Dispose(self):
        self.disposed = True


class _FakePointF(object):
    def __init__(self, x, y):
        self.X = float(x)
        self.Y = float(y)


class _FakeStringFormat(object):
    def __init__(self, tracker=None):
        self.Alignment = 0
        self.LineAlignment = 0
        self.disposed = False
        if tracker is not None:
            tracker.append(self)

    def Dispose(self):
        self.disposed = True


class _FakeBody(object):
    def __init__(self, kind="body", pts_m=None, is_closed=True, cylinders=None):
        self.kind = kind
        self.ops = []
        self.IsClosed = bool(is_closed)
        self.pts_m = list(pts_m) if pts_m else []
        self.bbox_mm = _pts_to_bbox_mm(self.pts_m)
        self.sub_bboxes_mm = [self.bbox_mm] if (self.IsClosed and self.bbox_mm is not None) else []
        self.subtracted_bboxes_mm = []
        self.cylinders = list(cylinders) if cylinders else []

    def Copy(self):
        b = _FakeBody(self.kind, pts_m=self.pts_m, is_closed=self.IsClosed, cylinders=self.cylinders)
        b.ops = list(self.ops)
        b.bbox_mm = self.bbox_mm
        b.sub_bboxes_mm = list(self.sub_bboxes_mm)
        b.subtracted_bboxes_mm = list(self.subtracted_bboxes_mm)
        return b

    def Unite(self, others):
        other_list = list(others)
        self.ops.append(("unite", len(other_list)))
        for o in other_list:
            if o is None:
                continue
            if getattr(o, "pts_m", None):
                self.pts_m.extend(o.pts_m)
            self.bbox_mm = _union_bbox(self.bbox_mm, getattr(o, "bbox_mm", None))
            o_subs = getattr(o, "sub_bboxes_mm", None)
            if o_subs:
                self.sub_bboxes_mm.extend(o_subs)
            elif getattr(o, "bbox_mm", None) is not None and getattr(o, "IsClosed", False):
                self.sub_bboxes_mm.append(o.bbox_mm)
            o_cyls = getattr(o, "cylinders", None)
            if o_cyls:
                self.cylinders.extend(o_cyls)

    def Subtract(self, others):
        other_list = list(others)
        self.ops.append(("subtract", len(other_list)))
        for o in other_list:
            if o is None:
                continue
            ob = getattr(o, "bbox_mm", None)
            if ob is not None:
                self.subtracted_bboxes_mm.append(ob)

    def Transform(self, mat):
        self.ops.append(("transform", mat))
        if isinstance(mat, tuple) and len(mat) == 2 and mat[0] == "tr":
            dx_m, dy_m, dz_m = float(mat[1][0]), float(mat[1][1]), float(mat[1][2])
            self.pts_m = [(p[0] + dx_m, p[1] + dy_m, p[2] + dz_m) for p in self.pts_m]
            dx_mm, dy_mm, dz_mm = dx_m * 1000.0, dy_m * 1000.0, dz_m * 1000.0
            self.bbox_mm = _shift_bbox_mm(self.bbox_mm, dx_mm, dy_mm, dz_mm)
            self.sub_bboxes_mm = [_shift_bbox_mm(sb, dx_mm, dy_mm, dz_mm) for sb in self.sub_bboxes_mm]
            self.subtracted_bboxes_mm = [_shift_bbox_mm(sb, dx_mm, dy_mm, dz_mm) for sb in self.subtracted_bboxes_mm]
            new_cyls = []
            for org, ax, r_m, h_m in self.cylinders:
                new_cyls.append(((org[0] + dx_m, org[1] + dy_m, org[2] + dz_m), ax, r_m, h_m))
            self.cylinders = new_cyls

    def has_disjoint_parts(self, tol_mm=1e-3):
        n = len(self.sub_bboxes_mm)
        if n <= 1:
            return False
        visited = set([0])
        stack = [0]
        while stack:
            cur = stack.pop()
            b_cur = self.sub_bboxes_mm[cur]
            for nxt in range(n):
                if nxt not in visited and _boxes_overlap(b_cur, self.sub_bboxes_mm[nxt], tol_mm):
                    visited.add(nxt)
                    stack.append(nxt)
        return len(visited) < n

    @staticmethod
    def ExtrudeProfile(prof, h):
        plane, segs = prof
        _, x_dir, y_dir = plane
        n = _v_norm(_v_cross(x_dir, y_dir))
        h_f = float(h)
        base_pts = []
        for s in segs:
            base_pts.extend(_sample_seg_pts_m(s))
        if base_pts and abs(h_f) > 1e-9:
            top_pts = [(p[0] + n[0] * h_f, p[1] + n[1] * h_f, p[2] + n[2] * h_f) for p in base_pts]
            pts_m = base_pts + top_pts
            is_closed = True
        else:
            pts_m = base_pts
            is_closed = False

        cyls = []
        if len(segs) == 1 and isinstance(segs[0], tuple) and segs[0][0] == "seg" and len(segs[0][1]) == 1:
            frame, r_m = segs[0][1][0]
            cyls.append((frame[0], n, float(r_m), h_f))
        return _FakeBody("extrude", pts_m=pts_m, is_closed=is_closed, cylinders=cyls)

    @staticmethod
    def CreatePlanarBody(plane, segs):
        pts_m = []
        for s in segs:
            pts_m.extend(_sample_seg_pts_m(s))
        return _FakeBody("planar", pts_m=pts_m, is_closed=False)

    @staticmethod
    def LoftProfiles(profs, periodic, ruled):
        pts_m = []
        prof_list = list(profs)
        for segs in prof_list:
            for s in segs:
                pts_m.extend(_sample_seg_pts_m(s))
        is_closed = (len(prof_list) >= 2 and len(pts_m) > 0)
        return _FakeBody("loft", pts_m=pts_m, is_closed=is_closed)


def _make_face(parent_db, geom_type="Plane", radius=0.0, axis=None, z_bounds_m=None):
    geom = types.SimpleNamespace(
        GetType=lambda: types.SimpleNamespace(Name=geom_type),
        Radius=float(radius),
        Axis=axis,
    )
    shape_ns = types.SimpleNamespace(Geometry=geom)
    if z_bounds_m is not None:
        z0, z1 = float(z_bounds_m[0]), float(z_bounds_m[1])
        box = types.SimpleNamespace(
            MinCorner=types.SimpleNamespace(X=0.0, Y=0.0, Z=z0),
            MaxCorner=types.SimpleNamespace(X=0.0, Y=0.0, Z=z1),
        )
        shape_ns.GetBoundingBox = lambda *args: box
    return types.SimpleNamespace(
        parent_db=parent_db,
        Shape=shape_ns,
    )


class _FakeDesignBody(object):
    def __init__(self, name, shape):
        self.Name = name
        self.Shape = shape
        faces = _FakeList()
        cyls = getattr(shape, "cylinders", None)
        if cyls:
            for org, ax, r_m, _ in cyls:
                faces.append(_make_face(self, "Cylinder", radius=r_m, axis=(org, ax)))
        else:
            faces.append(_make_face(self, "Plane", radius=0.01))
        self.Faces = faces

    @staticmethod
    def Create(root, name, shape):
        db = _FakeDesignBody(name, shape)
        root.Bodies.append(db)
        return db


class _FakeRoot(object):
    def __init__(self):
        self.Bodies = _FakeList()
        self.Groups = []
        self.Document = object()


class _FakeGraphics(object):
    def __init__(self):
        self.SmoothingMode = None
        self.PixelOffsetMode = None
        self.TextRenderingHint = None
        self.calls = []
        self.drawn_strings = []

    def Clear(self, color):
        self.calls.append(("Clear", color))

    def DrawLine(self, pen, x1, y1, x2, y2):
        self.calls.append(("DrawLine", float(x1), float(y1), float(x2), float(y2)))

    def DrawLines(self, pen, pts):
        self.calls.append(("DrawLines", len(pts)))

    def DrawRectangle(self, pen, x, y, w, h):
        self.calls.append(("DrawRectangle", float(x), float(y), float(w), float(h)))

    def FillRectangle(self, brush, x, y, w, h):
        self.calls.append(("FillRectangle", float(x), float(y), float(w), float(h)))

    def DrawEllipse(self, pen, x, y, w, h):
        self.calls.append(("DrawEllipse", float(x), float(y), float(w), float(h)))

    def FillEllipse(self, brush, x, y, w, h):
        self.calls.append(("FillEllipse", float(x), float(y), float(w), float(h)))

    def DrawPolygon(self, pen, pts):
        self.calls.append(("DrawPolygon", len(pts)))

    def FillPolygon(self, brush, pts):
        self.calls.append(("FillPolygon", len(pts)))

    def DrawArc(self, pen, x, y, w, h, a0, sw):
        self.calls.append(("DrawArc", float(x), float(y), float(w), float(h)))

    def DrawString(self, text, font, brush, pt, sf=None):
        self.drawn_strings.append(str(text))
        self.calls.append(("DrawString", str(text)))


def install_mock_clr():
    """Встановлює моки clr, System, System.Drawing в sys.modules для CPython 3."""
    disposables = []

    def _track(kind):
        def _factory(*args):
            obj = _FakeDisposable(kind, *args)
            disposables.append(obj)
            return obj
        return _factory

    clr_mod = types.ModuleType("clr")
    clr_mod.AddReference = lambda name: None

    sys_mod = types.ModuleType("System")
    sys_mod.Array = type("FakeArray", (), {"__class_getitem__": classmethod(lambda cls, item: list)})
    sys_mod.Decimal = float

    gen_mod = types.ModuleType("System.Collections.Generic")
    gen_mod.List = _FakeList
    gen_mod.ICollection = type("ICollection", (), {"__class_getitem__": classmethod(lambda cls, item: list)})

    col_mod = types.ModuleType("System.Collections")
    col_mod.Generic = gen_mod

    draw_mod = types.ModuleType("System.Drawing")
    draw_mod.Color = type("Clr", (), {"White": "white", "FromArgb": staticmethod(lambda *a: ("argb", a))})
    draw_mod.Pen = staticmethod(_track("Pen"))
    draw_mod.SolidBrush = staticmethod(_track("SolidBrush"))
    draw_mod.Font = staticmethod(_track("Font"))
    draw_mod.FontStyle = type("FSt", (), {"Bold": 1})
    draw_mod.Point = staticmethod(lambda x, y: (x, y))
    draw_mod.Size = staticmethod(lambda w, h: (w, h))
    draw_mod.PointF = _FakePointF
    draw_mod.StringFormat = lambda: _FakeStringFormat(disposables)
    draw_mod.StringAlignment = type("SA", (), {"Near": 0, "Center": 1, "Far": 2})

    d2d_mod = types.ModuleType("System.Drawing.Drawing2D")
    d2d_mod.SmoothingMode = type("SM", (), {"AntiAlias": 1})
    d2d_mod.PixelOffsetMode = type("POM", (), {"HighQuality": 1})
    d2d_mod.DashStyle = type("DS", (), {"Dash": 1, "DashDot": 2})
    d2d_mod.HatchStyle = type("HS", (), {"ForwardDiagonal": 0, "BackwardDiagonal": 1})
    d2d_mod.HatchBrush = staticmethod(_track("HatchBrush"))

    dtxt_mod = types.ModuleType("System.Drawing.Text")
    dtxt_mod.TextRenderingHint = type("TRH", (), {"ClearTypeGridFit": 1})

    draw_mod.Drawing2D = d2d_mod
    draw_mod.Text = dtxt_mod
    sys_mod.Collections = col_mod
    sys_mod.Drawing = draw_mod

    sys.modules["clr"] = clr_mod
    sys.modules["System"] = sys_mod
    sys.modules["System.Collections"] = col_mod
    sys.modules["System.Collections.Generic"] = gen_mod
    sys.modules["System.Drawing"] = draw_mod
    sys.modules["System.Drawing.Drawing2D"] = d2d_mod
    sys.modules["System.Drawing.Text"] = dtxt_mod
    return disposables


def bind_mock_sc_api(builders_mod):
    """Прив'язує моковий SpaceClaim API V252 до sp_lib.builders."""
    root = _FakeRoot()

    class _RevRes(object):
        def __init__(self, body):
            self.CreatedBodies = _FakeList([body])

    def _collect_pts_from_faces(sel):
        pts = []
        seen_dbs = set()
        items = sel if isinstance(sel, (list, tuple)) else [sel]
        for f in items:
            pdb = getattr(f, "parent_db", None)
            if pdb is not None and id(pdb) not in seen_dbs:
                seen_dbs.add(id(pdb))
                shp = getattr(pdb, "Shape", None)
                if shp is not None and getattr(shp, "pts_m", None):
                    pts.extend(shp.pts_m)
        return pts

    class _RevolveFaces(object):
        @staticmethod
        def Execute(sel, axis, ang, opts):
            base_pts = _collect_pts_from_faces(sel)
            ang_f = float(ang)
            origin, axis_dir = axis
            rot_pts = []
            if base_pts and abs(ang_f) > 1e-7:
                steps = max(8, int(math.ceil(abs(ang_f) / (math.pi / 12.0))))
                for k in range(steps + 1):
                    theta = ang_f * (float(k) / float(steps))
                    for p in base_pts:
                        rot_pts.append(_rot_pt_around_axis(p, origin, axis_dir, theta))
            body = _FakeBody("revolve", pts_m=rot_pts, is_closed=(len(rot_pts) > 0 and abs(ang_f) > 1e-7))
            db = _FakeDesignBody("_rev", body)
            root.Bodies.append(db)
            return _RevRes(db)

    class _Loft(object):
        @staticmethod
        def Create(sel, guides, opts):
            loft_pts = _collect_pts_from_faces(sel)
            body = _FakeBody("loft", pts_m=loft_pts, is_closed=(len(loft_pts) > 0))
            db = _FakeDesignBody("_loft", body)
            root.Bodies.append(db)
            return _RevRes(db)

    def _delete_execute(sel):
        items = sel if isinstance(sel, (list, tuple)) else [sel]
        for item in items:
            if isinstance(item, _FakeDesignBody):
                while item in root.Bodies:
                    root.Bodies.remove(item)

    def _split_face_by_cutter(f_sel, c_sel, *args):
        faces = f_sel if isinstance(f_sel, (list, tuple)) else [f_sel]
        seen_dbs = set()
        for f in faces:
            pdb = getattr(f, "parent_db", None)
            if pdb is not None:
                pdb.Faces.append(_make_face(
                    pdb, "Cylinder",
                    radius=getattr(f.Shape.Geometry, "Radius", 0.0),
                    axis=getattr(f.Shape.Geometry, "Axis", None),
                ))
                if id(pdb) not in seen_dbs:
                    seen_dbs.add(id(pdb))
                    pdb.Shape.ops.append(("split_face", len(faces)))

    class _FakeSelection(_FakeList):
        def CreateAGroup(self, name):
            root.Groups.append((name, list(self)))

    def _make_sel(x):
        if isinstance(x, _FakeSelection):
            return x
        if isinstance(x, (list, tuple)):
            return _FakeSelection(x)
        return _FakeSelection([x])

    sc_globals = {
        "Point": type("Pt", (), {"Create": staticmethod(lambda x, y, z: (float(x), float(y), float(z)))}),
        "Direction": type("Dir", (), {"Create": staticmethod(lambda x, y, z: (float(x), float(y), float(z)))}),
        "Frame": type("Frm", (), {"Create": staticmethod(lambda o, x, y: (o, x, y))}),
        "Plane": type("Pln", (), {"Create": staticmethod(lambda f: f)}),
        "Line": type("Ln", (), {"Create": staticmethod(lambda o, d: (o, d))}),
        "Circle": type("Cir", (), {"Create": staticmethod(lambda f, r: (f, float(r)))}),
        "Arc": type("Arc", (), {"Create": staticmethod(lambda *a: a)}),
        "Interval": type("Intv", (), {"Create": staticmethod(lambda a, b: (float(a), float(b)))}),
        "CurveSegment": type("CS", (), {
            "Create": staticmethod(lambda *a: ("seg", a)),
            "CreateArc": staticmethod(lambda *a: ("arc", a)),
        }),
        "ITrimmedCurve": object,
        "Profile": lambda pln, segs: (pln, list(segs)),
        "Body": _FakeBody,
        "Matrix": type("Mat", (), {
            "CreateTranslation": staticmethod(lambda v: ("tr", v)),
            "Identity": ("identity",),
        }),
        "Vector": type("Vec", (), {"Create": staticmethod(lambda x, y, z: (float(x), float(y), float(z)))}),
        "GetRootPart": lambda: root,
        "DesignBody": _FakeDesignBody,
        "IDesignBody": object,
        "IDesignFace": object,
        "DesignCurve": type("DC", (), {"Create": staticmethod(lambda r, c: ("curve", c))}),
        "RevolveFaceOptions": lambda: types.SimpleNamespace(ExtrudeType=None),
        "ExtrudeType": type("ET", (), {"ForceIndependent": 1}),
        "RevolveFaces": _RevolveFaces,
        "Loft": _Loft,
        "LoftOptions": lambda: types.SimpleNamespace(IsRuled=True, GeometryCommandOptions=None),
        "GeometryCommandOptions": lambda: types.SimpleNamespace(ExtrudeType=None),
        "FaceSelection": type("FS", (), {"Create": staticmethod(_make_sel)}),
        "BodySelection": type("BS", (), {"Create": staticmethod(_make_sel)}),
        "CurveSelection": type("CSel", (), {"Create": staticmethod(_make_sel)}),
        "Selection": type("Sel", (), {"Create": staticmethod(_make_sel), "Empty": staticmethod(lambda: _FakeSelection())}),
        "Delete": type("Del", (), {"Execute": staticmethod(_delete_execute)}),
        "SplitFace": type("SF", (), {"ByCutter": staticmethod(_split_face_by_cutter)}),
        "ProjectToSolid": type("PTS", (), {"Execute": staticmethod(lambda *a: None)}),
    }
    builders_mod.List = _FakeList
    builders_mod.ICollection = type("ICol", (), {"__class_getitem__": classmethod(lambda cls, item: list)})
    builders_mod.bind_sc_api(sc_globals)
    return root
