#!/usr/bin/env python3
"""Compact JSON files for the static dashboard (docs/).

usage: python scripts/dashboard_data.py <release_dir> <docs_dir>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from erasmusnet.analysis import hei_edges, backbone_disparity   # noqa: E402

rel, docs = Path(sys.argv[1]), Path(sys.argv[2])
out = docs / "data"
out.mkdir(parents=True, exist_ok=True)
(out / "hei").mkdir(exist_ok=True)


def _clean(o):
    if isinstance(o, float):
        return None if (o != o or o in (float("inf"), float("-inf"))) else o
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return _clean(float(o))
    if isinstance(o, (np.bool_,)):
        return bool(o)
    return o


def dump(obj, name):
    (out / name).write_text(json.dumps(_clean(obj), separators=(",", ":"), ensure_ascii=False, allow_nan=False,
                                       default=lambda x: None))


nodes = pd.read_parquet(rel / "nodes.parquet")
E = pd.read_parquet(rel / "edges_yearly.parquet")
E["academic_year"] = E.academic_year.astype(str)
for c in ("s_node", "r_node"):
    E[c] = E[c].astype(str)
YEARS = sorted(E.academic_year.unique())
LAYERS = ["SMS", "SMT", "STA", "STT"]
summ = json.loads((rel / "release_summary.json").read_text())
tot = pd.read_csv(rel / "analysis" / "totals_by_layer.csv", index_col=0)
cov = pd.read_csv(rel / "validation_coverage.csv")
met = pd.read_csv(rel / "network_metrics.csv").replace([np.inf, -np.inf], np.nan)
val = pd.read_csv(rel / "validation_eter.csv").replace([np.inf, -np.inf], np.nan)

# ---------------------------------------------------------------- summary
isheі = lambda s: s.str.startswith(("EC:", "ROR:"))  # noqa: E731
kpi = {}
for (y, l, dm), g in E.groupby(["academic_year", "layer", "dimension"]):
    k = kpi.setdefault(y, {}).setdefault(l, {})
    h = g[isheі(g.s_node) & isheі(g.r_node)]
    k[dm] = {"participants": int(g.participants.sum()), "senders": int(g.loc[isheі(g.s_node)].s_node.nunique()),
             "receivers": int(g.loc[isheі(g.r_node)].r_node.nunique()), "hei_edges": int(len(h)),
             "female": int(g.female.sum()), "short": int(g.short_term.sum())}
dump({"years": YEARS, "layers": LAYERS, "release": summ,
      "totals": {l: [int(tot.loc[y, l]) if y in tot.index else 0 for y in YEARS] for l in LAYERS},
      "international_share": [float(tot.loc[y, "international_share"]) for y in YEARS],
      "sms_short_share": [float(tot.loc[y, "sms_short_term_share"]) for y in YEARS],
      "sms_mean_days": [float(tot.loc[y, "sms_mean_duration_days"]) for y in YEARS],
      "kpi": kpi,
      "coverage": cov.to_dict(orient="records"),
      "metrics": met.replace({np.nan: None}).to_dict(orient="records"),
      "validation": val.replace({np.nan: None}).to_dict(orient="records")}, "summary.json")

# ---------------------------------------------------------------- HEI index (map + search)
h = nodes[nodes.node_type.str.startswith("HEI")].copy()
h["tot"] = h.out_participants + h.in_participants
h = h[h.tot > 0]
idx = h[["node_id", "name", "name_en", "country", "city", "lat", "lon", "eter_id", "ror_id", "erasmus_code",
         "alliance", "kekva", "tot"]].copy()
idx["lat"] = idx.lat.round(4)
idx["lon"] = idx.lon.round(4)
dump(idx.replace({np.nan: None}).values.tolist(), "heis.json")
dump(list(idx.columns), "heis_columns.json")

# per-year in-strength for map bubbles: {year:{layer:{node:[in,out]}}}  (HEIs only, compact)
strength = {}
for (y, l), g in E[isheі(E.s_node) | isheі(E.r_node)].groupby(["academic_year", "layer"]):
    i = g[isheі(g.r_node)].groupby("r_node").participants.sum()
    o = g[isheі(g.s_node)].groupby("s_node").participants.sum()
    s = pd.concat([i.rename("i"), o.rename("o")], axis=1).fillna(0).astype(int)
    strength.setdefault(y, {})[l] = {k: [int(a), int(b)] for k, (a, b) in s.iterrows()}
dump(strength, "strength.json")

# ---------------------------------------------------------------- backbone edges per year/layer (map)
bb = {}
for l in LAYERS:
    el = hei_edges(E, l, dimension=None)
    for y, g in el.groupby("academic_year"):
        gg = g.groupby(["s_node", "r_node"]).participants.sum().reset_index()
        b = backbone_disparity(gg, alpha=0.001 if l in ("SMS", "SMT") else 0.01)
        b = b[b.backbone].sort_values("participants", ascending=False).head(2500)
        bb.setdefault(y, {})[l] = b[["s_node", "r_node", "participants"]].values.tolist()
dump(bb, "backbone.json")

# ---------------------------------------------------------------- per-HEI profiles (split by country)
recent = YEARS[-4:-1]
for cc, g in h.groupby("country"):
    prof = {}
    ids = set(g.node_id)
    eo = E[E.s_node.isin(ids)]
    ei = E[E.r_node.isin(ids)]
    so = eo.groupby(["s_node", "layer", "academic_year"]).participants.sum()
    si = ei.groupby(["r_node", "layer", "academic_year"]).participants.sum()
    po = eo[eo.academic_year.isin(recent)].groupby(["s_node", "r_node"]).participants.sum()
    pi = ei[ei.academic_year.isin(recent)].groupby(["r_node", "s_node"]).participants.sum()
    for k in ids:
        ser = {}
        for l in LAYERS:
            o = [int(so.get((k, l, y), 0)) for y in YEARS]
            i = [int(si.get((k, l, y), 0)) for y in YEARS]
            if any(o) or any(i):
                ser[l] = {"out": o, "in": i}
        part = {}
        if k in po.index.get_level_values(0):
            for p, v in po.loc[k].items():
                part[p] = [int(v), 0]
        if k in pi.index.get_level_values(0):
            for p, v in pi.loc[k].items():
                part.setdefault(p, [0, 0])[1] = int(v)
        top = sorted(part.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:15]
        r = g.set_index("node_id").loc[k]
        prof[k] = {"s": ser, "p": top,
                   "poi": {c.replace("poi_", ""): (None if pd.isna(r[c]) else int(r[c])) for c in g.columns if c.startswith("poi_")},
                   "a": {"eter": r.eter_id, "ror": r.ror_id, "code": r.erasmus_code, "pic": r.pic, "oid": r.oid,
                         "nuts3": r.nuts3, "web": r.website, "alliance": r.alliance, "kekva": bool(r.kekva),
                         "eche": None if pd.isna(r.in_eche_2021_2027) else bool(r.in_eche_2021_2027)}}
    dump(prof, f"hei/{cc}.json")

# ---------------------------------------------------------------- country flows
cf = pd.read_csv(rel / "analysis" / "country_flows.csv.gz", keep_default_na=False, na_values=[""])
cf = cf.fillna({"sending_country": "??", "receiving_country": "??"})
cfo = {}
for (y, l), g in cf.groupby(["academic_year", "layer"]):
    cfo.setdefault(y, {})[l] = g[["sending_country", "receiving_country", "participants"]].values.tolist()
dump(cfo, "country_flows.json")

# ---------------------------------------------------------------- focus analyses
foc = {"covid": json.loads((rel / "analysis" / "covid.json").read_text()),
       "persistence": pd.read_csv(rel / "network_persistence_sms.csv").to_dict(orient="records"),
       "destinations": pd.read_csv(rel / "analysis" / "destination_shares_sms_intra.csv", index_col=0)
       .replace({np.nan: None}).reset_index().to_dict(orient="list"),
       "alliances": json.loads((rel / "analysis" / "alliances_did.json").read_text()),
       "kekva": json.loads((rel / "analysis" / "kekva_event.json").read_text()),
       "kekva_raw": json.loads((rel / "analysis" / "kekva_raw_jun_dec.json").read_text())}
dump(foc, "focus.json")
print("dashboard data written:", sorted(p.name for p in out.iterdir()))
