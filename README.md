<img src="docs/icon.svg" alt="" width="64" align="right">

# rustgis-qfaults

A [RustGIS](https://rustgis.app) plugin that adds the USGS Quaternary Fault and Fold Database to
your map, styled like the USGS web map. Specifically, it adds the onshore US faults, California
offshore faults, and fault areal zones.

## Install

You need the RustGIS desktop app, version 0.14.0 or later, and an internet connection.

1. Download this repository (**Code › Download ZIP** on GitHub) and unzip it.
2. In a terminal, in the unzipped folder, build the plugin file:

   ```sh
   python3 scripts/package.py
   ```

3. In RustGIS, choose **Plugins › Install From File** and pick the `.rgplugin` file in `dist/`.

## Usage

On the **Plugins** tab:

- **Add Faults** adds three layers: onshore faults, California offshore faults and fault areas.
- **Refresh Faults** moves them to newer data, keeping their names, style, filters, visibility,
  transparency, group, and order.

The layers are ordinary RustGIS layers, so you can search them in the attribute table, filter them
with a definition query, and select faults within a distance of a site.

### Things to know

- The plugin downloads ready-made files from this repository, not straight from USGS. Loading
  from the USGS web service takes dozens of requests in a row, so it is slower and can stall or
  time out.
- A weekly check compares these files with USGS. The files used in this plugin are updated only
  after automatic checks confirm the the revised files work with the plugin.
- A saved map doesn't update by itself: run **Refresh Faults**. **Add Faults** uses the newest copy
  in this repository, and both commands tell you how current it is.
- If Refresh fails, your layers stay as they were.
- Saved project files can be large (about 120 MB) because the onshore US database is large.
- The long links (`fault_url`, `archive_pdf`) are left out of the attribute table to save space.

## Data credit

U.S. Geological Survey, Quaternary Fault and Fold Database for the Nation,
<https://doi.org/10.5066/P9BCVRCK>. This is not an official USGS product.

## Development

**You don't need this section to use the plugin.** This is information for changing the code or
updating the data files.

Uses [pixi](https://pixi.sh). Once per clone, `pixi run hooks-install` sets up the pre-commit hooks.

```sh
pixi run test      # tests
pixi run lint      # ruff
pixi run hooks     # all pre-commit hooks
pixi run package   # build dist/*.rgplugin
pixi run smoke     # run the packaged plugin in rustgis-cli
```

Updating the data from USGS (writes to `data/`; you commit and push):

```sh
pixi run pipeline update-data
```

It adds a new version folder only if the faults or their styling changed, and only if every check
passes. Either way a successful check is recorded in `data/status.json`. A layer that lost more
than 10% of its features stops the update; if USGS really removed them, add `--allow-shrink`.

- [Requirements and design rules](docs/requirements.md)
- [Code style](docs/code-style.md)
- [Dataset file format](docs/dataset-format.md)
- [Proof-of-concept results](docs/poc-results.md)

Plugin template from
[opengeos/rustgis-python-plugin-template](https://github.com/opengeos/rustgis-python-plugin-template)
([MIT notice](docs/TEMPLATE-LICENSE)).

Note: this project uses pixi rather than uv because pre-development tests relied on conda-forge
packages.

## Future work

- Consider migrating to uv

- Explore loading the faults straight from the USGS ArcGIS feature service, using the RustGIS
  `service.add` command, and styling them in the plugin. This would remove the need fo having a
  copy of the data in this repository. The `service.add` fetches the features in pages of up to
  2,000, so the onshore faults take dozens of requests. The question to explore is whether this is
  stable; i.e., will it work with slow or failed responses and timeouts, confirming every feature
  arrives, and checking how it behaves in the desktop app.
