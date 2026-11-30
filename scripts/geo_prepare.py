"""Prepare the inputs of the geographic enrichment step (run locally, before the `geo` workflow).

usage: python scripts/geo_prepare.py <release_dir> <eche_parquet> <llp_heis_parquet> <out_csv>

The output lists three kinds of rows for scripts/geo_enrich.py:
  kind=city  every distinct (country, city) of the nodes            -> gazetteer (GeoNames) point
  kind=inst  HEIs to geocode from their ECHE postal address          -> Nominatim point
             (institutions without coordinates, coordinates that disagree between sources,
              and a random validation sample of institutions with ETER coordinates)
  kind=pt    every coordinate already in the release                 -> NUTS 2021 / 2024 codes
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from erasmusnet.textnorm import norm_erasmus_code  # noqa: E402


def main(rel: Path, eche_path: Path, llp_path: Path, out: Path, n_validation: int = 300, seed: int = 42) -> None:
    nodes = pd.read_parquet(rel / "nodes.parquet")
    eche = pd.read_parquet(eche_path)
    eche["code"] = eche["Erasmus code"].map(norm_erasmus_code)
    eche = eche.drop_duplicates("code").set_index("code")

    rows = []
    # cities of all nodes
    c = nodes[["country", "city"]].dropna()
    c = c[(c.city.astype(str).str.strip() != "") & (c.city.astype(str).str.strip() != "-")]
    c = c.drop_duplicates()
    for r in c.itertuples(index=False):
        rows.append({"kind": "city", "id": f"{r.country}|{r.city}", "country": r.country, "city": r.city})

    # institutions to geocode from ECHE addresses
    ec = nodes[nodes.node_id.str.startswith("EC:")].copy()
    ec["code"] = ec.erasmus_code.map(norm_erasmus_code)
    missing = ec[ec.lat.isna()]
    with_eter = ec[(ec.coord_source == "ETER") & ec.code.isin(eche.index)]
    sample = with_eter.sample(n=min(n_validation, len(with_eter)), random_state=seed)
    targets = [(missing, "missing"), (sample, "validation")]
    for df, purpose in targets:
        for r in df.itertuples(index=False):
            e = eche.loc[r.code] if r.code in eche.index else None
            rows.append({
                "kind": "inst", "id": r.node_id, "purpose": purpose, "country": r.country,
                "city": (e["City"] if e is not None else r.city), "street": (e["Street"] if e is not None else None),
                "postcode": (e["Post Cd"] if e is not None else None), "name": (e["Legal Name"] if e is not None else r.name),
                "lat": r.lat, "lon": r.lon})

    # existing coordinates
    p = nodes[nodes.lat.notna()]
    for r in p.itertuples(index=False):
        rows.append({"kind": "pt", "id": r.node_id, "country": r.country, "lat": r.lat, "lon": r.lon})

    # alternative coordinates of the 2020 release for institutions placed by ETER (conflict check)
    llp = pd.read_parquet(llp_path)
    llp["code"] = llp.erasmus_id.map(norm_erasmus_code)
    alt = ec[ec.coord_source == "ETER"].merge(llp[["code", "lat_POI", "lon_POI"]].dropna(), on="code")
    for r in alt.itertuples(index=False):
        rows.append({"kind": "pt", "id": f"{r.node_id}|2020", "country": r.country,
                     "lat": float(r.lat_POI), "lon": float(r.lon_POI)})

    df = pd.DataFrame(rows)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    print(df.groupby(["kind", df.get("purpose", pd.Series(index=df.index, dtype=object)).fillna("")]).size())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
