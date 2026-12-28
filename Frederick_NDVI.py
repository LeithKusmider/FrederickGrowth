# Change in NDVI over time, Frederick County, MD
# First time only:  pip install numpy matplotlib rasterio geopandas

from pathlib import Path
import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import rasterio

FOLDER = Path(r"C:\Users\Teacher\Documents\AppDevelopment\Frederick_Development")
CITIES = FOLDER / "Municipalities (1)" / "Municipalities.shp"

# 1. Calculate NDVI for every year
ndvi = {}
for file in sorted(FOLDER.glob("Frederick_bands_*.tif")):
    with rasterio.open(file) as src:
        crs, bounds = src.crs, src.bounds
        band = {name: i for i, name in enumerate(src.descriptions, start=1)}
        for year in sorted({int(name.split("_")[1]) for name in band}):
            red = src.read(band[f"red_{year}"]).astype("float32")
            nir = src.read(band[f"nir_{year}"]).astype("float32")
            red[red <= 0] = np.nan      # no data
            nir[nir <= 0] = np.nan
            ndvi[year] = (nir - red) / (nir + red)
            print("Done:", year)

# 2. Change = average of the last 3 years minus average of the first 3 years
years = sorted(ndvi)
first, last = years[:3], years[-3:]
before = sum(ndvi[y] for y in first) / 3
after = sum(ndvi[y] for y in last) / 3
change = after - before

# 3. Draw the map and the chart
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 8), width_ratios=[3, 2],
                               layout="constrained")

picture = ax1.imshow(change, cmap="BrBG", vmin=-0.4, vmax=0.4,
                     extent=[bounds.left, bounds.right, bounds.bottom, bounds.top])
fig.colorbar(picture, ax=ax1, shrink=0.6, label="NDVI change (brown = less green)")
cities = gpd.read_file(CITIES).to_crs(crs)
cities.boundary.plot(ax=ax1, color="black", linewidth=0.3)     # very fine outline
ax1.set_title(f"NDVI change, {first[0]}-{first[-1]} to {last[0]}-{last[-1]}")
ax1.axis("off")

ax2.plot(years, [np.nanmean(ndvi[y]) for y in years], marker="o", color="darkgreen")
ax2.set_title("Average summer NDVI, whole county")
ax2.set_xlabel("Year")
ax2.set_ylabel("NDVI")
ax2.grid(alpha=0.3)

fig.savefig(FOLDER / "ndvi_change.png", dpi=300)
plt.show()