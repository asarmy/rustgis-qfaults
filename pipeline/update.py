"""Brings the data folder up to date with a download, changing nothing unless it is complete.

The data folder holds one folder per version, `latest.json`, which names the published one, and
`status.json`, which records the last successful check. Only a new version changes `latest.json`.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from pathlib import Path

from pipeline import layer_style
from pipeline.build import FORMAT, build
from pipeline.sources import DROPPED_FIELDS, LAYERS
from pipeline.symbols import match_classes, read_symbols
from pipeline.validate import validate

LATEST_FILE = "latest.json"
STATUS_FILE = "status.json"
# A layer losing more than this share of its published features is taken to be a fault at USGS.
MAX_LOSS_PERCENT = 10


def content_hash(raw_dir: Path) -> str:
    """A hash of what would be published: the records and styling, not when they were fetched."""
    symbols = read_symbols(json.loads((raw_dir / "webmap.json").read_text()))
    digest = hashlib.sha256(f"format {FORMAT}\n".encode())
    for layer in LAYERS:
        features = json.loads((raw_dir / f"{layer.key}.geojson").read_text())["features"]
        values = {
            ",".join(str(f["properties"][name]) for name in layer.class_fields) for f in features
        }
        matched = match_classes(layer=layer, symbols=symbols[layer.key], values=values)
        style = layer_style.symbology(layer=layer, symbols=matched)
        style["classes"].sort(key=lambda item: item["value"])
        digest.update(json.dumps(style, sort_keys=True).encode())
        for feature in sorted(features, key=lambda f: f["properties"]["OBJECTID"]):
            kept = {k: v for k, v in feature["properties"].items() if k not in DROPPED_FIELDS}
            record = {"properties": kept, "geometry": feature["geometry"]}
            digest.update(json.dumps(record, sort_keys=True).encode() + b"\n")
    return digest.hexdigest()


def read_latest(data_dir: Path) -> dict | None:
    path = data_dir / LATEST_FILE
    return json.loads(path.read_text()) if path.exists() else None


def write_json(path: Path, document: dict) -> None:
    """Replace a JSON file in one step."""
    part = path.with_name(f"{path.name}.part")
    part.write_text(json.dumps(document, indent=1) + "\n")
    os.replace(part, path)


def check_losses(*, counts: dict[str, int], published: Path) -> None:
    """Raise if a layer has lost too many features since the version in `published`."""
    dataset = json.loads((published / "dataset-v1.json").read_text())
    lost = [
        f"{entry['key']} has {counts[entry['key']]} features, published {entry['features']}"
        for entry in dataset["layers"]
        if (entry["features"] - counts[entry["key"]]) * 100 > entry["features"] * MAX_LOSS_PERCENT
    ]
    if lost:
        raise ValueError(
            f"more than {MAX_LOSS_PERCENT}% of a layer is gone: {'; '.join(lost)}. "
            "If USGS really removed them, run again with --allow-shrink."
        )


def update(
    *,
    raw_dir: Path,
    counts: dict[str, int],
    data_dir: Path,
    today: dt.date,
    allow_shrink: bool = False,
) -> str:
    """Publish the download as a new version if its content changed; record the check.

    Nothing is written unless everything succeeds.

    Parameters
    ----------
    raw_dir : Path
        A complete download.
    counts : dict[str, int]
        Features per layer, as USGS reported them.
    data_dir : Path
        Where the versions, `latest.json` and `status.json` are.
    today : datetime.date
        Date of the check.
    allow_shrink : bool
        Accept a layer that lost more than `MAX_LOSS_PERCENT` of its published features.

    Returns
    -------
    str
        What happened, in a sentence.
    """
    fingerprint = content_hash(raw_dir)
    status = {"format": FORMAT, "last_checked": today.isoformat(), "usgs_hash": fingerprint}
    latest = read_latest(data_dir)
    if latest and latest["content_hash"] == fingerprint and (data_dir / latest["folder"]).is_dir():
        write_json(data_dir / STATUS_FILE, status)
        return f"No change since {latest['data_version']}: only the check was recorded."

    if latest and not allow_shrink:
        check_losses(counts=counts, published=data_dir / latest["folder"])

    version = f"{today.isoformat()}-{fingerprint[:8]}"
    folder = data_dir / version

    def check(built: Path) -> None:
        validate(folder=built, raw_dir=raw_dir, counts=counts, version=version)

    if folder.exists():  # never overwritten: use it only if it is still right
        check(folder)
    else:
        build(raw_dir=raw_dir, out_dir=folder, version=version, check=check)
    write_json(
        data_dir / LATEST_FILE,
        {
            "format": FORMAT,
            "data_version": version,
            "folder": version,
            "content_hash": fingerprint,
        },
    )
    write_json(data_dir / STATUS_FILE, status)
    return f"New version {version} in {folder}. Commit and push it to make it public."
