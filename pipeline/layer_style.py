"""Turns symbols into class styles for RustGIS's own layers, as data the plugin applies."""

from __future__ import annotations

from pipeline.sources import SourceLayer
from pipeline.symbols import DASH, Color, DashedLine, DottedLine, Fill, Hidden, SolidLine, Symbol

CLEAR = "#00000000"


def _hex(color: Color) -> str:
    return "#" + "".join(f"{part:02x}" for part in color)


def class_style(value: str, symbol: Symbol) -> dict:
    """`{"value", "color"}`, with `"outline"` for a fill or `"stroke"` for a visible line."""
    match symbol:
        case Fill(color, outline_color, _):
            return {"value": value, "color": _hex(color), "outline": _hex(outline_color)}
        case Hidden():
            return {"value": value, "color": CLEAR}
        case SolidLine(color, width):
            stroke = {"color": _hex(color), "width": width, "cap": "flat"}
        case DashedLine(color, width):
            dash = [part * width for part in DASH]
            stroke = {"color": _hex(color), "width": width, "cap": "flat", "dash": dash}
        case DottedLine(color, width, spacing):
            markers = {"mark": "circle", "size": width, "interval": round(spacing * width, 2)}
            stroke = {"color": _hex(color), "width": width, "markers": markers}
    return {"value": value, "color": stroke["color"], "stroke": stroke}


def symbology(*, layer: SourceLayer, symbols: dict[str, Symbol]) -> dict:
    """How RustGIS classes the layer: by a field, or by an expression joining two."""
    if len(layer.class_fields) == 1:
        classed_by = {"field": layer.class_fields[0]}
    else:
        classed_by = {"expression": " || ',' || ".join(layer.class_fields)}
    return classed_by | {
        "classes": [class_style(value, symbol) for value, symbol in symbols.items()]
    }
