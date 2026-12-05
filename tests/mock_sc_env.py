# -*- coding: utf-8 -*-
"""
Легкі CPython-моки для clr / System.Drawing / SpaceClaim Modeler API,
що дозволяють тестувати всі 3D-будівельники та 2D-прев'ю sp_lib без запуску SpaceClaim.
"""

import sys
import types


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
    IsClosed = True

    def __init__(self, kind="body"):
        self.kind = kind
        self.ops = []

    def Copy(self):
        b = _FakeBody(self.kind)
        b.ops = list(self.ops)
        return b

    def Unite(self, others):
        self.ops.append(("unite", len(others)))

    def Subtract(self, others):
        self.ops.append(("subtract", len(others)))

    def Transform(self, mat):
        self.ops.append(("transform", mat))

    @staticmethod
    def ExtrudeProfile(prof, h):
        return _FakeBody("extrude")

    @staticmethod
    def CreatePlanarBody(plane, segs):
        return _FakeBody("planar")

    @staticmethod
    def LoftProfiles(profs, periodic, ruled):
        return _FakeBody("loft")


class _FakeDesignBody(object):
    def __init__(self, name, shape):
        self.Name = name
        self.Shape = shape
        self.Faces = _FakeList([types.SimpleNamespace(Shape=types.SimpleNamespace(Geometry=types.SimpleNamespace(Radius=0.01)))])

    @staticmethod
    def Create(root, name, shape):
        db = _FakeDesignBody(name, shape)
        root.Bodies.append(db)
        return db


class _FakeRoot(object):
    def __init__(self):
        self.Bodies = _FakeList()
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
    d2d_mod.HatchStyle = type("HS", (), {"BackwardDiagonal": 1})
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

    class _RevolveFaces(object):
        @staticmethod
        def Execute(sel, axis, ang, opts):
            db = _FakeDesignBody("_rev", _FakeBody("revolve"))
            root.Bodies.append(db)
            return _RevRes(db)

    class _Loft(object):
        @staticmethod
        def Create(sel, guides, opts):
            db = _FakeDesignBody("_loft", _FakeBody("loft"))
            root.Bodies.append(db)
            return _RevRes(db)

    sc_globals = {
        "Point": type("Pt", (), {"Create": staticmethod(lambda x, y, z: (x, y, z))}),
        "Direction": type("Dir", (), {"Create": staticmethod(lambda x, y, z: (x, y, z))}),
        "Frame": type("Frm", (), {"Create": staticmethod(lambda o, x, y: (o, x, y))}),
        "Plane": type("Pln", (), {"Create": staticmethod(lambda f: f)}),
        "Line": type("Ln", (), {"Create": staticmethod(lambda o, d: (o, d))}),
        "Circle": type("Cir", (), {"Create": staticmethod(lambda f, r: (f, r))}),
        "Arc": type("Arc", (), {"Create": staticmethod(lambda *a: a)}),
        "Interval": type("Intv", (), {"Create": staticmethod(lambda a, b: (a, b))}),
        "CurveSegment": type("CS", (), {
            "Create": staticmethod(lambda *a: ("seg", a)),
            "CreateArc": staticmethod(lambda *a: ("arc", a)),
        }),
        "ITrimmedCurve": object,
        "Profile": lambda pln, segs: (pln, segs),
        "Body": _FakeBody,
        "Matrix": type("Mat", (), {"CreateTranslation": staticmethod(lambda v: ("tr", v))}),
        "Vector": type("Vec", (), {"Create": staticmethod(lambda x, y, z: (x, y, z))}),
        "GetRootPart": lambda: root,
        "DesignBody": _FakeDesignBody,
        "IDesignBody": object,
        "IDesignFace": object,
        "RevolveFaceOptions": lambda: types.SimpleNamespace(ExtrudeType=None),
        "ExtrudeType": type("ET", (), {"ForceIndependent": 1}),
        "RevolveFaces": _RevolveFaces,
        "Loft": _Loft,
        "LoftOptions": lambda: types.SimpleNamespace(IsRuled=True, GeometryCommandOptions=None),
        "GeometryCommandOptions": lambda: types.SimpleNamespace(ExtrudeType=None),
        "FaceSelection": type("FS", (), {"Create": staticmethod(lambda x: x)}),
        "BodySelection": type("BS", (), {"Create": staticmethod(lambda x: x)}),
        "Delete": type("Del", (), {"Execute": staticmethod(lambda sel: None)}),
        "SplitFace": type("SF", (), {"ByCutter": staticmethod(lambda f, c, *a: None)}),
    }
    builders_mod.List = _FakeList
    builders_mod.ICollection = type("ICol", (), {"__class_getitem__": classmethod(lambda cls, item: list)})
    builders_mod.bind_sc_api(sc_globals)
    return root
