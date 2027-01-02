# Requirements

## Goal

A public RustGIS plugin that shows the current USGS Quaternary Fault and Fold Database, styled
like the USGS web map and kept in sync with USGS. A secondary goal is learning GeoParquet
and GitHub Actions.

## User needs

- Click a fault and see its attributes.
- Show only some faults (by age, slip rate and so on).
- Look up a fault by name.
- Browse faults as a table.
- Find faults near a site.
- Export a subset.

## Decisions

- The plugin says when newer data exists; the user refreshes. Saved projects stay on their data
  version until then.
- The 54 "Late Quaternary" (capital L) faults are drawn like "late Quaternary". The original text
  stays in the data.
- Each USGS layer is one map layer, copied into the project, so every fault draws at every zoom.
  Saved projects of about 120 MB are accepted. No tile overview (PMTiles) and no linked files:
  RustGIS draws only part of a large linked layer.
- `fault_url` and `archive_pdf` are left out of the data. Coordinates are never rounded.
- Data is hosted in this GitHub repo as ordinary committed files, not releases.
- A weekly automatic job checks USGS. New data waits in a pull request and is published when the
  user merges it; the job itself pushes only `status.json`.
  Watch storage growth (warn at 1 GB) and reconsider hosting if it becomes a problem.

## Design rules

1. **Feature ID:** a text field `uid` made of source layer and object ID (`5:12345`). With the data version it identifies one feature.
2. **Deterministic hashing:** hash records in `uid` order (published files may be ordered
   spatially), with fixed field order and number format and no response metadata. For the web
   map, only the parts about the three fault layers.
3. **Last check always recorded:** a successful check updates `status.json`, even when nothing
   changed. `latest.json` changes only when new data is published.
4. **Transactional refresh:** load and validate the new version, restore style, filters,
   visibility and order, move related GeoParquet layers to the same version, and remove the old
   layers last. On failure the originals stay.
5. **Complete or partial is always visible:** layer names say "all US", "map view" or "study
   area". Distances and exports never run silently on partial data.
6. **Correct distances:** geodesic or a suitable projected system, never degrees or Web Mercator.
7. **No self-repairing schedule:** a disabled weekly job is re-enabled by hand. The plugin warns
   about an old last-check date.

## Data guard

A new version is refused if any layer has no features, or has lost more than 10% of them since
the published version. Only the second can be overridden (`--allow-shrink`).

## Sources

- FeatureServer (layers 5 onshore, 2 California offshore, 3 fault areas):
  `https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/USGS_Quaternary_Fault_and_Fold_Database/FeatureServer`
- Web map used by the current USGS viewer (styling and popup fields):
  `https://www.arcgis.com/sharing/rest/content/items/75fe51fd57554e0b9b206bc5b5d7cb96/data?f=json`

Styling follows the web map, not the service. They differ on inferred onshore faults (dotted in
the web map), offshore faults (colored by age, inferred and unspecified hidden) and fault areas
(see-through solid fills).
