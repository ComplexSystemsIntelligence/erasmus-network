"""Reference register of higher education institutions.

One entity per Erasmus code (programme-country HEIs) plus ROR-only entities for
partner-country HEIs. Each entity carries every name variant, acronym and city
known from ECHE (2021-27), the 2020 network release (LLP codes), ETER/EHESO and ROR.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from .textnorm import (country_eu, domain_labels, erasmus_code_country, initials, norm_acronym,
                       norm_city, norm_erasmus_code, norm_name, parenthesised)

MISSING = {"m", "a", "x", "xc", "xr", "nc", "c", "", "nan", "None", "<NA>"}


def _clean(v):
    if v is None:
        return None
    s = str(v).strip()
    return None if s in MISSING else s


def load_eter(source: Path) -> pd.DataFrame:
    e = pd.read_parquet(source / "eter_full.parquet")
    e["BAS.REFYEAR"] = pd.to_numeric(e["BAS.REFYEAR"], errors="coerce").astype(int)
    return e


def eter_entities(e: pd.DataFrame) -> pd.DataFrame:
    """One row per ETER ID with all name variants and the latest attributes."""
    e = e.sort_values("BAS.REFYEAR")
    rows = []
    for eid, g in e.groupby("BAS.ETERID", sort=False):
        last = g.iloc[-1]
        names = set()
        acr = set()
        for c in ("BAS.INSTNAME", "BAS.INSTNAMEENGL"):
            for v in g[c].dropna().astype(str).unique():
                v = _clean(v)
                if v:
                    names.add(v)
                    acr.update(norm_acronym(x) for x in parenthesised(v))
        codes = set()
        for c in ("ERA.ERASMUSCODE1420", "ERA.ERASMUSCODE2127"):
            for v in g[c].dropna().astype(str).unique():
                v = norm_erasmus_code(v)
                if v:
                    codes.add(v)
        alli = sorted({_clean(x) for x in g["BAS.ALLIANCEACRONYM"].astype(str) if _clean(x)})
        rows.append({
            "eter_id": eid, "country": country_eu(last["BAS.COUNTRY"]),
            "eter_name": _clean(last["BAS.INSTNAME"]), "eter_name_en": _clean(last["BAS.INSTNAMEENGL"]),
            "eter_names": sorted(names), "eter_acronyms": sorted(a for a in acr if a),
            "eter_codes": sorted(codes), "city": _clean(last["GEO.CITY"]),
            "lat": pd.to_numeric(last["GEO.COORDLAT"], errors="coerce"),
            "lon": pd.to_numeric(last["GEO.COORDLON"], errors="coerce"),
            "nuts2": _clean(last["GEO.NUTS2"]), "nuts3": _clean(last["GEO.NUTS3"]),
            "ror_id": _clean(g["BAS.RORID"].dropna().astype(str).iloc[-1]) if g["BAS.RORID"].notna().any() else None,
            "legal_status": _clean(last["BAS.LEGALSTAT"]), "found_year": _clean(last["BAS.FOUNDYEAR"]),
            "alliances": alli, "first_year": int(g["BAS.REFYEAR"].min()), "last_year": int(g["BAS.REFYEAR"].max()),
            "orgreg_event": _clean(last["DEMO.ORGREGEVENTID"]),
        })
    return pd.DataFrame(rows)


def build_register(source: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (register, eter_entities)."""
    e = load_eter(source)
    ete = eter_entities(e)
    code2eter = {}
    for r in ete.itertuples():
        for c in r.eter_codes:
            code2eter.setdefault(c, set()).add(r.eter_id)

    ror = pd.read_parquet(sorted(source.glob("ror_*.parquet"))[-1])
    ror = ror.set_index("ror_id")

    eche = pd.read_parquet(source / "eche_2021_2027.parquet")
    eche["code"] = eche["Erasmus code"].map(norm_erasmus_code)

    v3 = pd.read_parquet(source / "llp_3_erasmsus_heis_erasmus_heis.parquet")
    v3c = pd.read_parquet(source / "llp_3_erasmsus_heis_connections.parquet")
    v3 = v3.merge(v3c, on="erasmus_id", how="left")
    v3["code"] = v3["erasmus_id"].map(norm_erasmus_code)

    ent: dict[str, dict] = {}

    def get(code):
        if code not in ent:
            ent[code] = {"hei_key": f"EC:{code}", "erasmus_code": code, "country": erasmus_code_country(code),
                         "names": set(), "acronyms": set(), "cities": set(), "eter_ids": set(),
                         "ror_ids": set(), "pic": None, "oid": None, "website": None, "in_eche_2127": False,
                         "in_llp_release": False, "lat": np.nan, "lon": np.nan, "coord_source": None,
                         "grid_id": None}
        return ent[code]

    for r in eche.itertuples():
        if not r.code:
            continue
        x = get(r.code)
        x["in_eche_2127"] = True
        x["names"].add(str(r._5))
        if _clean(r.City):
            x["cities"].add(str(r.City))
        x["pic"], x["oid"], x["website"] = _clean(r.PIC), _clean(r.OID), _clean(r._10)
        x["country"] = country_eu(r._9) or x["country"]
        x["acronyms"].update(domain_labels(r._10))
        x["postcode"] = _clean(r._7)

    for r in v3.itertuples():
        if not r.code or r.code.startswith("UNKNOWN"):
            continue
        x = get(r.code)
        x["in_llp_release"] = True
        if _clean(r.name_local):
            x["names"].add(str(r.name_local))
        if _clean(r.city):
            x["cities"].add(str(r.city))
        x["country"] = country_eu(r.country) or x["country"]
        for c in (r.ETER_master, r.ETER_master2):
            if _clean(c):
                x["eter_ids"].add(str(c))
        if _clean(r.GRID_id):
            x["grid_id"] = str(r.GRID_id)
        lat, lon = pd.to_numeric(r.lat_POI, errors="coerce"), pd.to_numeric(r.lon_POI, errors="coerce")
        if np.isfinite(lat) and np.isfinite(lon):
            x["lat_v3"], x["lon_v3"] = lat, lon

    for code, eids in code2eter.items():
        if code in ent:
            ent[code]["eter_ids"].update(eids)
        else:
            x = get(code)
            x["eter_ids"].update(eids)

    ete_idx = ete.set_index("eter_id")
    for x in ent.values():
        for eid in list(x["eter_ids"]):
            if eid not in ete_idx.index:
                continue
            r = ete_idx.loc[eid]
            x["names"].update(r.eter_names)
            x["acronyms"].update(r.eter_acronyms)
            if r.city:
                x["cities"].add(r.city)
            if r.ror_id:
                x["ror_ids"].add(r.ror_id)
            if np.isfinite(r.lat) and not np.isfinite(x["lat"]):
                x["lat"], x["lon"], x["coord_source"] = r.lat, r.lon, "ETER"
        for rid in list(x["ror_ids"]):
            if rid in ror.index:
                rr = ror.loc[rid]
                for f in ("name", "aliases", "labels"):
                    for v in str(rr[f] or "").split("|"):
                        if _clean(v):
                            x["names"].add(v)
                for v in str(rr["acronyms"] or "").split("|"):
                    if _clean(v):
                        x["acronyms"].add(norm_acronym(v))
                x["acronyms"].update(domain_labels(rr["website"]))
                if _clean(rr["city"]):
                    x["cities"].add(rr["city"])
        if not np.isfinite(x["lat"]) and np.isfinite(x.get("lat_v3", np.nan)):
            x["lat"], x["lon"], x["coord_source"] = x["lat_v3"], x["lon_v3"], "2020 release"

    # ROR-only entities (partner-country HEIs and European HEIs without an Erasmus code)
    linked_ror = {rid for x in ent.values() for rid in x["ror_ids"]}
    edu = ror[ror["types"].fillna("").str.contains("education") & ror["status"].eq("active")]
    has_parent = edu["relationships"].fillna("[]").map(lambda j: any(r.get("type") == "parent" for r in json.loads(j)))
    edu = edu[~has_parent]
    for rid, rr in edu.iterrows():
        if rid in linked_ror:
            continue
        names = {v for f in ("name", "aliases", "labels") for v in str(rr[f] or "").split("|") if _clean(v)}
        acr = {norm_acronym(v) for v in str(rr["acronyms"] or "").split("|") if _clean(v)}
        acr.update(domain_labels(rr["website"]))
        key = "ROR:" + rid.rsplit("/", 1)[-1]
        ent[key] = {"hei_key": key, "erasmus_code": None, "country": country_eu(rr["country"]),
                    "names": names, "acronyms": acr, "cities": {rr["city"]} if _clean(rr["city"]) else set(),
                    "eter_ids": set(), "ror_ids": {rid}, "pic": None, "oid": None, "website": rr["website"],
                    "in_eche_2127": False, "in_llp_release": False,
                    "lat": pd.to_numeric(rr["lat"], errors="coerce"), "lon": pd.to_numeric(rr["lon"], errors="coerce"),
                    "coord_source": "ROR (city level)", "grid_id": rr["grid"]}

    reg = pd.DataFrame(ent.values())
    for c in ("names", "acronyms", "cities", "eter_ids", "ror_ids"):
        reg[c] = reg[c].map(lambda s: sorted({str(v) for v in s if isinstance(v, str) and v.strip()}))
    # derived acronyms from initials of every name variant
    reg["acronyms_all"] = [sorted(set(a) | {i for n in ns for i in initials(n)}) for a, ns in zip(reg.acronyms, reg.names)]
    reg["names_norm"] = reg["names"].map(lambda ns: sorted({norm_name(n) for n in ns if norm_name(n)}))
    reg["cities_norm"] = reg["cities"].map(lambda cs: sorted({norm_city(c) for c in cs if norm_city(c)}))
    reg["eter_id"] = reg["eter_ids"].map(lambda s: s[0] if len(s) == 1 else (";".join(s) if s else None))
    reg["ror_id"] = reg["ror_ids"].map(lambda s: s[0] if s else None)
    return reg, ete
