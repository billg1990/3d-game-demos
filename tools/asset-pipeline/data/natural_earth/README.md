# Natural Earth vector data (vendored)

Input for `planetgen/bodies/earth.py`: the real coastlines, lakes, rivers and ice outlines of
Earth. Vendored so that generation works offline.

- Project: Natural Earth, https://www.naturalearthdata.com, 1:50m scale
- Source repository: https://github.com/nvkelso/natural-earth-vector, tag v5.1.2,
  commit `f1890d9f152c896d250a77557a5751a93d494776`
- URL of each file: `https://raw.githubusercontent.com/nvkelso/natural-earth-vector/f1890d9f152c896d250a77557a5751a93d494776/geojson/<name>.geojson`
- The files are unmodified except for `gzip -9 -n`.

## License

Public domain. From the repository's `LICENSE.md`: "Everything here is public domain. [...] All
versions of Natural Earth raster + vector map data found on this website are in the public domain.
You may use the maps in any manner, including modifying the content and design, electronic
dissemination, and offset printing. [...] No permission is needed to use Natural Earth. Crediting
the authors is unnecessary."

Suggested (optional) credit: "Made with Natural Earth."

## Files

sha256 is that of the uncompressed GeoJSON, as downloaded.

| file | used for | sha256 |
|---|---|---|
| `ne_50m_land.geojson.gz` | land mask | `e874b27a51d146452be360cafb3cc50c86001074a67d534113e6534682f9826b` |
| `ne_50m_lakes.geojson.gz` | lakes, salt pans | `d350b75978b26fe839b797c2c529b2fb8f47fb3983c03f4964e36d5df9378a52` |
| `ne_50m_rivers_lake_centerlines.geojson.gz` | large rivers, green valleys, night lights | `f286e0ce978fde999ca2d7a78c764be08542e19b63cded52b05c12d5173ccc51` |
| `ne_50m_glaciated_areas.geojson.gz` | glaciers and ice caps | `c7a097b4b8e0d360dc82c90ab20c34b78aa5939a5ec8ab157c18945938e9c0a7` |
| `ne_50m_antarctic_ice_shelves_polys.geojson.gz` | Ross, Ronne and other ice shelves | `fedf866d20e20e37d037fa19968b6d3022fbe5323fd8728527b0f0ddb547e790` |
