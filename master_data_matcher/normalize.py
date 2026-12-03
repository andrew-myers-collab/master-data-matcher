"""Normalization rules NRM01-NRM04 and American Soundex."""
import re
import unicodedata

NAME_EXPAND = {"intl": "international", "mfg": "manufacturing", "dist": "distribution",
               "svc": "services", "svcs": "services", "assoc": "associates"}
LEGAL_SUFFIXES = set("inc incorporated llc ltd limited corp corporation co company lp llp".split())
ADDR_EXPAND = {"st": "street", "ave": "avenue", "rd": "road", "blvd": "boulevard", "dr": "drive",
               "ln": "lane", "ct": "court", "hwy": "highway", "pkwy": "parkway",
               "n": "north", "s": "south", "e": "east", "w": "west",
               "ste": "suite", "apt": "suite", "unit": "suite"}
BAD_LAST7 = {"5550000", "0000000"}


def clean_tokens(text):
    """NFKD, drop non-ASCII marks, casefold, '&' to 'and', punctuation to space; return tokens."""
    text = unicodedata.normalize("NFKD", text or "")
    text = text.encode("ascii", "ignore").decode("ascii").casefold()
    text = text.replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", text).split()


DOTTED_RUN = re.compile(r"\b(?:[A-Za-z]\.){2,}")


def join_dotted_letters(text):
    """Join a run of dotted single letters: 'L.L.C.' becomes 'LLC'."""
    return DOTTED_RUN.sub(lambda m: m.group(0).replace(".", ""), text or "")


def name_key(text, join_dotted=False):
    """NRM01. With join_dotted, 'L.L.C.' becomes 'llc' before tokenizing."""
    if join_dotted:
        text = join_dotted_letters(text)
    tokens = [NAME_EXPAND.get(t, t) for t in clean_tokens(text)]
    return " ".join(t for t in tokens if t not in LEGAL_SUFFIXES)


def address_keys(text):
    """NRM02: return (street_key, house_no)."""
    tokens = [ADDR_EXPAND.get(t, t) for t in clean_tokens(text)]
    kept, skip = [], False
    for t in tokens:
        if skip:
            skip = False
        elif t == "suite":
            skip = True
        else:
            kept.append(t)
    house_no = kept[0] if kept and kept[0].isdigit() else ""
    return " ".join(kept), house_no


def city_key(text):
    return " ".join(clean_tokens(text))


def phone_key(text):
    """NRM03: 10 valid digits or empty."""
    digits = re.sub(r"\D", "", text or "")
    if len(digits) == 11 and digits[0] == "1":
        digits = digits[1:]
    if len(digits) != 10 or len(set(digits)) == 1 or digits[-7:] in BAD_LAST7:
        return ""
    return digits


def postal5(text):
    """NRM04: first 5 digits."""
    digits = re.sub(r"\D", "", text or "")
    return digits[:5] if len(digits) >= 5 else ""


def postal_ca(text):
    """Canadian postal code A1A 1A1 as 6 upper-case characters, or empty."""
    code = re.sub(r"[^A-Za-z0-9]", "", text or "").upper()
    return code if re.fullmatch(r"[A-Z]\d[A-Z]\d[A-Z]\d", code) else ""


def state_key(text):
    letters = re.sub(r"[^A-Za-z]", "", text or "").upper()
    return letters if len(letters) == 2 else ""


def tax_key(text):
    digits = re.sub(r"\D", "", text or "")
    return digits if len(digits) >= 9 else ""


def part_key(text):
    return re.sub(r"[^A-Za-z0-9]", "", text or "").upper()


SOUNDEX_CODES = {c: d for d, letters in {"1": "BFPV", "2": "CGJKQSXZ", "3": "DT",
                                          "4": "L", "5": "MN", "6": "R"}.items() for c in letters}


def soundex(text):
    """American Soundex: keep first letter, skip H and W, vowels reset, pad to 4."""
    letters = [c for c in (text or "").upper() if "A" <= c <= "Z"]
    if not letters:
        return ""
    out, prev = letters[0], SOUNDEX_CODES.get(letters[0], "")
    for c in letters[1:]:
        if c in "HW":
            continue
        code = SOUNDEX_CODES.get(c, "")
        if code and code != prev:
            out += code
        prev = code
    return (out + "000")[:4]


def prepare(raw, kind, opts=None):
    """Add normalized keys to a raw record; raw values stay unchanged.

    opts keys: dotted_suffix (bool), country ("us" or "ca"). Missing keys keep the old behavior.
    """
    opts = opts or {}
    dotted = bool(opts.get("dotted_suffix"))
    rec = dict(raw)
    if kind == "customer":
        rec["name_key"] = name_key(raw["name"], dotted)
        rec["street_key"], rec["house_no"] = address_keys(raw["address1"])
        rec["city_key"] = city_key(raw["city"])
        rec["state_key"] = state_key(raw["state"])
        rec["postal5"] = (postal_ca if opts.get("country") == "ca" else postal5)(raw["postal"])
        rec["phone_key"] = phone_key(raw["phone"])
        rec["tax_key"] = tax_key(raw["tax_id"])
    else:
        rec["name_key"] = name_key(raw["description"], dotted)
        rec["part_key"] = part_key(raw["mfr_part"])
        rec["uom_key"] = raw["uom"].strip().upper()
    return rec
