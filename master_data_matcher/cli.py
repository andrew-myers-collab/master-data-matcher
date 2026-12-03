"""Command line: generate-sample, match, resolve, evaluate, demo."""
import argparse
import os
import sys

from .engine import (MERGE_HEADER_SHARED, InputError, read_csv, run_evaluate, run_match, run_resolve,
                     write_csv)
from .generate import ROUND1_SEED, write_sample


def build_parser():
    p = argparse.ArgumentParser(prog="master_data_matcher",
                                description="Match and deduplicate customer or item master data.")
    sub = p.add_subparsers(dest="command", required=True)
    g = sub.add_parser("generate-sample", help="write synthetic sample files")
    g.add_argument("--out", required=True)
    g.add_argument("--seed", type=int, default=11)
    g.add_argument("--kind", choices=["customer", "item", "round1"], default="customer")
    m = sub.add_parser("match", help="match list A to list B, or dedupe list A")
    m.add_argument("--a", required=True)
    m.add_argument("--b")
    m.add_argument("--kind", choices=["customer", "item"], required=True)
    m.add_argument("--out", required=True)
    m.add_argument("--auto", type=float, default=92.0)
    m.add_argument("--review", type=float, default=75.0)
    m.add_argument("--max-block-pairs", type=int, default=5000)
    m.add_argument("--dotted-suffix", action="store_true", help="join dotted letters: L.L.C. becomes LLC")
    m.add_argument("--blank-city", choices=["legacy", "exclude"], default="legacy")
    m.add_argument("--allow-shared-ids", action="store_true", help="ids may repeat across lists A and B")
    m.add_argument("--country", choices=["us", "ca"], default="us")
    r = sub.add_parser("resolve", help="apply review decisions and rewrite the merge plan")
    r.add_argument("--out", required=True)
    r.add_argument("--decisions", required=True)
    e = sub.add_parser("evaluate", help="compare the output with a truth file")
    e.add_argument("--out", required=True)
    e.add_argument("--truth", required=True)
    d = sub.add_parser("demo", help="run the full workflow on the synthetic sample")
    d.add_argument("--out", default="demo_out")
    d.add_argument("--extended", action="store_true", help="also run the Round 1 options on a Canadian sample")
    return p


def print_match(res, out):
    s = res["stats"]
    print("mode %s, kind %s: A=%d rows%s" % (s["mode"], s["kind"], s["n_a"],
                                             "" if s["n_b"] is None else ", B=%d rows" % s["n_b"]))
    print("candidates %d, reduction ratio %.4f, blocks skipped %d"
          % (s["candidates"], s["reduction_ratio"], s["blocks_skipped"]))
    print("AUTO %d, REVIEW %d, NONMATCH %d, clusters %d" % (s["auto"], s["review"], s["nonmatch"], s["clusters"]))
    print("wrote scored_pairs.csv, matches.csv, review_queue.csv, merge_plan.csv, stats.json to " + out)


def print_eval(res):
    if res["mode"] == "dedupe":
        print("dedupe groups found %d of %d, false merges %d"
              % (res["groups_found"], res["groups_expected"], res["false_merges"]))
    print("auto precision %.4f, recall (AUTO+REVIEW) %.4f, review rate %.4f"
          % (res["auto_precision"], res["recall"], res["review_rate"]))


def show_pairs(title, pairs):
    print(title)
    for p in pairs:
        print("  %s  %s ~ %s  score %5.1f  %s" % (p["pair_id"], p["id_a"], p["id_b"], p["score"],
                                                 ";".join(p["reasons"]) or "-"))


def demo(out):
    sample = os.path.join(out, "sample")
    two, dedupe = os.path.join(out, "match"), os.path.join(out, "dedupe")
    decisions = os.path.join(out, "decisions.csv")
    print("== 1. generate-sample (seed 11)")
    write_sample(sample, 11, "customer")
    a, b = os.path.join(sample, "customers_a.csv"), os.path.join(sample, "customers_b.csv")
    print("input sizes: A=%d rows, B=%d rows" % (len(read_csv(a)), len(read_csv(b))))
    print("\n== 2. match A to B")
    res = run_match(a, b, "customer", two)
    print_match(res, two)
    show_pairs("sample AUTO pairs:", [p for p in res["pairs"] if p["decision"] == "AUTO"][:5])
    show_pairs("top REVIEW pairs:", [p for p in res["pairs"] if p["decision"] == "REVIEW"][:5])
    print_eval(run_evaluate(two, os.path.join(sample, "truth.csv")))
    print("\n== 3. match A to itself (dedupe)")
    res_d = run_match(a, None, "customer", dedupe)
    print_match(res_d, dedupe)
    print_eval(run_evaluate(dedupe, os.path.join(sample, "truth_dedupe.csv")))
    print("\n== 4. resolve (scripted steward: accept TAXID_EQUAL or PHONE_POSTAL, reject the rest)")
    queue = [p for p in res["pairs"] if p["decision"] == "REVIEW"]
    write_csv(decisions, ["pair_id", "decision"],
              [[p["pair_id"], "accept" if {"TAXID_EQUAL", "PHONE_POSTAL"} & set(p["reasons"]) else "reject"]
               for p in queue])
    r = run_resolve(two, decisions)
    print("accepted %d, rejected %d, matches now %d, clusters %d"
          % (r["accepted"], r["rejected"], r["matches"], r["clusters"]))
    print("\n== 5. evaluate after resolve")
    print_eval(run_evaluate(two, os.path.join(sample, "truth.csv")))
    print("\nfiles written:")
    for folder in (sample, two, dedupe):
        for name in sorted(os.listdir(folder)):
            print("  " + os.path.join(folder, name))
    print("  " + decisions)


def demo_extended(out):
    """Round 1 options on a small Canadian sample: dotted suffixes, blank cities, shared ids."""
    sample, res_dir = os.path.join(out, "sample_round1"), os.path.join(out, "round1")
    print("\n== extended: Round 1 options (Canadian sample, seed %d)" % ROUND1_SEED)
    write_sample(sample, ROUND1_SEED, "round1")
    a, b = os.path.join(sample, "round1_a.csv"), os.path.join(sample, "round1_b.csv")
    truth = os.path.join(sample, "round1_truth.csv")
    print("input sizes: A=%d rows, B=%d rows; both lists use the ids K-0001 and up" % (len(read_csv(a)), len(read_csv(b))))
    try:
        run_match(a, b, "customer", res_dir, country="ca")
    except InputError as exc:
        print("default options: error: %s" % exc)
    steps = [("shared ids + country ca", {}),
             ("+ dotted suffix", {"dotted_suffix": True}),
             ("+ blank city exclude", {"dotted_suffix": True, "blank_city": "exclude"})]
    for label, kw in steps:
        res = run_match(a, b, "customer", res_dir, country="ca", allow_shared_ids=True, **kw)
        s, ev = res["stats"], run_evaluate(res_dir, truth)
        print("%-26s AUTO %3d, REVIEW %3d, precision %.4f, recall %.4f"
              % (label, s["auto"], s["review"], ev["auto_precision"], ev["recall"]))
    print("merge_plan.csv header: " + ",".join(MERGE_HEADER_SHARED))
    print("files written:")
    for name in sorted(os.listdir(res_dir)):
        print("  " + os.path.join(res_dir, name))


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.command == "generate-sample":
            for path in write_sample(args.out, args.seed, args.kind):
                print("wrote " + path)
        elif args.command == "match":
            print_match(run_match(args.a, args.b, args.kind, args.out, args.auto, args.review,
                                  args.max_block_pairs, args.dotted_suffix, args.blank_city,
                                  args.allow_shared_ids, args.country), args.out)
        elif args.command == "resolve":
            r = run_resolve(args.out, args.decisions)
            print("accepted %d, rejected %d, matches %d, clusters %d"
                  % (r["accepted"], r["rejected"], r["matches"], r["clusters"]))
        elif args.command == "evaluate":
            print_eval(run_evaluate(args.out, args.truth))
        else:
            demo(args.out)
            if args.extended:
                demo_extended(args.out)
    except InputError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    return 0
