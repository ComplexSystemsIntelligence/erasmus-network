"""Node and edge tables of the released dataset."""
from __future__ import annotations

import json
from collections import defaultdict

import numpy as np
import pandas as pd

KEKVA_CODES = [  # 21 universities maintained by public interest trusts (Act IX of 2021), Council Implementing Decision (EU) 2022/2506
    "HU BUDAPES20", "HU DUNAUJ01", "HU DEBRECE01", "HU BUDAPES03", "HU GODOLLO01", "HU BUDAPES29", "HU BUDAPES05",
    "HU BUDAPES27", "HU BUDAPES08", "HU KECSKEM03", "HU NYIREGY04", "HU VESZPRE01", "HU BUDAPES16", "HU SOPRON01",
    "HU GYOR01", "HU SZEGED01", "HU BUDAPES37", "HU BUDAPES42", "HU SAROSPA03", "HU MISKOLC01", "HU PECS01",
]

ALLIANCE_CALL_YEAR = {"1st call": 2019, "2nd call": 2020, "3rd call": 2022, "4th call": 2023, "5th call": 2024,
                      "1st": 2019, "2nd": 2020, "3rd": 2022, "4th": 2023, "5th": 2024}


def harmonised_groups(reg: pd.DataFrame) -> dict:
    """Connected components of Erasmus codes linked through ETER IDs (predecessors/successors, double codes).
    The component is named after its most recent code (an ECHE 2021-27 holder when available)."""
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    ec = reg[reg.hei_key.str.startswith("EC:")]
    for k, ids in zip(ec.hei_key, ec.eter_ids):
        find(k)
        for e in ids:
            union(k, "ETER:" + e)
    comp = defaultdict(list)
    for k in ec.hei_key:
        comp[find(k)].append(k)
    eche = dict(zip(reg.hei_key, reg.in_eche_2127.fillna(False)))
    out = {}
    for members in comp.values():
        if len(members) > 12:            # guard against chaining through ambiguous ETER links
            for m in members:
                out[m] = m
            continue
        best = sorted(members, key=lambda m: (not eche.get(m, False), m))[0]
        for m in members:
            out[m] = best
    return out


def build_nodes(d: pd.DataFrame, reg: pd.DataFrame, ete: pd.DataFrame, link: pd.DataFrame,
                alliances: pd.DataFrame | None = None) -> pd.DataFrame:
    d = d.assign(academic_year=d["academic_year"].astype(str))
    act = pd.concat([
        d.groupby("s_node", observed=True).agg(out_participants=("participants", "sum"),
                                                first_ay=("academic_year", "min"), last_ay=("academic_year", "max")),
        d.groupby("r_node", observed=True).agg(in_participants=("participants", "sum"),
                                                first_ay_in=("academic_year", "min"), last_ay_in=("academic_year", "max")),
    ], axis=1)
    act.index.name = "node_id"
    act = act.reset_index()
    act["first_ay"] = act[["first_ay", "first_ay_in"]].astype(str).replace("nan", "9999").min(axis=1)
    act["last_ay"] = act[["last_ay", "last_ay_in"]].astype(str).replace("nan", "0000").max(axis=1)
    act = act.drop(columns=["first_ay_in", "last_ay_in"]).fillna({"out_participants": 0, "in_participants": 0})
    R = reg.set_index("hei_key")
    E = ete.set_index("eter_id")
    groups = harmonised_groups(reg)
    rows = []
    # names of unresolved strings: the most frequent raw string
    lk = link[link.sid.notna()].sort_values("n", ascending=False).drop_duplicates("sid").set_index("sid")
    for r in act.itertuples():
        k = r.node_id
        base = {"node_id": k, "out_participants": int(r.out_participants), "in_participants": int(r.in_participants),
                "first_academic_year": r.first_ay, "last_academic_year": r.last_ay}
        if k in R.index:
            x = R.loc[k]
            eid = x.eter_ids[0] if len(x.eter_ids) == 1 else None
            ex = E.loc[eid] if eid in E.index else None
            name = (ex.eter_name if ex is not None and ex.eter_name else None) or (x.names[0] if x.names else k)
            name_en = ex.eter_name_en if ex is not None else None
            base.update({
                "node_type": "HEI (Erasmus code)" if k.startswith("EC:") else "HEI (ROR, partner country)",
                "name": name, "name_en": name_en, "country": x.country,
                "city": (x.cities[0] if x.cities else None), "erasmus_code": x.erasmus_code,
                "pic": x.pic, "oid": x.oid, "eter_id": eid, "eter_ids_all": ";".join(x.eter_ids) or None,
                "ror_id": x.ror_id, "grid_id": x.grid_id, "website": x.website,
                "lat": x.lat, "lon": x.lon, "coord_source": x.coord_source,
                "nuts2": ex.nuts2 if ex is not None else None, "nuts3": ex.nuts3 if ex is not None else None,
                "eter_legal_status": ex.legal_status if ex is not None else None,
                "in_eche_2021_2027": bool(x.in_eche_2127), "in_2020_release": bool(x.in_llp_release),
                "harmonised_id": groups.get(k, k),
                "alliance": ";".join(ex.alliances) if ex is not None and ex.alliances else None,
                "kekva": bool(x.erasmus_code in KEKVA_CODES) if x.erasmus_code else False,
            })
        elif k.startswith("U:"):
            cc, city, nm = k[2:].split("|", 2)
            raw = lk.org.get(k) if k in lk.index else nm
            base.update({"node_type": "unresolved organisation", "name": raw, "country": cc, "city": city,
                         "harmonised_id": k, "kekva": False})
        elif k.startswith("UNK:"):
            rest = k[4:]
            cc, city = (rest.split("|", 1) + [""])[:2]
            base.update({"node_type": "unknown organisation (missing name)", "name": None, "country": cc,
                         "city": city or None, "harmonised_id": k, "kekva": False})
        else:
            base.update({"node_type": "other", "name": k, "harmonised_id": k, "kekva": False})
        rows.append(base)
    nodes = pd.DataFrame(rows)
    if alliances is not None and len(alliances):
        call = alliances.drop_duplicates("alliance").set_index("alliance")["call_year"].to_dict()
        nodes["alliance_call_year"] = nodes["alliance"].map(
            lambda a: min([call.get(x, np.nan) for x in str(a).split(";")]) if isinstance(a, str) else np.nan)
    return nodes


def build_edges(d: pd.DataFrame, harmonised: dict | None = None) -> pd.DataFrame:
    """Aggregated directed weighted edges per academic year, layer and dimension."""
    keys = ["academic_year", "layer", "dimension", "s_node", "r_node"]
    d = d[keys + ["gender", "participants", "short_term", "duration_days"]].assign(fem=(d["gender"] == "F") * d["participants"],
                 short=d["short_term"].astype(bool) * d["participants"],
                 pdays=d["duration_days"].fillna(0) * d["participants"])
    g = d.groupby(keys, observed=True).agg(participants=("participants", "sum"), female=("fem", "sum"),
                                           short_term=("short", "sum"), person_days=("pdays", "sum")).reset_index()
    g = g[g.participants > 0]
    g["mean_duration_days"] = (g["person_days"] / g["participants"]).round(1)
    if harmonised:
        g["s_harmonised"] = g["s_node"].map(lambda k: harmonised.get(k, k))
        g["r_harmonised"] = g["r_node"].map(lambda k: harmonised.get(k, k))
    return g.drop(columns=["person_days"])
