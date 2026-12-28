# Change in housing units by block group, Frederick City, MD

from pathlib import Path
from urllib.request import Request, urlopen
import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Patch

# ------------------------------------------------------------------ settings
FOLDER = Path(r"C:\Users\Teacher\Documents\AppDevelopment\Frederick_Development")
TABLE = FOLDER / "nhgis0017_csv" / "nhgis0017_ts_geog2010_blck_grp.csv"
CITIES = FOLDER / "Municipalities (1)" / "Municipalities.shp"
CITY = "Frederick City"
ROADS = FOLDER / "tl_2024_24021_roads.zip"     # from the NDVI city map; optional

START = 1990                    # 1990, 2000, 2010 or 2020
END = 2020
COUNTY = "G2400210"             # NHGIS code for Frederick County, Maryland

# The table uses 2010 block group boundaries, so the map must too. This Census file
# holds only Frederick County. It is downloaded once, then reused.
BLOCKS = FOLDER / "tl_2010_24021_bg10.zip"
BLOCKS_URL = "https://www2.census.gov/geo/tiger/TIGER2010/BG/2010/tl_2010_24021_bg10.zip"

# 1. Load the county's 2010 block groups
if not BLOCKS.exists():
    print("Downloading 2010 block groups...")
    try:
        request = Request(BLOCKS_URL, headers={"User-Agent": "Mozilla/5.0"})
        BLOCKS.write_bytes(urlopen(request, timeout=120).read())
    except OSError as error:
        raise SystemExit(f"Could not download the block groups ({error}).\n"
                         f"Open this link in a browser and save the file in {FOLDER}:\n{BLOCKS_URL}")
blocks = gpd.read_file(BLOCKS).to_crs("EPSG:32618")
blocks["GISJOIN"] = COUNTY + blocks["TRACTCE10"] + blocks["BLKGRPCE10"]   # same code the table uses

# 2. Load the housing table (CM7 = total housing units, standardized to 2010)
table = pd.read_csv(TABLE, dtype=str, encoding="latin-1")
join = "GISJOIN"
start, end = f"CM7AA{START}", f"CM7AA{END}"
if start not in table.columns or end not in table.columns:
    raise SystemExit(f"Could not find {start} and {end}. This table has:\n{list(table.columns)}")
table = table.loc[table[join].str.startswith(COUNTY, na=False), [join, start, end]]
table[[start, end]] = table[[start, end]].apply(pd.to_numeric, errors="coerce")

# 3. Join them and create the change fields
blocks = blocks.merge(table, on=join, how="left")
blocks["change"] = blocks[end] - blocks[start]
blocks["pct_change"] = blocks["change"] / blocks[start].where(blocks[start] > 0) * 100

# 4. Clip to the city
cities = gpd.read_file(CITIES).to_crs(blocks.crs)
city = cities[cities["MUNIC"].str.strip() == CITY]
if city.empty:
    raise SystemExit(f"'{CITY}' not found. Choices: {sorted(cities['MUNIC'].dropna())}")
full_area = blocks.area
blocks = gpd.clip(blocks, city, keep_geom_type=True)
blocks["pct_in_city"] = blocks.area / full_area.loc[blocks.index] * 100
blocks = blocks[blocks["pct_in_city"] >= 1].copy()      # drop slivers along the edge

print(f"Block groups in the city: {len(blocks)}")
print(f"  partly outside the city: {(blocks['pct_in_city'] < 99).sum()}")
print(f"  with no match in the table: {blocks['change'].isna().sum()}")
blocks[["GISJOIN", start, end, "change", "pct_change", "pct_in_city"]].to_csv(
    FOLDER / "housing_change_city_by_block_group.csv", index=False)

# 5. Draw the maps
COLORS = ["#8073ac", "#ffffcc", "#fed976", "#fd8d3c", "#e31a1c", "#800026"]
MAPS = [
    ("change", "Housing units added", [0, 50, 150, 300, 600],
     ["Loss", "0 to 49", "50 to 149", "150 to 299", "300 to 599", "600 or more"]),
    ("pct_change", "Percent change", [0, 25, 50, 100, 200],
     ["Loss", "0 to 24%", "25 to 49%", "50 to 99%", "100 to 199%", "200% or more"]),
]
roads = None
if ROADS.exists():
    roads = gpd.clip(gpd.read_file(ROADS).to_crs(blocks.crs), city)
    roads = roads[roads["MTFCC"].isin(["S1100", "S1200"])]      # highways, main roads

fig, axes = plt.subplots(1, 2, figsize=(16, 9), layout="constrained")
fig.get_layout_engine().set(rect=(0, 0.1, 1, 0.9))       # leave room for the legends
for ax, (field, title, breaks, labels) in zip(axes, MAPS):
    values = blocks[field].round()                   # whole homes, whole percents
    unit = "%" if field == "pct_change" else ""
    lowest = values.min()
    if lowest < -1:
        labels[0] = f"{lowest:,.0f} to -1{unit}"      # biggest loss to smallest loss
    elif lowest == -1:
        labels[0] = f"-1{unit}"
    else:
        labels[0] = "Below 0 (none)"
    groups = pd.cut(values, [-float("inf"), *breaks, float("inf")],
                    right=False, labels=COLORS).astype(object)
    blocks.plot(ax=ax, color=groups.where(groups.notna(), "lightgray"),
                edgecolor="white", linewidth=0.5)
    if roads is not None and len(roads):
        roads.plot(ax=ax, color="dimgray", linewidth=0.7)
    city.boundary.plot(ax=ax, color="black", linewidth=0.4)
    legend = [Patch(facecolor=c, edgecolor="gray", label=t) for c, t in zip(COLORS, labels)]
    if blocks[field].isna().any():
        legend.append(Patch(facecolor="lightgray", edgecolor="gray", label="No data"))
    ax.legend(handles=legend, title=title, loc="upper center",
              bbox_to_anchor=(0.5, 0), ncols=4, fontsize=8)
    ax.set_title(f"{title}, {START} to {END}")
    ax.axis("off")
fig.suptitle("Change in housing units by block group, Frederick City, MD", fontsize=15)

fig.savefig(FOLDER / "housing_change_city.png", dpi=300, bbox_inches="tight")
plt.show()