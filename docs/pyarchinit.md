# PyArchInit integration

The bridge (`pyarchinit_photogrammetry.pyarchinit`) works without QGIS. It mirrors the
conventions of PyArchInit 5 (reference: branch `Stratigraph_00001`).

**Video** - *PyArchInit: units, media and exports* (0:46)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/core-10-pyarchinit.jpg" src="https://ppg-video.pyarchinit.com/core-10-pyarchinit.mp4" width="100%"></video>

## Connection

| Source | How |
| --- | --- |
| PyArchInit settings | `PyArchInit.connect()` reads `$PYARCHINIT_HOME/pyarchinit_DB_folder/config.cfg` (`PYARCHINIT_HOME` from the environment, else `~/pyarchinit_5` or `~/pyarchinit`) |
| Explicit database | `PyArchInit.connect("postgresql://user:pwd@host:5433/pyarchinit")` or `PyArchInit.connect("/path/db.sqlite")`; thumbnail folders are still taken from `config.cfg` when present |

`config.cfg` is parsed with `ast.literal_eval` (it is a Python dict literal). SQLite paths
in `DATABASE` are relative to `pyarchinit_DB_folder`, as in PyArchInit.

For SQLite, `mod_spatialite` is needed only to write geometries. The library initialises
the PROJ library bundled with rasterio/pyproj before loading SpatiaLite: loading a system
SpatiaLite first can crash GDAL-based code in the same process.

## Reading

| Method | Table |
| --- | --- |
| `sites()` | `site_table` |
| `stratigraphic_units(sito, area=None, us=None)` | `us_table` |
| `us_id(sito, area, us)` | `us_table.id_us` |
| `next_us(sito)` | the number after the highest (numeric) US of the site |
| `us_records(sito)` | US -> attributes (used for IFC property sets) |
| `finds(sito)`, `pottery(sito)`, `documentation(sito)` | `inventario_materiali_table`, `pottery_table`, `documentazione_table` |
| `search_pottery(rim_cm, max_cm, base_cm, height_cm, signature, sito=None)` | `pottery_table` of every site (or one) ranked by the relative differences of the diameters and height a form shares with the query (rim weighted 2) and, for forms saved with `save_pottery`, by the distance of the profile shapes; `score`, `similarity_pct`, `compared` |
| `pottery_profiles()` | `id_rep` -> the `.profile.json` beside a CERAMICA media file |
| `thesaurus(code, lingua=None)` | `pyarchinit_thesaurus_sigle` (`11.4` forms, `11.5` parts, `11.6` wares, `11.12` shapes of the pottery form) |
| `media_for(entity_type, id_entity)` | `media_to_entity_table` + `media_table` |
| `us_polygons(sito, area=None)` | `pyunitastratigrafiche` as `UnitPolygon` (shapely) with `sito` (`scavo_s`) and the other columns in `attributes` (`stratigraph_index_us`, `tipo_us_s`, `disegnatore`, `data`, `rilievo_originale`, `tipo_doc`, `nome_doc`) |

## Writing

| Method | What is written |
| --- | --- |
| `publish_orthomosaic(chunk, sito, nome_doc, link_us=[(area, us)])` | GeoTIFF copied to `<media>/fotogrammetria/<sito>/`, `media_table` (`image`, `tif`), thumbnails, `media_to_entity_table` (`US`, `us_table`), `documentazione_table` (`Fotopiano`, `Fotogrammetria`, GSD and CRS in `note`), extent in `pyarchinit_documentazione` |
| `publish_dem(...)` | as above with `tipo_documentazione = "DEM"` |
| `publish_model(...)` | textured OBJ in world coordinates, `mediatype = "3d_model"`, `{id}_{name}_3d_thumb.png`, model copied to the resize folder, `Modello tridimensionale` |
| `publish_units(units, sito, area, crs)` | `pyunitastratigrafiche` (MULTIPOLYGON): `scavo_s`, `area_s`, `us_s`, `unita_tipo_s`, `stratigraph_index_us` (1 characterization, 2 US outline, as PyArchInit's layer style reads it), `tipo_us_s`, `rilievo_originale`, `disegnatore`, `data`, `tipo_doc`, `nome_doc` from the unit (the arguments are the defaults) |
| `publish_quote(points, sito, crs)` | `pyarchinit_quote` from dicts with `x`, `y`, `area_q`, `us_q`, `unita_tipo_q`, `quota_q`, `unita_misu_q`, `data`, `disegnatore`, `rilievo_originale` |
| `publish_elevations(chunk, sito, area, us, points)` | `pyarchinit_quote`, heights sampled on the DEM |
| `publish_section_trace(section, sito, id_sezione)` | `pyarchinit_sezioni` |
| `publish_volume(sito, nome_calcolo, result)` | `computo_metrico_table` |
| `create_us(sito, area, us, unita_tipo, **fields)` | a new `us_table` record (`id_us` = max+1, `entity_uuid`, `node_uuid`); the site record is created when missing; `FileExistsError` if sito/area/US/type exists. Unknown fields are ignored |
| `update_us(id_us, **fields)` | the given columns of a `us_table` record |
| `upgrade_us_table()` | adds the PyArchInit 5 columns that `us_table` lacks (`missing_us_columns()`), as PyArchInit's own updater does: a copy `<file>.backup_<date>_<time>` of a SQLite file, then `ALTER TABLE ... ADD COLUMN`; records are untouched. Column names and types come from the bundled schema (`reference_us_columns()`) |
| `update_unit(gid, geometry=None, crs=None, **fields)` | attributes and/or geometry of a `pyunitastratigrafiche` polygon (geometry reprojected from `crs` to the layer SRID) |
| `delete_unit(gid)` | removes a `pyunitastratigrafiche` polygon (the US form is not touched) |
| `save_pottery(sito, measures, id_rep=None, area, us, profile, overwrite=False, **fields)` | `pottery_table` in centimetres, as PyArchInit's form: `diametro_rim`, `diametro_max`, `diametro_bottom` (when the profile reaches the base), `diametro_height` (total height, whole profile only), `diametro_preserved` (preserved height, the label of the form), `percent` (thesaurus 11.2: `<5`, `5-25`, `25-50`, `>50`); rim and percent only when the circle of the rim is reliable. A new form gets `id_rep` = max+1, `id_number` = the next of the site and `entity_uuid`; in an existing one the filled fields are kept (returned in `kept`) unless `overwrite`. With `profile` the drawing goes to `<media>/ceramica/<sito>/` as PNG (media `image` linked as `CERAMICA` / `pottery_table`), SVG (the `drawing` field when empty), DXF and `.profile.json` (measurements, size-independent signature of the profile) |
| `update_pottery(id_rep, **fields)` | the given columns of a pottery form |

`us_polygons(sito, crs=...)` returns the polygons in the given CRS (the chunk's), reprojected
from the layer SRID when they differ.

`rapporti` is stored as PyArchInit does (`"[['Copre', '2', '1', 'Sito'], ...]"`);
`parse_relationships` reads it (also the short `[rel, us]` form and plain text such as
`copre 3; tagliato da 7`) and `format_relationships` writes it. `RELATIONS` lists the
relationship names and `INVERSE` their inverse (*Copre* / *Coperto da*...).

Conventions:

* ids are `max + 1` as in PyArchInit; on PostgreSQL, columns backed by a sequence
  (`gid` of the spatial layers) take `nextval` so QGIS editing keeps working;
* `entity_uuid` (UUID v4) is filled when the column exists;
* thumbnails: `THUMB_PATH/{id}_{name}_thumb.png` (max 150 px, 100 dpi), resized copy
  `THUMB_RESIZE/{id}_{name}.png` (max 2008 x 1417, 300 dpi); raster previews are rendered
  with rasterio, so large or float GeoTIFFs are fine;
* geometries are reprojected with pyproj from the chunk CRS to the SRID declared in
  `geometry_columns`;
* publishing the same file twice raises `FileExistsError`; `overwrite=True` refreshes the
  file and previews and keeps the same `id_media`;
* media registration is a single transaction: if a preview fails nothing is left behind.

## Connections, sites and the demo database (0.3)

* `PyArchInit.connect()` reads `~/pyarchinit_5/pyarchinit_DB_folder/config.cfg` (PyArchInit 5) or
  `~/pyarchinit/...`, or `PYARCHINIT_HOME`. `connect(url="path.sqlite")`, `connect(url="postgresql://user:pw@host:5432/db?sslmode=allow")`
  and `connect(config_path=...)` are the other ways; `media_root=` sends media, thumbnails and
  resized copies to a folder of your choice instead of the PyArchInit ones (used by the tests).
* A site must exist in `site_table` for PyArchInit to show its records: `ensure_site(sito, nazione=..., comune=...)`
  creates the *scheda Sito* when missing, and every `publish_*` method calls it.
* `pyarchinit.demo_db.create_demo_database(home, size="large")` builds `demo.sqlite` with the
  table definitions of PyArchInit 5 (`pyarchinit5_schema.sql`, 60 tables, 21 geometry layers
  registered in EPSG:3004 when `mod_spatialite` is available): three sites, 73 units, polygons,
  spot heights, a section trace, pottery and finds for the demo site. Existing files are kept
  (`overwrite=True` to rebuild) and `config.cfg` is written only when absent, so the interface
  can create the demo inside a real PyArchInit installation without changing its settings.
* The bridge was exercised against real PyArchInit 5 databases (87 tables, 11 sites, 4820 unit
  polygons, 2779 media): reading sites, units, polygons, documentation, finds and media, and
  writing sites, unit polygons and documentation records.
