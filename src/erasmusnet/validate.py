"""Technical validation: external totals (EAC annual reports) and HEI-level counts (ETER/EHESO)."""
from __future__ import annotations

import numpy as np
import pandas as pd

ETER_VARS = {
    "out_students": "ERA.OUTGOING_STUDENTS_TOT",
    "in_students": "ERA.INCOMING_STUDENTS_TOT",
    "out_staff": "ERA.OUTGOING_STAFF",
    "in_staff": "ERA.INCOMING_STAFF",
    "out_trainees": "ERA.OUTGOINGTRAINEE57",
}


def node_to_eter(reg: pd.DataFrame) -> dict:
    m = {}
    for k, ids in zip(reg["hei_key"], reg["eter_ids"]):
        if len(ids) == 1:
            m[k] = ids[0]
    return m


def hei_year_counts(d: pd.DataFrame, n2e: dict) -> pd.DataFrame:
    """Participants per ETER ID x academic-year start x measure (SMS/SMT/staff, out/in)."""
    d = d[d["dimension"].eq("intra") | d["source"].eq("LLP Erasmus")]
    d = d.assign(ay=d["academic_year"].str[:4].astype(int))
    rows = []
    for side, col in (("out", "s_node"), ("in", "r_node")):
        e = d.assign(eter=d[col].map(n2e)).dropna(subset=["eter"])
        g = e.groupby(["eter", "ay", "layer"], observed=True)["participants"].sum().unstack("layer", fill_value=0)
        g.columns = [f"{side}_{c}" for c in g.columns]
        rows.append(g)
    out = pd.concat(rows, axis=1).fillna(0).reset_index()
    out["out_staff"] = out.get("out_STA", 0) + out.get("out_STT", 0)
    out["in_staff"] = out.get("in_STA", 0) + out.get("in_STT", 0)
    return out


def eter_counts(eter: pd.DataFrame) -> pd.DataFrame:
    e = eter[["BAS.ETERID", "BAS.REFYEAR"] + list(ETER_VARS.values())].copy()
    e.columns = ["eter", "refyear"] + list(ETER_VARS.keys())
    for c in ETER_VARS:
        e[c] = pd.to_numeric(e[c], errors="coerce")
    e["refyear"] = e["refyear"].astype(int)
    return e


def compare(ours: pd.DataFrame, eter: pd.DataFrame, our_col: str, eter_col: str, lag: int = 0,
            years=None) -> dict:
    """Join ETER reference year t with our academic year t+lag; statistics on HEIs with counts > 0."""
    o = ours[["eter", "ay", our_col]].rename(columns={our_col: "ours"})
    o["refyear"] = o["ay"] - lag
    m = eter[["eter", "refyear", eter_col]].rename(columns={eter_col: "eter_v"}).merge(o, on=["eter", "refyear"])
    if years is not None:
        m = m[m["refyear"].isin(years)]
    m = m.dropna(subset=["eter_v"])
    m = m[(m["eter_v"] > 0) | (m["ours"] > 0)]
    if len(m) < 20:
        return {"n": len(m)}
    m = m.astype({"eter_v": float, "ours": float})
    x, y = np.log1p(m["eter_v"]), np.log1p(m["ours"])
    pos = m[(m["eter_v"] >= 10)]
    ratio = (pos["ours"].astype(float) / pos["eter_v"].astype(float)).replace([np.inf], np.nan).dropna()
    if len(ratio) == 0:
        ratio = pd.Series([np.nan])
    return {
        "n": int(len(m)), "pearson_log": round(float(np.corrcoef(x, y)[0, 1]), 3),
        "spearman": round(float(m["eter_v"].rank().corr(m["ours"].rank())), 3),
        "sum_ratio": round(float(m["ours"].sum() / m["eter_v"].sum()), 3),
        "median_ratio_ge10": round(float(ratio.median()), 3) if ratio.notna().any() else None,
        "share_within_20pct_ge10": round(float(((ratio > 0.8) & (ratio < 1.25)).mean()), 3) if ratio.notna().any() else None,
        "m": m,
    }
