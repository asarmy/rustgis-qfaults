"""Writes GeoParquet and dataset-v1.json from a downloaded copy of the sources.

The format of dataset-v1.json is described in docs/dataset-format.md.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

import geopandas as gpd
import pandas as pd

from pipeline import layer_style
from pipeline.sources import DROPPED_FIELDS, LAYERS, SourceLayer
from pipeline.symbols import Symbol, match_classes, read_symbols
from pipeline.validate import sha256

FORMAT = 1
DATASET_FILE = f"dataset-v{FORMAT}.json"


def load_layer(*, layer: SourceLayer, raw_dir: Path) -> gpd.GeoDataFrame:
    """Read one downloaded layer and add `uid`, unique across layers."""
    frame = gpd.read_file(raw_dir / f"{layer.key}.geojson").set_crs(4326, allow_override=True)
    needed = {"OBJECTID", *layer.class_fields}
    missing = sorted(needed - set(frame.columns))
    if missing:
        raise ValueError(f"{layer.key}: USGS fields are missing: {missing}")
    frame = frame.drop(columns=list(DROPPED_FIELDS), errors="ignore")
    frame.insert(0, "uid", [f"{layer.service_id}:{int(i)}" for i in frame["OBJECTID"]])
    if "last_review" in frame:
        frame["last_review"] = pd.to_datetime(frame["last_review"], unit="ms")
    return frame


def class_values(*, layer: SourceLayer, frame: gpd.GeoDataFrame) -> set[str]:
    rows = frame[list(layer.class_fields)].itertuples(index=False)
    return {",".join(str(value) for value in row) for row in rows}


def write_geoparquet(*, frame: gpd.GeoDataFrame, path: Path) -> None:
    """GeoParquet 1.1, spatially sorted so RustGIS can read one area of a large file."""
    order = frame.geometry.hilbert_distance().sort_values(kind="stable").index
    frame.loc[order].to_parquet(
        path,
        index=False,
        schema_version="1.1.0",
        write_covering_bbox=True,
        compression="zstd",
        row_group_size=8000,
    )


def describe_dataset(*, symbols: dict[str, dict[str, Symbol]], version: str) -> dict:
    """The contents of dataset-v1.json: everything the plugin needs to add the data."""
    layers = [
        {
            "key": layer.key,
            "file": f"{layer.key}.parquet",
            "uid_prefix": f"{layer.service_id}:",
            "symbology": layer_style.symbology(layer=layer, symbols=symbols[layer.key]),
        }
        for layer in LAYERS
    ]
    return {"format": FORMAT, "data_version": version, "layers": layers}  # bottom first


def build(
    *,
    raw_dir: Path,
    out_dir: Path,
    version: str,
    check: Callable[[Path], None] | None = None,
) -> Path:
    """Build one data version into `out_dir`, which must not hold anything yet.

    The files appear there only once all of them are complete and `check`, given the folder
    they are built in, has not raised.
    """
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"{out_dir} is not empty: choose a new folder")
    symbols = read_symbols(json.loads((raw_dir / "webmap.json").read_text()))
    frames = {}
    for layer in LAYERS:
        frame = load_layer(layer=layer, raw_dir=raw_dir)
        values = class_values(layer=layer, frame=frame)
        symbols[layer.key] = match_classes(layer=layer, symbols=symbols[layer.key], values=values)
        frames[layer.key] = frame.assign(data_version=version)
    dataset = describe_dataset(symbols=symbols, version=version)

    out_dir.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".building-", dir=out_dir.parent))
    try:
        for entry in dataset["layers"]:
            frame, path = frames[entry["key"]], work / entry["file"]
            write_geoparquet(frame=frame, path=path)
            entry |= {"features": len(frame), "sha256": sha256(path)}
        (work / DATASET_FILE).write_text(json.dumps(dataset, indent=1) + "\n")
        work.chmod(0o755)  # mkdtemp makes it private
        if check:
            check(work)
        work.replace(out_dir)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out_dir
