"""Linking free-text organisation names of the Erasmus+ records to the HEI register.

Stage 1 (lexical, rule based) uses, for each (country, city, organisation string):
  * exact agreement of the normalised name with a name variant of a register entity,
  * explicit acronyms (ROR acronyms, ETER parentheses, web-domain labels) found as the
    whole string or as a token of it, and acronyms derived from word initials,
  * fuzzy agreement of the distinctive name tokens (Dice coefficient of fuzzily matched
    tokens, city words removed) together with agreement of the city,
  * a size prior (activity of the entity in unambiguous exact matches) to break ties.
Stage 2 (structural) is in :mod:`erasmusnet.structural`.
Every decision carries a rule label and a confidence tier (A > B > C).
"""
from __future__ import annotations

import re
from collections import defaultdict

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process

from .harmonise import PROGRAMME_2127
from .textnorm import ascii_upper, looks_like_acronym, norm_acronym, norm_city, norm_name

PROGRAMME_ANY = PROGRAMME_2127 | {"UK", "CH"}

GENERIC = {
    "UNIV", "HS", "FH", "AMK", "POLYTECH", "INST", "TECH", "TECHNOL", "ACAD", "COLL", "SCH", "MED", "ECON",
    "ART", "MUSIC", "CONSERV", "APPL", "SCI", "NAT", "CATH", "STATE", "STUDIES", "HIGHER", "EDUCATION",
    "UNIVHOSP", "FACULTY", "CENTRE", "CENTER", "GENERAL", "PUBLIC", "PRIVATE", "INTERNATIONAL", "EUROPEAN",
    "BUSINESS", "MANAGEMENT", "SUPERIOR", "SUPERIEUR", "SUPERIORE", "HAUTE", "HOGERE", "FREE", "OPEN", "NEW",
    "DEPARTMENT", "INSTITUTION", "FOUNDATION", "ASSOCIATION", "CONSORTIUM", "STICHTING", "VERENIGING",
    "ASSOCIACAO", "FUNDACAO", "FUNDACION", "GROUPE", "GROUP", "ENSEIGNEMENT", "EDUCACION", "FORMATION",
    "VOCATIONAL", "PROFESSIONAL", "PROFESIONAL", "PROFESSIONALE", "HIGH", "SUPERIORES", "ESTUDIOS",
}
HE_HINT = re.compile(r"\b(UNIV|HS|FH|AMK|POLYTECH|INST|ACAD|COLL|SCH|CONSERV|MED|ECON|ART|MUSIC|TECH|"
                     r"HOGESCHOOL|COLLEGIUM|ESCOLA|ECOLE|ESCUELA|SCUOLA|SZKOLA|SKOLA|ISCED)\b")


def _deumlaut(s: str) -> str:
    return s.replace("UE", "U").replace("OE", "O").replace("AE", "A")


def city_match(c: str, cities: list[str]) -> bool:
    if not c:
        return False
    cu = _deumlaut(c)
    for x in cities:
        if c == x or (len(c) > 3 and (c.startswith(x + " ") or x.startswith(c + " "))):
            return True
        xu = _deumlaut(x)
        if len(c) > 3 and (fuzz.ratio(c, x) >= 88 or fuzz.ratio(cu, xu) >= 90):
            return True
        # 'LA LAGUNA TENERIFE' ~ 'SAN CRISTOBAL DE LA LAGUNA', 'KGS LYNGBY' ~ 'KONGENS LYNGBY'
        tc = [t for t in c.split() if len(t) >= 4]
        tx = [t for t in x.split() if len(t) >= 4]
        if tc and tx and any(fuzz.ratio(a, b) >= 90 for a in tc for b in tx) and \
                fuzz.token_set_ratio(c, x) >= 80:
            return True
    return False


def city_abbrev(acr: str, city: str) -> bool:
    """'UHEI'~'HEIDELBERG', 'USE'~'SEVILLA', 'UNIWARSAW'~'WARSZAWA', 'ANKU'~'ANKARA'."""
    a = acr.upper()
    c = city.replace(" ", "")
    if not a or not c:
        return False
    core = None
    for pre in ("UNI", "U"):
        if a.startswith(pre) and len(a) - len(pre) >= 2:
            core = a[len(pre):]
            break
    if core is None and a.endswith("U") and len(a) >= 3:
        core = a[:-1]
    if core is None:
        return False
    if c.startswith(core) or core.startswith(c[:max(4, len(core))]):
        return True
    # subsequence starting with the first letter (UFR ~ FREIBURG)
    if core[0] == c[0] and len(core) <= 4:
        it = iter(c)
        return all(ch in it for ch in core)
    return fuzz.ratio(core, c) >= 85


def _tok_dice(a: list[str], b: list[str]) -> float:
    """Dice coefficient of fuzzily matched tokens (ratio >= 85 counts as a match)."""
    if not a or not b:
        return 0.0
    used = set()
    m = 0
    for t in a:
        best, bj = 0, None
        for j, u in enumerate(b):
            if j in used:
                continue
            r = 100 if t == u else (fuzz.ratio(t, u) if min(len(t), len(u)) >= 4 else 0)
            if r > best:
                best, bj = r, j
        if best >= 85:
            m += 1
            used.add(bj)
    return 200.0 * m / (len(a) + len(b))


class Linker:
    def __init__(self, register: pd.DataFrame, prior: dict | None = None):
        reg = register.copy()
        is_ror = reg["hei_key"].str.startswith("ROR:")
        reg = reg[~(is_ror & reg["country"].isin(PROGRAMME_ANY))].reset_index(drop=True)
        self.reg = reg
        self.prior = prior or {}
        self.cities = reg["cities_norm"].tolist()
        self.keys = reg["hei_key"].tolist()
        self.eche = reg["in_eche_2127"].fillna(False).tolist()
        self.has_eter = reg["eter_ids"].map(len).gt(0).tolist()
        self.by_country: dict[str, dict] = {}
        for cc, g in reg.groupby("country"):
            exact = defaultdict(set)
            var_text, var_owner = [], []
            acr_x, acr_d = defaultdict(set), defaultdict(set)
            for i in g.index:
                r = reg.loc[i]
                for v in r.names_norm:
                    exact[v].add(i)
                    var_text.append(v)
                    var_owner.append(i)
                for a in r.acronyms:
                    if a:
                        acr_x[norm_acronym(a)].add(i)
                for a in r.acronyms_all:
                    if a:
                        acr_d[norm_acronym(a)].add(i)
            by_city_univ = defaultdict(list)
            for i in g.index:
                r = reg.loc[i]
                if any(n.split()[:1] == ["UNIV"] or " UNIV" in f" {n}" for n in r.names_norm):
                    for c_ in r.cities_norm:
                        by_city_univ[c_].append(i)
            self.by_country[cc] = {"exact": exact, "var_text": var_text, "var_owner": np.array(var_owner),
                                   "by_city_univ": by_city_univ,
                                   "acr_x": acr_x, "acr_d": acr_d,
                                   "var_dist": [self._dist(v) for v in var_text]}

    @staticmethod
    def _dist(norm: str, drop: set[str] | None = None) -> str:
        return " ".join(t for t in norm.split() if t not in GENERIC and (not drop or t not in drop))

    # ---------------------------------------------------------------- tie breaking
    def _rank(self, cands: list[int]) -> list[int]:
        """Prefer current ECHE holders, then ETER-linked entities, then larger prior activity."""
        return sorted(cands, key=lambda i: (not self.eche[i], not self.has_eter[i],
                                            -self.prior.get(self.keys[i], 0)))

    def _pick(self, cands, rule, tier_unique, tier_tie):
        cands = sorted(set(cands))
        if len(cands) == 1:
            return cands[0], tier_unique, rule
        r = self._rank(cands)
        a, b = r[0], r[1]
        ka, kb = (not self.eche[a], not self.has_eter[a]), (not self.eche[b], not self.has_eter[b])
        if ka < kb:
            return a, tier_tie, rule + "+registry-preference"
        pa, pb = self.prior.get(self.keys[a], 0), self.prior.get(self.keys[b], 0)
        need = 2 if rule.startswith("exact-name") else 5
        if pa >= need * max(pb, 1) and pa >= 20:
            return a, "C", rule + "+size-prior"
        return None, None, None

    # ---------------------------------------------------------------- one string
    def link_one(self, cc: str, city: str, org: str, fuzzy: bool = True) -> dict:
        res = {"hei_index": None, "tier": None, "rule": None, "name_score": np.nan, "n_cand": 0}
        if not org or cc not in self.by_country:
            return res
        b = self.by_country[cc]
        cn = norm_city(city)
        nn = norm_name(org)
        incity = lambda cs: [i for i in cs if city_match(cn, self.cities[i])]

        # 1. exact normalised name
        if nn and self._dist(nn):
            ex = b["exact"].get(nn, set())
            if ex:
                c_in = incity(ex)
                for cs, tag in ((c_in, "exact-name+city"), (list(ex), "exact-name")):
                    if cs:
                        i, t, rule = self._pick(cs, tag, "A", "A")
                        if i is not None:
                            return {**res, "hei_index": i, "tier": t, "rule": rule, "name_score": 100.0, "n_cand": len(ex)}
        # 2. acronyms: whole string, then single tokens of the raw string
        cand_tokens = []
        whole = looks_like_acronym(org)
        if whole:
            cand_tokens.append((norm_acronym(org), True))
        for t in re.split(r"[\s/,;()]+", str(org)):
            tt = norm_acronym(t)
            if 3 <= len(tt) <= 10 and (t.isupper() or re.search(r"[A-Z].*[A-Z]", t)):
                cand_tokens.append((tt, False))
        seen = set()
        for a, is_whole in cand_tokens:
            if a in seen:
                continue
            seen.add(a)
            sources = ((b["acr_x"], "explicit"), (b["acr_d"], "derived")) if is_whole else ((b["acr_x"], "explicit"),)
            for idx, strength in sources:
                cs = idx.get(a, set())
                if not cs:
                    continue
                c_in = incity(cs)
                if c_in:
                    i, t, rule = self._pick(c_in, f"acronym-{strength}+city", "B" if strength == "explicit" else "C", "C")
                    if i is not None:
                        return {**res, "hei_index": i, "tier": t, "rule": rule, "n_cand": len(cs)}
                elif strength == "explicit" and len(cs) == 1 and not cn:
                    return {**res, "hei_index": next(iter(cs)), "tier": "C", "rule": "acronym-explicit-unique", "n_cand": 1}
        # 2b. 'University of <city>' abbreviations (UHEI, USE, UNIWARSAW, ANKU)
        if whole and cn:
            a = norm_acronym(org)
            if any(city_abbrev(a, cc_) for cc_ in [cn] + [norm_city(x) for x in ()]):
                univ = [i for i in b["by_city_univ"].get(cn, [])] or \
                       [i for c_, li in b["by_city_univ"].items() if city_match(cn, [c_]) for i in li]
                if univ:
                    i, t, rule = self._pick(univ, "acronym-city-abbreviation", "C", "C")
                    if i is not None:
                        return {**res, "hei_index": i, "tier": "C", "rule": rule, "n_cand": len(set(univ))}
        if not fuzzy or not b["var_text"] or not nn:
            return res
        # 3. fuzzy names (top-k prefilter, then token Dice with city words removed)
        drop = set(cn.split()) if cn else set()
        for t in nn.split():
            if cn and len(t) >= 5 and any(len(c_) >= 5 and fuzz.ratio(t, c_) >= 75 for c_ in cn.split()):
                drop.add(t)
        dist = self._dist(nn, drop)
        if not dist:
            # name consists of generic words + city: 'UNIVERSITY OF ALBA IULIA'
            if cn and "UNIV" in nn.split():
                gen_t = sorted(t for t in nn.split() if t not in drop)
                univ = [i for c_, li in b["by_city_univ"].items() if city_match(cn, [c_]) for i in li]
                same = [i for i in univ if any(
                    sorted(t for t in v.split() if not (len(t) >= 5 and any(fuzz.ratio(t, c_) >= 75 for c_ in cn.split()))
                           and t not in cn.split()) == gen_t for v in self.reg.at[i, "names_norm"])]
                univ = same or univ
                if univ:
                    i, t, rule = self._pick(univ, "generic-name+city", "C", "C")
                    if i is not None:
                        return {**res, "hei_index": i, "tier": "C", "rule": rule, "n_cand": len(set(univ))}
            dist = self._dist(nn)
        if not dist:
            return res
        pre = process.extract(dist, b["var_dist"], scorer=fuzz.token_set_ratio, limit=25, score_cutoff=60)
        best = {}
        for _, s0, j in pre:
            i = int(b["var_owner"][j])
            vd = self._dist(b["var_text"][j], drop) or b["var_dist"][j]
            dice = _tok_dice(dist.split(), vd.split())
            glued = fuzz.ratio(dist.replace(" ", ""), vd.replace(" ", ""))   # 'TORVERGATA' ~ 'TOR VERGATA'
            order = fuzz.token_sort_ratio(nn, b["var_text"][j])
            s = 0.75 * max(dice, glued if glued >= 90 else 0) + 0.25 * order
            if s > best.get(i, -1):
                best[i] = s
        if not best:
            return res
        ranked = sorted(best.items(), key=lambda x: -x[1])
        i1, s1 = ranked[0]
        s2 = next((s for i, s in ranked[1:] if i != i1), 0.0)
        res["name_score"], res["n_cand"] = round(s1, 1), len(ranked)
        c1 = city_match(cn, self.cities[i1])
        if s1 >= 88 and c1 and s1 - s2 >= 5:
            return {**res, "hei_index": i1, "tier": "B", "rule": "fuzzy+city"}
        if s1 >= 95 and s1 - s2 >= 8:
            return {**res, "hei_index": i1, "tier": "B", "rule": "fuzzy-strong"}
        inc = [(i, s) for i, s in ranked if city_match(cn, self.cities[i])]
        if inc:
            j1, t1 = inc[0]
            t2 = inc[1][1] if len(inc) > 1 else 0.0
            if t1 >= 75 and t1 - t2 >= 10:
                return {**res, "hei_index": j1, "tier": "C", "rule": "fuzzy-in-city", "name_score": round(t1, 1)}
        return res

    def link_any(self, cc: str, city: str, org: str, fuzzy: bool = True) -> dict:
        r = self.link_one(cc, city, org, fuzzy)
        if r["hei_index"] is None and "/" in str(org):
            for part in str(org).split("/"):
                part = part.strip()
                if len(part) >= 2:
                    r2 = self.link_one(cc, city, part, fuzzy)
                    if r2["hei_index"] is not None:
                        r2["rule"] = r2["rule"] + "+slash-part"
                        return r2
        return r

    def link_table(self, triples: pd.DataFrame, fuzzy_mask: pd.Series | None = None) -> pd.DataFrame:
        out = []
        cache = {}
        fm = fuzzy_mask if fuzzy_mask is not None else pd.Series(True, index=triples.index)
        for (idx, r), f in zip(triples.iterrows(), fm):
            k = (r["country"], norm_city(r["city"]), r["org"], bool(f))
            if k not in cache:
                cache[k] = self.link_any(r["country"], r["city"], r["org"], fuzzy=bool(f))
            out.append(cache[k])
        o = pd.DataFrame(out, index=triples.index)
        o["hei_key"] = o["hei_index"].map(lambda i: self.keys[int(i)] if pd.notna(i) else None)
        return pd.concat([triples, o], axis=1)
