"""Reads and checks latest.json and dataset-v1.json before anything on the map is touched.

status.json only says how current the data is, so a problem with it never stops a command.

The format is described in docs/dataset-format.md. Unknown fields are ignored.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import dataclass, replace
from typing import Any

from qfaults.rustgis import Pending, RustGIS, fetch_start, fetch_text

FORMAT = 1
DATASET_FILE = f"dataset-v{FORMAT}.json"
LATEST_FILE = "latest.json"
STATUS_FILE = "status.json"
STALE_AFTER = dt.timedelta(days=183)  # about 6 months
PARQUET_MAGIC = b"PAR1"
FOLDER_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")  # a plain name, not a path


@dataclass(frozen=True)
class DataLayer:
    key: str
    file: str
    uid_prefix: str
    features: int
    classed_by: dict[str, str]  # {"field": ...} or {"expression": ...}
    classes: list[dict]


@dataclass(frozen=True)
class Currency:
    """How the published data compares with USGS, in words for the user."""

    text: str = "How current the data is isn't known."
    warn: bool = False


@dataclass(frozen=True)
class Dataset:
    base_url: str
    version: str
    layers: tuple[DataLayer, ...]  # bottom first
    currency: Currency = Currency()

    def url(self, file: str) -> str:
        return f"{self.base_url}/{file}"


def _get(data: Any, key: str, kind: type) -> Any:
    value = data.get(key) if isinstance(data, dict) else None
    if not isinstance(value, kind) or isinstance(value, bool) != (kind is bool):
        raise ValueError(f"dataset file: '{key}' is missing or not a {kind.__name__}")
    return value


def _file_name(data: dict) -> str:
    name = _get(data, "file", str)
    if "/" in name or "\\" in name or not name.endswith(".parquet"):
        raise ValueError(f"dataset file: '{name}' is not a .parquet file name")
    return name


def _count(data: dict) -> int:
    count = _get(data, "features", int)
    if count < 1:
        raise ValueError("dataset file: a layer has no features")
    return count


def _layer(data: Any) -> DataLayer:
    symbology = _get(data, "symbology", dict)
    classed_by = {key: symbology[key] for key in ("field", "expression") if key in symbology}
    if len(classed_by) != 1:
        raise ValueError("dataset file: symbology needs a field or an expression")
    classes = _get(symbology, "classes", list)
    for entry in classes:
        _get(entry, "value", str)
        _get(entry, "color", str)
    return DataLayer(
        key=_get(data, "key", str),
        file=_file_name(data),
        uid_prefix=_get(data, "uid_prefix", str),
        features=_count(data),
        classed_by=classed_by,
        classes=classes,
    )


def parse_dataset(text: str, *, base_url: str) -> Dataset:
    data = json.loads(text)
    if _get(data, "format", int) != FORMAT:
        raise ValueError("This data needs a newer version of the plugin: please update it.")
    layers = tuple(_layer(entry) for entry in _get(data, "layers", list))
    if len({layer.key for layer in layers}) != len(layers):
        raise ValueError("dataset file: a layer is listed twice")
    return Dataset(base_url=base_url, version=_get(data, "data_version", str), layers=layers)


def parse_latest(text: str) -> tuple[str, str | None]:
    """The published version's folder and content hash."""
    data = json.loads(text)
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError("This data needs a newer version of the plugin: please update it.")
    folder = data.get("folder")
    if not isinstance(folder, str) or not FOLDER_NAME.fullmatch(folder):
        raise ValueError(f"{LATEST_FILE}: 'folder' is missing or not a folder name")
    return folder, data.get("content_hash")


def parse_status(text: str, *, content_hash: str | None, today: dt.date) -> Currency:
    """Compare what USGS had at the last check with what is published."""
    try:
        data = json.loads(text)
        checked = dt.date.fromisoformat(data["last_checked"])
        usgs_hash = data["usgs_hash"]
    except (ValueError, TypeError, KeyError):
        return Currency()
    if not content_hash or not isinstance(usgs_hash, str):
        return Currency()
    current = usgs_hash == content_hash
    stale = today - checked > STALE_AFTER
    if current:
        words = f"The data matches USGS as of {checked}."
    else:
        words = (
            f"As of {checked}, USGS has newer data that isn't published yet: "
            "you have the latest published copy."
        )
    if stale:
        words += " That check is over 6 months old: the weekly check may have stopped."
    return Currency(text=words, warn=stale)


def _currency(gis: RustGIS, *, base_url: str, content_hash: str | None) -> Currency:
    try:
        text = fetch_text(gis, f"{base_url}/{STATUS_FILE}")
    except Pending:
        raise
    except Exception:  # noqa: BLE001 - not knowing how current the data is must not stop a command
        return Currency()
    return parse_status(text, content_hash=content_hash, today=dt.date.today())


def load_dataset(gis: RustGIS, *, base_url: str) -> Dataset:
    """Read the current version's dataset file and check that every file it names is there."""
    folder, content_hash = parse_latest(fetch_text(gis, f"{base_url}/{LATEST_FILE}"))
    url = f"{base_url}/{folder}"
    dataset = parse_dataset(fetch_text(gis, f"{url}/{DATASET_FILE}"), base_url=url)
    for layer in dataset.layers:
        if fetch_start(gis, dataset.url(layer.file), length=len(PARQUET_MAGIC)) != PARQUET_MAGIC:
            raise ValueError(f"{layer.file} is not a GeoParquet file")
    currency = _currency(gis, base_url=base_url, content_hash=content_hash)
    return replace(dataset, currency=currency)
