#!/usr/bin/env python3
"""Change analyses reported in the paper and on the dashboard.

usage: python scripts/analyses.py <release_dir>
Writes <release_dir>/analysis/*.csv|json
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
import pyfixest as pf  # noqa: E402

rel = Path(sys.argv[1])
out = rel / "analysis"
out.mkdir(exist_ok=True)
nodes = pd.read_parquet(rel / "nodes.parquet")
E = pd.read_parquet(rel / "edges_yearly.parquet")
E["academic_year"] = E["academic_year"].astype(str)
for c in ("s_node", "r_node"):
    E[c] = E[c].astype(str)
recs = pd.concat([pd.read_parquet(p, columns=["source", "academic_year", "start_month", "layer", "dimension",
                                               "short_term", "duration_days", "sending_country", "receiving_country",
                                               "s_node", "r_node", "participants"])
                  for p in sorted((rel / "mobility_records").glob("*.parquet"))], ignore_index=True)
for c in ("academic_year", "start_month", "s_node", "r_node"):
    recs[c] = recs[c].astype(str)
YEARS = sorted(recs.academic_year.unique())

# ---------------------------------------------------------------- 1. totals by layer
tot = recs.pivot_table(index="academic_year", columns="layer", values="participants", aggfunc="sum").fillna(0).astype(int)
tot["international_share"] = recs.groupby("academic_year").apply(
    lambda g: g.loc[g.dimension == "international", "participants"].sum() / g.participants.sum()).round(4)
sms = recs[recs.layer == "SMS"]
tot["sms_short_term_share"] = sms.groupby("academic_year").apply(
    lambda g: g.loc[g.short_term.astype(bool), "participants"].sum() / g.participants.sum()).round(4)
tot["sms_mean_duration_days"] = sms.groupby("academic_year").apply(
    lambda g: np.average(g.duration_days.fillna(0), weights=g.participants)).round(1)
tot.to_csv(out / "totals_by_layer.csv")

# ---------------------------------------------------------------- 2. COVID shock and recovery
cov = {}
for layer in ("SMS", "SMT", "STA", "STT"):
    s = tot[layer]
    cov[layer] = {"2018/19": int(s.get("2018/19", 0)), "2020/21": int(s.get("2020/21", 0)),
                  "2023/24": int(s.get("2023/24", 0)),
                  "drop_2020_21_vs_2018_19": round(s["2020/21"] / s["2018/19"] - 1, 4),
                  "change_2023_24_vs_2018_19": round(s["2023/24"] / s["2018/19"] - 1, 4)}
(out / "covid.json").write_text(json.dumps(cov, indent=1))

# ---------------------------------------------------------------- 3. programme boundaries
intra = sms[sms.dimension == "intra"]
den = intra.groupby("academic_year").participants.sum()
dest = {}
for cc in ("UK", "IE", "MT", "NL", "SE", "DK", "FI", "DE", "ES", "IT", "FR", "PT", "PL", "CH", "RS", "MK", "TR", "HU"):
    dest[cc] = (intra[intra.receiving_country == cc].groupby("academic_year").participants.sum() / den).reindex(YEARS).round(5)
pd.DataFrame(dest).to_csv(out / "destination_shares_sms_intra.csv")
cty = recs.groupby(["academic_year", "layer", "sending_country", "receiving_country"]).participants.sum().reset_index()
cty.to_csv(out / "country_flows.csv.gz", index=False, compression="gzip")

# ---------------------------------------------------------------- 4. European Universities alliances (PPML DiD)
memb = pd.read_csv(rel / "alliance_membership_eter.csv")
e2n = nodes[nodes.eter_id.notna()].drop_duplicates("eter_id").set_index("eter_id").node_id
memb["node"] = memb.eter_id.map(e2n)
memb = memb.dropna(subset=["node"])
md = {}
for r in memb.itertuples():
    md.setdefault(r.node, {})[r.alliance] = r.first_year
members = set(md)
yrs = [f"{y}/{str(y + 1)[-2:]}" for y in range(2014, 2024)]
alli = {"members": len(members), "alliances": int(memb.alliance.nunique())}
for layer in ("SMS", "STA", "STT"):
    e = E[(E.layer == layer) & (E.dimension == "intra") & E.academic_year.isin(yrs) & E.s_node.isin(members) & E.r_node.isin(members)]
    g = e.groupby(["s_node", "r_node", "academic_year"]).participants.sum().reset_index()
    pairs = g[["s_node", "r_node"]].drop_duplicates()
    p = pairs.merge(pd.DataFrame({"academic_year": yrs}), how="cross").merge(g, how="left").fillna({"participants": 0})
    p["ay"] = p.academic_year.str[:4].astype(int)

    def same(a, b, y):
        A, B = md.get(a, {}), md.get(b, {})
        com = set(A) & set(B)
        if not com:
            return 0, np.nan
        st = min(max(A[c], B[c]) for c in com)
        return int(y >= st), st
    sv = [same(a, b, y) for a, b, y in zip(p.s_node, p.r_node, p.ay)]
    p["same_alliance"] = [x[0] for x in sv]
    p["start"] = [x[1] for x in sv]
    p["pair"] = p.s_node + ">" + p.r_node
    p["o_t"] = p.s_node + "_" + p.academic_year
    p["d_t"] = p.r_node + "_" + p.academic_year
    m = pf.fepois("participants ~ same_alliance | pair + o_t + d_t", data=p, vcov={"CRV1": "pair"})
    p["rel"] = np.where(p.start.notna(), p.ay - p.start, -99)
    ks = [k for k in range(-5, 5) if k != -1]
    for k in ks:
        p[f"ev{k + 5}"] = (p.rel == k).astype(int)
    m2 = pf.fepois("participants ~ " + " + ".join(f"ev{k + 5}" for k in ks) + " | pair + o_t + d_t", data=p,
                   vcov={"CRV1": "pair"})
    co, se = m2.coef(), m2.se()
    alli[layer] = {"beta": float(m.coef()["same_alliance"]), "se": float(m.se()["same_alliance"]),
                   "pairs": int(len(pairs)), "same_alliance_pairs": int(p.groupby("pair").start.first().notna().sum()),
                   "observations": int(m._N),
                   "event": {str(int(k[2:]) - 5): [float(co[k]), float(se[k])] for k in co.index}}
(out / "alliances_did.json").write_text(json.dumps(alli, indent=1))

# ---------------------------------------------------------------- 5. KEKVA event study (June-December starts)
r = recs[recs.source == "Erasmus+"].copy()
r = r[r.start_month.str[5:7].astype(int) >= 6]
peer = ["HU", "CZ", "SK", "PL", "SI", "HR", "RO", "BG"]
heis = nodes[nodes.node_type.str.startswith("HEI (Erasmus") & nodes.country.isin(peer)].set_index("node_id")
kek = set(nodes[nodes.kekva].node_id)
yrs = [f"{y}/{str(y + 1)[-2:]}" for y in range(2014, 2025)]
kres = {"kekva_nodes": sorted(kek), "comparison_countries": peer}
raw = {}
for layer in ("SMS", "SMT", "STA", "STT"):
    for side, col in (("out", "s_node"), ("in", "r_node")):
        x = r[(r.layer == layer) & r[col].isin(heis.index)]
        g = x.groupby([col, "academic_year"]).participants.sum().reset_index().rename(columns={col: "hei"})
        act = g.groupby("hei").participants.sum()
        keep = act[act >= 20].index
        p = pd.MultiIndex.from_product([keep, yrs], names=["hei", "academic_year"]).to_frame(index=False) \
            .merge(g, how="left").fillna({"participants": 0})
        p["kekva"] = p.hei.isin(kek).astype(int)
        p["ay"] = p.academic_year.str[:4].astype(int)
        ks = [y for y in range(2014, 2025) if y != 2022]
        for y in ks:
            p[f"k{y}"] = ((p.kekva == 1) & (p.ay == y)).astype(int)
        m = pf.fepois("participants ~ " + " + ".join(f"k{y}" for y in ks) + " | hei + academic_year", data=p,
                      vcov={"CRV1": "hei"})
        co, se = m.coef(), m.se()
        kres[f"{layer}_{side}"] = {"heis": int(p.hei.nunique()), "kekva_heis": int(p[p.kekva == 1].hei.nunique()),
                                   "event": {k[1:]: [float(co[k]), float(se[k])] for k in co.index}}
        raw[f"{layer}_{side}"] = p.groupby(["academic_year", "kekva"]).participants.sum().unstack().to_dict()
(out / "kekva_event.json").write_text(json.dumps(kres, indent=1))
(out / "kekva_raw_jun_dec.json").write_text(json.dumps(raw, indent=1, default=float))
print("analyses written to", out)
