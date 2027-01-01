"""A stand-in for a RustGIS project, with downloads that can fail or arrive later."""

from __future__ import annotations

import base64
import copy
import datetime as dt
import json
from pathlib import Path

from qfaults.rustgis import Pending

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
SAMPLE = json.loads((FIXTURES / "dataset-v1.json").read_text())
PARQUET_PREFIX = {layer["file"]: layer["uid_prefix"] for layer in SAMPLE["layers"]}


FEATURES = {layer["file"]: layer["features"] for layer in SAMPLE["layers"]}


def published(version: str) -> dict:
    """The dataset file of a version: the released sample under another name."""
    return SAMPLE | {"data_version": version}


def latest(version: str) -> dict:
    return {"format": 1, "data_version": version, "folder": version, "content_hash": "abc"}


class FakeMap:
    """Behaves like RustGIS for the commands the plugin uses.

    `fail_at` makes the nth request after it is set raise. With `deferred`, a download answers
    pending, as in the desktop app: see `run_command`.
    """

    def __init__(self, *, deferred: bool = False) -> None:
        self.layers: list[dict] = []  # top first
        self.groups: dict[int, str] = {}
        self.deferred = deferred
        self.fail_at: int | None = None
        today = dt.date.today().isoformat()
        self.status: dict | None = {"format": 1, "last_checked": today, "usgs_hash": "abc"}
        self.calls: list[tuple[str, dict]] = []
        self.notices: list[dict] = []
        self.next_id = 1
        self.clipboard: dict = {}
        self.waiting: dict[str, dict] = {}  # url -> parameters of a download under way
        self.landed: dict[str, dict] = {}  # url -> answer of a download that arrived

    # ---- the interface

    def run(self, command: str, params: dict):
        self.calls.append((command, copy.deepcopy(params)))
        if self.fail_at is not None:
            self.fail_at -= 1
            if self.fail_at < 0:
                self.fail_at = None
                raise OSError(f"{command} failed on purpose")
        return getattr(self, "_" + command.replace(".", "_"))(**copy.deepcopy(params))

    def state(self) -> tuple:
        """Everything a user would see, without ids."""
        skip = {"id", "features"}
        layers = [{k: v for k, v in x.items() if k not in skip} for x in self.layers]
        return json.dumps(layers, sort_keys=True)

    def layer(self, name: str) -> dict:
        (found,) = [x for x in self.layers if x["name"] == name]
        return found

    # ---- commands

    def _by_id(self, layer_id: int) -> dict:
        (found,) = [x for x in self.layers if x["id"] == layer_id]
        return found

    def _host_fetch(self, url, json=None, range=None, encoding=None):
        version, file = url.split("/")[-2:]
        if version == "missing":
            raise OSError("404: Not Found")
        if file.endswith(".json"):
            import json as codec

            if file == "status.json":
                if self.status is None:
                    raise OSError("404: Not Found")
                return {"text": codec.dumps(self.status)}
            document = latest if file == "latest.json" else published
            return {"text": codec.dumps(document(version))}
        return {"bytes": base64.b64encode(b"PAR1").decode()}

    def _host_notify(self, text, error=False):
        self.notices.append({"text": text, "error": error})

    def _host_features(self, layer, limit):
        found = self._by_id(layer)
        properties = {"uid": found["uid"], "data_version": found["version"]}
        return {"features": [{"properties": properties}]}

    def _info_project(self):
        layers = [
            x | {"fields": ["uid (Text)", "data_version (Text)"]} if x["uid"] else x
            for x in self.layers
        ]
        return {"layers": copy.deepcopy(layers)}

    def _layer_addUrl(self, url, name, zoom, whole=False, stream=None):  # noqa: N802
        if url in self.landed:
            answer = self.landed[url]
            if "error" in answer:
                raise OSError(answer["error"])
            return answer
        if self.deferred:
            self.waiting[url] = {
                "url": url,
                "name": name,
                "zoom": zoom,
                "whole": whole,
                "stream": stream,
            }
            return {"pending": True, "url": url}
        return self.download(url=url, name=name, whole=whole, stream=stream)

    def download(self, *, url: str, name: str, whole: bool, stream: bool, **_) -> dict:
        assert whole and stream is False, "fault layers are copied into the project"
        version, file = url.split("/")[-2:]
        if version == "broken" and file == "faults.parquet":
            raise OSError("download failed")  # the last of the three downloads
        layer_id, self.next_id = self.next_id, self.next_id + 1
        layer = {
            "id": layer_id,
            "name": name,
            "source": file,
            "uid": PARQUET_PREFIX[file] + "1",
            "version": version,
            "visible": True,
            "transparency": 0.0,
            "definitionQuery": None,
            "group": None,
            "style": None,
            "features": FEATURES[file] - (version == "short"),
        }
        self.layers.insert(0, layer)
        return {"layer": layer_id, "features": self.layers[0]["features"]}

    def add_user_layer(self, name: str) -> None:
        """A layer that isn't the plugin's."""
        self.layers.insert(0, {"id": 900 + len(self.layers), "name": name, "uid": None})

    def _layer_remove(self, layer):
        for layer_id in layer:
            self._by_id(layer_id)  # all or nothing
        self.layers = [x for x in self.layers if x["id"] not in layer]

    def _layer_rename(self, layer, name):
        self._by_id(layer)["name"] = name

    def _layer_symbology(self, layer, type, **classed_by):
        self._by_id(layer)["style"] = [classed_by]

    def _layer_classStyle(self, layer, **style):  # noqa: N802
        self._by_id(layer)["style"].append(style)

    def _layer_lineStrokes(self, layer, value, strokes):  # noqa: N802
        self._by_id(layer)["style"].append({"value": value, "strokes": strokes})

    def _layer_copySymbology(self, layer):  # noqa: N802
        self.clipboard = copy.deepcopy(self._by_id(layer)["style"])

    def _layer_pasteSymbology(self, layer):  # noqa: N802
        self._by_id(layer)["style"] = copy.deepcopy(self.clipboard)

    def _layer_definitionQuery(self, layer, where):  # noqa: N802
        self._by_id(layer)["definitionQuery"] = where

    def _layer_visibility(self, layer, visible):
        self._by_id(layer)["visible"] = visible

    def _layer_transparency(self, layer, value):
        self._by_id(layer)["transparency"] = value

    def _layer_group(self, layer, group, before):
        moved = self._by_id(layer)
        self.layers.remove(moved)
        self.layers.insert(self.layers.index(self._by_id(before)), moved)
        moved["group"] = group

    def _group_add(self, name, layers):
        for layer_id in layers:
            self._by_id(layer_id)["group"] = name
        return {"group": 1}


def run_command(gis: FakeMap, command, *, version: str) -> dict:
    """Run a plugin command as RustGIS does, again after its downloads arrive.

    What a run did is undone when it ends with downloads waiting; each download then lands as
    a step of its own.
    """
    for _ in range(5):
        before = copy.deepcopy(gis.layers)
        try:
            result = command(gis, base_url=f"https://data.test/{version}")
        except Pending:
            result = None
        if not gis.waiting:
            return result
        gis.layers = before
        for url, params in gis.waiting.items():
            try:
                gis.landed[url] = gis.download(**params)
            except OSError as error:
                gis.landed[url] = {"error": str(error)}
        gis.waiting = {}
    raise AssertionError("the command never finished")
