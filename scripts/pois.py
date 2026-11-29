#!/usr/bin/env python3
"""Count Overture Maps places around HEI headquarters (runs on GitHub Actions).

Input : source/hei_coordinates.csv (node_id, lat, lon) on the data branch
Output: source/pois_overture.parquet  (node_id, group, n_250m, n_1000m) + source/pois_release.txt
Categories (Overture 'categories.primary') are grouped as in the 2020 release: Bar, Food, Culture, Green.
"""
import os
import subprocess
import sys
from pathlib import Path

import duckdb

SRC = Path(os.environ.get("ERASMUS_SOURCE_DIR", "databranch/source"))
rel = sys.argv[1] if len(sys.argv) > 1 else None
if not rel:
    out = subprocess.run(["aws", "s3", "ls", "--no-sign-request", "s3://overturemaps-us-west-2/release/"],
                         capture_output=True, text=True).stdout
    rels = sorted(l.split()[-1].strip("/") for l in out.splitlines() if l.strip().startswith("PRE"))
    rel = rels[-1]
print("Overture release:", rel, flush=True)
con = duckdb.connect()
for ext in ("httpfs", "spatial"):
    con.execute(f"INSTALL {ext}; LOAD {ext};")
con.execute("SET s3_region='us-west-2'; SET memory_limit='12GB'; SET threads=4;")
con.execute(f"CREATE TABLE h AS SELECT node_id, lat, lon FROM read_csv_auto('{SRC/'hei_coordinates.csv'}') "
            "WHERE lat IS NOT NULL AND lon IS NOT NULL")
grp = """CASE
  WHEN cat IN ('bar','pub','beer_bar','wine_bar','cocktail_bar','night_club','sports_bar','lounge','beer_garden',
               'brewery','irish_pub','dance_club','karaoke','hookah_bar','gastropub') THEN 'Bar'
  WHEN cat LIKE '%restaurant%' OR cat IN ('cafe','coffee_shop','bakery','fast_food_restaurant','sandwich_shop',
               'pizza_restaurant','ice_cream_shop','food_court','tea_room','bistro','brasserie','delicatessen',
               'kebab_restaurant','burger_restaurant','donut_shop','juice_bar','cafeteria','food_truck') THEN 'Food'
  WHEN cat IN ('museum','art_museum','history_museum','science_museum','art_gallery','theatre','theater',
               'performing_arts_theater','cinema','movie_theater','library','public_library','concert_hall',
               'music_venue','opera_and_ballet','cultural_center','arts_and_entertainment','planetarium',
               'comedy_club','jazz_and_blues','cultural_center','monument','landmark_and_historical_building') THEN 'Culture'
  WHEN cat IN ('park','garden','botanical_garden','national_park','nature_reserve','dog_park','forest',
               'state_park','urban_park','playground','beach','lake','hiking_trail') THEN 'Green'
  ELSE NULL END"""
src = f"read_parquet('s3://overturemaps-us-west-2/release/{rel}/theme=places/type=place/*', hive_partitioning=1)"
schema = con.execute(f"DESCRIBE SELECT * FROM {src} LIMIT 1").df()
print(schema[["column_name", "column_type"]].to_string(), flush=True)
types = dict(zip(schema.column_name, schema.column_type))
if "categories" in types and "primary" in types["categories"]:
    catexpr = "categories['primary']"
elif "taxonomy" in types:
    catexpr = "taxonomy['primary']"
elif "basic_category" in types:
    catexpr = "basic_category"
else:
    raise SystemExit("no category column")
print("category expression:", catexpr, flush=True)
con.execute(f"""
CREATE TABLE p AS
SELECT cat, lat, lon FROM (
  SELECT {catexpr} AS cat, (bbox.ymin+bbox.ymax)/2 AS lat, (bbox.xmin+bbox.xmax)/2 AS lon
  FROM {src}
  WHERE bbox.xmin BETWEEN -32 AND 50 AND bbox.ymin BETWEEN 26 AND 72
) WHERE ({grp.replace('cat', 'cat')}) IS NOT NULL
""")
print("places kept:", con.execute("SELECT count(*) FROM p").fetchone()[0], flush=True)
con.execute(f"ALTER TABLE p ADD COLUMN grp VARCHAR; UPDATE p SET grp = {grp};")
res = con.execute("""
WITH j AS (
  SELECT h.node_id, p.grp,
         2*6371008.8*asin(sqrt(pow(sin(radians(p.lat-h.lat)/2),2) + cos(radians(h.lat))*cos(radians(p.lat))*pow(sin(radians(p.lon-h.lon)/2),2))) AS dist
  FROM h JOIN p ON p.lat BETWEEN h.lat-0.0095 AND h.lat+0.0095
               AND p.lon BETWEEN h.lon-0.0095/cos(radians(h.lat)) AND h.lon+0.0095/cos(radians(h.lat))
)
SELECT node_id, grp AS "group", sum(CASE WHEN dist<=250 THEN 1 ELSE 0 END) AS n_250m,
       sum(CASE WHEN dist<=1000 THEN 1 ELSE 0 END) AS n_1000m
FROM j GROUP BY 1,2 ORDER BY 1,2
""").df()
res.to_parquet(SRC / "pois_overture.parquet", index=False)
(SRC / "pois_release.txt").write_text(rel + "\n")
print(res.groupby("group")[["n_250m", "n_1000m"]].describe().round(1))
