"""Descriptive network analysis and the change analyses reported in the data descriptor."""
from __future__ import annotations

import numpy as np
import pandas as pd
import igraph as ig

R_EARTH = 6371.0088


def haversine(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * R_EARTH * np.arcsin(np.sqrt(a))


def hei_edges(edges: pd.DataFrame, layer: str | list, years=None, dimension="intra") -> pd.DataFrame:
    layers = [layer] if isinstance(layer, str) else layer
    e = edges[edges.layer.isin(layers)]
    if dimension:
        e = e[e.dimension == dimension]
    e = e[e.s_node.astype(str).str.startswith(("EC:", "ROR:")) & e.r_node.astype(str).str.startswith(("EC:", "ROR:"))]
    e = e[e.s_node.astype(str) != e.r_node.astype(str)]
    if years is not None:
        e = e[e.academic_year.isin(years)]
    return e


def gini(x):
    x = np.sort(np.asarray(x, float))
    if x.sum() == 0:
        return np.nan
    n = len(x)
    return float((2 * np.arange(1, n + 1) - n - 1).dot(x) / (n * x.sum()))


def year_metrics(e: pd.DataFrame, coords: pd.DataFrame, seed: int = 1) -> dict:
    g = e.groupby(["s_node", "r_node"], observed=True)["participants"].sum().reset_index()
    g["s_node"], g["r_node"] = g.s_node.astype(str), g.r_node.astype(str)
    G = ig.Graph.TupleList(g[["s_node", "r_node", "participants"]].itertuples(index=False), directed=True,
                           edge_attrs=["weight"])
    n, m = G.vcount(), G.ecount()
    w = np.array(G.es["weight"], float)
    # weighted reciprocity: share of weight that is reciprocated (min of both directions)
    key = dict(zip(zip(g.s_node, g.r_node), g.participants))
    recip = sum(min(v, key.get((b, a), 0)) for (a, b), v in key.items()) / max(g.participants.sum(), 1)
    U = G.as_undirected(mode="collapse", combine_edges="sum")
    instr = np.array(G.strength(mode="in", weights="weight"))
    outstr = np.array(G.strength(mode="out", weights="weight"))
    comm = U.community_multilevel(weights="weight", return_levels=False)
    c = coords.reindex(g.s_node.values)[["lat", "lon"]].values
    d = coords.reindex(g.r_node.values)[["lat", "lon"]].values
    dist = haversine(c[:, 0], c[:, 1], d[:, 0], d[:, 1])
    ok = np.isfinite(dist)
    top = np.sort(w)[::-1]
    return {
        "nodes": n, "edges": m, "participants": int(w.sum()), "density": m / (n * (n - 1)) if n > 1 else np.nan,
        "mean_out_degree": m / n if n else np.nan, "weighted_reciprocity": round(recip, 4),
        "clustering_global": round(U.transitivity_undirected(), 4),
        "degree_assortativity": round(G.assortativity_degree(directed=True), 4),
        "gini_in_strength": round(gini(instr), 4), "gini_out_strength": round(gini(outstr), 4),
        "top1pct_edge_weight_share": round(top[: max(1, m // 100)].sum() / w.sum(), 4),
        "modularity": round(U.modularity(comm, weights="weight"), 4), "communities": len(comm),
        "mean_distance_km": round(float(np.average(dist[ok], weights=g.participants.values[ok])), 1),
        "median_distance_km": round(float(np.median(np.repeat(dist[ok], g.participants.values[ok].astype(int)))), 1)
        if ok.sum() else np.nan,
    }


def persistence(e: pd.DataFrame, y1: str, y2: str) -> dict:
    a = e[e.academic_year == y1].groupby(["s_node", "r_node"], observed=True)["participants"].sum()
    b = e[e.academic_year == y2].groupby(["s_node", "r_node"], observed=True)["participants"].sum()
    a, b = a[a > 0], b[b > 0]
    ia, ib = set(a.index), set(b.index)
    inter = ia & ib
    return {"y1": y1, "y2": y2, "edges_y1": len(ia), "edges_y2": len(ib),
            "jaccard": round(len(inter) / len(ia | ib), 4),
            "share_y1_edges_kept": round(len(inter) / len(ia), 4),
            "share_y1_weight_on_kept": round(a[list(inter)].sum() / a.sum(), 4) if inter else 0.0,
            "share_y2_weight_on_old": round(b[list(inter)].sum() / b.sum(), 4) if inter else 0.0}


def backbone_disparity(g: pd.DataFrame, alpha: float = 0.01) -> pd.DataFrame:
    """Disparity filter (Serrano, Boguna, Vespignani 2009) on a directed weighted edge list (out-going view)."""
    g = g.copy()
    s = g.groupby("s_node")["participants"].transform("sum")
    k = g.groupby("s_node")["participants"].transform("count")
    p = g["participants"] / s
    g["alpha_out"] = np.where(k > 1, (1 - p) ** (k - 1), 1.0)
    s2 = g.groupby("r_node")["participants"].transform("sum")
    k2 = g.groupby("r_node")["participants"].transform("count")
    p2 = g["participants"] / s2
    g["alpha_in"] = np.where(k2 > 1, (1 - p2) ** (k2 - 1), 1.0)
    g["backbone"] = (g["alpha_out"] < alpha) | (g["alpha_in"] < alpha)
    return g
