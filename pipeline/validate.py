"""Checks a built data version, read back from disk, against the download it came from.

Nothing is published unless every check passes. The expected values are taken from the
downloaded JSON itself, not from the frames the build wrote, so a fault in the build shows up.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import shapely

from pipeline.sources import DROPPED_FIELDS, LAYERS, SourceLayer

ADDED_COLUMNS = {"uid", "data_version", "geometry", "bbox"}
# GeoJSON type ids as shapely numbers them.
LINES = (1, 5)
POLYGONS = (3, 6)
GEOMETRY_TYPES = {"areas": POLYGONS, "offshore": LINES, "faults": LINES}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _same(expected: object, actual: object) -> bool:
    """Equal values, allowing for the types a column gives them."""
    if expected is None:
        return actual is None or (isinstance(actual, float) and math.isnan(actual))
    if isinstance(actual, dt.datetime):
        moment = (
            dt.datetime.fromtimestamp(expected / 1000, tz=dt.UTC)
            if isinstance(expected, int | float)
            else dt.datetime.fromisoformat(expected)
        )
        return actual.replace(tzinfo=None) == moment.replace(tzinfo=None)
    return expected == actual


def _check_geometry(*, layer: SourceLayer, expected: list[dict], actual: list[bytes]) -> None:
    if any(value is None for value in actual):
        raise ValueError(f"{layer.key}: a feature has no geometry")
    built = shapely.from_wkb(np.array(actual, dtype=object))
    downloaded = shapely.from_geojson(np.array([json.dumps(g) for g in expected], dtype=object))
    if shapely.is_empty(built).any():
        raise ValueError(f"{layer.key}: a geometry is empty")
    if not np.isin(shapely.get_type_id(built), GEOMETRY_TYPES[layer.key]).all():
        raise ValueError(f"{layer.key}: a geometry is of the wrong type")
    west, south, east, north = shapely.total_bounds(built)
    if west < -180 or east > 180 or south < -90 or north > 90:
        raise ValueError(f"{layer.key}: a coordinate is not a longitude/latitude")
    if not shapely.equals_exact(built, downloaded, tolerance=0).all():
        raise ValueError(f"{layer.key}: a geometry differs from the download")


def _check_layer(
    *, layer: SourceLayer, entry: dict, folder: Path, raw_dir: Path, count: int, version: str
) -> list[str]:
    """Check one layer's file; return its uids."""
    path = folder / entry["file"]
    if sha256(path) != entry["sha256"]:
        raise ValueError(f"{layer.key}: the file doesn't match its checksum")

    features = json.loads((raw_dir / f"{layer.key}.geojson").read_text())["features"]
    rows = pq.read_table(path).to_pylist()
    if not len(rows) == len(features) == count == entry["features"] or count == 0:
        raise ValueError(
            f"{layer.key}: USGS reports {count} features, downloaded {len(features)}, "
            f"built {len(rows)}"
        )

    downloaded = {f"{layer.service_id}:{f['properties']['OBJECTID']}": f for f in features}
    built = {row["uid"]: row for row in rows}
    if len(built) != len(rows) or built.keys() != downloaded.keys():
        raise ValueError(f"{layer.key}: the uids are not unique or not those downloaded")

    fields = set(features[0]["properties"]) - set(DROPPED_FIELDS)
    if set(rows[0]) - ADDED_COLUMNS != fields:
        raise ValueError(f"{layer.key}: the fields differ from the download")
    for uid, row in built.items():
        properties = downloaded[uid]["properties"]
        if row["data_version"] != version:
            raise ValueError(f"{layer.key}: {uid} has the wrong data version")
        for name in fields:
            if not _same(properties.get(name), row[name]):
                raise ValueError(
                    f"{layer.key}: {uid} field '{name}' is {row[name]!r}, "
                    f"downloaded {properties.get(name)!r}"
                )

    styled = {item["value"] for item in entry["symbology"]["classes"]}
    for properties in (feature["properties"] for feature in features):
        value = ",".join(str(properties[name]) for name in layer.class_fields)
        if value not in styled and value not in layer.not_drawn:
            raise ValueError(f"{layer.key}: no style for '{value}'")

    _check_geometry(
        layer=layer,
        expected=[downloaded[uid]["geometry"] for uid in built],
        actual=[row["geometry"] for row in built.values()],
    )
    return list(built)


def validate(*, folder: Path, raw_dir: Path, counts: dict[str, int], version: str) -> None:
    """Raise if the data version in `folder` is not a complete, faithful copy."""
    dataset = json.loads((folder / "dataset-v1.json").read_text())
    entries = {entry["key"]: entry for entry in dataset["layers"]}
    if dataset["data_version"] != version or set(entries) != {layer.key for layer in LAYERS}:
        raise ValueError("dataset-v1.json doesn't describe this version's three layers")
    uids: list[str] = []
    for layer in LAYERS:
        uids += _check_layer(
            layer=layer,
            entry=entries[layer.key],
            folder=folder,
            raw_dir=raw_dir,
            count=counts[layer.key],
            version=version,
        )
    if len(uids) != len(set(uids)):
        raise ValueError("a uid is used by two layers")
