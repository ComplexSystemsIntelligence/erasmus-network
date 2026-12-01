# A linked multilayer network of Erasmus mobility between European higher education institutions, 2008–2024

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24703413.svg)](https://doi.org/10.5281/zenodo.24703413)

**Release 4.0.0** · data: [Zenodo, doi:10.5281/zenodo.24703413](https://doi.org/10.5281/zenodo.24703413) · code: this repository · [dashboard](https://complexsystemsintelligence.github.io/erasmus-network/) · [demo notebook](demo/erasmus_regional_multilayer_demo.ipynb)

Students and staff exchanged between European higher education institutions (HEIs) from the
academic year 2008/09 to 2024/25: the LLP Erasmus programme and both Erasmus+ programme periods
harmonised into one institution-level network, linked to the Erasmus Charter (ECHE) list,
ETER/EHESO and the Research Organization Registry (ROR).

| | |
|---|---|
| Participants | 5,618,639 |
| Academic years | 2008/09 – 2024/25 (2024/25: mobility starting June–December 2024) |
| Layers | SMS student mobility for studies · SMT traineeships · STA staff teaching · STT staff training |
| Institutions | 9,792 HEI nodes (6,375 with an Erasmus code, 3,417 partner-country HEIs with ROR) |
| Edges | 2,617,505 directed weighted edges (academic year × layer × dimension) |
| Linkage | 98.7% of participants resolved to an institution before 2021, 97.3% of named participants since |

**Interactive dashboard:** <https://complexsystemsintelligence.github.io/erasmus-network/>

This release succeeds the dataset described in
Gadár, L., Kosztyán, Z. T., Telcs, A. & Abonyi, J. *A multilayer and spatial description of the Erasmus
mobility network.* Scientific Data 7, 41 (2020), <https://doi.org/10.1038/s41597-020-0382-1>
(data: <https://doi.org/10.17632/vnxdvh6998.3>).

## What is new compared with the 2020 release

* a continuous institution-level series 2008/09–2024/25 (LLP + Erasmus+ 2014–2020 + 2021–2027);
* four layers (traineeships added) and the intra-European / international dimension;
* open and reproducible linkage of 450,392 free-text organisation strings of the Erasmus+ records:
  exact names, acronyms (ROR, ETER, web domains), city abbreviations and fuzzy token agreement,
  complemented by a **structural step** that recognises an institution from its persistent partner
  profile when its name is not recognisable (hold-out precision 96.6% for short names, 97.4% for full names);
* persistent identifiers (Erasmus code, PIC, OID, ETER/EHESO, ROR; GRID retained) and harmonised
  identifiers that follow mergers;
* coordinates for every node (institution, address, postcode or city precision, with a check flag) and
  NUTS 2021 and 2024 codes at levels 1–3, so that the same records can be analysed by institution, region or country;
* great-circle distances on every edge and a high-confidence participant count that keeps only links made by an
  Erasmus code or an exact or verified name match;
* edges by field of education (ISCED-F broad field) and a country-year table;
* multilayer indicators: layer overlap, staff links before new student links, persistence of student links with and
  without a staff link, multiplex participation of institutions;
* points of interest from Overture Maps (250 m and 1 km) instead of commercial APIs;
* validation against ETER/EHESO institution-level Erasmus counts (Spearman 0.97 for 2014–2020);
* an audit trail for every linkage decision.

## Files of the release

The archived release is a Zenodo record of its own (doi:10.5281/zenodo.24703413). It contains the release as one
archive, a snapshot of this code, the code book and the schema. The 2020 release remains on Mendeley Data
(<https://doi.org/10.17632/vnxdvh6998.3>). A working copy of the same files is on the
[`data` branch](../../tree/data/release/v4.0.0) (Parquet; node table also as CSV).

| file | content |
|---|---|
| `nodes.parquet`, `nodes.csv.gz` | institutions and other organisations with identifiers, coordinates and their precision, NUTS 2021/2024 codes, ETER attributes, alliance, KEKVA flag, POIs |
| `edges_yearly.parquet` | directed weighted edges per academic year, layer and dimension, with high-confidence count and distance |
| `edges_yearly_field.parquet` | the same edges by broad field of education |
| `country_year.csv` | participants sent and received per country, year, layer and dimension |
| `analysis/multilayer_*.csv` | layer overlap, staff links before new student links, persistence, multiplex participation |
| `mobility_records/mobility_YYYY-YY.parquet` | harmonised record-level table, one file per academic year |
| `linkage_audit.parquet` | every organisation string with the node, rule, confidence tier and scores |
| `crosswalk_identifiers.csv` | Erasmus code ↔ PIC ↔ OID ↔ ETER ↔ ROR ↔ GRID ↔ harmonised identifier |
| `alliance_membership_eter.csv` | European Universities alliance membership (ETER/EHESO) |
| `validation_*.csv`, `network_*.csv` | coverage, ETER comparison, structural hold-out test, network statistics |
| `datapackage.json`, `CODEBOOK.md` | machine-readable schema and code book |

Quick start (Python):

```python
import pandas as pd, igraph as ig
base = "https://raw.githubusercontent.com/ComplexSystemsIntelligence/erasmus-network/data/release/v4.0.0/"
edges = pd.read_parquet(base + "edges_yearly.parquet")
nodes = pd.read_parquet(base + "nodes.parquet")
e = edges[(edges.layer == "SMS") & (edges.academic_year == "2023/24") & (edges.dimension == "intra")]
e = e[e.s_node.str.startswith(("EC:", "ROR:")) & e.r_node.str.startswith(("EC:", "ROR:"))]
g = ig.Graph.TupleList(e[["s_node", "r_node", "participants"]].itertuples(index=False), directed=True, edge_attrs=["weight"])
```

## Usage notes

* Use the subgraph of resolved institutions (`EC:` and `ROR:` nodes) for network analyses and report its coverage
  (`validation_coverage.csv`). Since 2021 the source leaves the organisation name empty for about 10% of participants.
* 2024/25 is incomplete and recent years are provisional; compare like with like using `start_month`.
* `harmonised_id` follows institutions across mergers and double codes.
* Repeat an analysis with `participants_high_confidence` to see whether a result depends on the less certain links.
* Use the NUTS version that matches the regional statistics you join (`nuts*_2021` or `nuts*_2024`).
* The [demo notebook](demo/erasmus_regional_multilayer_demo.ipynb) (runs in Google Colab) shows regional aggregation,
  region-to-region corridors, concentration within regions, distances and the multilayer indicators.
* Swiss HEIs take part through the Swiss-European Mobility Programme and are absent as senders after 2013/14.
* The `kekva` flag marks the 21 Hungarian universities affected by Council Implementing Decision (EU) 2022/2506
  (repealed in October 2026); their mobility under the national Pannónia programme is not part of Erasmus+ records.

## Reproducing the release

Third-party source files are not redistributed in this repository: `scripts/acquire.py` downloads them from the
providers, and the `source/` folder of the `data` branch keeps only their provenance (URLs, sizes, SHA-256 checksums
and retrieval dates in `manifest.json`), the HEI coordinates used for the POI step and the Overture POI counts.
ETER/EHESO data are used under the ETER terms of use.

```bash
# 1. sources (also available as the GitHub Actions workflows "acquire-source-data" and "overture-pois")
python scripts/acquire.py            # Erasmus+ raw data, 2020 release, ETER/EHESO, ROR, ECHE, alliances
python scripts/pois.py               # Overture Maps places around HEIs
# 2. build
python scripts/build_release.py <source_dir> work <release_dir>
python scripts/analyses.py <release_dir>
python scripts/holdout.py work <release_dir>
python scripts/geo_prepare.py <release_dir> <eche_parquet> <llp_heis_parquet> geo_input.csv   # workflow "geo"
python scripts/enrich_release.py <release_dir> <geo_out_dir> <pois_parquet>
python scripts/multilayer.py <release_dir>
python scripts/datapackage.py <release_dir>
# 3. data figures and dashboard data
python scripts/figures.py <release_dir> work <figure_dir> <natural_earth_geojson>
python scripts/dashboard_data.py <release_dir> docs
```

The Python package `erasmusnet` (`src/erasmusnet`) contains the harmonisation (`harmonise.py`), the register
(`registry.py`), the lexical linkage (`linkage.py`), the structural linkage (`structural.py`), the network tables
(`network.py`), validation (`validate.py`) and analyses (`analysis.py`).

## How to cite

Gadár, L. & Abonyi, J. *A linked multilayer network of Erasmus mobility between European higher education
institutions, 2008–2024.* Zenodo (2026), <https://doi.org/10.5281/zenodo.24703413>.

## Licence

Code: MIT. Data: CC BY 4.0, derived from DG EAC Erasmus+ data (reuse under the Commission's reuse notice), the 2020
release (CC BY 4.0), ETER/EHESO, ROR (CC0), Overture Maps (CDLA-Permissive-2.0 / ODbL as applicable), GeoNames
(CC BY 4.0), OpenStreetMap via Nominatim (ODbL) and GISCO NUTS boundaries (© EuroGeographics).

---
HUN-REN–PE Complex Systems Research Group · University of Pannonia · [abonyilab.com](https://www.abonyilab.com)
