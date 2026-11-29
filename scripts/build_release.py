#!/usr/bin/env python3
"""Build release v4 of the Erasmus mobility network dataset.

usage: python scripts/build_release.py <source_dir> <work_dir> <release_dir>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from erasmusnet.pipeline import run, log                                        # noqa: E402
from erasmusnet.network import build_nodes, build_edges, harmonised_groups     # noqa: E402
from erasmusnet.registry import load_eter                                       # noqa: E402
from erasmusnet.validate import node_to_eter, hei_year_counts, eter_counts, compare  # noqa: E402
from erasmusnet.analysis import hei_edges, year_metrics, persistence, backbone_disparity  # noqa: E402

VERSION = "4.0.0"


def main(source: Path, work: Path, rel: Path, skip_pipeline: bool = False):
    rel.mkdir(parents=True, exist_ok=True)
    if not skip_pipeline:
        run(source, work)
    d = pd.read_parquet(work / "mobility_linked.parquet")
    d["academic_year"] = d["academic_year"].astype(str)
    reg = pd.read_pickle(work / "register.pkl")
    ete = pd.read_pickle(work / "eter_entities.pkl")
    link = pd.read_parquet(work / "linkage.parquet")

    log("alliance membership (ETER/EHESO)")
    e = load_eter(source)
    al = e[e["BAS.ALLIANCE"].astype(str) == "1"][["BAS.ETERID", "BAS.REFYEAR", "BAS.ALLIANCEACRONYM"]]
    al.columns = ["eter_id", "refyear", "alliance"]
    al = al.assign(alliance=al.alliance.str.split(";")).explode("alliance")
    al["alliance"] = al.alliance.str.strip()
    memb = al.groupby(["eter_id", "alliance"]).refyear.min().reset_index().rename(columns={"refyear": "first_year"})
    calls = memb.groupby("alliance").first_year.min().reset_index().rename(columns={"first_year": "call_year"})

    log("nodes and edges")
    nodes = build_nodes(d, reg, ete, link, calls)
    pois = source / "pois_overture.parquet"
    if pois.exists():
        p = pd.read_parquet(pois).pivot_table(index="node_id", columns="group", values=["n_250m", "n_1000m"], fill_value=0)
        p.columns = [f"poi_{g.lower()}_{r.split('_')[1]}" for r, g in p.columns]
        nodes = nodes.merge(p, left_on="node_id", right_index=True, how="left")
    grp = harmonised_groups(reg)
    edges = build_edges(d, grp)

    # ------------------------------------------------------------------ exports
    log("writing release files")
    nodes.to_parquet(rel / "nodes.parquet", index=False)
    nodes.to_csv(rel / "nodes.csv.gz", index=False, compression="gzip")
    edges.to_parquet(rel / "edges_yearly.parquet", index=False)
    rec_dir = rel / "mobility_records"
    rec_dir.mkdir(exist_ok=True)
    keep = ["source", "period", "academic_year", "academic_year_reported", "calendar_year", "start_month", "activity",
            "layer", "dimension", "short_term", "duration_days", "field_h", "field_isced_f", "level", "gender", "age",
            "fewer_opp", "sending_country", "sending_city", "sending_org", "sending_code", "s_node",
            "receiving_country", "receiving_city", "receiving_org", "receiving_code", "r_node", "participants"]
    for ay, g in d[keep].groupby("academic_year"):
        g = g.copy()
        for c in g.columns:
            if isinstance(g[c].dtype, pd.CategoricalDtype):
                g[c] = g[c].astype(str).replace({"nan": None})
        g.to_parquet(rec_dir / f"mobility_{ay.replace('/', '-')}.parquet", index=False, compression="zstd")
    la = link.rename(columns={"hei_key": "node_id", "sid": "string_id"})
    la = la[["country", "city", "org", "n", "sides", "node_id", "tier", "rule", "name_score", "s_cos", "string_id"]]
    la.to_parquet(rel / "linkage_audit.parquet", index=False)
    cw = reg[reg.hei_key.str.startswith("EC:")][["hei_key", "erasmus_code", "country", "pic", "oid", "eter_id",
                                                  "ror_id", "grid_id", "in_eche_2127", "in_llp_release"]].copy()
    cw["harmonised_id"] = cw.hei_key.map(lambda k: grp.get(k, k))
    cw.to_csv(rel / "crosswalk_identifiers.csv", index=False)
    memb.to_csv(rel / "alliance_membership_eter.csv", index=False)

    # ------------------------------------------------------------------ validation
    log("technical validation")
    def typ(s):
        s = s.astype(str)
        return np.select([s.str.startswith(("EC:", "ROR:")), s.str.startswith("U:"), s.str.startswith("UNK:")],
                         ["resolved", "unresolved", "missing"], "other")
    tiers = link.set_index("sid")["tier"].to_dict()
    cov = []
    for (ay, layer), g in d.groupby(["academic_year", "layer"]):
        tot = g.participants.sum()
        row = {"academic_year": ay, "layer": layer, "participants": int(tot)}
        for side, col in (("sending", "s_node"), ("receiving", "r_node")):
            t = typ(g[col])
            for k in ("resolved", "unresolved", "missing"):
                row[f"{side}_{k}"] = round(g.loc[t == k, "participants"].sum() / tot, 4)
        cov.append(row)
    pd.DataFrame(cov).to_csv(rel / "validation_coverage.csv", index=False)
    tiers_by_year = []
    dd = d[d.source == "Erasmus+"].groupby(["academic_year", "sending_country", "sending_city", "sending_org"],
                                          observed=True)["participants"].sum().reset_index()
    for c in ("sending_country", "sending_city", "sending_org"):
        dd[c] = dd[c].astype(str)
    lk = link[["country", "city", "org", "tier"]].astype({"country": str, "city": str, "org": str})
    dd = dd.merge(lk, left_on=["sending_country", "sending_city", "sending_org"], right_on=["country", "city", "org"],
                  how="left")
    tb = dd.groupby(["academic_year", dd.tier.fillna("none")]).participants.sum().unstack(fill_value=0)
    (tb.div(tb.sum(axis=1), axis=0).round(4)).to_csv(rel / "validation_linkage_tiers_sending.csv")
    n2e = node_to_eter(reg)
    d = d[["source", "academic_year", "layer", "dimension", "s_node", "r_node", "participants"]]
    import gc
    gc.collect()
    ours = hei_year_counts(d, n2e)
    ec = eter_counts(e)
    vals = []
    for oc, eco in [("out_SMS", "out_students"), ("in_SMS", "in_students"), ("out_staff", "out_staff"),
                    ("in_staff", "in_staff"), ("out_SMT", "out_trainees")]:
        for label, yrs in (("all", None), ("2011-2013 (LLP)", range(2011, 2014)), ("2014-2020", range(2014, 2021)),
                           ("2021-2023", range(2021, 2024))):
            r = compare(ours, ec, oc, eco, 0, yrs)
            m = r.pop("m", None)
            vals.append({"ours": oc, "eter": eco, "years": label, **r})
            if label == "all" and oc in ("out_SMS", "in_SMS") and m is not None:
                m.to_parquet(work / f"eter_pairs_{oc}.parquet", index=False)
    pd.DataFrame(vals).to_csv(rel / "validation_eter.csv", index=False)

    # ------------------------------------------------------------------ network metrics
    log("network metrics")
    years = sorted(d.academic_year.unique())
    n_rec, n_part = int(len(d)), int(d.participants.sum())
    del d, ours, e
    gc.collect()
    coords = nodes.set_index("node_id")[["lat", "lon"]]
    rows = []
    for layer in ("SMS", "SMT", "STA", "STT"):
        el = hei_edges(edges, layer)
        for y in years:
            ey = el[el.academic_year == y]
            if len(ey) >= 50:
                rows.append({"layer": layer, "academic_year": y, **year_metrics(ey, coords)})
    pd.DataFrame(rows).to_csv(rel / "network_metrics.csv", index=False)
    el = hei_edges(edges, "SMS")
    P = [persistence(el, a, b) for a, b in zip(years[:-1], years[1:])]
    P += [persistence(el, "2018/19", "2022/23"), persistence(el, "2008/09", "2023/24")]
    pd.DataFrame(P).to_csv(rel / "network_persistence_sms.csv", index=False)
    meta = {"version": VERSION, "academic_years": years, "records": n_rec,
            "participants": n_part, "nodes": int(len(nodes)),
            "hei_nodes": int(nodes.node_type.str.startswith("HEI").sum()), "edges": int(len(edges))}
    (rel / "release_summary.json").write_text(json.dumps(meta, indent=1))
    log(f"done: {meta}")


if __name__ == "__main__":
    a = sys.argv[1:]
    main(Path(a[0]), Path(a[1]), Path(a[2]), skip_pipeline="--skip-pipeline" in a)
