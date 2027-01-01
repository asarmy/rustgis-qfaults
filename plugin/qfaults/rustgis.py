"""What the plugin needs from RustGIS, and how downloads still under way are handled."""

from __future__ import annotations

import base64
from typing import Any, Protocol

from rustgis_plugin import host


class Pending(Exception):  # noqa: N818 - not an error: the command is run again
    """A download isn't in yet. The command should return; RustGIS runs it again."""


class RustGIS(Protocol):
    def run(self, command: str, params: dict) -> Any:
        """Run a RustGIS command or host request and return its answer."""


class HostRustGIS:
    """The running RustGIS."""

    def run(self, command: str, params: dict) -> Any:
        return host.call(command, params)


def is_pending(answer: Any) -> bool:
    return isinstance(answer, dict) and bool(answer.get("pending"))


def fetch_text(gis: RustGIS, url: str) -> str:
    answer = gis.run("host.fetch", {"url": url, "json": False})
    if is_pending(answer):
        raise Pending
    return answer["text"]


def fetch_start(gis: RustGIS, url: str, *, length: int) -> bytes:
    """The first bytes of a file, to check it is there and is what its name says."""
    params = {"url": url, "range": [0, length - 1], "encoding": "base64"}
    answer = gis.run("host.fetch", params)
    if is_pending(answer):
        raise Pending
    return base64.b64decode(answer["bytes"])[:length]
