"""End-to-end build of the Erasmus mobility network dataset (version 4)."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .harmonise import harmonise_all
from .linkage import HE_HINT, Linker
from .registry import build_register
from .structural import Structural
from .textnorm import norm_city, norm_name

SIDE = {"S": ("sending_country", "sending_city", "sending_org"),
        "R": ("receiving_country", "receiving_city", "receiving_org")}


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def string_id(c, city, org):
    return "U:" + c + "|" + norm_city(city) + "|" + (norm_name(org) or str(org).upper())


def triples_of(d: pd.DataFrame) -> pd.DataFrame:
    e = d[d["source"] == "Erasmus+"]
    parts = []
    for side, cols in SIDE.items():
        g = e.groupby(list(cols), observed=True)["participants"].sum().reset_index()
        g.columns = ["country", "city", "org", "n"]
        g["side"] = side
        parts.append(g)
    t = pd.concat(parts)
    return t.groupby(["country", "city", "org"]).agg(
        n=("n", "sum"), sides=("side", lambda x: "".join(sorted(set(x))))).reset_index()


def compute_prior(reg, d, tr):
    l = d[d["source"] == "LLP Erasmus"]
    pr = pd.concat([l.groupby("sending_code")["participants"].sum(),
                    l.groupby("receiving_code")["participants"].sum()]).groupby(level=0).sum()
    llp = {f"EC:{k}": int(v) for k, v in pr.items() if k}
    L0 = Linker(reg)
    top = tr[tr["sides"].str.contains("S") | (tr["n"] >= 20)]
    r0 = L0.link_table(top, fuzzy_mask=pd.Series(False, index=top.index))
    ex = r0[r0["rule"].fillna("").str.startswith("exact-name")].groupby("hei_key")["n"].sum().to_dict()
    return {k: max(ex.get(k, 0), llp.get(k, 0)) for k in set(ex) | set(llp)}


def assign_nodes(d: pd.DataFrame, link: pd.DataFrame) -> pd.DataFrame:
    km = {k: v for k, v in zip(zip(link.country, link.city, link.org), link.hei_key) if isinstance(v, str)}
    sm = {k: v for k, v in zip(zip(link.country, link.city, link.org), link.sid) if isinstance(v, str)}
    for side, (cc, ci, og) in SIDE.items():
        keys = list(zip(d[cc], d[ci], d[og]))
        d[f"{side.lower()}_node"] = [km.get(k) or sm.get(k) or "X" for k in keys]
    return d


def structural_pass(d, link, reg, min_mass=10, verify=True):
    cols = list(SIDE["S"]) + list(SIDE["R"])
    e = d[d["source"] == "Erasmus+"].groupby(cols, observed=True)["participants"].sum().reset_index()
    log(f"  {len(e):,} distinct organisation pairs")
    link["s_cos"] = np.nan
    for it in range(2):
        e = assign_nodes(e, link)
        S = Structural(e[(e.s_node != "X") & (e.r_node != "X")], reg)
        un = link[link.hei_key.isna() & link.sid.notna()]
        agg = un.groupby("sid").agg(country=("country", "first"), city=("city", "first"), n=("n", "sum")).reset_index()
        agg = agg[agg.n >= min_mass]
        res = {}
        for r in agg.itertuples():
            rr = S.resolve(r.sid, r.country, r.city)
            if rr["s_key"]:
                res[r.sid] = rr
        log(f"  structural iteration {it}: {len(agg)} candidates, {len(res)} resolved")
        m = link.sid.isin(res) & link.hei_key.isna()
        link.loc[m, "hei_key"] = link.loc[m, "sid"].map(lambda x: res[x]["s_key"])
        link.loc[m, "tier"] = "S"
        link.loc[m, "rule"] = "structural"
        link.loc[m, "s_cos"] = link.loc[m, "sid"].map(lambda x: res[x]["s_cos"])
    if verify:
        # hide non-exact lexical links and test them structurally
        cand = link[link.tier.isin(["B", "C"]) & ~link.rule.fillna("").str.startswith("exact") & (link.n >= 30)]
        hidden = link.copy()
        hidden.loc[cand.index, "hei_key"] = None
        e = assign_nodes(e, hidden)
        S = Structural(e[(e.s_node != "X") & (e.r_node != "X")], reg)
        n_conf = n_corr = 0
        for idx, r in cand.iterrows():
            rr = S.resolve(r.sid, r.country, r.city)
            if rr["s_key"] is None:
                continue
            if rr["s_key"] == r.hei_key:
                link.at[idx, "rule"] = r.rule + "+structurally-confirmed"
                link.at[idx, "s_cos"] = rr["s_cos"]
                n_conf += 1
            elif rr["s_cos"] >= 0.6:
                link.at[idx, "rule"] = f"structural-correction(was {r.hei_key} by {r.rule})"
                link.at[idx, "hei_key"] = rr["s_key"]
                link.at[idx, "tier"] = "S"
                link.at[idx, "s_cos"] = rr["s_cos"]
                n_corr += 1
        log(f"  verification: {len(cand)} lexical links tested, {n_conf} confirmed, {n_corr} corrected")
    return link


def propagate_names(link: pd.DataFrame) -> pd.DataFrame:
    """An organisation string resolved with confidence (tiers A, B, S) in one city spelling of a country
    resolves the same string in other spellings ('Varsovie', 'Warschau') when the mapping is unique."""
    from .textnorm import norm_acronym
    key = lambda org: (norm_name(org) or "") + "#" + norm_acronym(org)
    ok = link[link.tier.isin(["A", "B", "S"]) & link.org.str.len().gt(0)]
    mp = ok.assign(k=ok.org.map(key)).groupby(["country", "k"]).hei_key.agg(lambda s: set(s))
    mp = {i: next(iter(v)) for i, v in mp.items() if len(v) == 1}
    un = link.hei_key.isna() & link.org.str.len().gt(0)
    ks = [(c, key(o)) for c, o in zip(link.loc[un, "country"], link.loc[un, "org"])]
    hit = [mp.get(k) for k in ks]
    idx = link.index[un]
    n = 0
    for i, h in zip(idx, hit):
        if h:
            link.at[i, "hei_key"] = h
            link.at[i, "tier"] = "C"
            link.at[i, "rule"] = "name-propagation"
            n += 1
    log(f"  name propagation: {n:,} further strings resolved")
    return link


def run(source: Path, work: Path) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    log("harmonising mobility records")
    d = harmonise_all(source)
    for c in ("sending_city", "receiving_city", "sending_org", "receiving_org", "sending_code", "receiving_code",
              "field_h", "field_isced_f", "activity", "period", "academic_year", "academic_year_reported", "start_month"):
        d[c] = d[c].astype("category")
    log(f"  {len(d):,} records, {d.participants.sum():,} participants")
    log("building the HEI register")
    reg, ete = build_register(source)
    log(f"  {len(reg):,} register entities ({reg.hei_key.str.startswith('EC:').sum():,} with Erasmus code)")
    tr = triples_of(d)
    log(f"  {len(tr):,} distinct organisation strings")
    prior = compute_prior(reg, d, tr)
    L = Linker(reg, prior)
    nn = tr.org.map(norm_name)
    fm = tr.sides.str.contains("S") | (tr.n >= 5) | nn.str.contains(HE_HINT.pattern.replace("(", "(?:", 1))
    log("lexical linkage")
    link = L.link_table(tr, fuzzy_mask=fm)
    link["sid"] = [string_id(a, b, c) if c else None for a, b, c in zip(link.country, link.city, link.org)]
    log("structural disambiguation")
    link = structural_pass(d, link, reg)
    link = propagate_names(link)
    del L
    parts = []
    for y, g in d.groupby(d["calendar_year"].fillna(0), observed=True):
        parts.append(assign_nodes(g.copy(), link))
    d = pd.concat(parts, ignore_index=True)
    del parts
    # LLP records carry Erasmus codes
    llp = d["source"] == "LLP Erasmus"
    for side, cc_col in (("sending", "s_node"), ("receiving", "r_node")):
        code = d.loc[llp, f"{side}_code"].astype(str)
        ctry = d.loc[llp, f"{side}_country"].astype(str).replace("nan", "")
        d.loc[llp, cc_col] = np.where(code.ne("") & code.ne("nan"), "EC:" + code, "UNK:" + ctry)
    # missing organisation names -> city-level unknown nodes
    for side, (cc, ci, og) in SIDE.items():
        col = f"{side.lower()}_node"
        m = d[col].eq("X")
        d.loc[m, col] = "UNK:" + d.loc[m, cc].astype(str) + "|" + d.loc[m, ci].astype(str).map(norm_city)
    d["s_node"] = d["s_node"].astype("category")
    d["r_node"] = d["r_node"].astype("category")
    d.to_parquet(work / "mobility_linked.parquet", index=False)
    link.to_parquet(work / "linkage.parquet", index=False)
    reg.to_pickle(work / "register.pkl")
    ete.to_pickle(work / "eter_entities.pkl")
    return {"records": len(d)}
