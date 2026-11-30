"""Multilayer indicators of the institution network (intra-European mobility between resolved HEIs).

usage: python scripts/multilayer.py <release_dir>

Writes <release_dir>/analysis/:
  multilayer_overlap.csv       Jaccard overlap of institution pairs between layers, per academic year
  multilayer_staff_lead.csv    new student links preceded by a staff link: probabilities and lift, per year
  multilayer_persistence.csv   persistence of student links with and without a parallel staff link, per year
  multilayer_participation.csv multiplex participation coefficient of institutions (strength over four layers)
Pairs are formed with harmonised identifiers, so that mergers do not create spurious new links.
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd

LAYERS = ["SMS", "SMT", "STA", "STT"]


def load(rel: Path) -> pd.DataFrame:
    e = pd.read_parquet(rel / "edges_yearly.parquet",
                        columns=["academic_year", "layer", "dimension", "s_node", "r_node", "s_harmonised",
                                 "r_harmonised", "participants"])
    hei = ("EC:", "ROR:")
    e = e[(e.dimension == "intra") & e.s_node.str.startswith(hei) & e.r_node.str.startswith(hei)]
    e = e.assign(s=e.s_harmonised.fillna(e.s_node), r=e.r_harmonised.fillna(e.r_node))
    e = e[e.s != e.r]
    e = e.groupby(["academic_year", "layer", "s", "r"], observed=True)["participants"].sum().reset_index()
    return e[e.academic_year < "2024/25"]


def undirected(df: pd.DataFrame) -> set:
    a = np.where(df.s.values < df.r.values, df.s.values, df.r.values)
    b = np.where(df.s.values < df.r.values, df.r.values, df.s.values)
    return set(zip(a, b))


def main(rel: Path) -> None:
    out = rel / "analysis"
    out.mkdir(exist_ok=True)
    e = load(rel)
    years = sorted(e.academic_year.unique())
    by = {(y, l): g for (y, l), g in e.groupby(["academic_year", "layer"], observed=True)}

    # (a) overlap of undirected pairs between layers
    rows = []
    for y in years:
        u = {l: undirected(by[(y, l)]) if (y, l) in by else set() for l in LAYERS}
        for a, b in itertools.combinations(LAYERS, 2):
            if u[a] and u[b]:
                rows.append({"academic_year": y, "layer_a": a, "layer_b": b, "pairs_a": len(u[a]), "pairs_b": len(u[b]),
                             "pairs_both": len(u[a] & u[b]), "jaccard": len(u[a] & u[b]) / len(u[a] | u[b])})
    pd.DataFrame(rows).to_csv(out / "multilayer_overlap.csv", index=False)

    # (b) staff link in t-1 as a precursor of a new student link in t
    def sms(y):
        g = by.get((y, "SMS"))
        return set(zip(g.s, g.r)) if g is not None else set()

    def staff(y):
        g = pd.concat([by[(y, l)] for l in ("STA", "STT") if (y, l) in by]) if any((y, l) in by for l in ("STA", "STT")) \
            else None
        return undirected(g) if g is not None else set()

    rows = []
    for i in range(2, len(years)):
        y, y1, y2 = years[i], years[i - 1], years[i - 2]
        cur, prev = sms(y), sms(y1) | sms(y2)
        S = {s for s, _ in cur}
        R = {r for _, r in cur}
        prior_in = {(s, r) for s, r in prev if s in S and r in R and s != r}
        n_cand = len(S) * len(R) - len(S & R) - len(prior_in)
        st = staff(y1)
        cand_staff = set()
        for a, b in st:
            for s, r in ((a, b), (b, a)):
                if s in S and r in R and (s, r) not in prior_in:
                    cand_staff.add((s, r))
        new = cur - prev
        new_staff = len(new & cand_staff)
        p1 = new_staff / len(cand_staff) if cand_staff else np.nan
        p0 = (len(new) - new_staff) / (n_cand - len(cand_staff))
        rows.append({"academic_year": y, "new_student_links": len(new), "candidate_pairs": n_cand,
                     "candidate_pairs_with_staff_link": len(cand_staff), "new_links_after_staff_link": new_staff,
                     "share_new_links_after_staff_link": new_staff / len(new) if new else np.nan,
                     "p_new_given_staff": p1, "p_new_given_no_staff": p0, "lift": p1 / p0 if p0 else np.nan})
    pd.DataFrame(rows).to_csv(out / "multilayer_staff_lead.csv", index=False)

    # (c) persistence of student links with / without a staff link in the same year
    rows = []
    for i in range(len(years) - 1):
        y, yn = years[i], years[i + 1]
        cur, nxt, st = sms(y), sms(yn), staff(y)
        with_st = {p for p in cur if (min(p), max(p)) in st}
        wo = cur - with_st
        rows.append({"academic_year": y, "student_links": len(cur), "with_staff_link": len(with_st),
                     "persist_with_staff": len(with_st & nxt) / len(with_st) if with_st else np.nan,
                     "persist_without_staff": len(wo & nxt) / len(wo) if wo else np.nan})
    pd.DataFrame(rows).to_csv(out / "multilayer_persistence.csv", index=False)

    # (d) multiplex participation coefficient (in + out strength over the four layers)
    s = pd.concat([e.rename(columns={"s": "node"})[["academic_year", "layer", "node", "participants"]],
                   e.rename(columns={"r": "node"})[["academic_year", "layer", "node", "participants"]]])
    w = s.groupby(["academic_year", "node", "layer"])["participants"].sum().unstack("layer").reindex(columns=LAYERS)
    w = w.fillna(0)
    o = w.sum(axis=1)
    L = len(LAYERS)
    pc = (L / (L - 1)) * (1 - ((w.div(o, axis=0)) ** 2).sum(axis=1))
    res = w.assign(strength=o, participation=pc).reset_index()
    res.to_csv(out / "multilayer_participation.csv", index=False)

    lead = pd.read_csv(out / "multilayer_staff_lead.csv")
    per = pd.read_csv(out / "multilayer_persistence.csv")
    print(lead[["academic_year", "share_new_links_after_staff_link", "lift"]].round(3).to_string(index=False))
    print(per.round(3).to_string(index=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
