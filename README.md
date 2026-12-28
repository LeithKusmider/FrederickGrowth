# Frederick County Growth

This project looks at where Frederick County, Maryland has grown since 1990. It uses census housing counts and Landsat satellite images.

The county went from 54,872 homes in 1990 to 103,493 in 2020. Most of that growth was in the suburbs and around the edges of Frederick City. Downtown gained only 177 homes. It lost housing in the 2000s and gained it back in the 2010s.

Open `frederick_growth.html` to see the maps and read more. The interactive maps need an internet connection.

## Scripts

* `Frederick_NDVI.py` and `FrederickCity_NDVI.py` map changes in greenness
* `HousingChange_Frederick.py` and `HousingChange_FrederickCity.py` map changes in housing
* `make_webmaps.py` builds the interactive maps and adds them to the page

To run them, change the `FOLDER` path at the top of each script to match your computer.

## Data

Housing counts are from IPUMS NHGIS. Boundaries and roads are from the US Census Bureau. Satellite images are from Landsat through Google Earth Engine.
