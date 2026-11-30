"""Enrich a built release: linkage confidence, field-level edges, country-year participation, geography.

usage: python scripts/enrich_release.py <release_dir> [<geo_out_dir>] [<pois_parquet>]

1. record level   : s_tier / r_tier (L = Erasmus code in the LLP source, A/B/C = lexical tiers, S = structural)
2. edges_yearly   : participants_high_confidence (both ends L, A, B or S) and distance_km between located nodes
3. edges_yearly_field.parquet : edges per academic year, layer, dimension and broad field of education
4. country_year.csv : participants sent and received by country, academic year, layer and dimension
5. nodes (with geo outputs): coordinates for every locatable node, coord_precision, coord_check, NUTS 2021/2024
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HIGH = {"L", "A", "B", "S"}
KEYS = ["academic_year", "layer", "dimension", "s_node", "r_node"]


def hav(la1, lo1, la2, lo2):
    la1, lo1, la2, lo2 = map(np.radians, (la1, lo1, la2, lo2))
    a = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(a))


def tiers(rel: Path) -> pd.DataFrame:
    a = pd.read_parquet(rel / "linkage_audit.parquet", columns=["country", "city", "org", "tier"])
    for c in ("country", "city", "org"):
        a[c] = a[c].astype(str)
    return a.dropna(subset=["tier"])


def records_pass(rel: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    a = tiers(rel)
    hi, fld, cy = [], [], []
    for f in sorted((rel / "mobility_records").glob("mobility_*.parquet")):
        t = pd.read_parquet(f)
        t = t.drop(columns=[c for c in ("s_tier", "r_tier") if c in t.columns])
        for side, pre in (("s", "sending"), ("r", "receiving")):
            k = t[[f"{pre}_country", f"{pre}_city", f"{pre}_org"]].astype(str)
            k.columns = ["country", "city", "org"]
            tier = k.merge(a, on=["country", "city", "org"], how="left")["tier"].values
            code = (t["source"] == "LLP Erasmus") & t[f"{side}_node"].astype(str).str.startswith("EC:")
            t[f"{side}_tier"] = np.where(code, "L", tier)
        t.to_parquet(f, index=False, compression="zstd")
        t["hp"] = t["participants"] * (t.s_tier.isin(HIGH) & t.r_tier.isin(HIGH))
        hi.append(t.groupby(KEYS, observed=True)["hp"].sum().reset_index())
        fld.append(t.groupby(KEYS[:3] + ["field_h"] + KEYS[3:], observed=True, dropna=False)["participants"].sum()
                   .reset_index())
        for side, pre in (("s", "sending"), ("r", "receiving")):
            g = t.groupby([f"{pre}_country", "academic_year", "layer", "dimension"], observed=True)["participants"].sum()
            out = "participants_sent" if pre == "sending" else "participants_received"
            g = g.reset_index().rename(columns={f"{pre}_country": "country", "participants": out})
            cy.append(g)
        print(f.name, len(t), flush=True)
    hi = pd.concat(hi).groupby(KEYS)["hp"].sum().rename("participants_high_confidence").reset_index()
    fld = pd.concat(fld)
    fld = fld[fld.participants > 0]
    cy = pd.concat(cy).groupby(["country", "academic_year", "layer", "dimension"]).sum(min_count=1).reset_index()
    return hi, fld, cy


def apply_geo(nodes: pd.DataFrame, geo: Path) -> tuple[pd.DataFrame, dict]:
    city = pd.read_parquet(geo / "city_geocodes.parquet")
    inst = pd.read_parquet(geo / "inst_geocodes.parquet")
    pts = pd.read_parquet(geo / "nuts_points.parquet")
    nuts_rel = pts[pts.src == "release"].set_index("id")
    nuts_city = pts[pts.src == "city"].drop_duplicates("id").set_index("id")
    nuts_inst = pts[pts.src == "inst"].drop_duplicates("id").set_index("id")
    cpt = city.set_index("id")[["lat", "lon"]]
    stats: dict = {}

    n = nodes.copy()
    n["city_key"] = n["country"].astype(str) + "|" + n["city"].astype(str)
    n["city_lat"] = n.city_key.map(cpt.lat)
    n["city_lon"] = n.city_key.map(cpt.lon)
    n["coord_precision"] = np.where(n.coord_source.eq("ROR (city level)"), "city",
                                    np.where(n.lat.notna(), "institution", None))
    n["coord_check"] = None

    # agreement of the two sources of institution coordinates (ETER/EHESO and the 2020 release)
    alt0 = nuts_rel[nuts_rel.index.str.endswith("|2020")].copy()
    alt0.index = alt0.index.str.replace("|2020", "", regex=False)
    both = n[n.node_id.isin(alt0.index) & n.coord_source.eq("ETER")]
    db = hav(both.lat.values, both.lon.values, alt0.loc[both.node_id, "lat"].values, alt0.loc[both.node_id, "lon"].values)
    stats["coord_both_n"] = int(len(db))
    stats["coord_both_median_km"] = float(np.median(db))
    stats["coord_both_within_1km"] = float((db < 1).mean())
    stats["hei_missing_coordinates_before"] = int((n.node_id.str.startswith("EC:") & n.lat.isna()).sum())

    # existing institution coordinates: far from their city?  try the alternative 2020 coordinate
    d_city = hav(n.lat, n.lon, n.city_lat, n.city_lon)
    far = (n.coord_precision == "institution") & (d_city > 30)
    alt = nuts_rel[nuts_rel.index.str.endswith("|2020")].copy()
    alt.index = alt.index.str.replace("|2020", "", regex=False)
    switched = 0
    for i in n.index[far]:
        nid = n.at[i, "node_id"]
        if nid in alt.index:
            a = alt.loc[nid]
            if hav(a.lat, a.lon, n.at[i, "city_lat"], n.at[i, "city_lon"]) <= 30:
                n.loc[i, ["lat", "lon"]] = [a.lat, a.lon]
                n.at[i, "coord_source"] = "2020 release (ETER coordinate far from city)"
                switched += 1
                continue
        n.at[i, "coord_check"] = "far_from_city"
    stats["coord_far_from_city"] = int(far.sum())
    stats["coord_switched_to_2020"] = switched

    # institutions without coordinates: ECHE address geocoding, otherwise the city point
    ig = inst[inst.purpose == "missing"].set_index("id")
    miss = n.lat.isna() & n.node_id.str.startswith("EC:")
    n_addr = n_city = 0
    for i in n.index[miss]:
        nid = n.at[i, "node_id"]
        g = ig.loc[nid] if nid in ig.index else None
        ok = g is not None and np.isfinite(g.lat)
        if ok and np.isfinite(n.at[i, "city_lat"]):
            ok = hav(g.lat, g.lon, n.at[i, "city_lat"], n.at[i, "city_lon"]) <= 30
        if ok:
            n.loc[i, ["lat", "lon"]] = [g.lat, g.lon]
            n.at[i, "coord_source"] = f"Nominatim ({g.match})"
            n.at[i, "coord_precision"] = "address" if g.match in ("address", "name") else "postcode"
            n_addr += 1
        elif np.isfinite(n.at[i, "city_lat"]):
            n.loc[i, ["lat", "lon"]] = [n.at[i, "city_lat"], n.at[i, "city_lon"]]
            n.at[i, "coord_source"] = "GeoNames (city)"
            n.at[i, "coord_precision"] = "city"
            n_city += 1
    stats["hei_geocoded_address"] = n_addr
    stats["hei_geocoded_city"] = n_city

    # unresolved organisations and missing-name nodes: city point
    oth = n.lat.isna() & n.city_lat.notna()
    n.loc[oth, "lat"] = n.loc[oth, "city_lat"]
    n.loc[oth, "lon"] = n.loc[oth, "city_lon"]
    n.loc[oth, "coord_source"] = "GeoNames (city)"
    n.loc[oth, "coord_precision"] = "city"
    stats["other_nodes_city_located"] = int(oth.sum())

    # NUTS codes of the final point
    def nuts_of(row, col):
        nid, src = row.node_id, str(row.coord_source)
        if src.startswith("GeoNames"):
            t = nuts_city
            key = row.city_key
        elif src.startswith("Nominatim"):
            t, key = nuts_inst, nid
        elif src.startswith("2020 release (ETER"):
            t, key = nuts_rel, f"{nid}|2020"
        else:
            t, key = nuts_rel, nid
        return t.at[key, col] if key in t.index else None

    for y in (2021, 2024):
        n[f"nuts3_{y}"] = [nuts_of(r, f"nuts3_{y}") if pd.notna(r.lat) else None for r in n.itertuples(index=False)]
        n[f"nuts2_{y}"] = n[f"nuts3_{y}"].str[:4]
    n["nuts1_2021"] = n["nuts3_2021"].str[:3]
    # countries that form a single NUTS 2 region: the region is known even without a point
    single = {"CY": "CY000", "EE": None, "LU": "LU000", "LV": None, "MT": None, "IS": None, "LI": "LI000",
              "ME": "ME000", "MK": None}
    n["nuts_basis"] = np.where(n["nuts3_2021"].notna(), "point", None)
    fill = n["nuts2_2021"].isna() & n["country"].isin(list(single))
    for y in (2021, 2024):
        n.loc[fill, f"nuts2_{y}"] = n.loc[fill, "country"] + "00"
        n.loc[fill, f"nuts3_{y}"] = n.loc[fill, "country"].map(single)
    n.loc[fill, "nuts1_2021"] = n.loc[fill, "country"] + "0"
    n.loc[fill, "nuts_basis"] = "country (single NUTS 2 region)"
    stats["nuts_from_country"] = int(fill.sum())
    cc = n["nuts3_2021"].str[:2]
    bad = cc.notna() & (cc != n["country"])
    n.loc[bad & n.coord_check.isna(), "coord_check"] = "nuts_country_differs"
    stats["nuts_country_differs"] = int(bad.sum())

    inst_lvl = n.coord_precision.isin(["institution", "address"]) & n["nuts3_2021"].notna()
    stats["inst_coords_in_country_share"] = float((n.loc[inst_lvl, "nuts3_2021"].str[:2] == n.loc[inst_lvl, "country"]).mean())
    stats["inst_coords_far_from_city"] = int((n.coord_check == "far_from_city").sum())
    stats["nodes_with_nuts3_2021"] = int(n["nuts3_2021"].notna().sum())
    stats["coord_precision_counts"] = n.coord_precision.value_counts().to_dict()
    # a point in another country's region (border, microstate, wrong coordinate) gives no NUTS code
    n.loc[bad, [f"nuts{l}_{y}" for l in (2, 3) for y in (2021, 2024)] + ["nuts1_2021", "nuts_basis"]] = None
    stats["nodes_with_nuts2_2021"] = int(n["nuts2_2021"].notna().sum())

    # points of interest are meaningful only around institution-level coordinates
    poi = [c for c in n.columns if c.startswith("poi_")]
    n.loc[~n.coord_precision.isin(["institution", "address"]), poi] = np.nan

    # validation of the address geocoding on institutions with ETER coordinates
    v = inst[inst.purpose == "validation"].merge(nodes[["node_id", "lat", "lon"]], left_on="id", right_on="node_id",
                                                  suffixes=("", "_eter"))
    v = v[np.isfinite(v.lat)]
    dv = hav(v.lat, v.lon, v.lat_eter, v.lon_eter)
    stats["validation_n"] = int(len(v))
    stats["validation_geocoded_share"] = float(len(v) / max(1, (inst.purpose == "validation").sum()))
    stats["validation_median_km"] = float(np.median(dv)) if len(dv) else None
    stats["validation_within_1km"] = float((dv < 1).mean()) if len(dv) else None
    stats["validation_within_5km"] = float((dv < 5).mean()) if len(dv) else None
    n = n.drop(columns=["nuts2", "nuts3", "city_key", "city_lat", "city_lon"], errors="ignore")
    return n, stats


def main(rel: Path, geo: Path | None = None, pois: Path | None = None) -> None:
    nodes = pd.read_parquet(rel / "nodes.parquet")
    edges = pd.read_parquet(rel / "edges_yearly.parquet")
    edges = edges.drop(columns=[c for c in ("participants_high_confidence", "distance_km") if c in edges.columns])

    stats = {}
    if geo is not None and (geo / "nuts_points.parquet").exists():
        nodes, stats = apply_geo(nodes, geo)
        if pois is not None and pois.exists():
            p = pd.read_parquet(pois).pivot_table(index="node_id", columns="group", values=["n_250m", "n_1000m"],
                                                  fill_value=0)
            p.columns = [f"poi_{g.lower()}_{r.split('_')[1]}" for r, g in p.columns]
            keep = nodes.coord_precision.isin(["institution", "address"])
            nodes = nodes.drop(columns=[c for c in nodes.columns if c.startswith("poi_")])
            nodes = nodes.merge(p, left_on="node_id", right_index=True, how="left")
            pc = [c for c in nodes.columns if c.startswith("poi_")]
            nodes.loc[~keep, pc] = np.nan
            # every institution- or address-level point was counted; no place in any group means zero
            nodes.loc[keep & nodes.node_id.str.startswith(("EC:", "ROR:")), pc] = \
                nodes.loc[keep & nodes.node_id.str.startswith(("EC:", "ROR:")), pc].fillna(0)

    hi, fld, cy = records_pass(rel)
    edges = edges.merge(hi, on=KEYS, how="left")
    edges["participants_high_confidence"] = edges["participants_high_confidence"].fillna(0).astype(int)
    c = nodes.set_index("node_id")[["lat", "lon"]]
    edges["distance_km"] = hav(edges.s_node.map(c.lat), edges.s_node.map(c.lon),
                               edges.r_node.map(c.lat), edges.r_node.map(c.lon)).round(1)

    nodes.to_parquet(rel / "nodes.parquet", index=False)
    nodes.to_csv(rel / "nodes.csv.gz", index=False, compression="gzip")
    edges.to_parquet(rel / "edges_yearly.parquet", index=False)
    fld.to_parquet(rel / "edges_yearly_field.parquet", index=False)
    cy.to_csv(rel / "country_year.csv", index=False)
    share = edges.participants_high_confidence.sum() / edges.participants.sum()
    stats["high_confidence_share_all_edges"] = float(share)
    res = edges.s_node.str.startswith(("EC:", "ROR:")) & edges.r_node.str.startswith(("EC:", "ROR:"))
    stats["high_confidence_share_resolved_edges"] = float(edges.loc[res, "participants_high_confidence"].sum()
                                                          / edges.loc[res, "participants"].sum())
    stats["edges_field_rows"] = int(len(fld))
    stats["country_year_rows"] = int(len(cy))
    stats["nodes_with_poi"] = int(nodes["poi_food_250m"].notna().sum()) if "poi_food_250m" in nodes else 0
    if "nuts2_2021" in nodes:
        # share of participant ends (sending + receiving) at located nodes and at nodes with a NUTS 2 code
        w = nodes.set_index("node_id")
        ends = pd.concat([edges[["s_node", "participants"]].rename(columns={"s_node": "n"}),
                          edges[["r_node", "participants"]].rename(columns={"r_node": "n"})])
        tot = ends.participants.sum()
        stats["participant_ends_located"] = float(ends.loc[ends.n.map(w.lat).notna(), "participants"].sum() / tot)
        stats["participant_ends_nuts2_2021"] = float(ends.loc[ends.n.map(w.nuts2_2021).notna(), "participants"].sum() / tot)
    import json
    (rel / "enrichment_summary.json").write_text(json.dumps(stats, indent=1, default=str))
    print(stats)


if __name__ == "__main__":
    a = [Path(x) for x in sys.argv[1:]]
    main(a[0], a[1] if len(a) > 1 else None, a[2] if len(a) > 2 else None)
