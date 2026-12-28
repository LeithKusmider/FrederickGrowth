# Change in housing units by census tract, Frederick County, MD

from pathlib import Path
from urllib.request import Request, urlopen
import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Patch

# ------------------------------------------------------------------ settings
FOLDER = Path(r"C:\Users\Teacher\Documents\AppDevelopment\Frederick_Development")
TABLE_FOLDER = FOLDER / "nhgis0020_csv"
CITIES = FOLDER / "Municipalities (1)" / "Municipalities.shp"

START = 1990                    # 1990, 2000, 2010 or 2020
END = 2020
COUNTY = "G2400210"             # NHGIS code for Frederick County, Maryland

# The table uses 2010 tract boundaries, so the map must too. This Census file
# holds only Frederick County. It is downloaded once, then reused.
TRACTS = FOLDER / "tl_2010_24021_tract10.zip"
TRACTS_URL = "https://www2.census.gov/geo/tiger/TIGER2010/TRACT/2010/tl_2010_24021_tract10.zip"

# 1. Load the county's 2010 tracts
if not TRACTS.exists():
    print("Downloading 2010 census tracts...")
    try:
        request = Request(TRACTS_URL, headers={"User-Agent": "Mozilla/5.0"})
        TRACTS.write_bytes(urlopen(request, timeout=120).read())
    except OSError as error:
        raise SystemExit(f"Could not download the tracts ({error}).\n"
                         f"Open this link in a browser and save the file in {FOLDER}:\n{TRACTS_URL}")
tracts = gpd.read_file(TRACTS).to_crs("EPSG:32618")
tracts["GISJOIN"] = COUNTY + tracts["TRACTCE10"]        # same code the table uses
print(f"Tracts in Frederick County: {len(tracts)}")

# 2. Load the housing table (CM7 = total housing units, standardized to 2010)
csv_files = [f for f in TABLE_FOLDER.glob("*.csv") if "tract" in f.name]
if len(csv_files) != 1:
    raise SystemExit(f"Expected one tract CSV in {TABLE_FOLDER}, found {len(csv_files)}")
table = pd.read_csv(csv_files[0], dtype=str, encoding="latin-1")
join = "GISJOIN"
start, end = f"CM7AA{START}", f"CM7AA{END}"
table = table.loc[table[join].str.startswith(COUNTY, na=False), [join, start, end]]
table[[start, end]] = table[[start, end]].apply(pd.to_numeric, errors="coerce")

# 3. Join them and create the change fields
tracts = tracts.merge(table, on=join, how="left")
tracts["change"] = tracts[end] - tracts[start]
tracts["pct_change"] = tracts["change"] / tracts[start].where(tracts[start] > 0) * 100

missing = tracts["change"].isna().sum()
print(f"Tracts with a change value: {len(tracts) - missing}")
print(f"Tracts with no match: {missing}")
print(f"County total: {tracts[start].sum():,.0f} in {START}, {tracts[end].sum():,.0f} in {END}")
tracts[["GISJOIN", start, end, "change", "pct_change"]].to_csv(
    FOLDER / "housing_change_by_tract.csv", index=False)

# 4. Draw the maps
COLORS = ["#8073ac", "#ffffcc", "#fed976", "#fd8d3c", "#e31a1c", "#800026"]
MAPS = [
    ("change", "Housing units added", [0, 250, 500, 1000, 2000],
     ["Loss", "0 to 249", "250 to 499", "500 to 999", "1,000 to 1,999", "2,000 or more"]),
    ("pct_change", "Percent change", [0, 25, 50, 100, 200],
     ["Loss", "0 to 24%", "25 to 49%", "50 to 99%", "100 to 199%", "200% or more"]),
]
cities = gpd.read_file(CITIES).to_crs(tracts.crs)

fig, axes = plt.subplots(1, 2, figsize=(16, 9), layout="constrained")
fig.get_layout_engine().set(rect=(0, 0.1, 1, 0.9))       # leave room for the legends
for ax, (field, title, breaks, labels) in zip(axes, MAPS):
    groups = pd.cut(tracts[field], [-float("inf"), *breaks, float("inf")],
                    right=False, labels=COLORS).astype(object)
    tracts.plot(ax=ax, color=groups.where(groups.notna(), "lightgray"),
                edgecolor="white", linewidth=0.5)
    cities.boundary.plot(ax=ax, color="black", linewidth=0.4)
    legend = [Patch(facecolor=c, edgecolor="gray", label=t) for c, t in zip(COLORS, labels)]
    if tracts[field].isna().any():
        legend.append(Patch(facecolor="lightgray", edgecolor="gray", label="No data"))
    ax.legend(handles=legend, title=title, loc="upper center",
              bbox_to_anchor=(0.5, 0), ncols=4, fontsize=8)
    ax.set_title(f"{title}, {START} to {END}")
    ax.axis("off")
fig.suptitle("Change in housing units by census tract, Frederick County, MD", fontsize=15)

fig.savefig(FOLDER / "housing_change_county.png", dpi=300, bbox_inches="tight")
plt.show()