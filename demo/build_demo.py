"""Build demo/erasmus_regional_multilayer_demo.ipynb (run, then execute with nbconvert).

usage: python demo/build_demo.py
"""
from pathlib import Path

import nbformat as nbf

nb = nbf.v4.new_notebook()
C = []


def md(s):
    C.append(nbf.v4.new_markdown_cell(s.strip("\n")))


def code(s):
    C.append(nbf.v4.new_code_cell(s.strip("\n")))


md(r"""
# Erasmus institution network 2008–2024: regions and layers

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/ComplexSystemsIntelligence/erasmus-network/blob/main/demo/erasmus_regional_multilayer_demo.ipynb)

This notebook shows two things that the release makes possible and that open data aggregated to countries or to places cannot:

1. **Regional analysis built up from institutions.** Every node carries coordinates and NUTS 2021/2024 codes, so the same records can be aggregated to NUTS 2 regions, broken down again to the institutions behind a regional total, and measured in kilometres.
2. **The layers kept together.** Student and staff mobility are separate layers between the same institutions. Read together, they show how staff exchanges precede and stabilise student exchanges.

The notebook runs in Google Colab or locally. It reads the release files directly; set `ERASMUS_RELEASE` to a local folder to use a downloaded copy.

*Gadár, L. & Abonyi, J. Erasmus institution network 2008–2024, release 4.0.0. Data CC BY 4.0.*
""")

md("## Setup")
code(r"""
%pip install -q pandas pyarrow geopandas matplotlib
""")
code(r"""
import os, json, urllib.request
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

BASE = os.environ.get("ERASMUS_RELEASE",
       "https://raw.githubusercontent.com/ComplexSystemsIntelligence/erasmus-network/data/release/v4.0.0")
NUTS_URL = "https://raw.githubusercontent.com/eurostat/Nuts2json/master/pub/v2/2021/4326/20M/nutsrg_{}.json"
CACHE = Path("erasmus_cache"); CACHE.mkdir(exist_ok=True)

def get(name):
    # local path or cached download of a release file
    if not BASE.startswith("http"):
        return Path(BASE) / name
    p = CACHE / name
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(f"{BASE}/{name}", p)
    return p

# Pannon Egyetem colours and the layer colours of the dashboard
PE, INK, MUTED = "#285780", "#17324d", "#5e6e80"
LC = {"SMS": "#2a6db0", "SMT": "#f47230", "STA": "#00b894", "STT": "#f2a600"}
LNAME = {"SMS": "students, studies", "SMT": "students, traineeships", "STA": "staff, teaching", "STT": "staff, training"}
plt.rcParams.update({"figure.dpi": 110, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#9fb0c2", "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.titleweight": "bold", "axes.titlesize": 12, "axes.titlecolor": INK,
                     "axes.grid": True, "grid.color": "#e3e9f0", "grid.linewidth": .8, "axes.axisbelow": True,
                     "legend.frameon": False, "font.size": 10})
BLUES = LinearSegmentedColormap.from_list("pe_blues", ["#e3eefb", "#0e3d7e"])
BALANCE = LinearSegmentedColormap.from_list("balance", ["#b3262a", "#ec8a7f", "#efefef", "#7fb0e6", "#1757ac"])
""")
code(r"""
nodes = pd.read_parquet(get("nodes.parquet"))
E = pd.read_parquet(get("edges_yearly.parquet"))
print(f"{len(nodes):,} nodes, {len(E):,} edges (institution pair x year x layer x dimension)")
print("node types:", nodes.node_type.value_counts().to_dict())
print("coordinate precision:", nodes.coord_precision.value_counts().to_dict())
""")

md(r"""
## 1. From institutions to regions

Each node, including organisations that could not be linked to a register (placed at their city), has a NUTS 2 code. A regional table is therefore one `groupby` away from the institution network. We use intra-European student mobility for studies (SMS) in 2023/24, the last complete year.
""")
code(r"""
YEAR, LAYER = "2023/24", "SMS"
reg = nodes.set_index("node_id")["nuts2_2021"]
e = E[(E.academic_year == YEAR) & (E.layer == LAYER) & (E.dimension == "intra")].copy()
e["s_reg"], e["r_reg"] = e.s_node.map(reg), e.r_node.map(reg)
print(f"participants placed in a NUTS 2 region: sending side {e.dropna(subset=['s_reg']).participants.sum() / e.participants.sum():.1%}, "
      f"receiving side {e.dropna(subset=['r_reg']).participants.sum() / e.participants.sum():.1%}")

R = pd.DataFrame({"arriving": e.groupby("r_reg").participants.sum(),
                  "leaving": e.groupby("s_reg").participants.sum()}).fillna(0).astype(int)
R["balance"] = (R.arriving - R.leaving) / (R.arriving + R.leaving)
nuts2 = gpd.read_file(NUTS_URL.format(2)).set_index("id").to_crs(3035)   # ETRS89 Lambert azimuthal equal-area
R = R.join(nuts2["na"].rename("region"))
R.sort_values("arriving", ascending=False).head(10)[["region", "arriving", "leaving", "balance"]].round(2)
""")
code(r"""
nuts0 = gpd.read_file(NUTS_URL.format(0)).to_crs(3035)

def europe(ax):
    ax.set_xlim(2.55e6, 6.55e6); ax.set_ylim(1.38e6, 5.45e6); ax.set_axis_off()

g = nuts2.join(R[["arriving", "leaving", "balance"]])
g.loc[(g.arriving + g.leaving) < 50, "balance"] = np.nan
fig, ax = plt.subplots(1, 2, figsize=(13, 6.6))
for a in ax:
    europe(a)
    nuts2.plot(ax=a, color="#f3f5f8", edgecolor="white", linewidth=.3)
g.plot(ax=ax[0], column="arriving", cmap=BLUES, edgecolor="white", linewidth=.3, legend=True,
       legend_kwds={"shrink": .55, "label": "arriving participants"})
g.plot(ax=ax[1], column="balance", cmap=BALANCE, norm=TwoSlopeNorm(0, -1, 1), edgecolor="white", linewidth=.3,
       legend=True, legend_kwds={"shrink": .55, "label": "more leaving  <  0  <  more arriving"})
for a in ax:
    nuts0.boundary.plot(ax=a, color="#9fb0c2", linewidth=.5)
ax[0].set_title(f"Arriving students by NUTS 2 region, {YEAR}")
ax[1].set_title("Balance of arriving and leaving students")
plt.figtext(.01, .01, "Region boundaries © EuroGeographics. Regions with fewer than 50 participants are not coloured on the right.",
            color=MUTED, fontsize=8)
plt.tight_layout()
""")

md(r"""
### Corridors between regions

Because both ends of every edge are located, flows can be read as region-to-region corridors. The largest corridors link the big university regions of Spain, Italy and France; a small number of corridors carries a large share of all mobility between regions.
""")
code(r"""
P = e.dropna(subset=["s_reg", "r_reg"])
P = P[P.s_reg != P.r_reg].groupby(["s_reg", "r_reg"]).participants.sum().sort_values(ascending=False)
top = P.head(12).reset_index()
top["from"] = top.s_reg.map(nuts2.na) + " (" + top.s_reg + ")"
top["to"] = top.r_reg.map(nuts2.na) + " (" + top.r_reg + ")"
print(f"{len(P):,} region-to-region corridors; the largest 100 carry {P.head(100).sum() / P.sum():.0%} "
      f"and the largest 1,000 carry {P.head(1000).sum() / P.sum():.0%} of the participants")
top[["from", "to", "participants"]]
""")

md(r"""
### What a regional total hides

A region's total is the sum of its institutions, and these are rarely alike. For every region with at least three receiving institutions we compute the share of arrivals taken by its largest institution. In many regions a single university receives most of the students; aggregated data cannot show this, the institution network can.
""")
code(r"""
hei = ("EC:", "ROR:")
ei = e[e.r_node.str.startswith(hei)].dropna(subset=["r_reg"])
inst = ei.groupby(["r_reg", "r_node"]).participants.sum()
conc = inst.groupby(level=0).agg(total="sum", n="size", top="max")
conc = conc[conc.n >= 3].assign(top_share=lambda d: d.top / d.total)
fig, ax = plt.subplots(figsize=(8.5, 4.6))
ax.scatter(conc.total, conc.top_share, s=18, color=PE, alpha=.55, edgecolor="white", linewidth=.4)
ax.set_xscale("log"); ax.set_ylim(0, 1.02)
ax.set_xlabel("arriving students in the region (log scale)"); ax.set_ylabel("share of the largest institution")
ax.set_title(f"Concentration of arrivals within NUTS 2 regions, {LAYER} {YEAR}")
for code_, r in conc.sort_values("total", ascending=False).head(6).iterrows():
    ax.annotate(nuts2.na.get(code_, code_), (r.total, r.top_share), xytext=(5, 3), textcoords="offset points", fontsize=8, color=INK)
print(f"median share of the largest institution: {conc.top_share.median():.0%} across {len(conc)} regions")
""")
code(r"""
# the institutions behind one regional total
CODE = conc.sort_values("total", ascending=False).index[0]
names = nodes.set_index("node_id")["name"]
t = inst.loc[CODE].sort_values(ascending=False).head(8).rename("arriving").to_frame()
t.insert(0, "institution", t.index.map(names))
print(nuts2.na[CODE], CODE)
t.reset_index(drop=True)
""")

md(r"""
### Distances

Coordinates at both ends give each edge a great-circle distance (`distance_km`). The participant-weighted median distance shows how far students and staff travel, and how this changed across programme periods.
""")
code(r"""
def wmedian(v, w):
    o = np.argsort(v); v, w = v[o], w[o]; c = np.cumsum(w)
    return v[np.searchsorted(c, c[-1] / 2)]

d = E[(E.dimension == "intra") & E.distance_km.notna() & (E.academic_year < "2024/25")]
dist = d.groupby(["academic_year", "layer"]).apply(lambda g: wmedian(g.distance_km.values, g.participants.values),
                                                   include_groups=False).unstack()
fig, ax = plt.subplots(figsize=(9, 4))
for l in dist.columns:
    ax.plot(dist.index, dist[l], color=LC[l], lw=2, label=LNAME[l])
ax.set_ylabel("median distance, km"); ax.set_title("How far participants travel (participant-weighted median)")
ax.set_xticks(dist.index[::2]); ax.tick_params(axis="x", rotation=0); ax.legend(ncol=2)
dist.round(0).astype("Int64").tail(4)
""")

md(r"""
## 2. The layers kept together

The release keeps student and staff mobility as separate layers between the same institutions. Read together, the layers answer questions that a single-layer network cannot. The results below use intra-European mobility between institutions resolved to a register, with harmonised identifiers so that mergers do not create spurious new links (`scripts/multilayer.py` produces the full tables in `analysis/`).
""")
code(r"""
hh = E[(E.dimension == "intra") & E.s_node.str.startswith(hei) & E.r_node.str.startswith(hei)].copy()
hh["s"] = hh.s_harmonised.fillna(hh.s_node); hh["r"] = hh.r_harmonised.fillna(hh.r_node)
hh = hh[(hh.s != hh.r) & (hh.academic_year < "2024/25")]
hh = hh.groupby(["academic_year", "layer", "s", "r"]).participants.sum().reset_index()
by = {k: g for k, g in hh.groupby(["academic_year", "layer"])}
years = sorted(hh.academic_year.unique())

def directed(y, layers):
    return set().union(*[set(zip(by[(y, l)].s, by[(y, l)].r)) for l in layers if (y, l) in by])

def undirected(pairs):
    return {(min(a, b), max(a, b)) for a, b in pairs}

ov = pd.DataFrame([{"year": y, "jaccard": len(undirected(directed(y, ["SMS"])) & undirected(directed(y, ["STA"])))
                    / len(undirected(directed(y, ["SMS"])) | undirected(directed(y, ["STA"])))} for y in years]).set_index("year")
print("Overlap of student (studies) and teaching-staff pairs, Jaccard index:")
ov.jaccard.round(3).to_frame().T
""")

md(r"""
### A staff exchange often comes before a student exchange

Take the institution pairs that had no student flow in the two previous years, where the sender sends and the receiver receives students in the current year. Among them, compare the probability of a *new* student link for pairs that had a staff exchange (teaching or training) in the previous year with pairs that had none.
""")
code(r"""
def staff_lead(y, y1, y2):
    cur, prev = directed(y, ["SMS"]), directed(y1, ["SMS"]) | directed(y2, ["SMS"])
    S, Rr = {s for s, _ in cur}, {r for _, r in cur}
    prior = {(s, r) for s, r in prev if s in S and r in Rr}
    n_cand = len(S) * len(Rr) - len(S & Rr) - len(prior)
    staff = undirected(directed(y1, ["STA", "STT"]))
    cand = {(s, r) for a, b in staff for s, r in ((a, b), (b, a)) if s in S and r in Rr and (s, r) not in prior}
    new = cur - prev
    k = len(new & cand)
    p1, p0 = k / len(cand), (len(new) - k) / (n_cand - len(cand))
    return {"year": y, "new student links": len(new), "after a staff link": k / len(new),
            "P(new | staff link)": p1, "P(new | no staff link)": p0, "lift": p1 / p0}

lead = pd.DataFrame([staff_lead(years[i], years[i - 1], years[i - 2]) for i in range(2, len(years))]).set_index("year")
lead.round(4).tail(5)
""")
code(r"""
pers = []
for i in range(len(years) - 1):
    cur, nxt = directed(years[i], ["SMS"]), directed(years[i + 1], ["SMS"])
    st = undirected(directed(years[i], ["STA", "STT"]))
    w = {p for p in cur if (min(p), max(p)) in st}; wo = cur - w
    pers.append({"year": years[i], "with staff link": len(w & nxt) / len(w), "student link only": len(wo & nxt) / len(wo)})
pers = pd.DataFrame(pers).set_index("year")

fig, ax = plt.subplots(1, 2, figsize=(13, 4.2))
ax[0].plot(lead.index, lead.lift, color=LC["STA"], lw=2)
ax[0].set_ylim(0, None); ax[0].set_title("New student link after a staff exchange: times as likely")
ax[1].plot(pers.index, pers["with staff link"], color=LC["STA"], lw=2, label="with a staff link in the same year")
ax[1].plot(pers.index, pers["student link only"], color=LC["SMS"], lw=2, ls="--", label="student link only")
ax[1].yaxis.set_major_formatter(lambda v, _: f"{v:.0%}"); ax[1].legend(loc="lower left")
ax[1].set_title("Student links still active in the following year")
for a in ax:
    a.set_xticks(a.get_xticks()[::3]) if len(a.get_xticks()) > 8 else None
plt.tight_layout()
print(f"lift {lead.lift.min():.0f}-{lead.lift.max():.0f}x; persistence gap "
      f"{(pers['with staff link'] - pers['student link only']).median():.1%} points (median over years)")
""")

md(r"""
The association is strong and stable across three programme generations; it is not by itself proof that staff visits cause student flows (both may follow a new inter-institutional agreement). The point here is that the question can only be asked when the layers are kept together at the level of institution pairs.

### Regions and layers together: how multiplex are a region's institutions?

The multiplex participation coefficient of an institution is 0 if all its participants belong to one layer and 1 if they are spread evenly over the four. Averaged over the institutions of a NUTS 2 region (weighted by size), it shows where institutions run broad exchange portfolios and where mobility rests on students alone.
""")
code(r"""
s = pd.concat([hh[hh.academic_year == YEAR].rename(columns={"s": "node"})[["layer", "node", "participants"]],
               hh[hh.academic_year == YEAR].rename(columns={"r": "node"})[["layer", "node", "participants"]]])
w = s.groupby(["node", "layer"]).participants.sum().unstack().reindex(columns=list(LC)).fillna(0)
strength = w.sum(axis=1)
pc = (4 / 3) * (1 - (w.div(strength, axis=0) ** 2).sum(axis=1))
m = pd.DataFrame({"pc": pc, "w": strength, "reg": pc.index.map(reg)}).dropna()
m = m[m.w >= 20]
rp = m.groupby("reg").apply(lambda g: np.average(g.pc, weights=g.w), include_groups=False).rename("participation")
gg = nuts2.join(rp)
fig, ax = plt.subplots(figsize=(7.5, 6.6))
europe(ax)
nuts2.plot(ax=ax, color="#f3f5f8", edgecolor="white", linewidth=.3)
gg.plot(ax=ax, column="participation", cmap=LinearSegmentedColormap.from_list("g", ["#e2f6f1", "#00715a"]),
        edgecolor="white", linewidth=.3, legend=True, legend_kwds={"shrink": .55, "label": "multiplex participation"})
nuts0.boundary.plot(ax=ax, color="#9fb0c2", linewidth=.5)
ax.set_title(f"How evenly a region's institutions spread over the four layers, {YEAR}")
print(f"{len(m):,} institutions with at least 20 participants; median coefficient {m.pc.median():.2f}")
""")

md(r"""
## Notes for use

* `participants_high_confidence` on every edge counts only records whose two ends were linked by an Erasmus code or an exact or verified name match. Repeat an analysis with this column to see whether a result depends on the less certain links.
* NUTS codes are given in the 2021 and the 2024 version. Use the version that matches the regional statistics you join (Eurostat tables switch to NUTS 2024 from reference year 2024).
* Institutions carry Erasmus code, PIC, OID, ETER/EHESO and ROR identifiers, so publication data (ROR → OpenAlex), the ETER panel or programme data (PIC) can be joined without name matching.
* The interactive dashboard: <https://complexsystemsintelligence.github.io/erasmus-network/>
""")

nb["cells"] = C
nb["metadata"] = {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                  "language_info": {"name": "python"},
                  "colab": {"provenance": []}}
out = Path(__file__).with_name("erasmus_regional_multilayer_demo.ipynb")
nbf.write(nb, out)
print("written", out)
