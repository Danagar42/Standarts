#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
Скрипт деплою релізу StandardParts_SC на мережеву папку Y:\ з попередньою
перевіркою узгодженості версій, перегенерацією даних (build_data.py) та тестами.
"""

import argparse
import ast
import os
import shutil
import subprocess
import sys

DEFAULT_TARGET_DIR = r"Y:\Exchange\Демиденко\База\Скрипти\Стандартні вироби"

ROOT_FILES = (
    "spaceclaim_standard_parts_generator.py",
    "build_data.py",
    "README.md",
    "CHANGELOG.md",
)

EXTRA_FILES = (
    (os.path.join("docs", "StandardParts_SC_Presentation.html"), "StandardParts_SC_Presentation.html"),
)

DIR_SPECS = (
    ("sp_lib", (".py",)),
    ("data_builders", (".py",)),
    ("data", (".json", ".csv")),
    ("icon", (".png", ".ico", ".svg")),
)


def _extract_str_assign(file_path, var_name):
    with open(file_path, "r", encoding="utf-8-sig") as f:
        tree = ast.parse(f.read(), filename=file_path)

    def _iter_top_stmts(stmts):
        for node in stmts:
            yield node
            if isinstance(node, ast.Try):
                for sub in node.body:
                    yield sub

    for node in _iter_top_stmts(tree.body):
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == var_name:
                    val = ast.literal_eval(node.value)
                    if isinstance(val, str):
                        return val
    raise RuntimeError("Не знайдено строкову константу {0} у {1}".format(var_name, file_path))


def verify_versions(repo_root):
    """Перевіряє, що версія у лаунчері, sp_lib/__init__.py та sp_lib/core.py ідентична."""
    launcher_ver = _extract_str_assign(
        os.path.join(repo_root, "spaceclaim_standard_parts_generator.py"), "LAUNCHER_VERSION"
    )
    init_ver = _extract_str_assign(
        os.path.join(repo_root, "sp_lib", "__init__.py"), "__version__"
    )
    core_ver = _extract_str_assign(
        os.path.join(repo_root, "sp_lib", "core.py"), "APP_VERSION"
    )
    if not (launcher_ver == init_ver == core_ver):
        raise RuntimeError(
            "Невідповідність версій: launcher={0}, __init__={1}, core={2}".format(
                launcher_ver, init_ver, core_ver
            )
        )
    return launcher_ver


def _bytes_equal(path_a, path_b):
    if not (os.path.isfile(path_a) and os.path.isfile(path_b)):
        return False
    if os.path.getsize(path_a) != os.path.getsize(path_b):
        return False
    with open(path_a, "rb") as fa, open(path_b, "rb") as fb:
        return fa.read() == fb.read()


def sync_single_file(src_file, dst_file, dry_run=False):
    """Копіює один файл лише за умови зміни вмісту. Повертає (copied, unchanged)."""
    if not os.path.isfile(src_file):
        raise FileNotFoundError("Відсутній файл релізу: " + src_file)
    if _bytes_equal(src_file, dst_file):
        return (0, 1)
    if not dry_run:
        os.makedirs(os.path.dirname(dst_file), exist_ok=True)
        shutil.copy2(src_file, dst_file)
    return (1, 0)


def sync_tree(src_dir, dst_dir, allowed_exts=None, dry_run=False, defer_root_files=()):
    """Дзеркалює папку src_dir -> dst_dir з побайтовим порівнянням та очищенням застарілих файлів."""
    stats = {"copied": 0, "unchanged": 0, "deleted": 0}
    if not os.path.isdir(src_dir):
        return stats

    defer_set = set(os.path.normcase(name) for name in (defer_root_files or ()))
    deferred_pairs = []
    expected_rel = set()
    for root_p, dirnames, filenames in os.walk(src_dir):
        dirnames[:] = [d for d in dirnames if d != "__pycache__" and not d.startswith(".")]
        for fn in filenames:
            if allowed_exts is not None and not fn.lower().endswith(allowed_exts):
                continue
            src_fp = os.path.join(root_p, fn)
            rel_p = os.path.relpath(src_fp, src_dir)
            rel_norm = os.path.normcase(rel_p)
            expected_rel.add(rel_norm)
            dst_fp = os.path.join(dst_dir, rel_p)
            if rel_norm in defer_set:
                deferred_pairs.append((src_fp, dst_fp))
                continue
            c, u = sync_single_file(src_fp, dst_fp, dry_run=dry_run)
            stats["copied"] += c
            stats["unchanged"] += u

    if os.path.isdir(dst_dir):
        for root_p, dirnames, filenames in os.walk(dst_dir):
            dirnames[:] = [d for d in dirnames if d != "__pycache__" and not d.startswith(".")]
            for fn in filenames:
                fn_low = fn.lower()
                if fn_low in ("thumbs.db", "desktop.ini"):
                    continue
                if allowed_exts is not None and not fn_low.endswith(allowed_exts):
                    continue
                dst_fp = os.path.join(root_p, fn)
                rel_p = os.path.normcase(os.path.relpath(dst_fp, dst_dir))
                if rel_p not in expected_rel:
                    if not dry_run:
                        os.remove(dst_fp)
                    stats["deleted"] += 1

    # Маркерні файли (__init__.py, catalog.json) копіюємо строго останніми після всіх даних і очищення
    for src_fp, dst_fp in deferred_pairs:
        c, u = sync_single_file(src_fp, dst_fp, dry_run=dry_run)
        stats["copied"] += c
        stats["unchanged"] += u

    return stats


def _run_step(cmd, cwd, title):
    print("[DEPLOY] {0}...".format(title))
    res = subprocess.run(cmd, cwd=cwd)
    if res.returncode != 0:
        raise RuntimeError("Крок '{0}' завершився з кодом {1}".format(title, res.returncode))


def deploy_release(repo_root, target_dir, dry_run=False, skip_build=False, skip_tests=False, create_target=False):
    """Виконує перевірки та деплой релізу у target_dir."""
    repo_root = os.path.abspath(repo_root)
    version = verify_versions(repo_root)
    print("[DEPLOY] Версія релізу: v{0}".format(version))

    if not skip_build:
        _run_step([sys.executable, "build_data.py"], repo_root, "Генерація даних (build_data.py)")
    if not skip_tests:
        _run_step([sys.executable, "-m", "unittest", "discover", "-s", "tests"], repo_root, "Прогін тестів")

    if not os.path.isdir(target_dir):
        if create_target:
            if not dry_run:
                os.makedirs(target_dir, exist_ok=True)
        else:
            raise FileNotFoundError(
                "Цільова папка недоступна: {0} (передайте --create-target для створення)".format(target_dir)
            )

    totals = {"copied": 0, "unchanged": 0, "deleted": 0}
    # 1. Спочатку копіюємо директорії з корисними даними та модулями (з відкладеними маркерами __init__.py / catalog.json)
    defer_map = {
        "sp_lib": ("__init__.py",),
        "data": ("catalog.json",),
    }
    for rel_dir, exts in DIR_SPECS:
        src_sub = os.path.join(repo_root, rel_dir)
        if not os.path.isdir(src_sub):
            continue
        sub_stats = sync_tree(
            src_sub,
            os.path.join(target_dir, rel_dir),
            allowed_exts=exts,
            dry_run=dry_run,
            defer_root_files=defer_map.get(rel_dir, ()),
        )
        for k in totals:
            totals[k] += sub_stats[k]

    for src_rel, dst_rel in EXTRA_FILES:
        c, u = sync_single_file(
            os.path.join(repo_root, src_rel),
            os.path.join(target_dir, dst_rel),
            dry_run=dry_run,
        )
        totals["copied"] += c
        totals["unchanged"] += u

    # 2. Кореневі файли (включно з лаунчером із новим LAUNCHER_VERSION) публікуємо останніми
    for fname in ROOT_FILES:
        c, u = sync_single_file(
            os.path.join(repo_root, fname),
            os.path.join(target_dir, fname),
            dry_run=dry_run,
        )
        totals["copied"] += c
        totals["unchanged"] += u

    mode_lbl = "DRY-RUN" if dry_run else "DEPLOY"
    print(
        "[{0}] v{1} -> {2} | скопійовано: {3}, без змін: {4}, видалено: {5}".format(
            mode_lbl, version, target_dir, totals["copied"], totals["unchanged"], totals["deleted"]
        )
    )
    return {
        "version": version,
        "target_dir": target_dir,
        "dry_run": bool(dry_run),
        "copied": totals["copied"],
        "unchanged": totals["unchanged"],
        "deleted": totals["deleted"],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Деплой StandardParts_SC на мережеву папку")
    parser.add_argument("--target", default=DEFAULT_TARGET_DIR, help="Цільова папка деплою")
    parser.add_argument("--dry-run", action="store_true", help="Показати зміни без запису у цільову папку")
    parser.add_argument("--skip-build", action="store_true", help="Пропустити запуск build_data.py")
    parser.add_argument("--skip-tests", action="store_true", help="Пропустити запуск тестів")
    parser.add_argument("--create-target", action="store_true", help="Створити цільову папку, якщо її не існує")
    args = parser.parse_args(argv)

    repo_root = os.path.dirname(os.path.abspath(__file__))
    try:
        deploy_release(
            repo_root=repo_root,
            target_dir=args.target,
            dry_run=args.dry_run,
            skip_build=args.skip_build,
            skip_tests=args.skip_tests,
            create_target=args.create_target,
        )
    except Exception as ex:
        print("[ERROR] " + str(ex), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
