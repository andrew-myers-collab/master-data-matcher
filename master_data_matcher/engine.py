"""Match, assignment, clusters, survivorship, resolve, and evaluate."""
import csv
import json
import os
from collections import Counter

from .blocking import candidate_pairs, reduction_ratio
from .normalize import prepare
from .scoring import decide, score_pair

COLUMNS = {
    "customer": ["id", "name", "address1", "city", "state", "postal", "phone", "email", "tax_id", "created"],
    "item": ["id", "description", "mfr_part", "uom", "created"],
}
SURVIVOR_FIELDS = {
    "customer": ["name", "address1", "city", "state", "postal", "phone", "email", "tax_id"],
    "item": ["description", "mfr_part", "uom"],
}
PAIR_HEADER = ["pair_id", "id_a", "id_b", "score", "name_sim", "addr_sim", "phone_sim",
               "components", "decision", "reasons"]
REVIEW_HEADER = ["pair_id", "id_a", "id_b", "score", "name_sim", "addr_sim", "phone_sim", "reasons"]
MATCH_HEADER = ["pair_id", "id_a", "id_b", "score", "reasons"]
MERGE_HEADER = ["cluster_id", "survivor_id", "member_id", "action", "fields_taken_from_others"]
MERGE_HEADER_SHARED = MERGE_HEADER[:3] + ["list"] + MERGE_HEADER[3:]


class InputError(Exception):
    """Bad input: the CLI exits with code 2."""


def read_csv(path, required=()):
    if not os.path.isfile(path):
        raise InputError("file not found: %s" % path)
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames or []
        rows = list(reader)
    missing = [c for c in required if c not in header]
    if missing:
        raise InputError("%s: missing column(s) %s" % (path, ", ".join(missing)))
    return rows


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def write_json(path, data):
    with open(path, "w", newline="\n", encoding="utf-8") as f:
        f.write(json.dumps(data, indent=2, sort_keys=True) + "\n")


def load_records(path, kind, opts=None, tag=None):
    """Read one list. With tag ("A" or "B"), each record id becomes the key (tag, id)."""
    rows = read_csv(path, COLUMNS[kind])
    seen, recs = set(), []
    for row in rows:
        raw = {c: (row.get(c) or "").strip() for c in COLUMNS[kind]}
        if not raw["id"]:
            raise InputError("%s: empty id" % path)
        if raw["id"] in seen:
            raise InputError("%s: duplicate id %s" % (path, raw["id"]))
        seen.add(raw["id"])
        rec = prepare(raw, kind, opts)
        if tag:
            rec["id"] = (tag, raw["id"])
        recs.append(rec)
    return recs


def fmt(x):
    return "" if x is None else "%.4f" % x


def score_candidates(pairs, recs, kind, auto, review, blank_city="legacy"):
    scored = []
    for ia, ib in pairs:
        sc = score_pair(recs[ia], recs[ib], kind, blank_city)
        decision, reasons = decide(sc, auto, review)
        scored.append(dict(sc, id_a=ia, id_b=ib, decision=decision, reasons=reasons))
    scored.sort(key=lambda p: (-p["score"], p["id_a"], p["id_b"]))
    return scored


def assign_one_to_one(scored):
    """Keep AUTO pairs one-to-one; input must be sorted by (score desc, id_a, id_b)."""
    used_a, used_b = set(), set()
    for p in scored:
        if p["decision"] != "AUTO":
            continue
        if p["id_a"] in used_a or p["id_b"] in used_b:
            p["decision"] = "REVIEW"
            p["reasons"].append("LOST_ASSIGNMENT")
        else:
            used_a.add(p["id_a"])
            used_b.add(p["id_b"])


def clusters(edges):
    """Union-find over (x, y) edges; return sorted clusters of 2 or more ids."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for x, y in edges:
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[max(rx, ry)] = min(rx, ry)
    groups = {}
    for x in list(parent):
        groups.setdefault(find(x), []).append(x)
    return sorted((sorted(g) for g in groups.values() if len(g) > 1), key=lambda g: g[0])


def survivorship(members, kind):
    """Return (survivor_id, {field: value filled from other members})."""
    fields = SURVIVOR_FIELDS[kind]

    def rank(r):
        filled = sum(1 for f in fields if r[f])
        return (-filled, r["created"] or "9999-99-99", r["id"])

    survivor = min(members, key=rank)
    taken = {}
    for f in fields:
        if not survivor[f]:
            value = fill_value(members, f)
            if value:
                taken[f] = value
    return survivor["id"], taken


def merge_plan(edges, recs, kind, shared=False):
    """With shared, ids are (list, id) keys and each row gets a list column after member_id."""
    def row(cid, survivor, member, action, taken):
        if shared:
            return [cid, survivor[1], member[1], member[0], action, taken]
        return [cid, survivor, member, action, taken]

    rows = []
    for i, group in enumerate(clusters(edges), 1):
        survivor, taken = survivorship([recs[x] for x in group], kind)
        cid = "C%05d" % i
        rows.append(row(cid, survivor, survivor, "KEEP", ";".join(taken)))
        rows.extend(row(cid, survivor, m, "MERGE", "") for m in group if m != survivor)
    return rows


def fill_value(members, field):
    """Most common non-empty value; tie goes to the smallest string."""
    counts = Counter(r[field] for r in members if r[field])
    return min(counts, key=lambda v: (-counts[v], v)) if counts else ""


def run_match(a_path, b_path, kind, out, auto=92.0, review=75.0, max_block_pairs=5000,
              dotted_suffix=False, blank_city="legacy", allow_shared_ids=False, country="us"):
    if kind not in COLUMNS:
        raise InputError("kind must be customer or item")
    if blank_city not in ("legacy", "exclude"):
        raise InputError("--blank-city must be legacy or exclude")
    if country not in ("us", "ca"):
        raise InputError("--country must be us or ca")
    if not (0 <= review <= auto <= 100):
        raise InputError("thresholds must satisfy 0 <= review <= auto <= 100")
    if max_block_pairs < 1:
        raise InputError("--max-block-pairs must be 1 or more")
    shared = bool(allow_shared_ids and b_path)
    opts = {"dotted_suffix": dotted_suffix, "country": country}
    recs_a = load_records(a_path, kind, opts, "A" if shared else None)
    recs_b = load_records(b_path, kind, opts, "B" if shared else None) if b_path else None
    if recs_b is not None and not shared:
        overlap = {r["id"] for r in recs_a} & {r["id"] for r in recs_b}
        if overlap:
            raise InputError("ids must be unique across both lists, e.g. %s" % sorted(overlap)[0])
    recs = {r["id"]: r for r in recs_a + (recs_b or [])}
    pairs, skipped = candidate_pairs(recs_a, recs_b, kind, max_block_pairs)
    scored = score_candidates(pairs, recs, kind, auto, review, blank_city)
    if recs_b is not None:
        assign_one_to_one(scored)
    kept = [p for p in scored if p["score"] >= 50 or p["decision"] != "NONMATCH"]
    for i, p in enumerate(kept, 1):
        p["pair_id"] = "P%06d" % i
    edges = [(p["id_a"], p["id_b"]) for p in kept if p["decision"] == "AUTO"]
    if shared:
        # Outputs show the plain ids; the keys stay (list, id) for the merge plan only.
        for p in scored:
            p["id_a"], p["id_b"] = p["id_a"][1], p["id_b"][1]
    auto_pairs = [p for p in kept if p["decision"] == "AUTO"]
    review_pairs = [p for p in kept if p["decision"] == "REVIEW"]

    os.makedirs(out, exist_ok=True)
    write_csv(os.path.join(out, "scored_pairs.csv"), PAIR_HEADER, [
        [p["pair_id"], p["id_a"], p["id_b"], "%.1f" % p["score"], fmt(p["name_sim"]),
         fmt(p["addr_sim"]), fmt(p["phone_sim"]), p["components"], p["decision"],
         ";".join(p["reasons"])] for p in kept])
    write_csv(os.path.join(out, "matches.csv"), MATCH_HEADER, [
        [p["pair_id"], p["id_a"], p["id_b"], "%.1f" % p["score"], ";".join(p["reasons"])]
        for p in auto_pairs])
    write_csv(os.path.join(out, "review_queue.csv"), REVIEW_HEADER, [
        [p["pair_id"], p["id_a"], p["id_b"], "%.1f" % p["score"], fmt(p["name_sim"]),
         fmt(p["addr_sim"]), fmt(p["phone_sim"]), ";".join(p["reasons"])] for p in review_pairs])
    plan = merge_plan(edges, recs, kind, shared)
    write_csv(os.path.join(out, "merge_plan.csv"), MERGE_HEADER_SHARED if shared else MERGE_HEADER, plan)

    n_a, n_b = len(recs_a), len(recs_b) if recs_b is not None else None
    stats = {
        "kind": kind,
        "mode": "dedupe" if recs_b is None else "two-list",
        "inputs": {"a": os.path.abspath(a_path), "b": os.path.abspath(b_path) if b_path else ""},
        "n_a": n_a, "n_b": n_b,
        "candidates": len(pairs),
        "reduction_ratio": round(reduction_ratio(len(pairs), n_a, n_b), 6),
        "blocks_skipped": skipped,
        "thresholds": {"auto": auto, "review": review, "max_block_pairs": max_block_pairs},
        "auto": len(auto_pairs),
        "review": len(review_pairs),
        "nonmatch": len(pairs) - len(auto_pairs) - len(review_pairs),
        "scored_pairs": len(kept),
        "clusters": len({row[0] for row in plan}),
    }
    options = {k: v for k, v in (("allow_shared_ids", shared), ("blank_city", blank_city != "legacy" and blank_city),
                                 ("country", country != "us" and country),
                                 ("dotted_suffix", dotted_suffix)) if v}
    if options:
        stats["options"] = options
    write_json(os.path.join(out, "stats.json"), stats)
    return {"stats": stats, "pairs": kept, "scored": scored, "candidates": pairs}


def run_resolve(out, decisions_path):
    stats_path = os.path.join(out, "stats.json")
    if not os.path.isfile(stats_path):
        raise InputError("file not found: %s (run match first)" % stats_path)
    with open(stats_path, encoding="utf-8") as f:
        stats = json.load(f)
    kind = stats["kind"]
    shared = bool(stats.get("options", {}).get("allow_shared_ids"))
    recs = {r["id"]: r for r in load_records(stats["inputs"]["a"], kind, tag="A" if shared else None)}
    if stats["inputs"]["b"]:
        recs.update({r["id"]: r for r in load_records(stats["inputs"]["b"], kind, tag="B" if shared else None)})
    scored = read_csv(os.path.join(out, "scored_pairs.csv"), PAIR_HEADER)
    queue = {r["pair_id"]: r for r in read_csv(os.path.join(out, "review_queue.csv"), REVIEW_HEADER)}
    decisions = read_csv(decisions_path, ["pair_id", "decision"])
    accepted = []
    for d in decisions:
        pid, choice = d["pair_id"].strip(), d["decision"].strip().lower()
        if pid not in queue:
            raise InputError("%s: pair_id %s is not in review_queue.csv" % (decisions_path, pid))
        if choice not in ("accept", "reject"):
            raise InputError("%s: decision for %s must be accept or reject" % (decisions_path, pid))
        if choice == "accept":
            accepted.append(pid)
    rows = [[p["pair_id"], p["id_a"], p["id_b"], p["score"], p["reasons"]]
            for p in scored if p["decision"] == "AUTO"]
    for pid in sorted(set(accepted)):
        q = queue[pid]
        reasons = ";".join(x for x in (q["reasons"], "ACCEPTED") if x)
        rows.append([pid, q["id_a"], q["id_b"], q["score"], reasons])
    rows.sort(key=lambda r: r[0])
    write_csv(os.path.join(out, "matches.csv"), MATCH_HEADER, rows)
    edges = [(("A", r[1]), ("B", r[2])) if shared else (r[1], r[2]) for r in rows]
    plan = merge_plan(edges, recs, kind, shared)
    write_csv(os.path.join(out, "merge_plan.csv"), MERGE_HEADER_SHARED if shared else MERGE_HEADER, plan)
    return {"accepted": len(set(accepted)), "rejected": len(decisions) - len(accepted),
            "matches": len(rows), "clusters": len({r[0] for r in plan})}


def run_evaluate(out, truth_path):
    if not os.path.isfile(truth_path):
        raise InputError("file not found: %s" % truth_path)
    with open(truth_path, newline="", encoding="utf-8-sig") as f:
        header = next(csv.reader(f), [])
    scored = read_csv(os.path.join(out, "scored_pairs.csv"), PAIR_HEADER)
    matches = read_csv(os.path.join(out, "matches.csv"), MATCH_HEADER)
    queue = read_csv(os.path.join(out, "review_queue.csv"), REVIEW_HEADER)
    n_auto = sum(1 for p in scored if p["decision"] == "AUTO")
    n_review = sum(1 for p in scored if p["decision"] == "REVIEW")
    review_rate = n_review / (n_auto + n_review) if n_auto + n_review else 0.0
    shared = False
    stats_path = os.path.join(out, "stats.json")
    if os.path.isfile(stats_path):
        with open(stats_path, encoding="utf-8") as f:
            shared = bool(json.load(f).get("options", {}).get("allow_shared_ids"))
    # With shared ids, a pair is ordered (id in A, id in B), so X-1 ~ X-2 differs from X-2 ~ X-1.
    key = (lambda x, y: (x, y)) if shared else (lambda x, y: frozenset((x, y)))
    auto = {key(m["id_a"], m["id_b"]) for m in matches}
    flagged = auto | {key(q["id_a"], q["id_b"]) for q in queue}
    if "cluster" in header:
        rows = read_csv(truth_path, ["id", "cluster"])
        groups = {}
        for r in rows:
            groups.setdefault(r["cluster"], set()).add(r["id"])
        truth = {frozenset((x, y)) for g in groups.values() for x in g for y in g if x < y}
        plan = read_csv(os.path.join(out, "merge_plan.csv"), MERGE_HEADER)
        found = {}
        for r in plan:
            found.setdefault(r["cluster_id"], set()).add(r["member_id"])
        truth_sets = [frozenset(g) for g in groups.values()]
        result = {
            "mode": "dedupe",
            "groups_expected": len(truth_sets),
            "groups_found": sum(1 for g in found.values() if frozenset(g) in truth_sets),
            "false_merges": sum(1 for g in found.values() if not any(g <= t for t in truth_sets)),
        }
    else:
        rows = read_csv(truth_path, ["id_a", "id_b", "label"])
        truth = {key(r["id_a"], r["id_b"]) for r in rows if r["label"] == "match"}
        result = {"mode": "two-list"}
    tp = len(auto & truth)
    result.update({
        "auto_pairs": len(auto),
        "auto_precision": tp / len(auto) if auto else 1.0,
        "recall": len(flagged & truth) / len(truth) if truth else 1.0,
        "review_rate": review_rate,
    })
    return result
