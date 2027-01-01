"""A full build from the fixtures."""

import json
import shutil
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from pipeline.build import build
from pipeline.sources import DROPPED_FIELDS, LAYERS

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return build(raw_dir=FIXTURES, out_dir=tmp_path_factory.mktemp("b") / "v", version="fixture")


def test_writes_only_the_published_files(built):
    names = {path.name for path in built.iterdir()}
    assert names == {"dataset-v1.json"} | {f"{x.key}.parquet" for x in LAYERS}


def test_dataset_matches_the_released_sample(built):
    expected = json.loads((FIXTURES / "dataset-v1.json").read_text())
    actual = json.loads((built / "dataset-v1.json").read_text())
    for document in (expected, actual):
        for layer in document["layers"]:
            layer.pop("sha256")  # the bytes may differ between platforms
    assert actual == expected


def test_every_record_is_kept_with_a_unique_id_and_version(built):
    uids = []
    for layer in LAYERS:
        records = json.loads((FIXTURES / f"{layer.key}.geojson").read_text())["features"]
        table = pq.read_table(built / f"{layer.key}.parquet")
        assert table.num_rows == len(records)
        assert set(table["data_version"].to_pylist()) == {"fixture"}
        assert all(uid.startswith(f"{layer.service_id}:") for uid in table["uid"].to_pylist())
        uids += table["uid"].to_pylist()
    assert len(uids) == len(set(uids))


def test_link_fields_are_left_out(built):
    raw = json.loads((FIXTURES / "faults.geojson").read_text())["features"][0]["properties"]
    assert set(DROPPED_FIELDS) <= set(raw)
    for layer in LAYERS:
        names = pq.read_schema(built / f"{layer.key}.parquet").names
        assert not set(DROPPED_FIELDS) & set(names)


def test_refuses_a_folder_with_files(built):
    with pytest.raises(ValueError, match="not empty"):
        build(raw_dir=FIXTURES, out_dir=built, version="again")


def test_failed_build_leaves_nothing(tmp_path):
    raw = tmp_path / "raw"
    shutil.copytree(FIXTURES, raw)
    areas = json.loads((raw / "areas.geojson").read_text())
    areas["features"][0]["properties"]["age"] = "Cretaceous"
    (raw / "areas.geojson").write_text(json.dumps(areas))
    with pytest.raises(ValueError, match="Cretaceous"):
        build(raw_dir=raw, out_dir=tmp_path / "out" / "v", version="x")
    assert not (tmp_path / "out").exists()
