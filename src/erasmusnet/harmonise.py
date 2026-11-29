"""Harmonisation of the LLP (2008/09-2013/14) and Erasmus+ (2014-2024) mobility records.

Both sources are mapped to one long table (one row = one group of identical mobility
periods, ``participants`` = number of persons) with a common code system.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

from .textnorm import country_eu, erasmus_code_country, norm_erasmus_code

PROGRAMME_2127 = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "EL", "HU", "IE", "IT", "LV", "LT",
    "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE", "IS", "LI", "NO", "MK", "TR", "RS",
}

LAYER_OF_ACTIVITY = {
    "Student mobility for studies between Programme Countries": ("SMS", "intra"),
    "Student mobility for traineeships between Programme Countries": ("SMT", "intra"),
    "Staff mobility for teaching between Programme Countries": ("STA", "intra"),
    "Staff mobility for training between Programme Countries": ("STT", "intra"),
    "Student mobility for Studies To/From Partner Countries": ("SMS", "international"),
    "Student mobility for traineeships To/From Partner Countries": ("SMT", "international"),
    "Staff mobility for Teaching To/From Partner Countries": ("STA", "international"),
    "Staff mobility for Training To/From Partner Countries": ("STT", "international"),
    "HE-SMS - Student mobility for studies": ("SMS", "intra"),
    "HE-SMT - Student mobility for traineeships": ("SMT", "intra"),
    "HE-STA - Staff mobility for teaching": ("STA", "intra"),
    "HE-STT - Staff mobility for training": ("STT", "intra"),
    "HE-LM-SMS - Student mobility for studies": ("SMS", "international"),
    "HE-LM-SMT - Student mobility for traineeships": ("SMT", "international"),
    "HE-SM-STA - Staff mobility for teaching": ("STA", "international"),
    "HE-SM-STT - Staff mobility for training": ("STT", "international"),
}

# ISCED-F 2013 broad field (2 digits) -> harmonised field shared with ISCED-97 (LLP)
ISCEDF_TO_H = {
    "00": "0 General", "01": "1 Education", "02": "2 Humanities and arts", "03": "3 Social sciences, business and law",
    "04": "3 Social sciences, business and law", "05": "4 Science, mathematics and computing",
    "06": "4 Science, mathematics and computing", "07": "5 Engineering, manufacturing and construction",
    "08": "6 Agriculture and veterinary", "09": "7 Health and welfare", "10": "8 Services",
}
ISCED97_TO_H = {
    "0": "0 General", "1": "1 Education", "2": "2 Humanities and arts", "3": "3 Social sciences, business and law",
    "4": "4 Science, mathematics and computing", "5": "5 Engineering, manufacturing and construction",
    "6": "6 Agriculture and veterinary", "7": "7 Health and welfare", "8": "8 Services", "9": "9 Unknown",
}
LEVEL_MAP = {"ISCED-5": "S", "ISCED-6": "1", "ISCED-7": "2", "ISCED-8": "3"}


def _acad(s: str) -> str:
    """'2014-2015' / '2021-22' / '2008-2009' -> '2014/15'."""
    m = re.match(r"\s*(\d{4})\s*[-/]\s*(\d{2,4})", str(s))
    if not m:
        return ""
    return f"{m.group(1)}/{m.group(2)[-2:]}"


def _acad_from_month(ym: str) -> str:
    m = re.match(r"(\d{4})-(\d{2})", str(ym))
    if not m:
        return ""
    y, mo = int(m.group(1)), int(m.group(2))
    start = y if mo >= 6 else y - 1        # Erasmus mobility year starts on 1 June
    return f"{start}/{str(start + 1)[-2:]}"


def field_code_map(frames: list[pd.DataFrame]) -> dict[str, str]:
    """Learn 'Psychology' -> '0313' from the coded labels used since 2021."""
    lab = pd.concat([f["Field of Education"] for f in frames if "Field of Education" in f], ignore_index=True)
    lab = lab.dropna().astype(str).drop_duplicates()
    out = {}
    for x in lab:
        m = re.match(r"^(\d{3,4})\s*-\s*(.+)$", x)
        if m:
            out[m.group(2).strip().lower()] = m.group(1).zfill(4)
    return out


def harmonise_eplus(source: Path) -> pd.DataFrame:
    frames = []
    files = {y: source / f"erasmus_plus_ka1_{y}.parquet" for y in range(2014, 2026)}
    files = {y: p for y, p in files.items() if p.exists()}
    # learn the field-of-education code map from the coded labels (2021+), reading one column only
    labels = [pd.read_parquet(p, columns=["Field of Education"]) for p in files.values()]
    fmap = field_code_map(labels)
    del labels
    for y, p in files.items():
        import pyarrow.parquet as pq
        cols = pq.read_schema(p).names
        df = pd.read_parquet(p, filters=[("Field", "==", "Higher Education")])
        df = df[df["Field"] == "Higher Education"]
        so = [c for c in cols if c.startswith("Sending Organi")][0]
        ro = [c for c in cols if c.startswith("Receiving Organi")][0]
        pc = [c for c in cols if c.startswith("Actual Participants")][0]
        sm = [c for c in cols if c.startswith("Mobility Start")][0]
        du = [c for c in cols if c.startswith("Mobility Duration")][0]
        act = df["Activity (mob)"].astype(str).str.strip()
        lay = act.map(lambda a: LAYER_OF_ACTIVITY.get(a, (None, None)))
        out = pd.DataFrame({
            "source": "Erasmus+",
            "period": np.where(act.str.startswith("HE-"), "E+ 2021-2027", "E+ 2014-2020"),
            "calendar_year": y,
            "start_month": df[sm].astype(str).str[:7].values,
            "academic_year": df[sm].map(_acad_from_month).values,
            "academic_year_reported": df["Academic Year"].map(_acad).values,
            "activity": act.values,
            "layer": [l[0] for l in lay],
            "dimension": [l[1] for l in lay],
            "duration_days": pd.to_numeric(df[du], errors="coerce").values,
            "field_raw": df["Field of Education"].astype(str).values,
            "level_raw": df["Education Level"].astype(str).values,
            "gender": df["Participant Gender"].astype(str).str.upper().str[0].map({"F": "F", "M": "M"}).values,
            "age": pd.to_numeric(df["Participant Age"], errors="coerce").values,
            "fewer_opp": df["Fewer Opportunities"].astype(str).str.strip().map({"Yes": 1, "1": 1, "No": 0, "0": 0}).values,
            "sending_country": df["Sending Country"].astype(str).str[:2].map(country_eu).values,
            "sending_city": df["Sending City"].astype(str).values,
            "sending_org": df[so].astype(str).values,
            "receiving_country": df["Receiving Country"].astype(str).str[:2].map(country_eu).values,
            "receiving_city": df["Receiving City"].astype(str).values,
            "receiving_org": df[ro].astype(str).values,
            "participants": pd.to_numeric(df[pc], errors="coerce").fillna(0).astype(int).values,
        })
        out["sending_code"] = ""
        out["receiving_code"] = ""
        for c in ("source", "period", "activity", "layer", "dimension", "sending_country", "receiving_country",
                  "start_month", "academic_year", "academic_year_reported", "level_raw", "field_raw"):
            out[c] = out[c].astype("category")
        frames.append(out)
        del df
    d = pd.concat(frames, ignore_index=True)
    for c in ("source", "period", "activity", "layer", "dimension", "sending_country", "receiving_country"):
        d[c] = d[c].astype(str)
    d = d[d["layer"].ne("None") & d["layer"].notna()].copy()
    # in the 2021-27 programme the international dimension is defined by the partner country
    newp = d["period"].eq("E+ 2021-2027")
    intl = ~d["sending_country"].isin(PROGRAMME_2127) | ~d["receiving_country"].isin(PROGRAMME_2127)
    d.loc[newp & intl, "dimension"] = "international"
    # field of education
    fr = d["field_raw"].astype(str)
    uniq = pd.Series(fr.unique())
    cmap = {}
    for x in uniq:
        m = re.match(r"^(\d{3,4})\s*-", x)
        cmap[x] = m.group(1).zfill(4) if m else fmap.get(x.strip().lower())
    d["field_isced_f"] = fr.map(cmap)
    d["field_h"] = d["field_isced_f"].str[:2].map(ISCEDF_TO_H).fillna("9 Unknown")
    lr = d["level_raw"].astype(str)
    lmap = {x: LEVEL_MAP.get((re.search(r"(ISCED-\d)", x) or [None, None])[1] if re.search(r"(ISCED-\d)", x) else None) for x in lr.unique()}
    lv = lr.map(lmap)
    d["level"] = lv
    d.loc[d["layer"].isin(["STA", "STT"]), "level"] = pd.NA
    d["short_term"] = np.where(d["layer"].isin(["SMS", "SMT"]), d["duration_days"] < 60, True)
    for c in ("sending_org", "receiving_org", "sending_city", "receiving_city"):
        d[c] = d[c].replace({"-": "", "nan": "", "None": ""}).str.strip()
    return d.drop(columns=["field_raw", "level_raw"])


def harmonise_llp(source: Path) -> pd.DataFrame:
    frames = []
    spec = {
        "llp_6_student_merged": ("SMS", "subject1"),
        "llp_7_teacher_merged": ("STA", "subjecthome1"),
        "llp_8_staff_merged": ("STT", None),
    }
    for f, (layer, subj) in spec.items():
        df = pd.read_parquet(source / f"{f}.parquet")
        if layer == "SMS":
            dur = pd.to_numeric(df["duration"].str.replace(",", "."), errors="coerce") * 30.44
            level = df["level"].astype(str)
            age = pd.to_numeric(df["age"], errors="coerce")
        else:
            dur = pd.to_numeric(df["lengthdays"].str.replace(",", "."), errors="coerce")
            level = pd.Series(pd.NA, index=df.index)
            age = pd.Series(np.nan, index=df.index)
        field = df[subj].astype(str).map(ISCED97_TO_H) if subj else pd.Series("9 Unknown", index=df.index)
        out = pd.DataFrame({
            "source": "LLP Erasmus", "period": "LLP 2007-2013", "calendar_year": pd.NA,
            "start_month": "", "academic_year": df["year"].map(_acad), "academic_year_reported": df["year"].map(_acad),
            "activity": {"SMS": "Student mobility for studies", "STA": "Teaching assignments",
                         "STT": "Staff training"}[layer],
            "layer": layer, "dimension": "intra", "duration_days": dur,
            "gender": df["gender"].astype(str).str.upper().str[0].map({"F": "F", "M": "M"}),
            "age": age, "fewer_opp": pd.NA,
            "sending_code": df["from_hei"].map(norm_erasmus_code),
            "receiving_code": df["to_hei"].map(norm_erasmus_code),
            "sending_city": "", "receiving_city": "", "sending_org": "", "receiving_org": "",
            "participants": 1, "field_isced_f": pd.NA, "field_h": field, "level": level,
        })
        out["short_term"] = np.where(layer == "SMS", out["duration_days"] < 60, True)
        frames.append(out)
    d = pd.concat(frames, ignore_index=True)
    # unknown partners of the 2020 release are coded 'Unknown_XX'
    for side in ("sending", "receiving"):
        unk = d[f"{side}_code"].str.startswith("UNKNOWN")
        d[f"{side}_country"] = d[f"{side}_code"].map(erasmus_code_country)
        d.loc[unk, f"{side}_country"] = d.loc[unk, f"{side}_code"].str.split("_").str[-1].map(
            lambda x: {"F": "FR", "S": "SE", "D": "DE", "E": "ES", "I": "IT", "A": "AT", "B": "BE",
                       "G": "EL", "P": "PT", "N": "NO", "SF": "FI", "IRL": "IE", "L": "LU"}.get(x, x))
        d.loc[unk, f"{side}_code"] = ""
    return d


def harmonise_all(source: Path) -> pd.DataFrame:
    e = harmonise_eplus(source)
    l = harmonise_llp(source)
    cols = ["source", "period", "academic_year", "academic_year_reported", "calendar_year", "start_month",
            "activity", "layer", "dimension", "short_term", "duration_days", "field_h", "field_isced_f", "level",
            "gender", "age", "fewer_opp", "sending_country", "sending_city", "sending_org", "sending_code",
            "receiving_country", "receiving_city", "receiving_org", "receiving_code", "participants"]
    d = pd.concat([l[cols], e[cols]], ignore_index=True)
    d["calendar_year"] = pd.to_numeric(d["calendar_year"], errors="coerce").astype("Int64")
    return d
