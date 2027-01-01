"""Reads the USGS web map's symbols once, into plain types both translations use.

Anything not understood raises, so a changed USGS style can't be drawn wrong silently.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass

from pipeline.sources import LAYERS, SERVICE_NAME, SourceLayer

PX_PER_POINT = 4 / 3  # ArcGIS points (1/72 inch) to pixels (1/96 inch)
DASH = (4, 3)  # esriSLSDash, in line widths

Color = tuple[int, int, int, int]


@dataclass(frozen=True)
class SolidLine:
    color: Color
    width: float


@dataclass(frozen=True)
class DashedLine:
    color: Color
    width: float


@dataclass(frozen=True)
class DottedLine:
    color: Color
    width: float
    spacing: float  # from dot to dot, in line widths


@dataclass(frozen=True)
class Hidden:
    """A class the web map lists but doesn't show."""


@dataclass(frozen=True)
class Fill:
    color: Color
    outline_color: Color
    outline_width: float


Symbol = SolidLine | DashedLine | DottedLine | Hidden | Fill


def _pixels(points: float) -> float:
    return round(points * PX_PER_POINT, 2)


def parse_symbol(symbol: dict) -> Symbol:
    """Translate one ArcGIS symbol. Widths come out in pixels."""
    match symbol["type"]:
        case "esriSLS":
            if symbol["color"][3] == 0 or symbol["width"] == 0:
                return Hidden()
            kind = {"esriSLSSolid": SolidLine, "esriSLSDash": DashedLine}.get(symbol["style"])
            if kind is None:
                raise ValueError(f"unknown line style {symbol['style']}")
            return kind(color=tuple(symbol["color"]), width=_pixels(symbol["width"]))
        case "CIMSymbolReference":
            return _parse_dots(symbol)
        case "esriSFS":
            if symbol["style"] != "esriSFSSolid":
                raise ValueError(f"unknown fill style {symbol['style']}")
            outline = symbol["outline"]
            return Fill(
                color=tuple(symbol["color"]),
                outline_color=tuple(outline["color"]),
                outline_width=_pixels(outline["width"]),
            )
        case other:
            raise ValueError(f"unknown symbol type {other}")


def _parse_dots(symbol: dict) -> DottedLine:
    """The web map draws dots as markers placed along an invisible stroke."""
    marker, stroke = symbol["symbol"]["symbolLayers"]
    if (
        marker["type"] != "CIMVectorMarker"
        or stroke["type"] != "CIMSolidStroke"
        or stroke["color"][3] != 0
    ):
        raise ValueError(f"unknown CIM symbol: {json.dumps(symbol)[:300]}")
    layers = marker["markerGraphics"][0]["symbol"]["symbolLayers"]
    (fill,) = [part for part in layers if part["type"] == "CIMSolidFill"]
    (step,) = marker["markerPlacement"]["placementTemplate"]
    return DottedLine(
        color=tuple(fill["color"]),
        width=_pixels(marker["size"]),
        spacing=round(step / marker["size"], 2),
    )


def read_symbols(webmap: dict) -> dict[str, dict[str, Symbol]]:
    """`{layer key: {class value: symbol}}` for the three fault layers."""
    keys = {str(layer.service_id): layer.key for layer in LAYERS}
    renderers = {}

    def walk(entries: list[dict]) -> None:
        for entry in entries:
            url = entry.get("url", "")
            if SERVICE_NAME in url:
                key = keys.get(url.rsplit("/", 1)[-1])
                if key:
                    renderers[key] = entry["layerDefinition"]["drawingInfo"]["renderer"]
            walk(entry.get("layers", []))

    walk(webmap["operationalLayers"])
    if set(renderers) != set(keys.values()):
        raise ValueError(f"web map has only the fault layers {sorted(renderers)}")
    return {
        key: {info["value"]: parse_symbol(info["symbol"]) for info in renderer["uniqueValueInfos"]}
        for key, renderer in renderers.items()
    }


def match_classes(
    *, layer: SourceLayer, symbols: dict[str, Symbol], values: Iterable[str]
) -> dict[str, Symbol]:
    """Add the layer's aliases, and stop if the data has a class nothing accounts for."""
    matched = dict(symbols)
    for alias, target in layer.aliases.items():
        matched[alias] = symbols[target]
    unknown = sorted(set(values) - set(matched) - layer.not_drawn)
    if unknown:
        raise ValueError(f"{layer.key}: no USGS symbol for {unknown}")
    return matched
