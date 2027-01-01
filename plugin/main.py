"""USGS Quaternary Faults: the plugin's commands on the Plugins tab."""

from __future__ import annotations

from qfaults.fault_layers import add_faults
from qfaults.refresh import refresh
from qfaults.rustgis import HostRustGIS, Pending
from rustgis_plugin import Request, serve

# Holds latest.json, which names the current data version's folder.
DATA_URL = "https://raw.githubusercontent.com/asarmy/rustgis-qfaults/main/data"

COMMANDS = {"add": add_faults, "refresh": refresh}


def handle(req: Request) -> dict:
    """Run one of the plugin's commands."""
    command = COMMANDS.get(req.id)
    if command is None:
        raise ValueError(f"USGS Quaternary Faults has no command '{req.id}'")
    try:
        return command(HostRustGIS(), base_url=(req.params.get("url") or DATA_URL).rstrip("/"))
    except Pending:
        return {}  # RustGIS runs the command again once its downloads are in


if __name__ == "__main__":
    serve(handle)
