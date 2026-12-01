#!/usr/bin/env python3
"""Frictionless data package descriptor and code book for the release.

usage: python scripts/datapackage.py <release_dir>
"""
import json
import sys
from pathlib import Path

import pyarrow.parquet as pq

rel = Path(sys.argv[1])
SUMMARY = json.loads((rel / "release_summary.json").read_text())
VERSION = SUMMARY["version"]
DOI = SUMMARY.get("doi")

DESC = {
    # nodes
    "node_id": "Node identifier: 'EC:<Erasmus code>' (HEI with an Erasmus code), 'ROR:<id>' (partner-country HEI), "
               "'U:<country>|<city>|<normalised name>' (organisation not linked to the register), "
               "'UNK:<country>|<city>' (organisation name missing in the source) or 'UNK:<country>' (LLP unknown partner).",
    "node_type": "HEI (Erasmus code) | HEI (ROR, partner country) | unresolved organisation | unknown organisation (missing name).",
    "name": "Name (ETER local name when available, otherwise a register name or the most frequent raw string).",
    "name_en": "English name from ETER/EHESO.",
    "country": "Country, EU convention (EL = Greece, UK = United Kingdom).",
    "city": "City (register or source spelling).",
    "erasmus_code": "Erasmus institution code (normalised: single spaces).",
    "pic": "Participant Identification Code (ECHE 2021-2027 list).",
    "oid": "Organisation ID (ECHE 2021-2027 list).",
    "eter_id": "ETER/EHESO institution identifier (when the link is unique).",
    "eter_ids_all": "All ETER identifiers linked to the Erasmus code (semicolon separated).",
    "ror_id": "Research Organization Registry identifier (URL).",
    "grid_id": "GRID identifier (from the 2020 release or ROR).",
    "website": "Website (ECHE or ROR).",
    "lat": "Latitude (WGS84).", "lon": "Longitude (WGS84).",
    "coord_source": "Source of the coordinates: ETER | 2020 release | 2020 release (ETER coordinate far from city) | "
                    "ROR (city level) | Nominatim (address/postcode/name) | GeoNames (city).",
    "coord_precision": "Precision of the coordinates: institution | address | postcode | city.",
    "coord_check": "Flag of a coordinate check: far_from_city (more than 30 km from the GeoNames point of the city, no "
                   "closer alternative) | nuts_country_differs (the point falls in a NUTS region of another country).",
    "nuts1_2021": "NUTS 1 code, 2021 classification (point in polygon, GISCO 1:1 million).",
    "nuts2_2021": "NUTS 2 code, 2021 classification.", "nuts3_2021": "NUTS 3 code, 2021 classification.",
    "nuts2_2024": "NUTS 2 code, 2024 classification.", "nuts3_2024": "NUTS 3 code, 2024 classification.",
    "nuts_basis": "How the NUTS codes were assigned: point (point in polygon) | country (single NUTS 2 region; "
                  "organisations without a located city in CY, EE, IS, LI, LU, LV, ME, MK, MT).",
    "nuts2": "NUTS 2 code (ETER).", "nuts3": "NUTS 3 code (ETER).",
    "eter_legal_status": "ETER legal status code (0 public, 1 private government-dependent, 2 private independent).",
    "in_eche_2021_2027": "True if the code is in the ECHE 2021-2027 list (24 Sep 2026).",
    "in_2020_release": "True if the code was a node of the 2020 release (v3).",
    "harmonised_id": "Identifier of the institution across mergers and double codes (component of codes linked by ETER, named after the current ECHE holder).",
    "alliance": "European Universities alliance(s) recorded by ETER/EHESO.",
    "alliance_call_year": "First year in which ETER/EHESO records membership of the alliance.",
    "kekva": "True for the 21 Hungarian universities maintained by public interest trusts (Council Implementing Decision (EU) 2022/2506).",
    "out_participants": "Participants sent, all years and layers.", "in_participants": "Participants received, all years and layers.",
    "first_academic_year": "First academic year with mobility.", "last_academic_year": "Last academic year with mobility.",
    # edges
    "academic_year": "Academic year of the start of mobility (a year starts on 1 June), e.g. 2014/15.",
    "layer": "SMS student mobility for studies | SMT student traineeship | STA staff teaching | STT staff training.",
    "dimension": "intra (between programme countries) | international (to/from partner countries).",
    "s_node": "Sending node.", "r_node": "Receiving node.",
    "participants": "Number of participants.", "female": "Number of female participants.",
    "short_term": "Participants with a short stay (student mobility < 60 days; all staff mobility).",
    "mean_duration_days": "Mean duration in days.",
    "s_harmonised": "Harmonised identifier of the sending node.", "r_harmonised": "Harmonised identifier of the receiving node.",
    "participants_high_confidence": "Participants whose sending and receiving organisations were both linked by an Erasmus "
                                    "code (LLP), an exact name, an explicit acronym or strong fuzzy match, or the structural "
                                    "step (tiers L, A, B, S).",
    "distance_km": "Great-circle distance between the coordinates of the two nodes (km).",
    "field_h": "Harmonised broad field (ISCED 1997 groups).",
    "s_tier": "Linkage tier of the sending organisation: L Erasmus code (LLP), A, B, C, S (see linkage_audit), empty if unresolved.",
    "r_tier": "Linkage tier of the receiving organisation.",
    # records
    "source": "LLP Erasmus | Erasmus+.", "period": "LLP 2007-2013 | E+ 2014-2020 | E+ 2021-2027.",
    "academic_year_reported": "Academic year as reported in the source.", "calendar_year": "Calendar year of the Erasmus+ source file (start year).",
    "start_month": "Start month (YYYY-MM), Erasmus+ only.", "activity": "Activity label of the source.",
    "duration_days": "Duration in days (LLP students: months x 30.44).",
    "field_isced_f": "ISCED-F 2013 field code (Erasmus+).", "level": "Study level: S short cycle, 1 first, 2 second, 3 third cycle.",
    "gender": "F | M.", "age": "Age.", "fewer_opp": "1 if participant with fewer opportunities.",
    "sending_country": "Country of the sending organisation.", "sending_city": "City of the sending organisation (source).",
    "sending_org": "Sending organisation as written in the source (Erasmus+).", "sending_code": "Erasmus code of the sending HEI (LLP).",
    "receiving_country": "Country of the receiving organisation.", "receiving_city": "City of the receiving organisation (source).",
    "receiving_org": "Receiving organisation as written in the source (Erasmus+).", "receiving_code": "Erasmus code of the receiving HEI (LLP).",
    # linkage
    "org": "Organisation string.", "n": "Participants with this string.", "sides": "S sending, R receiving, RS both.",
    "tier": "Confidence tier: A exact name, B explicit acronym or strong fuzzy, C weaker lexical evidence or name propagation, S structural.",
    "rule": "Rule that took the decision.", "name_score": "Best fuzzy name score (0-100).",
    "s_cos": "Cosine similarity of partner profiles (structural step).", "string_id": "Identifier of the organisation string (U: node id).",
}
for g in ("bar", "food", "culture", "green"):
    for r in ("250m", "1000m"):
        DESC[f"poi_{g}_{r}"] = f"Overture Maps places of group '{g}' within {r.replace('m', ' m')} of the institution."

TYPES = {"string": "string", "large_string": "string", "int64": "integer", "int32": "integer", "double": "number",
         "float": "number", "bool": "boolean", "dictionary<values=string, indices=int32, ordered=0>": "string"}


def schema(path):
    sch = pq.read_schema(path)
    out = []
    for f in sch:
        t = TYPES.get(str(f.type), "string" if "string" in str(f.type) else ("integer" if "int" in str(f.type) else "any"))
        out.append({"name": f.name, "type": t, "description": DESC.get(f.name, "")})
    return out


res = []
files = [("nodes", "nodes.parquet", "Institutions and other organisations."),
         ("edges_yearly", "edges_yearly.parquet", "Directed weighted edges per academic year, layer and dimension."),
         ("edges_yearly_field", "edges_yearly_field.parquet", "Directed weighted edges per academic year, layer, dimension and broad field of education."),
         ("linkage_audit", "linkage_audit.parquet", "Organisation strings of the Erasmus+ records and linkage decisions.")]
for name, f, d in files:
    if (rel / f).exists():
        res.append({"name": name, "path": f, "format": "parquet", "description": d, "schema": {"fields": schema(rel / f)}})
recs = sorted((rel / "mobility_records").glob("*.parquet"))
res.append({"name": "mobility_records", "path": [str(p.relative_to(rel)) for p in recs], "format": "parquet",
            "description": "Harmonised record-level mobility table, one file per academic year.",
            "schema": {"fields": schema(recs[-1])}})
for f, d in (("crosswalk_identifiers.csv", "Erasmus code, PIC, OID, ETER, ROR, GRID and harmonised identifier."),
             ("alliance_membership_eter.csv", "European Universities alliance membership with first year (ETER/EHESO)."),
             ("validation_coverage.csv", "Share of participants linked to institutions by year, layer and side."),
             ("validation_eter.csv", "Agreement of institution-year counts with ETER/EHESO."),
             ("validation_structural_holdout.csv", "Hold-out test of the structural linkage."),
             ("network_metrics.csv", "Yearly network statistics of the institution network."),
             ("network_persistence_sms.csv", "Persistence of institution pairs between years (SMS)."),
             ("country_year.csv", "Participants sent and received per country, academic year, layer and dimension."),
             ("enrichment_summary.json", "Statistics of the geographic enrichment and of the high-confidence links."),
             ("analysis/multilayer_overlap.csv", "Jaccard overlap of institution pairs between layers, per academic year."),
             ("analysis/multilayer_staff_lead.csv", "New student links preceded by a staff link in the previous year: probabilities and lift."),
             ("analysis/multilayer_persistence.csv", "Persistence of student links with and without a staff link in the same year."),
             ("analysis/multilayer_participation.csv", "Multiplex participation coefficient of institutions, per academic year.")):
    if (rel / f).exists():
        res.append({"name": Path(f).stem, "path": f, "format": f.rsplit(".", 1)[1], "description": d})
pkg = {
    "profile": "data-package", "name": "erasmus-mobility-network", "version": VERSION,
    **({"id": f"https://doi.org/{DOI}"} if DOI else {}),
    "title": "A linked multilayer network of Erasmus mobility between European higher education institutions, 2008-2024",
    "description": "Multilayer, longitudinal and spatial network of Erasmus (LLP 2008/09-2013/14) and Erasmus+ (2014-2024) "
                   "mobility between European higher education institutions, linked to ECHE, ETER/EHESO and ROR.",
    "licenses": [{"name": "CC-BY-4.0", "path": "https://creativecommons.org/licenses/by/4.0/"}],
    "contributors": [{"title": n, "role": r} for n, r in (("László Gadár", "author"), ("János Abonyi", "contact"))],
    "sources": [{"title": "Erasmus+ mobility data (DG EAC)", "path": "https://erasmus-plus.ec.europa.eu/resources-and-tools/factsheets-statistics-evaluations/statistics/for-researchers"},
                {"title": "2020 release (Mendeley Data v3)", "path": "https://doi.org/10.17632/vnxdvh6998.3"},
                {"title": "ETER/EHESO", "path": "https://eter-project.com"}, {"title": "ROR", "path": "https://ror.org"},
                {"title": "Overture Maps", "path": "https://overturemaps.org"},
                {"title": "GeoNames", "path": "https://www.geonames.org"},
                {"title": "OpenStreetMap Nominatim", "path": "https://nominatim.openstreetmap.org"},
                {"title": "GISCO NUTS (© EuroGeographics)", "path": "https://ec.europa.eu/eurostat/web/gisco"}],
    "resources": res,
}
(rel / "datapackage.json").write_text(json.dumps(pkg, indent=1, ensure_ascii=False))
lines = [f"# Code book — Erasmus mobility network v{VERSION}", "",
         "Generated from the release files by `scripts/datapackage.py`."
         + (f" Data: Gadár, L. & Abonyi, J. (2026), Zenodo, https://doi.org/{DOI}." if DOI else ""), ""]
for r in res:
    lines += [f"## {r['name']}", "", r["description"], ""]
    if "schema" in r:
        lines += ["| variable | type | description |", "|---|---|---|"]
        lines += [f"| `{f['name']}` | {f['type']} | {f['description']} |" for f in r["schema"]["fields"]]
        lines.append("")
(rel / "CODEBOOK.md").write_text("\n".join(lines))
print("datapackage.json and CODEBOOK.md written")
