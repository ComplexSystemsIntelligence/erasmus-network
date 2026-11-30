# A linked multilayer network of Erasmus mobility between European higher education institutions, 2008–2024

**Release 4.0.0** · data: [Mendeley Data, version 4](https://doi.org/10.17632/vnxdvh6998.4) · code: this repository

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
* points of interest from Overture Maps (250 m and 1 km) instead of commercial APIs;
* validation against ETER/EHESO institution-level Erasmus counts (Spearman 0.97 for 2014–2020);
* an audit trail for every linkage decision.

## Files of the release

The archived release is version 4 of the Mendeley Data record of the 2020 dataset: <https://doi.org/10.17632/vnxdvh6998.4>
(the 2020 release remains version 3, <https://doi.org/10.17632/vnxdvh6998.3>). The deposit contains the release as one archive,
a snapshot of this code, the code book and the schema. A working copy of the same files is on the
[`data` branch](../../tree/data/release/v4.0.0) (Parquet; node table also as CSV).

| file | content |
|---|---|
| `nodes.parquet`, `nodes.csv.gz` | institutions and other organisations with identifiers, location, ETER attributes, alliance, KEKVA flag, POIs |
| `edges_yearly.parquet` | directed weighted edges per academic year, layer and dimension |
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
python scripts/datapackage.py <release_dir>
# 3. data figures and dashboard data
python scripts/figures.py <release_dir> work <figure_dir> <natural_earth_geojson>
python scripts/dashboard_data.py <release_dir> docs
```

The Python package `erasmusnet` (`src/erasmusnet`) contains the harmonisation (`harmonise.py`), the register
(`registry.py`), the lexical linkage (`linkage.py`), the structural linkage (`structural.py`), the network tables
(`network.py`), validation (`validate.py`) and analyses (`analysis.py`).

## How to cite

Gadár, L., Kosztyán, Z. T., Telcs, A. & Abonyi, J. *A linked multilayer network of Erasmus mobility between European
higher education institutions, 2008–2024.* Mendeley Data, version 4 (2026), <https://doi.org/10.17632/vnxdvh6998.4>.

## Licence

Code: MIT. Data: CC BY 4.0, derived from DG EAC Erasmus+ data (reuse under the Commission's reuse notice), the 2020
release (CC BY 4.0), ETER/EHESO, ROR (CC0) and Overture Maps (CDLA-Permissive-2.0 / ODbL as applicable).

---
HUN-REN–PE Complex Systems Research Group · University of Pannonia · [abonyilab.com](https://www.abonyilab.com)
