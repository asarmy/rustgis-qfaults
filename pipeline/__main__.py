"""Download the USGS fault data and build the files the plugin reads.

Use this when
-------------
You want to bring `data/` up to date with USGS (`update-data`), or to build from a saved
download (`download`, then `build`).

Gotchas
-------
Only files on this computer are written: nothing is committed or pushed. `update-data` leaves
`data/` untouched if the download, build or any check fails, including a layer losing more than
10% of its features (`--allow-shrink` accepts that). `build` refuses a folder that
already has files in it.

Usage
-----
    pixi run pipeline update-data [--data-dir DIR] [--allow-shrink]
    pixi run pipeline download [--raw-dir DIR]
    pixi run pipeline build --version NAME [--raw-dir DIR] [--out-dir DIR]

Examples
--------
    pixi run pipeline update-data
    pixi run pipeline build --version test --raw-dir tests/fixtures
"""

from __future__ import annotations

import argparse
import datetime as dt
import tempfile
from pathlib import Path

from pipeline.build import build
from pipeline.download import download_all
from pipeline.update import update

RAW_DIR = Path("build/raw")
DATA_DIR = Path("data")


def main(
    *,
    command: str,
    raw_dir: Path = RAW_DIR,
    out_dir: Path | None = None,
    data_dir: Path = DATA_DIR,
    version: str = "",
    allow_shrink: bool = False,
) -> str:
    """Run one command and return what to tell the user."""
    if command == "update-data":
        with tempfile.TemporaryDirectory() as temporary:
            counts = download_all(Path(temporary))
            return update(
                raw_dir=Path(temporary),
                counts=counts,
                data_dir=data_dir,
                today=dt.date.today(),
                allow_shrink=allow_shrink,
            )
    if command == "download":
        download_all(raw_dir)
        return str(raw_dir)
    if command != "build":
        raise ValueError(f"unknown command {command}")
    if not version:
        raise ValueError("build needs a version")
    return str(build(raw_dir=raw_dir, out_dir=out_dir or Path("build") / version, version=version))


def cli(argv: list[str] | None = None) -> None:
    """Parse command-line arguments and run `main()`."""
    parser = argparse.ArgumentParser(prog="pipeline", description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=["update-data", "download", "build"])
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--version", default="")
    parser.add_argument(
        "--allow-shrink", action="store_true", help="accept a layer that lost over 10%%"
    )
    args = parser.parse_args(argv)
    if args.command == "build" and not args.version:
        parser.error("build needs --version")
    print(main(**vars(args)))


if __name__ == "__main__":
    cli()
