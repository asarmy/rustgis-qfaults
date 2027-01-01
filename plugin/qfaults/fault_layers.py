"""The plugin's map layers: their names, adding and styling them, and recognising them again."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from qfaults.dataset import DataLayer, Dataset, load_dataset
from qfaults.rustgis import Pending, RustGIS, is_pending

NAMES = {"areas": "Fault areas", "offshore": "CA offshore faults", "faults": "Faults"}
GROUP = "USGS Quaternary Faults"
UID_FIELDS = {"uid", "data_version"}


@dataclass(frozen=True)
class FoundLayer:
    key: str
    info: dict  # the layer's entry in info.project
    version: str

    @property
    def id(self) -> int:
        return self.info["id"]


def _name(layer: DataLayer) -> str:
    return NAMES.get(layer.key, layer.key)


def project(gis: RustGIS) -> dict:
    return gis.run("info.project", {})


def add_data_layers(gis: RustGIS, dataset: Dataset, *, suffix: str = "") -> dict[str, int]:
    """Add the GeoParquet layers, bottom first; return their ids by key.

    Every download is asked for before any answer is acted on, so that after a failure
    all the layers that did arrive are known and removed.
    """
    answers, errors = {}, []
    for layer in dataset.layers:
        # Each file is downloaded whole and copied into the project: a linked layer is only
        # partly drawn when it is large. Downloading whole also avoids a RustGIS 0.14.0 bug,
        # where raw.githubusercontent.com answers HTTP 416 for a small file.
        params = {"url": dataset.url(layer.file), "name": _name(layer) + suffix, "zoom": False}
        params |= {"whole": True, "stream": False}
        try:
            answers[layer.key] = gis.run("layer.addUrl", params)
        except Exception as error:  # noqa: BLE001 - every download must still be asked for
            errors.append(error)
    if any(is_pending(answer) for answer in answers.values()):
        raise Pending
    ids = {key: answer["layer"] for key, answer in answers.items()}
    wrong = [
        f"{_name(layer)} has {answers[layer.key].get('features')} of {layer.features} features"
        for layer in dataset.layers
        if layer.key in answers and answers[layer.key].get("features") != layer.features
    ]
    if errors or wrong:
        remove_layers(gis, list(ids.values()))
        raise errors[0] if errors else ValueError(f"incomplete download: {'; '.join(wrong)}")
    return ids


def remove_layers(gis: RustGIS, ids: list[int]) -> None:
    """All of them or, if that fails, none."""
    if ids:
        gis.run("layer.remove", {"layer": ids})


def style_layer(gis: RustGIS, *, layer: DataLayer, layer_id: int) -> None:
    gis.run("layer.symbology", {"layer": layer_id, "type": "unique", **layer.classed_by})
    for entry in layer.classes:
        params = {"layer": layer_id, "value": entry["value"], "color": entry["color"]}
        if "outline" in entry:
            params["outline"] = entry["outline"]
        gis.run("layer.classStyle", params)
        if "stroke" in entry:
            strokes = {"layer": layer_id, "value": entry["value"], "strokes": [entry["stroke"]]}
            gis.run("layer.lineStrokes", strokes)


def _records_version(gis: RustGIS, *, layer: DataLayer, info: dict) -> str | None:
    """The layer's `data_version`, or None if its records aren't this plugin's."""
    features = gis.run("host.features", {"layer": info["id"], "limit": 1})["features"]
    if not features:
        return None
    properties = features[0]["properties"]
    if not str(properties.get("uid", "")).startswith(layer.uid_prefix):
        return None
    return properties.get("data_version")


def find_layers(gis: RustGIS, dataset: Dataset) -> list[FoundLayer]:
    """The map's layers that hold this plugin's data, whatever they have been renamed to."""
    found = []
    for info in project(gis)["layers"]:
        fields = {field.rsplit(" (", 1)[0] for field in info.get("fields", [])}
        if not UID_FIELDS <= fields:
            continue
        for layer in dataset.layers:
            if info.get("source") == layer.file:
                version = _records_version(gis, layer=layer, info=info)
                if version:
                    found.append(FoundLayer(key=layer.key, info=info, version=version))
    return found


def attempt(step: Callable[[], object], *, problem: str, problems: list[str]) -> None:
    """Run a cleanup step, noting a failure instead of raising it."""
    try:
        step()
    except Exception as error:  # noqa: BLE001 - later cleanup steps must still run
        problems.append(f"{problem} ({error})")


def remove_added(gis: RustGIS, *, ids: dict[str, int]) -> list[str]:
    """Remove what a failed command added; return what couldn't be removed."""
    problems: list[str] = []
    names = ", ".join(NAMES.get(key, key) for key in ids)
    attempt(
        lambda: remove_layers(gis, list(ids.values())),
        problem=f"the layers just added are still there: {names}",
        problems=problems,
    )
    return problems


def report_failure(gis: RustGIS, text: str, problems: list[str]) -> None:
    if problems:
        text += " Please check: " + "; ".join(problems) + "."
    gis.run("host.notify", {"text": text, "error": True})


def add_faults(gis: RustGIS, *, base_url: str) -> dict:
    """The Add Faults command."""
    dataset = load_dataset(gis, base_url=base_url)
    ids: dict[str, int] = {}
    try:
        # Asked for first: when the command runs again these are the downloads just finished.
        ids = add_data_layers(gis, dataset)
        others = [found for found in find_layers(gis, dataset) if found.id not in ids.values()]
        if others:
            names = ", ".join(found.info["name"] for found in others)
            raise ValueError(f"The faults are already on the map ({names}): use Refresh.")
        for layer in dataset.layers:
            style_layer(gis, layer=layer, layer_id=ids[layer.key])
        gis.run("group.add", {"name": GROUP, "layers": list(ids.values())})
    except Pending:
        raise
    except Exception as error:  # noqa: BLE001 - clean up whatever went wrong
        # Ending normally keeps the cleanup: a failed command is undone, downloads are not.
        problems = remove_added(gis, ids=ids)
        report_failure(gis, f"Faults not added: {error}", problems)
        return {"added": False, "error": str(error)}
    note = {"text": f"Faults added. {dataset.currency.text}", "error": dataset.currency.warn}
    # The faults are in: a message that can't be shown must not undo them.
    attempt(lambda: gis.run("host.notify", note), problem="no message", problems=[])
    return {"added": True, "version": dataset.version}
