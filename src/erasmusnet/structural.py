"""Structural (network-based) disambiguation of organisation strings.

An unresolved string u (e.g. an acronym used since 2021) is compared with the register
entities located in the same country and city through its *partner profile*: the vector
of participants exchanged with already resolved institutions. Inter-institutional
agreements are persistent, so the same institution keeps a similar profile under
different names. The method is validated by hiding known links (hold-out test).
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd

from .linkage import city_match
from .textnorm import norm_city, norm_name


def _profiles(edges: pd.DataFrame, a: str, b: str) -> dict:
    """edges with columns a (node), b (partner), participants -> {node: {partner: weight}}"""
    prof = defaultdict(lambda: defaultdict(float))
    g = edges.groupby([a, b], observed=True)["participants"].sum()
    for (u, p), w in g.items():
        prof[u][p] += w
    return prof


def _cos(x: dict, y: dict) -> float:
    if not x or not y:
        return 0.0
    common = set(x) & set(y)
    if not common:
        return 0.0
    num = sum(x[k] * y[k] for k in common)
    nx = np.sqrt(sum(v * v for v in x.values()))
    ny = np.sqrt(sum(v * v for v in y.values()))
    return float(num / (nx * ny))


class Structural:
    def __init__(self, rows: pd.DataFrame, register: pd.DataFrame):
        """rows: Erasmus+ records with s_node/r_node (resolved key or 'U:<string id>') and participants."""
        self.reg = register.set_index("hei_key")
        both = pd.concat([
            rows[["s_node", "r_node", "participants"]].rename(columns={"s_node": "u", "r_node": "p"}),
            rows[["r_node", "s_node", "participants"]].rename(columns={"r_node": "u", "s_node": "p"}),
        ])
        both = both[both["p"].str.startswith(("EC:", "ROR:"))]       # only resolved partners carry signal
        self.prof = _profiles(both, "u", "p")
        self.by_place = defaultdict(list)
        for k, r in self.reg.iterrows():
            if k in self.prof:
                for c in r.cities_norm or [""]:
                    self.by_place[(r.country, c)].append(k)

    def candidates(self, country: str, city: str) -> list[str]:
        cn = norm_city(city)
        out = []
        for (cc, c), ks in self.by_place.items():
            if cc == country and (c == cn or city_match(cn, [c])):
                out.extend(ks)
        return sorted(set(out))

    def resolve(self, u: str, country: str, city: str, exclude: str | None = None) -> dict:
        pu = self.prof.get(u, {})
        mass = sum(pu.values())
        res = {"s_key": None, "s_cos": np.nan, "s_cos2": np.nan, "s_ncand": 0, "s_mass": mass}
        if mass < 10:
            return res
        cands = [k for k in self.candidates(country, city) if k != exclude]
        res["s_ncand"] = len(cands)
        if not cands:
            return res
        sims = sorted(((k, _cos(pu, self.prof.get(k, {}))) for k in cands), key=lambda x: -x[1])
        k1, c1 = sims[0]
        c2 = sims[1][1] if len(sims) > 1 else 0.0
        res.update({"s_cos": round(c1, 3), "s_cos2": round(c2, 3)})
        if c1 >= 0.5 and (c1 - c2 >= 0.15 or c2 <= 0.5 * c1):
            res["s_key"] = k1
        return res
