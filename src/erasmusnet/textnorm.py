"""Text normalisation for institution names, cities and identifiers."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from urllib.parse import urlparse

# EU (Erasmus) two-letter country convention: EL = Greece, UK = United Kingdom
ISO_TO_EU = {"GR": "EL", "GB": "UK"}

# Country prefixes of LLP-era Erasmus codes (e.g. "D  BERLIN01") -> EU code
ERASMUS_PREFIX = {
    "A": "AT", "B": "BE", "D": "DE", "DK": "DK", "E": "ES", "F": "FR", "G": "EL", "I": "IT",
    "IRL": "IE", "L": "LU", "LUX": "LU", "N": "NO", "NL": "NL", "P": "PT", "S": "SE", "SF": "FI",
    "UK": "UK", "IS": "IS", "LI": "LI", "BG": "BG", "CY": "CY", "CZ": "CZ", "EE": "EE", "HU": "HU",
    "LT": "LT", "LV": "LV", "MT": "MT", "PL": "PL", "RO": "RO", "SI": "SI", "SK": "SK", "TR": "TR",
    "HR": "HR", "CH": "CH", "MK": "MK", "RS": "RS",
}

LEGAL_FORMS = {
    "GMBH", "GGMBH", "AG", "EV", "E", "V", "SRL", "SPA", "SA", "SL", "SAS", "SARL", "LTD", "LIMITED", "PLC",
    "AB", "AS", "ASA", "OY", "OYJ", "BV", "NV", "VZW", "ASBL", "SP", "ZOO", "KFT", "ZRT", "NONPROFIT",
    "OPS", "ZU", "PO", "ZS", "DOO", "DD", "UG", "KG", "INC", "SCE", "FOUNDATION", "STIFTUNG", "IVZW",
    "VVI", "SPZOO", "ZSPO", "KHT", "NKFT", "STICHTING", "VERENIGING", "AISBL", "EG", "EGYESULET",
}

STOP = {
    "THE", "OF", "AND", "FOR", "IN", "AT", "DE", "DI", "DEL", "DELLA", "DEGLI", "DELLE", "DES", "DU", "LA",
    "LE", "LES", "EL", "LOS", "LAS", "DO", "DA", "DOS", "DAS", "UND", "FUR", "FUER", "DER", "DIE", "VAN",
    "VOOR", "EN", "ET", "Y", "E", "I", "A", "AU", "AUX", "PER", "W", "WE", "V", "VE", "NA", "IM", "AM",
    "OG", "OCH", "FOR", "TA", "KAI", "ST", "Z", "ZU", "SAINT", "SANKT",
}

# multilingual synonyms mapped to a canonical token (helps cross-language matching)
SYNONYMS = {
    # university
    "UNIVERSITY": "UNIV", "UNIVERSITE": "UNIV", "UNIVERSIDAD": "UNIV", "UNIVERSIDADE": "UNIV",
    "UNIVERSITA": "UNIV", "UNIVERSITAT": "UNIV", "UNIVERSITAET": "UNIV", "UNIVERSITEIT": "UNIV",
    "UNIWERSYTET": "UNIV", "UNIVERZITA": "UNIV", "UNIVERZA": "UNIV", "UNIVERSITET": "UNIV",
    "UNIVERSITETAS": "UNIV", "UNIVERSITATE": "UNIV", "UNIVERSITATEA": "UNIV", "UNIVERSITETI": "UNIV",
    "UNIVERSITEIT": "UNIV", "YLIOPISTO": "UNIV", "EGYETEM": "UNIV", "EGYETEME": "UNIV",
    "UNIVERSITATIS": "UNIV", "UNIVERSITAS": "UNIV", "UNIVERSITEITEN": "UNIV", "UNIVERSIDADES": "UNIV",
    "UNIVERSITETS": "UNIV", "UNIVERSITETAS": "UNIV", "UNIVERSITATI": "UNIV", "SVEUCILISTE": "UNIV",
    "UNIVERZITET": "UNIV", "UNIVERSITETET": "UNIV", "UNIVERSITETE": "UNIV", "UNIV": "UNIV",
    "UNIVERSITESI": "UNIV", "UNIVERSITY'S": "UNIV", "UNIVERSITETSKI": "UNIV", "PANEPISTIMIO": "UNIV",
    "UNIVERSITAETSKLINIKUM": "UNIVHOSP", "UNI": "UNIV", "UNIVERSITE'S": "UNIV",
    # applied sciences / polytechnic
    "HOCHSCHULE": "HS", "FACHHOCHSCHULE": "FH", "HOGESCHOOL": "HS", "HOGSKOLA": "HS", "HOGSKOLE": "HS",
    "HOGSKOLEN": "HS", "HOEGSKOLA": "HS", "AMMATTIKORKEAKOULU": "AMK", "POLITECNICO": "POLYTECH",
    "POLITECHNIKA": "POLYTECH", "POLYTECHNIC": "POLYTECH", "POLITECNICA": "POLYTECH", "POLITEHNICA": "POLYTECH",
    "POLITECNICO": "POLYTECH", "POLYTECHNIQUE": "POLYTECH", "INSTITUTO": "INST", "INSTITUT": "INST",
    "INSTITUTE": "INST", "ISTITUTO": "INST", "INSTYTUT": "INST", "INSTITUUT": "INST",
    "TECHNICAL": "TECH", "TECHNISCHE": "TECH", "TECHNISCHE": "TECH", "TECNICA": "TECH", "TECHNIQUE": "TECH",
    "TECHNOLOGY": "TECHNOL", "TECHNOLOGIE": "TECHNOL", "TECNOLOGIA": "TECHNOL", "TECHNOLOGICAL": "TECHNOL",
    "ACADEMY": "ACAD", "AKADEMIE": "ACAD", "AKADEMIA": "ACAD", "ACADEMIA": "ACAD", "ACADEMIE": "ACAD",
    "AKADEMIJA": "ACAD", "AKADEMI": "ACAD", "ACCADEMIA": "ACAD", "AKADEMIYA": "ACAD",
    "COLLEGE": "COLL", "COLEGIO": "COLL", "KOLEGIUM": "COLL", "SCHOOL": "SCH", "SCHULE": "SCH",
    "ECOLE": "SCH", "ESCUELA": "SCH", "ESCOLA": "SCH", "SCUOLA": "SCH", "SZKOLA": "SCH", "SKOLA": "SCH",
    "MEDICAL": "MED", "MEDICINE": "MED", "MEDICINA": "MED", "MEDIZINISCHE": "MED", "MEDICALE": "MED",
    "MEDYCZNY": "MED", "LEKARSKA": "MED", "ECONOMICS": "ECON", "ECONOMIC": "ECON", "ECONOMICA": "ECON",
    "EKONOMICZNY": "ECON", "EKONOMICKA": "ECON", "WIRTSCHAFTSUNIVERSITAT": "WU",
    "ARTS": "ART", "ARTES": "ART", "ARTI": "ART", "KUNST": "ART", "KUNSTE": "ART", "SZTUK": "ART",
    "MUSIC": "MUSIC", "MUSIK": "MUSIC", "MUSICA": "MUSIC", "MUZYCZNA": "MUSIC", "CONSERVATORIO": "CONSERV",
    "CONSERVATOIRE": "CONSERV", "CONSERVATORY": "CONSERV", "KONSERVATORIUM": "CONSERV",
    "APPLIED": "APPL", "ANGEWANDTE": "APPL", "SCIENCES": "SCI", "SCIENCE": "SCI", "WISSENSCHAFTEN": "SCI",
    "NATIONAL": "NAT", "NAZIONALE": "NAT", "NACIONAL": "NAT", "NATIONALE": "NAT", "NARODOWY": "NAT",
    "CATHOLIC": "CATH", "CATOLICA": "CATH", "CATTOLICA": "CATH", "CATHOLIQUE": "CATH", "KATHOLISCHE": "CATH",
    "KATOLICKI": "CATH", "KATOLIKUS": "CATH", "STATE": "STATE", "STATALE": "STATE", "STAATLICHE": "STATE",
    "STUDI": "STUDIES", "STUDIES": "STUDIES", "STUDIOS": "STUDIES",
}

CITY_ALIASES = {
    "VIENNA": "WIEN", "WARSAW": "WARSZAWA", "PRAGUE": "PRAHA", "LISBON": "LISBOA", "ROME": "ROMA",
    "MILAN": "MILANO", "MUNICH": "MUNCHEN", "MUENCHEN": "MUNCHEN", "COLOGNE": "KOLN", "KOELN": "KOLN",
    "BRUSSELS": "BRUXELLES", "BRUSSEL": "BRUXELLES", "ATHENS": "ATHINA", "ATHINAI": "ATHINA",
    "COPENHAGEN": "KOBENHAVN", "GOTHENBURG": "GOTEBORG", "BUCHAREST": "BUCURESTI", "BELGRADE": "BEOGRAD",
    "CRACOW": "KRAKOW", "FLORENCE": "FIRENZE", "NAPLES": "NAPOLI", "TURIN": "TORINO", "VENICE": "VENEZIA",
    "SEVILLE": "SEVILLA", "THE HAGUE": "DEN HAAG", "S GRAVENHAGE": "DEN HAAG", "ANTWERP": "ANTWERPEN",
    "GHENT": "GENT", "LOUVAIN": "LEUVEN", "GENEVA": "GENEVE", "ZURICH": "ZURICH", "ZUERICH": "ZURICH",
    "NICOSIA": "LEFKOSIA", "SOFIA": "SOFIA", "THESSALONIKI": "THESSALONIKI", "SALONICA": "THESSALONIKI",
    "PADUA": "PADOVA", "GENOA": "GENOVA", "BRNO": "BRNO", "LODZ": "LODZ", "POZNAN": "POZNAN",
    "WROCLAW": "WROCLAW", "GDANSK": "GDANSK", "CLUJ NAPOCA": "CLUJ NAPOCA", "CLUJ": "CLUJ NAPOCA",
    "IASI": "IASI", "TIMISOARA": "TIMISOARA", "LJUBLJANA": "LJUBLJANA", "VALENCIA": "VALENCIA",
    "SAN SEBASTIAN": "DONOSTIA", "DONOSTIA SAN SEBASTIAN": "DONOSTIA", "BILBAO": "BILBAO",
    "LA LAGUNA": "SAN CRISTOBAL DE LA LAGUNA", "PORTO": "PORTO", "OPORTO": "PORTO", "LUXEMBOURG": "LUXEMBOURG",
    "ESCH SUR ALZETTE": "ESCH SUR ALZETTE", "BOZEN": "BOLZANO", "BOLZANO BOZEN": "BOLZANO",
    "BRATISLAVA": "BRATISLAVA", "KOSICE": "KOSICE", "TARTU": "TARTU", "VILNIUS": "VILNIUS", "RIGA": "RIGA",
    "ISTANBUL": "ISTANBUL", "ANKARA": "ANKARA", "IZMIR": "IZMIR", "SKOPJE": "SKOPJE", "TIRANA": "TIRANE",
    "REYKJAVIK": "REYKJAVIK", "HELSINKI": "HELSINKI", "HELSINGFORS": "HELSINKI", "TURKU": "TURKU", "ABO": "TURKU",
    "STOCKHOLM": "STOCKHOLM", "UPPSALA": "UPPSALA", "OSLO": "OSLO", "BERGEN": "BERGEN", "TRONDHEIM": "TRONDHEIM",
    "AARHUS": "AARHUS", "ARHUS": "AARHUS", "AALBORG": "AALBORG", "ALBORG": "AALBORG", "ODENSE": "ODENSE",
    "BRUGES": "BRUGGE", "LIEGE": "LIEGE", "LUIK": "LIEGE", "MONS": "MONS", "BERGEN OP ZOOM": "BERGEN OP ZOOM",
    "FRANKFURT": "FRANKFURT AM MAIN", "FRANKFURT A M": "FRANKFURT AM MAIN", "FRANKFURT ODER": "FRANKFURT ODER",
    "HANOVER": "HANNOVER", "NUREMBERG": "NURNBERG", "NUERNBERG": "NURNBERG", "DUESSELDORF": "DUSSELDORF",
    "GOETTINGEN": "GOTTINGEN", "TUEBINGEN": "TUBINGEN", "WUERZBURG": "WURZBURG", "SAARBRUECKEN": "SAARBRUCKEN",
    "LUENEBURG": "LUNEBURG", "MUENSTER": "MUNSTER", "BRUNSWICK": "BRAUNSCHWEIG", "AACHEN": "AACHEN",
    "PARIS CEDEX": "PARIS", "LYON CEDEX": "LYON", "MARSEILLES": "MARSEILLE", "STRASBOURG": "STRASBOURG",
    "DUNKIRK": "DUNKERQUE", "LILLE": "LILLE", "LISSABON": "LISBOA", "LISBOA": "LISBOA",
    "PECS": "PECS", "SZEGED": "SZEGED", "DEBRECEN": "DEBRECEN", "VESZPREM": "VESZPREM", "GYOR": "GYOR",
    "KOSZEG": "KOSZEG", "PATRAS": "PATRA", "PATRAI": "PATRA", "PIRAEUS": "PEIRAIAS", "HERAKLION": "IRAKLEIO",
    "IRAKLIO": "IRAKLEIO", "IOANNINA": "IOANNINA", "VOLOS": "VOLOS", "NICOSIA CY": "LEFKOSIA",
    "VARSOVIE": "WARSZAWA", "WARSCHAU": "WARSZAWA", "VARSAVIA": "WARSZAWA", "VARSOVIA": "WARSZAWA",
    "PRAG": "PRAHA", "PRAGA": "PRAHA", "PRAGUE CZ": "PRAHA", "VIENNE": "WIEN", "VIENA": "WIEN", "WIEDEN": "WIEN",
    "VIENNA AT": "WIEN", "BECS": "WIEN", "MAILAND": "MILANO", "MILAN IT": "MILANO", "ROM": "ROMA", "KRAKAU": "KRAKOW",
    "ATHEN": "ATHINA", "ATENE": "ATHINA", "ATENAS": "ATHINA", "KOPENHAGEN": "KOBENHAVN", "COPENHAGUE": "KOBENHAVN",
    "LISBONNE": "LISBOA", "LISBONA": "LISBOA", "BRUXELAS": "BRUXELLES", "BRUSELAS": "BRUXELLES", "BRUESSEL": "BRUXELLES",
    "BUDAPESTE": "BUDAPEST", "BUKAREST": "BUCURESTI", "BUCAREST": "BUCURESTI", "LUBLANA": "LJUBLJANA", "LAIBACH": "LJUBLJANA",
    "SALONIQUE": "THESSALONIKI", "TESALONICA": "THESSALONIKI", "LIEJA": "LIEGE", "LOVAINA": "LEUVEN", "GANTE": "GENT",
    "KYIV": "KYIV", "KIEV": "KYIV", "LVIV": "LVIV", "LEMBERG": "LVIV", "TBILISI": "TBILISI",
}


@lru_cache(maxsize=None)
def ascii_upper(s: str) -> str:
    if s is None:
        return ""
    s = str(s)
    s = s.replace("ß", "SS").replace("ø", "O").replace("Ø", "O").replace("æ", "AE").replace("Æ", "AE")
    s = s.replace("ł", "L").replace("Ł", "L").replace("đ", "D").replace("Đ", "D").replace("ı", "I")
    s = s.replace("’", "'").replace("`", "'")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.encode("ascii", "ignore").decode("ascii")
    return s.upper()


ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10,
         "XI": 11, "XII": 12, "XIII": 13, "XIV": 14, "XV": 15}


@lru_cache(maxsize=None)
def tokens(name: str) -> tuple[str, ...]:
    s = ascii_upper(name)
    s = re.sub(r"\(.*?\)", " ", s)           # drop parenthesised parts (acronyms handled separately)
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    words = s.split()
    out = []
    for k, t in enumerate(words):
        last = k == len(words) - 1
        if t.isdigit() and 1 <= int(t) <= 20:
            out.append(f"N{int(t)}")         # 'Paris 1', 'Lyon 3'
            continue
        if t in ROMAN and (t != "I" or last) and t not in ("V", "X") or (t in ("V", "X") and last):
            out.append(f"N{ROMAN[t]}")       # 'Rennes II', trailing 'I'
            continue
        if t in LEGAL_FORMS or t in STOP or len(t) == 1:
            continue
        out.append(SYNONYMS.get(t, t))
    return tuple(out)


@lru_cache(maxsize=None)
def norm_name(name: str) -> str:
    return " ".join(tokens(name))


@lru_cache(maxsize=None)
def norm_acronym(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", ascii_upper(s))


@lru_cache(maxsize=None)
def looks_like_acronym(s: str) -> bool:
    if not s:
        return False
    s = str(s).strip()
    if " " in s and len(s.split()) > 2:
        return False
    core = re.sub(r"[^A-Za-z0-9]", "", s)
    if not core or len(core) > 12:
        return False
    if " " not in s and len(core) <= 10:
        return True
    return core.isupper() and len(core) <= 8


def parenthesised(name: str) -> list[str]:
    return [m.strip() for m in re.findall(r"\(([^)]{2,15})\)", str(name or ""))]


@lru_cache(maxsize=None)
def initials(name: str) -> tuple[str, ...]:
    """Candidate acronyms built from word initials (with and without stop words)."""
    s = ascii_upper(name)
    s = re.sub(r"\(.*?\)", " ", s)
    words = [w for w in re.split(r"[^A-Z0-9]+", s) if w]
    if not words:
        return tuple()
    full = "".join(w[0] for w in words)
    nostop = "".join(w[0] for w in words if w not in STOP and w not in LEGAL_FORMS)
    out = {full, nostop}
    # Italian/Spanish style: UNI + city stem, e.g. UNIBO, UNIPD handled through domains
    return tuple(x for x in out if 2 <= len(x) <= 10)


@lru_cache(maxsize=None)
def domain_labels(url: str) -> tuple[str, ...]:
    """'https://www.unibo.it/en' -> ('UNIBO',); 'www.uni-lj.si' -> ('UNILJ','UNI-LJ')."""
    if not url or str(url).lower() in ("nan", "none"):
        return tuple()
    u = str(url).strip()
    if not re.match(r"^https?://", u):
        u = "http://" + u
    host = (urlparse(u).hostname or "").lower()
    parts = [p for p in host.split(".") if p and p not in ("www", "www2", "web", "portal")]
    if len(parts) < 2:
        return tuple()
    sld = parts[-2]
    if sld in ("ac", "edu", "co", "gov", "org", "com") and len(parts) >= 3:
        sld = parts[-3]
    out = {norm_acronym(sld)}
    return tuple(x for x in out if 2 <= len(x) <= 15)


@lru_cache(maxsize=None)
def norm_city(city: str) -> str:
    s = ascii_upper(city)
    s = re.sub(r"\bCEDEX\b.*$", "", s)
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[0-9]+", " ", s)
    s = re.sub(r"[^A-Z ]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if s in CITY_ALIASES:
        return CITY_ALIASES[s]
    # 'WIEN DOBLING' -> try the first word if it is an alias key
    first = s.split(" ")[0] if s else s
    if first in CITY_ALIASES and len(s.split()) <= 3:
        return CITY_ALIASES[first]
    return s


@lru_cache(maxsize=None)
def norm_erasmus_code(code: str) -> str:
    """'HU VESZPRE01' / 'HU  VESZPRE01' -> 'HU VESZPRE01' (single space, upper)."""
    if code is None:
        return ""
    s = ascii_upper(code).strip()
    if s in ("", "NAN", "A", "M", "X", "XC", "XR", "NC", "C"):
        return ""
    s = re.sub(r"\s+", " ", s)
    return s


def country_eu(cc: str) -> str:
    cc = (cc or "").strip().upper()[:2]
    return ISO_TO_EU.get(cc, cc)


def erasmus_code_country(code: str) -> str:
    c = norm_erasmus_code(code)
    if not c:
        return ""
    for glued in ("IRL", "LUX"):
        if c.startswith(glued):
            return ERASMUS_PREFIX[glued]
    pref = c.split(" ")[0]
    return ERASMUS_PREFIX.get(pref, pref if len(pref) == 2 else "")
