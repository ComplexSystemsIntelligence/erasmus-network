#!/usr/bin/env python3
"""Data figures of the data descriptor (PDF) from the release files.

usage: python scripts/figures.py <release_dir> <work_dir> <figure_dir> <naturalearth_geojson>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                       # noqa: E402
from matplotlib.patches import Polygon as MplPoly    # noqa: E402
import numpy as np                                    # noqa: E402
import pandas as pd                                   # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from erasmusnet.analysis import hei_edges, backbone_disparity   # noqa: E402

rel, work, fig, ne = map(Path, sys.argv[1:5])
fig.mkdir(parents=True, exist_ok=True)
PE = "#285780"
LAYER = {"SMS": ("#2a6db0", "Student mobility for studies"), "SMT": ("#f47230", "Student traineeships"),
         "STA": ("#00b894", "Staff teaching"), "STT": ("#f2a600", "Staff training")}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.edgecolor": "#999999", "axes.labelcolor": "#333333",
                     "xtick.color": "#555555", "ytick.color": "#555555", "axes.grid": True, "grid.color": "#e6e6e6",
                     "grid.linewidth": 0.6, "legend.frameon": False})
tot = pd.read_csv(rel / "analysis" / "totals_by_layer.csv", index_col=0)
years = list(tot.index)
x = np.arange(len(years))


def period_bands(ax):
    i14 = years.index("2014/15")
    i21 = years.index("2021/22")
    ax.axvspan(-0.5, i14 - 0.5, color="#f3f6fa", zorder=0)
    ax.axvspan(i21 - 0.5, len(years) - 0.5, color="#f3f6fa", zorder=0)
    yl = ax.get_ylim()[1]
    for xx, t in ((i14 / 2 - 0.5, "LLP Erasmus"), ((i14 + i21) / 2 - 0.5, "Erasmus+ 2014–2020"),
                  ((i21 + len(years)) / 2 - 0.5, "Erasmus+ 2021–2027")):
        ax.text(xx, yl * 0.98, t, ha="center", va="top", fontsize=7, color="#555555")
    ax.axvspan(len(years) - 1.5, len(years) - 0.5, color="white", hatch="////", edgecolor="#cccccc", lw=0, zorder=0.5)


# ------------------------------------------------------------------ Fig 2: participants by layer
f, ax = plt.subplots(figsize=(7.0, 3.0))
ylab = []
for k, (c, lab) in LAYER.items():
    ax.plot(x, tot[k] / 1000, color=c, lw=2, marker="o", ms=3.5, label=lab)
    ylab.append([tot[k].iloc[-1] / 1000, lab, c])
ylab.sort()
for i in range(1, len(ylab)):
    if ylab[i][0] - ylab[i - 1][0] < 14:
        ylab[i][0] = ylab[i - 1][0] + 14
for yv, lab, c in ylab:
    ax.text(x[-1] + 0.35, yv, lab, color="#333333", fontsize=6.5, va="center")
ax.set_xticks(x, years, rotation=45, ha="right", fontsize=6.5)
ax.set_xlim(-0.5, len(years) + 3.2)
ax.set_ylabel("participants (thousands)")
ax.set_ylim(0, 300)
period_bands(ax)
for lab, yy, yt in (("COVID-19", "2020/21", 160), ("UK exit", "2022/23", 175), ("KEKVA measure", "2023/24", 195)):
    i = years.index(yy)
    ax.annotate(lab, (i, yt - 12), xytext=(i, yt), ha="center", fontsize=6.3, color="#444444",
                arrowprops=dict(arrowstyle="-", color="#999999", lw=0.6))
ax.text(len(years) - 1, 262, "partial", ha="center", fontsize=6, color="#777777")
f.tight_layout()
f.savefig(fig / "fig_participants.pdf")
plt.close(f)

# ------------------------------------------------------------------ Fig 3: linkage coverage (sending side)
tiers = pd.read_csv(rel / "validation_linkage_tiers_sending.csv", index_col=0)
cov = pd.read_csv(rel / "validation_coverage.csv")
cv = cov.groupby("academic_year").apply(lambda g: pd.Series({
    k: np.average(g[f"sending_{k}"], weights=g.participants) for k in ("resolved", "unresolved", "missing")}))
f, ax = plt.subplots(figsize=(7.0, 2.6))
ax.set_position([0.08, 0.2, 0.62, 0.75])
cols = [("A", "#1d4f86", "A: exact name"), ("B", "#4f86c6", "B: acronym / strong fuzzy"),
        ("C", "#9cc0e8", "C: weaker lexical evidence"), ("S", "#00b894", "S: structural"),
        ("none", "#d9d9d9", "not resolved / missing name")]
bottom = np.zeros(len(years))
for i, y in enumerate(years):
    if y in tiers.index:
        continue
    ax.bar(i, cv.loc[y, "resolved"], color="#7d8fa6", width=0.8, label="Erasmus code in source (LLP)" if i == 0 else None)
    ax.bar(i, 1 - cv.loc[y, "resolved"], bottom=cv.loc[y, "resolved"], color="#d9d9d9", width=0.8)
for k, c, lab in cols:
    vals = np.array([tiers.loc[y, k] if (y in tiers.index and k in tiers.columns) else 0 for y in years])
    ax.bar(x, vals, bottom=bottom, color=c, width=0.8, label=lab, edgecolor="white", linewidth=0.6)
    bottom += vals
ax.set_xticks(x, years, rotation=45, ha="right", fontsize=6.5)
ax.set_ylim(0, 1)
ax.set_yticks([0, .25, .5, .75, 1], ["0", "25%", "50%", "75%", "100%"])
ax.set_ylabel("share of participants")
ax.legend(ncol=3, fontsize=6.5, loc="upper left", bbox_to_anchor=(1.01, 1.0))
ax.grid(axis="x", visible=False)
ax.legend(ncol=1, fontsize=6.5, loc="upper left", bbox_to_anchor=(1.01, 1.0))
f.savefig(fig / "fig_coverage.pdf", bbox_inches="tight")
plt.close(f)

# ------------------------------------------------------------------ Fig 4: ETER validation
f, axs = plt.subplots(1, 2, figsize=(7.0, 3.0))
val = pd.read_csv(rel / "validation_eter.csv")
for ax, oc, title in zip(axs, ("in_SMS", "out_SMS"), (r"$\bf{a}$  Incoming students (studies)", r"$\bf{b}$  Outgoing students (studies)")):
    m = pd.read_parquet(work / f"eter_pairs_{oc}.parquet")
    hb = ax.hexbin(np.log10(m.eter_v + 1), np.log10(m.ours + 1), gridsize=45, mincnt=1, cmap="Blues", bins="log",
                   linewidths=0)
    lim = [0, 3.8]
    ax.plot(lim, lim, color="#ec4647", lw=1, ls="--")
    ax.set_xlim(lim)
    ax.set_ylim(lim)
    t = [1, 10, 100, 1000]
    ax.set_xticks(np.log10(np.array(t) + 1), t)
    ax.set_yticks(np.log10(np.array(t) + 1), t)
    ax.set_xlabel("ETER/EHESO count (HEI-year)")
    ax.set_ylabel("this dataset")
    r = val[(val.ours == oc) & (val.years == "all")].iloc[0]
    ax.set_title(title, fontsize=8, loc="left")
    ax.text(0.04, 0.96, f"n = {int(r.n):,}\nPearson (log) = {r.pearson_log:.2f}\nSpearman = {r.spearman:.2f}\n"
                        f"median ratio = {r.median_ratio_ge10:.2f}", transform=ax.transAxes, va="top", fontsize=6.5)
    ax.grid(False)
f.tight_layout()
f.savefig(fig / "fig_eter.pdf")
plt.close(f)

# ------------------------------------------------------------------ Fig 5: backbone map 2023/24
E = pd.read_parquet(rel / "edges_yearly.parquet")
E["academic_year"] = E.academic_year.astype(str)
nodes = pd.read_parquet(rel / "nodes.parquet").set_index("node_id")
gj = json.loads(Path(ne).read_text())
f, axs = plt.subplots(1, 2, figsize=(7.2, 3.6))
for ax, yy, lab in zip(axs, ("2013/14", "2023/24"), ("a", "b")):
    for ft in gj["features"]:
        geom = ft["geometry"]
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        for poly in polys:
            ax.add_patch(MplPoly(np.array(poly[0]), closed=True, fc="#f4f4f4", ec="#c8c8c8", lw=0.3))
    e = hei_edges(E, "SMS", [yy])
    g = e.groupby(["s_node", "r_node"], observed=True).participants.sum().reset_index()
    g["s_node"], g["r_node"] = g.s_node.astype(str), g.r_node.astype(str)
    b = backbone_disparity(g, alpha=0.001)
    b = b[b.backbone].sort_values("participants")
    a = nodes.reindex(b.s_node)[["lon", "lat"]].values
    c = nodes.reindex(b.r_node)[["lon", "lat"]].values
    w = b.participants.values
    for (x0, y0), (x1, y1), ww in zip(a, c, w):
        if np.isfinite([x0, y0, x1, y1]).all():
            ax.plot([x0, x1], [y0, y1], color=PE, lw=0.15 + 1.2 * ww / w.max(), alpha=0.25 + 0.6 * ww / w.max())
    st = pd.concat([g.groupby("r_node").participants.sum()]).rename("in")
    nn = nodes.reindex(st.index)
    ax.scatter(nn.lon, nn.lat, s=2 + 40 * st.values / st.max(), color="#f47230", ec="white", lw=0.3, zorder=3)
    ax.set_xlim(-11, 34)
    ax.set_ylim(35, 66)
    ax.set_aspect(1.5)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title(rf"$\bf{{{lab}}}$  {yy}: {len(b):,} backbone edges of {len(g):,}", fontsize=8, loc="left")
f.tight_layout()
f.savefig(fig / "fig_backbone_map.pdf", dpi=300)
plt.close(f)

# ------------------------------------------------------------------ Fig 6: change analyses
per = pd.read_csv(rel / "network_persistence_sms.csv")
dest = pd.read_csv(rel / "analysis" / "destination_shares_sms_intra.csv", index_col=0)
al = json.loads((rel / "analysis" / "alliances_did.json").read_text())
kk = json.loads((rel / "analysis" / "kekva_event.json").read_text())
f, axs = plt.subplots(2, 2, figsize=(7.2, 5.4))
ax = axs[0, 0]
pc = per[[years.index(b) == years.index(a) + 1 for a, b in zip(per.y1, per.y2)]]
xx = np.arange(len(pc))
ax.bar(xx, pc.jaccard, color=["#ec4647" if y in ("2020/21", "2021/22") else ("#f2a600" if y == "2014/15" else "#2a6db0")
                              for y in pc.y2], width=0.75)
ax.set_xticks(xx, [y[2:] for y in pc.y2], rotation=90, fontsize=6.5)
ax.set_ylabel("Jaccard index of edge sets")
ax.set_title(r"$\bf{a}$  Year-to-year persistence of HEI pairs (SMS)", fontsize=8, loc="left")
ax = axs[0, 1]
for cc, c, dy in (("UK", "#2a6db0", 0.0), ("IE", "#00b894", -0.35), ("NL", "#f47230", 0.0), ("MT", "#f2a600", 0.0)):
    ax.plot(np.arange(len(dest)), dest[cc] * 100, color=c, lw=2, marker="o", ms=3, label=cc)
    last = dest[cc].dropna()
    ax.text(len(last) - 1 + 0.4, last.iloc[-1] * 100 + dy if len(last) else 0, cc, fontsize=7, va="center")
ax.set_xticks(np.arange(len(dest)), [y[2:] for y in dest.index], rotation=90, fontsize=6.5)
ax.set_ylabel("share of intra-European SMS (%)")
ax.set_title(r"$\bf{b}$  Destination shares around the UK exit", fontsize=8, loc="left")
ax = axs[1, 0]
for layer, c, off in (("SMS", "#2a6db0", -0.1), ("STA", "#00b894", 0.1)):
    ev = al[layer]["event"]
    ks = sorted(int(k) for k in ev)
    co = np.array([ev[str(k)][0] for k in ks])
    se = np.array([ev[str(k)][1] for k in ks])
    ks = np.array(ks)
    ks_all = np.append(ks, -1)
    co_all = np.append(co, 0)
    o = np.argsort(ks_all)
    ax.errorbar(ks + off, np.exp(co) - 1, yerr=[np.exp(co) - np.exp(co - 1.96 * se), np.exp(co + 1.96 * se) - np.exp(co)],
                fmt="o", color=c, ms=3.5, lw=1, capsize=0, label=layer)
    ax.plot(ks_all[o] + off, np.exp(co_all[o]) - 1, color=c, lw=1, alpha=0.6)
ax.axhline(0, color="#999999", lw=0.8)
ax.axvline(-0.5, color="#999999", lw=0.8, ls=":")
ax.set_xlabel("years relative to joining the same alliance")
ax.set_ylabel("change in pair flow (PPML)")
ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
ax.legend(fontsize=7, loc="upper left")
ax.set_title(r"$\bf{c}$  European Universities alliances (event study)", fontsize=8, loc="left")
ax = axs[1, 1]
for key, c, lab, off in (("SMS_out", "#2a6db0", "outgoing students", -0.15), ("STA_out", "#00b894", "outgoing teaching staff", 0),
                         ("SMS_in", "#f47230", "incoming students", 0.15)):
    ev = kk[key]["event"]
    ys = sorted(int(k) for k in ev)
    co = np.array([ev[str(y)][0] for y in ys])
    se = np.array([ev[str(y)][1] for y in ys])
    ys = np.array(ys)
    ax.errorbar(ys + off, np.exp(co) - 1, yerr=[np.exp(co) - np.exp(co - 1.96 * se), np.minimum(np.exp(co + 1.96 * se) - np.exp(co), 3)],
                fmt="o", color=c, ms=3.5, lw=1, capsize=0, label=lab)
ax.axhline(0, color="#999999", lw=0.8)
ax.axvline(2022.5, color="#999999", lw=0.8, ls=":")
ax.set_ylim(-1.05, 1.2)
ax.set_xticks(range(2014, 2025), [f"{str(y)[2:]}/{str(y + 1)[2:]}" for y in range(2014, 2025)], rotation=90, fontsize=6.5)
ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
ax.set_ylabel("KEKVA vs. comparison HEIs")
ax.legend(fontsize=6.5, loc="lower left")
ax.set_title(r"$\bf{d}$  Hungarian KEKVA universities (June–Dec. starts)", fontsize=8, loc="left")
f.tight_layout()
f.savefig(fig / "fig_change.pdf")
plt.close(f)
print("figures written to", fig)
