"""Facts about the USGS sources: where they are and what differs between the three layers."""

from __future__ import annotations

from dataclasses import dataclass, field

SERVICE_NAME = "Quaternary_Fault_and_Fold_Database/FeatureServer"
SERVICE = f"https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/USGS_{SERVICE_NAME}"
WEBMAP = "https://www.arcgis.com/sharing/rest/content/items/75fe51fd57554e0b9b206bc5b5d7cb96/data?f=json"

# Long links repeated on every fault: left out to keep saved projects smaller.
DROPPED_FIELDS = ("fault_url", "archive_pdf")


@dataclass(frozen=True)
class SourceLayer:
    """One layer of the USGS service.

    `class_fields` choose a feature's symbol in the web map. A class with no symbol stops the
    build unless it is listed in `aliases` or `not_drawn`.
    """

    key: str
    service_id: int
    class_fields: tuple[str, ...]
    aliases: dict[str, str] = field(default_factory=dict)
    not_drawn: frozenset[str] = frozenset()


AREAS = SourceLayer(key="areas", service_id=3, class_fields=("age",))

OFFSHORE = SourceLayer(
    key="offshore",
    service_id=2,
    class_fields=("FLT_AGE", "LINE_TYPE"),
    # The USGS web map has no symbol for these, so its viewer doesn't draw them either.
    not_drawn=frozenset({"pre-Quaternary,Approximately Located", "pre-Quaternary,unspecified"}),
)

FAULTS = SourceLayer(
    key="faults",
    service_id=5,
    class_fields=("symbology",),
    # USGS spells some features with a capital L; the decision is to draw them the same.
    aliases={"Late Quaternary Well Constrained": "late Quaternary Well Constrained"},
)

LAYERS = (AREAS, OFFSHORE, FAULTS)  # bottom first, the order they are drawn in
