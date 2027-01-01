from pipeline import layer_style
from pipeline.symbols import DashedLine, DottedLine, Hidden

RED = (255, 0, 0, 255)


def test_dash_lengths_scale_with_width():
    stroke = layer_style.class_style("historic", DashedLine(color=RED, width=2.0))["stroke"]
    assert stroke["dash"] == [8.0, 6.0]


def test_dots_become_circle_markers():
    symbol = DottedLine(color=RED, width=2.0, spacing=3.0)
    stroke = layer_style.class_style("x", symbol)["stroke"]
    assert stroke["markers"] == {"mark": "circle", "size": 2.0, "interval": 6.0}


def test_hidden_class_is_transparent_with_no_stroke():
    assert layer_style.class_style("late", Hidden()) == {"value": "late", "color": "#00000000"}
