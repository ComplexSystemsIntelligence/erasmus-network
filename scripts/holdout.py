#!/usr/bin/env python3
"""Hold-out test of the structural disambiguation: hide lexically certain links (tiers A/B) of
acronym-like strings, re-identify them from partner profiles, report precision and decision rate."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from erasmusnet.pipeline import SIDE, assign_nodes   # noqa: E402
from erasmusnet.structural import Structural          # noqa: E402

work, rel = Path(sys.argv[1]), Path(sys.argv[2])
reg = pd.read_pickle(work / "register.pkl")
link = pd.read_parquet(work / "linkage.parquet")
d = pd.read_parquet(work / "mobility_linked.parquet", columns=["source"] + list(SIDE["S"]) + list(SIDE["R"]) + ["participants"])
cols = list(SIDE["S"]) + list(SIDE["R"])
e = d[d.source == "Erasmus+"].groupby(cols, observed=True)["participants"].sum().reset_index()
for c in cols:
    e[c] = e[c].astype(str)
del d
pool = link[link.tier.isin(["A", "B"]) & link.org.str.fullmatch(r"[A-Za-z\-\.&']{2,12}") & (link.n >= 30)]
pool_full = link[link.tier.eq("A") & ~link.org.str.fullmatch(r"[A-Za-z\-\.&']{2,12}") & (link.n >= 30)]
res = []
for name, P in (("acronym strings", pool), ("full-name strings", pool_full)):
    for seed in (1, 2, 3):
        test = P.sample(min(300, len(P)), random_state=seed)
        hidden = link.copy()
        hidden.loc[test.index, "hei_key"] = None
        ee = assign_nodes(e.copy(), hidden)
        S = Structural(ee[(ee.s_node != "X") & (ee.r_node != "X")], reg)
        out = [S.resolve(r.sid, r.country, r.city) for r in test.itertuples()]
        o = pd.DataFrame(out)
        o["truth"] = test.hei_key.values
        dec = o.s_key.notna()
        res.append({"sample": name, "seed": seed, "n": int(len(o)), "decided": int(dec.sum()),
                    "decision_rate": round(float(dec.mean()), 3),
                    "precision": round(float((o.s_key == o.truth)[dec].mean()), 3) if dec.any() else None})
        print(res[-1], flush=True)
r = pd.DataFrame(res)
r.to_csv(rel / "validation_structural_holdout.csv", index=False)
summ = r.groupby("sample").apply(lambda g: pd.Series({"n": g.n.sum(), "decided": g.decided.sum(),
                                                       "precision": (g.precision * g.decided).sum() / g.decided.sum()}))
print(summ)
