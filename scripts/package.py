#!/usr/bin/env python3
"""Checks the plugin as the registry will, and packages it.

    python scripts/package.py                    # check, package into dist/
    python scripts/package.py --tag v0.1.0       # also check the tag matches plugin.json's version
    python scripts/package.py --registry-check   # also run the registry's checks (Python 3.11+)

It writes:

    dist/<id>-<version>.rgplugin  the package: every file in plugin/ (but caches), to attach
                                  to a release
    dist/<id>.json                the registry entry to submit (registry/<id>.json)

Nothing is downloaded unless --registry-check is given. It adds the manifest checks of the
registry's own scripts/build.py, fetched from one reviewed commit of opengeos/rustgis-plugins and
run only if its SHA-256 is the expected one.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import types
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugin"
DIST = ROOT / "dist"
# The registry's checks as reviewed. To move to a newer one, read it, then change both lines.
BUILD_PY = (
    "https://raw.githubusercontent.com/opengeos/rustgis-plugins/"
    "493818b3f4bb561c3e8d2ca22e05a660ef967c68/scripts/build.py"
)
BUILD_PY_SHA256 = "524744f66f05df9dbdde9637229002a4f84672c3f154272e0526fd60846d0d4e"
# A fixed timestamp, so the same files make the same package (and SHA-256).
ZIP_TIME = (2024, 1, 1, 0, 0, 0)
# Left out of the package: caches and editor files.
SKIP = re.compile(r"(^|/)(__pycache__|\.pytest_cache|\.ruff_cache|\.venv|\.DS_Store)(/|$)|\.py[co]$")
MAX_PACKAGE = 64 * 1024 * 1024
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
PYTHON_RE = re.compile(r"^3\.\d+(\.\d+)?$")
PLATFORMS = {"windows", "macos", "linux", "default"}


def registry_checks() -> types.ModuleType:
    """The registry's scripts/build.py, as a module.

    Returns:
        The module.

    Raises:
        OSError: It can't be downloaded.
        ValueError: It isn't the reviewed file, so it wasn't run.
    """
    path = DIST / ".registry-build.py"
    source = path.read_bytes() if path.is_file() else b""
    if hashlib.sha256(source).hexdigest() != BUILD_PY_SHA256:
        with urllib.request.urlopen(BUILD_PY, timeout=30) as r:  # noqa: S310 - a fixed https address
            source = r.read()
        if hashlib.sha256(source).hexdigest() != BUILD_PY_SHA256:
            raise ValueError("the registry's build.py isn't the reviewed file: it was not run")
        DIST.mkdir(exist_ok=True)
        path.write_bytes(source)
    module = types.ModuleType("registry_build")
    module.__file__ = str(path)
    # The bytes just checked are what runs, not whatever the file holds by now.
    exec(compile(source, str(path), "exec"), module.__dict__)  # noqa: S102
    return module


def check_process(manifest: dict, files: set[str]) -> list[str]:
    """What RustGIS needs of a process plugin's manifest and files.

    Args:
        manifest: plugin.json.
        files: The package's file names.

    Returns:
        The problems found.
    """
    problems = []
    if manifest.get("runtime") != "process":
        problems.append('plugin.json needs "runtime": "process"')
    run = manifest.get("run")
    argvs = list(run.values()) if isinstance(run, dict) else [run]
    if isinstance(run, dict) and not set(run) <= PLATFORMS:
        problems.append(f"run's platforms are {sorted(PLATFORMS)}")
    for argv in argvs:
        if not isinstance(argv, list) or not argv or not all(isinstance(a, str) and a for a in argv):
            problems.append('run must be a program and its arguments, ["python", "main.py"]')
            continue
        # The script python runs, or a program in the plugin's folder, must be in the package.
        for a in argv[1:2] if argv[0] in ("python", "python3") else argv[:1]:
            if ("/" in a or a.endswith(".py")) and a not in files:
                problems.append(f"run names {a}, which isn't in plugin/")
    python = manifest.get("python")
    if python is not None:
        if not isinstance(python, dict) or not PYTHON_RE.match(str(python.get("version", ""))):
            problems.append('python must be {"version": "3.12", "requirements": "requirements.txt"}')
        elif python.get("requirements") and python["requirements"] not in files:
            problems.append(f"python.requirements names {python['requirements']}, which isn't in plugin/")
    if not VERSION_RE.match(str(manifest.get("version", ""))):
        problems.append("version must look like 1.0.0")
    return problems


def package(files: list[Path]) -> bytes:
    """A reproducible .rgplugin: the files at the root of a zip archive, in a fixed order.

    Args:
        files: The files in plugin/.

    Returns:
        The package's bytes.
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in files:
            info = zipfile.ZipInfo(f.relative_to(PLUGIN).as_posix(), ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            # Executables stay executable when RustGIS unpacks them.
            info.external_attr = (0o755 if os.access(f, os.X_OK) else 0o644) << 16
            z.writestr(info, f.read_bytes())
    return buf.getvalue()


def main() -> int:
    """Checks and packages the plugin.

    Returns:
        The exit status: 1 when a check failed.
    """
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tag", help="a release tag (v1.2.3) that must match plugin.json's version")
    ap.add_argument("--url", help="where the package will be downloaded from (default: the GitHub release's asset)")
    ap.add_argument("--registry-check", action="store_true", help="also run the registry's checks")
    args = ap.parse_args()

    manifest = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
    plugin_id, version = manifest.get("id", ""), manifest.get("version", "")
    files = sorted(f for f in PLUGIN.rglob("*") if f.is_file() and not SKIP.search(f.relative_to(PLUGIN).as_posix()))
    names = {f.relative_to(PLUGIN).as_posix() for f in files}
    problems = check_process(manifest, names)
    if args.tag and args.tag.removeprefix("v") != version:
        problems.append(f"the tag {args.tag} doesn't match plugin.json's version {version} (tag v{version})")

    try:
        checks = registry_checks() if args.registry_check else None
    except (OSError, ValueError) as e:
        print(f"error: registry checks: {e}", file=sys.stderr)
        return 1
    if checks:
        where = f"{plugin_id} {version}"
        checks.check_manifest(manifest, where)
        for name in ("check_tab", "check_panel"):
            if hasattr(checks, name):
                getattr(checks, name)(manifest, where)
        problems += checks.problems
        checks.problems.clear()
    data = package(files)
    if len(data) > MAX_PACKAGE:
        problems.append(f"the package is {len(data):,} bytes, more than 64 MB")
    if problems:
        for p in problems:
            print(f"error: {p}", file=sys.stderr)
        return 1

    DIST.mkdir(exist_ok=True)
    name = f"{plugin_id}-{version}.rgplugin"
    (DIST / name).write_bytes(data)
    sha = hashlib.sha256(data).hexdigest()
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo and re.match(r"^https://github\.com/[^/]+/[^/]+$", manifest.get("homepage", "")):
        repo = manifest["homepage"].removeprefix("https://github.com/")
    url = args.url or (f"https://github.com/{repo}/releases/download/v{version}/{name}" if repo else f"https://<where you publish it>/{name}")
    entry = {"id": plugin_id, "source": {"url": url, "sha256": sha}, "categories": ["Utilities"]}
    (DIST / f"{plugin_id}.json").write_text(json.dumps(entry, indent=2) + "\n", encoding="utf-8")

    print(f"dist/{name}  {len(data):,} bytes  sha256 {sha}")
    print("  " + ", ".join(sorted(names)))
    print(f"dist/{plugin_id}.json  the registry entry (set its categories before you submit it)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
