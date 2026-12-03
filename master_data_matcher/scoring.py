"""Similarity, score (SCR01-SCR04), adjustments (FLR1, FLR2, VET1), and decision (DEC01-DEC03)."""
from difflib import SequenceMatcher
from math import floor

W_NAME, W_ADDR, W_PHONE = 0.50, 0.35, 0.15
W_DESC, W_PART = 0.50, 0.50
NAME_GUARD = 0.85


def ratio(a, b):
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def jaccard(a, b):
    sa, sb = set(a.split()), set(b.split())
    return len(sa & sb) / len(sa | sb) if sa | sb else 0.0


def name_sim(a, b):
    """SCR01."""
    return 0.6 * ratio(a, b) + 0.4 * jaccard(a, b)


def round1(x):
    """Round half up to 1 decimal."""
    return floor(x * 10 + 0.5) / 10


def postal_sim(a, b):
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return 0.5 if a[:3] == b[:3] else 0.0


def addr_sim(a, b, blank_city="legacy"):
    """SCR02. Return None when either street_key is empty.

    blank_city "exclude" drops the city term when either city is empty and renormalizes.
    """
    if not a["street_key"] or not b["street_key"]:
        return None
    r = ratio(a["street_key"], b["street_key"])
    if a["house_no"] and b["house_no"]:
        street = 0.7 * r + 0.3 * (1 if a["house_no"] == b["house_no"] else 0)
    else:
        street = r
    postal = postal_sim(a["postal5"], b["postal5"])
    if blank_city == "exclude" and not (a["city_key"] and b["city_key"]):
        sim = (0.60 * street + 0.25 * postal) / 0.85
    else:
        sim = 0.60 * street + 0.15 * ratio(a["city_key"], b["city_key"]) + 0.25 * postal
    if a["state_key"] and b["state_key"] and a["state_key"] != b["state_key"]:
        sim *= 0.5
    return sim


def phone_sim(a, b):
    """SCR03. Return None when either phone is invalid."""
    pa, pb = a["phone_key"], b["phone_key"]
    if not pa or not pb:
        return None
    if pa == pb:
        return 1.0
    return 0.6 if pa[-7:] == pb[-7:] else 0.0


def combine(parts):
    """SCR04: parts is a list of (weight, sim or None)."""
    present = [(w, s) for w, s in parts if s is not None]
    total = sum(w * s for w, s in present)
    return round1(100 * total / sum(w for w, _ in present)), len(present)


def score_customer(a, b, blank_city="legacy"):
    n = name_sim(a["name_key"], b["name_key"])
    ad = addr_sim(a, b, blank_city)
    ph = phone_sim(a, b)
    s, comps = combine([(W_NAME, n), (W_ADDR, ad), (W_PHONE, ph)])
    reasons = []
    if ph == 1.0 and postal_sim(a["postal5"], b["postal5"]) == 1.0:
        s = max(s, 75.0)
        reasons.append("PHONE_POSTAL")
    ta, tb = a["tax_key"], b["tax_key"]
    if ta and tb and ta == tb:
        s = max(s, 75.0)
        reasons.append("TAXID_EQUAL")
    if ta and tb and ta != tb:
        s = min(s, 60.0)
        reasons.append("TAXID_CONFLICT")
    return {"score": s, "name_sim": n, "addr_sim": ad, "phone_sim": ph,
            "components": comps, "reasons": reasons}


def part_sim(a, b):
    """Item profile: 1.0 if equal, the ratio if >= 0.9, else 0. None when either part is empty."""
    pa, pb = a["part_key"], b["part_key"]
    if not pa or not pb:
        return None
    if pa == pb:
        return 1.0
    r = ratio(pa, pb)
    return r if r >= 0.9 else 0.0


def score_item(a, b):
    n = name_sim(a["name_key"], b["name_key"])
    p = part_sim(a, b)
    s, comps = combine([(W_DESC, n), (W_PART, p)])
    return {"score": s, "name_sim": n, "addr_sim": p, "phone_sim": None,
            "components": comps, "reasons": []}


def score_pair(a, b, kind, blank_city="legacy"):
    return score_customer(a, b, blank_city) if kind == "customer" else score_item(a, b)


def decide(sc, auto=92.0, review=75.0):
    """Return (decision, reasons)."""
    s, reasons = sc["score"], list(sc["reasons"])
    veto = "TAXID_CONFLICT" in reasons
    name_ok = sc["name_sim"] >= NAME_GUARD
    comps_ok = sc["components"] >= 2
    if s >= auto and name_ok and comps_ok and not veto:
        return "AUTO", reasons
    if s >= review:
        if s >= auto and not veto:
            if comps_ok and not name_ok:
                reasons.append("NAME_GUARD")
            elif name_ok and not comps_ok:
                reasons.append("FEW_COMPONENTS")
        return "REVIEW", reasons
    return "NONMATCH", reasons
