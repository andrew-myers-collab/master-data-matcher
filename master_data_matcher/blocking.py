"""Blocking: BLK1-BLK3 for customers, IBLK1-IBLK2 for items."""
from collections import defaultdict

from .normalize import soundex


def block_keys(rec, kind):
    keys = []
    first = rec["name_key"].split()[0] if rec["name_key"] else ""
    if kind == "customer":
        if rec["postal5"] and rec["name_key"]:
            keys.append("BLK1|%s|%s" % (rec["postal5"], rec["name_key"][:4]))
        if rec["phone_key"]:
            keys.append("BLK2|" + rec["phone_key"][-7:])
        sx = soundex(first)
        if sx and rec["state_key"]:
            keys.append("BLK3|%s|%s" % (sx, rec["state_key"]))
    else:
        if rec["part_key"]:
            keys.append("IBLK1|" + rec["part_key"][:4])
        sx = soundex(first)
        if sx:
            keys.append("IBLK2|%s|%s" % (sx, rec["uom_key"]))
    return keys


def candidate_pairs(recs_a, recs_b, kind, max_block_pairs=5000):
    """Return (sorted list of (id_a, id_b), blocks_skipped). recs_b None means dedupe of recs_a."""
    blocks = defaultdict(lambda: ([], []))
    for r in recs_a:
        for k in block_keys(r, kind):
            blocks[k][0].append(r["id"])
    for r in recs_b or []:
        for k in block_keys(r, kind):
            blocks[k][1].append(r["id"])
    pairs, skipped = set(), 0
    for key in sorted(blocks):
        ids_a, ids_b = blocks[key]
        if recs_b is None:
            size = len(ids_a) * (len(ids_a) - 1) // 2
        else:
            size = len(ids_a) * len(ids_b)
        if size == 0:
            continue
        if size > max_block_pairs:
            skipped += 1
            continue
        if recs_b is None:
            ids = sorted(ids_a)
            pairs.update((x, y) for i, x in enumerate(ids) for y in ids[i + 1:])
        else:
            pairs.update((x, y) for x in ids_a for y in ids_b)
    return sorted(pairs), skipped


def reduction_ratio(candidates, n_a, n_b=None):
    total = n_a * (n_a - 1) // 2 if n_b is None else n_a * n_b
    return 1 - candidates / total if total else 0.0
