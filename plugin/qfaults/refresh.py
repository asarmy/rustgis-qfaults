"""Move the fault layers to another data version, leaving the map as it was if that fails.

The new layers are added beside the old ones and given their settings. Removing all the old
layers in one call is the swap; renaming is cleanup after it.
"""

from __future__ import annotations

from qfaults import fault_layers as layers
from qfaults.dataset import Dataset, load_dataset
from qfaults.rustgis import Pending, RustGIS

NEW = " (new)"


def refresh(gis: RustGIS, *, base_url: str) -> dict:
    """The Refresh command."""
    dataset = load_dataset(gis, base_url=base_url)
    found = layers.find_layers(gis, dataset)
    old = [item for item in found if item.version != dataset.version]
    if not old:
        if found:
            text = f"You have the latest published data. {dataset.currency.text}"
            gis.run("host.notify", {"text": text, "error": dataset.currency.warn})
            return {"refreshed": False, "version": dataset.version}
        raise ValueError("There are no fault layers on the map: use Add Faults.")
    current = _one_of_each(dataset, old)

    ids: dict[str, int] = {}
    try:
        ids = layers.add_data_layers(gis, dataset, suffix=NEW)
        _prepare(gis, dataset, ids=ids, current=current)
        layers.remove_layers(gis, [item.id for item in current.values()])  # the swap
    except Pending:
        raise
    except Exception as error:  # noqa: BLE001 - clean up whatever went wrong
        problems = layers.remove_added(gis, ids=ids)
        layers.report_failure(gis, f"Faults not refreshed: {error}", problems)
        return {"refreshed": False, "error": str(error)}

    added = [item for item in found if item.version == dataset.version]
    leftovers = [item for item in added if item.id not in ids.values()]
    warnings = [f"layer '{item.info['name']}' is left from an earlier try" for item in leftovers]
    warnings += _rename(gis, ids=ids, current=current)
    text = f"Faults refreshed to {dataset.version}. {dataset.currency.text}"
    if warnings:
        text += " Please check: " + "; ".join(warnings) + "."
    notify = {"text": text, "error": bool(warnings) or dataset.currency.warn}
    gis.run("host.notify", notify)
    return {"refreshed": True, "version": dataset.version, "warnings": warnings}


def _one_of_each(dataset: Dataset, old: list[layers.FoundLayer]) -> dict[str, layers.FoundLayer]:
    current = {}
    for layer in dataset.layers:
        matches = [item for item in old if item.key == layer.key]
        if len(matches) != 1:
            names = ", ".join(item.info["name"] for item in matches) or "none"
            raise ValueError(
                f"Refresh needs exactly one '{layers.NAMES.get(layer.key, layer.key)}' layer, "
                f"but found: {names}. Nothing was changed."
            )
        current[layer.key] = matches[0]
    return current


def _prepare(
    gis: RustGIS,
    dataset: Dataset,
    *,
    ids: dict[str, int],
    current: dict[str, layers.FoundLayer],
) -> None:
    """Everything before the swap: style and place the new layers."""
    for layer in dataset.layers:
        new, old = ids[layer.key], current[layer.key]
        layers.style_layer(gis, layer=layer, layer_id=new)  # classes the new data may have added
        gis.run("layer.copySymbology", {"layer": old.id})
        gis.run("layer.pasteSymbology", {"layer": new})
        if old.info.get("definitionQuery"):
            query = {"layer": new, "where": old.info["definitionQuery"]}
            gis.run("layer.definitionQuery", query)
        gis.run("layer.visibility", {"layer": new, "visible": old.info["visible"]})
        gis.run("layer.transparency", {"layer": new, "value": old.info["transparency"]})
        place = {"layer": new, "group": old.info["group"], "before": old.id}
        gis.run("layer.group", place)


def _rename(
    gis: RustGIS, *, ids: dict[str, int], current: dict[str, layers.FoundLayer]
) -> list[str]:
    """After the swap. A failure here is reported, never raised: raising would undo the swap."""
    warnings: list[str] = []
    for key, new in ids.items():
        name = current[key].info["name"]
        layers.attempt(
            lambda new=new, name=name: gis.run("layer.rename", {"layer": new, "name": name}),
            problem=f"layer '{name}{NEW}' could not be renamed",
            problems=warnings,
        )
    return warnings
