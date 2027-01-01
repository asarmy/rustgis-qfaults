# Proof of concept results

RustGIS 0.14.0, 2026-12-31. The draft scripts named below (`poc/`) have since been deleted. Rows below are from local files unless they say web.


| # | Test | Result so far |
|---|---|---|
| 1 | PMTiles from a web address | **Works, web, headless** (`raw.githubusercontent.com`, sample). Styling, zoom swap and GeoParquet also work from the web. Small files need `"whole": true`: see below |
| 2 | Solid, dashed, dotted tile lines | **Works, local.** Inferred faults draw as dots. The user compared with the USGS viewer: no issues |
| 3 | Colors and fault areas | **Works, local.** See-through fills with dark outlines. Compared by the user: no issues |
| 4 | Filter faults | **Works, local.** Tile style filters and layer definition queries both work, but each applies only to its own format: a filter must be set on both for the zoom swap |
| 5 | Click a fault | **Works.** Desktop pop-up confirmed by the user on the local sample. PMTiles has no selection or attribute table |
| 6 | Click matches one full record | **Works.** `uid = '5:90634'` selects exactly one record; no duplicate `uid` across layers |
| 7 | GeoParquet: all, map view, study area | **Works for all and map view.** Linked layers search only what has been read; after Load All (instant, local) table and selection cover all 112,943. Study-area loading not tried |
| 8 | Find "Hayward" | **Works after Load All:** 525 of 525 sections, map elsewhere. **Without it: 0 found**, with only a notice |
| 9 | Faults within 100 km of a site | **Works.** Select Layer By Location and Near match a Python geodesic calculation: 4,436 onshore, 279 offshore, 0 areas, distances equal to 3 decimals in km. Caution: with nothing selected, Near runs on every feature |
| 10 | Save, close, reopen | **Works, headless.** Styling, group, visibility, definition query and loaded state kept. **Saving after Load All embeds the data:** 142 MB project instead of 1.8 MB |
| 11 | Refresh `poc-v1` to `poc-v2` | **Works, web, headless.** See Refresh below |
| 12 | Refresh to a broken address | **Works, web, headless.** See Refresh below |
| Full size | All three layers | PMTiles 50 MB, onshore GeoParquet 23 MB. Zoom 12 tiles lack 50 onshore features (longest 1.8 m); offshore and areas complete. Hash determinism not checked |

## Zoom swap

Chosen by the user: onshore faults draw from PMTiles beyond 1:2,000,000 and from GeoParquet closer
in (`poc/zoom_switch.py`). RustGIS map scale includes latitude and tile zoom does not, so the two
copies overlap for a short zoom range.

## Later decision (2027-01-01)

The zoom swap was dropped. A single linked GeoParquet layer was tried, but the desktop app reads
only part of a large linked layer (about 55,000 of 112,943 at country zoom), which headless runs
and exports don't show. The layers are now copied into the project, without `fault_url` and
`archive_pdf`: 119 MB saved with the full onshore layer. The sections above record what was tried.

## Open

- Web: desktop app and full-size files not tried. Refresh tried headlessly only.
- The user does all commits and pushes; no releases.

## Web loading

Sample in `data/poc-v1/`, pushed by the user. RustGIS asks for the last chunk of a GeoParquet file;
when the file is smaller than that chunk (244 KB `areas.parquet`), GitHub raw answers HTTP 416 and
the add fails. `"whole": true` downloads the file in one request and fixes it. Saved web projects
reopen with styling, and search still finds all 525 Hayward sections.

## Refresh (tests 11 and 12)

Throwaway plugin `poc/refresh_plugin/`, headless, sample v1 to v2 from the web.

- v1 to v2: works. All three layers hold only v2 records (8,299 onshore); filter, hidden layer,
  group, order, styling and zoom swap are kept, also after save and reopen.
- Wrong address, or one missing file: the command fails with the 404, and the saved project is
  unchanged. Leftovers in a still-open desktop session were not checked.
- The overview tiles do not follow the GeoParquet filter, so zoomed out shows all ages. The plugin
  must filter both. A filter or restyle on the tiles is not carried over by this throwaway command.
- To run it headlessly, first `rustgis-cli plugins prepare qfaults-refresh-test --plugin
  poc/refresh_plugin` (a temporary `RUSTGIS_PLUGINS_DIR` keeps the installation untouched).

## Styling GeoParquet

GeoParquet carries no styling; a plain layer draws in one color. `poc/symbology.py` translates the
web map into RustGIS unique-value classes, dashes and dot markers, and headless pictures match the
PMTiles style. So a plugin styling both formats needs two translations of the same USGS source.

## Sample built

| | `poc-v1` | `poc-v2` |
|---|---|---|
| Onshore faults | 7,424 | 8,299 (adds the Wasatch front) |
| Offshore faults | 1,093 | 1,093 |
| Fault areas | 37 | 37 |
| PMTiles | 5.0 MB | 5.5 MB |

The full download of all three layers took under a minute.
