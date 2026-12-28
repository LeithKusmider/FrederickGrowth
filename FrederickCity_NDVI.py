# Change in NDVI over time, clipped to Frederick City

from pathlib import Path
from urllib.request import Request, urlopen
import geopandas as gpd
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.mask import mask
from rasterio.plot import plotting_extent
from shapely.geometry import Point

FOLDER = Path(r"C:\Users\Teacher\Documents\AppDevelopment\Frederick_Development")
CITIES = FOLDER / "Municipalities (1)" / "Municipalities.shp"
CITY = "Frederick City"

# Streets come from the US Census. The file is downloaded once, then reused.
ROADS = FOLDER / "tl_2024_24021_roads.zip"
ROADS_URL = "https://www2.census.gov/geo/tiger/TIGER2024/ROADS/tl_2024_24021_roads.zip"

MAX_ROAD_LABELS = 12        # how many main roads to name (0 = none)
LABEL_SPACING = 800         # smallest gap between labels, in meters

# Your own labels: "name": (latitude, longitude). Add or delete lines freely.
# To get the numbers, right-click a spot in Google Maps and click the coordinates.
PLACES = {
    "Downtown": (39.4143, -77.4105),
    "Fort Detrick": (39.4353, -77.4275),
    "Airport": (39.4176, -77.3743),
}
MOVE_UP = {"Downtown": .30}     # move a label up by this many inches (minus = down)

PLACE_TEXT_SIZE = 8
ROAD_TEXT_SIZE = 5.5

# 1. Get just Frederick City from the shapefile
cities = gpd.read_file(CITIES)
city = cities[cities["MUNIC"].str.strip() == CITY]
if city.empty:
    raise SystemExit(f"'{CITY}' not found. Choices: {sorted(cities['MUNIC'].dropna())}")

# 2. Clip each year to the city and calculate NDVI
ndvi = {}
for file in sorted(FOLDER.glob("Frederick_bands_*.tif")):
    with rasterio.open(file) as src:
        city = city.to_crs(src.crs)
        band = {name: i for i, name in enumerate(src.descriptions, start=1)}
        for year in sorted({int(name.split("_")[1]) for name in band}):
            clipped, transform = mask(src, city.geometry, crop=True,
                                      indexes=[band[f"red_{year}"], band[f"nir_{year}"]])
            red, nir = clipped.astype("float32")
            red[red <= 0] = np.nan      # outside the city, or no data
            nir[nir <= 0] = np.nan
            ndvi[year] = (nir - red) / (nir + red)
            print("Done:", year)

# 3. Change = average of the last 3 years minus average of the first 3 years
years = sorted(ndvi)
first, last = years[:3], years[-3:]
before = sum(ndvi[y] for y in first) / 3
after = sum(ndvi[y] for y in last) / 3
change = after - before

# 4. Get the streets inside the city
if not ROADS.exists():
    print("Downloading streets...")
    try:
        request = Request(ROADS_URL, headers={"User-Agent": "Mozilla/5.0"})
        ROADS.write_bytes(urlopen(request, timeout=120).read())
    except OSError as error:
        raise SystemExit(f"Could not download the streets ({error}).\n"
                         f"Open this link in a browser and save the file in {FOLDER}:\n{ROADS_URL}")
roads = gpd.clip(gpd.read_file(ROADS).to_crs(city.crs), city)
main_roads = roads[roads["MTFCC"].isin(["S1100", "S1200"])]    # highways, main roads
streets = roads[roads["MTFCC"] == "S1400"]                     # local streets

# 5. Draw the map and the chart
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 8), width_ratios=[3, 2],
                               layout="constrained")

picture = ax1.imshow(change, cmap="BrBG", vmin=-0.4, vmax=0.4,
                     extent=plotting_extent(change, transform))
fig.colorbar(picture, ax=ax1, shrink=0.6, label="NDVI change (brown = less green)")
city.boundary.plot(ax=ax1, color="black", linewidth=0.3)       # very fine outline
if len(streets):
    streets.plot(ax=ax1, color="gray", linewidth=0.2)
if len(main_roads):
    main_roads.plot(ax=ax1, color="black", linewidth=0.8)

halo = [pe.withStroke(linewidth=2.5, foreground="white")]      # keeps text readable
used = []                                                      # label positions so far

# Place labels
if PLACES:
    fig.draw_without_rendering()                               # settle the map's size
    map_height = ax1.get_window_extent().height / fig.dpi      # in inches
    bottom, top = ax1.get_ylim()
    meters_per_inch = (top - bottom) / map_height
    lats, lons = zip(*PLACES.values())
    points = gpd.GeoSeries(gpd.points_from_xy(lons, lats), crs="EPSG:4326").to_crs(city.crs)
    for name, point in zip(PLACES, points):
        if city.intersects(point).any():
            y = point.y + MOVE_UP.get(name, 0) * meters_per_inch
            ax1.text(point.x, y, name, fontsize=PLACE_TEXT_SIZE, fontweight="bold",
                     ha="center", va="center", path_effects=halo, zorder=5)
            used.append(Point(point.x, y))

# Road labels: longest roads first, skipping any that would crowd another label
named = main_roads.dropna(subset=["FULLNAME"]).dissolve("FULLNAME")
named = named.loc[named.length.sort_values(ascending=False).index]
count = 0
for name, shape in named.geometry.items():
    if count >= MAX_ROAD_LABELS:
        break
    pieces = sorted(getattr(shape, "geoms", [shape]), key=lambda g: g.length)
    for fraction in (0.5, 0.25, 0.75):          # try the middle, then either side
        point = pieces[-1].interpolate(fraction, normalized=True)
        if all(point.distance(other) > LABEL_SPACING for other in used):
            ax1.text(point.x, point.y, name, fontsize=ROAD_TEXT_SIZE, ha="center", va="center",
                     path_effects=halo, zorder=4)
            used.append(point)
            count += 1
            break
ax1.set_title(f"{CITY}: NDVI change, {first[0]}-{first[-1]} to {last[0]}-{last[-1]}")
ax1.axis("off")

ax2.plot(years, [np.nanmean(ndvi[y]) for y in years], marker="o", color="darkgreen")
ax2.set_title(f"Average summer NDVI, {CITY}")
ax2.set_xlabel("Year")
ax2.set_ylabel("NDVI")
ax2.grid(alpha=0.3)

fig.savefig(FOLDER / "frederick_city_ndvi_change.png", dpi=300)
plt.show()