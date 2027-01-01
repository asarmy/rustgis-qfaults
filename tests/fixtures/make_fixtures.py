"""Cut a small, representative test set from a full download.

Use this when
-------------
USGS adds a class or field and the test records need to include it.

Gotchas
-------
Overwrites the records and web map here. Rebuild dataset-v1.json afterwards (see README.md).

Usage
-----
    PYTHONPATH=. pixi run python tests/fixtures/make_fixtures.py RAW_DIR

Examples
--------
    PYTHONPATH=. pixi run python tests/fixtures/make_fixtures.py build/raw
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pipeline.sources import LAYERS, SERVICE_NAME, SourceLayer

HERE = Path(__file__).resolve().parent


def _size(feature: dict) -> int:
    return len(json.dumps(feature["geometry"]))


def smallest_per_class(*, features: list[dict], layer: SourceLayer) -> list[dict]:
    chosen: dict[str, dict] = {}
    for feature in sorted(features, key=_size):
        value = ",".join(str(feature["properties"][name]) for name in layer.class_fields)
        chosen.setdefault(value, feature)
    return list(chosen.values())


def trim_webmap(webmap: dict) -> dict:
    """Only the three fault layers, and of those only their address and renderer."""
    found = []

    def walk(entries: list[dict]) -> None:
        for entry in entries:
            if SERVICE_NAME in entry.get("url", ""):
                drawing = entry["layerDefinition"]["drawingInfo"]
                definition = {"drawingInfo": {"renderer": drawing["renderer"]}}
                found.append({"url": entry["url"], "layerDefinition": definition})
            walk(entry.get("layers", []))

    walk(webmap["operationalLayers"])
    return {"operationalLayers": found}


def main(*, raw_dir: Path, out_dir: Path = HERE) -> Path:
    """Write the fixtures and return their folder."""
    taken: set[int] = set()  # OBJECTIDs already used, so later layers can repeat some
    for layer in LAYERS:
        features = json.loads((raw_dir / f"{layer.key}.geojson").read_text())["features"]
        chosen = smallest_per_class(features=features, layer=layer)
        have = {feature["properties"]["OBJECTID"] for feature in chosen}
        repeats = [f for f in features if f["properties"]["OBJECTID"] in taken - have]
        chosen += sorted(repeats, key=_size)[:3]
        chosen.sort(key=lambda feature: feature["properties"]["OBJECTID"])
        taken |= {feature["properties"]["OBJECTID"] for feature in chosen}
        collection = {"type": "FeatureCollection", "features": chosen}
        (out_dir / f"{layer.key}.geojson").write_text(json.dumps(collection) + "\n")
    webmap = json.loads((raw_dir / "webmap.json").read_text())
    (out_dir / "webmap.json").write_text(json.dumps(trim_webmap(webmap)) + "\n")
    return out_dir


def cli(argv: list[str] | None = None) -> None:
    """Parse command-line arguments and run `main()`."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("raw_dir", type=Path)
    main(raw_dir=parser.parse_args(argv).raw_dir)


if __name__ == "__main__":
    cli()
