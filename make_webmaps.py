# Makes two web maps and puts them into frederick_growth.html
#   1. Housing change, 1990 to 2020 (census tracts and city block groups)
#   2. Change in summer greenness from Landsat
# Run it again any time. It replaces the old maps instead of adding more.
# Uses geopandas, rasterio, numpy, pandas and pillow (pillow comes with matplotlib).

import base64
import html
import io
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from PIL import Image
from rasterio.warp import Resampling, calculate_default_transform, reproject, transform_bounds

# ------------------------------------------------------------------ settings
FOLDER = Path(r"C:\Users\Teacher\Documents\AppDevelopment\Frederick_Development")
PAGE = FOLDER / "frederick_growth.html"
START, END = 1990, 2020                       # must match the housing CSV files
BEFORE = [1995, 1996, 1997]                   # years averaged for greenness
AFTER = [2023, 2024, 2025]
HIDE_BELOW = 0.10                             # greenness changes smaller than this are see through

# Street map background. False uses Esri's gray map, which needs no key.
# True uses CARTO with the key saved in carto_key.txt. The key ends up inside the
# page, so set this back to False and run again before pushing to GitHub.
USE_CARTO = False

COLORS = ["#8073ac", "#ffffcc", "#fed976", "#fd8d3c", "#e31a1c", "#800026"]
BREAKS = {
    "tract_change": [0, 250, 500, 1000, 2000],
    "block_change": [0, 50, 150, 300, 600],
    "percent": [0, 25, 50, 100, 200],
}


# ---------------------------------------------------------- 1. housing layers
def load_areas(zip_name, csv_name, id_fields):
    """Join a census shapefile to one of the housing change tables."""
    shapes = gpd.read_file(FOLDER / zip_name)
    shapes["GISJOIN"] = "G2400210" + shapes[id_fields].agg("".join, axis=1)
    table = pd.read_csv(FOLDER / csv_name)
    return shapes.merge(table, on="GISJOIN").to_crs("EPSG:32618")


def to_geojson(areas, names):
    """Keep only what the map needs, in latitude and longitude."""
    small = gpd.GeoDataFrame({
        "name": names,
        "start": areas[f"CM7AA{START}"].round(),
        "end": areas[f"CM7AA{END}"].round(),
        "change": areas["change"].round(),
        "percent": areas["pct_change"].round(),
    }, geometry=areas.geometry.simplify(8), crs=areas.crs).to_crs("EPSG:4326")
    small.geometry = small.geometry.set_precision(0.00001)
    return json.loads(small.to_json())


cities = gpd.read_file(FOLDER / "Municipalities (1)" / "Municipalities.shp").to_crs("EPSG:32618")
city = cities[cities["MUNIC"].str.strip() == "Frederick City"]

tracts = load_areas("tl_2010_24021_tract10.zip", "housing_change_by_tract.csv", ["TRACTCE10"])
blocks = load_areas("tl_2010_24021_bg10.zip", "housing_change_city_by_block_group.csv",
                    ["TRACTCE10", "BLKGRPCE10"])
blocks = gpd.clip(blocks, city, keep_geom_type=True)
print(f"Housing: {len(tracts)} tracts and {len(blocks)} block groups")

limits = gpd.GeoDataFrame({"name": cities["MUNIC"]}, geometry=cities.simplify(8),
                          crs=cities.crs).to_crs("EPSG:4326")
limits.geometry = limits.geometry.set_precision(0.00001)

housing_data = {
    "tracts": to_geojson(tracts, "Census tract " + tracts["NAME10"]),
    "blocks": to_geojson(blocks, "Tract " + blocks["TRACTCE10"].str.lstrip("0").str[:4]
                         + blocks["TRACTCE10"].str[4:].radd(".").replace(".00", "")
                         + ", block group " + blocks["BLKGRPCE10"]),
    "limits": json.loads(limits.to_json()),
    "breaks": BREAKS, "colors": COLORS, "years": [START, END],
}


# -------------------------------------------------------- 2. greenness picture
def average_ndvi(years):
    layers, grid = [], None
    for path in sorted(FOLDER.glob("Frederick_bands_*.tif")):
        with rasterio.open(path) as src:
            number = {name: i for i, name in enumerate(src.descriptions, start=1)}
            for year in years:
                if f"red_{year}" not in number:
                    continue
                red = src.read(number[f"red_{year}"]).astype("float32")
                nir = src.read(number[f"nir_{year}"]).astype("float32")
                red[red <= 0] = np.nan
                nir[nir <= 0] = np.nan
                layers.append((nir - red) / (nir + red))
                grid = (src.crs, src.transform, src.width, src.height, src.bounds)
    if len(layers) != len(years):
        raise SystemExit(f"Could not find all of these years in the tif files: {years}")
    return sum(layers) / len(layers), grid


print("Reading satellite images...")
before, grid = average_ndvi(BEFORE)
after, _ = average_ndvi(AFTER)
change = after - before

# Web maps use the EPSG:3857 projection, so the picture has to use it too
crs, transform, width, height, bounds = grid
new_transform, new_width, new_height = calculate_default_transform(
    crs, "EPSG:3857", width, height, *bounds)
web = np.full((new_height, new_width), np.nan, dtype="float32")
reproject(change, web, src_transform=transform, src_crs=crs, src_nodata=np.nan,
          dst_transform=new_transform, dst_crs="EPSG:3857", dst_nodata=np.nan,
          resampling=Resampling.nearest)

# Color classes: 0 is see through, then brown to teal
STEPS = [-9, -0.3, -0.2, -HIDE_BELOW, HIDE_BELOW, 0.2, 0.3, 9]
SHADES = ["#543005", "#a6611a", "#dfc27d", None, "#80cdc1", "#35978f", "#003c30"]
classes = np.zeros(web.shape, dtype="uint8")
palette = [0, 0, 0]
index = 0
for low, high, shade in zip(STEPS[:-1], STEPS[1:], SHADES):
    if shade is None:
        continue
    index += 1
    classes[(web >= low) & (web < high)] = index
    palette += [int(shade[i:i + 2], 16) for i in (1, 3, 5)]
picture = Image.fromarray(classes, mode="P")
picture.putpalette(palette + [0] * (768 - len(palette)))
buffer = io.BytesIO()
picture.save(buffer, "PNG", transparency=0, optimize=True)

left, top = new_transform.c, new_transform.f
right = left + new_transform.a * new_width
bottom = top + new_transform.e * new_height
west, south, east, north = transform_bounds("EPSG:3857", "EPSG:4326", left, bottom, right, top)
green_data = {
    "image": "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode(),
    "bounds": [[south, west], [north, east]],
    "limits": housing_data["limits"],
    "legend": [["#543005", "Much less green"], ["#a6611a", "Less green"],
               ["#dfc27d", "A little less green"], ["#80cdc1", "A little greener"],
               ["#35978f", "Greener"], ["#003c30", "Much greener"]],
}

# ------------------------------------------------------------ 3. map template
TEMPLATE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>__TITLE__</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.css">
<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.js"></script>
<style>
html,body{height:100%;margin:0;font:14px Verdana,Geneva,sans-serif;color:#222}
body{display:flex;flex-direction:column}
#bar{padding:8px 0;display:flex;flex-wrap:wrap;gap:6px 18px;align-items:center}
#map{flex:1;min-height:0;border:1px solid #999}
select{font:inherit;padding:4px;max-width:100%}
.key{background:#fff;padding:8px 10px;border:1px solid #999;line-height:1.6;font-size:12px}
.key i{display:inline-block;width:14px;height:12px;margin-right:6px;border:1px solid #888;vertical-align:middle}
.leaflet-tooltip{font:13px/1.5 Verdana,Geneva,sans-serif}
</style></head><body><div id="bar">__BAR__</div><div id="map"></div><script>
if (!window.L) document.getElementById('map').textContent = 'This map needs an internet connection.';
const DATA = __DATA__;
const map = L.map('map', {scrollWheelZoom: false}).setView([39.47, -77.40], 10);
const plain = __STREETS__;
const photo = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
  {maxZoom: 19, attribution: 'Imagery &copy; Esri and its data providers'});
map.createPane('lines').style.zIndex = 450;
map.getPane('lines').style.pointerEvents = 'none';
const limits = L.geoJSON(DATA.limits, {pane: 'lines', interactive: false,
  style: {color: '#000', weight: 1, fill: false}}).addTo(map);
L.control.scale().addTo(map);
const key = L.control({position: 'bottomright'});
key.onAdd = () => L.DomUtil.create('div', 'key');
key.addTo(map);
function setKey(rows) {
  key.getContainer().innerHTML = rows.map(r => '<i style="background:' + r[0] + '"></i>' + r[1]).join('<br>');
}
__SCRIPT__
</script></body></html>"""

if USE_CARTO:
    carto_key = (FOLDER / "carto_key.txt").read_text().strip()
    STREETS = ("L.tileLayer('https://basemaps.cartocdn.com/rastertiles/light_all/{z}/{x}/{y}{r}.png?key="
               + carto_key + "', {maxZoom: 19, "
               "attribution: '&copy; OpenStreetMap contributors &copy; CARTO'})")
else:
    ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_"
    STREETS = "L.layerGroup([" + ", ".join(
        f"L.tileLayer('{ESRI}{part}/MapServer/tile/{{z}}/{{y}}/{{x}}', {{maxZoom: 19, "
        "maxNativeZoom: 16, attribution: 'Map &copy; Esri and its data providers'})"
        for part in ("Base", "Reference")) + "])"

HOUSING_BAR = """<label>Show <select id="view">
<option value="tracts,change,tract_change">Homes added by census tract</option>
<option value="tracts,percent,percent">Percent change by census tract</option>
<option value="blocks,change,block_change">Homes added by block group, Frederick City</option>
<option value="blocks,percent,percent">Percent change by block group, Frederick City</option>
</select></label><span>Point at or tap an area to see its numbers.</span>"""

HOUSING_SCRIPT = """
plain.addTo(map);
L.control.layers({'Street map': plain, 'Satellite photo': photo}, {'City and town limits': limits}).addTo(map);
const n = v => Math.abs(v).toLocaleString('en-US');
let layer, lastArea;
function draw() {
  const [area, field, kind] = document.getElementById('view').value.split(',');
  const breaks = DATA.breaks[kind], unit = field === 'percent' ? '%' : '';
  const color = v => v === null ? '#ccc' : DATA.colors[breaks.filter(b => v >= b).length];
  if (layer) layer.remove();
  layer = L.geoJSON(DATA[area], {
    style: f => ({fillColor: color(f.properties[field]), fillOpacity: 0.75, color: '#fff', weight: 1}),
    onEachFeature: (f, l) => {
      const p = f.properties;
      const word = p.change < 0 ? 'Lost ' : 'Added ';
      const pct = !p.percent ? '' : ' (' + (p.percent < 0 ? 'down ' : 'up ') + n(p.percent) + '%)';
      l.bindTooltip('<b>' + p.name + '</b><br>' + DATA.years[0] + ': ' + n(p.start) + ' homes<br>' +
        DATA.years[1] + ': ' + n(p.end) + ' homes<br>' + word + n(p.change) + pct, {sticky: true});
      l.on('mouseover', () => l.setStyle({weight: 3, color: '#222'}).bringToFront());
      l.on('mouseout', () => layer.resetStyle(l));
    }
  }).addTo(map);
  const values = DATA[area].features.map(f => f.properties[field]);
  const low = Math.min(...values.filter(v => v !== null));
  const rows = [[DATA.colors[0], low < -1 ? 'Lost 1 to ' + n(low) + unit : low < 0 ? 'Lost 1' + unit : 'Lost homes (none)']];
  breaks.forEach((b, i) => rows.push([DATA.colors[i + 1], i + 1 < breaks.length
    ? n(b) + ' to ' + n(breaks[i + 1] - 1) + unit : n(b) + unit + ' or more']));
  if (values.includes(null)) rows.push(['#ccc', 'No data']);
  setKey(rows);
  if (area !== lastArea) map.fitBounds(layer.getBounds());
  lastArea = area;
}
document.getElementById('view').onchange = draw;
draw();
L.circleMarker([39.4217, -77.4112], {radius: 6, color: '#000', weight: 2, fillColor: '#fff', fillOpacity: 1, pane: 'markerPane'})
  .addTo(map).bindTooltip('Former site of the John Hanson and Roger Brooke Taney apartments (approximate)');
"""

GREEN_BAR = """<label>Strength <input id="fade" type="range" min="0" max="100" value="80"></label>
<label>Go to <select id="place">
<option value="">Whole county</option>
<option value="39.4143,-77.4105,14">Downtown Frederick</option>
<option value="39.4450,-77.3950,13">North side of Frederick City</option>
<option value="39.3700,-77.4200,13">Ballenger Creek</option>
<option value="39.3310,-77.3540,14">Urbana</option>
</select></label>"""

GREEN_SCRIPT = """
photo.addTo(map);
L.control.layers({'Satellite photo': photo, 'Street map': plain}, {'City and town limits': limits}).addTo(map);
const overlay = L.imageOverlay(DATA.image, DATA.bounds, {opacity: 0.8, alt: 'Change in greenness'}).addTo(map);
limits.setStyle({color: '#fff'});
map.on('baselayerchange', e => limits.setStyle({color: e.name === 'Street map' ? '#000' : '#fff'}));
overlay.getElement().style.imageRendering = 'pixelated';
document.getElementById('fade').oninput = e => overlay.setOpacity(e.target.value / 100);
document.getElementById('place').onchange = e => {
  const v = e.target.value.split(',').map(Number);
  if (v.length === 3) map.setView([v[0], v[1]], v[2]); else map.fitBounds(DATA.bounds);
};
setKey(DATA.legend);
map.fitBounds(DATA.bounds);
"""


def build(title, bar, script, data):
    text = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    return (TEMPLATE.replace("__STREETS__", STREETS).replace("__TITLE__", title).replace("__BAR__", bar)
            .replace("__SCRIPT__", script).replace("__DATA__", text))


maps = {
    "HOUSING": build("Housing change in Frederick County", HOUSING_BAR, HOUSING_SCRIPT, housing_data),
    "GREENNESS": build("Change in greenness in Frederick County", GREEN_BAR, GREEN_SCRIPT, green_data),
}
(FOLDER / "webmap_housing.html").write_text(maps["HOUSING"], encoding="utf-8")
(FOLDER / "webmap_greenness.html").write_text(maps["GREENNESS"], encoding="utf-8")

# ---------------------------------------------------- 4. put them in the page
page = PAGE.read_text(encoding="utf-8")
for name, content in maps.items():
    first, last = f"<!-- {name} MAP -->", f"<!-- END {name} MAP -->"
    if first not in page or last not in page:
        raise SystemExit(f"{PAGE.name} has no spot for the {name.lower()} map. "
                         "Use the newest copy of the page.")
    title = "Interactive map of housing change" if name == "HOUSING" else "Interactive map of greenness"
    frame = (f'<iframe title="{title}" loading="lazy" style="width:100%;height:620px;border:0" '
             f'srcdoc="{html.escape(content)}"></iframe>')
    page = page[:page.index(first) + len(first)] + frame + page[page.index(last):]
PAGE.write_text(page, encoding="utf-8")
print(f"Done. Open {PAGE.name} to see the maps.")
