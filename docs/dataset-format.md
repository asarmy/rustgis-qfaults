# Data files

The plugin reads `data/latest.json`, then `dataset-v1.json` in the folder it names, and
`data/status.json` to say how current that is.

## latest.json

| Field | Type | Meaning |
|---|---|---|
| `format` | integer | `1` |
| `data_version` | string | Date and short content hash, such as `2027-01-01-682fb8fa` |
| `folder` | string | The version's folder beside this file, a plain name |
| `content_hash` | string | SHA-256 of the records and styling; unchanged content publishes nothing |

A version folder is never changed once written.

## status.json

Rewritten after every successful check. The published data matches USGS when `usgs_hash` equals
`content_hash` in `latest.json`.

| Field | Type | Meaning |
|---|---|---|
| `format` | integer | `1` |
| `last_checked` | string | Date of the last successful check against USGS |
| `usgs_hash` | string | The content hash of what USGS had then |

## dataset-v1.json

One per data version, beside the files it names. It is all the plugin needs to add the data, and
holds data only: no command names. A sample is `tests/fixtures/dataset-v1.json`.

| Field | Type | Meaning |
|---|---|---|
| `format` | integer | `1` |
| `data_version` | string | Also in every record's `data_version` field |
| `layers` | list | The data layers, bottom first |
| `layers[].key` | string | `areas`, `offshore` or `faults` |
| `layers[].file` | string | GeoParquet file name, no folders |
| `layers[].uid_prefix` | string | Every `uid` in the file starts with this |
| `layers[].features` | integer | Number of features; the plugin refuses a download with any other number |
| `layers[].sha256` | string | Checksum of the file, checked when it is built |
| `layers[].symbology` | object | `field` or `expression` to class by, and `classes` |
| `…classes[].value` | string | The class |
| `…classes[].color` | string | `#rrggbbaa` |
| `…classes[].outline` | string | Fill classes only |
| `…classes[].stroke` | object | Visible line classes only: a RustGIS line stroke |

## Changing it

Until a plugin that reads format 1 is released, format 1 may still change. After that:

- Adding a field is allowed. Readers ignore fields they don't know.
- Removing, renaming or changing the meaning of a field needs `dataset-v2.json`, published
  beside v1 so released plugins keep working.
- Keep a sample of every released format in `tests/fixtures/`.
