import copy

import pytest
from fake_map import FakeMap, run_command
from qfaults.fault_layers import add_faults
from qfaults.refresh import refresh

MODES = pytest.mark.parametrize("deferred", [False, True], ids=["at-once", "desktop"])
NAMES = ["Faults", "CA offshore faults", "Fault areas"]


def optional(command: str, params: dict) -> bool:
    """A request whose failure doesn't stop the command: how current the data is."""
    return params.get("url", "").endswith("status.json") or params.get("text", "").startswith(
        "Faults added"
    )


def with_faults(*, deferred: bool = False) -> FakeMap:
    """Version v1 on the map, then changed by the user as a user might."""
    gis = FakeMap(deferred=deferred)
    run_command(gis, add_faults, version="v1")
    gis.landed = {}
    gis.add_user_layer("Faults (new)")  # the user's own, with a confusing name
    gis.layer("Faults")["definitionQuery"] = "age = 'historic'"
    gis.layer("CA offshore faults")["visible"] = False
    gis.layer("Fault areas")["name"] = "My areas"
    return gis


def plugin_layers(gis: FakeMap) -> dict:
    return {x["name"]: x["version"] for x in gis.layers if x["uid"]}


@MODES
def test_add(deferred):
    gis = FakeMap(deferred=deferred)
    assert run_command(gis, add_faults, version="v1") == {"added": True, "version": "v1"}
    assert [x["name"] for x in gis.layers] == NAMES
    assert {x["group"] for x in gis.layers} == {"USGS Quaternary Faults"}


def test_add_twice_changes_nothing():
    gis = with_faults()
    before = gis.state()
    assert "use Refresh" in run_command(gis, add_faults, version="v1")["error"]
    assert gis.state() == before


def test_every_failed_add_leaves_the_map_as_it_was():
    gis = FakeMap()
    run_command(gis, add_faults, version="v1")
    for number, (command, params) in enumerate(gis.calls):
        if optional(command, params):
            continue
        fresh = FakeMap()
        fresh.fail_at = number
        try:
            run_command(fresh, add_faults, version="v1")
        except OSError:
            pass  # failed before anything was added
        assert fresh.state() == FakeMap().state(), f"request {number}: {command}"


@MODES
def test_refresh_keeps_the_users_settings(deferred):
    gis = with_faults(deferred=deferred)
    result = run_command(gis, refresh, version="v2")
    assert result == {"refreshed": True, "version": "v2", "warnings": []}
    assert plugin_layers(gis) == {"Faults": "v2", "CA offshore faults": "v2", "My areas": "v2"}
    assert gis.layer("Faults")["definitionQuery"] == "age = 'historic'"
    assert gis.layer("CA offshore faults")["visible"] is False
    assert "Faults (new)" in [x["name"] for x in gis.layers]


def test_refresh_to_the_same_version_does_nothing():
    gis = with_faults()
    before = gis.state()
    assert run_command(gis, refresh, version="v1")["refreshed"] is False
    assert gis.state() == before


@MODES
def test_failed_download_leaves_the_map_as_it_was(deferred):
    gis = with_faults(deferred=deferred)
    before = gis.state()
    assert run_command(gis, refresh, version="broken")["refreshed"] is False
    assert gis.state() == before
    assert gis.notices[-1]["error"]


def test_incomplete_download_adds_nothing():
    gis = FakeMap()
    result = run_command(gis, add_faults, version="short")
    assert "incomplete download" in result["error"]
    assert gis.layers == []


def test_incomplete_download_keeps_the_old_faults():
    gis = with_faults()
    before = gis.state()
    assert "incomplete" in run_command(gis, refresh, version="short")["error"]
    assert gis.state() == before


def test_unreachable_data_changes_nothing():
    gis = with_faults()
    before = gis.state()
    with pytest.raises(OSError, match="404"):
        run_command(gis, refresh, version="missing")
    assert gis.state() == before


def test_failure_at_any_step_of_refresh():
    """Before the swap the map is as it was; after it the new data is in and a warning shows."""
    start = with_faults()
    trial = copy.deepcopy(start)
    trial.calls = []
    run_command(trial, refresh, version="v2")
    swap = next(i for i, (command, _) in enumerate(trial.calls) if command == "layer.remove")

    for number, (command, params) in enumerate(trial.calls):
        if optional(command, params):
            continue
        gis = copy.deepcopy(start)
        gis.fail_at = number
        try:
            result = run_command(gis, refresh, version="v2")
        except OSError:
            result = None
        if number <= swap:
            assert gis.state() == start.state(), f"request {number}: {command}"
            continue
        assert set(plugin_layers(gis).values()) == {"v2"}, f"request {number}: {command}"
        if result and command != "host.notify":
            assert result["warnings"], f"request {number}: {command}"


def test_ambiguous_ownership_stops_refresh():
    gis = with_faults()
    gis.layers.append(gis.layer("Faults") | {"id": 500, "name": "Copy"})
    before = gis.state()
    with pytest.raises(ValueError):
        run_command(gis, refresh, version="v2")
    assert gis.state() == before


def test_refresh_without_faults_says_to_add_them():
    with pytest.raises(ValueError, match="Add Faults"):
        run_command(FakeMap(), refresh, version="v2")


@pytest.mark.parametrize(
    ("change", "words", "warn"),
    [
        ({}, "matches USGS", False),
        ({"usgs_hash": "newer"}, "isn't published yet", False),
        ({"last_checked": "2000-01-01"}, "may have stopped", True),
        (None, "isn't known", False),
    ],
)
def test_add_says_how_current_the_data_is(change, words, warn):
    gis = FakeMap()
    gis.status = None if change is None else gis.status | change
    assert run_command(gis, add_faults, version="v1")["added"]
    assert words in gis.notices[-1]["text"]
    assert gis.notices[-1]["error"] is warn


def test_refresh_without_a_newer_version_says_when_usgs_has_one():
    gis = with_faults()
    gis.status["usgs_hash"] = "newer"
    assert run_command(gis, refresh, version="v1")["refreshed"] is False
    assert "latest published data" in gis.notices[-1]["text"]
    assert "isn't published yet" in gis.notices[-1]["text"]
