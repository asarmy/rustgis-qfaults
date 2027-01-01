"""Downloads the three fault layers and the web map, refusing an incomplete copy."""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

from pipeline.sources import LAYERS, SERVICE, WEBMAP

PAGE_SIZE = 2000


def get_json(url: str, params: dict | None = None, *, tries: int = 4) -> dict:
    """Fetch a JSON document, retrying with a growing wait."""
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=90) as response:
                body = json.load(response)
            if "error" in body:  # ArcGIS reports errors with HTTP 200
                raise OSError(body["error"])
            return body
        except (OSError, ValueError):
            if attempt == tries - 1:
                raise
            time.sleep(2**attempt)
    raise ValueError("tries must be at least 1")


def count_features(layer_id: int) -> int:
    params = {"where": "1=1", "returnCountOnly": "true", "f": "json"}
    return get_json(f"{SERVICE}/{layer_id}/query", params)["count"]


def fetch_features(layer_id: int) -> list[dict]:
    """Every feature of a layer; raises if any are missing or repeated."""
    expected = count_features(layer_id)
    features: list[dict] = []
    while len(features) < expected:
        params = {
            "where": "1=1",
            "outFields": "*",
            "orderByFields": "OBJECTID",
            "resultOffset": len(features),
            "resultRecordCount": PAGE_SIZE,
            "f": "geojson",
        }
        page = get_json(f"{SERVICE}/{layer_id}/query", params)["features"]
        if not page:
            break
        features += page
    ids = {feature["properties"]["OBJECTID"] for feature in features}
    if not len(features) == len(ids) == expected == count_features(layer_id):
        raise ValueError(
            f"layer {layer_id}: got {len(features)} features with {len(ids)} unique ids, "
            f"expected {expected}"
        )
    return features


def download_all(out_dir: Path) -> dict[str, int]:
    """Save each layer as `<key>.geojson` and the web map as `webmap.json`.

    Returns the number of features in each layer, as USGS reports it.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "webmap.json").write_text(json.dumps(get_json(WEBMAP)))
    counts = {}
    for layer in LAYERS:
        metadata_url = f"{SERVICE}/{layer.service_id}"
        before = get_json(metadata_url, {"f": "json"})["editingInfo"]
        features = fetch_features(layer.service_id)
        if get_json(metadata_url, {"f": "json"})["editingInfo"] != before:
            raise ValueError(f"layer {layer.key} was edited during the download: run again")
        collection = {"type": "FeatureCollection", "features": features}
        (out_dir / f"{layer.key}.geojson").write_text(json.dumps(collection))
        print(f"{layer.key}: {len(features)} features")
        counts[layer.key] = count_features(layer.service_id)
    return counts
