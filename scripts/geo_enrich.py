"""Geographic enrichment (runs on GitHub Actions, where the gazetteer and boundary services are reachable).

usage: python scripts/geo_enrich.py <geo_input.csv> <out_dir>

* kind=city  -> GeoNames (cities500) point for each (country, city) string: exact match of the normalised
               name, ASCII name or an alternate name within the country; ties broken by population.
* kind=inst  -> Nominatim point from the ECHE postal address (structured query; then postcode + city;
               then name + city), at most one request per second as required by the usage policy.
* every point (existing coordinates, gazetteer points, Nominatim points) -> NUTS 2021 and NUTS 2024
               codes by point-in-polygon on the GISCO 1:1 million boundaries (EPSG:4326).

Outputs: city_geocodes.parquet, inst_geocodes.parquet, nuts_points.parquet, geo_release.json
Only derived codes and coordinates are written; the boundary files are not redistributed.
"""
from __future__ import annotations

import io
import json
import re
import sys
import time
import unicodedata
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from shapely.geometry import Point, shape
from shapely.strtree import STRtree

UA = {"User-Agent": "erasmus-network/4.0 (https://github.com/ComplexSystemsIntelligence/erasmus-network; "
                    "janos@abonyilab.com)"}
GEONAMES = "https://download.geonames.org/export/dump/cities500.zip"
GISCO = "https://gisco-services.ec.europa.eu/distribution/v2/nuts/geojson/NUTS_RG_01M_{y}_4326_LEVL_3.geojson"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
EU2ISO = {"EL": "GR", "UK": "GB"}


def ascii_upper(s) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Za-z ]+", " ", s)).strip().upper()


def city_variants(city: str) -> list[str]:
    s = str(city)
    s = re.sub(r"(?i)\bcedex\b.*$", "", s)
    s = re.sub(r"\(.*?\)", " ", s)
    base = ascii_upper(s)
    out = [base]
    for sep in ["/", ",", " - ", "-"]:
        if sep in s:
            out += [ascii_upper(p) for p in s.split(sep)]
    toks = base.split()
    if len(toks) > 1:
        out += [toks[0], toks[-1], " ".join(toks[:2])]
    seen, res = set(), []
    for i, v in enumerate(out):
        if v and v not in seen and (i == 0 or len(v) >= 4):
            seen.add(v)
            res.append(v)
    return res


def load_geonames() -> dict:
    r = requests.get(GEONAMES, headers=UA, timeout=300)
    r.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(r.content))
    cols = ["geonameid", "name", "asciiname", "alternatenames", "lat", "lon", "fclass", "fcode", "cc", "cc2",
            "a1", "a2", "a3", "a4", "pop", "elev", "dem", "tz", "mod"]
    g = pd.read_csv(z.open("cities500.txt"), sep="\t", header=None, names=cols, usecols=range(19),
                    dtype={"alternatenames": str, "cc": str}, keep_default_na=False, quoting=3)
    idx: dict = {}
    for r in g.itertuples(index=False):
        names = {ascii_upper(r.name), ascii_upper(r.asciiname)}
        if r.alternatenames:
            names |= {ascii_upper(a) for a in r.alternatenames.split(",")[:60]}
        for n in names:
            if not n:
                continue
            k = (r.cc, n)
            cur = idx.get(k)
            if cur is None or r.pop > cur[3]:
                idx[k] = (r.geonameid, float(r.lat), float(r.lon), int(r.pop or 0), r.name)
    return idx


def geocode_cities(cities: pd.DataFrame, idx: dict) -> pd.DataFrame:
    out = []
    for r in cities.itertuples(index=False):
        cc = EU2ISO.get(r.country, r.country)
        hit, how = None, None
        for i, v in enumerate(city_variants(r.city)):
            h = idx.get((cc, v))
            if h is not None:
                hit, how = h, ("exact" if i == 0 else "variant")
                break
        out.append({"id": r.id, "country": r.country, "city": r.city,
                    "geonameid": hit[0] if hit else None, "lat": hit[1] if hit else np.nan,
                    "lon": hit[2] if hit else np.nan, "population": hit[3] if hit else None,
                    "gazetteer_name": hit[4] if hit else None, "match": how})
    return pd.DataFrame(out)


def nominatim(params: dict) -> dict | None:
    p = {"format": "jsonv2", "limit": 1, "addressdetails": 0, **params}
    for attempt in range(3):
        try:
            r = requests.get(NOMINATIM, params=p, headers=UA, timeout=60)
            time.sleep(1.1)
            if r.status_code == 200:
                js = r.json()
                return js[0] if js else None
            if r.status_code in (429, 503):
                time.sleep(30)
        except requests.RequestException:
            time.sleep(10)
    return None


def geocode_insts(insts: pd.DataFrame) -> pd.DataFrame:
    out = []
    for r in insts.itertuples(index=False):
        cc = EU2ISO.get(r.country, r.country).lower()
        tries = []
        if isinstance(r.street, str) and r.street.strip():
            tries.append(("address", {"street": r.street, "postalcode": r.postcode or "", "city": r.city or "",
                                      "countrycodes": cc}))
        if isinstance(r.postcode, str) and r.postcode.strip():
            tries.append(("postcode", {"postalcode": r.postcode, "city": r.city or "", "countrycodes": cc}))
        if isinstance(r.name, str) and r.name.strip():
            tries.append(("name", {"q": f"{r.name}, {r.city or ''}", "countrycodes": cc}))
        res, how = None, None
        for how_, prm in tries:
            res = nominatim(prm)
            if res is not None:
                how = how_
                break
        out.append({"id": r.id, "purpose": r.purpose, "lat": float(res["lat"]) if res else np.nan,
                    "lon": float(res["lon"]) if res else np.nan, "match": how,
                    "osm_type": res.get("osm_type") if res else None, "place_rank": res.get("place_rank") if res else None,
                    "category": res.get("category") if res else None, "type": res.get("type") if res else None})
    return pd.DataFrame(out)


def nuts_lookup(points: pd.DataFrame, year: int) -> pd.Series:
    r = requests.get(GISCO.format(y=year), headers=UA, timeout=300)
    if r.status_code != 200:
        print(f"NUTS {year}: HTTP {r.status_code}")
        return pd.Series(index=points.index, dtype=object)
    feats = r.json()["features"]
    geoms = [shape(f["geometry"]) for f in feats]
    codes = [f["properties"]["NUTS_ID"] for f in feats]
    tree = STRtree(geoms)
    res = []
    for la, lo in zip(points.lat.values, points.lon.values):
        if not np.isfinite(la) or not np.isfinite(lo):
            res.append(None)
            continue
        p = Point(lo, la)
        hit = None
        for i in tree.query(p):
            if geoms[i].contains(p):
                hit = codes[i]
                break
        if hit is None:  # points on the coastline: nearest polygon within ~2 km
            i = tree.nearest(p)
            if geoms[i].distance(p) < 0.02:
                hit = codes[i]
        res.append(hit)
    return pd.Series(res, index=points.index)


def main(inp: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(inp, dtype=str, keep_default_na=False, na_values=[""])
    meta = {"run": datetime.now(timezone.utc).isoformat(), "geonames": GEONAMES, "nominatim": NOMINATIM,
            "gisco": GISCO}

    print("GeoNames ...", flush=True)
    idx = load_geonames()
    cities = geocode_cities(d[d.kind == "city"][["id", "country", "city"]], idx)
    print("cities matched:", round(cities.lat.notna().mean(), 4), flush=True)

    print("Nominatim ...", flush=True)
    insts = geocode_insts(d[d.kind == "inst"][["id", "purpose", "country", "city", "street", "postcode", "name"]])
    print("institutions geocoded:", round(insts.lat.notna().mean(), 4), flush=True)

    pts = d[d.kind == "pt"][["id", "lat", "lon"]].astype({"lat": float, "lon": float}).assign(src="release")
    allp = pd.concat([pts, cities[["id", "lat", "lon"]].assign(src="city"),
                      insts[["id", "lat", "lon"]].assign(src="inst")], ignore_index=True)
    for y in (2021, 2024):
        print(f"NUTS {y} ...", flush=True)
        allp[f"nuts3_{y}"] = nuts_lookup(allp, y)
        meta[f"nuts_{y}_matched"] = float(allp[f"nuts3_{y}"].notna().mean())

    cities.to_parquet(out / "city_geocodes.parquet", index=False)
    insts.to_parquet(out / "inst_geocodes.parquet", index=False)
    allp.to_parquet(out / "nuts_points.parquet", index=False)
    meta.update({"cities_matched": float(cities.lat.notna().mean()), "insts_geocoded": float(insts.lat.notna().mean())})
    (out / "geo_release.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
