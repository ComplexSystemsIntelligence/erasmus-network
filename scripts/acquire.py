#!/usr/bin/env python3
"""Download the public source data of the Erasmus mobility network and
convert them to compressed Parquet files.

The script is meant to run on GitHub Actions (unrestricted network). It
writes everything under ``data/raw`` (original files, git-ignored) and
``data/source`` (Parquet copies + manifest, committed to the ``data`` branch).

Sources
-------
* Erasmus+ KA1 mobility raw data, 2014-2024 (DG EAC)
* Erasmus+ data dictionary and annual-report statistical annexes (DG EAC)
* Erasmus (LLP) 2008/09-2013/14 network data, Mendeley Data vnxdvh6998 v3
* ETER / EHESO institutional microdata (public API)
* ROR data dump (latest release on Zenodo)
* DEQAR institution list (EQAR)
"""
from __future__ import annotations

import hashlib
import io
import os
import json
import re
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
SRC = Path(os.environ.get("ERASMUS_SOURCE_DIR", ROOT / "data" / "source"))
RAW.mkdir(parents=True, exist_ok=True)
SRC.mkdir(parents=True, exist_ok=True)

UA = {"User-Agent": "erasmus-network-research/1.0 (University of Pannonia; janos@abonyilab.com)"}
EAC = "https://ec.europa.eu/assets/eac/erasmus-plus/statistics"
YEARS = list(range(2014, 2026))
MAX_PARQUET_MB = 90

manifest: list[dict] = []
log_lines: list[str] = []


def log(msg: str) -> None:
    print(msg, flush=True)
    log_lines.append(msg)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(url: str, dest: Path, retries: int = 3, timeout: int = 600) -> bool:
    """Download ``url`` to ``dest``; return True on HTTP 200 with content."""
    if dest.exists() and dest.stat().st_size > 0:
        return True
    for attempt in range(retries):
        try:
            with requests.get(url, headers=UA, stream=True, timeout=timeout) as r:
                if not (200 <= r.status_code < 300):
                    log(f"  HTTP {r.status_code} {url}")
                    return False
                ctype = r.headers.get("content-type", "")
                tmp = dest.with_suffix(dest.suffix + ".part")
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
                if tmp.stat().st_size < 2000 and "html" in ctype:
                    tmp.unlink()
                    log(f"  HTML instead of data: {url}")
                    return False
                tmp.rename(dest)
                manifest.append({
                    "file": str(dest.relative_to(RAW)), "url": url,
                    "bytes": dest.stat().st_size, "sha256": sha256(dest),
                    "retrieved": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                })
                log(f"  OK {dest.name} ({dest.stat().st_size/1e6:.1f} MB)")
                return True
        except Exception as exc:  # noqa: BLE001
            log(f"  attempt {attempt+1} failed for {url}: {exc}")
            time.sleep(5 * (attempt + 1))
    return False


def links_on_page(url: str, pattern: str) -> list[str]:
    try:
        r = requests.get(url, headers=UA, timeout=60)
        if r.status_code != 200:
            return []
        found = re.findall(r'href="([^"]+)"', r.text)
        out = []
        for h in found:
            if re.search(pattern, h, re.I):
                if h.startswith("/"):
                    h = "https://erasmus-plus.ec.europa.eu" + h
                out.append(h)
        return sorted(set(out))
    except Exception as exc:  # noqa: BLE001
        log(f"  page scan failed {url}: {exc}")
        return []


def save_parquet(df: pd.DataFrame, name: str) -> Path:
    for c in df.columns:
        if df[c].dtype == object:
            df[c] = df[c].astype("string")
    out = SRC / f"{name}.parquet"
    df.to_parquet(out, compression="zstd", index=False)
    mb = out.stat().st_size / 1e6
    log(f"  -> {out.name}: {len(df):,} rows, {mb:.1f} MB")
    return out


def profile(df: pd.DataFrame, name: str, report: dict) -> None:
    prof = {"rows": int(len(df)), "columns": {}}
    for c in df.columns:
        s = df[c]
        nun = int(s.nunique(dropna=True))
        entry = {"dtype": str(s.dtype), "n_unique": nun,
                 "n_missing": int(s.isna().sum())}
        if nun <= 60:
            entry["values"] = {str(k): int(v) for k, v in s.value_counts(dropna=False).head(60).items()}
        else:
            entry["examples"] = [str(x) for x in s.dropna().astype(str).unique()[:8]]
        prof["columns"][str(c)] = entry
    report[name] = prof


# ---------------------------------------------------------------------------
# 1. Erasmus+ KA1 mobility raw data
# ---------------------------------------------------------------------------

def erasmus_plus(report: dict) -> None:
    log("== Erasmus+ KA1 mobility raw data")
    d = RAW / "erasmus_plus"
    d.mkdir(exist_ok=True)
    if fetch(f"{EAC}/mobility/data-dictionary-mobility-periods.xlsx", d / "data-dictionary-mobility-periods.xlsx"):
        import shutil
        shutil.copy(d / "data-dictionary-mobility-periods.xlsx", SRC / "data-dictionary-mobility-periods.xlsx")
    for y in YEARS:
        got: list[Path] = []
        cands = [f"{EAC}/mobility/Erasmus-KA1-Mobility-Data-{y}.xlsx"]
        cands += [f"{EAC}/mobility/Erasmus-KA1-Mobility-Data-{y}-{i}.xlsx" for i in (1, 2, 3)]
        cands += [f"{EAC}/mobility/Erasmus-KA1-Mobility-Data-{y}-part{i}.xlsx" for i in (1, 2, 3)]
        for slug in (f"erasmus-mobility-data-{y}", f"erasmus-mobility-data-{y}-key-action-1"):
            cands += links_on_page(f"https://erasmus-plus.ec.europa.eu/document/{slug}", r"\.xlsx")
        seen = set()
        for u in cands:
            if u in seen or "KA2" in u:
                continue
            seen.add(u)
            dest = d / u.rsplit("/", 1)[-1]
            if fetch(u, dest):
                got.append(dest)
        if not got:
            log(f"  no file found for {y}")
            continue
        frames = []
        for p in got:
            xls = pd.ExcelFile(p, engine="calamine")
            for sh in xls.sheet_names:
                part = pd.read_excel(p, sheet_name=sh, engine="calamine", dtype=str)
                part["source_file"] = p.name
                part["source_sheet"] = sh
                frames.append(part)
                log(f"  read {p.name}[{sh}]: {len(part):,} rows")
        df = pd.concat(frames, ignore_index=True)
        df["file_year"] = str(y)
        profile(df, f"erasmus_plus_{y}", report)
        out = save_parquet(df, f"erasmus_plus_ka1_{y}")
        if out.stat().st_size / 1e6 > MAX_PARQUET_MB:
            out.unlink()
            # keep higher education only (Action / Field columns differ by year)
            mask = pd.Series(False, index=df.index)
            for c in df.columns:
                if re.search(r"field|action|sector|activity", str(c), re.I):
                    mask |= df[c].astype(str).str.contains("higher education|HED|KA103|KA107|KA131|KA171", case=False, na=False)
            log(f"  file too large; keeping HE rows {mask.sum():,} of {len(df):,}")
            save_parquet(df[mask].copy(), f"erasmus_plus_ka1_{y}")


def annual_report_annexes() -> None:
    log("== Erasmus+ annual report statistical annexes")
    d = RAW / "annual_reports"
    d.mkdir(exist_ok=True)
    for y in range(2014, 2026):
        for u in (f"{EAC}/ar{y}/annual-report-{y}-statistical-annex.xlsx",
                  f"{EAC}/ar{y}/erasmus-annual-report-{y}-statistical-annex.xlsx",
                  f"{EAC}/ar{y}/annual-report-statistical-annex-{y}.xlsx"):
            if fetch(u, d / u.rsplit("/", 1)[-1]):
                import shutil
                (SRC / "annual_reports").mkdir(exist_ok=True)
                shutil.copy(d / u.rsplit("/", 1)[-1], SRC / "annual_reports" / u.rsplit("/", 1)[-1])
                break


# ---------------------------------------------------------------------------
# 2. LLP Erasmus 2008/09-2013/14 network data (Mendeley Data, v3)
# ---------------------------------------------------------------------------

def mendeley_llp(report: dict) -> None:
    log("== Mendeley vnxdvh6998 v3")
    d = RAW / "mendeley_v3"
    d.mkdir(exist_ok=True)
    api = "https://data.mendeley.com/public-api/datasets/vnxdvh6998/files?folder_id=root&version=3"
    files = []
    try:
        r = requests.get(api, headers=UA, timeout=60)
        log(f"  API status {r.status_code}")
        if r.status_code == 200:
            files = r.json()
    except Exception as exc:  # noqa: BLE001
        log(f"  API failed: {exc}")
    if not files:
        zurl = "https://prod-dcd-datasets-cache-zipfiles.s3.eu-west-1.amazonaws.com/vnxdvh6998-3.zip"
        if fetch(zurl, d / "vnxdvh6998-3.zip"):
            with zipfile.ZipFile(d / "vnxdvh6998-3.zip") as z:
                z.extractall(d)
    for f in files:
        name = f.get("filename")
        url = (f.get("content_details") or {}).get("download_url")
        if name and url:
            fetch(url, d / name)
    for p in sorted(d.rglob("*")):
        if p.suffix.lower() == ".csv":
            try:
                df = pd.read_csv(p, sep=";", dtype=str, encoding="utf-8", low_memory=False)
            except UnicodeDecodeError:
                df = pd.read_csv(p, sep=";", dtype=str, encoding="latin-1", low_memory=False)
            stem = re.sub(r"[^A-Za-z0-9]+", "_", p.stem).strip("_").lower()
            profile(df, f"llp_{stem}", report)
            save_parquet(df, f"llp_{stem}")
        elif p.suffix.lower() == ".xlsx":
            xls = pd.ExcelFile(p, engine="calamine")
            for sh in xls.sheet_names:
                df = pd.read_excel(p, sheet_name=sh, engine="calamine", dtype=str)
                stem = re.sub(r"[^A-Za-z0-9]+", "_", f"{p.stem}_{sh}").strip("_").lower()
                profile(df, f"llp_{stem}", report)
                save_parquet(df, f"llp_{stem}")


# ---------------------------------------------------------------------------
# 3. ETER / EHESO
# ---------------------------------------------------------------------------

def eter(report: dict) -> None:
    log("== ETER public API")
    d = RAW / "eter"
    d.mkdir(exist_ok=True)
    for url, name in (("https://eter-project.com/api/4.0/HEIs/full/flattened", "eter_full_flattened.json"),
                      ("https://eter-project.com/api/3.0/HEIs/full/flattened", "eter_full_flattened_v3.json")):
        if fetch(url, d / name, timeout=1800):
            try:
                data = json.loads((d / name).read_text(encoding="utf-8"))
                df = pd.json_normalize(data)
                profile(df, "eter", report)
                save_parquet(df, "eter_full")
                return
            except Exception as exc:  # noqa: BLE001
                log(f"  parse failed: {exc}")


# ---------------------------------------------------------------------------
# 4. ROR and DEQAR
# ---------------------------------------------------------------------------

def ror(report: dict) -> None:
    log("== ROR data dump (Zenodo)")
    d = RAW / "ror"
    d.mkdir(exist_ok=True)
    try:
        r = requests.get("https://zenodo.org/api/communities/ror-data/records?sort=newest&size=1", headers=UA, timeout=60)
        rec = r.json()["hits"]["hits"][0]
        f = rec["files"][0]
        url = f["links"]["self"]
        name = f["key"]
        log(f"  latest ROR release: {name} (record {rec['id']})")
    except Exception as exc:  # noqa: BLE001
        log(f"  Zenodo query failed: {exc}")
        return
    if not fetch(url, d / name):
        return
    with zipfile.ZipFile(d / name) as z:
        jsons = [n for n in z.namelist() if n.endswith(".json") and "schema_v2" in n] or \
                [n for n in z.namelist() if n.endswith(".json")]
        data = json.loads(z.read(jsons[0]))
    rows = []
    for o in data:
        names = o.get("names") or []
        disp = next((n["value"] for n in names if "ror_display" in n.get("types", [])), None)
        locs = o.get("locations") or [{}]
        gd = (locs[0] or {}).get("geonames_details", {}) if locs else {}
        ext = {e["type"]: (e.get("preferred") or (e.get("all") or [None])[0]) for e in (o.get("external_ids") or [])}
        rows.append({
            "ror_id": o.get("id"), "name": disp, "status": o.get("status"),
            "types": "|".join(o.get("types") or []),
            "aliases": "|".join(n["value"] for n in names if "alias" in n.get("types", [])),
            "labels": "|".join(n["value"] for n in names if "label" in n.get("types", [])),
            "acronyms": "|".join(n["value"] for n in names if "acronym" in n.get("types", [])),
            "country": gd.get("country_code"), "city": gd.get("name"),
            "lat": gd.get("lat"), "lon": gd.get("lng"),
            "established": o.get("established"),
            "grid": ext.get("grid"), "isni": ext.get("isni"), "wikidata": ext.get("wikidata"),
            "fundref": ext.get("fundref"),
            "relationships": json.dumps(o.get("relationships") or []),
            "website": next((l.get("value") for l in (o.get("links") or []) if l.get("type") == "website"), None),
        })
    df = pd.DataFrame(rows)
    df = df[df["country"].isin(EUROPE) | df["country"].isna() | df["types"].str.contains("education", na=False)]
    profile(df, "ror", report)
    save_parquet(df, f"ror_{name.split('-')[0] if name else 'latest'}")
    (SRC / "ror_release.txt").write_text(name + "\n")


def deqar(report: dict) -> None:
    log("== DEQAR institutions")
    d = RAW / "deqar"
    d.mkdir(exist_ok=True)
    for url in ("https://backend.deqar.eu/connectapi/v1/csv/institutions",
                "https://www.eqar.eu/qa-results/download/institutions.csv"):
        if fetch(url, d / "deqar_institutions.csv"):
            try:
                df = pd.read_csv(d / "deqar_institutions.csv", dtype=str)
                profile(df, "deqar", report)
                save_parquet(df, "deqar_institutions")
                return
            except Exception as exc:  # noqa: BLE001
                log(f"  parse failed: {exc}")


# ---------------------------------------------------------------------------
# 5. ECHE holders and European Universities alliances
# ---------------------------------------------------------------------------

def eche(report: dict) -> None:
    log("== ECHE holders 2021-2027")
    d = RAW / "eche"
    d.mkdir(exist_ok=True)
    page = "https://erasmus-plus.ec.europa.eu/resources-and-tools/documents-and-guidelines/higher-education-institutions-holding-an-eche-2021-2027"
    urls = links_on_page(page, r"\.xlsx")
    urls = [u for u in urls if "Accredited" in u or "ECHE" in u.upper()] or urls
    # direct link (checked 29 Nov 2026; list updated 24 Sep 2026)
    urls.append("https://erasmus-plus.ec.europa.eu/sites/default/files/2026-09/"
                "List%20of%20Accredited%20HEIs%20within%20the%20Erasmus%2B%20Programme%202021-2027%20-24092026_0.xlsx")
    log(f"  candidates: {urls}")
    for u in urls:
        dest = d / "eche_2021_2027.xlsx"
        if fetch(u, dest):
            xls = pd.ExcelFile(dest, engine="calamine")
            frames = []
            for sh in xls.sheet_names:
                raw = pd.read_excel(dest, sheet_name=sh, engine="calamine", header=None, dtype=str)
                # header row = first row with >= 4 non-empty cells containing 'Erasmus' or 'OID'
                hdr = 0
                for i in range(min(30, len(raw))):
                    row = " ".join(str(x) for x in raw.iloc[i].tolist())
                    if re.search(r"erasmus|oid|pic|organisation|name", row, re.I) and raw.iloc[i].notna().sum() >= 3:
                        hdr = i
                        break
                df = pd.read_excel(dest, sheet_name=sh, engine="calamine", header=hdr, dtype=str)
                df["source_sheet"] = sh
                frames.append(df)
            df = pd.concat(frames, ignore_index=True)
            profile(df, "eche_2021_2027", report)
            save_parquet(df, "eche_2021_2027")
            break


def alliances(report: dict) -> None:
    log("== European Universities alliances (NEOLAIA open data)")
    d = RAW / "alliances"
    d.mkdir(exist_ok=True)
    for pkg in ("universities-of-european-alliances", "european-university-alliances"):
        try:
            r = requests.get(f"https://data.neolaiacampus.eu/api/3/action/package_show?id={pkg}", headers=UA, timeout=60)
            res = r.json()["result"]["resources"]
        except Exception as exc:  # noqa: BLE001
            log(f"  CKAN failed for {pkg}: {exc}")
            continue
        # newest resource first (by name / created)
        res = sorted(res, key=lambda x: x.get("created", ""), reverse=True)
        for x in res:
            url = x.get("url", "")
            if not re.search(r"\.(csv|xlsx)$", url, re.I):
                continue
            dest = d / f"{pkg}{Path(url).suffix.lower()}"
            if fetch(url, dest):
                try:
                    if dest.suffix == ".csv":
                        df = None
                        for enc in ("utf-8", "cp1252", "latin-1"):
                            try:
                                df = pd.read_csv(dest, dtype=str, sep=None, engine="python", encoding=enc)
                                break
                            except UnicodeDecodeError:
                                continue
                    else:
                        df = pd.read_excel(dest, engine="calamine", dtype=str)
                    df["resource_name"] = x.get("name")
                    profile(df, f"alliances_{pkg}", report)
                    save_parquet(df, f"alliances_{pkg.replace('-', '_')}")
                except Exception as exc:  # noqa: BLE001
                    log(f"  parse failed: {exc}")
                break


EUROPE = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV",
    "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE", "IS", "LI", "NO", "CH", "GB",
    "TR", "MK", "RS", "AL", "BA", "ME", "XK", "AD", "VA", "MC", "SM", "FO", "UA", "MD", "GE", "AM",
}


def main(steps: list[str]) -> None:
    report: dict = {}
    table = {
        "erasmus_plus": lambda: erasmus_plus(report),
        "annual": annual_report_annexes,
        "llp": lambda: mendeley_llp(report),
        "eter": lambda: eter(report),
        "ror": lambda: ror(report),
        "deqar": lambda: deqar(report),
        "eche": lambda: eche(report),
        "alliances": lambda: alliances(report),
    }
    for s in steps or table:
        try:
            table[s]()
        except Exception as exc:  # noqa: BLE001
            log(f"!! step {s} failed: {exc!r}")
    old = SRC / "manifest.json"
    prev = json.loads(old.read_text()) if old.exists() else []
    keep = {m["file"]: m for m in prev}
    keep.update({m["file"]: m for m in manifest})
    old.write_text(json.dumps(list(keep.values()), indent=1))
    rep = SRC / "profile.json"
    prevr = json.loads(rep.read_text()) if rep.exists() else {}
    prevr.update(report)
    rep.write_text(json.dumps(prevr, indent=1, ensure_ascii=False))
    with open(SRC / "acquire.log", "a") as f:
        f.write(f"\n### run {datetime.now(timezone.utc).isoformat(timespec='seconds')} steps={steps}\n")
        f.write("\n".join(log_lines) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
