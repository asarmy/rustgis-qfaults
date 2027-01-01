import pytest

from pipeline import download


def service(*, ids: list[int], count: int | None = None):
    """A stand-in for USGS that pages through features with these OBJECTIDs."""

    def get_json(url, params):
        if params.get("returnCountOnly"):
            return {"count": len(ids) if count is None else count}
        start = params["resultOffset"]
        page = ids[start : start + params["resultRecordCount"]]
        return {"features": [{"properties": {"OBJECTID": i}} for i in page]}

    return get_json


def test_reads_every_page(monkeypatch):
    monkeypatch.setattr(download, "PAGE_SIZE", 2)
    monkeypatch.setattr(download, "get_json", service(ids=[1, 2, 3, 4, 5]))
    assert len(download.fetch_features(5)) == 5


@pytest.mark.parametrize("fake", [service(ids=[1, 2], count=3), service(ids=[1, 1])])
def test_missing_or_repeated_features_are_refused(monkeypatch, fake):
    monkeypatch.setattr(download, "get_json", fake)
    with pytest.raises(ValueError, match="unique ids"):
        download.fetch_features(5)
