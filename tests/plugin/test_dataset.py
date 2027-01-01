import copy
import datetime as dt
import json

import pytest
from fake_map import SAMPLE
from qfaults.dataset import Currency, parse_dataset, parse_latest, parse_status


def parse(change=lambda data: None):
    data = copy.deepcopy(SAMPLE)
    change(data)
    return parse_dataset(json.dumps(data), base_url="https://data.test/v1")


def test_reads_the_released_sample():
    dataset = parse()
    assert [layer.key for layer in dataset.layers] == ["areas", "offshore", "faults"]


def test_unknown_fields_are_ignored():
    parse(lambda data: data.update(added_later=1))


def test_newer_format_asks_for_a_plugin_update():
    with pytest.raises(ValueError, match="update"):
        parse(lambda data: data.update(format=2))


@pytest.mark.parametrize(
    "change",
    [
        lambda data: data.pop("data_version"),
        lambda data: data["layers"][0].pop("features"),
        lambda data: data["layers"][0].update(features=0),
        lambda data: data["layers"][0].update(file="../areas.parquet"),
        lambda data: data["layers"][0].update(symbology={"classes": []}),
    ],
)
def test_malformed_files_are_refused(change):
    with pytest.raises(ValueError, match="dataset file"):
        parse(change)


def test_latest_names_a_folder():
    text = '{"format": 1, "folder": "2027-01-01-3fa9c2e1", "content_hash": "3f"}'
    assert parse_latest(text) == ("2027-01-01-3fa9c2e1", "3f")


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "[]",
        '{"format": 2, "folder": "a"}',
        '{"format": 1}',
        '{"format": 1, "folder": ".."}',
        '{"format": 1, "folder": "a/b"}',
        '{"format": 1, "folder": "https://elsewhere.test"}',
    ],
)
def test_bad_latest_files_are_refused(text):
    with pytest.raises(ValueError):
        parse_latest(text)


def currency(text: str, *, today: str = "2027-01-22") -> Currency:
    return parse_status(text, content_hash="abc", today=dt.date.fromisoformat(today))


def test_a_check_goes_stale_after_six_months():
    text = '{"last_checked": "2027-01-01", "usgs_hash": "abc"}'
    assert not currency(text, today="2027-07-03").warn
    assert currency(text, today="2027-07-04").warn


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "[]",
        "{}",
        '{"last_checked": "soon", "usgs_hash": "abc"}',
        '{"last_checked": 5, "usgs_hash": "abc"}',
        '{"last_checked": "2027-01-01", "usgs_hash": 5}',
    ],
)
def test_a_bad_status_file_means_unknown(text):
    assert currency(text) == Currency()
