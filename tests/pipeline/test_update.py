"""Publishing a version: only when content changes, and only when every check passes."""

import datetime as dt
import json
import shutil
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from pipeline import build as build_module
from pipeline.sources import LAYERS
from pipeline.update import MAX_LOSS_PERCENT, content_hash, update
from pipeline.validate import sha256

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
DAY = dt.date(2027, 1, 1)
NEXT_DAY = dt.date(2027, 1, 8)


def download(tmp_path: Path, name: str = "raw") -> tuple[Path, dict[str, int]]:
    raw = tmp_path / name
    shutil.copytree(FIXTURES, raw)
    counts = {
        layer.key: len(json.loads((raw / f"{layer.key}.geojson").read_text())["features"])
        for layer in LAYERS
    }
    return raw, counts


def edit(path: Path, change) -> None:
    document = json.loads(path.read_text())
    change(document)
    path.write_text(json.dumps(document))


def snapshot(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def latest(data: Path) -> dict:
    return json.loads((data / "latest.json").read_text())


def status(data: Path) -> dict:
    return json.loads((data / "status.json").read_text())


@pytest.fixture
def published(tmp_path):
    """A data folder with one version, and the download it came from."""
    raw, counts = download(tmp_path)
    data = tmp_path / "data"
    data.mkdir()
    update(raw_dir=raw, counts=counts, data_dir=data, today=DAY)
    return raw, counts, data


def test_first_version_is_named_by_date_and_content(published):
    raw, _, data = published
    version = f"2027-01-01-{content_hash(raw)[:8]}"
    assert latest(data)["folder"] == latest(data)["data_version"] == version
    assert (data / version / "dataset-v1.json").is_file()


def test_unchanged_content_only_records_the_check(published):
    raw, counts, data = published
    before = snapshot(data)
    edit(raw / "faults.geojson", lambda d: d["features"].reverse())
    update(raw_dir=raw, counts=counts, data_dir=data, today=NEXT_DAY)
    assert status(data)["last_checked"] == "2027-01-08"
    assert status(data)["usgs_hash"] == latest(data)["content_hash"]
    after = snapshot(data)
    assert {k for k in before | after if before.get(k) != after.get(k)} == {"status.json"}


def test_two_changes_on_one_day_keep_both_versions(published):
    raw, counts, data = published
    first = latest(data)["folder"]
    first_files = snapshot(data / first)
    edit(raw / "faults.geojson", lambda d: d["features"][0]["properties"].update(strike="N"))
    update(raw_dir=raw, counts=counts, data_dir=data, today=DAY)
    second = latest(data)["folder"]
    assert second != first and (data / second).is_dir()
    assert snapshot(data / first) == first_files


def test_new_styling_is_a_new_version(published):
    raw, _, _ = published
    before = content_hash(raw)

    def recolor(webmap):
        renderer = webmap["operationalLayers"][0]["layerDefinition"]["drawingInfo"]["renderer"]
        symbol = renderer["uniqueValueInfos"][0]["symbol"]
        if "color" in symbol:
            symbol["color"] = [1, 2, 3, 255]
        else:
            symbol["symbol"]["symbolLayers"][0]["size"] += 1

    edit(raw / "webmap.json", recolor)
    assert content_hash(raw) != before


def corrupt(change):
    """Damage the faults file just after it is written, as a faulty build would."""
    real = build_module.write_geoparquet

    def write(*, frame, path):
        real(frame=frame, path=path)
        if path.name == "faults.parquet":
            table = pq.read_table(path)
            pq.write_table(change(table), path)

    return write


def replace(table: pa.Table, name: str, values: list) -> pa.Table:
    column = pa.array(values, table.schema.field(name).type)
    return table.set_column(table.schema.get_field_index(name), name, column)


def first(name: str, value):
    return lambda t: replace(t, name, [value, *t[name].to_pylist()[1:]])


POINT = bytes.fromhex("010100000000000000000000000000000000000000")

DAMAGE = {
    "lost feature": (lambda t: t.slice(1), "features"),
    "missing geometry": (first("geometry", None), "no geometry"),
    "wrong geometry type": (first("geometry", POINT), "wrong type"),
    "moved geometry": (
        lambda t: replace(t, "geometry", t["geometry"].to_pylist()[::-1]),
        "differs from the download",
    ),
    "changed value": (first("fault_name", "other"), "fault_name"),
    "lost field": (lambda t: t.drop_columns(["slip_rate"]), "fields differ"),
    "repeated uid": (lambda t: replace(t, "uid", [t["uid"][0].as_py()] * t.num_rows), "uids"),
}


@pytest.mark.parametrize("damage", DAMAGE)
def test_a_failed_check_changes_nothing(published, monkeypatch, damage):
    raw, counts, data = published
    change, message = DAMAGE[damage]
    edit(raw / "faults.geojson", lambda d: d["features"][0]["properties"].update(strike="N"))
    monkeypatch.setattr(build_module, "write_geoparquet", corrupt(change))
    # The checksum is taken after writing, so it matches the damaged file.
    before = snapshot(data)
    with pytest.raises(ValueError, match=message):
        update(raw_dir=raw, counts=counts, data_dir=data, today=NEXT_DAY)
    assert snapshot(data) == before
    assert [p for p in data.iterdir() if p.name.startswith(".")] == []


def test_a_wrong_checksum_changes_nothing(published, monkeypatch):
    raw, counts, data = published
    edit(raw / "faults.geojson", lambda d: d["features"][0]["properties"].update(strike="N"))
    monkeypatch.setattr(build_module, "sha256", lambda path: sha256(path)[::-1])
    before = snapshot(data)
    with pytest.raises(ValueError, match="checksum"):
        update(raw_dir=raw, counts=counts, data_dir=data, today=NEXT_DAY)
    assert snapshot(data) == before


def test_a_count_usgs_disagrees_with_changes_nothing(published):
    raw, counts, data = published
    edit(raw / "faults.geojson", lambda d: d["features"][0]["properties"].update(strike="N"))
    before = snapshot(data)
    with pytest.raises(ValueError, match="USGS reports"):
        update(raw_dir=raw, counts=counts | {"faults": 999}, data_dir=data, today=NEXT_DAY)
    assert snapshot(data) == before


def test_an_unstyled_class_changes_nothing(published):
    raw, counts, data = published
    edit(raw / "areas.geojson", lambda d: d["features"][0]["properties"].update(age="Cretaceous"))
    before = snapshot(data)
    with pytest.raises(ValueError, match="Cretaceous"):
        update(raw_dir=raw, counts=counts, data_dir=data, today=NEXT_DAY)
    assert snapshot(data) == before


def keep_faults(raw: Path, counts: dict[str, int], number: int) -> None:
    """Cut the downloaded faults to `number`, as if USGS reported that many."""
    edit(raw / "faults.geojson", lambda d: d.update(features=d["features"][:number]))
    counts["faults"] = number


def largest_loss(count: int) -> int:
    return count * MAX_LOSS_PERCENT // 100


def test_a_large_loss_changes_nothing(published):
    raw, counts, data = published
    keep_faults(raw, counts, counts["faults"] - largest_loss(counts["faults"]) - 1)
    before = snapshot(data)
    with pytest.raises(ValueError, match="faults has .* --allow-shrink"):
        update(raw_dir=raw, counts=counts, data_dir=data, today=NEXT_DAY)
    assert snapshot(data) == before


def test_a_small_loss_is_a_new_version(published):
    raw, counts, data = published
    first_folder = latest(data)["folder"]
    keep_faults(raw, counts, counts["faults"] - largest_loss(counts["faults"]))
    update(raw_dir=raw, counts=counts, data_dir=data, today=NEXT_DAY)
    assert latest(data)["folder"] != first_folder


def test_a_large_loss_can_be_allowed(published):
    raw, counts, data = published
    keep_faults(raw, counts, 1)
    update(raw_dir=raw, counts=counts, data_dir=data, today=NEXT_DAY, allow_shrink=True)
    assert latest(data)["folder"].startswith("2027-01-08")


@pytest.mark.parametrize("allow_shrink", [False, True])
def test_an_empty_layer_is_always_refused(published, allow_shrink):
    raw, counts, data = published
    keep_faults(raw, counts, 0)
    before = snapshot(data)
    with pytest.raises(ValueError):
        update(
            raw_dir=raw,
            counts=counts,
            data_dir=data,
            today=NEXT_DAY,
            allow_shrink=allow_shrink,
        )
    assert snapshot(data) == before
