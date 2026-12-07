# Python Script, API Version = V252
# -*- coding: utf-8 -*-
"""
Headless-прогін реальної 3D-геометрії у Ansys SpaceClaim 2025 R2 (API V252).
Запуск:
  "C:\Program Files\ANSYS Inc\v252\scdm\SpaceClaim.exe" /RunScript="tests\sc_headless_smoke.py" /Headless=True /ExitAfterScript=True /Splash=False
"""

import os
import sys
import traceback
import System
import StringIO


def _resolve_repo_root():
    env_root = os.environ.get("SP_REPO_ROOT")
    if env_root and System.IO.Directory.Exists(System.IO.Path.Combine(env_root, u"sp_lib")):
        return env_root
    try:
        fp = __file__
        if isinstance(fp, str):
            try:
                fp = fp.decode("utf-8")
            except Exception:
                fp = fp.decode("mbcs", "replace")
        cand = os.path.dirname(os.path.dirname(os.path.abspath(fp)))
        if System.IO.Directory.Exists(System.IO.Path.Combine(cand, u"sp_lib")):
            return cand
    except Exception:
        pass
    return u"D:\\Розробка\\StandartsBase"


def main():
    repo_root = _resolve_repo_root()
    out_path = os.path.join(repo_root, u"!temp", u"sc_headless_smoke_out.txt")
    out_dir = os.path.dirname(out_path)
    if not System.IO.Directory.Exists(out_dir):
        System.IO.Directory.CreateDirectory(out_dir)

    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)

    from sp_lib import data, builders, builders_extra, builders_npp, assembly
    builders.bind_sc_api(globals())

    dm = data.DataManager(repo_root)
    if not dm.is_loaded:
        raise RuntimeError("DataManager failed to load: " + str(dm.status_message))

    lf = builders.LocalFrame.world()
    failures = []
    passed = 0

    def _run_case(name, fn):
        nonlocal_box = [0]
        buf = StringIO.StringIO()
        old_out = sys.stdout
        sys.stdout = buf
        try:
            res = fn()
            nonlocal_box[0] = res
        except Exception as ex:
            failures.append("FAIL [{0}]: {1}\n{2}".format(name, ex, traceback.format_exc()))
            return
        finally:
            sys.stdout = old_out
        out_txt = buf.getvalue()
        if "[WARN]" in out_txt or "disjoint" in out_txt.lower():
            failures.append("WARN [{0}]: {1}".format(name, out_txt.strip()))
            return
        return nonlocal_box[0]

    def _std_row(std_id, idx=0):
        for cat in dm.catalog.get("categories", []):
            for st in cat.get("standards", []):
                if st.get("id") == std_id:
                    rows, err = dm.load_standard_rows(st)
                    if err or not rows:
                        raise RuntimeError("No rows for " + std_id)
                    return st, rows[min(idx, len(rows) - 1)]
        raise RuntimeError("Standard not found: " + std_id)

    # 1. Hex bolt + Bolt Pretension NS
    def _case_bolt():
        st, row = _std_row("gost-7798-70", 4)
        opts = {"length": 80.0, "lod": "FEA", "use_d_eff": False}
        built = builders.BUILDER_REGISTRY["hex_bolt"](lf, row, opts)
        pt = builders.build_standalone_pretension_spec("hex_bolt", lf, row, opts, built)
        dbs = builders.CAEHelper.commit_bodies(u"Smoke_Bolt", built, create_component=True, pretension_spec=pt)
        assert len(dbs) == 1
        return len(dbs)

    if _run_case("hex_bolt+pretension", _case_bolt) is not None:
        passed += 1

    # 2. Flange joint + Bolt Pretension NS
    def _case_fj():
        st, row = _std_row("gost-12820-80", 0)
        fj = assembly.build_flange_joint(lf, dm, row, {"lod": "FEA", "face_1": u"1"})
        dbs = builders.CAEHelper.commit_assembly(
            u"Smoke_FlangeJoint", fj["main_items"], fj["fastener_items"], pretension_spec=fj["pretension_spec"]
        )
        assert len(dbs) >= 5
        return len(dbs)

    if _run_case("flange_joint+pretension", _case_fj) is not None:
        passed += 1

    # 3. Fastener circle + Bolt Pretension NS
    def _case_fkit():
        fc = assembly.build_fastener_circle(lf, dm, {
            "rod_id": u"stud-9066", "nw_id": u"nw-gost-5915", "size": u"M20",
            "d1_circle": 200.0, "n_count": 6, "clamp_h": 40.0, "length": 110.0, "lod": "FEA",
        })
        dbs = builders.CAEHelper.commit_bodies(u"Smoke_FastenerCircle", fc["items"], create_component=True, pretension_spec=fc["pretension_spec"])
        assert len(dbs) >= 6
        return len(dbs)

    if _run_case("fastener_circle+pretension", _case_fkit) is not None:
        passed += 1

    # 4. Rolling bearing detailed (analytical spheres + grooves)
    def _case_bearing():
        _, row = _std_row("iso-15-62xx", 5)
        built = builders_extra.build_rolling_bearing(lf, row, {"lod": "FULL", "variant": "detailed"})
        dbs = builders.CAEHelper.commit_bodies(u"Smoke_Bearing", built, create_component=True)
        assert len(dbs) >= 8
        return len(dbs)

    if _run_case("rolling_bearing_detailed", _case_bearing) is not None:
        passed += 1

    # 5. NPP Seismic anchors (HST3, HDA, HIT-RE)
    for sid in ("hilti-hst3", "hilti-hda", "hilti-hit-re500"):
        def _case_anc(s_id=sid):
            _, row = _std_row(s_id, 1)
            opts = {"length": 140.0, "lod": "FEA", "aux_opt1": True}
            built = builders_npp.build_seismic_anchor(lf, row, opts)
            pt = builders.build_standalone_pretension_spec("seismic_anchor", lf, row, opts, built)
            dbs = builders.CAEHelper.commit_bodies(u"Smoke_" + s_id, built, create_component=True, pretension_spec=pt)
            assert len(dbs) >= 3
            return len(dbs)
        if _run_case(sid, _case_anc) is not None:
            passed += 1

    # 6. Anchor plate (gussets + studs, 200x200x14 that previously collided)
    def _case_ap():
        _, row = _std_row("npp-anchor-plates", 1)
        built = builders_npp.build_anchor_plate(lf, row, {"variant": u"4", "aux_opt1": True, "aux_opt2": True, "lod": "FEA"})
        dbs = builders.CAEHelper.commit_bodies(u"Smoke_AnchorPlate", built, create_component=True)
        assert len(dbs) == 1
        return len(dbs)

    if _run_case("npp_anchor_plate_200x200", _case_ap) is not None:
        passed += 1

    # 7. Branch nozzle (saddle cut), Skirt support (D=600 chairs + manhole), Saddle support
    for nm, bfn, sid, ridx, opts in (
        ("branch_nozzle", builders_npp.build_branch_nozzle, "ost-24-125-11", 2, {"aux_opt1": True, "lod": "FEA"}),
        ("skirt_support_D600", builders_npp.build_skirt_support, "ost-26-291-94", 0, {"aux_opt1": True, "aux_opt2": True, "lod": "FEA"}),
        ("saddle_support", builders_extra.build_saddle_support, "ost-26-2091-93", 1, {"aux_opt1": True, "lod": "FEA"}),
    ):
        def _case_other(f=bfn, s_id=sid, ri=ridx, o=opts, tag=nm):
            _, row = _std_row(s_id, ri)
            built = f(lf, row, o)
            dbs = builders.CAEHelper.commit_bodies(u"Smoke_" + tag, built, create_component=True)
            assert len(dbs) >= 1
            return len(dbs)
        if _run_case(nm, _case_other) is not None:
            passed += 1

    win = Window.ActiveWindow if "Window" in globals() else None
    grp_names = [g.Name for g in win.Groups] if (win is not None and hasattr(win, "Groups")) else []

    report = [
        u"PASSED={0}, FAILED={1}".format(passed, len(failures)),
        u"GROUPS_COUNT={0}: {1}".format(len(grp_names), u", ".join(grp_names)),
    ] + failures
    System.IO.File.WriteAllText(out_path, u"\n".join(report), System.Text.Encoding.UTF8)


try:
    main()
except Exception:
    import traceback as _tb
    _err_txt = _tb.format_exc()
    try:
        _fallback = System.IO.Path.Combine(System.IO.Path.GetTempPath(), u"sc_headless_smoke_err.txt")
        System.IO.File.WriteAllText(_fallback, unicode(_err_txt), System.Text.Encoding.UTF8)
    except Exception:
        pass
