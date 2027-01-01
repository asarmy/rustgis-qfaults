import pytest

from pipeline.sources import FAULTS, OFFSHORE
from pipeline.symbols import DashedLine, Hidden, match_classes, parse_symbol, read_symbols

RED = [255, 0, 0, 255]
DASHED = {"type": "esriSLS", "style": "esriSLSDash", "width": 1.5, "color": RED}


def test_widths_convert_from_points_to_pixels():
    assert parse_symbol(DASHED) == DashedLine(color=tuple(RED), width=2.0)


def test_zero_width_is_hidden():
    assert parse_symbol(DASHED | {"width": 0}) == Hidden()


@pytest.mark.parametrize("symbol", [{"type": "esriPMS"}, DASHED | {"style": "esriSLSDot"}])
def test_unknown_symbols_stop_the_build(symbol):
    with pytest.raises(ValueError, match="unknown"):
        parse_symbol(symbol)


def test_web_map_without_the_fault_layers_is_refused():
    with pytest.raises(ValueError, match="fault layers"):
        read_symbols({"operationalLayers": []})


def test_capital_late_draws_like_late():
    late = DashedLine(color=tuple(RED), width=1)
    matched = match_classes(
        layer=FAULTS,
        symbols={"late Quaternary Well Constrained": late},
        values=["Late Quaternary Well Constrained"],
    )
    assert matched["Late Quaternary Well Constrained"] == late


def test_known_undrawn_classes_are_allowed():
    match_classes(layer=OFFSHORE, symbols={}, values=["pre-Quaternary,unspecified"])


def test_new_class_without_a_symbol_stops_the_build():
    with pytest.raises(ValueError, match="no USGS symbol"):
        match_classes(layer=OFFSHORE, symbols={}, values=["pre-Quaternary,Inferred"])
